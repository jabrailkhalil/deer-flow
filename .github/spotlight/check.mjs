import { chromium } from "@playwright/test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { isDeepStrictEqual } from "node:util";
const gateway="http://127.0.0.1:8001";
const sampleDir="frontend/public/examples/notebook-preview";
const flavor=process.env.FLAVOR;
const version=process.env.EXPECTED_VERSION;
const withImpact=["0.4.0","0.5.0"].includes(version);
const benchmark=[];
const impactTitles={
  unknown:"Not enough evidence", presentation:"Presentation only", stable:"Same decision",
  changed:"Decision changed", review:"Review required", match:"Figure matched",
};
assert(["published","candidate"].includes(flavor));
const browser=await chromium.launch();
const page=await browser.newPage({viewport:{width:850,height:1110},deviceScaleFactor:1});
page.setDefaultTimeout(15000);
let stall;
// Keep a compact trace of the public case labels only. Raw network traces
// would contain ephemeral auth headers, file buffers and thread identifiers.
function progress(...label) {
  const marker=label.join(" ");
  const trace=new Date().toISOString()+" "+marker;
  console.log("Step",trace);
  fs.appendFileSync("evidence/steps.txt",trace+"\n");
  clearTimeout(stall);
  stall=setTimeout(async ()=>{
    console.error("Stalled during",marker);
    setTimeout(()=>process.exit(1),10000);
    await page.screenshot({path:"evidence/stalled.png",timeout:5000}).catch(()=>{});
    process.exit(1);
  },marker.includes("initial build")?185000:60000).unref();
}
let firstPage=true;
async function checked(response) {
  assert(response.ok(), (await response.text()).slice(0,320));
  return response.json();
}
const errors=[];
page.on("pageerror", e=>{errors.push(e.message); console.log("Page error",e.message)});
const saved=JSON.parse(fs.readFileSync(sampleDir+"/loss.ipynb"));
const png=saved.cells[1].outputs[1].data["image/png"].replace(/\s/g,"");
const label="Best epoch 4 (validation loss 0.31)";
const notices={
  error:"Output limit reached. Skipped the last output (an error).",
  stream:"Output limit reached. Skipped the last output.",
  "late-error":"Output limit reached. Skipped the last 2 outputs, including an error.",
  "late-stream":"Output limit reached. Skipped the last 2 outputs.",
};
async function run(kind) {
  const input=fs.readFileSync(sampleDir+"/"+(kind==="cleared" ? "cleared" : "loss")+".ipynb");
  const book=JSON.parse(input);
  const targetCell=book.cells[1];
  assert.deepEqual(targetCell.source,saved.cells[1].source);
  let bytes=input;
  if (kind==="review") {
    const source=targetCell.source.join("");
    assert.equal(source.split("0.44").length,2);
    bytes=Buffer.from(input.toString().replace("0.44","0.24"));
    assert.equal(input.length,bytes.length);
    assert.deepEqual(JSON.parse(bytes).cells[1].outputs,saved.cells[1].outputs);
    assert.equal(JSON.parse(bytes).cells[1].source.join(""),source.replace("0.44","0.24"));
  }
  if (kind in notices) {
    const logs=Array.from({length:kind.startsWith("late-")?17:16},(_,i)=>({output_type:"stream",name:"stdout",text:["log "+i]}));
    const last=kind.endsWith("error") ? {output_type:"error",ename:"ValueError",evalue:"hidden details",traceback:[]} : {output_type:"stream",name:"stdout",text:["hidden details"]};
    targetCell.outputs=[...logs,last];
    bytes=Buffer.from(JSON.stringify(book));
  }
  await openArtifact(kind,bytes);
  const cells=page.locator(".nb section");
  await cells.nth(1).waitFor({timeout:45000});
  assert.equal(await cells.count(),2);
  assert.match(await cells.first().innerText(),/Which checkpoint/);
  const cell=cells.nth(1);
  assert.equal(await cell.locator(":scope > pre").textContent(),JSON.parse(bytes).cells[1].source.join(""));
  const output=cell.locator(".result pre");
  const localNotice=cell.locator(".result [role=note]");
  const img=cell.locator("img");
  if(kind==="loss" || kind==="review"){
    assert.equal((await output.textContent()).trim(),label);
    assert((await cell.innerText()).includes(label));
    assert.equal(await img.count(),1);
    assert.equal((await img.getAttribute("src")).replace(/\s/g,""),"data:image/png;base64,"+png);
    assert(await img.evaluate(async el=>{await el.decode();return el.naturalWidth>0}));
  } else if (kind in notices) {
    assert.equal(await output.count(),16);
    assert.equal(await output.last().textContent(),"log 15");
    assert(!(await cell.innerText()).includes("hidden details"));
    assert.equal(await page.locator(".nb > [role=status]").count(),1);
    assert.equal(await page.locator(".nb [role=status]").count(),1);
    assert(!(await cell.innerText()).includes("ValueError"));
    if(flavor==="candidate") {
      assert.equal(await localNotice.count(),1);
      assert.equal(await localNotice.textContent(),notices[kind]);
    } else {
      assert.equal(await localNotice.count(),0);
    }
  } else {
    assert.equal(await output.count(),0);
    assert.equal(await img.count(),0);
    assert(!(await cell.innerText()).includes(label));
  }
  await page.evaluate(()=>document.fonts.ready);
  const body=page.locator(".nb > .body");
  await page.setViewportSize({width:850,height:await body.evaluate(el=>Math.ceil(el.getBoundingClientRect().bottom + 2))});
  if (kind==="loss"){
    await page.locator(".nb .result").screenshot({path:"evidence/plot.png"});
    assert(await img.evaluate(el=>el.getBoundingClientRect().bottom<=window.innerHeight));
  }
  await page.screenshot({path:"evidence/"+kind+".png",fullPage:true});
  await page.locator(".nb").screenshot({path:"evidence/"+kind+"-cells.png"});
  console.log("Verified",kind,bytes.length,"bytes, 2 cells, PNGs",await img.count());
}
async function openArtifact(kind,bytes) {
  progress(kind,"pinned upload");
  const thread="notebook-"+kind+"-"+Date.now(), api=page.request;
  await checked(await api.post(gateway+"/api/threads",{data:{thread_id:thread}}));
  const filename=kind+".ipynb";
  const upload=await checked(await api.post(gateway+"/api/threads/"+thread+"/uploads", {
    multipart:{files:{name:filename,mimeType:"application/x-ipynb+json",buffer:bytes}}
  }));
  const path=upload.files[0].virtual_path;
  assert(path.endsWith(filename));
  const stored=await api.get(gateway+"/api/threads/"+thread+"/artifacts"+path);
  assert(stored.ok());
  assert((await stored.body()).equals(bytes));
  const target=new URLSearchParams({thread_id:thread,path});
  progress(kind,firstPage?"initial build":"page load");
  const timeout=firstPage?180000:45000;
  const artifact=page.waitForEvent("requestfinished",{predicate:r=>r.url().includes("/artifacts/mnt/") && r.method()==="GET",timeout});
  await page.goto("http://localhost:3000/artifacts/view?"+target,{waitUntil:"domcontentloaded",timeout});
  const response=await (await artifact).response();
  firstPage=false;
  progress(kind,"read response");
  assert(response.ok());
  assert.equal(await response.finished(),null);
  const loaded=await response.body();
  assert(loaded.equals(bytes));
  return {thread,filename,path};
}

