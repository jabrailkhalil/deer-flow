// Read one untrusted JSON document on stdin. Emit numbers and addresses only.
import {readFileSync} from "node:fs";
import {pathToFileURL} from "node:url";
import {resolve} from "node:path";
import {scan,blocks} from "../corpus7/consistency.mjs";
import {suggestions} from "../corpus7/manual.mjs";
const {review,compare}=await import(pathToFileURL(resolve(process.argv[2])));
const b=JSON.parse(readFileSync(0,"utf8").replace(/^\uFEFF/,""));
const cells=Array.isArray(b?.cells) ? b.cells : [];
function common(x) {
 const ms=x.matrices,rs=x.reports,items=[];
 for(const a of ms){
   const same=rs.filter(r=>r.cell===a.cell);
   if(same.length===1 && ms.filter(m=>m.cell===a.cell).length===1 && same[0].n===a.n)items.push([a,same[0]]);
 }
 return items;
}
const old=cells.length>200 ? "none" : scan(cells).checked.length?"auto":suggestions(cells).length?"confirm":common(blocks(cells)).length?"choose":"none";
function strip(r){
 const record={accuracy:r.accuracy,cell:r.cell};
 for(const k of ["support","recall","precision","f1"])record[k]=r.rows.map(row=>row[k]);
 return record;
}
function inspect(){
 if (b.nbformat!==4 || !Array.isArray(b.cells) || cells.length>200 || cells.some(c=>!["raw","code","markdown"].includes(c?.cell_type)))return {old,mode:"none",reason:"format",pairs:[]};
 const x=review(b);
 const pairs=[];
 const keys=new Set();
 function measure(m,r,mode,verdict){
  const key=m.cell+","+r.cell;
  if(keys.has(key))return;
  keys.add(key);
  const fields=strip(r);
  const trials={};
  if(!verdict.conflict && verdict.reportAccuracy!==null && Number(verdict.reportAccuracy)>0.01){
    // Separate synthetic sensitivity checks. Never alter source data.
    const flip = m.matrix.map((row,i)=>{
      const copy=row.slice();
      copy[(i+1)%row.length]+=row[i];copy[i]=0;return copy;
    });
    const run=matrix=>compare({...m,matrix},r);
    trials.permute=!run(m.matrix.slice().reverse().map(row=>row.slice().reverse())).conflict;
    trials.noCorrect=run(flip).accuracyConflict;
    trials.double=run(m.matrix.map(row=>row.map(n=>2*n))).supportConflict;
  }
  pairs.push({mode,verdict,report:fields,matrix:{cell:m.cell,matrix:m.matrix},trials});
 }
 for(const [mode,source] of [["auto",x.checked],["confirm",x.suggested]]){
   for(const p of source)measure(x.matrices.find(m=>m.cell===p.matrixCell),x.reports.find(r=>r.cell===p.reportCell),mode,p);
 }
 for(const [m,r] of common(x))measure(m,r,"choose",compare(m,r));
 const ranges=x.reports.filter(r=>r.bounds).map(r=>({input:strip(r),result:r.bounds,cell:r.cell,n:r.n}));
 return {old,ranges,mode:pairs[0]?.mode??"none",pairs,missing:x.missing.length,matrices:x.matrices.length,reports:x.reports.length,
   reason:pairs.length?"":x.limited?"limited":!x.hasOutput?"empty":x.matrices.length&&x.reports.length?"multiple":x.reports.length?"report":x.matrices.length?"matrix":"other"};
}
console.log(JSON.stringify(inspect()));
