import sys
sys.path.insert(0,"../replay-trace")
from corpus10.evaluate import groups, stats, get, sha, json, Path
info=json.loads(Path("samples10.json").read_bytes())
origin=info.pop("examples")
rows=[]
cache=Path("evidence-v10/scratch")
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
assert len(rows)==1500 and len(list(cache.glob("*.bin")))==6
fresh=rows[660:]
obj=dict(rows=rows,prior=stats(rows[180:660]),fresh=stats(fresh),held=stats(fresh[300:480]+fresh[600:]),last=stats(fresh[600:]),**info)
out=json.dumps(obj).encode()
Path("lab10/study10.json").write_bytes(out)
Path("lab10/samples.json").write_text(json.dumps({"study10.json":{"sha":sha(out)}}))
