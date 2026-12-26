"""Compare two builds on a pinned group. Never execute notebook code.

Run python -B corpus10/evaluate.py OLD_MODULE NEW_MODULE GROUP.
Only the probe receives notebook bytes. Results contain no source or saved text.
"""

from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from corpus8.collect import get, sha
from corpus8.independent import audit, verify, verify_scores
from corpus9.reference import reference
from corpus10.long_reference import long_reference

EV = ROOT / "evidence-v10"
PRIOR = ROOT / "evidence-v9"
PRIOR_GROUPS = ("baseline", "direct", "wide", "named", "splits", "arrays", "cells",
                "holdout", "multi")
groups = PRIOR_GROUPS + ("metrics", "warn", "logs", "heat", "scores", "final", "mixed", "forest", "defer", "delayed")
groups += ("parallel", "printed", "captions", "svm")


def load_blob(row):
    """Reuse only content matching the manifest's Git object ID."""
    blob = row["blob"]
    if not re.fullmatch(r"[a-f0-9]{40}", blob):
        raise ValueError("Invalid manifest object ID")
    for folder in (EV, PRIOR, ROOT / "evidence-v8"):
        path = folder / "scratch" / (blob + ".bin")
        if path.is_file():
            if path.stat().st_size > 360000:
                raise ValueError("Oversized cache entry")
            data = path.read_bytes()
            if hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest() != blob:
                raise ValueError("Mismatched cache entry")
            return data
    for attempt in range(3):
        try:
            return get(row)
        except (OSError, subprocess.SubprocessError):
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)


def no_constant(_):
    raise ValueError("Non-finite JSON constant")


def scores(matrix, report):
    result = verify(matrix, report)
    if result is None:
        return None
    joint = verify_scores(matrix, report)
    if joint is None:
        return None
    result["metricsConflict"] = None if result["supportConflict"] else not joint
    result["conflict"] = bool(result["supportConflict"] or result["accuracyConflict"]
                              or result["metricsConflict"])
    return result


def _key(pair):
    return pair["m"], pair["r"]


def _references(book, inventory):
    """Keep the original order and all decisive judgments, even on disagreement."""
    lookup = {_key(ref): ref for ref in reference(book, inventory)}
    for extra in long_reference(book, inventory):
        key = _key(extra)
        prior = lookup.get(key)
        if prior is not None and prior["label"] != "unclear":
            continue
        lookup[key] = dict(extra, supplemental=True,
                           priorLabel=prior["label"] if prior else None,
                           priorReason=prior["reason"] if prior else None)
    # Numerical compatibility is recorded only after source judgments are fixed.
    for (m, r), ref in lookup.items():
        if ref["label"] == "no":
            matrix = next(x for x in inventory["matrices"] if x["cell"] == m)
            report = next(x for x in inventory["reports"] if x["cell"] == r)
            result = scores(matrix, report)
            ref["compatible"] = None if result is None else not result["conflict"]
    return lookup


def _long(pair):
    return pair.get("long", pair.get("skipped", 0) >= 3)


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
                    suggested=0)

    inventory = audit(book)
    lookup = _references(book, inventory)
    env = {k: v for k, v in os.environ.items()
           if k.upper() in ("PATH", "SYSTEMROOT", "TEMP", "TMP", "HOME", "LANG")}
    command = ["node", str(ROOT / "corpus10/probe.mjs"), old, new]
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
        for field, issue in (("controls", "control"), ("longControls", "long-control")):
            if any(ok is not True for ok in pair.get(field, {}).values()):
                issues.append(issue)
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


