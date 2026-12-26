"""Compare two unchanged single.mjs builds on a pinned shard of original bytes.

python3 -B .github/replay-distinct/confirm.py shard00 OLD_MODULE NEW_MODULE
The independent reference is fixed before either plugin is called. No kernel,
notebook imports, output rendering, synthetic cells or edits to originals.
"""
import json
import os
import re
import subprocess
import sys
from collections import Counter
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "replay-trace"))
from fingerprint import digest, fetch
from corpus8.independent import _interval, audit
from corpus10.evaluate import _key, _references, no_constant, scores, stats
from corpus10.long_reference import _unreliable

HERE = Path(__file__).resolve().parent


def execution_details(cells):
    """Scan all cells for duplicates, even if a repeated run lies outside the pair."""
    runs, bad, invalid = {}, set(), set()
    for i, cell in enumerate(cells, 1):
        if cell["cell_type"] != "code":
            continue
        n = cell.get("execution_count")
        if _unreliable(cell, n):
            bad.add(i)
        if type(n) is not int or not 1 <= n < 2**53:
            invalid.add(i)
            n = None
        runs[i] = n
    counts = Counter(runs.values())

    def describe(pair):
        end = max(_key(pair))
        start = end - pair["span"]
        seq = [(i, runs[i]) for i in range(start, end+1) if i in runs]
        duplicates = sorted({n for _, n in seq if n is not None and counts[n] > 1})
        gaps = [[i, j] for (i, a), (j, b) in zip(seq, seq[1:])
                if a is not None and b is not None and b != a+1]
        return dict(start=start, end=end, runs=seq, duplicates=duplicates, gaps=gaps,
                    invalid=[i for i, _ in seq if i in invalid], unreliable=[i for i, _ in seq if i in bad])

    return describe


def expected_scores(matrix, report, ordered):
    """Retain the independent unordered matching unless the link asserts class order."""
    result = scores(matrix, report)
    if result is None:
        return None
    rows = matrix["matrix"]
    predicted = list(map(sum, zip(*rows)))
    result.update(reportAccuracy=report["accuracy"], undefinedPrecision=0 in predicted)
    if not ordered:
        return result
    support = list(map(sum, rows))
    mismatch = support != report["support"]
    recall = metrics = None
    if not mismatch:
        def fits(i, field, hits, count):
            lo, hi = _interval(report[field][i])
            return count == 0 or lo <= Fraction(hits, count) <= hi

        recall = any(not fits(i, "recall", row[i], support[i]) for i, row in enumerate(rows))
        metrics = recall or any(
            not fits(i, "precision", row[i], predicted[i]) or
            not fits(i, "f1", 2*row[i], predicted[i]+support[i]) for i, row in enumerate(rows))
    result.update(supportConflict=mismatch, recallConflict=recall, metricsConflict=metrics,
                  conflict=bool(mismatch or result["accuracyConflict"] or metrics))
    return result


def verify_pair(pair, inventory):
    matrix, report = pair.pop("input")
    issues = []
    if matrix["cell"] != pair["m"] or matrix not in inventory["matrices"]:
        issues.append("matrix")
    if report["cell"] != pair["r"] or report not in inventory["reports"]:
        issues.append("report")
    expected = expected_scores(matrix, report, pair["link"].get("orderedLabels", False))
    if expected is None:
        issues.append("indeterminate")
    else:
        issues.extend(k for k, value in expected.items() if k not in pair or pair[k] != value)
    return issues


def combine(previous, current, refs):
    # Keep the original result schema for existing analysis, including old = [[m,r],...].
    old_fields = {"old" + k[0].upper() + k[1:]: v for k, v in previous.items()}
    return dict(**current, **old_fields, refs=refs,
                old=[list(_key(p)) for p in previous["checked"]])


