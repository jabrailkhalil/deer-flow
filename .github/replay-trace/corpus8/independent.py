"""Independent inventory of saved text and arithmetic for explicitly chosen pairs.

No source inspection, notebook execution, automatic pairing or inference of labels.
Cell numbers are one-based and include Markdown. Repeated outputs count separately.
"""

from collections import Counter, defaultdict
from fractions import Fraction
from math import ceil, floor
import re


_LIMIT = 40
_REPORT_LIMIT = 100
_COUNT = re.compile(r"(?:0|[1-9][0-9]{0,14})")
_VALUE = re.compile(r"(?:0\.[0-9]{1,6}|1\.0{1,6})")
_HEADER = ["precision", "recall", "f1-score", "support"]
_RESERVED = {"accuracy", "macro avg", "weighted avg", "avg / total", "samples avg", "micro avg"}
_START = re.compile(r"^(?:[^\[\]\x00-\x1f]{0,159}[ \t:=])?((?:array\()?\[\[)")
_ARRAY_END = re.compile(r"\]\](?:,\s*dtype=u?int(?:8|16|32|64))?\)$")


def _integer(s):
    if not _COUNT.fullmatch(s):
        raise ValueError
    return int(s)


def _matrix(rows, start, opening):
    """Consume only a bounded square NumPy printout or integer array repr."""
    array = opening.group(1).startswith("array(")
    parts = []
    length = 0
    for i in range(start, min(start + 1024, len(rows))):
        line = rows[i] if i != start else rows[i][opening.start(1):]
        length += len(line)
        if length > 65536 or not line or (i != start and _START.match(line)):
            raise ValueError
        parts.append(line)
        if line.endswith(")" if array else "]]"):
            break
    else:
        raise ValueError
    text = "\n".join(parts)
    if array:
        end = _ARRAY_END.search(text)
        if not end:
            raise ValueError
        fields = re.split(r"\]\s*,\s*\[", text[len("array([["):end.start()], maxsplit=_LIMIT)
    else:
        fields = re.split(r"\]\s+\[", text[2:-2], maxsplit=_LIMIT)
    if not 2 <= len(fields) <= _LIMIT:
        raise ValueError
    matrix = []
    for field in fields:
        numbers = field.split(",", _LIMIT) if array else field.split(None, _LIMIT)
        if len(numbers) != len(fields):
            raise ValueError
        matrix.append([_integer(v.strip()) for v in numbers])
    return matrix


def _report(rows, start):
    """Validate all rows, including aggregate totals, before exposing observations."""
    if rows[start + 1]:
        raise ValueError
    labels, support, recall, precision, f1 = set(), [], [], [], []
    digits = None

    def metric(s):
        nonlocal digits
        if not _VALUE.fullmatch(s):
            raise ValueError
        if digits is None:
            digits = len(s)
        if len(s) != digits:
            raise ValueError
        return s

    def values(line):
        label, precision, sensitivity, f1, weight = line.rsplit(None, 4)
        if not label.isprintable():
            raise ValueError
        scores = metric(precision), metric(sensitivity), metric(f1)
        return " ".join(label.split()), scores, _integer(weight)

    pos = start + 2
    while rows[pos]:
        if len(labels) >= _REPORT_LIMIT:
            raise ValueError
        name, (p, r, f), n = values(rows[pos])
        if name in labels or name.casefold() in _RESERVED:
            raise ValueError
        labels.add(name)
        support.append(n)
        precision.append(p)
        recall.append(r)
        f1.append(f)
        pos += 1
    total = sum(support)
    if len(labels) < 2 or not total:
        raise ValueError
    pos += 1
    accuracy = None
    if rows[pos].startswith("accuracy"):
        label, value, count = rows[pos].split()
        if label != "accuracy" or _integer(count) != total:
            raise ValueError
        accuracy = metric(value)
        pos += 1
        summaries = ("macro avg", "weighted avg")
    elif rows[pos].split()[:2] == ["micro", "avg"]:
        summaries = ("micro avg", "macro avg", "weighted avg")
    else:
        summaries = ("avg / total",)
    for expected in summaries:
        label, _, count = values(rows[pos])
        if label != expected or count != total:
            raise ValueError
        pos += 1
    return {"accuracy": accuracy, "support": support, "recall": recall,
            "precision": precision, "f1": f1}


