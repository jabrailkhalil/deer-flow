"""Execute one allowlisted notebook in a disposable, offline container."""
import base64
import csv
from datetime import datetime
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import sys
import tempfile

import nbformat
from nbclient import NotebookClient

HERE = Path("/input")
OUTPUT = Path("/output")
SHA = {
    "penguins-original.ipynb": "c7fa657a6cb7fc6615d726691b332eb597732bb5935dab6d3ddc5ba586605210",
    "penguins_regression.csv": "9758ffc04a14cf5a97dbe712f70fb82e8fdba08f36168d9a11e45bbc12823dea",
    "pumpkins-original.ipynb": "9afe6659176eee1518ba35311fc7b566ca77873f3c3d29873cc7870e2100b890",
    "US-pumpkins.csv": "80ad812096557ffa6e9f285d5cfe1295b31846537a2e23e2bfd47d5abd05badd",
}


def raw(name):
    data = (HERE / name).read_bytes()
    if hashlib.sha256(data).hexdigest() != SHA[name]:
        raise ValueError(f"Unreviewed source {name}")
    return data


def prepare_csv(dataset, mode, target):
    penguins = dataset == "penguins"
    filename = "penguins_regression.csv" if penguins else "US-pumpkins.csv"
    data = raw(filename)
    path = target / filename
    path.write_bytes(data)
    if mode not in {"shift", "flip"}:
        return
    rows = list(csv.reader(data.decode("utf-8-sig").splitlines()))
    fields = rows[0]
    for row in rows[1:]:
        if penguins:
            idx = fields.index("Body Mass (g)")
            row[idx] = str(float(row[idx]) * (1.02 if mode == "shift" else 1.10))
        else:
            package = row[fields.index("Package")]
            if "bushel" not in package or row[fields.index("Variety")] != "PIE TYPE":
                continue
            day = datetime.strptime(row[fields.index("Date")], "%m/%d/%y").timetuple().tm_yday - 1
            delta = (0.004 if mode == "shift" else 0.25) * (365 - day)
            # Apply in raw price units, undoing the notebook's package normalization.
            correction = 1.1 if "1 1/9" in package else 0.5 if "1/2" in package else 1.0
            for field in ("Low Price", "High Price"):
                idx = fields.index(field)
                row[idx] = str(float(row[idx]) + delta * correction)
    with path.open("w", encoding="utf-8", newline="") as f:
        csv.writer(f).writerows(rows)


dataset, mode = sys.argv[1:]
assert dataset in {"penguins", "pumpkins"} and mode in {"base", "repeat", "dpi", "shift", "flip"}
book = nbformat.reads(raw(dataset + "-original.ipynb").decode("utf-8"), as_version=4)
src = [c.source for c in book.cells]
assert len(src) == (16 if dataset == "penguins" else 33)
for c in book.cells:
    if c.cell_type == "code":
        c.outputs = []
        c.execution_count = None
with tempfile.TemporaryDirectory() as work:
    root = Path(work)
    inputs = root / ("datasets" if dataset == "penguins" else "data")
    notebook = root / ("notebooks" if dataset == "penguins" else "3-Linear/solution")
    inputs.mkdir()
    notebook.mkdir(parents=True)
    prepare_csv(dataset, mode, inputs)
    os.chdir(notebook)
    if mode == "dpi":
        (notebook / "matplotlibrc").write_text("figure.dpi: 150\n")
    NotebookClient(book, kernel_name="python3", timeout=90, allow_errors=False).execute()
    assert [c.source for c in book.cells] == src
    if mode == "base" and dataset == "pumpkins":
        import numpy as np
        rows = list(csv.DictReader((inputs / "US-pumpkins.csv").read_text(encoding="utf-8-sig").splitlines()))
        ids = [idx for idx,row in enumerate(rows)
               if "bushel" in row["Package"] and row["Variety"] == "PIE TYPE"]
        assert len(ids) == 144
        order = np.random.RandomState(0).permutation(len(ids))
        train = [ids[i] for i in order[math.ceil(0.20*len(ids)):]]
        (OUTPUT / "pumpkins-train.json").write_text(json.dumps(train) + "\n")
    for number, cell in enumerate(book.cells, start=1):
        for out in cell.get("outputs", []):
            assert out.output_type != "error"
            assert "replay_v1" not in out.get("metadata", {})
            if out.output_type == "stream" and out.name == "stdout" and number in {12, 14, 23}:
                print(dataset, mode, number, out["text"].strip())
            if "image/png" in out.get("data", {}):
                assert base64.b64decode(out.data["image/png"]).startswith(b"\x89PNG")
    nbformat.write(book, OUTPUT / (dataset + "-" + mode + ".ipynb"))
