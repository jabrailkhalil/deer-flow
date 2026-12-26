// Treat notebook source as text. Never execute it or load URLs from a notebook.
import {readFileSync} from "node:fs";
import {pathToFileURL} from "node:url";
import {resolve} from "node:path";
const load=i=>import(pathToFileURL(resolve(process.argv[i])));
const [before,candidate]=await Promise.all([load(2),load(3)]);
const b=JSON.parse(readFileSync(0,"utf8").replace(/^\uFEFF/,""));
const old=before.review(b).checked.map(p=>[p.matrixCell,p.reportCell]);
const x=candidate.review(b);
const checked=x.checked.map(({link,matrixCell:m,reportCell:r,...scores})=>{
 const a=x.matrices.find(z=>z.cell===m),t=x.reports.find(z=>z.cell===r);
 const rep={cell:r,accuracy:t.accuracy};
 for(const k of ["support","recall","precision","f1"])rep[k]=t.rows.map(row=>row[k]);
 const {actual,predicted,...proof}=link;
 const span=Math.max(m,r)-Math.min(m,r,...(link.origins||[]).map(o=>o.cell));
 return {m,r,link:proof,span,long:span>=4,via:link.via,producer:link.producer??null,skipped:link.skipped,matrixRun:link.matrixRun,reportRun:link.reportRun,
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
    const pairs=candidate.review(changed).checked;
    return pairs.some(q=>q.matrixCell===(p.matrixCell===left?left:right+delta) && q.reportCell===(p.reportCell===left?left:right+delta));
 }
 flag.stale=!inspect("stale");
 if(b.cells.length<200){
   flag.rebound=!inspect("rebound");
   flag.split=!inspect("split");
   if(checked[i].span<24)flag.heading=inspect("heading");
 }
 // A separate stress cohort. Keep both original saved outputs and all their
 // source. Interleave a known metric read, imports and headings. Run each
 // length twice, replacing one read with a write for the negative control.
 if(right-left!==1 || p.link.origins || b.cells.length>176)continue;
 const observed=checked[i].longControls={};
 for(const n of [8,12,24])for(const changed of [false,true]){
   const copy=structuredClone(b),k=copy.cells[left-1].execution_count;
   const injected=[];
   let run=k;
   for(let j=1;j<n;j++){
     let c={cell_type:"markdown",source:"## Classification metrics",metadata:{}};
     if(j%3!==0){
       const read="from sklearn.metrics import accuracy_score";
       const write=p.link.predicted+" = another_model.predict(x_test)";
       c={cell_type:"code",metadata:{},outputs:[],execution_count:++run,source:changed && j===4?write:read};
       if(j===1)c.source="aux_replay_score = accuracy_score("+p.link.actual+", "+p.link.predicted+")";
     }
     injected.push(c);
   }
   for(const c of copy.cells)if(c.cell_type==="code" && c.execution_count>k){
      c.execution_count+=run-k;
      for(const o of c.outputs||[])if(o.output_type==="execute_result")o.execution_count+=run-k;
   }
   copy.cells.splice(left,0,...injected);
   const paired=candidate.review(copy).checked.some(q=>q.matrixCell===(p.matrixCell===left?left:left+n) &&
     q.reportCell===(p.reportCell===left?left:left+n) && q.conflict===p.conflict);
   observed[(changed?"broken":"intact")+n]=paired!==changed;
 }
}
const count=[x.matrices.length,x.reports.length];
const reason=x.limited?"limit":checked.length?null:!x.hasOutput?"empty":
 count.includes(0)?"no-both":"unlinked";
console.log(JSON.stringify({old,checked,reason,count,suggested:x.suggested.length}));
