import {review as before} from "/before/single.mjs";
import plugin from "/assets/index.mjs";
import {review} from "/assets/single.mjs";
const $=id=>document.getElementById(id);
function tag(p,t,s,cls){
 const n=document.createElement(t);if(s!=null)n.textContent=s;
 if(cls)n.className=cls;p.append(n);return n;
}
function link(p,s,href,cls){
 const a=tag(p,"a",s,cls);a.href=href;
 if(href.startsWith("https://")){a.rel="noreferrer";a.target="_blank"}
 return a;
}
const fmt=n=>n.toLocaleString("ru-RU"), join=x=>Array.isArray(x)?x.join(""):x??"";
const parse=buffer=>JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(buffer));
const sha=async bytes=>Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes))).map(v=>v.toString(16).padStart(2,"0")).join("");
async function projectBytes(r){
 const response=await fetch("/notebooks/"+r.blob);
 if(!response.ok)throw Error("Unavailable sample");
 const bytes=await response.arrayBuffer();
 if(await sha(bytes)!==r.sha256)throw Error("Digest mismatch");
 return bytes;
}
let seq=0,controller,meta,summary,verified,all,filter="Все";
const examples=[
 ["season21","Ошибка в подписи"],["iris","Ирисы"],["digits","Пример в тексте"],
 ["music","Музыка"],["week","Отложенный вывод"],["models","Две модели"],["reuse","Старый прогноз"],["fresh","Новые данные"]
];
const state=e=>summary.states[e.id].state;
const title=e=>({linked:"Связано",missing:"Нет номеров",reused:"Повтор запуска",gap:"Разрыв",invalid:"Неверный номер"})[state(e)]??(e.verdict==="no"?"Разные данные":"Без связи");
const headCell=e=>Math.min(e.r,e.m),endCell=e=>Math.max(e.r,e.m);
const lookup=id=>id==="fresh" ? meta.lessons.find(t=>t.phase==="test"):all.find(e=>e.id===id);
const route=e=>"#trace/"+e.id;
function table(p){
 const wrap=tag(p,"div",null,"scroll");
 return tag(wrap,"table");
}
function row(t,items,header=false){
 const tr=tag(t,"tr");
 items.forEach((v,i)=>{
  const td=tag(tr,i&&!header?"td":"th",v);
  if(!i||header)td.scope=header?"col":"row";
 });return tr;
}
function tile(parent,n,s){
 const v=tag(parent,"div",null,"tile");tag(v,"strong",n);tag(v,"span",s);
}
function badge(p,e){
 const b=tag(p,"span",title(e),"badge");b.dataset.state=state(e);return b;
}
function source(book,start,end,m,r){
 $("source").open=false;
 const out=$("code");out.replaceChildren();
 const blocks=new Map();
 for(let i=start;i<=end;i++){
  const c=book.cells[i-1];
  const box=tag(out,"div",null,"chunk");box.id="c"+i;
  const title=tag(box,"div",null,"chunk-title");
  tag(title,"b","Ячейка "+i+ (i===m&&m===r?" · матрица и отчёт":i===m?" · матрица":i===r?" · отчёт":""));
  tag(title,"span",c.cell_type==="code"?"In ["+(c.execution_count??" ")+"]":c.cell_type);
  const src=join(c.source);const pre=tag(box,"pre");
  for(const piece of src.slice(0,6000).split(/(\b(?:[\w]+\.)*(?:predict|classification_report|confusion_matrix|precision_score|recall_score|accuracy_score|f1_score)\b|\b(?:y\w*pred\w*|pred\w*)\b)/ig)){
    if(/(?:predict|classification_report|confusion_matrix|_score|pred\w*$)/i.test(piece))tag(pre,"mark",piece);
    else pre.append(document.createTextNode(piece));
  }
  if(src.length>6000)pre.append("…");
  for(const item of c.outputs||[]){
   const text=join(item.text??item.data?.["text/plain"]).trim();
   if(text)tag(box,"pre",text.slice(0,3200)+(text.length>3200?"…":""),"saved");
   if(item.data?.["image/png"])tag(box,"small","Изображение пропущено");
  }
  blocks.set(i,box);
 }
 return i=>{
  $("source").open=true;
  for(const [k,b] of blocks)b.classList.toggle("chosen",i===k);
  const b=blocks.get(i);
  b.tabIndex=-1;b.focus({preventScroll:true});b.scrollIntoView({block:"start"});
 };
}
function chain(p,e,book,hit){
 const start=Math.min(e.start??headCell(e),headCell(e),hit?.link?.firstPrediction??Infinity,...(hit?.link.origins??[]).map(o=>o.cell)),
   end=Math.max(e.end??endCell(e),endCell(e),...(hit?.link.steps??[]).map(o=>o.cell));
 const focus=source(book,start,end,e.m,e.r);
 const cells=book.cells.slice(start-1,end),runs=cells.filter(c=>c.cell_type==="code").map(c=>c.execution_count);
 const line=tag(p,"div",null,"line"),left=tag(line,"div",null,"line-title");
 tag(left,"strong","Ячейки "+start+" → "+end);
 tag(left,"span",String(end-start)+" "+plural(end-start,"переход","перехода","переходов"));
 const right=tag(line,"small",null,"runs");
 const complete=runs.every(n=>n!=null);
 right.textContent=complete?"In ["+runs[0]+"] → ["+runs.at(-1)+"]":"Номера запусков отсутствуют";
 const bars=tag(p,"div",null,"bars");
 for(const [key,n] of Object.entries({wide:21,medium:17,small:12,tiny:8})){
  bars.style.setProperty("--"+key,Math.ceil(cells.length/Math.ceil(cells.length/n)));
 }
 cells.forEach((c,j)=>{
  const i=start+j,role=i===e.m?"matrix":i===e.r?"report":c.cell_type;
  const but=tag(bars,"button",i);but.dataset.type=role;
  const label=({matrix:"Матрица",report:"Отчёт",raw:"Формула",code:"Код",markdown:"Пояснение"})[role];
  if(cells.length<=5)tag(but,"span",e.m===e.r&&i===e.m?"Оба вывода":label);
  but.title=label+" · ячейка "+i+(c.cell_type==="code"?" · In ["+(c.execution_count??" ")+"]":"");
  but.setAttribute("aria-label",but.title);but.onclick=()=>focus(i);
 });
 const legend=tag(p,"div",null,"legend");
 for(const [kind,text] of [["code","Код"],["text","Пояснения"],["matrix","Матрица и отчёт"]])tag(legend,"span",text,kind);
 tag(legend,"small","Нажми ячейку, чтобы увидеть исходник");
}
function plural(n,a,b,c){return n%100>=11&&n%100<=14?c:n%10===1?a:[2,3,4].includes(n%10)?b:c}
function reportCard(p,m,r,e,check){
 const panel=tag(p,"div",null,"compare");
 const l=tag(panel,"div",null,"matrixbox"),h=tag(l,"h3","Матрица ошибок");
 tag(h,"small","#"+e.m);
 const cells=[];
 if(m){
   const crop=tag(l,"div",null,"grid-crop");
   const grid=tag(crop,"div",null,"matrix");
   if(m.n>5)grid.classList.add("dense");
   grid.style.gridTemplateColumns="auto repeat("+m.n+",minmax(0,1fr))";
   tag(grid,"small","↓ / →");
   for(let i=0;i<m.n;i++)tag(grid,"small",String(i));
   for(let i=0;i<m.n;i++){
     tag(grid,"small",String(i));
     const part=[];cells.push(part);
     for(let j=0;j<m.n;j++){
       const block=tag(grid,"b",fmt(m.matrix[i][j]),i===j?"diagonal":"");
       block.title="Строка "+i+" · столбец "+j;
       part.push(block);
     }
   }
   tag(l,"small",check?"↓ Истинный класс　→ Прогноз":"↓ Первый аргумент　→ Второй аргумент","hint");
 }else tag(l,"p","Матрица доступна в исходной ячейке.");
 const right=tag(panel,"div",null,"repbox");tag(tag(right,"h3","Отчёт по классам"),"small","#"+e.r);
 if(!r){tag(right,"p","Формат отчёта требует просмотра исходной ячейки.");return}
 const t=table(right);row(t,["Класс","Precision","Recall","F1","Всего"],true);
 const fields=[];
 for(const a of r.rows){
   const tr=row(t,[a.label,a.precision,a.recall,a.f1,fmt(a.support)]);
   if(!check)continue;
   const buttons=[];fields.push(buttons);
   for(let j=0;j<3;j++){
     const out=tr.children[j+1],val=out.textContent;
     out.replaceChildren();
     const b=tag(out,"button",val,"score");
     b.setAttribute("aria-label",["Precision","Recall","F1"][j]+" · "+a.label+" · "+val);
     buttons.push(b);
   }
 }
 tag(right,"small",check?"Выбери значение Precision, Recall или F1, чтобы сверить его по матрице.":r.accuracy===null?"В отчёте нет отдельной строки accuracy":"Accuracy　"+r.accuracy,"hint");
 if(!check)return;
 const box=tag(p,"div",null,"calc");
 box.setAttribute("aria-live","polite");
 const activate=(i,j)=>{
    box.replaceChildren();
    cells.forEach((blocks,x)=>blocks.forEach((b,y)=>{
      b.classList.toggle("used",(x===i&&j!==0)||(y===i&&j!==1));
      b.classList.toggle("key",x===i&&y===i);
    }));
    fields.forEach((buttons,x)=>buttons.forEach((b,y)=>b.setAttribute("aria-pressed",String(i===x&&j===y))));
    const tp=m.matrix[i][i],actual=m.matrix[i].reduce((a,b)=>a+b,0),pred=m.matrix.reduce((a,b)=>a+b[i],0);
    const numerator=j===2?2*tp:tp,denominator=[pred,actual,pred+actual][j];
    const value=denominator ? numerator/denominator : null;
    const label=["Precision","Recall","F1"][j]+" · "+r.rows[i].label;
    const left=tag(box,"div");
    tag(left,"strong",label);
    tag(left,"small",["Столбец прогноза "+i,"Строка истинного класса "+i,"Строка и столбец "+i][j]);
    const v=j===2?"2 × "+tp+" / ("+actual+" + "+pred+")":tp+" / "+denominator;
    tag(box,"code",denominator ? v+" ≈ "+value.toFixed(5)+" → "+fields[i][j].textContent:"Нет прогнозов этого класса");
 };
 fields.forEach((buttons,i)=>buttons.forEach((b,j)=>b.onclick=()=>activate(i,j)));
 activate(e.focus??1,e.metric??0);
}
function numbers(e,hit){
 const check=verified.pairs.find(x=>x.key===e.key&&x.m===e.m&&x.r===e.r);
 $("numbers").hidden=!check;
 $("numbers").open=false;
 if(!check)return;
 if(verified.notebooks[e.key].sha256!==e.sha256 || check.correct!==hit?.correct ||
   check.total!==hit.total || check.numeric_discrepancies.length || !check.same_bound_inputs)throw Error("Count mismatch");
 const p=$("values");p.replaceChildren();
 const extras=Object.entries(check.auxiliary_scores);
 $("math").textContent="Независимая сверка · "+(check.report_numbers_checked+extras.length)+" "+plural(check.report_numbers_checked+extras.length,"значение","значения","значений");
 const t=table(p);
 row(t,["Класс","Верно","Прогнозов","В выборке","Precision","Recall","F1"],true);
 for(const [i,name] of check.labels.entries()){
   row(t,[name,check.diagonal[i],check.predicted[i],check.support[i],...check.precision_recall_f1[i].map(v=>v.toFixed(6))]);
 }
 for(const [label,x] of [["Macro",check.macro],["Weighted",check.weighted]])
   row(t,[label,"","","",...x.map(v=>v.toFixed(6))]);
 tag(p,"p","Верных прогнозов "+check.correct+" из "+check.total+". Точность "+(100*check.accuracy).toFixed(3)+" %. Независимый разбор на Python проверил числа отчёта с учётом округления, размеры классов — точно.","quiet");
 if(extras.length)tag(p,"p","Дополнительно сверены "+extras.map(([name,v])=>name+" "+v.toFixed(5)).join(" · ")+".","quiet");
 if(hit.link.uncheckedAuc)tag(p,"p","AUC требует исходных оценок модели. По этой матрице он не проверялся.","quiet");
 return check;
}

