"""Blind supplement for saved outputs of metrics calculated in earlier cells.

Only the inventory's cell numbers, multiplicities and dimensions are used. The
labels describe static ordered input bindings. They cannot establish kernel
history, object identity, or equality of the values behind distinct bindings.
"""

import ast
from collections import Counter, defaultdict
from dataclasses import dataclass

from corpus9.reference import (
    _MATRIX, _METRICS, _OUTPUT_NAMES, _READS, _REPORT, _function,
    _intervening, _operands, _parse,
)


@dataclass(frozen=True)
class _Metric:
    kind: str
    cell: int
    start: int  # Earliest alias needed to establish an input binding.
    inputs: tuple | None


def _unreliable(cell, run):
    outputs = cell.get("outputs", [])
    return (not isinstance(outputs, list) or len(outputs) > 2048
            or any(not isinstance(out, dict)
                   or out.get("output_type") not in ("stream", "display_data", "execute_result")
                   or (out.get("output_type") == "stream" and out.get("name") not in ("stdout", "stderr"))
                   or (out.get("output_type") == "execute_result" and
                       (type(out.get("execution_count")) is not int
                        or out["execution_count"] != run)) for out in outputs))


def _shadows(stmt):
    """Conservatively reject visible overrides of metric and display functions."""
    reserved = _OUTPUT_NAMES | _READS
    for node in ast.walk(stmt):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                name = alias.asname or alias.name.split(".")[0]
                if name == "*":
                    return True
                if name not in reserved:
                    continue
                module = node.module if isinstance(node, ast.ImportFrom) else ""
                if module == "sklearn.metrics" and name == alias.name and name in _READS:
                    continue
                if module == "IPython.display" and name == alias.name == "display":
                    continue
                if (name in {"metrics", "skmetrics"} and
                        (module == "sklearn" and alias.name == "metrics"
                         or not module and alias.name == "sklearn.metrics")):
                    continue
                if not module and name == "sklearn" and alias.name in {"sklearn", "sklearn.metrics"}:
                    continue
                return True
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if node.name in reserved:
                return True
        elif isinstance(node, ast.Name) and not isinstance(node.ctx, ast.Load) and node.id in reserved:
            return True
        elif (isinstance(node, ast.Attribute) and not isinstance(node.ctx, ast.Load)
              and node.attr in reserved):
            return True
    return False


def _displays(stmt, last):
    """Identify a single exposed value, ignoring plain headings and scalar scores."""
    if not isinstance(stmt, ast.Expr):
        return []
    expr = stmt.value
    if _function(expr) in {"print", "display"}:
        if expr.keywords:
            return [None]
        values = []
        for arg in expr.args:
            if isinstance(arg, ast.Constant):
                literal = arg.value.lower() if isinstance(arg.value, str) else ""
                if "[[" not in literal and not ("precision" in literal and "support" in literal):
                    continue
            values.append(arg)
        if len(values) > 1:
            return [None]
    elif last:
        values = [expr]
    else:
        return []
    return [v for v in values if _function(v) not in _READS - _OUTPUT_NAMES]


