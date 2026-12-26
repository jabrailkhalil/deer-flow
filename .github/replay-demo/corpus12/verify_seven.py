"""Recheck seven.json against five original blobs. Run with Python 3.10+ and no dependencies.

python -B corpus12/verify_seven.py [evidence-v12]
Reads notebook JSON, parses Python as data, and writes verified-seven.json only.
This is a fixed-sample audit. Supplemental checks and reading notes use one-based cell IDs.
"""
import ast
import hashlib
import json
import math
import re
import sys
from collections import Counter
from fractions import Fraction as F
from pathlib import Path


def source(c):
    return "".join(c["source"])


def saved(c):
    return "".join("".join(o["text"] if o.get("name") == "stdout" else o["data"]["text/plain"])
                   for o in c.get("outputs", [])
                   if o.get("name") == "stdout" or o["output_type"] == "execute_result")


def inspect(cells):
    seq = [(c["execution_count"], i) for i, c in cells.items()
           if c["cell_type"] == "code" and c.get("execution_count") is not None]
    counts = Counter(n for n, i in seq)
    audit = dict(executed=len(seq), execution_range=[min(counts), max(counts)],
                 duplicate_counts=[n for n in counts if counts[n] > 1],
                 backwards_cell_pairs=[[i, j] for (a, i), (b, j) in zip(seq, seq[1:]) if b < a],
                 missing_inside_range=sorted(set(range(min(counts), max(counts)+1)) - counts.keys()),
                 result_counter_mismatch=[], errors=[], unparsed_cells=[])
    for i, c in cells.items():
        for out in c.get("outputs", []):
            if out["output_type"] == "execute_result" and out.get("execution_count") != c["execution_count"]:
                audit["result_counter_mismatch"].append(i)
            if out["output_type"] == "error":
                audit["errors"].append(i)
    # Only the assignment, import and display forms observed in this sample.
    # Visit a for body once to record its write site, never run it or enter function scopes.
    env, imports, displays = {}, {}, {}

    def metric(x):
        if isinstance(x, ast.Name):
            return env.get(x.id, {}).get("metric")
        if not isinstance(x, ast.Call):
            return None
        fn = ast.unparse(x.func).split(".")
        fn[0] = imports.get(fn[0], fn[0])
        fq = ".".join(fn)
        if fq not in ("sklearn.metrics.confusion_matrix", "sklearn.metrics.classification_report"):
            return None
        args = [a.id for a in x.args]
        return dict(call=ast.unparse(x), cell=i, execution=n, line=x.lineno,
                    function=fq, inputs={name: env[name]["site"] for name in args}, arguments=args)

    def visit(body):
        for s in body:
            if isinstance(s, (ast.Import, ast.ImportFrom)):
                for a in s.names:
                    if isinstance(s, ast.ImportFrom):
                        imports[a.asname or a.name] = s.module + "." + a.name
                    else:
                        imports[a.asname or a.name.split(".")[0]] = a.name if a.asname else a.name.split(".")[0]
            elif isinstance(s, ast.Assign):
                binding = dict(site=dict(cell=i, execution=n, line=s.lineno, source=ast.unparse(s)),
                               metric=metric(s.value))
                for t in s.targets:
                    for x in ast.walk(t):
                        if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store):
                            env[x.id] = binding
            elif isinstance(s, ast.For):
                visit(s.body)
            elif isinstance(s, ast.Expr):
                v = s.value
                args = v.args if isinstance(v, ast.Call) and ast.unparse(v.func) == "print" else [v]
                for arg in args:
                    hit = metric(arg)
                    if hit:
                        displays[i] = dict(hit, display=ast.unparse(s), display_execution=n)

    for n, i in sorted(seq):
        try:
            body = ast.parse(source(cells[i])).body
        except SyntaxError:
            audit["unparsed_cells"].append(i)
            continue
        visit(body)
    return audit, displays