async function compareLocal(artifact,buffer,state,shot,inspect,localName) {
  progress(shot,"open comparison");
  const endpoint=gateway+"/api/threads/"+artifact.thread;
  const replay=page.locator("button[data-action=replay]");
  await replay.waitFor({timeout:45000});
  const network=[];
  const file=localName ?? ({
    "replay-different":"fresh", "replay-same":"copy", "replay-incompatible":"edited",
    "replay-error":"failed-run", "replay-incomplete":"cleared-run",
    "trapezoid-control":"trapezoid-copy", "trapezoid-rerun":"trapezoid-fresh",
    "iris-rerun":"iris-fresh", "trapezoid-repeat":"trapezoid-repeat", "iris-repeat":"iris-repeat"
  })[shot]+".ipynb";
  const observe=request=>{
    const url=new URL(request.url());
    if (!["http:","https:"].includes(url.protocol)) return;
    if (!["HEAD","GET"].includes(request.method()) || url.pathname.includes("/uploads") ||
        url.href.includes(file)) network.push([request.method(),url.pathname]);
  };
  page.context().on("request",observe);
  try {
    const [chooser]=await Promise.all([page.waitForEvent("filechooser"),replay.click()]);
    assert(await chooser.element().evaluate(el=>el.matches("input[type=file][data-replay]")));
    await chooser.setFiles({
      name:file,mimeType:"application/x-ipynb+json",buffer
    });
    progress(shot,"await",state);
    await page.locator('[data-replay-state="'+state+'"]').waitFor({timeout:15000});
    const result=page.locator(".nb .comparison");
    await result.waitFor();
    await page.evaluate(()=>document.fonts.ready);
    // Trigger lazy loading as a reader would. Several outputs in the long
    // regression notebook are multiple screens below the opening viewport.
    const pictures=await result.locator("img").all();
    for (const [index,picture] of pictures.entries()) {
      progress(shot,"decode",index+1,"of",pictures.length);
      if (await picture.isVisible()) await picture.scrollIntoViewIfNeeded();
      await picture.evaluate(async img=>{
        let timer;
        try {
          await Promise.race([img.decode(),new Promise((_,reject)=>{
            timer=setTimeout(()=>reject(new Error("Image did not decode: "+img.alt)),8000);
          })]);
          if (!img.complete || !img.naturalWidth || !img.naturalHeight) throw Error("Empty plot");
        } finally { clearTimeout(timer); }
      });
    }
    await result.evaluate(el=>{el.scrollTop=0});
    progress(shot,"inspect");
    if (inspect) await inspect(result);
    if (withImpact && !localName && state==="different") {
      const plots=result.locator(".compare-cell").filter({has:page.locator("img")});
      const count=await plots.count();
      assert.equal(count,shot==="iris-rerun" ? 2 : 1);
      for (let i=0;i<count;i++) await verifyImpact(plots.nth(i),"unknown");
      console.log("Verified",shot,count,"legacy figures without evidence");
    }
    if (withImpact && /^(impact-|(?:trapezoid|iris)-rerun$)/.test(shot)) {
      const figures=await result.locator("[data-impact]").evaluateAll(nodes=>nodes.map(el=>el.dataset.impact));
      benchmark.push({saved:artifact.filename,local:file,savedOutputs:state,figures,screenshot:shot+".png"});
    }
    await page.mouse.move(0,0);
    progress(shot,"capture");
    await page.screenshot({path:"evidence/"+shot+".png",fullPage:true});
    await result.screenshot({path:"evidence/"+shot+"-panel.png"});
    if (/^impact-.*-(dpi|flip|axis)$/.test(shot)) {
      const card=result.locator(".compare-cell").filter({has:page.locator("[data-impact]")}).first();
      await card.screenshot({path:"evidence/"+shot+"-figure.png"});
    }
    progress(shot,"return to viewer");
    await page.locator("button[data-action=back]").click();
    await replay.waitFor();
    assert.equal(await page.locator("[data-replay-state]").count(),0);
    page.context().off("request",observe);
    const listing=await checked(await page.request.get(endpoint+"/uploads/list"));
    assert.deepEqual(listing.files.map(f=>f.filename),[artifact.filename]);
    assert.deepEqual(network,[],"Unexpected browser write or local replay file request");
    console.log("Verified",shot,state,"no browser writes, one original upload");
  } finally {
    page.context().off("request",observe);
  }
}

