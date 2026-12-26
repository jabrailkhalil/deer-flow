"""A source-only partition, frozen independently of the parser and the reference labels."""
from pathlib import Path
from collections import Counter,defaultdict
import hashlib,json,sys
def read(p):return json.loads(Path(p).read_bytes())
root=Path(__file__).resolve().parent
def select(src,target):
    allrows=[r for f in sorted((root/"candidates").glob("part*.json")) for r in read(f)]
    for r in allrows:
        if r['part'].startswith('blind'):r['phase']='history'
    fp={k["blob"]:k for f in sorted(Path(src).glob("**/part*.json"))for k in read(f)}
    # Retry only unavailable transfers. The code partition is still blind to all outputs.
    from fingerprint import fetch,fingerprint,digest
    for row in allrows:
        saved=fp[row["blob"]]
        if "HTTP" not in saved.get("error",""):continue
        raw=fetch(row)
        try:fp[row["blob"]]=dict(sha256=digest(raw),**fingerprint(raw))
        except (ValueError,TypeError,AttributeError,RecursionError) as e:
            fp[row["blob"]]=dict(error=str(e)[:45] if isinstance(e,ValueError) else type(e).__name__)
    assert len(fp)==len(allrows)==len(set(r['blob']for r in allrows))
    history=[r for r in allrows if r['phase']=='history']
    candidates=sorted([r for r in allrows if r['phase']=='test'],key=lambda r:(r["part"],r["index"]))
    assert len(history)==4238 and not ({r['repo'].lower() for r in history}&{r['repo'].lower() for r in candidates})
    assert len({r['repo'].lower()for r in candidates})==len(candidates)
    missing=[(r["blob"],fp[r['blob']]['error']) for r in history if "error"in fp[r['blob']]]
    counts=Counter()
    shapes={};grams=defaultdict(list);lengths={}
    selected=[];rejected=[]
    for r in history+candidates:
        h=r["blob"];f=fp[h]
        if "error" in f:
            if r["phase"]=='test':
                counts["unavailable"]+=1;rejected.append([h,"unavailable",f["error"]])
            continue
        k,g=f["shape"],f["grams"]
        if r['phase']=="test":
            if k in shapes:
                counts["exactCode"]+=1;rejected.append([h,"exactCode",shapes[k]]);continue
            hits=Counter(q for x in g for q in grams[x])
            repeated=next((q for q,common in hits.items() if 5*common>=4*(len(g)+lengths[q]-common)),None)
            if repeated:
                counts["nearCode"]+=1;rejected.append([h,"nearCode",repeated]);continue
            selected.append(dict(**r,sha256=f['sha256'],codeSignature=k))
        shapes[k]=h
        for x in g:grams[x].append(h)
        lengths[h]=len(g)
    out=dict(checkedBefore=len(history),historyMissing=missing,submitted=len(candidates),
        excluded=dict(counts),kept=len(selected),items=selected,rejected=rejected)
    dest=Path(target);dest.write_bytes((json.dumps(out,indent=1)+'\n').encode())
    print(len(history),len(missing),len(candidates),dict(counts),len(selected),hashlib.sha256(dest.read_bytes()).hexdigest())
    if missing:print(Counter(m[1] for m in missing))
    assert len(selected)+len(rejected)==len(candidates)
if __name__=="__main__":select(*sys.argv[1:])
