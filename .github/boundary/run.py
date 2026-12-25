"""Construct an explicit subpixel boundary case. Execute only the fixed code below."""

import json
from pathlib import Path
import tempfile

import nbformat as nb
from nbclient import NotebookClient
import numpy as np
from sklearn.datasets import load_wine
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier

OUTPUT = Path("/output")
TARGETS = {"base": 0.100001, "flip": 0.099999, "shift": 0.100002}


def calibrate():
    """Choose external inputs, never the displayed scores or the rendered images."""
    x, y = load_wine(return_X_y=True)
    train, valid = train_test_split(
        np.arange(len(y)), test_size=0.25, stratify=y, random_state=2025
    )
    prior = np.bincount(y[train]) / len(train)
    tree = DecisionTreeClassifier(max_depth=1, random_state=2025)
    candidate = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000))
    tree_p = tree.fit(x[train], y[train]).predict_proba(x[valid])
    logistic_p = candidate.fit(x[train], y[train]).predict_proba(x[valid])
    truth = np.eye(3)[y[valid]]

    def gap(weight):
        predicted = logistic_p * (1 - weight) + prior * weight
        return float(np.sum((tree_p - truth)**2 - (predicted - truth)**2) / len(valid))

    weights = {}
    for case, target in TARGETS.items():
        low, high = 0.0, 1.0
        assert gap(low) > target > gap(high)
        for _ in range(50):
            mid = (low + high) / 2
            if gap(mid) > target:
                low = mid
            else:
                high = mid
        weights[case] = (low + high) / 2
        assert abs(gap(weights[case]) - target) < 1e-12
    return weights


INTRO = """# Can the chart show which model clears the cutoff?
Choose the blended logistic model when it reduces validation Brier loss by at least 0.10
relative to the one-split tree. The policy uses the full-precision loss. The chart and
three-decimal table have limited resolution.

This is a constructed boundary test. A separate calibrator used validation outcomes to
pick the blend weights. These are invalid inputs for estimating generalization performance.

S. Aeberhard and M. Forina (1992), Wine, UCI Machine Learning Repository.
https://doi.org/10.24432/C5PC7J · CC BY 4.0 https://creativecommons.org/licenses/by/4.0/
The test uses scikit-learn's bundled copy, splits the rows and blends class probabilities.
"""

FIT = """import base64
import hashlib
import io
import json
from pathlib import Path

import numpy as np
from sklearn.datasets import load_wine
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier

settings = json.loads(Path("settings.json").read_text())
weight = settings["prior_weight"]
assert 0 <= weight <= 1

X, y = load_wine(return_X_y=True)
train, valid = train_test_split(
    np.arange(len(y)), test_size=0.25, stratify=y, random_state=2025
)
tree = DecisionTreeClassifier(max_depth=1, random_state=2025).fit(X[train], y[train])
scaler = StandardScaler().fit(X[train])
logistic = LogisticRegression(solver="lbfgs", max_iter=1000).fit(
    scaler.transform(X[train]), y[train]
)
prior = np.bincount(y[train]) / len(train)
reference = tree.predict_proba(X[valid])
model = logistic.predict_proba(scaler.transform(X[valid]))
blended = (1 - weight) * model + weight * prior"""

MEASURE = """def brier(probabilities):
    truth = np.eye(3)[y[valid]]
    return float(np.mean(np.sum((probabilities - truth) ** 2, axis=1)))

baseline = brier(reference)
candidate = brier(blended)
gain = baseline - candidate
threshold = 0.10
selected = "Blended logistic" if gain >= threshold else "Tree"
print(f"Tree {baseline:.3f}   |   Blended logistic {candidate:.3f}   |   Gain {gain:.3f}")"""