function pngOf(book,index) {
  const data=book.cells[index].outputs.find(o=>o.data?.["image/png"]).data["image/png"];
  return (Array.isArray(data)?data.join(""):data).replace(/\s/g,"");
}

async function verifyImpact(card,expected) {
  const badge=card.locator("[data-impact]");
  assert.equal(await badge.count(),1);
  assert.equal(await badge.getAttribute("data-impact"),expected,await badge.innerText());
  assert(await badge.isVisible());
  assert((await badge.innerText()).includes(impactTitles[expected]),
    "Expected visible label: "+impactTitles[expected]);
  return badge.getAttribute("data-impact");
}

function code(book) {
  return book.cells.filter(c=>c.cell_type==="code").map(c=>[].concat(c.source).join(""));
}

async function checkPair(panel,left,right,...indices) {
  for (const index of indices) assert.notEqual(pngOf(left,index),pngOf(right,index));
  await checkImages(panel,left,right,indices);
}

async function checkImages(panel,left,right,indices) {
  const images=panel.locator("img");
  assert.equal(await images.count(),indices.length*2);
  if (withImpact) {
    const buttons=panel.locator("button[data-action=overlay]");
    assert.equal(await buttons.count(),indices.length);
    for (const button of await buttons.all()) {
      assert(await button.isVisible());
      assert.equal((await button.innerText()).trim(),"Compare overlay");
    }
  }
  for (const [pair,index] of indices.entries()) {
    for (const [i,book] of [left,right].entries()) {
      const img=images.nth(pair*2+i);
      assert(await img.isVisible());
      assert(await img.evaluate(el=>el.naturalWidth>0));
      assert.equal((await img.getAttribute("src")).replace(/\s/g,""),"data:image/png;base64,"+pngOf(book,index));
    }
  }
  console.log("Verified paired PNGs at cells",indices.map(i=>i+1).join(", "));
}

