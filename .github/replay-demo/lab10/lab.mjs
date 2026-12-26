import plugin from "/assets/index.mjs";
import { inspect } from "/assets/audit.mjs";
import { checkFloor } from "/assets/classification.mjs";
import { review,compare as compareSaved } from "/assets/single.mjs";
import { traces } from "/traces.mjs";
import { linksUI } from "/links-ui.mjs";
import { equal } from "/equal.mjs";
import { coverage } from "/coverage.mjs";
import { curves, compareCurves } from "/curves.mjs";

const el=id=>document.getElementById(id);
function add(p,tag,text="",cls=""){
  const n=document.createElement(tag); n.textContent=text;
  if(cls) n.className=cls;
  p.append(n); return n;
}
const parse=buffer=>JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(buffer));
const colors=["#5744ce","#008371"];
const cache=new Map();
let inventory,study,current,series,swapped=false,mount,showPair=false,revision=0;
const fmt=(n,d=0)=>Number(n).toFixed(d).replace(".",",");
const pct=x=>fmt(100*x,Number.isInteger(100*x)?0:2).replace(/,00$/,"")+"%";
const join=v=>Array.isArray(v)?v.join(""):v;
const reportText=cell=>join(cell.outputs[0].text).trimEnd();
const arr=x=>Array.from(x);
const cellAt=(bytes,i)=>parse(bytes).cells[i-1];
function showError(error){
  console.warn(error);
  el("alert").hidden=false;
  el("alert").textContent="Не удалось проверить исходные данные. Обнови страницу.";
}
async function load(file){
  if(!cache.has(file)){
    const r=await fetch("/data/"+file);
    if(!r.ok||!inventory[file]) throw Error(file);
    const bytes=await r.arrayBuffer();
    const hash=arr(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes))).map(v=>v.toString(16).padStart(2,"0")).join("");
    if(hash!==inventory[file].sha) throw Error("Checksum mismatch "+file);
    cache.set(file,bytes);
  }
  return cache.get(file);
}
function row(parent,items){
  const tr=add(parent,"tr");
  for(const [i,t] of items.entries()){
    const n=add(tr,i?"td":"th",t);
    if(!i)n.scope="row";
  }
  return tr;
}
function finding(id,title,text,bad=false,neutral=false){
  const node=el(id);node.replaceChildren();
  node.dataset.bad=String(bad);node.dataset.neutral=String(neutral);
  add(node,"strong",title);add(node,"span",text);
}
function legend(id,a,b,note){
  const node=el(id);
  node.replaceChildren();
  for(const [i,s] of [a,b].entries()){
    const item=add(node,"span");add(item,"i").style.background=colors[i];item.append(s);
  }
  add(node,"span",note);
}
function link(target,name,url){
  const a=add(target,"a",name);a.href=url;a.target="_blank";a.rel="noreferrer";
}

