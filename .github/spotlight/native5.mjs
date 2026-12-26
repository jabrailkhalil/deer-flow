import assert from "node:assert/strict";
import fs from "node:fs";
import {isDeepStrictEqual} from "node:util";
import {createHash} from "node:crypto";

const hash=buffer=>createHash("sha256").update(buffer).digest("hex");
const inputs="evidence-inputs/";
const read=path=>fs.readFileSync(inputs+path);
const cases=set=>JSON.parse(read(set+"/manifest.json"));
const save=(name,data)=>fs.writeFileSync("evidence/"+name+".json",JSON.stringify(data,null,2)+"\n");

// Only these fixtures have a single decimal printed after this unique label.
// The oracle reads the corresponding stdout line independently of Replay.
function literal(book,{cell,metric}) {
  const lines=book.cells[cell-1].outputs.filter(o=>o.output_type==="stream" && o.name==="stdout")
    .flatMap(o=>[].concat(o.text).join("").split("\n")).filter(line=>line.includes(metric));
  assert.equal(lines.length,1,metric);
  const numbers=lines[0].slice(lines[0].indexOf(metric)+metric.length).match(/[+-]?\d+(?:\.\d+)?(?:e[+-]?\d+)?/ig);
  assert.equal(numbers?.length,1,lines[0]);
  return numbers[0]+(lines[0].trim().endsWith(" g")?" g":"");
}

async function trial(card,row,books) {
  const block=card.locator("[data-source=text]");
  assert.equal(await block.count(),1);
  assert(await block.isVisible());
  assert.equal(await block.locator("strong").first().innerText(),"Printed measurements");
  const names=block.locator("select[data-metric]");
  const labels=await names.locator("option").allTextContents();
  const index=labels.findIndex(label=>label.includes(row.metric));
  assert(index>=0,JSON.stringify(labels));
  await names.selectOption({index});
  const values=books.map(b=>literal(b,row));
  assert.deepEqual(await block.locator(".readings b").allTextContents(),values);
  const op=block.locator("select[data-op]");
  const bound=block.locator("input[data-threshold]");
  const result=block.locator("output[data-trial]");
  assert.equal(await bound.inputValue(),"");
  assert.equal(await op.inputValue(),">=");
  assert.equal(await result.getAttribute("data-trial"),"unset");
  assert([">=","<="].includes(row.op));
  const outcomes=values.map(value=>row.op==="<="?parseFloat(value)<=row.threshold:parseFloat(value)>=row.threshold);
  assert.equal(row.expected,outcomes[0]===outcomes[1]?"stable":"changed");
  await op.selectOption(row.op);
  await bound.fill(String(row.threshold));
  await bound.blur();
  const actual=await result.getAttribute("data-trial");
  assert.equal(actual,row.expected,await result.innerText());
  assert((await result.innerText()).startsWith(outcomes.map(pass=>pass?"Yes":"No").join(" → ")));
  // A new threshold is reversible. It must not be stored on either artifact.
  await bound.fill("");
  assert.equal(await result.getAttribute("data-trial"),"unset");
  await bound.fill(String(row.threshold));
  await bound.blur();
  assert.equal(await result.getAttribute("data-trial"),actual);
  return {actual,values,outcomes,selected:labels[index]};
}

async function chart(card,row) {
  const block=card.locator("[data-native]");
  assert.equal(await block.count(),1);
  assert(await block.isVisible());
  assert.equal(await block.getAttribute("data-source"),row.source);
  const actual=await block.getAttribute("data-native");
  assert.equal(actual,row.expected,await block.innerText());
  const select=block.locator("select[data-series]");
  const canvas=block.locator("canvas[data-plot]");
  const count=await select.locator("option").count();
  if (actual==="unknown" || actual==="review") {
    assert.equal(await canvas.count(),0);
    return {actual};
  }
  assert(count>0);
  assert(await canvas.isVisible());
  const selection=await select.inputValue();
  const series=await select.locator("option").allTextContents();
  const moved=row.expected==="changed";
  const gtsam="9.785370832799826";
  const peaks={
    xor:[["2, 3","2, 3"],["2",moved?"3":"2"]],
    vega:[["D",moved?"H":"D"]],
    gtsam:[[gtsam,moved?"0":gtsam],[gtsam,gtsam]],
    zoo:[["monkeys","monkeys"],["monkeys","monkeys"]],
  }[row.right.split("-")[0]];
  assert.equal(count,peaks.length);
  const samples=[];
  for (let index=0;index<count;index++) {
    await select.selectOption({index});
    const labels=await block.locator(".readings b").allTextContents();
    assert.deepEqual(labels,peaks[index]);
    assert((await canvas.getAttribute("aria-label")).includes(labels.join(" → ")));
    const inspect=block.locator("details");
    const summary=inspect.locator("summary");
    await summary.click();
    const first=inspect.locator("table tr").nth(1);
    assert(await first.isVisible());
    const changed=/^(?:xor|vega|gtsam)-(?:flip|shift)\./.test(row.right) &&
      (row.right.startsWith("xor-") ? index===1 : index===0);
    if (changed) {
      const values=await first.locator("td").allTextContents();
      assert.equal(values.length,3);
      assert.notEqual(values[1],values[2]);
      assert.equal(await inspect.locator("table tr").count(),2);
    }
    await summary.click();
    const pixels=await canvas.evaluate(node=>{
      const context=node.getContext("2d");
      const data=context.getImageData(0,0,node.width,node.height).data;
      return {width:node.width,height:node.height,colors:new Set(new Uint32Array(data.buffer)).size};
    });
    assert(pixels.width>0 && pixels.height>0 && pixels.colors>3,JSON.stringify(pixels));
    samples.push({...pixels,peaks:labels});
  }
  await select.selectOption(selection);
  return {actual,series,selection,samples};
}