async function replayChecks() {
  await page.setViewportSize({width:1280,height:1100});
  const submitted=fs.readFileSync(".github/spotlight/submitted.ipynb");
  const fresh=fs.readFileSync(".github/spotlight/fresh.ipynb");
  const left=JSON.parse(submitted), right=JSON.parse(fresh);
  const sources=book=>book.cells.map(c=>c.source.join(""));
  assert.deepEqual(sources(left),sources(right));
  const original=await openArtifact("submitted",submitted);
  await compareLocal(original,fresh,"different","replay-different",async panel=>{
    const text=await panel.innerText();
    assert(text.includes("Deploy checkpoint 4 · loss 0.31"));
    assert(text.includes("Deploy checkpoint 6 · loss 0.22"));
    const excerpts=await panel.locator("pre").allTextContents();
    for (const book of [left,right]) {
      const decision=book.cells[4].outputs[0].text.join("");
      assert(excerpts.includes(JSON.stringify(decision)),"Expected the exact quoted decision and escaped newline");
    }
    await checkPair(panel,left,right,3);
  });
  await compareLocal(original,submitted,"same","replay-same");
  const mismatch=structuredClone(left);
  mismatch.cells[0].source=["weight = 1.0"];
  assert.notDeepEqual(sources(left),sources(mismatch));
  await compareLocal(original,Buffer.from(JSON.stringify(mismatch)),"incompatible","replay-incompatible",async panel=>{
    assert.deepEqual(await panel.locator("pre").allTextContents(),["weight = 0.0","weight = 1.0"]);
  });
  const failed=structuredClone(left);
  failed.cells[4].outputs=[{output_type:"error",ename:"ValueError",evalue:"No checkpoint",traceback:[]}];
  await compareLocal(original,Buffer.from(JSON.stringify(failed)),"error","replay-error");
  const cleared=structuredClone(left);
  cleared.cells[4].outputs=[];
  await compareLocal(original,Buffer.from(JSON.stringify(cleared)),"incomplete","replay-incomplete");
  const stored=await page.request.get(gateway+"/api/threads/"+original.thread+"/artifacts"+original.path);
  assert(stored.ok());
  assert((await stored.body()).equals(submitted));

  // A byte-identical public notebook is a control, never a new kernel run.
  const control=fs.readFileSync("evidence-inputs/trapezoid.ipynb");
  const example=await openArtifact("trapezoid",control);
  const plot=page.locator(".nb section img");
  await plot.waitFor({timeout:45000});
  const expected=pngOf(JSON.parse(control),7);
  assert.equal(await plot.getAttribute("src"),"data:image/png;base64,"+expected);
  await plot.evaluate(el=>el.decode());
  await plot.scrollIntoViewIfNeeded();
  await page.screenshot({path:"evidence/trapezoid-preview.png",fullPage:true});
  await compareLocal(example,control,"same","trapezoid-control");
  const reviewed=name=>fs.readFileSync("evidence-inputs/reviewed/"+name+".ipynb");
  const rerun=reviewed("trapezoid-fresh");
  const reference=JSON.parse(control), candidate=JSON.parse(rerun);
  assert.deepEqual(code(reference),code(candidate));
  assert.deepEqual(reference.cells[9].outputs,candidate.cells[9].outputs);
  await compareLocal(example,rerun,"different","trapezoid-rerun",panel=>checkPair(panel,reference,candidate,7));
  // The reviewed Iris pair omits only the final external documentation cell.
  await page.setViewportSize({width:1280,height:1660});
  const iris=reviewed("iris-saved"), irisFresh=reviewed("iris-fresh");
  const a=JSON.parse(iris), b=JSON.parse(irisFresh);
  assert.equal(a.cells.length,13);
  assert.deepEqual(code(a),code(b));
  const irisArtifact=await openArtifact("iris-saved",iris);
  await compareLocal(irisArtifact,irisFresh,"different","iris-rerun",panel=>checkPair(panel,a,b,8,11));
  await page.setViewportSize({width:1280,height:900});
  for (const name of ["trapezoid","iris"]) {
    const baseline=await openArtifact(name+"-fresh",reviewed(name+"-fresh"));
    await compareLocal(baseline,reviewed(name+"-repeat"),"same",name+"-repeat");
  }
}