def stats(rows):
    """Original v9 denominators plus separate additions and long-link controls."""
    pairs = [p for row in rows for p in row["checked"]]
    refs = [p for row in rows for p in row["refs"]]
    cross = [p for p in pairs if p["m"] != p["r"]]
    long_pairs = [p for p in pairs if _long(p)]
    added, added_files, lost_pairs = [], 0, 0
    for row in rows:
        before = set(map(tuple, row["old"]))
        after = set(map(_key, row["checked"]))
        added.extend(p for p in row["checked"] if _key(p) not in before)
        added_files += bool(after - before)
        lost_pairs += sum(tuple(p) not in after for p in row["old"])

    def labels(records):
        return dict(Counter(p["label"] for p in records))

    def controls(field):
        outcomes = [ok for p in pairs for ok in p.get(field, {}).values()]
        return len(outcomes), sum(ok is not True for ok in outcomes)

    trials, errors = controls("controls")
    long_trials, long_errors = controls("longControls")
    return dict(
        n=len(rows), before=sum(bool(row["old"]) for row in rows),
        auto=sum(bool(row["checked"]) for row in rows),
        gains=sum(not row["old"] and bool(row["checked"]) for row in rows),
        lost=sum(bool(row["old"]) and not row["checked"] for row in rows),
        oldPairs=sum(len(row["old"]) for row in rows), lostPairs=lost_pairs,
        oldCrossFiles=sum(any(m != r for m, r in row["old"]) for row in rows),
        oldCrossPairs=sum(m != r for row in rows for m, r in row["old"]),
        crossFiles=sum(any(p["m"] != p["r"] for p in row["checked"]) for row in rows),
        gapFiles=sum(any(p["skipped"] for p in row["checked"]) for row in rows),
        pairs=len(pairs), crossPairs=len(cross), gapPairs=sum(bool(p["skipped"]) for p in pairs),
        verdict=labels(pairs), crossVerdict=labels(cross), candidate=labels(refs),
        crossCandidate=labels(p for p in refs if p["m"] != p["r"]),
        compatibleNo=sum(p.get("compatible") is True for p in refs),
        missedYes=sum(p["label"] == "yes" for p in refs) - sum(p["label"] == "yes" for p in pairs),
        alerts=sum(p["conflict"] for p in pairs),
        arithmeticIssues=sum(bool(set(row["issues"]) - {"control", "long-control"}) for row in rows),
        trials=trials, controlErrors=errors,
        misses=dict(Counter(row["reason"] for row in rows if row["reason"])),
        addedFiles=added_files, addedPairs=len(added), addedVerdict=labels(added),
        longFiles=sum(any(_long(p) for p in row["checked"]) for row in rows),
        longPairs=len(long_pairs), longVerdict=labels(long_pairs),
        longTrials=long_trials, longControlErrors=long_errors,
        totalTrials=trials + long_trials, totalControlErrors=errors + long_errors,
        supplementalCandidate=labels(p for p in refs if p.get("supplemental")),
        supplementalVerdict=labels(p for p in pairs if p.get("supplemental")),
    )


def main(old, new, group):
    if group not in groups:
        raise ValueError("Unknown group")
    manifest = EV / f"{group}.json"
    if group in PRIOR_GROUPS and not manifest.is_file():
        manifest = PRIOR / manifest.name
    items = json.loads(manifest.read_bytes())["entries"]
    if len(items) != (180 if group == "baseline" else 60):
        raise ValueError("Incomplete manifest")
    rows = []
    for i, item in enumerate(items, 1):
        raw = load_blob(item)
        row = measure(raw, old, new)
        rows.append(dict(group=group, index=i, repo=item["repo"], blob=item["blob"],
                         sha256=sha(raw), **row))
        if i % 20 == 0:
            print(group, i, flush=True)
    metrics = stats(rows)
    EV.mkdir(exist_ok=True)
    (EV / f"{group}-results.json").write_text(
        json.dumps(dict(metrics=metrics, rows=rows), indent=2) + "\n", encoding="utf-8")
    print(metrics)
    if metrics["totalControlErrors"] or metrics["arithmeticIssues"] or metrics["verdict"].get("no", 0):
        raise SystemExit(1)


if __name__ == "__main__":
    main(*sys.argv[1:])
