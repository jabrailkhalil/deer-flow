// Compare two saved stdout records only. No execution or provenance inference.
function text(value) {
  const parts = typeof value === "string" ? [value] : value;
  if (!Array.isArray(parts) || parts.length > 128) return;
  let joined = "";
  for (const part of parts) {
    if (typeof part !== "string" || joined.length + part.length > 8192) return;
    joined += part;
  }
  const result = joined.replace(/\r\n/g, "\n");
  if (!/[\x00-\x08\x0b-\x1f\x7f\u2028\u2029]/.test(result)) return result;
}

const keywords = new Set(("False None True and as assert async await break class continue " +
  "def del elif else except finally for from global if import in is lambda nonlocal " +
  "not or pass raise return try while with yield").split(" "));
const call = /^print[ \t]*\([ \t]*(confusion_matrix|classification_report)[ \t]*\([ \t]*([A-Za-z_]\w*)[ \t]*,[ \t]*([A-Za-z_]\w*)[ \t]*\)[ \t]*\)$/;

// Use the very same rounding, aggregate and Unicode checks as the extension.
const {compareClassification} = await import(import.meta.url.startsWith("file:")
  ? "../replay-reports/deerflow_extension_notebook_preview/static/dist/classification.mjs"
  : "/assets/classification.mjs");

