"""Independent, offline check of the six observed v11 long examples.

Run with Python 3.10+ and the local original result shards and scratch blobs.
Notebook text is parsed into ASTs only. No cells, imports or outputs are evaluated.
The display formats below cover only these six examples.
"""
import ast
from collections import Counter, defaultdict
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1] / "evidence-v11"
FIELDS = ("precision", "recall", "f1")
METRICS = {"confusion_matrix", "classification_report", "accuracy_score",
           "precision_score", "recall_score", "f1_score"}


def require(test, context):
    if not test:
        raise ValueError(f"Unexpected or inconsistent saved evidence in {context}")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def display(cell):
    outputs = cell["outputs"]
    if not outputs:
        return ""
    out, = outputs
    kind = out["output_type"]
    if kind == "stream" and out["name"] == "stdout":
        return "".join(out["text"]).strip()
    if kind == "execute_result" and out["execution_count"] == cell["execution_count"]:
        return "".join(out["data"]["text/plain"]).strip()
    if kind == "display_data" and "image/png" in out["data"]:
        return None  # The image is not used as evidence.
    raise ValueError("Unsupported output")


def matrix_counts(text):
    if text.startswith("array("):
        s = re.fullmatch(r"array\(\[\[\s*(\d+),\s*(\d+)\],\s*\[\s*(\d+),\s*(\d+)\]\](?:, dtype=int64)?\)", text)
    else:
        s = re.fullmatch(r"\[\[\s*(\d+)\s+(\d+)\]\s+\[\s*(\d+)\s+(\d+)\]\]", text)
    require(s, "binary matrix")
    return tuple(map(int, s.groups()))


def measures(tp, fp, fn):
    return (Fraction(tp, tp + fp), Fraction(tp, tp + fn),
            Fraction(2 * tp, 2 * tp + fp + fn))


def fixed(value, places):
    # Round the exact integer ratio to the displayed precision, ties to even.
    scale = 10 ** places
    whole, part = divmod(round(value * scale), scale)
    return f"{whole}.{part:0{places}d}"


def check_report(text, scores, supports, accuracy):
    lines = [line.split() for line in text.splitlines() if line.strip()]
    require(len(lines) == 6 and lines[0] == ["precision", "recall", "f1-score", "support"], "report header")
    total = sum(supports)
    expected = []
    for label, metrics in enumerate(scores):
        expected.append([str(label), *(fixed(v, 2) for v in metrics), str(supports[label])])
    explicit = lines[3][0] == "accuracy"
    avg = fixed(accuracy, 2)
    expected.append(["accuracy", avg, str(total)] if explicit else ["micro", "avg", avg, avg, avg, str(total)])
    for name, weights in (("macro", (1, 1)), ("weighted", supports)):
        means = [sum(v * w for v, w in zip(col, weights)) / sum(weights) for col in zip(*scores)]
        expected.append([name, "avg", *(fixed(v, 2) for v in means), str(total)])
    require(lines[1:] == expected, "class rows, support or averages")
    return avg if explicit else None


def calls(tree):
    return [n for n in ast.walk(tree) if isinstance(n, ast.Call) and
            ast.unparse(n.func).split(".")[-1] in METRICS]


def inputs(call):
    require(len(call.args) == 2 and all(isinstance(v, ast.Name) for v in call.args), "metric arguments")
    return tuple(v.id for v in call.args)


def check_span(trees):
    first, = calls(trees[0])
    last, = calls(trees[-1])
    require(ast.unparse(first.func).split(".")[-1] == "confusion_matrix" and
            ast.unparse(last.func).split(".")[-1] == "classification_report", "endpoints")
    args = inputs(first)
    require(args[0] != args[1], "identical operands")
    for tree in trees:
        for node in ast.walk(tree):
            if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
                require(node.id not in args, "operand reassignment")
        for call in calls(tree):
            require(inputs(call) == args, "changed ordered operands")
            for kw in call.keywords:
                require(isinstance(kw.value, ast.Constant) and
                        (kw.arg, kw.value.value) in {("average", "binary"), ("pos_label", 0)}, "metric option")
    return args


def check_intermediate(cells, trees, values, scores, accuracy):
    """Check all printed or returned numbers in these examples, including both F1 formulas."""
    tn, fp, fn, tp = values
    labels = {"True Negatives (TN)": tn, "False Positives (FP)": fp,
              "False Negatives (FN)": fn, "True Positives (TP)": tp}
    metrics = {"Accuracy": "accuracy", "Precision": "precision", "Recall": "recall",
               "F1 Score": "f1", "F-Measure": "f1"}
    readings, figures = [], []

    def record(actual, kind, expected, cls=None):
        require(actual in expected, f"cell {index}, {kind}")
        readings.append({"cell": index, "quantity": kind, "class": cls, "display": actual})

    for (index, cell), tree in zip(cells[1:-1], trees[1:-1]):
        saved = display(cell)
        if saved is None:
            figures.append(index)
            continue
        if not saved:
            continue
        if saved.startswith("("):
            require(saved == str(values), "unpacked counts")
            for key, n in zip(("TN", "FP", "FN", "TP"), values):
                record(str(n), key, [str(n)])
            continue
        funcs = calls(tree.body[-1])
        for line in saved.splitlines():
            title, _, actual = line.rpartition(": ")
            if title in labels:
                record(actual, title[-3:-1], [str(labels[title])])
                continue
            if not title and not funcs:
                require(ast.unparse(tree).startswith(("sum([", "matrix.diagonal().sum()")), "correct count")
                record(actual, "correct", [str(tn + tp)])
                continue
            cls = 0 if any(kw.arg == "pos_label" for c in funcs for kw in c.keywords) else 1
            kind = metrics[title] if title else ast.unparse(funcs[-1].func).split(".")[-1].removesuffix("_score")
            value = accuracy if kind == "accuracy" else scores[cls][FIELDS.index(kind)]
            if title and any(isinstance(n, ast.FormattedValue) for n in ast.walk(tree)):
                expected = {fixed(value, 3)}
            else:
                expected = {str(float(value))}
                if kind == "f1":
                    p, r = map(float, scores[cls][:2])
                    expected.add(str(2 * p * r / (p + r)))
            record(actual, kind, expected, None if kind == "accuracy" else cls)
    return readings, figures


