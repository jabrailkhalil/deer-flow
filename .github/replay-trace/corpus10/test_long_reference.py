"""Run python -B -m unittest corpus10.test_long_reference at the project root."""

import json
import unittest

from corpus8.independent import audit
from corpus9.test_reference import M, R, CM, CR, code
from corpus10.long_reference import long_reference


MATRIX = "cm = metrics.confusion_matrix(y_test, predictions)"
REPORT = "report = classification_report(y_pred=predictions, y_true=y_test, digits=2)"


def labels(*cells):
    book = {"cells": list(cells)}
    return long_reference(book, audit(book))


class LongReferenceTests(unittest.TestCase):
    def test_long_result_and_input_aliases(self):
        rows = labels(
            code(["p = predictions\n", MATRIX], run=5),
            code("shown = cm", run=6),
            {"cell_type": "markdown"},
            code("accuracy = accuracy_score(y_test, p)", run=7),
            code("print('matrix', shown)", M, 8),
            code(REPORT.replace("predictions", "p"), run=9),
            code("saved = report", run=10),
            code("print('Results')", run=11),
            code("display(saved)", R, 12),
        )
        self.assertEqual(rows, [dict(m=5, r=9, label="yes", reason="same-ordered-bindings")])
        self.assertNotIn("predictions", json.dumps(rows))

    def test_display_after_rebinding_preserves_calculation_order(self):
        rows = labels(code(MATRIX, run=1), code(REPORT, run=2),
                      code("shown = cm\npredictions = other.predict(X)\ncm = other_matrix", run=3),
                      code("print(report)", R, 4), code("print(shown)", M, 5),
                      code(CR, R, 6))
        self.assertEqual([(r["m"], r["r"], r["label"]) for r in rows],
                         [(5, 4, "yes"), (5, 6, "no")])
        self.assertEqual(rows[1]["reason"], "operand-reassigned")

    def test_different_inputs_despite_identical_scores(self):
        for args in ("predictions, y_test", "y_test, different", "other, predictions"):
            with self.subTest(args=args):
                rows = labels(code(MATRIX, run=1),
                              code("print(cm)\n" + CR.replace("y_test, predictions", args), M + R, 2))
                self.assertEqual(rows[0]["label"], "no")
        rows = labels(code(REPORT, run=1), code(CM, M.replace("3 0", "0 3"), 2),
                      code("print(report)", R, 3))
        self.assertEqual(rows[0]["label"], "yes")

    def test_input_alias_tracks_its_original_binding(self):
        rows = labels(code("p = predictions"), code(MATRIX, run=2),
                      code("predictions = next_model.predict(X)", run=3),
                      code(CR.replace("predictions", "p"), R, 4), code(CR, R, 5),
                      code("print(cm)", M, 6))
        self.assertEqual([row["label"] for row in rows], ["yes", "no"])
        rows = labels(code("p = predictions"), code(MATRIX, run=3),
                      code(CR.replace("predictions", "p"), R, 4), code("print(cm)", M, 5))
        self.assertEqual(rows[0]["label"], "unclear")

    def test_stale_counts_errors_and_malformed_sources(self):
        wrong_result = {"output_type": "execute_result", "execution_count": 8,
                        "data": {"text/plain": "array([[3, 0],\n       [0, 2]])"}}
        last = code("cm", run=3)
        last["outputs"] = [wrong_result]
        self.assertEqual(labels(code(MATRIX), code(CR, R, 2), last)[0]["label"], "unclear")
        wrong_result["execution_count"] = 3
        self.assertEqual(labels(code(MATRIX), code(CR, R, 2), last)[0]["label"], "yes")
        for run in (None, True, 0, 1, 3, 4):
            with self.subTest(run=run):
                rows = labels(code(MATRIX), code("pass", run=run), code("print(cm)\n" + CR, M + R, 3))
                self.assertEqual(rows[0]["label"], "unclear")
        bad = code("pass", run=2)
        bad["outputs"] = [{"output_type": "error"}]
        malformed = code("pass", run=2)
        malformed["outputs"] = [{}]
        for middle in (bad, malformed, code("%run file", run=2)):
            self.assertEqual(labels(code(MATRIX), middle, code("print(cm)\n" + CR, M + R, 3))[0]["label"],
                             "unclear")

    def test_ambiguous_outputs_shadowing_and_side_effects(self):
        for middle in ("cm = unknown", "cm[:] = 0", "predictions[0] = 1", "unknown()",
                       "if ready:\n    predictions = other", "print = custom",
                       "from somewhere import classification_report", "import other as cm"):
            with self.subTest(middle=middle):
                rows = labels(code(MATRIX), code(middle, run=2), code("print(cm)\n" + CR, M + R, 3))
                self.assertEqual(rows[0]["label"], "unclear")
        for source, output in (("print(cm)", M + M), ("print(cm)\nprint(cm)", M),
                               ("x = print(other)\nprint(cm)", M),
                               ("print(cm)\nprint(other)", M), ("print(other, cm)", M)):
            with self.subTest(source=source):
                rows = labels(code(MATRIX), code(source, output, 2), code(CR, R, 3))
                self.assertEqual(rows[0]["label"], "unclear")

    def test_supplement_only_and_limit(self):
        self.assertEqual(labels(code(CM, M), code(CR, R, 2)), [])
        self.assertEqual(labels(code(MATRIX + "\nprint(cm)", M), code(CR, R, 2)), [])
        self.assertEqual(labels(code(MATRIX), code("print(cm)\n" + CR,
                               "[[3 0 0]\n [0 2 0]\n [0 0 1]]\n" + R, 2)), [])
        rows = labels(code(MATRIX + "\n" + REPORT),
                      *(code("print(cm)\nprint(report)", M + R, i) for i in range(2, 26)))
        self.assertEqual(len(set((row["m"], row["r"]) for row in rows)), 500)


if __name__ == "__main__":
    unittest.main()
