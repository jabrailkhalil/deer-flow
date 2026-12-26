const get=id=>document.getElementById(id);
function make(p,tag,text){
  const n=document.createElement(tag);p.append(n);
  if(text!=null)n.textContent=text;
  return n;
}
const nf=new Intl.NumberFormat("ru");
const num=x=>nf.format(x);
const categories={
  auto:["Автоматически","#08796d"],confirm:["С подтверждением","#5547c6"],choose:["Вручную","#a498f3"],
  report:["Только отчёт","#eaa348"],none:["Нет сверки","#dfe4ee"]
};
const mode=r=>r.mode!=="none"?r.mode:r.ranges?.length?"report":"none";
const rawLabels={old:"Прежние", "new-a":"Точные вызовы · A","new-b":"Точные вызовы · B",broad:"Широкий поиск",unseen:"Отложенные · вызовы","unseen-wide":"Отложенные · широкий поиск"};
const choices={old:"Прежние 36",new:"Новые 180",holdout:"Из них 72"};
const reason={
  format:"Не удалось прочитать файл как поддерживаемый ноутбук nbformat 4.",
  empty:"Нет сохранённых выводов. Можно проверить только после запуска и сохранения ячеек.",
  limited:"Достигнут предел размера. Автоматический вывод отключён.",
  other:"В сохранённых выводах нет полного отчёта и матрицы в поддерживаемом формате.",
  matrix:"Матрица есть, подходящего отчёта нет.",
  report:"Есть отчёт без отдельной строки accuracy. Считать по нему число верных ответов нельзя.",
  multiple:"Таблицы есть, но автоматическая связь и критерий одной пары в одной ячейке не выполнены."
};
function explain(r){
  if(mode(r)==="none")return reason[r.reason]??reason.other;
  if(mode(r)==="report"){
    const {n,cell,result:{minCorrect:lo,maxCorrect:hi,total}}=r.ranges[0];
    return "Ячейка "+cell+" · "+n+" кл. По округлённым accuracy и recall верных ответов "+
      (lo===hi?num(lo):"от "+num(lo)+" до "+num(hi))+" из "+num(total)+(r.matrices?". Матрицу нужно выбрать отдельно.":". Полной матрицы нет.");
  }
  const p=r.pairs.find(x=>x.mode===r.mode)?.verdict??r.pairs[0].verdict;
  const s=p.matrixCell===p.reportCell?"Ячейка "+p.matrixCell:"Ячейки "+p.matrixCell+" и "+p.reportCell;
  const a=p.reportAccuracy===null?"accuracy не напечатана":"accuracy "+p.reportAccuracy.replace(".",",");
  const end=p.conflict?(r.mode==="auto"?"Обнаружено расхождение.":"Есть расхождение, если подтвердить связь таблиц."):
    r.mode==="auto"?"Сверенные числа совместимы.":r.mode==="choose"?"Нужно выбрать обе таблицы.":"Нужно подтвердить связь таблиц.";
  return s+" · По диагонали "+num(p.correct)+" из "+num(p.total)+", "+a+". "+end+
    (p.undefinedPrecision?" Для классов без прогнозов precision не проверялась.":"");
}
export function coverage(data,available,openFile){
 const rows=data.rows,all=data.summary;
 const tabs=get("groups"),grid=get("cv-grid"),key=get("cv-key"),entry=get("cv-entry");
 let current=[],item=0;
 function choose(i,focus=false){
   const n=current.length;
   item=(i+n)%n;const r=current[item];
   [...grid.children].forEach((el,k)=>{el.setAttribute("aria-pressed",k===item?"true":"false");el.tabIndex=k===item?0:-1;});
   if(focus)grid.children[item].focus({preventScroll:true});
   entry.replaceChildren();
   const title=make(entry,"div");
   make(title,"small",num(item+1)+" / "+n+" · "+categories[mode(r)][0]+(r.old==="none"&&r.mode!=="none"?" · прирост":""));
   const a=make(title,"a",r.repo+" ↗");
   if(new URL(r.url).origin!=="https://github.com")throw Error("source");
   a.href=r.url;a.rel="noreferrer";a.target="_blank";
   make(entry,"p",explain(r));
   const live=get("cv-live");
   live.hidden=!available.has(r.blob);
   live.onclick=()=>openFile(r);
 }
 const cols=()=>current.length===36?12:current.length===72?18:window.innerWidth<520?18:30;
 function resize(){grid.style.setProperty("--columns",cols());}
 function modeCycle(k){
   let i=current.findIndex((r,i)=>i>item && mode(r)===k);
   if(i<0)i=current.findIndex(r=>mode(r)===k);
   if(i>=0)choose(i);
 }
 function select(id){
   const s=all[id];
   current=rows.filter(r=>id==="old"?r.group==="old":id==="new"?r.group!=="old":r.group.startsWith("unseen"));
   if(current.length!==s.n)throw Error("sample");
   for(const el of tabs.children)el.setAttribute("aria-pressed",String(el.dataset.group===id));
   get("cv-number").textContent=s.total;
   make(get("cv-number"),"small"," / "+s.n);
   get("cv-vs").textContent="Было "+s.old;
   make(get("cv-vs"),"b",(s.total>=s.old?"+":"")+(s.total-s.old));
   get("cv-sub").textContent="С общей точностью — "+s.full+". Без строки accuracy — "+s.partialOnly+".";
   grid.replaceChildren();key.replaceChildren();
   resize();
   const counts=Object.fromEntries(Object.keys(categories).map(k=>[k,0]));
   for(const [i,r] of current.entries()){
     const k=mode(r),[label,color]=categories[k];counts[k]++;
     const dot=make(grid,"button");
     dot.className="cv-square";dot.title=r.repo+" · "+label;
     dot.setAttribute("aria-label",dot.title+" · "+(i+1)+" / "+s.n);
     dot.style.setProperty("--ink",color);
     dot.onclick=()=>choose(i);
     dot.onkeydown=e=>{
       const offset={ArrowLeft:-1,ArrowRight:1,ArrowUp:-cols(),ArrowDown:cols(),Home:-i,End:s.n-1-i}[e.key];
       if(offset!==undefined){e.preventDefault();choose(i+offset,true);}
     };
   }
   for(const [k,[label,color]] of Object.entries(categories)){
     const button=make(key,"button");
     button.disabled=counts[k]===0;
     make(button,"i").style.setProperty("--ink",color);
     make(button,"b",counts[k]);button.append(label);
     button.onclick=()=>modeCycle(k);
   }
   const note=get("cv-text");note.replaceChildren();
   make(note,"b","Без выбора человека — "+counts.auto+" из "+s.n+". ");
   note.append("Требуют выбора — "+(counts.confirm+counts.choose)+". Ещё "+counts.report+" дают оценку по отчёту без сверки с матрицей.");
   if(id==="holdout")note.append(" Эти файлы впервые открыли после фиксации кода.");
   const rng=get("cv-range");
   rng.disabled=!counts.report;
   rng.onclick=()=>modeCycle("report");
   const gain=r=>r.mode!=="none" && r.old==="none";
   const first=current.findIndex(r=>gain(r)&&r.full);
   choose(first<0?Math.max(0,current.findIndex(gain)):first);
 }
 for(const [id,title] of Object.entries(choices)){
    const b=make(tabs,"button",title);
    b.dataset.group=id;b.onclick=()=>select(id);
 }
 get("cv-next").onclick=()=>choose(item+1);
 get("cv-prev").onclick=()=>choose(item-1);
 window.addEventListener("resize",resize);
 select("new");
 const method=get("cv-method"),table=make(method,"table");table.className="stats";
 const head=make(make(table,"thead"),"tr");
 for(const v of ["По 36 файлов","0.7","0.8","Авто","Только отчёт"])make(head,"th",v);
 const body=make(table,"tbody");
 for(const [k,label] of Object.entries(rawLabels)){
   const s=all[k],row=make(body,"tr");
   make(row,"th",label);
   for(const n of [s.old,s.total,s.current.auto||0,s.reportOnly])make(row,"td",n);
 }
 const n=all.new;
 make(method,"p","На новых проектах проверены расчёты для "+n.pairs+" пар таблиц и "+n.ranges+" интервалов. Расхождений с независимым расчётом на Python с точными дробями — "+n.issues+". В копиях меняли порядок классов, переносили верные ответы с диагонали и удваивали счётчики. Ожидаемые результаты получены в "+n.passed+" из "+n.trials+" случаев.");
 make(method,"p","Отдельная строка accuracy есть в 81 из 90 файлов с парами. В 76 файлах нашлась хотя бы одна пара, где можно проверить и precision для всех классов. Из 49 файлов с оценкой по одному отчёту в 25 есть матрицы с неоднозначной связью. В общий счёт пар они не входят.");
 make(method,"p","В "+n.pairs+" парах по исходному правилу несовместимых результатов — "+n.alerts+". После основного измерения дополнительно сверили 13 файлов, где по одной матрице и отчёту в разных ячейках. В одном обнаружилось расхождение. Этот разбор не входит в счётчик охвата.");
 const source=make(method,"a","Воспроизвести сравнение ↗");source.target="_blank";source.rel="noreferrer";source.href="https://github.com/jabrailkhalil/deer-flow/actions/runs/51950628707";
}