// Compare the controlled fixtures' original output payloads independent of
// execution counts and metadata. A tiny change may preserve the rendered PNG.
function rawOutputs(book) {
  return book.cells.filter(c=>c.cell_type==="code").map(c=>
    c.outputs.map(({metadata,execution_count,...payload})=>payload));
}

async function annotatedChecks() {
  const expected=JSON.parse(fs.readFileSync("evidence-inputs/plot-study/expected.json"));
  const observed=[];
  const modes={
    repeat:"match", dpi:"presentation", font:"presentation",
    shift:"stable", flip:"changed", axis:"review",
    untagged:"unknown", rule:"review", tiny:"stable",
  };
  for (const [name,indices] of [["trapezoid",[7]],["iris",[8,11]]]) {
    const read=variant=>fs.readFileSync("evidence-inputs/plot-study/"+name+"-"+variant+".ipynb");
    const base=read("base"), original=JSON.parse(base);
    const artifact=await openArtifact(name+"-base",base);
    for (const [mode,impact] of Object.entries(modes)) {
      const other=read(mode), candidate=JSON.parse(other);
      assert.deepEqual(code(candidate),code(original));
      const same=isDeepStrictEqual(rawOutputs(original),rawOutputs(candidate));
      const changed=indices.filter(i=>pngOf(original,i)!==pngOf(candidate,i));
      if (mode!=="tiny") {
        assert.equal(same,mode==="repeat" || mode==="rule",name+" "+mode);
        assert.deepEqual(changed,same ? [] : indices);
      }
      const shot="impact-"+name+"-"+mode;
      const left=name+"-base.ipynb", right=name+"-"+mode+".ipynb";
      const cells=indices.map(i=>i+1);
      assert.deepEqual(expected.find(pair=>pair.right===right),{left,right,cells,expected:impact});
      await page.setViewportSize({width:1280,height:name==="iris" ? 2380 : 1450});
      await compareLocal(artifact,other,same?"same":"different",shot,async panel=>{
        for (const index of indices) {
          const jump=page.locator("button[data-action=jump]",{hasText:new RegExp("^Cell "+(index+1)+"\\b")});
          const closed=panel.locator("details:not([open])").filter({has:jump});
          if (await closed.count()) await closed.locator("summary").click();
          const card=panel.locator(".compare-cell").filter({has:jump});
          assert.equal(await card.count(),1);
          const actual=await verifyImpact(card,impact);
          observed.push({left,right,cell:index+1,expected:impact,actual,
            savedOutputs:await panel.getAttribute("data-replay-state"),
            pngChanged:changed.includes(index),screenshot:shot+".png"});
        }
        await checkImages(panel,original,candidate,indices);
        await panel.evaluate(el=>{el.scrollTop=0});
        const height=await panel.evaluate(el=>{
          const end=el.querySelector(".compare-inner").getBoundingClientRect().bottom;
          return Math.max(680,Math.ceil(window.innerHeight+end-el.getBoundingClientRect().bottom+2));
        });
        await page.setViewportSize({width:1280,height});
        for (const badge of await panel.locator("[data-impact]").all()) {
          assert(await badge.evaluate(el=>{
            const rect=el.getBoundingClientRect();
            return rect.top>=0 && rect.bottom<=window.innerHeight;
          }),"Figure finding outside the captured viewport");
        }
        console.log("Verified",shot,"cells",indices.map(i=>i+1).join(", "),"impact",impact);
      },right);
    }
  }
  assert.equal(expected.length,18);
  assert.equal(observed.length,27);
  fs.writeFileSync("evidence/plot-study/observed.json",JSON.stringify(observed,null,2)+"\n");
}
async function boundaryChecks() {
  const dir="evidence-inputs/boundary/";
  const {base,pairs}=JSON.parse(fs.readFileSync(dir+"manifest.json"));
  const input=fs.readFileSync(dir+base), original=JSON.parse(input);
  const artifact=await openArtifact("boundary-base",input);
  const observed=[];
  assert.equal(pairs.length,4);
  const expected={flip:"changed",shift:"stable",repeat:"match",dpi:"presentation"};
  await page.setViewportSize({width:1280,height:1350});
  for (const [mode,impact] of Object.entries(expected)) {
    const right="boundary-"+mode+".ipynb";
    assert.deepEqual(pairs.find(p=>p.right===right),{left:base,right,expected:impact});
    const other=fs.readFileSync(dir+right), candidate=JSON.parse(other);
    const same=mode!=="dpi";
    assert.deepEqual(code(original),code(candidate));
    assert.equal(isDeepStrictEqual(rawOutputs(original),rawOutputs(candidate)),same);
    assert.equal(pngOf(original,3)===pngOf(candidate,3),same);
    const shot="impact-boundary-"+mode;
    await compareLocal(artifact,other,same?"same":"different",shot,async panel=>{
      const card=panel.locator(".compare-cell").filter({has:page.locator("button[data-action=jump]",{hasText:/^Cell 4\b/})});
      const actual=await verifyImpact(card,impact);
      await checkImages(card,original,candidate,[3]);
      const displayed=await card.locator("img").evaluateAll(images=>images.map(img=>{
        const {width,height}=img.getBoundingClientRect();
        return {width,height};
      }));
      if (same) {
        for (const axis of ["width","height"]) {
          assert(Math.abs(displayed[0][axis]-displayed[1][axis])<=1,"Identical PNGs rendered at different "+axis);
        }
        console.log("Verified equal display size",mode,JSON.stringify(displayed));
      }
      const outcomes=await card.locator(".readings span").allTextContents();
      assert.deepEqual(outcomes,mode==="flip"?["Yes","No"]:["Yes","Yes"]);
      if (mode==="flip") {
        const lab=card.locator(".sensitivity");
        await lab.locator("summary").click();
        const trial=lab.locator("input");
        assert.equal(await lab.locator("output").innerText(),"Yes → No");
        await trial.fill("0.09");
        assert.equal(await lab.locator("output").innerText(),"Yes → Yes");
        assert.deepEqual(await card.locator(".readings span").allTextContents(),["Yes","No"]);
        await trial.fill("0.1");
        await trial.blur();
        assert.equal(await lab.locator("output").innerText(),"Yes → No");
        await panel.evaluate(el=>{el.scrollTop=0});
      }
      observed.push({left:base,right,cell:4,expected:impact,actual,outcomes,displayed,
        savedOutputs:await panel.getAttribute("data-replay-state"),
        pngChanged:!same,screenshot:shot+".png"});
      console.log("Verified",shot,"cell 4 impact",actual,"outcomes",outcomes.join(" to "));
    },right);
  }
  fs.writeFileSync("evidence/boundary/observed.json",JSON.stringify(observed,null,2)+"\n");
}