def _scan(text, index, result, stats):
    rows = [s.strip(" \t") for s in text.replace("\r\n", "\n").split("\n")]
    for i, line in enumerate(rows):
        if not line:
            continue
        opening = _START.match(line)
        if opening:
            stats["matrixStarts"] += 1
            try:
                matrix = _matrix(rows, i, opening)
            except ValueError:
                continue
            result["matrices"].append({"cell": index, "matrix": matrix})
        elif line.split(None, 4) == _HEADER:
            stats["reportHeaders"] += 1
            try:
                report = _report(rows, i)
            except (ValueError, IndexError):
                continue
            if report["accuracy"] is None:
                pos = i + len(report["support"]) + 3
                stats["microReports" if rows[pos].startswith("micro") else "legacyReports"] += 1
            result["reports"].append({"cell": index, **report})


def _pieces(value):
    parts = [value] if isinstance(value, str) else value
    if not isinstance(parts, list) or len(parts) > 32768 or not all(isinstance(s, str) for s in parts):
        raise ValueError
    if sum(map(len, parts)) > 1048576:
        raise ValueError
    return "".join(parts)


def _texts(outputs, result, stats):
    # Jupyter text arrays are fragments. Consecutive stdout records may also
    # split a numeric token. Stderr never supplies bytes to stdout.
    pending = []
    size = 0
    for out in outputs:
        if not isinstance(out, dict):
            raise ValueError
        kind = out.get("output_type")
        if kind == "stream" and out.get("name") == "stderr":
            continue
        if kind == "stream" and out.get("name") == "stdout":
            text = _pieces(out.get("text"))
            if text.strip():
                result["stdout"] = True
            size += len(text)
            if size > 1048576:
                raise ValueError
            pending.append(text)
            continue
        if pending:
            yield "".join(pending)
            pending.clear()
            size = 0
        if kind in ("execute_result", "display_data"):
            data = out.get("data")
            if isinstance(data, dict) and "text/plain" in data:
                stats["plainOutputs"] += 1
                yield _pieces(data["text/plain"])
    if pending:
        yield "".join(pending)


def audit(book: dict) -> dict:
    """Inventory complete occurrences independently. Never match cells to each other."""
    stats = Counter()
    result = {"matrices": [], "reports": [], "stdout": False, "outputs": False}
    cells = book.get("cells") if isinstance(book, dict) else None
    if not isinstance(cells, list) or len(cells) > 512:
        return {**result, "diagnostics": {"invalidBook": 1}}
    remaining = 8 * 1024 * 1024
    for index, cell in enumerate(cells, 1):
        if not isinstance(cell, dict) or cell.get("cell_type") != "code":
            continue
        outputs = cell.get("outputs")
        if not isinstance(outputs, list) or not outputs:
            continue
        result["outputs"] = True
        if len(outputs) > 2048:
            stats["skippedCells"] += 1
            continue
        try:
            for text in _texts(outputs, result, stats):
                remaining -= len(text)
                if remaining < 0:
                    stats["bookLimit"] += 1
                    return {**result, "diagnostics": dict(stats)}
                if len(text) > 1048576 or text.count("\n") > 32768:
                    stats["skippedTexts"] += 1
                    continue
                _scan(text, index, result, stats)
        except ValueError:
            stats["skippedCells"] += 1
    return {**result, "diagnostics": dict(stats)}


def _interval(value):
    if not isinstance(value, str) or not _VALUE.fullmatch(value):
        raise ValueError
    center = Fraction(value)
    radius = Fraction(1, 2 * 10 ** (len(value) - 2))
    return center - radius, center + radius


def bounds(report):
    """Intersect integer hits implied by recall and accuracy. An inverted range is empty."""
    if not isinstance(report, dict) or report.get("accuracy") is None:
        return None
    support, recall = report.get("support"), report.get("recall")
    if not isinstance(support, list) or not isinstance(recall, list):
        return None
    if not 2 <= len(support) <= _REPORT_LIMIT or len(support) != len(recall) or any(
            type(n) is not int or not 0 < n < 10**15 for n in support):
        return None

    def hits(n, score):
        low, high = _interval(score)
        return max(0, ceil(n * low)), min(n, floor(n * high))

    total = sum(support)
    try:
        lower, upper = hits(total, report["accuracy"])
        classes = [hits(n, score) for n, score in zip(support, recall)]
    except ValueError:
        return None
    if any(lo > hi for lo, hi in classes):
        # A class with no possible integer count cannot be rescued by another
        # class with a wide range of possible counts.
        return {"minCorrect": 1, "maxCorrect": 0, "total": total}
    return {"minCorrect": max(lower, sum(lo for lo, _ in classes)),
            "maxCorrect": min(upper, sum(hi for _, hi in classes)), "total": total}


