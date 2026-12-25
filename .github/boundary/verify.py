"""Check the saved artifact with the standard library only. Never run notebook cells."""

import ast
import base64
import hashlib
import json
from math import fsum
from pathlib import Path
import sys

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent
# Anchors from Wine validation run 51844407770, computed before the boundary study.
DATA = "178a1cdae36d3bd7dfcdb8de397498faf9f4e5eee354268ade421e048e62cb4b"
SPLIT = "01013494aaddf46a41f2e9ce897e92a15461012b73e86b821f848d4dc95f9993"
EXPECTED = {"base": 0.100001, "flip": 0.099999, "shift": 0.100002, "repeat": 0.100001, "dpi": 0.100001}


def load(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


def digest(obj):
    s = json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(s.encode()).hexdigest()


def brier(labels, rows):
    assert len(rows) == len(labels) == 45
    for p in rows:
        assert len(p) == 3 and all(0 <= v <= 1 for v in p) and abs(fsum(p) - 1) < 1e-12
    return fsum((p[k] - (k == y)) ** 2 for p, y in zip(rows, labels) for k in range(3)) / len(rows)


def verify(case, obs, sources):
    book = load(f"boundary-{case}.ipynb")
    cells = book["cells"]
    assert ["".join(c["source"]) for c in cells] == sources
    assert [c["execution_count"] for c in cells[1:]] == [1, 2, 3]
    assert [len(c["outputs"]) for c in cells[1:]] == [0, 1, 1]
    fig = cells[-1]["outputs"][0]
    assert set(fig["data"]) == {"image/png"} and fig["output_type"] == "display_data"
    png = base64.b64decode("".join(fig["data"]["image/png"]))
    assert png.startswith(b"\x89PNG\r\n\x1a\n")

    train, valid = obs["train"], obs["validation"]
    assert obs["dataset"] == DATA and digest([train, valid]) == SPLIT
    assert len(train) == 133 and len(valid) == 45 and set(train + valid) == set(range(178))
    train_y = [obs["labels"][i] for i in train]
    valid_y = [obs["labels"][i] for i in valid]
    prior = [train_y.count(k)/len(train) for k in range(3)]
    assert prior == obs["prior"]
    w = obs["settings"]["prior_weight"]
    assert 0 < w < 1 and obs["settings"]["dpi"] == (160 if case == "dpi" else 100)
    blended = [[(1 - w)*v + w*p for v, p in zip(row, prior)] for row in obs["logistic"]]
    assert blended == obs["blended"]
    assert abs(brier(valid_y, obs["logistic"]) - 0.02959435826451581) < 1e-12
    tree, candidate = brier(valid_y, obs["reference"]), brier(valid_y, blended)
    assert abs(tree - 0.4101790149166243) < 1e-12
    gain = tree - candidate
    assert abs(gain - EXPECTED[case]) < 1e-12
    assert abs(obs["tree"] - tree) < 1e-12 and abs(obs["candidate"] - candidate) < 1e-12
    assert obs["gain"] == obs["tree"] - obs["candidate"]
    assert obs["threshold"] == 0.10
    assert obs["selected"] == ("Blended logistic" if gain >= 0.10 else "Tree")
    text = "".join(cells[2]["outputs"][0]["text"])
    assert text == f"Tree {tree:.3f}   |   Blended logistic {candidate:.3f}   |   Gain {gain:.3f}\n"

    assert [bar[3] for bar in obs["series"]["bars"]] == [obs["tree"], obs["candidate"]]
    assert all(point[1] == obs["tree"] - 0.10 for point in obs["series"]["cutoff"])
    ev = fig["metadata"]["replay_v1"]
    assert ev == dict(
        png=hashlib.sha256(png).hexdigest(), data=digest(obs["series"]), axes=digest(obs["semantics"]),
        value=obs["gain"], threshold=0.10, op=">=", metric="Brier score reduction", rule="Select blended logistic",
    )
    print(case, "weight", w, "gain", gain, obs["selected"], "PNG", ev["png"])
    return png, text, gain, ev


def main():
    if not __debug__:
        raise RuntimeError("Run without Python optimization to keep assertions enabled")
    tree = ast.parse((ROOT / "run.py").read_text(encoding="utf-8"))
    literals = {node.targets[0].id: node.value.value for node in tree.body
                if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant)}
    sources = [literals[k] for k in ("INTRO", "FIT", "MEASURE", "PLOT")]
    observations = load("observations.json")
    assert set(observations) == set(EXPECTED)
    values = {k: verify(k, observations[k], sources) for k in EXPECTED}
    png, text, gain, ev = values["base"]
    assert observations["repeat"] == observations["base"]
    for case, (picture, line, score, hint) in values.items():
        assert line == text
        assert (picture == png) == (case != "dpi")
        assert (score >= 0.10) == (case != "flip")
        assert hint["axes"] == ev["axes"]
        assert (hint["data"] != ev["data"]) == (case in {"shift", "flip"})
        for key in ("reference", "logistic", "labels", "prior"):
            assert observations[case][key] == observations["base"][key]
    print("Verified 5 notebooks. The base, repeat, shift and flip PNG files are byte-identical.")


if __name__ == "__main__":
    main()
