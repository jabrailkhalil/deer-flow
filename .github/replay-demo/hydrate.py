import sys
sys.path.insert(0,"../replay-links")
from corpus9.evaluate import groups, stats, get, sha, json, Path
origin=json.loads(Path("examples.json").read_bytes())
rows=[]
cache=Path("evidence-v9/scratch")
cache.mkdir(parents=True,exist_ok=True)
for g in groups:
    result=json.loads(Path(f"remote/result-{g}/{g}-results.json").read_bytes())
    assert result["metrics"]==stats(result["rows"])
    for r in result["rows"]:
        row=origin.get(r["blob"])
        if row:
            assert r["repo"]==row["repo"]
            data=get(r)
            assert sha(data)==r["sha256"]
            (cache/(r["blob"]+".bin")).write_bytes(data)
            r.update(row)
        else:
            r.update(url="https://github.com/"+r["repo"],path=r["blob"]+".ipynb")
        rows.append(r)
assert len(rows)==660 and len(list(cache.glob("*.bin")))==5
fresh=rows[180:]
obj=dict(rows=rows,old=stats(rows[:180]),fresh=stats(fresh),tuned=stats(fresh[:360]),held=stats(fresh[360:]),
    negativeBooks=sum(any(a["label"]=="no" for a in r["refs"]) for r in fresh))
out=json.dumps(obj).encode()
Path("lab9/study9.json").write_bytes(out)
Path("lab9/samples.json").write_text(json.dumps({"study9.json":{"sha":sha(out)}}))