def measure(raw, old, new):
    try:
        book = json.loads(raw.decode("utf-8-sig"), parse_constant=no_constant)
    except (ValueError, RecursionError):
        book = None
    cells = book.get("cells") if isinstance(book, dict) else None
    if (not isinstance(cells, list) or len(cells) > 200 or book.get("nbformat") != 4
            or any(not isinstance(c, dict) or c.get("cell_type") not in ("markdown", "code", "raw")
                   for c in cells)):
        empty = dict(checked=[], reason="format", issues=[], count=[0, 0], suggested=0,
                     manual=[], suggestions=[], missing=[], limited=None, hasOutput=None)
        return combine(empty, empty, [])

    inventory = audit(book)
    lookup = _references(book, inventory)
    trace = execution_details(cells)
    for ref in lookup.values():
        # A reference's distance is strictly between displayed cells. Plugin
        # origins may extend its own span but can never alter this judgment.
        distance = abs(ref["m"] - ref["r"])
        ref.update(distance=distance, span=distance, long=distance >= 4)
        if ref["long"]:
            ref["execution"] = trace(ref)

    env = {k: v for k, v in os.environ.items()
           if k.upper() in ("PATH", "SYSTEMROOT", "TEMP", "TMP", "HOME", "LANG")}
    command = ["node", str(HERE / "operands.mjs"), old, new]
    observations = json.loads(subprocess.check_output(
        command, input=raw, timeout=12, env=env, stderr=subprocess.PIPE))
    previous, current = observations["previous"], observations["current"]
    before = set(map(_key, previous["checked"]))
    after = set(map(_key, current["checked"]))
    for obs in (previous, current):
        obs["issues"] = []
        for pair in obs["checked"] + obs["suggestions"]:
            key = _key(pair)
            ref = lookup.get(key, dict(label="unclear", reason="no-independent-record"))
            pair.update(label=ref["label"], reason=ref["reason"], supplemental=ref.get("supplemental", False))
            if "span" not in pair:
                # Manual suggestions may have no producer information.
                distance = abs(pair["m"] - pair["r"])
                pair.update(distance=distance, span=distance, long=distance >= 4)
            pair["execution"] = trace(pair)
        for pair in obs["checked"]:
            key = _key(pair)
            pair.update(added=key not in before, lost=key not in after)
            pair["issues"] = verify_pair(pair, inventory)
            obs["issues"].extend(pair["issues"])
    row = combine(previous, current, list(lookup.values()))
    row.update(inventoryCount=[len(inventory["matrices"]), len(inventory["reports"])],
               diagnostics=inventory["diagnostics"])
    return row


def summarize(rows):
    def labels(pairs):
        return dict(Counter(p["label"] for p in pairs))

    metrics = stats(rows)
    old = [p for row in rows for p in row["oldChecked"]]
    new = [p for row in rows for p in row["checked"]]
    refs = [p for row in rows for p in row["refs"]]
    metrics.update(
        oldVerdict=labels(old), oldCrossVerdict=labels(p for p in old if p["distance"]),
        oldLongVerdict=labels(p for p in old if p["long"]),
        oldCrossLongVerdict=labels(p for p in old if p["distance"] and p["long"]),
        crossLongVerdict=labels(p for p in new if p["distance"] and p["long"]),
        longCandidate=labels(p for p in refs if p["long"]),
        addedCrossVerdict=labels(p for p in new if p["distance"] and p["added"]),
        lostCrossVerdict=labels(p for p in old if p["distance"] and p["lost"]),
        oldArithmeticIssues=sum(bool(r["oldIssues"]) for r in rows),
    )
    return metrics


def main(group, old, new):
    if not re.fullmatch(r"shard[0-9]+", group):
        raise ValueError("Invalid trial shard")
    manifest = (HERE / "finalchecks" / (group + ".json")).read_bytes()
    items = json.loads(manifest)
    rows = []
    for item in items:
        raw = fetch(item)  # authenticates both Git blob ID and any pinned SHA-256
        row = measure(raw, old, new)
        rows.append({**item, "group": item["part"], "sha256": digest(raw), **row})
    metrics = summarize(rows)
    phases = {phase: summarize([r for r in rows if r["phase"] == phase])
              for phase in sorted({r["phase"] for r in rows})}
    out = dict(metrics=metrics, phases=phases, rows=rows, manifestSha256=digest(manifest),
               oldModuleSha256=digest(Path(old).read_bytes()), newModuleSha256=digest(Path(new).read_bytes()))
    Path(group + "-trial.json").write_text(json.dumps(out, separators=(",", ":"), allow_nan=False) + "\n",
                                          encoding="utf-8")
    print(group, len(rows), metrics["oldCrossVerdict"], metrics["crossVerdict"],
          metrics["oldArithmeticIssues"], metrics["arithmeticIssues"])


if __name__ == "__main__":
    main(*sys.argv[1:])