async function overlayCheck(card,original,candidate) {
  const toggle=card.locator("button[data-action=overlay]");
  assert.equal(await card.getByRole("button",{name:"Compare overlay",exact:true}).count(),1);
  await toggle.click();
  assert.equal((await toggle.innerText()).trim(),"Side by side");
  const slider=card.locator('input[type=range][aria-label="Overlay position"]');
  assert(await slider.isVisible());
  assert.equal(await slider.inputValue(),"50");
  assert.equal(await card.locator(".layers img").count(),2);
  await slider.press("ArrowRight");
  assert(Number(await slider.inputValue())>50);
  await slider.fill("65");
  assert.equal(await slider.inputValue(),"65");
  assert.equal(await card.locator(".layers").evaluate(el=>el.style.getPropertyValue("--split")),"65%");
  await page.mouse.move(0,0);
  await card.screenshot({path:"evidence/impact-wine-flip-overlay.png"});
  await toggle.click();
  assert(await slider.isHidden());
  await checkImages(card,original,candidate,[3]);
  console.log("Verified native overlay, keyboard, slider and return to side by side");
}

async function wineChecks() {
  const dir="evidence-inputs/wine/";
  const {base,pairs}=JSON.parse(fs.readFileSync(dir+"manifest.json"));
  const input=fs.readFileSync(dir+base), original=JSON.parse(input);
  const artifact=await openArtifact("wine-base",input);
  const observed=[];
  assert.equal(pairs.length,8);
  const expected={flip:"changed",shift:"stable",repeat:"match",dpi:"presentation",
    font:"presentation",axis:"review",missing:"unknown",copied:"unknown"};
  await page.setViewportSize({width:1280,height:1350});
  for (const [mode,impact] of Object.entries(expected)) {
    const right="wine-"+mode+".ipynb";
    assert.deepEqual(pairs.find(p=>p.right===right),{left:base,right,expected:impact});
    const other=fs.readFileSync(dir+right), candidate=JSON.parse(other);
    const same=mode==="repeat";
    assert.deepEqual(code(original),code(candidate));
    assert.equal(isDeepStrictEqual(rawOutputs(original),rawOutputs(candidate)),same);
    assert.equal(pngOf(original,3)===pngOf(candidate,3),same);
    const shot="impact-wine-"+mode;
    await compareLocal(artifact,other,same?"same":"different",shot,async panel=>{
      const card=panel.locator(".compare-cell").filter({has:page.locator("button[data-action=jump]",{hasText:/^Cell 4\b/})});
      const actual=await verifyImpact(card,impact);
      await checkImages(card,original,candidate,[3]);
      const message=await card.locator("[data-impact] p").first().innerText();
      if (mode==="missing") assert.match(message,/Missing plot records/);
      if (mode==="copied") assert.match(message,/digest does not match the saved PNG/);
      const outcomes=await card.locator(".readings span").allTextContents();
      if (impact==="review" || impact==="unknown") assert.deepEqual(outcomes,[]);
      else assert.deepEqual(outcomes,mode==="flip"?["Yes","No"]:["Yes","Yes"]);
      if (mode==="flip") await overlayCheck(card,original,candidate);
      await panel.evaluate(el=>{el.scrollTop=0});
      observed.push({left:base,right,cell:4,expected:impact,actual,message,outcomes,
        savedOutputs:await panel.getAttribute("data-replay-state"),
        pngChanged:!same,screenshot:shot+".png"});
      console.log("Verified",shot,"cell 4 impact",actual,message);
    },right);
  }
  fs.writeFileSync("evidence/wine/observed.json",JSON.stringify(observed,null,2)+"\n");
}
try{
  progress("check gateway registry");
  assert(JSON.stringify(await checked(await page.request.get(gateway+"/api/plugins"))).includes("notebook-preview"));
  await run("loss");
  await run("cleared");
  await run("review");
  await run("error");
  await run("stream");
  await run("late-error");
  await run("late-stream");
  if (version==="0.3.0" || withImpact) await replayChecks();
  if (withImpact) {
    await annotatedChecks();
    await boundaryChecks();
    await wineChecks();
    assert.equal(benchmark.length,32);
    assert.equal(benchmark.flatMap(row=>row.figures).length,42);
    fs.writeFileSync("evidence/benchmark.json",JSON.stringify(benchmark,null,2)+"\n");
  }
  if (version==="0.5.0") {
    const {checkNative}=await import("./native5.mjs");
    await checkNative({page,openArtifact,compareLocal,code,rawOutputs,progress});
  }
  assert.deepEqual(errors,[],"Unexpected browser errors");
} catch(e) {
  console.error("Browser check failed",e.name,e.message.slice(0,400));
  await page.screenshot({path:"evidence/problem.png",timeout:5000}).catch(()=>{});
  throw e;
} finally {
  clearTimeout(stall);
  setTimeout(()=>{console.error("Browser process did not close"); process.exit(1)},15000).unref();
  await browser.close();
}
