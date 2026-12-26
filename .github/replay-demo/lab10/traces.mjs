import {review,compare} from "/assets/single.mjs";
const $=id=>document.getElementById(id);
function tag(parent,type,text,cls){
 const node=document.createElement(type);
 if(text!=null)node.textContent=text;
 if(cls)node.className=cls;
 parent.append(node);return node;
}
function anchor(parent,r){
 const a=tag(parent,"a",r.repo+" ↗");
 a.href=r.url;a.rel="noreferrer";a.target="_blank";
}
const rowId=r=>r.group+"-"+r.index;
const join=x=>Array.isArray(x)?x.join(""):x;
const num=x=>Number(x).toLocaleString("ru-RU");
const fmt=x=>String(x??"—").replace(".",",");
const isPair=(p,m,r)=>p.matrixCell===m && p.reportCell===r;
const matches=(p,m,r)=>p.m===m && p.r===r;
const scenarios=[
 {key:"defer-8",name:"Две выборки",m:26,r:31,start:25,
  note:"Ячейка 27 содержит матрицу для обучения. Для отчёта нужна валидационная выборка. Между таблицами есть пояснения на японском и импорт метрики."},
 {key:"delayed-2",name:"График и F1",m:11,r:10,
  note:"Сначала напечатаны accuracy, макро-F1 и отчёт. Затем идут матрица и график. Replay сверяет числа из текста и не извлекает значения из PNG."},
 {key:"warn-50",name:"Предупреждение",m:12,r:13,
  note:"Модель ни разу не выбрала второй класс. sklearn предупредил об этом до и после отчёта. Для этого класса precision не определена."},
 {key:"delayed-15",name:"Имена классов",m:14,r:12,
  note:"В отчёте указаны названия классов, а в матрице их нет. Replay проверяет допустимые перестановки строк и учитывает округление."},
 {key:"arrays-32",name:"Повтор запуска",m:18,r:19,
  note:"Номера выполнения 14 и 15 встречаются в двух местах. Даже если числа подходят, порядок вычислений неоднозначен."},
 {key:"multi-23",name:"Лишняя пара",m:23,r:22,
  note:"Обе таблицы уже напечатаны вместе в ячейке 22. Матрицу из 23-й нельзя автоматически привязать к тому же отчёту повторно."}
];
// A changed copy keeps the original notebook's two table outputs intact.
// Insert plain cells before the final import; leave all originals in order.
function experiment(book,ex,span,broken){
 let {m,r,start}=ex;
 if(!span && !broken)return {copy:book,m,r};
 const copy=structuredClone(book),delta=span?span-(r-start):0;
 const index=29;
 const order=copy.cells[index].execution_count;
 let seq=order;
 const extra=Array.from({length:delta},(_,i)=>{
   const basic={metadata:{},id:"tr-insert-"+i};
   if(i%3===2)return {...basic,cell_type:"markdown",source:"## Classification metrics"};
   const source=i%3===0?"from sklearn.metrics import accuracy_score":"sample_score_"+i+" = accuracy_score(y_val, y_val_pred)";
   return {...basic,cell_type:"code",outputs:[],source,execution_count:seq++};
 });
 for(const c of copy.cells)if(c.cell_type==="code" && c.execution_count>=order){
   c.execution_count+=seq-order;
   for(const o of c.outputs||[])if(o.output_type==="execute_result")o.execution_count+=seq-order;
 }
 copy.cells.splice(index,0,...extra);r+=delta;
 if(broken)copy.cells[r-2].source=join(copy.cells[r-2].source).trimEnd()+"\ny_val_pred = y_train_pred";
 return {copy,m,r};
}
function tile(parent,n,title){
 const box=tag(parent,"div",null,"tr-box");
 const head=tag(box,"div",null,"tr-label");
 tag(head,"span",title);tag(head,"b","["+n+"]");
 return box;
}
function table(parent,block){
 const grid=tag(parent,"div",null,"tr-heat");
 grid.style.setProperty("--n",block.n);
 grid.setAttribute("aria-label","Матрица ошибок");
 for(const [i,row] of block.matrix.entries())for(const [j,n] of row.entries()){
   const el=tag(grid,"b",num(n),i===j?"diag":"err");
   const rate=n/row.reduce((a,b)=>a+b,0);
   el.style.setProperty("--level",rate);
   el.title="Строка "+(i+1)+", столбец "+(j+1);
 }
}
function sourceLine(host,text){
 const pre=tag(host,"pre");
 for(const chunk of text.slice(0,2000).split(/(\b(?:y_train_pred|y_train|y_val_pred|y_val|confusion_matrix|classification_report|accuracy_score|cm_t|cm|print|from|import)\b)/g)){
   if(/^(?:y_val_pred|y_val|cm)$/.test(chunk))tag(pre,"mark",chunk);
   else if(/^(?:y_train_pred|y_train|cm_t)$/.test(chunk))tag(pre,"mark",chunk,"distractor");
   else if(/^(?:confusion_matrix|classification_report|accuracy_score|from|import|print)$/.test(chunk))tag(pre,"b",chunk);
   else pre.append(chunk);
 }
}
function timeline(parent,copy,start,end,broken){
 const timeline=tag(parent,"div",null,"tr-timeline");
 timeline.setAttribute("aria-label","Ход вычислений");
 for(let i=start;i<=end;i++){
   const cell=copy.cells[i-1];
   const state=i===start||i===start+1||i===end?"main":i===end-1&&broken?"cut":i===start+2?"other":
     cell.cell_type==="code"?"step":"md";
   const node=tag(timeline,"button",String(i),state);
   node.setAttribute("aria-label","Ячейка "+i);
   node.title="Ячейка "+i+" · "+join(cell.source).slice(0,110);
   node.onclick=()=>{$("tr-sources").open=true;$("tr-line-"+i).focus()};
 }
}
function render(ex,row,book,span,broken){
 const {m,r,copy}=experiment(book,ex,span,broken);
 const start=ex.start||Math.min(m,r),end=Math.max(m,r),main=!!ex.start;
 const x=review(copy),M=x.matrices.find(z=>z.cell===m),R=x.reports.find(z=>z.cell===r);
 const valid=x.checked.find(p=>isPair(p,m,r));
 const verdict=compare(M,R);
 if(!verdict)throw Error("Missing table");
 const stopped=main&&(broken||span>24);
 const expected=!stopped && row.checked.some(p=>matches(p,ex.m,ex.r));
 if(expected!==!!valid)throw Error("Unexpected link verdict");
 const root=$("tr-case"),top=$("tr-file");
 top.replaceChildren();anchor(top,row);
 tag(top,"span",broken||span?"Изменённая копия":"Исходный .ipynb","tr-filetype");
 root.replaceChildren();root.dataset.link=valid?"verified":"review";
 const strip=tag(root,"div",null,"tr-strip");
 const status=valid?(valid.link.warning?"Частичная сверка":"Связь найдена"):stopped?"Связь разорвана":"Нужна проверка";
 tag(strip,"strong",status);
 const reason=main?(broken?"Подмена в ячейке "+(r-1):span>24?"Лимит в 24 перехода превышен":
    "Ячейка 25 вычисляет матрицу для y_val_pred") :
   valid?.link.figure?"Проверены числа перед графиком":valid?.link.warning?"Нет прогнозов для класса 1":
   valid?"Сохранены оба названия классов":ex.key==="arrays-32"?"Повторяются номера запусков":"Отчёт уже связан в ячейке 22";
 tag(strip,"span",reason);
 const body=tag(root,"div",null,"tr-body");
 const left=tile(body,m,"Матрица");
 table(left,M);
 tag(left,"small",num(verdict.correct)+" из "+num(verdict.total)+" верно");
 const center=tag(body,"div",null,"tr-logic");
 const a=tag(center,"div",null,"tr-pass");
 tag(a,"b",valid?(m<r?m+" → "+r:r+" → "+m):m+" × "+r);
 const secondary=main?(broken?"y_val_pred = y_train_pred":span>24?"25 переходов":
    "y_val  ·  y_val_pred"):valid?valid.link.actual+"  ·  "+valid.link.predicted:"Без автосвязи";
 tag(a,"code",secondary);
 tag(center,"div",!valid?"Числа не доказывают связь":valid.link.warning?"precision не определена":
    valid.conflict?"Нашлось расхождение":"Согласуется с отчётом","tr-caption");
 const right=tile(body,r,"Отчёт");
 const grid=tag(right,"div",null,"tr-report");
 for(const v of ["Класс","Recall","Размер"])tag(grid,"small",v);
 for(const line of R.rows.slice(0,4)){
   tag(grid,"code",line.label);tag(grid,"b",fmt(line.recall));tag(grid,"span",num(line.support));
 }
 tag(right,"small",R.accuracy!=null?"Accuracy  "+fmt(R.accuracy):"Без строки accuracy");
 if(main){
   timeline(root,copy,start,end,broken);
   const detail=tag(root,"div",null,"tr-caption tr-sequence");
   tag(detail,"span","25 · расчёт");tag(detail,"span","27 · другая выборка","other");
   tag(detail,"span",r+" · отчёт");
 }
 $("tr-note").textContent=broken?"Результаты те же. В копии перед отчётом переменная y_val_pred заменена на тренировочный прогноз. Replay остановил связывание.":
  span?"Удлинённая копия исходного ноутбука. Добавлены только импорты, чтение метрик и заголовки. Обе таблицы сохранены без изменений.":ex.note;
 const source=$("tr-lines");source.replaceChildren();
 for(let i=start;i<=end;i++){
   const c=copy.cells[i-1];
   const block=tag(source,"div",null,"tr-src");
   block.tabIndex=-1;block.id="tr-line-"+i;
   tag(block,"b","["+i+"] "+(c.cell_type==="code"?"№ "+(c.execution_count??"—"):"Текст"));
   sourceLine(block,join(c.source)||"");
 }
 $("tr-change").disabled=span>24;
 $("tr-change").textContent=broken?"Вернуть прогноз":"Подменить прогноз";
 $("tr-change").setAttribute("aria-pressed",String(broken));
 $("tr-change").hidden=!main;$("tr-length").hidden=!main;
 document.querySelector("#tr-proof .tr-controls").hidden=!main;
 $("tr-live").textContent=broken||span?"Открыть копию в Replay →":"Открыть в Replay →";
 return span||broken?copy:null;
}
function total(parent,number,label){
 const d=tag(parent,"div");tag(d,"b",number);tag(d,"span",label);
}
function report(data,available,open){
 const {fresh:f,held:h,prior:p}=data;
 const root=$("tr-totals");
 total(root,"11 из 14","Прежние пропуски устранены");
 total(root,f.before+" → "+f.auto,"Файлов с автосверкой из "+f.n);
 total(root,f.crossVerdict.yes+" из "+f.crossCandidate.yes,"Найдено подтверждённых пар");
 total(root,(f.crossVerdict.no||0)+" из "+f.crossCandidate.no,"Ложные связи на контроле");
 const archive=$("tr-cases");
 tag(archive,"p","Раньше находили 50 из 64 подтверждённых пар. Теперь "+p.crossVerdict.yes+". Все 14 случаев проверены на тех же версиях ноутбуков.");
 for(const ex of data.missed){
   const row=data.rows.find(r=>rowId(r)===ex.key);
   const item=tag(archive,"div",null,"tr-miss");
   tag(item,"b",ex.m+" / "+ex.r,ex.found?"yes":"defer");
   const def=tag(item,"div");
   anchor(def,row);tag(def,"p",ex.description);
   if(available.has(row.blob))tag(item,"button","Открыть","border").onclick=()=>open(row);
 }
 const host=$("tr-audit");
 tag(host,"p","На проект приходится один сохранённый .ipynb. Для каждой версии Replay использовали одинаковые файлы. Неподдерживаемые форматы и пустые результаты тоже входят в знаменатель. Поиск по sklearn смещает выборку в сторону классификации.");
 const wrap=tag(host,"div",null,"tr-table");
 const stats=tag(wrap,"table"),hdr=tag(stats,"tr");
 for(const label of ["Проекты","Файлы 0.9","Файлы 0.10","Пары¹","Ошибки²"])tag(hdr,"th",label);
 for(const [name,x] of [["Прежние 480",p],["Новые "+f.n,f],["Из них отложены "+h.n,h],["Последние 240",data.last]]){
   const tr=tag(stats,"tr");
   for(const v of [name,x.before,x.auto,x.crossVerdict.yes+" / "+x.crossCandidate.yes,(x.crossVerdict.no||0)+" / "+x.crossCandidate.no])tag(tr,"td",v);
 }
 tag(host,"p","¹ Связи между разными ячейками по независимому статическому разбору Python. Из "+f.crossPairs+" автосвязей в новых файлах "+f.crossVerdict.unclear+" остаются без подтверждения порядка запуска. Они показаны с предупреждением и не входят в "+f.crossVerdict.yes+" подтверждённых. Ещё "+(f.crossCandidate.yes-f.crossVerdict.yes)+" подтверждённых пар программа пропустила.");
 tag(host,"p","² На "+f.crossCandidate.no+" парах с разными входами или запусками искали ложные связи. Неоднозначные примеры не считаем отрицательными. Два агента независимо оценили "+data.audit.count+" пар по коду без доступа к ответам Replay. Их оценки совпали в "+data.audit.agree+" случаях.");
 tag(host,"p","В исходных файлах самая длинная найденная цепочка охватывает 7 ячеек. На изменённых копиях проверили 8, 12 и 24 перехода с сохранением и подменой входа. Пройдено "+(f.longTrials-f.longControlErrors)+" из "+f.longTrials+" таких проверок. Копии исключены из числа проектов.");
 tag(host,"p","Сборка "+data.revision.slice(0,8)+" · Ввод и результаты читаются как текст. Состояние работающего ядра и подлинность сохранённых результатов подтвердить нельзя.");
 library(data.rows,available,open);
}
function library(rows,available,open){
 const catalog=$("tr-catalog");
 const filters=[["С новыми связями",r=>r.checked.some(p=>p.added && p.m!==p.r)],
   ["Между ячейками",r=>r.checked.some(p=>p.m!==p.r)],["Неоднозначный порядок",r=>r.checked.some(p=>p.label==="unclear")],
   ["Есть пропуск",r=>r.refs.some(a=>a.m!==a.r&&a.label==="yes"&&!r.checked.some(p=>matches(p,a.m,a.r)))],
   ["Все проекты",()=>true]];
 const select=tag(catalog,"select"),files=tag(catalog,"select"),detail=tag(catalog,"div");
 select.setAttribute("aria-label","Тип проекта");files.setAttribute("aria-label","Название проекта");
 for(const [name] of filters)tag(select,"option",name);
 let shown=[];
 function item(){
  const row=shown[files.selectedIndex];
  detail.replaceChildren();if(!row)return;
  anchor(detail,row);
  const links=row.checked.map(p=>p.m+" / "+p.r+(p.label==="unclear"?" (?)":""));
  tag(detail,"p",links.length?"Матрица / отчёт · "+links.join(", "):"Автоматических пар нет");
  if(available.has(row.blob))tag(detail,"button","Открыть в Replay","border").onclick=()=>open(row);
 }
 function change(){
  shown=rows.filter(filters[select.selectedIndex][1]).sort((a,b)=>a.repo.localeCompare(b.repo));
  files.replaceChildren();for(const r of shown)tag(files,"option",r.repo+" · "+r.path.split("/").pop());
  item();
 }
 select.onchange=change;files.onchange=item;change();
}
export async function traces(data,available,read,open){
 report(data,available,open);
 let generation=0,book,row,ex,span=0,broken=false;
 const choices=scenarios.map(({name},i)=>{
   const b=tag($("tr-options"),"button",name);b.onclick=()=>load(i);return b;
 });
 const lengths=[0,8,12,24,25];
 tag($("tr-length"),"span","Переходы");
 const buttons=lengths.map(value=>{
  const b=tag($("tr-length"),"button",value?String(value):"Оригинал");
  b.title=value?value+" переходов между ячейками":"Без дополнительных ячеек";
  b.onclick=()=>{span=value;broken=false;draw()};return b;
 });
 function draw(){
  buttons.forEach((b,i)=>b.setAttribute("aria-pressed",String(span===lengths[i])));
  const copy=render(ex,row,book,span,broken);
  $("tr-live").onclick=()=>open(row,copy);
  $("tr-live").hidden=false;
 }
 $("tr-change").onclick=()=>{broken=!broken;draw()};
 async function load(i){
  const n=++generation;
  choices.forEach((b,j)=>b.setAttribute("aria-pressed",String(i===j)));
  $("tr-live").hidden=true;$("tr-sources").open=false;
  document.querySelector("#tr-proof .tr-controls").hidden=true;
  const next=scenarios[i],entry=data.rows.find(r=>rowId(r)===next.key);
  try{
   if(!available.has(entry.blob))throw Error("No saved file");
   const parsed=await read(entry);
   if(n!==generation)return;
   ex=next;book=parsed;row=entry;span=0;broken=false;
   draw();
  }catch{
   if(n!==generation)return;
   $("tr-case").replaceChildren();$("tr-file").replaceChildren();$("tr-lines").replaceChildren();
   anchor($("tr-file"),entry);$("tr-note").textContent="Файл недоступен или проверка данных не прошла.";
  }
 }
 await load(0);
}