def matrix(text):
    rows = [[int(v) for v in re.findall(r"\d+", s)] for s in re.findall(r"\[([\d,\s]+)\]", text)]
    if not rows or any(len(row) != len(rows) for row in rows):
        raise ValueError("Expected one square matrix")
    return rows


def check(case, cells, displays, audit):
    key, m, r = case["key"], case["m"], case["r"]
    a, b = displays[m], displays[r]
    if not a["function"].endswith(".confusion_matrix") or not b["function"].endswith(".classification_report"):
        raise ValueError("Wrong displayed metric")
    same = a["arguments"] == b["arguments"] and a["inputs"] == b["inputs"]
    span = [a["execution"], b["execution"], a["display_execution"], b["display_execution"]]
    mat, text = matrix(saved(cells[m])), saved(cells[r])
    n = len(mat)
    support, predicted = list(map(sum, mat)), list(map(sum, zip(*mat)))
    tp = [row[i] for i, row in enumerate(mat)]
    total, correct = sum(support), sum(tp)
    acc = F(correct, total)
    scores = [[F(t, p), F(t, s), F(2*t, p+s)] for t, p, s in zip(tp, predicted, support)]
    macro = [sum(col)/n for col in zip(*scores)]
    weighted = [sum(x*s for x, s in zip(col, support))/total for col in zip(*scores)]
    labels = list(map(str, range(n)))
    if key == "set24-4":
        labels = ast.literal_eval(ast.parse(b["call"]).body[0].value.keywords[0].value)
    if key == "set26-16":
        labels = re.findall(r"'([^']+)'", saved(cells[17]))  # le.classes_, inverse_transform(0..7)
    expected = {name: [*row, s] for name, row, s in zip(labels, scores, support, strict=True)}
    if re.search(r"(?m)^\s*micro avg\s", text):
        expected["micro avg"] = [acc, acc, acc, total]
    else:
        expected["accuracy"] = [acc, total]
    expected.update({"macro avg": [*macro, total], "weighted avg": [*weighted, total]})
    lines = [line.split() for line in text.split("support", 1)[1].splitlines() if line.strip()]
    errors, extras, notes = [], {}, []
    for (name, row), tokens in zip(expected.items(), lines, strict=True):
        want = name.split() + [f"{float(x):.2f}" for x in row[:-1]] + [str(row[-1])]
        if tokens != want:
            errors.append(dict(expected=want, saved=tokens))

    def scalar(name, seen, want):
        extras[name] = float(seen)
        if not math.isclose(float(seen), float(want), rel_tol=0, abs_tol=1e-12):
            errors.append(dict(field=name, expected=float(want), saved=float(seen)))

    if n == 2:
        values = dict(accuracy=acc, recall=scores[1][1], specificity=scores[0][1],
                      precision=scores[1][0], f1=scores[1][2])
        if key == "set21-22":
            del values["specificity"]
            notes.append("Both metrics are assigned in cell 51. AUC in cell 52 uses probabilities and cannot be recovered from hard counts.")
        lines = saved(cells[52 if key == "set21-22" else m]).splitlines()
        for name, want in values.items():
            line, = [s for s in lines if s.lower().startswith(name)]
            scalar(name, line.split(":")[-1], want)
        if key == "set21-42":
            headings = [s.strip() for s in lines + text.splitlines() if "Season" in s]
            notes.append("Saved captions: " + " | ".join(x.split(":")[0] for x in headings))
            if len(set(re.findall(r"for (\d{4})", " ".join(headings)))) > 1:
                notes.append("Cell 12 labels precision_21 as 2020. Its calculation and value agree with 2021, report 2021-22.")
    elif key == "set24-4":
        scalar("accuracy", saved(cells[23]), acc)
        for i, val in enumerate(re.findall(r"\d+\.\d*", saved(cells[24]))):
            scalar("precision_" + str(i), val, scores[i][0])
        scalar("macro_precision", saved(cells[25]), macro[0])
        actual, guess = [list(map(int, re.findall(r"\d+", s))) for s in saved(cells[27]).splitlines() if s]
        rebuilt = [[0]*n for _ in range(n)]
        for i, j in zip(actual, guess, strict=True):
            rebuilt[i][j] += 1
        if rebuilt != mat:
            errors.append("Cell 27 arrays disagree with matrix")
        notes.append("Cell 27 prints the two 30-element test arrays. They allow reconstruction of every count. Training cells 17-21 use different variables despite identical accuracy.")
    elif key == "set24-7":
        old = matrix(saved(cells[12]))
        example = [list(map(int, s.split("|")[2:-1])) for s in source(cells[20]).splitlines() if s.startswith("| 真")]
        prev = displays[12]["inputs"]["YtestP"]["cell"]
        old_correct = sum(row[i] for i, row in enumerate(old))
        notes.append(f"Cell 12 has {old_correct}/{sum(map(sum, old))} correct using YtestP from cell {prev}. Cell 16 reassigns it inside range(max_trial), max_trial=100. Both accuracies round to 0.98.")
        notes.append(f"Cells 20-21 explicitly describe an example (上の表の値は例), with class 0 recall {example[0][0]}/{sum(example[0])}, versus {tp[0]}/{support[0]} saved. Both round to 0.98. Title says MNIST but cell 4 calls load_digits().")
    elif key == "set26-16":
        scalar("accuracy", saved(cells[25]), acc)
        notes.append("Cell 14 prints y_val.size as testing size. Cell 23 passes X_val, y_val to the test parameters in cell 22. Its SVC 'test' micro F1 0.5312 therefore describes validation. Cells 24-26 use X_test, y_test. Encoding is fitted separately on each split.")
    return dict(key=key, m=m, r=r, matrix=a, report=b, same_bound_inputs=same,
                missing_executions_in_metric_span=[x for x in audit["missing_inside_range"] if min(span) <= x <= max(span)],
                correct=correct, total=total, accuracy=float(acc), labels=labels, support=support,
                predicted=predicted, diagonal=tp, precision_recall_f1=[list(map(float, s)) for s in scores],
                macro=list(map(float, macro)), weighted=list(map(float, weighted)),
                report_numbers_checked=sum(map(len, expected.values())), auxiliary_scores=extras,
                numeric_discrepancies=errors, notes=notes)


