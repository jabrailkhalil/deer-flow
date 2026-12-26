"""Emit deterministic Notebook Replay controls as JSON, using only the stdlib.

Run python controls.py or import generate(). Matrix rows are actual classes,
columns are predictions. Labels and supports stay fixed within each pair.
"""

import json
from fractions import Fraction


# Each fixture gives a name, ordered labels and two confusion matrices.
# A missing second matrix denotes an identical replay.
FIXTURES = (
    ("minority", ("0", "1", "2"),
     ((72, 5, 3), (4, 9, 2), (1, 0, 4)),
     ((73, 4, 3), (4, 9, 2), (2, 0, 3))),

    # At two places the compensating gain in the largest group is invisible.
    ("rare-event", ("routine event", "delayed event", "urgent escalation"),
     ((270, 20, 10), (6, 18, 1), (0, 0, 5)),
     ((271, 19, 10), (6, 18, 1), (1, 0, 4))),

    ("four-way", ("east", "west", "north", "south"),
     ((14, 3, 2, 1), (0, 17, 1, 2), (2, 2, 15, 1), (2, 1, 1, 16)),
     ((12, 4, 3, 1), (0, 19, 1, 0), (3, 2, 14, 1), (1, 1, 1, 17))),

    ("all-improve", ("red", "green", "blue"),
     ((10, 2, 1), (2, 11, 0), (1, 3, 9)),
     ((13, 0, 0), (0, 13, 0), (0, 0, 13))),

    ("one-improves", ("low risk", "medium risk", "high risk"),
     ((32, 2, 1), (3, 11, 1), (3, 4, 3)),
     ((32, 2, 1), (3, 11, 1), (1, 1, 8))),

    ("net-gain", ("class 10", "class 2", "class 1"),
     ((40, 7, 3), (2, 25, 3), (2, 1, 7)),
     ((46, 2, 2), (2, 25, 3), (3, 2, 5))),

    # Reassign only wrong predictions. Precision and F1 move, recall does not.
    ("precision-only", ("alpha", "beta", "gamma"),
     ((21, 4, 0), (5, 15, 0), (0, 3, 7)),
     ((21, 0, 4), (0, 15, 5), (3, 0, 7))),

    # A true accuracy change rounds away but the small group's recall moves.
    ("masked-accuracy", ("waiting", "in progress", "done"),
     ((243, 17, 10), (5, 18, 2), (2, 0, 3)),
     ((243, 17, 10), (5, 18, 2), (1, 0, 4))),

    # Both accuracy and recall changes disappear at two places.
    ("masked-recall", ("common", "less common", "rare"),
     ((240, 40, 20), (6, 38, 1), (3, 2, 10)),
     ((241, 39, 20), (6, 38, 1), (3, 2, 10))),

    # Only accuracy crosses a two-place threshold, all recalls still match.
    ("accuracy-threshold", ("eastbound", "westbound", "local"),
     ((200, 40, 10), (7, 32, 1), (3, 1, 6)),
     ((201, 39, 10), (7, 32, 1), (3, 1, 6))),

    # Precision falls for the first class even though its recall increases.
    ("opposing-metrics", ("A", "B", "C"),
     ((12, 4, 4), (0, 14, 6), (0, 5, 15)),
     ((13, 4, 3), (6, 14, 0), (5, 0, 15))),

    ("zero-recall", ("one", "two", "three"),
     ((8, 1, 1), (2, 8, 0), (3, 2, 0)),
     ((8, 1, 1), (2, 8, 0), (0, 0, 5))),

    ("five-way", ("zone A", "zone B", "zone C", "zone D", "zone E"),
     ((11, 2, 0, 1, 1), (2, 14, 3, 1, 0), (1, 1, 7, 1, 0),
      (0, 2, 0, 22, 1), (0, 1, 1, 0, 3)),
     ((13, 1, 0, 1, 0), (3, 13, 3, 1, 0), (1, 1, 7, 1, 0),
      (1, 3, 0, 19, 2), (0, 0, 0, 0, 5))),

    ("identical", ("cat", "dog", "bird"),
     ((9, 1, 0), (1, 13, 1), (0, 2, 3)), None),
    ("perfect", ("type A", "type B", "type C"),
     ((11, 0, 0), (0, 7, 0), (0, 0, 3)), None),
)


