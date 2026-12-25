"""Produce a fixed, self-contained Wine validation study in a clean Linux container."""

import base64
import copy
import hashlib
import json
from pathlib import Path
import tempfile

import nbformat as nb
from nbclient import NotebookClient

OUTPUT = Path("/output")
CREDIT = """# Should we choose logistic regression?
Compare a one-split classification tree with multinomial logistic regression on 45 held-out
Wine samples. Choose logistic regression if it lowers the mean multiclass Brier score by
at least 0.10. This illustrative policy uses a single validation split. It does not estimate
final deployment performance. External configuration can perturb the candidate input feed.

S. Aeberhard and M. Forina (1992), Wine, UCI Machine Learning Repository.
https://doi.org/10.24432/C5PC7J · CC BY 4.0 https://creativecommons.org/licenses/by/4.0/
The study uses scikit-learn's bundled copy, splits the rows and simulates input faults.
"""
TRAIN = """import base64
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

config = json.loads(Path("settings.json").read_text())
X, y = load_wine(return_X_y=True)
assert X.shape == (178, 13) and set(y) == {0, 1, 2}
train, valid = train_test_split(
    np.arange(len(y)), test_size=0.25, stratify=y, random_state=2025
)
assert len(valid) == 45 and not np.intersect1d(train, valid).size
tree = DecisionTreeClassifier(max_depth=1, random_state=2025).fit(X[train], y[train])
scaler = StandardScaler().fit(X[train])
logistic = LogisticRegression(solver="lbfgs", max_iter=1000).fit(
    scaler.transform(X[train]), y[train]
)"""

SCORE = """# The reference model always receives intact measurements.
candidate = scaler.transform(X[valid])
if config["feed"] == "offset":
    candidate[:, 0] += 0.2  # alcohol sensor drift, in training standard deviations
elif config["feed"] == "outage":
    candidate[:] = 0       # impute every feature with its training mean
else:
    assert config["feed"] == "intact"

target = np.eye(3)[y[valid]]
def brier(probabilities):
    return float(np.mean(np.sum((probabilities - target) ** 2, axis=1)))

baseline = brier(tree.predict_proba(X[valid]))
challenger = brier(logistic.predict_proba(candidate))
gain = baseline - challenger
threshold = 0.10
selected = "Logistic regression" if gain >= threshold else "Tree"
assert 0 < baseline - threshold and max(baseline, challenger) < 1.2"""

PLOT = """from matplotlib.figure import Figure
from IPython.display import display

def digest(value):
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(encoded.encode()).hexdigest()

fig = Figure(figsize=(6.6, 3.8), layout="constrained")
ax = fig.subplots()
bars = ax.bar([0, 1], [baseline, challenger], width=0.55, color=["#35536f", "#008577"])
line, = ax.plot([-0.5, 1.5], [baseline - threshold] * 2,
                color="#ad491d", lw=1.7, ls="--", label="Maximum score to select logistic")
ax.set_xticks([0, 1], ["Tree", "Logistic regression"])
ax.set_yticks(np.arange(0, 1.21, 0.2))
ax.set(xlim=(-0.5, 1.5), ylim=(0, 1.2), ylabel="Multiclass Brier score (lower is better)")
ax.set_title("Held-out Wine samples   /   n = 45", loc="left", weight="bold", pad=12)
ax.spines[["top", "right"]].set_visible(False)
if config["invert"]:
    ax.invert_yaxis()
legend = ax.legend(frameon=False, loc="lower right" if ax.yaxis_inverted() else "upper right")
for text in [*ax.get_xticklabels(), *ax.get_yticklabels(), ax.yaxis.label,
             *legend.get_texts(), *ax.texts]:
    text.set_fontfamily(config["font"])

buffer = io.BytesIO()
fig.savefig(buffer, format="png", dpi=config["dpi"])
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
    rule="Select logistic regression", metric="Brier score reduction", value=gain,
    op=">=", threshold=threshold,
)
observed = dict(
    tree=baseline, logistic=challenger, gain=gain, selected=selected, threshold=threshold,
    train=train.tolist(), validation=valid.tolist(), dataset=digest([X.tolist(), y.tolist()]),
    series=series, semantics=semantics,
)
Path("observed.json").write_text(json.dumps(observed, allow_nan=False))
image = base64.b64encode(png).decode("ascii")
display({"image/png": image}, raw=True, metadata={"replay_v1": evidence})"""

