// Optional reader-confirmed arithmetic. Never turn a mixed cell into an automatic finding.
import { checkPair } from "./consistency.mjs";
const call=/^print[ \t]*\([ \t]*(confusion_matrix|classification_report)[ \t]*\(/;
const header=/^ *precision +recall +f1-score +support *$/;
function content(value) {
  const arr = typeof value === "string" ? [value] : value;
  if (!Array.isArray(arr) || arr.length>128) return;
  let s="";
  for (const piece of arr) {
    if (typeof piece!=="string" || s.length + piece.length>8192) return;
    s+=piece;
  }
  s=s.replace(/\r\n/g,"\n");
  return /[\x00-\x08\x0b-\x1f\x7f\p{Cf}\u2028\u2029]/u.test(s) ? undefined : s;
}
function extract(c) {
  if(c?.cell_type!=="code" || !Array.isArray(c.outputs) || !c.outputs.length || c.outputs.length>2)return;
  const code=content(c.source);
  if(!code || /"""|'''|\\[ \t]*\n/.test(code))return;
  const lines=code.split("\n").map(l=>l.split("#",1)[0].trimEnd()).filter(s=>s.trim());
  if(lines.length<=2 || lines.length>256)return;
  const hits=lines.flatMap((s,i)=>call.test(s)?[i]:[]);
  if(hits.length!==2 || hits[1]!==hits[0]+1)return;
  const named=lines.join("\n").match(/\b(?:classification_report|confusion_matrix)[ \t]*\(/g);
  if(named?.length!==2)return;
  let stdout="";
  for(const out of c.outputs) {
    if(out?.name!=="stdout" || out.output_type!=="stream")return;
    const s=content(out.text);
    if(!s)return;
    stdout+=s;
  }
  const rows=stdout.split("\n");
  if(rows.length>256 || stdout.split("[[").length!==2 || stdout.split("]]").length!==2)return;
  const start=rows.findIndex(s=>s.trimStart().startsWith("[["));
  const end=rows.findIndex(s=>s.trimEnd().endsWith("]]"));
  const heads=rows.flatMap((s,i)=>header.test(s)?[i]:[]);
  if(start<0 || end<=start || end-start>9 || heads.length!==1)return;
  const head=heads[0], last=head+end-start+6;
  if(last>=rows.length || !(end<head || last<start))return;
  const gap = end<head ? rows.slice(end+1,head) : rows.slice(last+1,start);
  if(gap.some(s=>s.trim()))return;
  const m=rows.slice(start,end+1).join("\n"),r=rows.slice(head,last+1).join("\n");
  const calls=hits.map(i=>lines[i]);
  const matrixFirst=call.exec(calls[0])[1]==="confusion_matrix";
  if(matrixFirst!==(end<head))return;
  const make=(source,text)=>({cell_type:"code",source,outputs:[{output_type:"stream",name:"stdout",text}]});
  const result=checkPair(make(calls[matrixFirst?0:1],m),make(calls[matrixFirst?1:0],r));
  if(!result)return;
  return {source:calls.join("\n"), text:rows.slice(Math.min(start,head),Math.max(last,end)+1).join("\n"),result};
}
export function suggestions(cells) {
  const items=[];
  for(const [i,c] of cells.entries()){
    const item=extract(c);
    if(item)items.push({cell:i+1,...item});
  }
  return items;
}
