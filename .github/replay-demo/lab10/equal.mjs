import {compare, review} from "/assets/single.mjs";

const irisSHA = "6587b9b971e54079f44a366b3fd68769cc2547bbc2de3400303fd23ab7cb27b5";
const labels = ["setosa", "versicolor", "virginica"];
const sum = a => a.reduce((x,y) => x+y, 0);
const ru = text => text.replace(".", ",");
let serial = 0;

function add(parent, tag, text="", cls="") {
  const node = document.createElement(tag);
  node.textContent = text;
  if (cls) node.className = "eq-" + cls;
  parent.append(node);
  return node;
}

async function iris() {
  const response = await fetch("/data/iris-first.ipynb");
  if (!response.ok) throw Error("Не удалось открыть пример Iris");
  const bytes = await response.arrayBuffer();
  const hash = new Uint8Array(await crypto.subtle.digest("SHA-256",bytes));
  if (Array.from(hash, b => b.toString(16).padStart(2,"0")).join("") !== irisSHA)
    throw Error("Контрольная сумма примера Iris изменилась");
  const {reports} = review(JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(bytes)));
  if (reports.length !== 1 || reports[0].cell !== 2 ||
      reports[0].rows.map(r=>r.label).join() !== labels.join())
    throw Error("В примере Iris нет ожидаемого отчёта");
  return reports[0];
}

// Both matrices are constructed controls. The original notebook only prints
// the report. One wrong prediction in row 2 changes column, never the diagonal.
function control(report, moved) {
  const matrix = [[15,0,0], moved ? [1,14,0] : [0,14,1], [0,2,13]];
  const outcome = compare({matrix, n:matrix.length, cell:1}, report);
  const columns = matrix.map((_,j)=>sum(matrix.map(row=>row[j])));
  // Independently check all displayed numbers in this known class order.
  const metrics = matrix.map((row,i)=>{
    const tp = row[i], support = sum(row), predicted = columns[i];
    return {support, recall:(tp/support).toFixed(2), precision:(tp/predicted).toFixed(2),
      f1:(2*tp/(support+predicted)).toFixed(2)};
  });
  const consistent = metrics.every((r,i) =>
    r.support === report.rows[i].support && r.recall === report.rows[i].recall &&
    (r.precision !== report.rows[i].precision) === (moved && i!==1) &&
    (r.f1 !== report.rows[i].f1) === (moved && i!==1));
  if (!consistent || outcome?.correct !== 42 || outcome.total !== 45 ||
      outcome.accuracyConflict !== false || outcome.supportConflict !== false ||
      outcome.recallConflict !== false || outcome.metricsConflict !== moved ||
      outcome.conflict !== moved) throw Error("Не удалось сверить контрольные матрицы Iris");
  return {matrix, columns, metrics, outcome};
}

function table(parent, title, headers, rows, cls) {
  const node = add(parent,"table","",cls);
  node.setAttribute("aria-label", title);
  const heading = add(add(node,"thead"),"tr");
  for (const name of headers) add(heading,"th",name).scope="col";
  const body = add(node,"tbody");
  return rows.map(([name,...values])=>{
    const row = add(body,"tr");
    add(row,"th",name).scope="row";
    return values.map(value=>add(row,"td",value));
  });
}

function example(panel, report, {matrix, columns, metrics, outcome}) {
  const grid = add(panel,"div","","grid");
  const left = add(grid,"div");
  add(left,"h3","Матрица ошибок");
  const rows = table(left,"Строки обозначают истинные классы, столбцы — прогнозы",
    ["Класс",...labels], [...matrix.map((row,i)=>[labels[i],...row]),["Прогнозов",...columns]], "matrix");
  for (let i=0;i<3;i++) rows[i][i].className="eq-hit";
  rows[1][outcome.conflict ? 0 : 2].className="eq-error";
  add(left,"p","В строках — истинный вид, в столбцах — прогноз модели.","hint");

  const right = add(grid,"div");
  add(right,"h3","Показатели setosa");
  const keys = [["Полнота","recall"],["Точность","precision"],["F1","f1"]];
  const values = table(right, "Сверка показателей класса setosa", ["Метрика","В отчёте","По матрице"],
    keys.map(([title,key])=>[title,ru(report.rows[0][key]),ru(metrics[0][key])]), "scores");
  for (const [printed, computed] of values)
    if (printed.textContent !== computed.textContent) computed.className="eq-diff";
  add(right,"p",outcome.conflict ? "Из 16 прогнозов setosa верны 15. Лишний прогноз снижает точность и F1." :
    "Все 15 прогнозов setosa верны. Точность и полнота этого класса равны 1,00.","hint");

  const result = add(panel,"div","","verdict");
  add(result,"strong",outcome.conflict ? "Точность и F1 расходятся" : "Матрица совместима с отчётом");
  add(result,"span",outcome.conflict ? "Перестановка классов не устранит расхождение." :
    "Все три класса согласуются с напечатанными значениями.");
}

export async function equal(parent) {
  const report = await iris();
  const controls = [control(report,false), control(report,true)];
  const root = document.createElement("article");
  root.className="eq-exhibit";
  const prefix="eq-"+(++serial)+"-";
  const intro=add(root,"div","","intro");
  add(intro,"h2","Одна ошибка меняет точность класса");
  add(intro,"p","В обеих матрицах верны 42 из 45 прогнозов. В каждом классе по 15 цветков, полнота каждого класса одинакова в обоих вариантах.");
  const choose=add(intro,"div","","choose");
  const question="За какой вид модель приняла один цветок versicolor?";
  add(choose,"strong",question).id=prefix+"question";
  const tabs=add(choose,"div","","tabs");
  tabs.setAttribute("role","tablist");
  tabs.setAttribute("aria-labelledby",prefix+"question");
  const cases=controls.map((data,i)=>{
    const key=i ? "moved" : "base";
    const button=add(tabs,"button",i ? "За setosa" : "За virginica");
    button.type="button";
    button.dataset.equalCase=key;
    button.id=prefix+key;
    button.setAttribute("role","tab");
    const panel=add(root,"div","","panel");
    panel.id=button.id+"-panel";
    panel.tabIndex=0;
    panel.setAttribute("role","tabpanel");
    panel.setAttribute("aria-labelledby",button.id);
    button.setAttribute("aria-controls",panel.id);
    example(panel,report,data);
    button.onclick=()=>select(i);
    button.onkeydown=e=>{
      if(!["ArrowLeft","ArrowRight","Home","End"].includes(e.key))return;
      e.preventDefault();
      select(e.key==="Home" ? 0 : e.key==="End" ? 1 : 1-i,true);
    };
    return {button,panel};
  });
  function select(index,focus=false) {
    for(const [i,{button,panel}] of cases.entries()) {
      panel.hidden=i!==index;
      button.tabIndex=i===index ? 0 : -1;
      button.setAttribute("aria-selected",String(i===index));
    }
    root.dataset.equalResult=controls[index].outcome.conflict ? "conflict" : "compatible";
    if(focus) cases[index].button.focus();
  }
  const source=add(root,"details","","source");
  add(source,"summary","Отчёт Iris · ячейка 2 · seed 9");
  add(source,"pre",report.raw);
  add(root,"p","Отчёт сохранён при запуске Iris. Обе матрицы составлены для проверки. В исходном файле они не напечатаны.","credit");
  select(0);
  parent.replaceChildren(root);
}
