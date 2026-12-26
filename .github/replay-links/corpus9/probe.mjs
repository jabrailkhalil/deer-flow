// Treat notebook source as text. Never execute it or load URLs from a notebook.
import {readFileSync} from "node:fs";
import {pathToFileURL} from "node:url";
import {resolve} from "node:path";
const load=i=>import(pathToFileURL(resolve(process.argv[i])));
const [v8,v9]=await Promise.all([load(2),load(3)]);
const b=JSON.parse(readFileSync(0,"utf8").replace(/^\uFEFF/,""));
const old=v8.review(b).checked.map(p=>[p.matrixCell,p.reportCell]);
const x=v9.review(b);
const checked=x.checked.map(({link,matrixCell:m,reportCell:r,...scores})=>{
 const a=x.matrices.find(z=>z.cell===m),t=x.reports.find(z=>z.cell===r);
 const rep={cell:r,accuracy:t.accuracy};
 for(const k of ["support","recall","precision","f1"])rep[k]=t.rows.map(row=>row[k]);
 return {m,r,via:link.via,producer:link.producer??null,skipped:link.skipped,matrixRun:link.matrixRun,reportRun:link.reportRun,
   ...scores,input:[{cell:m,matrix:a.matrix},rep]};
});
// Deliberate perturbations never enter the observational denominators.
// Change only a copy. Preserve the relative order and saved output counts
// of all subsequent code cells when a new execution is inserted.
for(const [i,p] of x.checked.entries()){
 if(p.matrixCell===p.reportCell || p.link.matrixRun==null || p.link.reportRun==null)continue;
 const left=Math.min(p.matrixCell,p.reportCell),right=Math.max(p.matrixCell,p.reportCell);
 const flag=checked[i].controls={};
 function inspect(scenario){
    const changed=structuredClone(b);
    let delta=0;
    if(scenario==="stale"){
      const cell=changed.cells[right-1];
      cell.execution_count=changed.cells[left-1].execution_count;
      for(const o of cell.outputs)if(o.output_type==="execute_result")o.execution_count=cell.execution_count;
    }else{
      const addition={cell_type:"markdown",metadata:{},source:"### Classification metrics"};
      if(scenario==="split")addition.source="## Validation split 2";
      if(scenario==="rebound"){
        const k=changed.cells[left-1].execution_count;
        for(const c of changed.cells){
          if(c.cell_type==="code" && c.execution_count>k){
            c.execution_count++;
            for(const o of c.outputs||[])if(o.output_type==="execute_result")o.execution_count++;
          }
        }
        Object.assign(addition,{cell_type:"code",execution_count:k+1,source:p.link.predicted+" = another_model.predict(x_test)",outputs:[]});
      }
      changed.cells.splice(left,0,addition);
      delta=1;
    }
    const pairs=v9.review(changed).checked;
    return pairs.some(q=>q.matrixCell===(p.matrixCell===left?left:right+delta) && q.reportCell===(p.reportCell===left?left:right+delta));
 }
 flag.stale=!inspect("stale");
 if(b.cells.length<200){
   flag.rebound=!inspect("rebound");
   flag.split=!inspect("split");
   if(!p.link.producer && right-left<6)flag.heading=inspect("heading");
 }
}
const count=[x.matrices.length,x.reports.length];
const reason=x.limited?"limit":checked.length?null:!x.hasOutput?"empty":
 count.includes(0)?"no-both":"unlinked";
console.log(JSON.stringify({old,checked,reason,count,suggested:x.suggested.length}));