def main(root):
    cases = json.loads((root / "seven.json").read_bytes())
    books, audits, results = {}, {}, []
    for case in cases:
        key, blob = case["key"], case["blob"]
        if key not in books:
            data = (root / "scratch" / (blob + ".bin")).read_bytes()
            git_id = hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
            digest = hashlib.sha256(data).hexdigest()
            cells = dict(enumerate(json.loads(data)["cells"], 1))
            audit, displays = inspect(cells)
            audits[key] = dict(audit, blob=git_id, sha256=digest, path=case["path"])
            books[key] = cells, displays
        if (audits[key]["blob"], audits[key]["sha256"]) != (blob, case["sha256"]):
            raise ValueError("Original byte digest mismatch")
        results.append(check(case, *books[key], audits[key]))
    summary = dict(notebooks=len(books), pairs=len(results),
                   same_bound_inputs=sum(x["same_bound_inputs"] for x in results),
                   report_numbers_checked=sum(x["report_numbers_checked"] for x in results),
                   auxiliary_scores_checked=sum(len(x["auxiliary_scores"]) for x in results),
                   pairs_with_numeric_discrepancies=sum(bool(x["numeric_discrepancies"]) for x in results))
    result = dict(scope="Static evidence only. Cells are one-based. Execution counters do not prove a fresh run or exclude hidden state. Class scores use row=truth, column=prediction. Reports checked at two decimals, supports exactly, auxiliary scores within 1e-12. Only the Iris notebook also prints full test labels and predictions. Notes include manual reading of source and captions.",
                  summary=summary, notebooks=audits, pairs=results)
    (root / "verified-seven.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / "evidence-v12")