function readCell(cell) {
  if (cell?.cell_type !== "code" || !Array.isArray(cell.outputs) ||
      !cell.outputs.length || cell.outputs.length > 2) return;
  const lines = text(cell.source)?.replace(/#[^\n]*/g, "").split("\n").filter(s=>s.trim());
  if (!lines || lines.length < 1 || lines.length > 2 || cell.outputs.length > lines.length) return;
  const calls = [];
  for (const line of lines) {
    const m = call.exec(line.trimEnd());
    if (!m || keywords.has(m[2]) || keywords.has(m[3])) return;
    calls.push({role:m[1],actual:m[2],predicted:m[3]});
  }
  let stdout = "";
  for (const out of cell.outputs) {
    if (out?.output_type !== "stream" || out.name !== "stdout") return;
    const value = text(out.text);
    if (!value) return;
    stdout += value;
  }
  let parts = [stdout.trim()];
  if (calls.length === 2) {
    const second = calls[1].role === "confusion_matrix"
      ? /\n[ \t]*\[\[/g : /\n[ \t]*precision +recall +f1-score +support/g;
    const matches = [...parts[0].matchAll(second)];
    if (matches.length !== 1) return;
    const split = matches[0].index;
    parts = [parts[0].slice(0,split).trim(),parts[0].slice(split).trim()];
  }
  return calls.map((item,i)=>({...item,stdout:parts[i]}));
}

function parseMatrix(stdout) {
  if (!stdout.startsWith("[[") || !stdout.endsWith("]]")) return;
  const lines = stdout.slice(1,-1).split("\n");
  if (lines.length < 2 || lines.length > 10) return;
  const rows = [];
  for (const line of lines) {
    const m = /^ *\[ *([0-9 ]+)\] *$/.exec(line);
    if (!m) return;
    const numbers = m[1].trim().split(/ +/);
    if (numbers.length !== lines.length || !numbers.every(x=>/^(0|[1-9]\d{0,7})$/.test(x))) return;
    rows.push(numbers.map(Number));
  }
  return rows;
}

function parseReport(stdout) {
  // A single report is compared with itself to validate it independently of the matrix.
  const cell = {outputs:[{output_type:"stream",name:"stdout",text:stdout}],visible:[stdout]};
  const report = compareClassification(cell,cell);
  if (!report || !/^(?:0\.\d{2}|1\.00)$/.test(report.accuracy[0])) return;
  return {accuracy:report.accuracy[0],support:report.rows.map(r=>r.support)};
}

function compare(x, y) {
  if (!x || !y || x.role !== "confusion_matrix" || y.role !== "classification_report" ||
      x.actual !== y.actual || x.predicted !== y.predicted) return;
  return compareTables(x.stdout,y.stdout);
}

// Explicit table selection only. This function knows nothing about cell lineage.
export function compareTables(matrixText,reportText) {
  const matrix = parseMatrix(matrixText), report = parseReport(reportText);
  if (!matrix || !report || report.support.length !== matrix.length) return;
  const correct = matrix.reduce((n,row,i)=>n+row[i],0);
  const sum = values => values.reduce((n,v)=>n+v,0);
  const support = matrix.map(sum), total = sum(support);
  if (!total) return;
  const { accuracy: reportAccuracy, support: reportSupport } = report;
  // Both half-step endpoints are possible. Bounded counts keep products exact.
  const hundredths = Number(reportAccuracy.replace(".", ""));
  const accuracyConflict = Math.abs(200 * correct - 2 * total * hundredths) > total;
  const key = counts => counts.slice().sort((a,b)=>a-b).join(",");
  const supportConflict = key(support) !== key(reportSupport);
  return { matrix, correct, total, support, reportSupport, reportAccuracy, accuracyConflict, supportConflict };
}

// Provide two separate lists. Never pair blocks or trigger a warning for the reader.
export function blocks(cells) {
  const matrices=[], reports=[];
  if(!Array.isArray(cells) || cells.length>200)return {matrices,reports};
  for(const [i,c] of cells.entries()){
    if(c?.cell_type!=="code" || !Array.isArray(c.outputs) || c.outputs.length>32) continue;
    for (const [j,out] of c.outputs.entries()){
      if(out?.name!=="stdout" || out.output_type!=="stream")continue;
      const body=text(out.text);
      if(!body)continue;
      const lines=body.split("\n");
      if(lines.length>256)continue;
      for(let k=0;k<lines.length;k++){
        const address={cell:i+1,output:j+1,line:k+1};
        if(lines[k].trimStart().startsWith("[[")){
          for(let n=2;n<=10 && k+n<=lines.length;n++){
            if(!lines[k+n-1].trimEnd().endsWith("]]"))continue;
            const raw=lines.slice(k,k+n).join("\n").trim();
            if(parseMatrix(raw))matrices.push({...address,raw,n});
            break;
          }
        }else if(/^ *precision +recall +f1-score +support *$/.test(lines[k])){
          for(let n=2;n<=10 && k+n+6<=lines.length;n++){
            if(!/^ *weighted avg +/.test(lines[k+n+5]))continue;
            const raw=lines.slice(k,k+n+6).join("\n").trim();
            if(parseReport(raw)?.support.length===n)reports.push({...address,raw,n});
            break;
          }
        }
        if(matrices.length+reports.length>100)return {matrices:[],reports:[],limited:true};
      }
    }
  }
  return {matrices,reports};
}

export function checkPair(matrixCell, reportCell) {
  const x = readCell(matrixCell), y = readCell(reportCell);
  if (x?.length === 1 && y?.length === 1) return compare(x[0],y[0]);
}

export function scan(cells) {
  const candidates = [], used = new Map();
  function pair(a,b,i,j) {
    if (a.role === b.role || a.actual !== b.actual || a.predicted !== b.predicted) return;
    const [x,y,matrixCell,reportCell] = a.role === "confusion_matrix" ? [a,b,i,j] : [b,a,j,i];
    candidates.push({x,y,matrixCell,reportCell});
    for (const k of new Set([i,j])) used.set(k,(used.get(k)??0)+1);
  }
  let last;
  for (let i=0;i<cells.length;i++) {
    const records=readCell(cells[i]);
    if (records?.length === 2) pair(records[0],records[1],i+1,i+1);
    else if (records && last) pair(last,records[0],i,i+1);
    last = records?.length === 1 ? records[0] : null;
  }
  const checked=[];
  let ambiguous=0;
  for (const {x,y,matrixCell,reportCell} of candidates) {
    if (used.get(matrixCell)>1 || used.get(reportCell)>1) { ambiguous++; continue; }
    const result=compare(x,y);
    if (result) checked.push({matrixCell,reportCell,...result});
  }
  return {checked, ambiguous};
}
