"""Frozen file-level comparison. No kernels, notebook imports or writes to origin."""
import json, sys, os, hashlib, subprocess, time
from pathlib import Path
from collections import Counter
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from corpus8.collect import get,sha
from corpus8.independent import audit,verify,verify_scores
from corpus9.reference import reference
EV=ROOT/"evidence-v9"
groups=("baseline","direct","wide","named","splits","arrays","cells","holdout","multi")

def load_blob(row):
    # Reuse an offline copy only when the Git object hash matches.
    name=row["blob"]+".bin"
    for folder in (EV/"scratch",ROOT/"evidence-v8/scratch"):
        f=folder/name
        if f.is_file():
            data=f.read_bytes()
            assert hashlib.sha1(f"blob {len(data)}\0".encode()+data).hexdigest()==row["blob"]
            return data
    for attempt in range(3):
        try:return get(row)
        except (OSError,subprocess.SubprocessError):
            if attempt==2:raise
            time.sleep(2**attempt)

def no_constant(_):raise ValueError()

def scores(m,r):
    a=verify(m,r)
    if a is None:return
    joint=verify_scores(m,r)
    if joint is None:return
    a["metricsConflict"]=None if a["supportConflict"] else not joint
    a["conflict"]=bool(a["supportConflict"] or a["accuracyConflict"] or a["metricsConflict"])
    return a

def measure(raw,old,new):
    try:b=json.loads(raw.decode("utf-8-sig"),parse_constant=no_constant)
    except (ValueError,RecursionError):b=None
    bad=not isinstance(b,dict) or b.get("nbformat")!=4 or not isinstance(b.get("cells"),list) or len(b["cells"])>200 or any(
        not isinstance(c,dict) or c.get("cell_type") not in ("markdown","code","raw") for c in b["cells"])
    if bad:return dict(old=[],checked=[],refs=[],reason="format",issues=[],count=[0,0],suggested=0)
    # Independent reference reads raw cells before invoking either build.
    inv=audit(b)
    refs=reference(b,inv)
    lookup={(p['m'],p['r']):p for p in refs}
    for ref in refs:
        if ref["label"]!="no":continue
        m=next(z for z in inv["matrices"] if z["cell"]==ref['m'])
        r=next(z for z in inv["reports"] if z["cell"]==ref['r'])
        a=scores(m,r)
        ref["compatible"]=None if a is None else not a["conflict"]
    env={k:v for k,v in os.environ.items() if k.upper() in ("PATH","SYSTEMROOT","TEMP","TMP","HOME","LANG")}
    result=json.loads(subprocess.check_output(["node",str(ROOT/"corpus9/probe.mjs"),old,new],input=raw,timeout=12,env=env))
    result.update(refs=refs,issues=[])
    for p in result["checked"]:
        ref=lookup.get((p['m'],p['r']),dict(label="unclear",reason="no-independent-record"))
        p.update(label=ref['label'],reason=ref['reason'])
        if not all(p.get("controls",{}).values()):result["issues"].append("control")
        m,r=p.pop("input")
        issues=result['issues']
        if m not in inv["matrices"]:issues.append("matrix")
        if r not in inv["reports"]:issues.append("report")
        a=scores(m,r)
        if a is None:issues.append("indeterminate")
        else:issues.extend(k for k in a if p[k]!=a[k])
    return result

def stats(rows):
    pairs=[p for r in rows for p in r["checked"]]
    cross=[p for p in pairs if p["m"]!=p["r"]]
    refs=[p for r in rows for p in r["refs"]]
    labels=lambda arr:dict(Counter(p["label"] for p in arr))
    subset=[p for p in refs if p["m"]!=p["r"]]
    return dict(n=len(rows),before=sum(bool(r['old']) for r in rows),auto=sum(bool(r['checked']) for r in rows),
      gains=sum(not r['old'] and bool(r['checked']) for r in rows),lost=sum(bool(r['old']) and not r['checked'] for r in rows),
      oldPairs=sum(len(r['old']) for r in rows),lostPairs=sum(v not in [[p['m'],p['r']] for p in r['checked']] for r in rows for v in r['old']),
      oldCrossFiles=sum(any(m!=t for m,t in r['old']) for r in rows),oldCrossPairs=sum(m!=t for r in rows for m,t in r['old']),
      crossFiles=sum(any(p["m"]!=p["r"] for p in r["checked"]) for r in rows),
      gapFiles=sum(any(p["skipped"] for p in r["checked"]) for r in rows),
      pairs=len(pairs),crossPairs=len(cross),gapPairs=sum(bool(p["skipped"]) for p in pairs),
      verdict=labels(pairs),crossVerdict=labels(cross),candidate=labels(refs),crossCandidate=labels(subset),
      compatibleNo=sum(p.get("compatible") is True for p in refs),
      missedYes=sum(p['label']=="yes" for p in refs)-sum(p['label']=="yes" for p in pairs),
      alerts=sum(p["conflict"] for p in pairs),arithmeticIssues=sum(bool(set(r["issues"])-{"control"}) for r in rows),
      trials=sum(len(p.get("controls",{})) for p in pairs),controlErrors=sum(v is False for p in pairs for v in p.get("controls",{}).values()),
      misses=dict(Counter(r['reason'] for r in rows if r['reason'])))

def main(old,new,group):
    assert group in groups
    items=json.loads((EV/f"{group}.json").read_bytes())["entries"]
    assert len(items)==(180 if group=="baseline" else 60)
    rows=[]
    for i,r in enumerate(items,1):
        raw=load_blob(r)
        row=measure(raw,old,new)
        rows.append(dict(group=group,index=i,repo=r["repo"],blob=r["blob"],sha256=sha(raw),**row))
        if i%20==0:print(group,i,flush=True)
    metrics=stats(rows)
    (EV/f"{group}-results.json").write_text(json.dumps(dict(metrics=metrics,rows=rows),indent=2)+"\n")
    print(metrics)
    if metrics["controlErrors"] or metrics["arithmeticIssues"] or metrics["verdict"].get("no",0):raise SystemExit(1)

if __name__=="__main__":main(*sys.argv[1:])
