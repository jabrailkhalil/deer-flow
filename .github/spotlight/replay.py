"""Run only these fixed synthetic cells. No file or notebook input is accepted."""
from pathlib import Path
import copy
import json
import os
import tempfile

import nbformat as nb
from nbclient import NotebookClient

dest = Path("evidence").resolve()
dest.mkdir(exist_ok=True)
chart = """import matplotlib.pyplot as plt
from IPython.display import display
fig, ax = plt.subplots(figsize=(6, 2.8), layout="constrained")
ax.plot(range(1,7), scores, color="#087967", marker="o", lw=2)
ax.scatter([epoch], [scores[epoch-1]], s=120, color="#ee7740", zorder=4)
ax.set(xlabel="Epoch", ylabel="Weighted loss", ylim=(0.12,0.9))
ax.spines[["right","top"]].set_visible(False)
ax.grid(axis="y", alpha=0.2)
display(fig)
plt.close(fig)"""
def run(name, weight, costs):
    sample = nb.v4.new_notebook()
    sample.metadata.kernelspec = dict(name="python3", display_name="Python 3", language="python")
    for key, src in [
        ("config", f"weight = {weight}"),
        ("inputs", 'import json\nloss, cost = json.load(open("validation.json"))'),
        ("measure", "scores = [round(x + weight * y, 3) for x, y in zip(loss, cost)]\nepoch = scores.index(min(scores)) + 1\nprint(json.dumps(dict(scores=scores, epoch=epoch)))"),
        ("figure", chart),
        ("decision", 'print(f"Deploy checkpoint {epoch} · loss {min(scores):.2f}")'),
    ]:
        cell = nb.v4.new_code_cell(src)
        cell.id = key
        sample.cells.append(cell)
    with tempfile.TemporaryDirectory() as work:
        Path(work, "validation.json").write_text(json.dumps([[.82,.57,.39,.31,.26,.22], costs]))
        NotebookClient(sample, timeout=60, kernel_name="python3", resources={"metadata":{"path":work}}).execute()
    assert len(sample.cells[3].outputs) == 1
    assert "image/png" in sample.cells[3].outputs[0].data
    print(name, sample.cells[4].outputs[0].text)
    nb.validate(sample)
    nb.write(sample, dest / (name+".ipynb"))
    return sample

costs = [0,0,0,0,.10,.22]
base = run("base",1.0,costs)
submitted = copy.deepcopy(base)
submitted.cells[0].source = "weight = 0.0"
nb.write(submitted, dest/"submitted.ipynb")
fresh = run("fresh",0.0,costs)
repeat = run("repeat",0.0,costs)
drift = run("drift",1.0,[0,0,0,0,.01,.22])
for book, winner in [(base,4),(submitted,4),(fresh,6),(repeat,6),(drift,5)]:
    assert f"checkpoint {winner} " in book.cells[4].outputs[0].text
assert [c.outputs for c in fresh.cells] == [c.outputs for c in repeat.cells]
assert [c.source for c in submitted.cells] == [c.source for c in fresh.cells]
assert submitted.cells[3].outputs == base.cells[3].outputs != fresh.cells[3].outputs
print("Four fresh kernels and one deliberately edited snapshot verified.")
