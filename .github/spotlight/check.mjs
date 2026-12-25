import { chromium } from "@playwright/test";
import assert from "node:assert/strict";
import fs from "node:fs";
const gateway="http://127.0.0.1:8001";
const sampleDir="frontend/public/examples/notebook-preview";
const flavor=process.env.FLAVOR;
assert(["published","candidate"].includes(flavor));
const browser=await chromium.launch();
const page=await browser.newPage({viewport:{width:850,height:1110},deviceScaleFactor:1});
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
  const artifact=page.waitForEvent("requestfinished",{predicate:r=>r.url().includes("/artifacts/mnt/") && r.method()==="GET",timeout:180000});
  await page.goto("http://localhost:3000/artifacts/view?"+target,{waitUntil:"domcontentloaded",timeout:180000});
  const response=await (await artifact).response();
  assert(response.ok());
  assert.equal(await response.finished(),null);
  const loaded=await response.body();
  assert(loaded.equals(bytes));
  return {thread,filename,path};
}

async function compareLocal(artifact,buffer,state,shot,inspect) {
  const endpoint=gateway+"/api/threads/"+artifact.thread;
  const replay=page.locator("button[data-action=replay]");
  await replay.waitFor({timeout:45000});
  const network=[];
  const file=({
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
    await page.locator('[data-replay-state="'+state+'"]').waitFor({timeout:15000});
    const result=page.locator(".nb .comparison");
    await result.waitFor();
    await page.evaluate(()=>document.fonts.ready);
    await result.locator("img").evaluateAll(images=>Promise.all(images.map(img=>img.decode())));
    if (inspect) await inspect(result);
    await page.mouse.move(0,0);
    await page.screenshot({path:"evidence/"+shot+".png",fullPage:true});
    await result.screenshot({path:"evidence/"+shot+"-panel.png"});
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

async function checkPair(panel,left,right,...indices) {
  const images=panel.locator("img");
  assert.equal(await images.count(),indices.length*2);
  for (const [pair,index] of indices.entries()) {
    assert.notEqual(pngOf(left,index),pngOf(right,index));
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
  const code=book=>book.cells.filter(c=>c.cell_type==="code").map(c=>[].concat(c.source).join(""));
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
try{
  assert(JSON.stringify(await checked(await page.request.get(gateway+"/api/plugins"))).includes("notebook-preview"));
  await run("loss");
  await run("cleared");
  await run("review");
  await run("error");
  await run("stream");
  await run("late-error");
  await run("late-stream");
  if (process.env.EXPECTED_VERSION==="0.3.0") await replayChecks();
  assert.deepEqual(errors,[],"Unexpected browser errors");
} catch(e) {
  await page.screenshot({path:"evidence/problem.png"});
  console.log((await page.locator("body").innerText()).slice(0,330));
  throw e;
} finally {await browser.close()}
