"""Fixed holdout study for printed class recall. Execute only the cell below."""
import itertools
import json
import os
from pathlib import Path
import subprocess
import sys

import nbformat
from nbclient import NotebookClient

OUT = Path("results")
OUT.mkdir(exist_ok=True)
DATASETS = ("iris", "wine", "digits")
CELL = '''import os
from sklearn import datasets
from sklearn.metrics import classification_report, confusion_matrix
from sklearn.model_selection import train_test_split
from sklearn.tree import DecisionTreeClassifier

data = getattr(datasets, "load_" + os.environ["REPLAY_DATASET"])()
X_train, X_test, y_train, y_test = train_test_split(
    data.data, data.target, test_size=0.30, random_state=42, stratify=data.target
)
seed = int(os.environ["REPLAY_SEED"])
predicted = DecisionTreeClassifier(random_state=seed).fit(X_train, y_train).predict(X_test)
matrix = confusion_matrix(y_test, predicted)
report = classification_report(y_test, predicted, target_names=list(map(str, data.target_names)),
                               digits=2, zero_division=0)
print(report)'''


def evaluate(dataset, seed):
    os.environ.update(REPLAY_DATASET=dataset, REPLAY_SEED=str(seed))
    state = {}
    exec(CELL, state)
    cm = state["matrix"]
    support = cm.sum(axis=1).tolist()
    hits = cm.diagonal().tolist()
    labels = list(map(str, state["data"].target_names))
    total = sum(support)
    return dict(seed=seed, labels=labels, hits=hits, support=support, correct=sum(hits), total=total,
                accuracy=f"{sum(hits)/total:.2f}", recall=[f"{k/n:.2f}" for k,n in zip(hits,support)],
                text=state["report"] + "\n")


def materialize(dataset, run, side):
    # No imported notebook is ever executed. Inject parameters into a fresh kernel.
    env = {**os.environ, "REPLAY_DATASET": dataset, "REPLAY_SEED": str(run["seed"])}
    new = nbformat.v4
    nb = new.new_notebook(cells=[
        new.new_markdown_cell(f"# {dataset.title()} · seed {run['seed']}\n"
            f"Test split 42, stratified 30%. Set REPLAY_DATASET={dataset} and REPLAY_SEED={run['seed']} before starting Python."),
        new.new_code_cell(CELL)])
    nb.metadata.kernelspec = dict(name="python3", display_name="Python 3", language="python")
    NotebookClient(nb, kernel_name="python3", timeout=90).execute(env=env)
    cell = nb.cells[1]
    assert cell.execution_count == 1
    assert len(cell.outputs) == 1 and cell.outputs[0].name == "stdout"
    assert cell.outputs[0].text == run["text"]
    nbformat.validate(nb)
    nbformat.write(nb, OUT / f"{dataset}-{side}.ipynb")


def study(dataset):
    runs = [evaluate(dataset, seed) for seed in range(32)]
    counts = dict(pairs=0, same_printed=0, same_exact=0, rounding_only=0,
                  same_printed_recall_moves=0, same_exact_recall_moves=0)
    example = None
    for a,b in itertools.combinations(runs, 2):
        assert a["support"] == b["support"]
        counts["pairs"] += 1
        if a["accuracy"] != b["accuracy"]:
            continue
        counts["same_printed"] += 1
        moved = a["recall"] != b["recall"]
        counts["same_printed_recall_moves"] += moved
        if a["correct"] != b["correct"]:
            counts["rounding_only"] += 1
            continue
        counts["same_exact"] += 1
        counts["same_exact_recall_moves"] += moved
        if moved and example is None:
            example = [a["seed"],b["seed"]]
    if example is not None:
        for i,key in enumerate(["first","second"]):
            materialize(dataset, runs[example[i]], key)
    print(dataset, counts, example, flush=True)
    return dict(counts=counts, example=example, runs=runs)


result = {name:study(name) for name in DATASETS}
(OUT / "experiment.json").write_text(json.dumps(result, indent=2))
(OUT / "packages.txt").write_bytes(subprocess.check_output([sys.executable,"-m","pip","freeze"]))
(OUT / "python.txt").write_text(sys.version)