async function audit(version,rev){
  const file="trees-"+version+".ipynb";
  const bytes=await load(file);if(rev!==revision)return;
  const [m,r]=parse(bytes).cells.slice(30,32);
  const result=review(parse(bytes));
  const match=result.checked.find(x=>x.matrixCell===31 && x.reportCell===32);
  if(!match)throw Error("matrix");
  const matrix=result.matrices.find(x=>x.cell===31).matrix;
  const c={...match,matrix,support:matrix.map(row=>row[0]+row[1]),reportSupport:result.reports.find(x=>x.cell===32).rows.map(r=>r.support)};
  el("cv-open").onclick=()=>openOne(file);
  for(const v of ["old","new"]) el(v).setAttribute("aria-pressed",String(v===version));
  el("audit-src").href=inventory[file].url;
  const [a,b]=c.matrix;
  el("audit-title").textContent=c.accuracyConflict?
    "Почему "+pct(c.correct/c.total)+" и "+pct(c.reportAccuracy)+"?":"Теперь оба дают "+pct(c.reportAccuracy);
  el("calc").textContent=pct(c.correct/c.total);
  el("acc").textContent=pct(c.reportAccuracy);
  el("formula").textContent="("+a[0]+" + "+b[1]+") / "+c.total+" = "+fmt(c.correct/c.total,2);
  el("r-total").textContent="accuracy = "+fmt(c.reportAccuracy,2);
  el("matrix").replaceChildren();
  for(const [i,values] of c.matrix.entries()){
    const tr=row(el("matrix"),[i?"B":"A",...values]);
    tr.children[i+1].className="hit";
  }
  el("supports").replaceChildren();
  for(const s of reportText(r).split("\n").slice(2,4)){
    const [label,,recall,,n]=s.trim().split(/\s+/);
    row(el("supports"),[label,fmt(recall,2),n]);
  }
  const both=c.accuracyConflict || c.supportConflict;
  finding("conflict",c.accuracyConflict?"Расхождение на "+fmt(Math.abs(c.correct/c.total-c.reportAccuracy)*100)+" п. п.":
    c.supportConflict?"Различается численность классов":"Точность и численность совпали",
      "По классам в матрице "+c.support.join(" и ")+", в отчёте "+c.reportSupport.join(" и ")+".",both);
  el("original").textContent=[m,r].map((cell,i)=>"["+String(i+31)+"]\n"+join(cell.source).trim()+"\n\n"+reportText(cell)).join("\n\n");
}
const pairs={
  iris:["iris-first","iris-second",85],
  wine:["wine-first","wine-second",94],
  digits:["digits-first","digits-second",80],
  ms:["ms-single","ms-control",60],
  boundary:["ms-single","ms-boundary",60],
  logit:["logit-old","logit-new",86]
};
async function classes(rev){
  const key=el("dataset").value;
  const [a,b,floor]=pairs[key];
  const files=(swapped?[b,a]:[a,b]).map(name=>name+".ipynb");
  current=null;
  const data=await Promise.all(files.map(load));
  // These are fixed, digest-checked samples. Private files use the extension's worker.
  const result=await inspect(...data);
  if(rev!==revision)return;
  const selected=result.rows.filter(r=>r.classification);
  if(selected.length!==1)throw Error("report");
  const {cell,classification:report}=selected[0];
  current={files,data,report};
  const exp=study[key];

  const info=el("pair-source");info.replaceChildren();
  let labels;
  if(exp){
    const runs=exp.example.map(seed=>exp.runs[seed]);if(swapped)runs.reverse();
    const run=runs[0];
    labels=runs.map(r=>"Seed "+r.seed);
    el("class-title").textContent=run.correct+" из "+run.total+" в обоих запусках";
    el("class-caption").textContent="Одна тестовая выборка. Для каждого класса показана доля правильно распознанных примеров.";
    link(info,"Запуск в CI ↗","https://github.com/jabrailkhalil/deer-flow/actions/runs/51942815045");
    el("pair-note").textContent="Точное число верных ответов известно из матриц ошибок эксперимента. Replay читает только округлённые числа из ячейки "+cell+". Порог выбран для примера.";
  }else if(key==="logit"){
    labels=swapped?["Поздняя","Ранняя"]:["Ранняя","Поздняя"];
    el("class-title").textContent="Что изменилось в классе 1?";
    el("class-caption").textContent="Две версии ноутбука Google Cloud. Все 18 ячеек с кодом совпадают. Сравним отчёты из ячейки 35.";
    for(const [i,f] of files.entries()){if(i)info.append(" · ");link(info,labels[i]+" ↗",inventory[f].url);}
    el("pair-note").textContent="В ранней версии есть только avg / total. Отдельная accuracy не напечатана. Порядок счётчиков нарушен. По этим файлам нельзя установить, что использовалась одна выборка.";
  }else{
    labels=swapped?["Контроль","Исходный"]:["Исходный","Контроль"];
    el("class-title").textContent=key==="ms"?"Средние совпали. А классы?":"Что происходит на границе?";
    el("class-caption").textContent="В копии отчёта Microsoft мы перераспределили ошибки. Accuracy, macro avg и weighted avg на экране остались прежними.";
    link(info,"Оригинал Microsoft ↗",inventory["ms-single.ipynb"].url);
    el("pair-note").textContent="Контроль — искусственная копия ячейки 10. Для неё построена одна возможная матрица ошибок. Истинные предсказания исходной модели неизвестны.";
  }
  legend("legend",...labels,"Accuracy "+report.accuracy.map(x=>x===null?"—":fmt(x,2)).join(" → "));

  el("rows").replaceChildren();
  for(const r of report.rows){
    const block=add(el("rows"),"div","","row");
    const label=add(block,"div");
    add(label,"b",r.label);add(label,"small",r.support+" прим.");
    const bars=add(block,"div","","bars");
    for(const [j,value] of [r.before,r.after].entries()){
      const bar=add(add(bars,"div","","track"),"div","","bar");
      bar.style.width=Number(value)*100+"%";bar.style.background=colors[j];
    }
    add(bars,"div","","cutoff");
    const text=add(block,"div","","reading");
    add(text,"span",fmt(r.before,2));text.append(" → ");add(text,"span",fmt(r.after,2));
    const delta=Math.round((Number(r.after)-Number(r.before))*100);
    add(text,"small",delta===0?"Без изменений":(delta>0?"+":"−")+Math.abs(delta)+" п. п.",delta===0?"":delta>0?"gain":"drop");
  }
  if(el("cut").dataset.key!==key){el("cut").value=floor;el("cut").dataset.key=key;}
  el("report-text").textContent=data.map((buf,i)=>labels[i]+"\n"+reportText(cellAt(buf,cell))).join("\n\n");
  floorChange();
}
function floorChange(){
  if(!current)return;
  const value=Number(el("cut").value);
  el("floor-value").textContent=value+"%";
  const trial=checkFloor(current.report,(value/100).toFixed(2));
  arr(document.querySelectorAll(".row")).forEach((el,i)=>{
    el.querySelector(".cutoff").style.left=value+"%";
    arr(el.querySelectorAll(".reading span")).forEach((s,j)=>s.classList.toggle("miss",!trial.checks[i][j]));
  });
  const missed=k=>current.report.rows.filter((r,i)=>!trial.checks[i][k]).map(r=>r.label);
  const count=trial.checks.filter(pair=>pair[0]!==pair[1]).length;
  const misses=missed(1);
  const desc=misses.length?"Ниже порога во втором отчёте — "+misses.join(", ")+".":count?"Во втором отчёте все классы проходят.":"Каждый класс проходит в обоих отчётах.";
  finding("floor-result",trial.outcomes.map(pass=>pass?"Да":"Нет").join(" → "),desc,!!misses.length);
}
function studyView(){
  const aggregate={};el("counts").replaceChildren();
  const entry=(name,c)=>row(el("counts"),[name,c.pairs,c.same_exact,c.same_exact_recall_moves]);
  for(const [name,group] of Object.entries(study)){
    for(const [k,v] of Object.entries(group.counts)) aggregate[k]=(aggregate[k]||0)+v;
    entry(name[0].toUpperCase()+name.slice(1),group.counts);
  }
  entry("Все",aggregate);
  const c=aggregate;
  el("study-title").textContent="У "+c.same_exact_recall_moves+" из "+c.same_exact+" пар различается полнота";
  el("study-intro").textContent="Из "+c.pairs+" пар у "+c.same_exact+" совпало число верных ответов. Сравнили полноту каждого класса внутри этой группы.";
  el("study-bar").textContent=c.same_printed+" пары с одинаковой напечатанной accuracy";
  el("stack").replaceChildren();el("breakdown").replaceChildren();
  for(const [n,color,text] of [
    [c.same_exact_recall_moves,colors[0],"Поровну верных ответов, полнота изменилась хотя бы у одного класса"],
    [c.same_exact-c.same_exact_recall_moves,colors[1],"Поровну верных ответов, напечатанная полнота совпала во всех классах"],
    [c.rounding_only,"#de9843","Число верных ответов разное, совпадение accuracy вызвано округлением"]
  ]){
    const fill=add(el("stack"),"div");fill.style.background=color;fill.style.flex=String(n);
    const line=add(el("breakdown"),"div","","part");
    add(line,"i").style.background=color;add(line,"b",n);add(line,"span",text);
  }
}

