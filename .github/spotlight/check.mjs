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
page.on("pageerror", e=>console.log("Page error",e.message));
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
  const thread="notebook-"+kind+"-"+Date.now(), api=page.request;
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
  const panel=page.locator(".nb");
  await page.setViewportSize({width:850,height:await panel.evaluate(el=>Math.ceil(el.lastElementChild.getBoundingClientRect().bottom + 2))});
  if (kind==="loss"){
    await page.locator(".nb .result").screenshot({path:"evidence/plot.png"});
    assert(await img.evaluate(el=>el.getBoundingClientRect().bottom<=window.innerHeight));
  }
  await page.screenshot({path:"evidence/"+kind+".png",fullPage:true});
  await page.locator(".nb").screenshot({path:"evidence/"+kind+"-cells.png"});
  console.log("Verified",kind,bytes.length,"bytes, 2 cells, PNGs",await img.count());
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
} catch(e) {
  await page.screenshot({path:"evidence/problem.png"});
  console.log((await page.locator("body").innerText()).slice(0,330));
  throw e;
} finally {await browser.close()}
