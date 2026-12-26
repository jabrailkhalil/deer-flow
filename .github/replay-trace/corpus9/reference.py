"""Conservative source labels for a saved-output inventory, independent of scores.

The unit is a distinct (matrix cell, report cell), including Markdown in numbering.
These are static judgments about operand bindings, not proof of kernel history.
Notebook code is only parsed. No source text, identifiers or exceptions are returned.
"""

import ast
from collections import Counter, defaultdict
from functools import lru_cache
import warnings


_MATRIX = "confusion_matrix"
_REPORT = "classification_report"
_METRICS = {_MATRIX, _REPORT}
_OUTPUT_NAMES = _METRICS | {"print", "display", "metrics", "skmetrics", "sklearn"}
_READS = _METRICS | {"print", "display", "accuracy_score", "precision_score",
                     "recall_score", "f1_score", "roc_auc_score", "len", "round"}
_ESTIMATORS = {"SVC", "LinearSVC", "LogisticRegression", "KNeighborsClassifier",
               "DecisionTreeClassifier", "RandomForestClassifier", "GaussianNB",
               "MultinomialNB", "GradientBoostingClassifier", "AdaBoostClassifier",
               "XGBClassifier", "GridSearchCV"}
_LIMIT = 500


def _function(node):
    if not isinstance(node, ast.Call):
        return None
    if isinstance(node.func, ast.Name):
        return node.func.id
    if isinstance(node.func, ast.Attribute):
        base = node.func.value
        if (isinstance(base, ast.Name) and base.id in {"metrics", "skmetrics"}
                or isinstance(base, ast.Attribute) and base.attr == "metrics"
                and isinstance(base.value, ast.Name) and base.value.id == "sklearn"):
            return node.func.attr
    return None


def _parse(cell):
    parts = cell.get("source")
    if isinstance(parts, list) and len(parts) <= 8192 and all(isinstance(s, str) for s in parts):
        if sum(map(len, parts)) <= 65536:
            parts = "".join(parts)
    if not isinstance(parts, str) or len(parts) > 65536:
        return None
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return ast.parse(parts).body
    except (SyntaxError, ValueError, RecursionError, OverflowError):
        return None


def _operands(call):
    if len(call.args) > 2:
        return None
    args = dict(zip(("y_true", "y_pred"), call.args))
    for kw in call.keywords:
        if kw.arg in ("y_true", "y_pred") and kw.arg not in args:
            args[kw.arg] = kw.value
        elif kw.arg in ("labels", "sample_weight", "normalize") and (
                isinstance(kw.value, ast.Constant) and kw.value.value is None):
            continue
        elif _function(call) == _REPORT and kw.arg in ("digits", "target_names", "zero_division"):
            continue
        else:
            return None
    if len(args) != 2 or not all(isinstance(v, ast.Name) for v in args.values()):
        return None
    return args["y_true"].id, args["y_pred"].id


def _displayed(body, pos, value):
    stmt = body[pos]
    if not isinstance(stmt, ast.Expr):
        return False
    if stmt.value is value:
        return pos == len(body) - 1
    call = stmt.value
    return (_function(call) in {"print", "display"} and not call.keywords
            and value in call.args and all(arg is value or isinstance(arg, ast.Constant)
                                           for arg in call.args))


def _locate(body, kind):
    """Only direct top-level output or a uniquely printed local assignment."""
    calls = [(p, node) for p, stmt in enumerate(body) for node in ast.walk(stmt)
             if _function(node) == kind]
    if len(calls) != 1:
        return None
    pos, call = calls[0]
    operands = _operands(call)
    if not operands or any(isinstance(n, (ast.NamedExpr, ast.Call)) and n is not call
                           for n in ast.walk(call)):
        return None
    if _displayed(body, pos, call):
        return pos, operands
    stmt = body[pos]
    if not (isinstance(stmt, ast.Assign) and stmt.value is call and len(stmt.targets) == 1
            and isinstance(stmt.targets[0], ast.Name)):
        return None
    name = stmt.targets[0].id
    if name in operands:
        return None
    for p in range(pos + 1, len(body)):
        uses = [node for node in ast.walk(body[p]) if isinstance(node, ast.Name) and node.id == name]
        if uses:
            if len(uses) == 1 and _displayed(body, p, uses[0]):
                return pos, operands
            break
    return None


def _ambiguous_prefix(statements, watched):
    """Reject explicit aliases and shadowed metric or display names in the local setup."""
    for stmt in statements:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if stmt.name in _OUTPUT_NAMES:
                return True
        elif isinstance(stmt, ast.Assign):
            names = {node.id for node in stmt.targets if isinstance(node, ast.Name)}
            if names & _OUTPUT_NAMES or len(names & watched) > 1:
                return True
            if names & watched and isinstance(stmt.value, ast.Name) and stmt.value.id in watched:
                return True
        elif isinstance(stmt, ast.ImportFrom) and stmt.module != "sklearn.metrics":
            if any((n.asname or n.name) in _METRICS for n in stmt.names):
                return True
    return False