def verify(row, pair):
    blob = row["blob"]
    require(re.fullmatch(r"[a-f0-9]{40}", blob), "blob name")
    raw = (ROOT / "scratch" / f"{blob}.bin").read_bytes()
    require(digest(raw) == row["sha256"], "notebook SHA-256")
    book = json.loads(raw)
    m, r = pair["m"], pair["r"]
    require(1 <= m < r <= len(book["cells"]), "cell positions")
    code = [(i, c) for i, c in enumerate(book["cells"], 1) if c["cell_type"] == "code"]
    span = [(i, c) for i, c in code if m <= i <= r]
    require(span[0][0] == m and span[-1][0] == r, "code endpoints")
    runs = [c["execution_count"] for _, c in span]
    counts = Counter(c["execution_count"] for _, c in code)
    require(all(type(n) is int and n > 0 and n == runs[0] + i and counts[n] == 1
                for i, n in enumerate(runs)), "missing, repeated or out-of-order execution")
    trees = [ast.parse("".join(c["source"])) for _, c in span]
    operands = check_span(trees)
    normalized = [ast.dump(t, include_attributes=False) for t in trees]
    signature = digest(json.dumps(normalized, separators=(",", ":")).encode())
    values = matrix_counts(display(span[0][1]))
    tn, fp, fn, tp = values
    supports = (tn + fp, fn + tp)
    correct, total = tn + tp, sum(values)
    accuracy = Fraction(correct, total)
    scores = (measures(tn, fn, fp), measures(tp, fp, fn))
    shown = check_report(display(span[-1][1]), scores, supports, accuracy)
    readings, figures = check_intermediate(span, trees, values, scores, accuracy)
    # Only now compare with the stored result. No stored verdict is used to calculate metrics.
    require((pair["correct"], pair["total"], pair["reportAccuracy"], pair["conflict"]) ==
            (correct, total, shown, False), "stored check summary")
    return {
        "key": f"{row['group']}-{row['index']}", "blob": blob, "sha256": digest(raw),
        "m": m, "r": r, "codeCells": [i for i, _ in span], "executionCounts": runs,
        "operands": operands, "spanAstSha256": signature, "counts": dict(zip(("tn", "fp", "fn", "tp"), values)),
        "correct": correct, "total": total, "accuracy": float(accuracy), "reportAccuracy": shown,
        "accuracyEvidence": "explicit" if shown else "micro average only",
        "classes": [{"label": i, "support": supports[i], **dict(zip(FIELDS, map(float, vals)))}
                    for i, vals in enumerate(scores)],
        "reportMatches": True, "intermediate": readings, "skippedFigures": figures
    }


def main():
    cases = []
    for shard in sorted((ROOT / "final").glob("result-original*/original*-results.json")):
        for row in json.loads(shard.read_bytes())["rows"]:
            for pair in row["checked"]:
                if abs(pair["m"] - pair["r"]) >= 7:
                    cases.append(verify(row, pair))
    require(len(cases) == len({c["blob"] for c in cases}) == 6, "six distinct notebooks")
    groups = defaultdict(list)
    for case in cases:
        groups[case["spanAstSha256"]].append(case["key"])
    summary = {
        "verified": len(cases), "distinctSpanAsts": len(groups),
        "duplicateSpans": [v for v in groups.values() if len(v) > 1],
        "explicitAccuracy": sum(c["reportAccuracy"] is not None for c in cases),
        "intermediateNumbers": sum(len(c["intermediate"]) for c in cases),
        "skippedFigures": sum(len(c["skippedFigures"]) for c in cases),
    }
    result = {
        **summary,
        "method": "Saved binary matrix counts, with class 1 positive. Both class rows, supports and averages checked at displayed precision. Scalar F1 may use either count or harmonic arithmetic.",
        "duplicates": "Ordered code-cell AST dumps over the inclusive span, ignoring comments, whitespace, cell positions, prose and outputs.",
        "limits": "No notebook execution, raw prediction reconstruction or figure inspection. Saved execution numbers do not prove kernel state. Micro averages are not explicit accuracy rows.",
        "cases": cases,
    }
    (ROOT / "verified-six.json").write_bytes((json.dumps(result, indent=2) + "\n").encode())
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