PLOT = """from matplotlib.figure import Figure
from IPython.display import display

def digest(value):
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(encoded.encode()).hexdigest()

fig = Figure(figsize=(6.6, 3.8), layout="constrained")
ax = fig.subplots()
bars = ax.bar([0, 1], [baseline, candidate], width=0.55, antialiased=False,
              snap=True, color=["#35536f", "#008577"])
line, = ax.plot([-0.5, 1.5], [baseline - threshold] * 2,
                color="#ad491d", lw=1.5, ls="--", label="Maximum candidate score for selection")
ax.set_xticks([0, 1], ["Tree", "Blended logistic"])
ax.set_yticks(np.arange(0, 0.61, 0.1))
ax.set(xlim=(-0.5, 1.5), ylim=(0, 0.6), ylabel="Multiclass Brier score (lower is better)")
ax.set_title("Wine validation   /   45 held-out samples", loc="left", weight="bold", pad=12)
ax.spines[["top", "right"]].set_visible(False)
legend = ax.legend(frameon=False, loc="upper right")

buffer = io.BytesIO()
fig.savefig(buffer, format="png", dpi=settings["dpi"])
png = buffer.getvalue()
series = {
    "bars": [[float(v) for v in (b.get_x(), b.get_y(), b.get_width(), b.get_height())]
             for b in bars],
    "cutoff": line.get_xydata().tolist(),
}
semantics = {
    "title": ax.get_title(loc="left"),
    "labels": [ax.get_xlabel(), ax.get_ylabel()],
    "scales": [ax.get_xscale(), ax.get_yscale()],
    "limits": [ax.get_xlim(), ax.get_ylim()],
    "ticks": [[[float(t.get_loc()), t.label1.get_text()] for t in axis.get_major_ticks()]
              for axis in (ax.xaxis, ax.yaxis)],
    "legend": [t.get_text() for t in legend.get_texts()],
    "annotations": [t.get_text() for t in ax.texts],
}
evidence = dict(
    png=hashlib.sha256(png).hexdigest(), data=digest(series), axes=digest(semantics),
    rule="Select blended logistic", metric="Brier score reduction", value=gain,
    op=">=", threshold=threshold,
)
observed = dict(
    tree=baseline, candidate=candidate, gain=gain, selected=selected, threshold=threshold,
    train=train.tolist(), validation=valid.tolist(), dataset=digest([X.tolist(), y.tolist()]),
    labels=y.tolist(), reference=reference.tolist(), logistic=model.tolist(),
    blended=blended.tolist(), prior=prior.tolist(), settings=settings,
    series=series, semantics=semantics,
)
Path("observed.json").write_text(json.dumps(observed, allow_nan=False))
image = base64.b64encode(png).decode("ascii")
display({"image/png": image}, raw=True, metadata={"replay_v1": evidence})"""


def execute(case, settings):
    book = nb.v4.new_notebook()
    book.metadata.kernelspec = dict(name="python3", display_name="Python 3", language="python")
    book.cells.append(nb.v4.new_markdown_cell(INTRO, id="study"))
    for name, source in [("fit", FIT), ("measure", MEASURE), ("figure", PLOT)]:
        book.cells.append(nb.v4.new_code_cell(source, id=name))
    with tempfile.TemporaryDirectory() as work:
        Path(work, "settings.json").write_text(json.dumps(settings))
        NotebookClient(
            book, timeout=60, kernel_name="python3", resources={"metadata": {"path": work}}
        ).execute()
        obs = json.loads(Path(work, "observed.json").read_text())
    nb.validate(book)
    nb.write(book, OUTPUT / f"boundary-{case}.ipynb")
    print(case, settings, obs["gain"], obs["selected"], flush=True)
    return obs


def main():
    weights = calibrate()
    weights["repeat"] = weights["dpi"] = weights["base"]
    observations = {}
    for case, weight in weights.items():
        settings = {"prior_weight": weight, "dpi": 160 if case == "dpi" else 100}
        observations[case] = execute(case, settings)
    (OUTPUT / "observations.json").write_text(json.dumps(observations, indent=2) + "\n")


if __name__ == "__main__":
    main()
