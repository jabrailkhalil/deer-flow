import {review,compare} from "/assets/single.mjs";

const el=id=>document.getElementById(id);
const join=value=>Array.isArray(value)?value.join(""):value;
const num=value=>Number(value).toLocaleString("ru-RU");
const fmt=value=>value==null?"—":String(value).replace(".",",");
function make(parent,tag,text="",className=""){
  const n=document.createElement(tag);
  if(className)n.className=className;
  n.textContent=text;parent.append(n);
  return n;
}
function link(parent,r){
  const n=make(parent,"a",r.repo);
  n.href=r.url;n.rel="noreferrer";n.target="_blank";
}
function score(parent,prior,current,den,unit){
  const d=make(parent,"div");
  if(prior!=null){make(d,"strong",prior);make(d,"i","→");}
  make(d,"b",current);
  if(den!=null)make(d,"strong"," / "+num(den));
  make(d,"span",unit);
}
const examples=[
  {id:"arrays-47",name:"Две модели",cells:[20,21,22,23],names:["AdaBoost","Gradient Boosting"],vars:["adaboost_test_preds","gbt_clf_test_preds"],
   desc:"В файле сначала идут две матрицы, затем два отчёта. Попробуй заменить переменную в ячейке 22, оставив все числа прежними."},
  {id:"splits-29",name:"Ложное совпадение",cells:[14,15,16,17],names:["Первый запуск"],vars:["y_pred"],
   desc:"Отчёт первого запуска находится в ячейке 15. Для проверки мы выбрали отчёт другого запуска из ячейки 17."},
  {id:"baseline-150",name:"Общий источник",cells:[9,10,11],names:["Iris"],vars:["y_pred"],
   desc:"Ячейка 9 вычисляет обе таблицы. Ячейки 10 и 11 только печатают результаты. Это пример из прежней выборки."},
  {id:"named-52",name:"Сначала отчёт",cells:[27,28,29],names:["MLP"],vars:["y_pred"],
   desc:"В ячейке 28 импортируется confusion_matrix. Выполнения 49, 50 и 51 идут подряд. Прогнозы между таблицами не менялись."},
  {id:"cells-44",name:"Округление",cells:[22,23,35,36],names:["Первый запуск","Второй запуск"],vars:["y_pred","y_pred"],
   desc:"Две разные матрицы дают 0,99 после округления. Обе записи используют одинаковое имя y_pred. Переменную между запусками вычислили заново."}
];
function part(where,n,kind){
  const cell=make(where,"div","","lk-cell");
  const line=make(cell,"div","","lk-line");
  make(line,"span","["+n+"]","lk-pill");make(line,"span",kind,"lk-kind");
  return cell;
}
function traceRow(host,p,n,pred,mat,stop=false,reason=""){
  const row=make(host,"div","","lk-row"+(n===1?" alt":"")+(stop?" cut":""));
  const c=part(row,p.m,"Матрица");
  const s=make(c,"div","","lk-stage");
  if(mat?.length===2){
    const heat=make(s,"div","","lk-heat");
    heat.setAttribute("aria-label","Матрица ошибок");
    for(const v of mat.flat())make(heat,"span",num(v));
  }
  const id=make(s,"div","","lk-identity");
  make(id,"div",pred,"lk-var");
  make(id,"small",num(p.correct)+" из "+num(p.total)+" верно");
  const way=make(row,"div","","lk-way");
  make(way,"strong",stop?"Нет связи":p.m+" → "+p.r);
  make(way,"i");
  make(way,"small",reason||"Совпали входы");
  const t=part(row,p.r,"Отчёт");
  const acc=make(t,"div","","lk-acc");
  make(acc,"b",fmt(p.reportAccuracy));
  const what=make(acc,"div","","lk-identity");
  make(what,"div",stop&&n===0&&pred!=="y_pred"?"other_preds":pred,"lk-var");
  make(what,"small",stop?"Отдельный результат":"Точность в отчёте");
}
function sourceLines(d,book,ex){
 const details=make(d,"details");
 make(details,"summary","Код ячеек в порядке файла");
 for(const n of ex.cells){
   const c=book.cells[n-1];
   const box=make(details,"div","","lk-script");
   make(box,"b","Ячейка "+n+(c.cell_type==="code"?" · In ["+c.execution_count+"]":" · Markdown"));
   const pre=make(box,"pre");
   const terms=new Set([...ex.vars,"other_preds","conf_matrix","class_report"]);
   for(const chunk of join(c.source).slice(0,2000).split(/(\b[A-Za-z_]\w*\b)/)){
     if(terms.has(chunk))make(pre,"mark",chunk);else pre.append(document.createTextNode(chunk));
   }
 }
}
function draw(ex,record,original,edit){
 const root=el("proof"),box=document.createDocumentFragment();
 const head=make(box,"div","","lk-meta");
 link(head,record);
 make(head,"span",edit?"Контрольный пример · изменена копия":original?"Проверено в браузере":"Сохранённый результат",edit?"edited":"");
 const lines=make(box,"div","","lk-flow");
 const neg=ex.id==="splits-29",multi=ex.id==="arrays-47",producer=ex.id==="baseline-150";
 const book=edit?structuredClone(original):original;
 if(edit){
   const cell=book.cells[21];
   cell.source=join(cell.source).replace(/\badaboost_test_preds\b/g,"other_preds");
 }
 const result=book?review(book):null;
 if(result&&!edit){
   const actual=result.checked.map(p=>[p.matrixCell,p.reportCell,p.correct,p.total,p.reportAccuracy,p.conflict]);
   const expected=record.checked.map(p=>[p.m,p.r,p.correct,p.total,p.reportAccuracy,p.conflict]);
   if(JSON.stringify(actual)!==JSON.stringify(expected))throw Error("Evidence mismatch");
 }
 const pairs=neg?[{m:14,r:17,correct:10556,total:14783,reportAccuracy:"0.71"}]:record.checked;
 let kept=0;
 for(const [i,p] of pairs.entries()){
   const found=result?.checked.find(q=>q.matrixCell===p.m&&q.reportCell===p.r);
   const paired=book?Boolean(found):!neg;
   const matrix=result?.matrices.find(m=>m.cell===p.m);
   if(paired)kept++;
   if(neg&&result){
     const report=result.reports.find(t=>t.cell===p.r),v=compare(matrix,report);
     if(!v||v.conflict||v.correct!==p.correct||v.total!==p.total||v.reportAccuracy!==p.reportAccuracy||paired)throw Error("Negative control changed");
   }
   const name=ex.names[i]||"";
   const why=neg?"Новый прогноз":!paired?"Другой вход":producer?"Из ячейки 9":name;
   traceRow(lines,p,i,found?.link.predicted||ex.vars[i],matrix?.matrix,!paired,why);
 }
 if(edit&&(kept!==1||result.checked[0].matrixCell!==21))throw Error("Perturbation control");
 const footer=make(box,"div","","lk-foot"+(edit||neg?" warn":""));
 const verdict=neg?"Числа совместимы, но в ячейке 17 другая модель заново вычислила y_pred. Replay оставил пару 14 и 17 без связи.":
   edit?"Осталась одна связь. Числа не меняли, но отчёт 22 получил other_preds вместо adaboost_test_preds.":
   multi?"Общий y_test, разные прогнозы. Replay связал каждую матрицу с отчётом её модели.":
   producer?"Обе переменные прослеживаются до ячейки 9. Все 30 прогнозов совпали с метками.":
   ex.id==="cells-44"?"При одинаковой точности во второй матрице на 38 верных ответов больше.":
   "Порядок таблиц обратный. В матрице 521 верный ответ из 540, что согласуется с точностью 0,96.";
 make(footer,"span",verdict);
 if(multi&&book){
   make(footer,"button",edit?"Вернуть оригинал":"Подменить прогноз").onclick=()=>draw(ex,record,original,!edit);
 }
 if(book)sourceLines(box,book,ex);
 else make(box,"p","Файл не загружен. Как восстановить исходник, описано в инструкции к архиву.","lk-missing");
 root.replaceChildren(box);
 el("lk-desc").textContent=ex.desc;
 el("lk-live").hidden=!book;
 el("lk-live").textContent=edit?"Открыть оригинал →":"Открыть в Replay →";
}
function evidence(d){
 const host=el("lk-stats");
 const wrap=make(host,"div","","lk-scroll");
 const table=make(wrap,"table","","stats");
 const line=(values,tag="td")=>{
   const tr=make(table,"tr");for(const v of values)make(tr,tag,v);
 };
 line(["Проекты","Авто 0.8 → 0.9","Связи между ячейками","Ошибочно приняты","Пропущены"],"th");
 for(const [name,r] of [["Прежние",d.old],["Разработка",d.tuned],["Отложенные",d.held],["Все новые",d.fresh]]){
  line([name+" · "+r.n,r.before+" → "+r.auto,r.oldCrossPairs+" → "+r.crossPairs,
   (r.crossVerdict.no||0)+" / "+r.crossCandidate.no,
   (r.crossCandidate.yes-r.crossVerdict.yes)+" / "+r.crossCandidate.yes]);
 }
 const f=d.fresh;
 make(host,"p","«Авто» означает, что в файле автоматически проверена хотя бы одна пара. Учитываются и пары внутри ячейки. Остальные столбцы относятся только к разным ячейкам. Каждый файл взят из отдельного публичного репозитория. Проекты искали по именам функций, поэтому это целевая выборка.");
 make(host,"p","Из "+f.crossPairs+" новых связей "+(f.crossPairs-f.gapPairs)+" идут между соседними ячейками, "+f.gapPairs+" проходят через промежуточную. Проверка по синтаксису Python подтвердила "+f.crossCandidate.yes+" подходящие пары. Ещё "+num(f.crossCandidate.unclear)+" сочетаний не удалось однозначно оценить, и они не вошли в расчёт ошибок.");
 make(host,"p","В "+d.negativeBooks+" новых проектах проверили "+f.crossCandidate.no+" неподходящую пару. В них менялись прогнозы или метки. Даже полное совпадение напечатанных метрик не доказывает общность запуска. В прежней выборке у двух принятых пар независимый анализ кода не дал однозначного результата.");
 make(host,"p","На 360 файлах изучали пропуски. Последние 120 проектов проверили после фиксации кода. Отдельно в "+f.trials+" копиях меняли порядок выполнения, подставляли новые прогнозы, заголовок другого набора или нейтральный заголовок. Все проверки прошли. Код ноутбуков не запускался.");
 make(host,"p","Два агента независимо проверили по коду 278 однозначных пар из новых проектов, не видя решений Replay. Это проверка сохранённых вызовов. Она не позволяет восстановить состояние ядра. Схожие учебные проекты могут использовать общие данные.");
}
function library(data,available,open){
 const root=el("lk-files");
 const inputs=make(root,"div","","lk-file-model");
 const choice=make(inputs,"select"),files=make(inputs,"select");
 choice.setAttribute("aria-label","Фильтр проектов");files.setAttribute("aria-label","Проект");
 const info=make(root,"div","","lk-block");
 const filters=[
  ["Разные ячейки",r=>r.checked.some(x=>x.m!==x.r)],
  ["Проверка отказов",r=>r.refs.some(x=>x.label==="no")],
  ["Пропуски",r=>r.refs.some(x=>x.label==="yes"&&x.m!==x.r&&!r.checked.some(p=>p.m===x.m&&p.r===x.r))],
  ["Последние 120",r=>["multi","holdout"].includes(r.group)],
  ["Новые 480",r=>r.group!=="baseline"],["Прежние 180",r=>r.group==="baseline"]
 ];
 for(const [caption] of filters)make(choice,"option",caption);
 let rows=[];
 function item(){
  const r=rows[files.selectedIndex];
  info.replaceChildren();
  if(!r)return;
  const text=make(info,"div");link(text,r);
  const c=r.checked.map(p=>p.m+" → "+p.r).join(", ");
  make(text,"p",c?"Матрица → отчёт · "+c:"Автоматических пар нет");
  const reject=r.refs.filter(p=>p.label==="no");
  if(reject.length)make(text,"p","Разные входы · "+reject.slice(0,5).map(p=>p.m+" и "+p.r).join(", ")+(reject.length>5?" …":""));
  if(available.has(r.blob))make(info,"button","Открыть в Replay","border").onclick=()=>open(r);
 }
 function change(){
   rows=data.rows.filter(filters[choice.selectedIndex][1]).sort((a,b)=>a.repo.localeCompare(b.repo));
   files.replaceChildren();
   for(const r of rows)make(files,"option",r.repo+" · "+r.path.split("/").pop());
   item();
 }
 choice.onchange=change;files.onchange=item;change();
}
export async function linksUI(data,available,read,open){
 const numbers=el("link-totals"),{old,fresh}=data;
 score(numbers,old.before,old.auto,old.n,"Прежние проекты · авто");
 score(numbers,fresh.before,fresh.auto,fresh.n,"Новые проекты · авто");
 score(numbers,fresh.oldCrossPairs,fresh.crossPairs,null,"Связи между ячейками¹");
 score(numbers,null,fresh.crossVerdict.no||0,fresh.crossCandidate.no,"Ложные связи¹");
 const choices=el("lk-choices");
 const opts=examples.map(ex=>make(choices,"button",ex.name));
 let rev=0;
 async function show(i){
   const ex=examples[i],r=data.rows.find(row=>row.group+"-"+row.index===ex.id);
   const serial=++rev;
   for(const [index,b] of opts.entries())b.setAttribute("aria-pressed",String(index===i));
   try{
     const book=available.has(r.blob)?await read(r):null;
     if(rev!==serial)return;
     draw(ex,r,book,false);
     el("lk-live").onclick=()=>open(r);
   }catch{
     if(rev!==serial)return;
     el("proof").replaceChildren();
     make(el("proof"),"p","Проверить оригинал не удалось. Файл или результат изменился.","lk-missing");
     el("lk-live").hidden=true;el("lk-desc").textContent="";
   }
 }
 opts.forEach((b,i)=>b.onclick=()=>show(i));
 const caption=make(el("lk-research").parentElement,"p","¹ На 480 новых проектах. Из 64 подходящих пар в разных ячейках пропущено 14.","lk-caption");
 el("lk-research").before(caption);
 evidence(data);library(data,available,open);
 await show(0);
}
