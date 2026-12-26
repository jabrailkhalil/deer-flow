"""Use python -B -m unittest corpus9.test_reference from the project directory."""

import json
import unittest

from corpus8.independent import audit
from corpus9.reference import reference


M = "[[3 0]\n [0 2]]\n"
R = """precision recall f1-score support

0 1.00 1.00 1.00 3
1 1.00 1.00 1.00 2

accuracy 1.00 5
macro avg 1.00 1.00 1.00 5
weighted avg 1.00 1.00 1.00 5
"""
CM = "print(confusion_matrix(y_test, predictions))"
CR = "print(classification_report(y_test, predictions))"


def code(source, output="", run=1):
    return {"cell_type": "code", "execution_count": run, "source": source,
            "outputs": [{"output_type": "stream", "name": "stdout", "text": output}]}


def labels(*cells):
    book = {"cells": list(cells)}
    return reference(book, audit(book))


class ReferenceTests(unittest.TestCase):
    def test_same_cell_and_reversed_output_order(self):
        source = ["print(metrics.classification_report(y_pred=predictions,\n",
                  " y_true=y_test, digits=2))\n", "cm = confusion_matrix(y_test, predictions)\n",
                  "print('matrix', cm)"]
        rows = labels(code(source, R + M))
        self.assertEqual(rows, [{"m": 1, "r": 1, "label": "yes", "reason": "same-ordered-bindings"}])
        self.assertNotIn("predictions", json.dumps(rows))

    def test_all_combinations_including_markdown_and_changes(self):
        rows = labels(code(CR, R, 1), {"cell_type": "markdown"}, code(CM, M, 2),
                      code("predictions = other_model.predict(X_test)", run=3),
                      code(CM, M, 4), code(CR, R, 5))
        self.assertEqual([(x["m"], x["r"], x["label"]) for x in rows],
                         [(3, 1, "yes"), (3, 6, "no"), (5, 1, "no"), (5, 6, "yes")])

    def test_refitting_and_reusing_an_operand(self):
        source = "\n".join([CM, "model = SVC()", "model.fit(X_train, y_train)",
                            "predictions = model.predict(X_test)", CR])
        self.assertEqual(labels(code(source, M + R))[0]["label"], "no")
        unsafe = source.replace("y_train", "predictions")
        self.assertEqual(labels(code(unsafe, M + R))[0]["label"], "unclear")

    def test_source_labels_ignore_numeric_agreement(self):
        for args in ["predictions, y_test", "y_test, other_predictions", "y_train, predictions"]:
            with self.subTest(args=args):
                different = f"print(classification_report({args}))"
                self.assertEqual(labels(code(CM + "\n" + different, M + R))[0]["label"], "no")
        conflicting = M.replace("3 0", "0 3")
        self.assertEqual(labels(code(CM + "\n" + CR, conflicting + R))[0]["label"], "yes")

    def test_abstain_on_ambiguous_source(self):
        for source in ["# " + CM + "\n" + CR, CM + "\n" + CM + "\n" + CR,
                       "if ready:\n    " + CM + "\n" + CR, "%run train.py\n" + CM + "\n" + CR,
                       "confusion_matrix = custom\n" + CM + "\n" + CR,
                       "p = predictions\n" + CM + "\n" + CR.replace("predictions", "p"),
                       CM + "\npredictions[0] = 1\n" + CR, CM + "\nunknown()\n" + CR,
                       CM + "\n" + CR.replace("predictions", "model.predict(X_test)"),
                       CM + "\n" + CR.replace("predictions", "predictions, labels=[1, 0]")]:
            with self.subTest(source=source):
                self.assertEqual(labels(code(source, M + R))[0]["label"], "unclear")

    def test_stale_and_repeated_outputs(self):
        for run in (None, 1, 2, 4):
            self.assertEqual(labels(code(CM, M, 2), code(CR, R, run))[0]["label"], "unclear")
        rows = labels(code(CM + "\n" + CR, M + M + R))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["label"], "unclear")

    def test_dimensions_and_limit(self):
        self.assertEqual(labels(code(CM + "\n" + CR, "[[3 0 0]\n [0 2 0]\n [0 0 1]]\n" + R)), [])
        self.assertEqual(len(labels(*(code(CM + "\n" + CR, M + R, i) for i in range(1, 25)))), 500)


if __name__ == "__main__":
    unittest.main()
