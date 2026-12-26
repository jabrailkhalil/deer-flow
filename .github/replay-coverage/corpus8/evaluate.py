"""Reproduce the comparison on pinned public outputs. No notebook code or metadata is executed."""
from collections import Counter
import json,sys,os,subprocess
from pathlib import Path
from collect import get,read,sha,ROOT,EV
from independent import audit,verify,verify_scores,bounds

def score(record,source):
    out=audit(source)
    mismatches=[]
    for t in record.get("ranges",[]):
        what=t.pop("input")
        if what not in out["reports"]:mismatches.append("range extraction")
        if bounds(what)!=t["result"]:mismatches.append("range calculation")
    for p in record["pairs"]:
        matrix,report=p.pop("matrix"),p.pop("report")
        verdict=p["verdict"]
        if matrix not in out["matrices"]:mismatches.append("matrix")
        if report not in out["reports"]:mismatches.append("report")
        v=verify(matrix,report)
        joint=verify_scores(matrix,report)
        if v is None or joint is None: mismatches.append("indeterminate")
        else:
            v["metricsConflict"]=None if v["supportConflict"] else not joint
            for key,expected in v.items():
                if verdict[key]!=expected:mismatches.append(key)
        if not all(p["trials"].values()):mismatches.append("control")
    record["independentIssues"]=mismatches
    record["instrument"]=[len(out["matrices"]),len(out["reports"])]
    record["full"]=any(p["verdict"]["reportAccuracy"] is not None for p in record["pairs"])
    record["partialOnly"]=bool(record["pairs"]) and not record["full"]
    return record

def summary(rows):
    pairs=[p for r in rows for p in r["pairs"]]
    return dict(n=len(rows),baseline=dict(Counter(r["old"] for r in rows)),current=dict(Counter(r["mode"] for r in rows)),
      old=sum(r["old"]!="none" for r in rows),total=sum(bool(r["pairs"]) for r in rows),full=sum(r["full"] for r in rows),
      partialOnly=sum(r["partialOnly"] for r in rows),gains=sum(r["old"]=="none" and bool(r["pairs"]) for r in rows),
      lost=sum(r["old"]!="none" and not r["pairs"] for r in rows),misses=dict(Counter(r["reason"] for r in rows if r["reason"])),
      reportOnly=sum(not r["pairs"] and bool(r.get("ranges")) for r in rows),ranges=sum(len(r.get("ranges",[])) for r in rows),
      pairs=len(pairs),automaticPairs=sum(p["mode"]=="auto" for p in pairs),alerts=sum(p["verdict"]["conflict"] for p in pairs),
      alertBooks=sum(any(p["verdict"]["conflict"] for p in r["pairs"]) for r in rows),
      trials=sum(len(p["trials"]) for p in pairs),passed=sum(sum(p["trials"].values()) for p in pairs),
      issues=sum(bool(r["independentIssues"]) for r in rows))
def main():
    client=Path(sys.argv[1]).resolve()
    records=[]
    seen=set()
    env={k:v for k,v in os.environ.items() if k.upper() in ("PATH","SYSTEMROOT","TEMP","TMP","HOME","LANG")}
    groups=("old","new-a","new-b","broad","unseen","unseen-wide")
    for group in groups:
        print(group,flush=True)
        manifest=read(group)
        for i,item in enumerate(manifest["entries"]):
            assert item["repo"].casefold() not in seen and item["blob"] not in seen
            seen.update((item["repo"].casefold(),item["blob"]))
            file=EV/"scratch"/(item["blob"]+".bin")
            raw=file.read_bytes() if file.exists() else get(item)
            import hashlib
            assert hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()==item["blob"]
            try:
                source=json.loads(raw.decode("utf-8-sig"),parse_constant=lambda k: (_ for _ in ()).throw(ValueError()))
            except (ValueError,RecursionError):
                source=None
            if not isinstance(source,dict) or not isinstance(source.get("cells"),list) or not all(isinstance(c,dict) for c in source["cells"]):
                # An .ipynb extension does not guarantee a notebook. Keep the
                # repository in the denominator without echoing its contents.
                measured=dict(old="none",mode="none",reason="format",pairs=[],ranges=[])
                source={}
            else:
                measured=json.loads(subprocess.check_output(["node", str(ROOT/"corpus8/probe.mjs"),str(client)],input=raw,timeout=10,env=env))
            record=score(measured,source)
            if group=="old":
                ref=manifest["original"][i]
                assert ref["sha256"]==sha(raw) and ref["blob"]==item["blob"]
                expected="auto" if ref["automatic"] else "confirm" if ref["confirm"] else "choose" if ref["unique"] else "none"
                assert expected==record["old"],(i,expected,record["old"])
            records.append(dict(group=group,index=i+1,sha256=sha(raw),**item,**record))
    stats={g:summary([r for r in records if r["group"]==g]) for g in groups}
    stats["new"]=summary(records[36:])
    stats["first"]=summary(records[36:144])
    stats["holdout"]=summary(records[144:])
    assert len(records)==216 and stats["old"]["old"]==15
    print(json.dumps(stats))
    (EV/"report.json").write_text(json.dumps(dict(module=sha(client.read_bytes().replace(b"\r\n",b"\n")),summary=stats,rows=records),indent=2,ensure_ascii=False),encoding="utf-8")
    assert not any(r["independentIssues"] for r in records)
if __name__=="__main__":main()
