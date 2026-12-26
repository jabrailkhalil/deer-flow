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
const count=[x.matrices.length,x.reports.length];
const reason=x.limited?"limit":checked.length?null:!x.hasOutput?"empty":
 count.includes(0)?"no-both":"unlinked";
console.log(JSON.stringify({old,checked,reason,count,suggested:x.suggested.length,manual:x.suggested.map(p=>[p.matrixCell,p.reportCell,p.orderIssue||"review"])}));
