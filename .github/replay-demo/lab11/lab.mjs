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
 ["set02-31","Округление"],["set10-56","Два класса"],["set07-32","Формулы"],["set02-2","Тепловая карта"],
 ["set02-20","Смена модели"],["mixed-22","Нет порядка"]
];
const state=e=>summary.states[e.id].state;
const title=e=>({linked:"Связано",missing:"Нет номеров",reused:"Повтор запуска",gap:"Разрыв",invalid:"Неверный номер"})[state(e)]??(e.verdict==="no"?"Разные данные":"Без связи");
const headCell=e=>Math.min(e.r,e.m),endCell=e=>Math.max(e.r,e.m);
const lookup=id=>all.find(e=>e.id===id)??all.find(e=>e.key===id);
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
  tag(title,"b","Ячейка "+i+ (i===m?" · матрица":i===r?" · отчёт":""));
  tag(title,"span",c.cell_type==="code"?"In ["+(c.execution_count??" ")+"]":c.cell_type);
  const src=join(c.source);tag(box,"pre",src.length>6000?src.slice(0,6000)+"…":src);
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
 const start=Math.min(headCell(e),...(hit?.link.origins??[]).map(o=>o.cell)),end=endCell(e);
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
  but.title=label+" · ячейка "+i+(c.cell_type==="code"?" · In ["+(c.execution_count??" ")+"]":"");
  but.setAttribute("aria-label",but.title);but.onclick=()=>focus(i);
 });
 const legend=tag(p,"div",null,"legend");
 for(const [kind,text] of [["code","Код"],["text","Пояснения"],["matrix","Матрица и отчёт"]])tag(legend,"span",text,kind);
 tag(legend,"small","Нажми номер, чтобы увидеть исходник");
}
function plural(n,a,b,c){return n%100>=11&&n%100<=14?c:n%10===1?a:[2,3,4].includes(n%10)?b:c}
function reportCard(p,m,r,e){
 const panel=tag(p,"div",null,"compare");
 const l=tag(panel,"div",null,"matrixbox"),h=tag(l,"h3","Матрица ошибок");
 tag(h,"small","#"+e.m);
 if(m?.n<=5){
  const grid=tag(l,"div",null,"matrix");
  grid.style.gridTemplateColumns="auto repeat("+m.n+",minmax(0,1fr))";
  tag(grid,"small","↓ / →");
  for(let i=0;i<m.n;i++)tag(grid,"small",String(i));
  for(let i=0;i<m.n;i++){
   tag(grid,"small",String(i));
   for(let j=0;j<m.n;j++){
    const block=tag(grid,"b",fmt(m.matrix[i][j]),i===j?"diagonal":"");
    block.title="Строка "+i+" · столбец "+j;
    if(e.key==="set02-31"&&i===1&&j===1)block.classList.add("key");
   }
  }
  tag(l,"small","↓ Строки　→ Столбцы","hint");
 }else tag(l,"pre",m?.raw??"Смотри исходник");
 const right=tag(panel,"div",null,"repbox");tag(tag(right,"h3","Отчёт по классам"),"small","#"+e.r);
 if(r){
  const t=table(right);row(t,["Класс","Precision","Recall","F1","Всего"],true);
  for(const s of r.rows){
   const tr=row(t,[s.label,s.precision,s.recall,s.f1,fmt(s.support)]);
   if(e.key==="set02-31"&&s.label==="1")tr.children[2].className="focus";
  }
  tag(right,"small",r.accuracy===null?"В отчёте нет отдельной строки accuracy":"Accuracy　"+r.accuracy,"hint");
 }else tag(right,"p","Вывод не распознан. Посмотри сохранённую ячейку.");
}
function numbers(e,hit){
 const check=verified.cases.find(x=>x.key===e.key&&x.m===e.m&&x.r===e.r);
 $("numbers").hidden=!check;
 $("numbers").open=false;
 if(!check)return;
 if(check.sha256!==e.sha256 || check.correct!==hit?.correct || check.total!==hit.total)throw Error("Count mismatch");
 const p=$("values");p.replaceChildren();
 $("math").textContent="Пересчёт по матрице · "+check.intermediate.length+" "+plural(check.intermediate.length,"значение","значения","значений");
 const kind={precision:"Precision",recall:"Recall",f1:"F1",correct:"Верно",accuracy:"Accuracy"};
 const t=table(p);
 row(t,["Ячейка","Показатель","Из матрицы","В файле"],true);
 for(const x of check.intermediate){
  const k=x.quantity;
  const value=x.class==null?(check.counts[k.toLowerCase()]??check[k]):check.classes[x.class][k];
  if(!Number.isFinite(value))throw Error("Bad field "+k);
  row(t,["#"+x.cell,(kind[k]??k)+(x.class==null?"":" · "+x.class),String(+value.toFixed(7)),x.display]);
 }
 tag(p,"p","В левой числовой колонке до семи знаков. Проверка учитывает точность печати. Для бинарных метрик положительным считается класс 1, если в коде не задан другой.","quiet");
}
async function renderTrace(e,rev){
 const target=$("evidence");target.replaceChildren();$("cases").replaceChildren();
 for(const [key,name] of examples){
  const button=link($("cases"),name,route(lookup(key)));
  if(key===e.key)button.setAttribute("aria-current","true");
 }
 if(!examples.some(([k])=>e.key===k))link($("cases"),"← Все случаи",meta.notes.includes(e)?"#audit":"#study");
 const bytes=await projectBytes(e);
 if(rev!==seq)return;
 const book=parse(bytes),proof=review(book);
 const match=p=>p.matrixCell===e.m&&p.reportCell===e.r;
 const hit=proof.checked.find(match);
 const observed=hit?"linked":proof.suggested.find(match)?.orderIssue||"held";
 if(observed!==state(e))throw Error("Local result differs from CI");
 target.dataset.example=e.id;target.dataset.state=observed;
 const file=tag(target,"div",null,"file");
 const info=tag(file,"div",null,"repo");
 link(info,e.repo+" ↗",e.url);
 tag(info,"small",e.path.split("/").pop()+"　·　"+e.blob.slice(0,8));
 badge(file,e);
 numbers(e,hit);
 chain(target,e,book,hit);
 const explanation=tag(target,"div",null,"insight");
 const title=e.key==="set02-31"?"Почему 0.00 не значит ноль":e.key==="set10-56"?"Два способа пересчитать верные ответы":e.key==="set07-32"?"От формулы к результату sklearn":e.key==="set02-2"?"Четыре числа из матрицы":e.verdict==="no"?"Одинаковые имена, разные предсказания":observed==="linked"?"Аргументы и порядок совпали":observed==="held"?"Не хватает доказательств":"Порядок не подтверждён";
 tag(explanation,"h2",title);tag(explanation,"p",e.ru);
 const m=proof.matrices.find(k=>k.cell===e.m),r=proof.reports.find(k=>k.cell===e.r);
 reportCard(target,m,r,e);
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
 tag(span,"small",e.key+"　/　"+e.m+" ↔ "+e.r);
 badge(span,e);
 const desc=tag(a,"div");
 tag(desc,"b",e.repo);tag(desc,"p",e.ru);
 tag(a,"span","→","arrow");
}
function audit(){
 const s=summary.notes;
 $("outcome").textContent="Из 24 пропусков теперь связаны "+s.linked+". В 8 случаях код или вывод остаются неоднозначными, ещё в одном повторяются номера запуска. Две прежние автосвязи без номеров теперь требуют подтверждения.";
 const choices={"Все":()=>true,"Восстановлены":e=>state(e)==="linked","Нужен порядок":e=>["missing","reused"].includes(state(e)),"Без связи":e=>state(e)==="held"};
 $("filters").replaceChildren();$("auditList").replaceChildren();
 for(const [name,fn] of Object.entries(choices)){
  const b=tag($("filters"),"button",name+" · "+meta.notes.filter(fn).length);
  b.setAttribute("aria-pressed",String(name===filter));
  b.onclick=()=>{filter=name;audit();$("filters").querySelector("[aria-pressed=true]").focus({preventScroll:true})};
 }
 for(const e of meta.notes.filter(choices[filter]))caseRow($("auditList"),e);
}
function study(){
 const p=$("stats");p.replaceChildren();$("long").replaceChildren();
 const {all:a,focus:f,held:h}=summary;
 const ts=tag(p,"div",null,"tiles");
 tile(ts,fmt(a.n),"исходных файлов");tile(ts,a.before+" → "+a.after,"связей между ячейками");tile(ts,a.far,"цепочек от 7 переходов");tile(ts,4,"разных цепочек по коду");
 tag(p,"h2","Что изменилось на тех же файлах");
 tag(p,"p","На прежних 840 файлах Replay подтверждает "+f.after+" из "+f.refYes+" пар, найденных независимым разбором Python. Раньше было 51 из 75 и ещё две пары без номеров. Теперь их выбирает читатель.");
 const t=table(p);
 row(t,["Набор","Файлов","До","Сейчас","Дальние"],true);
 for(const [i,s] of [["Прежние",summary.old],["Поиск примеров",summary.fresh],["Отложенные",h],["Все файлы",a]])row(t,[i,fmt(s.n),s.before,s.after,s.far]);
 tag(p,"p","В таблице учтены только связи между разными ячейками. Появилось "+a.added+" новых связей. У трёх прежних нет номеров выполнения, включая одну из более раннего набора. Они сняты с автоматической проверки.");
 tag(p,"h2","Насколько надёжны связи");
 tag(p,"p","Независимый разбор исходного кода подтвердил "+a.yes+" из "+a.after+" связей. Ещё "+a.unknown+" он оставил неопределёнными. Среди "+a.refNo+" отрицательных пар Replay не связал ни одной, хотя у "+a.compatibleNo+" числовые показатели совместимы. Это проверка конкретной выборки, а не оценка точности для любых ноутбуков.");
 tag(p,"p","Арифметика всех "+a.checked+" автоматических сравнений, включая пары внутри ячейки, сверена в Python. Для шести длинных цепочек отдельно пересчитаны "+verified.intermediateNumbers+" промежуточных значений. Совпадение чисел само по себе не доказывает, что автор правильно выбрал модель или порядок аргументов.");
 tag(p,"h2","Почему шесть цепочек дают четыре сценария");
 tag(p,"p","Между матрицей и отчётом 9, 9, 12, 13, 16 и 16 переходов по исходным ячейкам. Считаются код, Markdown и текстовые формулы. Номера запуска проверяются только у кода. Два файла с тепловой картой и два файла с результатами курса попарно совпали после разбора кода Python.");
 tag(p,"p","До запуска Replay выбрали 19 дальних пар по исходному коду и порядку выполнения. Из них у 15 совпадали входные переменные, иногда с несколькими конкурирующими таблицами. Replay связал 5 из этих 15. Все 4 пары с заменой предсказаний остались раздельными. В отложенной выборке есть ещё одна связь на 13 переходов. Она повторяет пример курса.");
 tag(p,"h2","Откуда данные");
 tag(p,"p","В каждом наборе по одному исходному файлу на репозиторий. Новые проекты найдены по именам функций sklearn и словам из учебных материалов. Отбор целевой. На 242 отложенных файлах Replay автоматически связал 2 пары, из них одну подтвердил общий анализатор и одну он оставил неопределённой. Из 8 положительных пар этого анализатора Replay распознал одну.");
 tag(p,"p","Проверены хеши Git и SHA-256. В обе версии переданы одни и те же байты. Ячейки не добавлялись, порядок запусков не менялся, ядро не запускалось. Из общего числа "+a.unsupported+" файла не подошли по формату или числу ячеек, ещё "+a.limit+" превысил лимит чтения. Они сохранены в знаменателе.");
 const links=tag(p,"div",null,"choices");for(const [k,n] of [["files","Сравнение версий"],["ci","Сборка и Chromium"],["samples","Поиск примеров"]])link(links,n+" ↗","https://github.com/jabrailkhalil/deer-flow/actions/runs/"+summary.runs[k]);
 link(links,"Шесть расчётов ↓","/verification.json").download="verified-six.json";
 link(links,"Данные ↓","/study11.json").download="study11.json";
 for(const e of [...meta.lessons].sort((a,b)=>(state(b)==="linked")-(state(a)==="linked")))caseRow($("long"),e);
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
 if(current==="trace")await renderTrace(e??lookup("set02-31"),rev);
 if(current==="audit")audit();
 if(current==="study")study();
}
function error(err){
 $("alert").hidden=false;$("alert").textContent="Не удалось сверить файл с данными проверки. Обнови страницу.";
 console.error(err);
}
try{
 [meta,summary,verified]=await Promise.all(["selection","study11","verification"].map(k=>fetch("/"+k+".json").then(r=>r.json())));
 all=[...meta.notes,...meta.lessons];
 $("total").textContent=fmt(summary.all.n);
 window.addEventListener("hashchange",()=>render().catch(error));
 await render();
}catch(err){error(err)}