function svg(root,type,attrs,text=""){
  const n=document.createElementNS("http://www.w3.org/2000/svg",type);
  for(const [key,v] of Object.entries(attrs))n.setAttribute(key,v);
  n.textContent=text;root.append(n);return n;
}
async function epochs(rev){
  if(!series){
    const bytes=await load("mnist.ipynb");
    if(rev!==revision)return;
    series=curves(cellAt(bytes,12));
    if(!series)throw Error("curves");
    for(const id of ["model1","model2"]){
      for(const s of series.series)el(id).add(new Option(s.name,s.name));
    }
    el("model1").value="dnn_dropout";el("model2").value="cnn";
    el("epoch-source").href=inventory["mnist.ipynb"].url;
    el("omitted").textContent="Исключена серия "+series.skipped.join(", ")+". Первый результат не привязан к номеру эпохи. У ноутбука неполные сведения о выполнении.";
  }
  draw();
}
function draw(changed){
  if(!series)return;
  const [a,b]=[el("model1"),el("model2")];
  if(a.value===b.value)(changed===a?b:a).value=series.series.find(s=>s.name!==a.value).name;
  const {rows,switches}=compareCurves(series,a.value,b.value);
  const control=el("epoch");
  control.max=rows.length;
  const step=Number(control.value), selected=rows[step-1];
  el("epoch-value").textContent=step+" / "+rows.length;
  legend("epoch-legend",a.value+"  "+fmt(selected.before*100,2)+"%",b.value+"  "+fmt(selected.after*100,2)+"%","Смен лидера · "+switches);
  const winner=selected.leader==="tie"?"Ничья":selected.leader==="first"?a.value:b.value;
  finding("epoch-result",selected.leader==="tie"?"Ничья":"Впереди "+winner,
      "Разница на этой эпохе — "+fmt(Math.abs(selected.before-selected.after)*100,2)+" п. п.",false,true);
  const parent=el("chart");parent.replaceChildren();
  const graph=svg(parent,"svg",{viewBox:"0 0 640 248",role:"img","aria-label":"Точность на валидации для "+a.value+" и "+b.value+" по эпохам"});
  const x=i=>58+553*i/(rows.length-1);
  const values=rows.flatMap(r=>[+r.before,+r.after]);
  const low=Math.floor((Math.min(...values)-.005)*20)/20;
  const y=n=>212-(n-low)*195/(1-low);
  for(let i=0;i<5;i++){
    const v=low+(1-low)*i/4;
    svg(graph,"line",{x1:58,x2:616,y1:y(v),y2:y(v),stroke:"#dce1ea"});
    svg(graph,"text",{x:51,y:y(v)+5,fill:"#576780","text-anchor":"end","font-size":13},fmt(v*100,2)+"%");
  }
  svg(graph,"line",{x1:x(step-1),x2:x(step-1),y1:8,y2:218,stroke:"#273553","stroke-dasharray":"4 3"});
  rows.forEach((r,i)=>svg(graph,"text",{x:x(i),y:236,"text-anchor":"middle",fill:"#33445e","font-size":15},r.epoch));
  ["before","after"].forEach((key,idx)=>{
    svg(graph,"polyline",{points:rows.map((r,i)=>x(i)+","+y(+r[key])).join(" "),stroke:colors[idx],"stroke-width":3,fill:"none"});
    rows.forEach((r,i)=>svg(graph,"circle",{cx:x(i),cy:y(+r[key]),r:step===i+1?7:4.5,stroke:"white","stroke-width":1.5,fill:colors[idx]}));
  });
  const root=el("epoch-data");root.replaceChildren();
  const t=add(root,"table","","stats");
  row(t,["Эпоха",a.value,b.value]);
  rows.forEach(r=>row(t,[r.epoch,r.before,r.after]));
}