DECISION = """print(f"Tree {baseline:.6f} | Logistic regression {challenger:.6f}")
print(f"Brier score reduction {gain:+.6f} | Required reduction {threshold:.2f}")
print(f"Select {selected}")"""

# Fixed before any run. The two metadata controls below are derived snapshots.
CASES = {
    "base": {},
    "repeat": {},
    "dpi": {"dpi": 160},
    "font": {"font": "DejaVu Serif"},
    "shift": {"feed": "offset"},
    "flip": {"feed": "outage"},
    "axis": {"invert": True},
}
DEFAULT = {"dpi": 100, "font": "DejaVu Sans", "feed": "intact", "invert": False}


def run(config):
    book = nb.v4.new_notebook()
    book.metadata.kernelspec = dict(name="python3", display_name="Python 3", language="python")
    book.cells.append(nb.v4.new_markdown_cell(CREDIT, id="study"))
    for name, source in [("train", TRAIN), ("score", SCORE), ("plot", PLOT), ("policy", DECISION)]:
        book.cells.append(nb.v4.new_code_cell(source, id=name))
    with tempfile.TemporaryDirectory() as work:
        Path(work, "settings.json").write_text(json.dumps(config))
        NotebookClient(
            book, timeout=60, kernel_name="python3", resources={"metadata": {"path": work}}
        ).execute()
        obs = json.loads(Path(work, "observed.json").read_text())
    assert [len(c.outputs) for c in book.cells[1:]] == [0, 0, 1, 1]
    obs["config"] = config
    return book, obs


def chart(book):
    return book.cells[3].outputs[0]


def save(name, book):
    nb.validate(book)
    path = OUTPUT / f"wine-{name}.ipynb"
    nb.write(book, path)
    stored = nb.read(path, as_version=4)
    output = chart(stored)
    actual = hashlib.sha256(base64.b64decode(output.data["image/png"])).hexdigest()
    if name == "missing":
        assert "replay_v1" not in output.metadata
    else:
        assert (output.metadata.replay_v1.png == actual) == (name != "copied")
    return actual


def main():
    books, observations = {}, {}
    for name, settings in CASES.items():
        book, obs = run(DEFAULT | settings)
        books[name] = book
        obs["png"] = save(name, book)
        observations[name] = obs
        print(name, obs["gain"], obs["selected"], flush=True)
        assert [c.source for c in book.cells] == [c.source for c in books["base"].cells]
        assert all(obs[k] == observations["base"][k] for k in ("train", "validation", "dataset"))
        ev = chart(book).metadata.replay_v1
        assert ev.value == obs["tree"] - obs["logistic"]
        assert (ev.value >= ev.threshold) == (obs["selected"] == "Logistic regression")
    base = observations["base"]
    assert base["selected"] == "Logistic regression"
    assert observations["flip"]["selected"] == "Tree"
    assert observations["shift"]["selected"] == base["selected"]
    assert observations["shift"]["gain"] != base["gain"]
    assert observations["repeat"] == base
    for name in ("dpi", "font", "axis", "shift", "flip"):
        obs = observations[name]
        assert obs["png"] != base["png"]
        assert (obs["series"] == base["series"]) == (name in {"dpi", "font", "axis"})
        assert (obs["semantics"] == base["semantics"]) == (name != "axis")
    missing = copy.deepcopy(books["dpi"])
    del chart(missing).metadata["replay_v1"]
    copied = copy.deepcopy(books["axis"])
    chart(copied).metadata.replay_v1 = copy.deepcopy(chart(books["base"]).metadata.replay_v1)
    assert save("missing", missing) == observations["dpi"]["png"]
    assert save("copied", copied) == observations["axis"]["png"]
    (OUTPUT / "observations.json").write_text(json.dumps(observations, indent=2) + "\n")


if __name__ == "__main__":
    main()