function unmarked(path) {
  const book=JSON.parse(read("plot-study/"+path));
  const record=book.cells[7].outputs[0].metadata;
  assert(record.replay_v1);
  delete record.replay_v1;
  return Buffer.from(JSON.stringify(book));
}

export async function checkNative({page,openArtifact,compareLocal,code,rawOutputs,progress}) {
  const unexpected=[];
  const blockExternal=route=>{
    unexpected.push(new URL(route.request().url()).origin);
    return route.abort();
  };
  const external=url=>["http:","https:"].includes(url.protocol) &&
    !["http://localhost:3000","http://127.0.0.1:8001","http://127.0.0.1:3000"].includes(url.origin);
  await page.route(external,blockExternal);
  await page.setViewportSize({width:1280,height:1250});
  const records=[];
  const controls=[];
  let previous=null, artifact=null;
  async function check(row,input,other,destination) {
    for (const name of [row.left,row.right]) assert(/^[a-z0-9-]+\.ipynb$/.test(name));
    for (const bytes of [input,other]) assert(!bytes.includes("replay_v1"));
    const books=[JSON.parse(input),JSON.parse(other)];
    assert.deepEqual(code(books[0]),code(books[1]));
    const state=isDeepStrictEqual(rawOutputs(books[0]),rawOutputs(books[1]))?"same":"different";
    const sha=[hash(input),hash(other)];
    if (previous!==sha[0]) {
      artifact=await openArtifact(row.left.slice(0,-6),input);
      previous=sha[0];
    }
    const shot="native5-"+row.right.slice(0,-6);
    console.log("Inspecting",shot,"cell",row.cell,row.source,row.expected,"saved",state);
    await compareLocal(artifact,other,state,shot,async panel=>{
      const jump=page.locator("button[data-action=jump]",{hasText:new RegExp("^Cell "+row.cell+"\\b")});
      const collapsed=panel.locator("details:not([open])").filter({has:jump});
      if (await collapsed.count()) await collapsed.locator("summary").first().click();
      const card=panel.locator(".compare-cell").filter({has:jump});
      assert.equal(await card.count(),1);
      assert(await card.isVisible());
      progress(shot,row.source==="text"?"threshold trial":"series table and canvas");
      const result=row.source==="text"?await trial(card,row,books):await chart(card,row);
      // A printed rule cannot turn an adjacent unmarked PNG into proof.
      const badges=await panel.locator("[data-impact]").evaluateAll(list=>list.map(b=>b.dataset.impact));
      if (row.source==="text") {
        const [plots,metrics]={
          pumpkins:[7,4],penguins:[1,2],trapezoid:[1,1],
        }[row.left.split(/[.-]/)[0]];
        assert.deepEqual(badges,Array(plots).fill("unknown"));
        assert.equal(await panel.locator("[data-source=text]").count(),metrics);
      }
      assert.equal(await panel.locator("iframe,script,object,embed").count(),0);
      assert.deepEqual(unexpected,[]);
      await page.mouse.move(0,0);
      const feature=card.locator("[data-source="+row.source+"]").first();
      const extra={};
      if (row.expected==="changed") {
        progress(shot,"narrow panel");
        await page.setViewportSize({width:390,height:1100});
        await feature.evaluate(el=>el.scrollIntoView({block:"center",behavior:"instant"}));
        assert(await feature.evaluate(el=>el.scrollWidth<=el.clientWidth+1),"Controls outside narrow pane");
        extra.narrow=shot+"-narrow.png";
        await feature.screenshot({path:"evidence/"+extra.narrow});
        await page.setViewportSize({width:1280,height:1250});
        if (row.source!=="text") {
          const toggle=feature.locator("details summary");
          await toggle.click();
          extra.table=shot+"-table.png";
          await feature.screenshot({path:"evidence/"+extra.table});
          await toggle.click();
        }
      }
      progress(shot,"save card");
      await card.evaluate(el=>el.scrollIntoView({block:"center",behavior:"instant"}));
      await card.screenshot({path:"evidence/"+shot+"-card.png"});
      await panel.evaluate(el=>{el.scrollTop=0});
      destination.push({...row,...result,...extra,sha256:sha,savedOutputs:state,plotRecords:badges,
        screenshot:shot+".png",card:shot+"-card.png",panel:shot+"-panel.png"});
      console.log("Verified",shot,"cell",row.cell,row.source,result.actual);
    },row.right);
  }

  for (const [set,total] of [["public5",16],["plain5",9]]) {
    const rows=cases(set);
    assert.equal(rows.length,total);
    for (const row of rows) {
      await check(row,read(set+"/"+row.left),read(set+"/"+row.right),records);
      save("native5",records);
    }
  }
  assert.equal(records.length,25);
  assert.equal(records.filter(r=>r.source==="text").flatMap(r=>r.plotRecords).length,39);
  const metric={source:"text",cell:10,metric:"The trapezoid approximation with 5 points",op:">=",threshold:558};
  await check({...metric,left:"trapezoid.ipynb",right:"trapezoid-fresh.ipynb",expected:"stable",
    note:"Upstream notebook vs a fresh execution"},read("trapezoid.ipynb"),read("reviewed/trapezoid-fresh.ipynb"),controls);
  await check({...metric,left:"trapezoid-base.ipynb",right:"trapezoid-flip.ipynb",expected:"changed",
    note:"Earlier study after removing its plot records"},unmarked("trapezoid-base.ipynb"),unmarked("trapezoid-flip.ipynb"),controls);
  save("trapezoid-text",controls);
  await page.unroute(external,blockExternal);
  assert.deepEqual(unexpected,[]);
  console.log("Verified",records.length,"unannotated pairs and",controls.length,"trapezoid controls. No external fetches.");
}
