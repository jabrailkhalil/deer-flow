# When the same PNG represents opposite decisions

This is a constructed stress test for a saved-figure comparison. It deliberately
uses validation outcomes to select blend weights. It cannot estimate a model's
generalization performance, the frequency of such cases, or their practical severity.

## Fixed design

The [earlier Wine run](https://github.com/jabrailkhalil/deer-flow/actions/runs/51844407770)
provides the dataset and partition digests. Source data are
[Wine, S. Aeberhard and M. Forina (1992)](https://doi.org/10.24432/C5PC7J),
UCI Machine Learning Repository, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The generator uses scikit-learn's bundled copy, splits the rows and mixes probabilities.
The 2025 stratified split leaves 45 of 178 rows for validation. A depth-one tree and a
standardized multinomial logistic regression both train on the other 133 rows.

For each row, mix the logistic probability vector with the three class frequencies in
training. A weight of zero gives the original classifier and one gives the training prior.
Multiclass Brier loss is the mean over validation rows of the sum over three classes of
squared differences between predicted probabilities and one-hot targets. **Select the
blended model when tree loss minus candidate loss is at least 0.10.** This is an
illustrative selection policy.

A separate calibrator uses 50 bisections on the weight interval [0, 1] to reach the
predeclared gains below. The notebook only receives the resulting weight and DPI. Each
case retrains the models from scratch in a new network-disabled Jupyter kernel. The
values in the bars, policy, evidence and full-precision sidecar derive from the same
predictions. The chart uses ordinary fixed-axis bars with edge snapping and no bar-edge
antialiasing. No code edits the PNG. The text summary rounds to three decimals.

| Run | Target gain | DPI | Expected vs base | Selection |
| --- | ---: | ---: | --- | --- |
| base | 0.100001 | 100 | Reference | Blended logistic |
| flip | 0.099999 | 100 | Changed decision, identical PNG | Tree |
| shift | 0.100002 | 100 | Stable decision, different data, identical PNG | Blended logistic |
| repeat | 0.100001 | 100 | Match | Blended logistic |
| dpi | 0.100001 | 160 | Presentation only | Blended logistic |

All runs should have the same rounded text. At 100 dpi, a 0.000002 difference spans
less than 0.0013 pixel even if the axes occupied the full 380-pixel figure height.
The policy operates on the original scores. This near tie is enough to test boolean
decision handling without implying a meaningful improvement in a deployed model.

## Verify the artifact

Use Python 3.12 and run the following command in this directory.

    python -ISB verify.py

This standard-library check reads notebook JSON and observations.json. It never runs
notebook code. It checks the source against the committed generator literals, uses
the split and dataset digests from the earlier study, recomputes probabilities from
the saved class prior and logistic outputs, sums the losses independently, and
checks the selection, full bar heights, plot evidence, raw PNG bytes and text.
This checks internal consistency. It cannot authenticate an arbitrary producer.

The artifact includes manifest.json, run.py, verify.py, the isolated workflow, all
five notebooks, settings and per-row probabilities in observations.json, environment
versions, provenance.txt, and SHA256SUMS. The workflow describes how to rebuild in
Docker. Rendered bytes can differ across environments. The identity test is within
the fixed run, and the branch commits the expected outcomes before execution.