async function renderTrace(e,rev){
 const target=$("evidence");target.replaceChildren();$("cases").replaceChildren();
 for(const [key,name] of examples){
  if(!lookup(key))continue;
  const button=link($("cases"),name,route(lookup(key)));
  if(lookup(key).id===e.id)button.setAttribute("aria-current","true");
 }
 if(!examples.some(([k])=>e.id===lookup(k)?.id))link($("cases"),"← К списку",meta.notes.includes(e)?"#audit":"#study");
 const bytes=await projectBytes(e);
 if(rev!==seq)return;
 const book=parse(bytes),proof=review(book);
 const match=p=>p.matrixCell===e.m&&p.reportCell===e.r;
 const hit=proof.checked.find(match),was=before(book).checked.find(match);
 if(!!was!==summary.states[e.id].old)throw Error("Baseline differs from CI");
 const observed=hit?"linked":proof.suggested.find(match)?.orderIssue||"held";
 if(observed!==state(e))throw Error("Local result differs from CI");
 target.dataset.example=e.id;target.dataset.state=observed;
 const file=tag(target,"div",null,"file");
 const info=tag(file,"div",null,"repo");
 link(info,e.repo+" ↗",e.url);
 tag(info,"small",e.path.split("/").pop()+"　·　"+e.blob.slice(0,8));
 badge(file,e);
 const check=numbers(e,hit);
 const old=tag(file,"div",null,"diff");
 tag(old,"small","0.11 · "+(was?"связано":"без связи"));tag(old,"span","→");
 const badgeNew=file.querySelector(".badge");badgeNew.textContent="0.12 · "+title(e).toLowerCase();old.append(badgeNew);
 chain(target,e,book,hit);
 const explanation=tag(target,"div",null,"insight");
 const a=hit?.link;
 const alert=proof.operandNotes?.find(v=>v.cell===e.alert);
 if(e.alert && !alert)throw Error("Missing prediction warning");
 if(a?.captionConflict || a?.exampleDiffers || a?.firstPrediction || alert)explanation.classList.add("caution");
 tag(explanation,"h2",e.head);tag(explanation,"p",e.ru);
 if(alert){
    const labels=tag(explanation,"div",null,"years");
    for(const [role,id] of (alert.kind==="different"?[["Матрица",alert.matrixArg],["Отчёт",alert.reportArg]]:[["Сохранено",alert.saved],["В таблицах",alert.used]])){
      const key=tag(labels,"div");tag(key,"span",role+" ");tag(key,"code",id);
    }
 }
 if(e.season){
    const labels=tag(explanation,"div",null,"years");
    for(const entry of meta.notes.filter(t=>t.id.startsWith("season"))){
      const o=link(labels,entry.season+" / "+String(+entry.season+1).slice(-2),route(entry));
      if(entry.id===e.id)o.setAttribute("aria-current","true");
    }
 }

 if(!check && e.verdict==="unclear")tag(explanation,"p","Независимый разбор оставил эту пару без однозначной метки.");

 const m=proof.matrices.find(k=>k.cell===e.m),r=proof.reports.find(k=>k.cell===e.r);
 reportCard(target,m,r,e,check);
 const controls=tag(target,"div",null,"end");
 const status=tag(controls,"div");
 if(hit){
   const names=tag(status,"span","В обоих вызовах ");
   tag(names,"code",hit.link.actual+", "+hit.link.predicted);
   tag(status,"small",hit.conflict?"В сохранённых числах есть расхождение":"Сверено по сохранённым данным");
 }else tag(status,"span","Эти две таблицы не сравниваются автоматически.");
 link(controls,"Открыть в Replay →","#own/"+e.id,"action");
}