def _intervening(statements, watched):
    """Track plain rebinding. Conditional writes, mutations and unknown calls abstain."""
    changed = set()
    models = set()
    for stmt in statements:
        constructor = None
        if isinstance(stmt, ast.Assign) and all(isinstance(t, ast.Name) for t in stmt.targets):
            targets = {t.id for t in stmt.targets}
            if targets & (_READS | _ESTIMATORS | _OUTPUT_NAMES):
                return None
            models.difference_update(targets)
            if _function(stmt.value) in _ESTIMATORS and not targets & watched:
                constructor = stmt.value
                models.update(targets)
            if targets & watched:
                if isinstance(stmt.value, ast.Name) and stmt.value.id in watched:
                    return None  # Possible alias, including self-assignment.
                changed.update(targets)
        elif isinstance(stmt, (ast.ImportFrom, ast.Import)):
            if any((n.asname or n.name.split(".")[0]) in (watched | models) or n.name == "*"
                   for n in stmt.names):
                return None
            continue
        elif not isinstance(stmt, (ast.Expr, ast.Pass)):
            return None
        for node in ast.walk(stmt):
            if isinstance(node, (ast.NamedExpr, ast.comprehension, ast.Await, ast.Yield)):
                return None
            if isinstance(node, ast.Call) and _function(node) not in _READS:
                # Common between two evaluations: construct and fit a fresh
                # classifier on unrelated training data, then rebind y_pred.
                if node is constructor or (
                        isinstance(node.func, ast.Attribute) and node.func.attr == "fit"
                        and isinstance(node.func.value, ast.Name) and node.func.value.id in models):
                    if any(isinstance(v, ast.Name) and v.id in watched for v in ast.walk(node)):
                        return None
                    continue
                if not (isinstance(node.func, ast.Attribute)
                        and node.func.attr in {"predict", "predict_proba", "score"}
                        and isinstance(node.func.value, ast.Name)
                        and node.func.value.id not in watched):
                    return None
    return changed


def reference(book, inventory):
    """Return labels for at most 500 distinct equal-dimension cell pairs in file order."""
    cells = book.get("cells", []) if isinstance(book, dict) else []
    matrices, reports = inventory["matrices"], inventory["reports"]
    counts = {kind: Counter(v["cell"] for v in entries)
              for kind, entries in ((_MATRIX, matrices), (_REPORT, reports))}
    report_cells = defaultdict(dict)
    for entry in reports:
        report_cells[len(entry["support"])][entry["cell"]] = None

    @lru_cache(maxsize=None)
    def body(i):
        return _parse(cells[i - 1])

    @lru_cache(maxsize=None)
    def locate(i, kind):
        return _locate(body(i), kind) if body(i) else None

    def judge(m, r):
        if counts[_MATRIX][m] != 1 or counts[_REPORT][r] != 1:
            return "unclear", "multiple-outputs"
        lo, hi = sorted((m, r))
        order = []
        for i in range(lo, hi + 1):
            cell = cells[i - 1]
            if not isinstance(cell, dict):
                return "unclear", "invalid-cell"
            if cell.get("cell_type") != "code":
                continue
            run = cell.get("execution_count")
            outputs = cell.get("outputs", [])
            if not isinstance(outputs, list) or any(
                    not isinstance(out, dict) or out.get("output_type") == "error" or (
                    out.get("output_type") == "execute_result" and out.get("execution_count") != run)
                    for out in outputs):
                return "unclear", "unreliable-output"
            if m != r and (type(run) is not int or run < 1 or (order and run != order[-1] + 1)):
                return "unclear", "execution-order"
            order.append(run)
            if body(i) is None:
                return "unclear", "unparsed-cell"
        a, b = locate(m, _MATRIX), locate(r, _REPORT)
        if not a or not b:
            return "unclear", "unresolved-call"
        (start, pos), (end, stop) = sorted(((m, a[0]), (r, b[0])))
        statements = (stmt for i in range(start, end + 1)
                      if cells[i - 1].get("cell_type") == "code"
                      for j, stmt in enumerate(body(i)) if (start, pos) < (i, j) < (end, stop))
        left, right = a[1], b[1]
        watched = set(left + right)
        if _ambiguous_prefix(body(start)[:pos], watched):
            return "unclear", "alias-or-shadow"
        changed = _intervening(statements, watched)
        if changed is None:
            return "unclear", "possible-side-effect"
        if left != right:
            if left == right[::-1]:
                return "no", "reversed-arguments"
            if left[0] != right[0]:
                return "no", "different-truth-binding"
            return "no", "different-prediction-binding"
        if changed:
            return "no", "operand-reassigned"
        return "yes", "same-ordered-bindings"

    rows = []
    seen = set()
    for entry in matrices:
        m = entry["cell"]
        for r in report_cells[len(entry["matrix"])]:
            if (m, r) in seen:
                continue
            seen.add((m, r))
            label, reason = judge(m, r)
            rows.append(dict(m=m, r=r, label=label, reason=reason))
            if len(rows) >= _LIMIT:
                return rows
    return rows
