"""Identify intact original traces across at least seven cell boundaries.
Never execute a notebook or extract source or values into the result artifact.
"""
import json,sys,ast,subprocess,hashlib,time
from pathlib import Path
from collections import Counter
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'replay-trace'))
from corpus8.collect import get,sha
from corpus8.independent import audit
from corpus9.reference import _parse,_locate
from corpus10.evaluate import _references
MIN=7
def screen(row):
    for attempt in range(3):
        try:raw=get(row);break
        except (OSError,ValueError,subprocess.SubprocessError):
            if attempt==2:return dict(state="unavailable")
            time.sleep(2**attempt)
    result=dict(sha256=sha(raw),state="unsupported",far=[],near=0)
    try:book=json.loads(raw.decode("utf-8-sig"))
    except (ValueError,RecursionError):return result
    cells=book.get("cells") if isinstance(book,dict) else None
    if not isinstance(cells,list) or book.get("nbformat")!=4 or len(cells)>200 or not all(isinstance(c,dict) and c.get("cell_type") in ["markdown","raw","code"] for c in cells):return result
    inv=audit(book)
    pairs=_references(book,inv)
    result.update(state="inspected",counts=[len(inv["matrices"]),len(inv["reports"])])
    freq=Counter(c["execution_count"] for c in cells if c["cell_type"]=="code" and type(c.get("execution_count")) is int)
    for (m,r),p in pairs.items():
        a,z=sorted((m,r))
        if z-a<MIN:
            if a!=z and p["label"]=="yes":result["near"]+=1
            continue
        code=[c for c in cells[a-1:z] if c["cell_type"]=="code"]
        runs=[c.get("execution_count") for c in code]
        ordered=all(type(n) is int and n>0 and freq[n]==1 and n==runs[0]+j for j,n in enumerate(runs))
        loc=[]
        for i,k in ((m,"confusion_matrix"),(r,"classification_report")):
            value=_locate(_parse(cells[i-1]) or [],k)
            loc.append(value[1] if value else None)
        same=bool(loc[0] and loc[0]==loc[1])
        writes=False
        if same:
            for c in code[1:-1]:
                for statement in _parse(c) or []:
                    if any(isinstance(v,ast.Name) and isinstance(v.ctx,ast.Store) and v.id in loc[0] for v in ast.walk(statement)):writes=True
        result["far"].append(dict(m=m,r=r,ordered=ordered,code=len(code),same=same,writes=writes,label=p["label"],reason=p["reason"]))
    return result
if __name__=="__main__":
    group=sys.argv[1]
    manifest=json.loads((ROOT/'replay-originals'/'inventory'/(group+'.json')).read_bytes())
    rows=[]
    for j,item in enumerate(manifest):
        try:status=screen(item)
        except (ValueError,TypeError,AttributeError,RecursionError,OverflowError,KeyError,IndexError):
            status=dict(state="unsupported")
        rows.append(dict(group=group,index=j+1,**item,**status))
    print(group,len(rows),Counter(r["state"] for r in rows),Counter(p["label"] for r in rows for p in r.get("far",[])),flush=True)
    Path(group+"-screen.json").write_text(json.dumps(rows,indent=1))