def _trace(cells, endpoints):
    # Assign version tokens to names at writes. Aliasing copies the current
    # token or metric snapshot. Later writes cannot edit a saved snapshot.
    bindings, results = {}, {}
    seen = defaultdict(dict)
    watched = set()
    delayed, shown, issues, runs = set(), defaultdict(list), {}, {}
    shadow = False

    def metric(expr, i):
        kind = _function(expr)
        if kind not in _METRICS:
            return None
        names = _operands(expr)
        if not names or any(isinstance(n, (ast.Call, ast.NamedExpr)) and n is not expr
                            for n in ast.walk(expr)):
            return _Metric(kind, i, i, None)
        watched.update(names)
        inputs = [bindings.get(name, ((name, None), None)) for name in names]
        return _Metric(kind, i, min(t or i for _, t in inputs), tuple(v for v, _ in inputs))

    for i, cell in enumerate(cells, 1):
        if not isinstance(cell, dict):
            issues[i] = "invalid-cell"
            continue
        if cell.get("cell_type") in ("markdown", "raw"):
            continue
        if cell.get("cell_type") != "code":
            issues[i] = "invalid-cell"
            continue
        run = runs[i] = cell.get("execution_count")
        if _unreliable(cell, run):
            issues[i] = "unreliable-output"
        body = _parse(cell)
        if body is None:
            issues[i] = "unparsed-cell"
            continue
        for pos, stmt in enumerate(body):
            shadow = shadow or _shadows(stmt)
            if shadow:
                issues.setdefault(i, "shadowed-name")
            if i in endpoints:
                root = stmt.value if isinstance(stmt, ast.Expr) else None
                if any(node is not root and _function(node) in {"print", "display"}
                       for node in ast.walk(stmt)):
                    issues.setdefault(i, "ambiguous-display")
            simple_alias = isinstance(stmt, ast.Assign) and isinstance(stmt.value, ast.Name)
            if _intervening([stmt], set() if simple_alias else watched) is None:
                issues.setdefault(i, "possible-side-effect")
            if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(
                    stmt.targets[0], ast.Name):
                name, value = stmt.targets[0].id, stmt.value
                if isinstance(value, ast.Name):
                    token, start = bindings.get(value.id, ((value.id, None), None))
                    bindings[name] = token, start or i
                    watched.update((name, value.id))
                    result = results.get(value.id)
                    seen[name].update(seen[value.id])
                else:
                    result = metric(value, i)
                    if result and name in (_operands(value) or ()):
                        issues.setdefault(i, "alias-or-shadow")
                    bindings[name] = ((name, (i, pos)), None)
                results[name] = result
                if result:
                    watched.add(name)
                    seen[name][result.kind] = result.cell
                continue
            if isinstance(stmt, ast.Assign):
                issues.setdefault(i, "complex-assignment")
            if i not in endpoints:
                continue
            for value in _displays(stmt, pos == len(body) - 1):
                result = results.get(value.id) if isinstance(value, ast.Name) else metric(value, i)
                if result:
                    shown[i, result.kind].append(result)
                    if result.cell < i:
                        delayed.add((i, result.kind))
                else:
                    # Preserve a candidate for an overwritten or ambiguously
                    # printed result, but never give it a decisive label.
                    for node in ast.walk(stmt.value):
                        if isinstance(node, ast.Name):
                            delayed.update((i, kind) for kind, at in seen[node.id].items()
                                           if at < i)
                    issues.setdefault(i, "ambiguous-display")
    return delayed, shown, issues, runs


def long_reference(book, inventory):
    """Return up to 500 distinct equal-dimension pairs with a delayed lookup."""
    cells = book.get("cells") if isinstance(book, dict) else None
    if not isinstance(cells, list) or len(cells) > 512:
        return []
    matrices, reports = inventory["matrices"], inventory["reports"]
    if not matrices or not reports:
        return []
    counts = Counter((entry["cell"], kind) for kind, entries in
                     ((_MATRIX, matrices), (_REPORT, reports)) for entry in entries)
    delayed, shown, issues, runs = _trace(cells, {i for i, _ in counts})
    if not delayed:
        return []

    def judge(m, r):
        keys = (m, _MATRIX), (r, _REPORT)
        if any(inventory.get("diagnostics", {}).get(k)
               for k in ("bookLimit", "skippedTexts", "skippedCells")):
            return "unclear", "incomplete-inventory"
        if any(counts[k] != 1 for k in keys):
            return "unclear", "multiple-outputs"
        if any(len(shown[k]) != 1 for k in keys):
            return "unclear", "unresolved-display"
        a, b = (shown[k][0] for k in keys)
        if not a.inputs or not b.inputs:
            return "unclear", "unsupported-operands"
        previous = None
        for i in range(min(a.start, b.start), max(m, r) + 1):
            if i in issues:
                return "unclear", issues[i]
            if i in runs:
                run = runs[i]
                if type(run) is not int or run < 1 or previous is not None and run != previous + 1:
                    return "unclear", "execution-order"
                previous = run
        if a.inputs == b.inputs:
            return "yes", "same-ordered-bindings"
        if a.inputs == b.inputs[::-1]:
            return "no", "reversed-arguments"
        for j, reason in enumerate(("different-truth-binding", "different-prediction-binding")):
            if a.inputs[j] != b.inputs[j]:
                return "no", "operand-reassigned" if a.inputs[j][0] == b.inputs[j][0] else reason

    by_size = defaultdict(dict)
    for entry in reports:
        by_size[len(entry["support"])][entry["cell"]] = None
    rows = []
    seen = set()
    for m, size in dict.fromkeys((v["cell"], len(v["matrix"])) for v in matrices):
        for r in by_size[size]:
            if (m, r) in seen or ((m, _MATRIX) not in delayed and (r, _REPORT) not in delayed):
                continue
            seen.add((m, r))
            label, reason = judge(m, r)
            rows.append(dict(m=m, r=r, label=label, reason=reason))
            if len(rows) == 500:
                return rows
    return rows