def _fits(diagonal, intervals):
    # For equal supports, assign the smallest available recall to the first
    # eligible interval that expires. This does not assume any class order.
    pending = sorted(intervals, key=lambda pair: pair[1])
    for actual in sorted(diagonal):
        for i, (low, high) in enumerate(pending):
            if low <= actual <= high:
                pending.pop(i)
                break
        else:
            return False
    return not pending


def verify(matrix, report):
    """Check a caller-selected pair. None means insufficient or unsupported data."""
    if isinstance(matrix, dict):
        matrix = matrix.get("matrix")
    if not isinstance(matrix, list) or not 2 <= len(matrix) <= _LIMIT or not isinstance(report, dict):
        return None
    if any(not isinstance(row, list) or len(row) != len(matrix) or
           any(type(n) is not int or not 0 <= n < 10**15 for n in row) for row in matrix):
        return None
    support, recall = report.get("support"), report.get("recall")
    if not isinstance(support, list) or not isinstance(recall, list) or "accuracy" not in report:
        return None
    if len(support) != len(matrix) or len(recall) != len(support) or any(
            type(n) is not int or not 0 < n < 10**15 for n in support):
        return None
    observed = list(map(sum, matrix))
    if not all(observed):
        return None
    correct = sum(row[i] for i, row in enumerate(matrix))
    total = sum(observed)
    accuracy_conflict = recall_conflict = None
    support_conflict = sorted(observed) != sorted(support)
    try:
        bounds = [_interval(s) for s in recall]
        if report["accuracy"] is not None:
            low, high = _interval(report["accuracy"])
            accuracy_conflict = not (low <= Fraction(correct, total) <= high)
    except ValueError:
        return None
    if not support_conflict:
        actual, expected = defaultdict(list), defaultdict(list)
        for i, n in enumerate(observed):
            actual[n].append(Fraction(matrix[i][i], n))
        for n, interval in zip(support, bounds):
            expected[n].append(interval)
        recall_conflict = any(not _fits(actual[n], expected[n]) for n in actual)
    return {"correct": correct, "total": total, "accuracyConflict": accuracy_conflict,
            "supportConflict": support_conflict, "recallConflict": recall_conflict}


def verify_scores(matrix, report):
    """Whether a single class permutation fits support, recall, precision and F1."""
    if isinstance(matrix, dict):
        matrix = matrix.get("matrix")
    if not isinstance(matrix, list) or not 2 <= len(matrix) <= _LIMIT or not isinstance(report, dict):
        return None
    size = len(matrix)
    if any(not isinstance(row, list) or len(row) != size or
           any(type(n) is not int or not 0 <= n < 10**15 for n in row) for row in matrix):
        return None
    columns = ("recall", "precision", "f1")
    if any(not isinstance(report.get(k), list) or len(report[k]) != size for k in ("support", *columns)):
        return None
    support = report["support"]
    actual = list(map(sum, matrix))
    if not all(actual) or any(type(n) is not int or not 0 < n < 10**15 for n in support):
        return None
    try:
        bounds = [[_interval(report[k][j]) for k in columns] for j in range(size)]
    except ValueError:
        return None

    choices = []
    for i, count in enumerate(actual):
        hits = matrix[i][i]
        predicted = sum(row[i] for row in matrix)
        # A zero prediction count leaves just precision undefined.
        scores = (Fraction(hits, count), Fraction(hits, predicted) if predicted else None,
                  Fraction(2 * hits, count + predicted))
        choices.append([j for j in range(size) if count == support[j] and
                        all(score is None or lo <= score <= hi
                            for score, (lo, hi) in zip(scores, bounds[j]))])

    # A perfect matching is required. Resolve competing candidates by reassigning
    # earlier rows along an augmenting path instead of committing to a greedy fit.
    assigned = [None] * size

    def assign(row, seen):
        for candidate in choices[row]:
            if candidate in seen:
                continue
            seen.add(candidate)
            if assigned[candidate] is None or assign(assigned[candidate], seen):
                assigned[candidate] = row
                return True
        return False

    return all(assign(i, set()) for i in range(size))