function caseRow(parent,e){
 const a=link(parent,"",route(e),"item");
 const span=tag(a,"div",null,"item-meta");
 tag(span,"small","Ячейки "+e.m+" ↔ "+e.r);
 badge(span,e);
 const desc=tag(a,"div");
 tag(desc,"b",e.head);tag(desc,"p",e.ru);tag(desc,"small",e.repo);
 tag(a,"span","→","arrow");
}
function audit(){
 const s=verified.summary;
 $("outcome").textContent="Было 1 из 8, стало 8 из 8. Семь пропусков нашлись в пяти файлах. Три сезона — один ноутбук. Расчёты сверены отдельно на Python, включая "+s.report_numbers_checked+" значений отчётов и "+s.auxiliary_scores_checked+" дополнительных показателей.";
 const choices={"Все":()=>true,"Сезоны":e=>!!e.season,"Прочие":e=>!e.season};
 $("filters").replaceChildren();$("auditList").replaceChildren();
 for(const [name,test] of Object.entries(choices)){
   const b=tag($("filters"),"button",name+" · "+meta.notes.filter(test).length);
   b.setAttribute("aria-pressed",String(name===filter));
   b.onclick=()=>{filter=name;audit()};
 }
 for(const e of meta.notes.filter(choices[filter]))caseRow($("auditList"),e);
}
function study(){
 const p=$("stats");p.replaceChildren();$("long").replaceChildren();
 const {dev:d,test:f,sample:h,archive:a,far,selection,first}=summary;
 const ts=tag(p,"div",null,"tiles");
 tile(ts,fmt(f.n),"проектов во второй выборке");
 tile(ts,(f.prior.yes??0)+" → "+f.overlaps,"подтверждено из "+f.refYes+" пар");
 tile(ts,(f.current.no??0)+" / "+f.references.no,"связей среди отрицательных пар");
 tile(ts,fmt(f.refYes-f.overlaps),"пар осталось проверить");
 tag(p,"h2","На второй выборке прироста нет");
 tag(p,"p","После разбора примеров Replay нашёл на девять пар больше в первой выборке. На новых данных обе версии нашли одни и те же 38 пар из 63. Ни одна из 68 отрицательных пар не была связана.");
 tag(p,"p","В таблице учтены только связи между разными ячейками. Пара входит в знаменатель, когда независимый разбор Python подтвердил одни и те же аргументы в одном порядке. Это не гарантирует, что автор выбрал правильную модель.");
 const t=table(p);
 row(t,["Набор","Файлов","Пар","Версия 0.11","Версия 0.12"],true);
 for(const [name,g] of [["Прежние восемь",h],["Первая выборка",d],["Вторая · независимая",f]]){
   row(t,[name,fmt(g.n),g.refYes,g.prior.yes??0,g.overlaps]);
 }
 tag(p,"p","Первая проверка на "+fmt(d.n)+" проектах дала "+first.overlaps+" из "+first.refYes+" у обеих версий. После разбора этих пропусков первая выборка стала учебной. Последняя строка показывает результат на новых данных после фиксации кода.");
 tag(p,"p","Во второй выборке оба вида таблиц есть в "+fmt(f.withBoth)+" файлах. Независимый разбор подтвердил "+f.refYes+" пар в "+f.eligibleFiles+" файлах. Ещё "+fmt(f.references.unclear??0)+" сочетаний оказались неоднозначными. Из них Replay связал "+(f.current.unclear??0)+".");
 tag(p,"h2","Длинные цепочки");
 tag(p,"p","Порог — четыре перехода между выводами, включая текстовые ячейки. В первой выборке обе версии нашли одну из трёх таких пар. Во второй независимая проверка не подтвердила ни одной длинной пары. По этим данным рост на длинных цепочках оценить нельзя.");
 tag(p,"h2","Как исключали повторы");
 tag(p,"p","Взяли по одному исходному файлу на каждый новый публичный проект, исключили форки, прежние репозитории и одинаковые Git-объекты. Сравнили нормализованный код без комментариев, пробелов, имён переменных и конкретных значений. Убрали и близкие копии, у которых сходство по Жаккару для троек инструкций не ниже 80 %.");
 const groups=table(p);
 row(groups,["Выборка","Кандидаты","Копии","Близкие","Нет кода / JSON","Осталось"],true);
 for(const [name,sel] of [["Первая",selection.first],["Вторая",selection.last]])row(groups,[name,fmt(sel.submitted),sel.excluded.exactCode??0,sel.excluded.nearCode??0,sel.excluded.unavailable??0,fmt(sel.kept)]);
 tag(p,"p","В выборки входят найденные по тематическим запросам проекты. Доля найденных пар относится только к ним. Порог сходства не исключает все возможные переработки одного урока. Код ноутбуков не исполнялся. Никаких дополнительных ячеек в исходные файлы не добавляли.");
 tag(p,"h2","Регрессионная проверка");
 tag(p,"p","Отдельно проверены "+fmt(a.n)+" старых файлов, включая прежние восемь пар. Число подтверждённых межъячеечных связей изменилось с "+a.prior.yes+" до "+a.overlaps+". Ещё "+(a.current.unclear??0)+" автоматических связей независимая проверка не смогла классифицировать.");
 const links=tag(p,"div",null,"choices");
 for(const [name,id] of [["Выборка",summary.freeze],["Сравнение версий",summary.ci],["DeerFlow CI",summary.host]])
   link(links,name+" ↗","https://github.com/jabrailkhalil/deer-flow/actions/runs/"+id);
 for(const e of meta.lessons)caseRow($("long"),e);
}
async function workspace(e,rev){
 const host=$("workspace");
 const root=host.shadowRoot??host.attachShadow({mode:"open"});
 root.replaceChildren();
 controller=new AbortController();
 const target=tag(root,"div");
 plugin.surfaces[0].mount(target,{locale:"en-US",signal:controller.signal});
 $("back").href=e?route(e):"#trace";
 $("context").textContent=e?"Источник — "+e.repo+". Загружаю оригинал…":"Выбери один файл для проверки таблиц или два файла для сравнения запусков. Файлы читаются в браузере.";
 if(!e)return;
 const bytes=await projectBytes(e);if(rev!==seq)return;
 const input=target.querySelector("input[data-pick=first]"),dt=new DataTransfer();
 dt.items.add(new File([bytes],e.path.split("/").pop(),{type:"application/x-ipynb+json"}));
 input.files=dt.files;input.dispatchEvent(new Event("change"));
 target.querySelector("[data-action=single]").click();
 $("context").textContent=e.repo+"　·　матрица #"+e.m+"　·　отчёт #"+e.r+"　·　SHA-256 совпадает";
}
async function render(){
 controller?.abort();controller=null;
 const rev=++seq;
 const [part,id]=location.hash.slice(1).split("/");
 const current=["trace","audit","study","own"].includes(part)?part:"trace";
 for(const n of document.querySelectorAll("main>section"))n.hidden=n.id!==current;
 for(const n of document.querySelectorAll("nav a"))n.setAttribute("aria-current",String(n.hash==="#"+current));
 window.scrollTo(0,0);
 $("alert").hidden=true;
 const e=lookup(id);
 if(current==="own")await workspace(e,rev);
 if(current==="trace")await renderTrace(e??lookup("season21"),rev);
 if(current==="audit")audit();
 if(current==="study")study();
}
function error(err){
 $("alert").hidden=false;$("alert").textContent="Не удалось сверить файл с данными проверки. Обнови страницу.";
 console.error(err);
}
try{
 [meta,summary,verified]=await Promise.all(["selection","study12","verification"].map(k=>fetch("/"+k+".json").then(r=>r.json())));
 all=[...meta.notes,...meta.lessons];
 $("total").textContent=fmt(summary.dev.n+summary.test.n);
 window.addEventListener("hashchange",()=>render().catch(error));
 await render();
}catch(err){error(err)}
