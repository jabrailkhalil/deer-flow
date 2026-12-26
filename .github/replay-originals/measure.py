"""Run two unmodified builds against a fixed population. Never execute notebook code."""
from pathlib import Path
import json, sys, os, subprocess
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"replay-trace"))
from corpus10.evaluate import _key, _long, _references, load_blob, scores, no_constant, stats
from corpus8.collect import sha
from corpus8.independent import audit

def measure(raw, old, new):
    try:
        book = json.loads(raw.decode("utf-8-sig"), parse_constant=no_constant)
    except (ValueError, RecursionError):
        book = None
    cells = book.get("cells") if isinstance(book, dict) else None
    if (not isinstance(cells, list) or len(cells) > 200 or book.get("nbformat") != 4
            or any(not isinstance(c, dict) or c.get("cell_type") not in ("markdown", "code", "raw")
                   for c in cells)):
        return dict(old=[], checked=[], refs=[], reason="format", issues=[], count=[0, 0],
                    suggested=0, manual=[])

    inventory = audit(book)
    lookup = _references(book, inventory)
    env = {k: v for k, v in os.environ.items()
           if k.upper() in ("PATH", "SYSTEMROOT", "TEMP", "TMP", "HOME", "LANG")}
    command = ["node", str(HERE / "original.mjs"), old, new]
    result = json.loads(subprocess.check_output(command, input=raw, timeout=12, env=env,
                                                stderr=subprocess.PIPE))
    result.update(refs=list(lookup.values()), issues=[])
    issues = result["issues"]
    previous = set(map(tuple, result["old"]))
    for pair in result["checked"]:
        key = _key(pair)
        ref = lookup.get(key, dict(label="unclear", reason="no-independent-record"))
        pair.update(label=ref["label"], reason=ref["reason"], added=key not in previous,
                    long=_long(pair), supplemental=ref.get("supplemental", False))
        matrix, report = pair.pop("input")
        if matrix["cell"] != pair["m"] or matrix not in inventory["matrices"]:
            issues.append("matrix")
        if report["cell"] != pair["r"] or report not in inventory["reports"]:
            issues.append("report")
        expected = scores(matrix, report)
        if expected is None:
            issues.append("indeterminate")
        else:
            issues.extend(k for k, value in expected.items() if pair[k] != value)
    return result


def main(old,new,group):
    cases=json.loads((HERE/'batches'/(group+'.json')).read_bytes())
    rows=[]
    for item in cases:
        raw=load_blob(item)
        row=measure(raw,old,new)
        assert not item.get("sha256") or item["sha256"]==sha(raw)
        rows.append({**item,"sha256":sha(raw),**row})
    metrics=stats(rows)
    print(group,len(rows),metrics["crossVerdict"],metrics["arithmeticIssues"])
    Path(group+"-results.json").write_text(json.dumps(dict(metrics=metrics,rows=rows),indent=1))
    if metrics["arithmeticIssues"] or metrics["verdict"].get("no",0):
        raise SystemExit(1)

if __name__=="__main__":
    main(*sys.argv[1:])