def report(labels, matrix, digits):
    """Render the full single-label multiclass classification_report layout."""
    width = max(12, *map(len, labels))
    lines = [f"{'':>{width}}  {'precision':>9} {'recall':>9} {'f1-score':>9} {'support':>9}", ""]
    supports = [sum(row) for row in matrix]
    total = sum(supports)
    scores = []

    def row(label, metrics, support):
        fields = " ".join(f"{value:9.{digits}f}" for value in metrics)
        lines.append(f"{label:>{width}}  {fields} {support:9}")

    for i, label in enumerate(labels):
        tp = matrix[i][i]
        predicted = sum(r[i] for r in matrix)
        metrics = (tp / predicted, tp / supports[i], 2 * tp / (predicted + supports[i]))
        scores.append(metrics)
        row(label, metrics, supports[i])

    accuracy = sum(matrix[i][i] for i in range(len(labels))) / total
    lines.extend(["", f"{'accuracy':>{width}}  {'':9} {'':9} {accuracy:9.{digits}f} {total:9}"])
    row("macro avg", [sum(col) / len(labels) for col in zip(*scores)], total)
    row("weighted avg", [sum(v * s for v, s in zip(col, supports)) / total
                         for col in zip(*scores)], total)
    return "\n".join(lines) + "\n"


def checked_values(labels, matrix, digits, rendered):
    """Compute the oracle from counts and verify it against the emitted fields."""
    diagonal = [row[i] for i, row in enumerate(matrix)]
    supports = list(map(sum, matrix))
    recalls = [round(Fraction(tp, n), digits) for tp, n in zip(diagonal, supports)]
    accuracy = round(Fraction(sum(diagonal), sum(supports)), digits)
    lines = rendered.splitlines()
    for i, label in enumerate(labels):
        name, _, recall, _, support = lines[2 + i].rsplit(None, 4)
        assert (name.strip(), Fraction(recall), int(support)) == (label, recalls[i], supports[i])
    name, value, total = lines[-3].split()
    assert (name, Fraction(value), int(total)) == ("accuracy", accuracy, sum(supports))
    return accuracy, recalls


def generate():
    cases = []
    for name, labels, first, second in FIXTURES:
        second = first if second is None else second
        assert len(set(labels)) == len(labels) == len(first) == len(second)
        assert list(map(sum, first)) == list(map(sum, second))
        for matrix in (first, second):
            assert all(len(row) == len(labels) and min(row) >= 0 and sum(row) > 0 for row in matrix)
            assert all(sum(col) > 0 for col in zip(*matrix))
        for digits in (2, 4):
            a, b = [report(labels, m, digits) for m in (first, second)]
            acc_a, rec_a = checked_values(labels, first, digits, a)
            acc_b, rec_b = checked_values(labels, second, digits, b)
            lower = [label for label, x, y in zip(labels, rec_a, rec_b) if y < x]
            higher = [label for label, x, y in zip(labels, rec_a, rec_b) if y > x]
            case_id = f"{name}-d{digits}"
            cases.append(dict(id=case_id, first=a, second=b, expected=dict(
                accuracySame=acc_a == acc_b, lower=lower, higher=higher)))
            if a != b:
                cases.append(dict(id=case_id + "-reverse", first=b, second=a, expected=dict(
                    accuracySame=acc_a == acc_b, lower=higher, higher=lower)))
    assert len({c["id"] for c in cases}) == len(cases)
    assert len({(c["first"], c["second"]) for c in cases}) == len(cases)
    return {"cases": cases}


if __name__ == "__main__":
    print(json.dumps(generate(), separators=(",", ":")))