let singleFile=null;
async function openOne(file){
  const rev=revision;
  const bytes=await load(file);
  if(rev!==revision)return;
  singleFile={file,bytes,label:"Google Cloud"};showPair=false;location.hash="own";
}
async function projectBytes(r){
  const response=await fetch("/notebooks/"+r.blob);
  if(!response.ok)throw Error("Unavailable sample");
  const bytes=await response.arrayBuffer();
  const hash=arr(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes))).map(v=>v.toString(16).padStart(2,"0")).join("");
  if(hash!==r.sha256)throw Error("Notebook checksum mismatch");
  return bytes;
}
async function openProject(r){
  const rev=revision;
  const bytes=await projectBytes(r);
  if(rev!==revision)return;
  singleFile={file:r.path.split("/").pop(),bytes,label:r.repo};showPair=false;location.hash="own";
}
function workspace(){
  const host=el("workspace");
  const root=host.shadowRoot??host.attachShadow({mode:"open"});
  root.replaceChildren();
  mount=new AbortController();
  const target=add(root,"div");
  plugin.surfaces[0].mount(target,{locale:"en-US",signal:mount.signal});
  if(singleFile){
    const {file,bytes,label}=singleFile;
    singleFile=null;
    el("context").textContent="Источник примера — "+label+". Сверяются сохранённые результаты. Чтобы выбрать другой файл, нажми Start over.";
    const input=target.querySelector("input[data-pick=first]"),dt=new DataTransfer();
    dt.items.add(new File([bytes],file,{type:"application/x-ipynb+json"}));
    input.files=dt.files;input.dispatchEvent(new Event("change"));
    target.querySelector("[data-action=single]").click();
  }else if(showPair&&current){
    el("context").textContent="Открыта выбранная пара. Введи порог в поле All classes или выбери Start over для своих файлов.";
    for(const [i,side] of ["first","second"].entries()){
      const input=target.querySelector("input[data-pick="+side+"]"),dt=new DataTransfer();
      dt.items.add(new File([current.data[i]],current.files[i],{type:"application/x-ipynb+json"}));
      input.files=dt.files;input.dispatchEvent(new Event("change"));
    }
    target.querySelector("[data-action=compare]").click();
  }else{
    el("context").textContent="Открой один .ipynb в первом поле для сверки матрицы и отчёта. Для сравнения двух запусков выбери второй файл с тем же кодом. До 200 ячеек и 8 МиБ на файл.";
  }
  showPair=false;
}
async function caseView(rev){
  const {example:source,rows:files}=parse(await load("study8.json"));
  const record=files.find(r=>r.sha256===source.sha256);
  const available=await (await fetch("/data/available.json")).json();
  const live=available.includes(record.blob);
  if(live){
    const book=parse(await projectBytes(record));
    const read=review(book);
    const m=read.matrices.find(r=>r.cell===source.matrixCell),t=read.reports.find(r=>r.cell===source.reportCell);
    const pair=compareSaved(m,t);
    if(!pair?.recallConflict || pair.supportConflict || pair.reportAccuracy!==null || read.checked.length)throw Error("Witness");
    if(book.cells[m.cell-1].execution_count!==source.matrixCount || book.cells[t.cell-1].execution_count!==source.reportCount)throw Error("Counter");
    for (const {n,hits,printed} of source.rows) {
      const idx=m.matrix.findIndex(row=>row.reduce((a,b)=>a+b,0)===n);
      if(idx<0 || m.matrix[idx][idx]!==hits || t.rows.find(r=>r.support===n)?.recall!==printed)throw Error("Class");
    }
  }
  if(rev!==revision)return;
  el("case-open").hidden=!live;
  el("case-open").onclick=()=>openProject(record).catch(showError);
  el("case-source").href=record.url;
  const choices=el("case-classes"),table=el("case-rows");
  choices.replaceChildren();table.replaceChildren();
  function show(item){
    const {n,hits,printed,implied}=item;
    for(const b of choices.children)b.setAttribute("aria-pressed",String(Number(b.textContent)===n));
    for(const [id,value] of [["case-hit",hits],["case-expected",implied]]){
      el(id).textContent=value;add(el(id),"small"," / "+n);
    }
    el("case-left").style.width=(hits/n*100)+"%";
    el("case-right").style.width=(implied/n*100)+"%";
    el("case-m").textContent="На диагонали "+hits+". Полнота "+fmt(hits/n,2)+".";
    el("case-r").textContent="Напечатанная полнота "+printed.replace(".",",")+" возможна только при "+implied+" верных прогнозах.";
    const bad=hits!==implied;
    finding("case-result",bad?"Значения несовместимы":"В этом классе числа сходятся",
      bad?"Разница в числе верных прогнозов — "+Math.abs(implied-hits)+". Округление её не объясняет.":"Это единственное совпадение среди семи классов.",bad);
  }
  for(const item of source.rows){
    const {n,hits,printed,implied}=item;
    const possible=Array.from({length:n+1},(_,i)=>i).filter(i=>Math.abs(200*i-2*Number(printed.replace(".",""))*n)<=n);
    if(possible.length!==1 || possible[0]!==implied)throw Error("Rounding check");
    const b=add(choices,"button",n);b.onclick=()=>show(item);
    row(table,[n,hits,printed.replace(".",","),implied]);
  }
  show(source.rows[0]);
}
const sections=["trace","links","coverage","case","equal","audit","classes","epochs","study","own"];
async function page(){
  const rev=++revision;
  const key=sections.find(v=>location.hash==="#"+v && !document.querySelector('nav a[href="#'+v+'"]')?.hidden)||"trace";
  el("alert").hidden=true;
  mount?.abort();mount=null;

  for(const id of sections)el(id).hidden=id!==key;
  for(const a of document.querySelectorAll("nav a")){
    if(a.hash==="#"+key)a.setAttribute("aria-current","page");
    else a.removeAttribute("aria-current");
  }
  if(key!=="own"){
    el("return").href="#"+key;
    el("return").textContent=key==="trace"?"← К цепочкам":key==="links"?"← К связям":"← Назад";
  }
  if(key==="trace" && !el("tr-options").children.length){
    const data=parse(await load("study10.json"));
    const available=new Set(await (await fetch("/data/available.json")).json());
    if(rev!==revision)return;
    await traces(data,available,async r=>parse(await projectBytes(r)),(r,copy)=>{
      if(!copy)return openProject(r).catch(showError);
      singleFile={file:"control.ipynb",bytes:new TextEncoder().encode(JSON.stringify(copy)),label:"изменённая копия "+r.repo};
      showPair=false;location.hash="own";
    });
  }
  if(key==="links" && !el("proof").children.length){
    const data=parse(await load("study9.json"));
    const available=new Set(await (await fetch("/data/available.json")).json());
    if(rev!==revision)return;
    await linksUI(data,available,async r=>parse(await projectBytes(r)),r=>openProject(r).catch(showError));
  }
  if(key==="coverage" && !el("cv-grid").children.length){
    const items=parse(await load("study8.json"));
    const available=new Set(await (await fetch("/data/available.json")).json());
    if(rev!==revision)return;
    coverage(items,available,r=>openProject(r).catch(showError));
    el("cv-demo").onclick=()=>openOne("trees-old.ipynb").catch(showError);
  }
  if(key==="equal" && !el("equal-root").children.length)await equal(el("equal-root"));
  if(key==="case" && !el("case-classes").children.length)await caseView(rev);
  if(key==="audit")await audit(el("new").getAttribute("aria-pressed")==="true"?"new":"old",rev);
  if(key==="classes")await classes(rev);
  if(key==="epochs")await epochs(rev);
  if(key==="study")studyView();
  if(key==="own")workspace();
  if(rev===revision)window.scrollTo(0,0);
}
try{
  inventory=await (await fetch("/samples.json")).json();
  if(inventory.portable){
    for (const a of document.querySelectorAll("nav a"))a.hidden=!["#trace","#own",...(inventory["study9.json"]?["#links"]:[])].includes(a.hash);
    document.querySelector("footer span").hidden=true;
  }else study=parse(await load("experiment.json"));
  for (const id of ["old","new"]) el(id).onclick=()=>audit(id,++revision).catch(showError);
  el("dataset").onchange=()=>{swapped=false;classes(++revision).catch(showError);};
  el("reverse").onclick=()=>{swapped=!swapped;classes(++revision).catch(showError);};
  el("cut").oninput=floorChange;
  el("open").onclick=()=>{if(current){showPair=true;location.hash="own";}};
  el("epoch").oninput=()=>draw();
  for(const id of ["model1","model2"])el(id).onchange=e=>draw(e.target);
  window.addEventListener("hashchange",()=>page().catch(showError));
  await page();
}catch(error){showError(error);}
