"""Execute a single reviewed analysis in one kernel and bind its plot evidence."""

import base64
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import statistics
import sys
import tempfile

import nbformat
from nbclient import NotebookClient


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


def measure(record, numbers):
    data = record["data"]
    if name == "iris":
        assert len(data) == 3 and len(data[0]) == 1 and data[0][0][0] == "scatter"
        assert all(marks and all(m[0] == "bar" for m in marks) for marks in data[1:])
        points = data[0][0][1]
        assert len(points) == 150
        value = statistics.correlation(*zip(*points))
        return dict(rule="Negative sepal correlation", metric="Pearson r",
                    value=value, op="<", threshold=0)
    assert len(data) == 1 and [m[0] for m in data[0]] == ["line", "fill"]
    assert len(data[0][0][1]) == 200 and len(data[0][1][1]) == 1
    points = sorted(set((x, y) for x, y in data[0][1][1][0][0] if y != 0))
    assert len(points) == 5
    area = sum((b - a) * (fa + fb) / 2 for (a, fa), (b, fb) in zip(points, points[1:]))
    integral, approx = numbers
    assert math.isclose(approx, area, rel_tol=1e-14)
    value = 100 * abs(approx - integral) / abs(integral)
    return dict(rule="Within integration tolerance", metric="Relative error (%)",
                value=value, op="<=", threshold=1)


allowed = {
    "trapezoid": "cdb6691ef1b72257132fceb06af679d960185ee030443b575b5046aab58a3f66",
    "iris": "fd9121fe9faa8d081687be1696cba20ce35ed9697d47fe26767d44ebf90a3448",
}
name, mode = sys.argv[1:]
assert mode in {"base", "repeat", "dpi", "font", "shift", "flip", "axis", "tiny"}
raw = Path(f"/input/{name}.ipynb").read_bytes()
if hashlib.sha256(raw).hexdigest() != allowed[name]:
    raise ValueError("Unreviewed input")
book = nbformat.reads(raw.decode("utf-8"), as_version=4)
if name == "iris":
    assert len(book.cells) == 14 and "scatter_hist.md" in book.cells[-1].source
    book.cells.pop()
code = [cell for cell in book.cells if cell.cell_type == "code"]
assert len(code) == 5
source = [c.source for c in code]
for cell in code:
    cell.outputs = []
    cell.execution_count = None

with tempfile.TemporaryDirectory() as work:
    os.chdir(work)
    profile = Path(work, "profile")
    startup = profile / "profile_default" / "startup"
    startup.mkdir(parents=True)
    shutil.copyfile("/input/startup.py", startup / "01-study.py")
    trace = Path(work, "figures.jsonl")
    os.environ.update(IPYTHONDIR=str(profile), STUDY_NAME=name,
                      STUDY_MODE=mode, STUDY_TRACE=str(trace))
    NotebookClient(book, kernel_name="python3", timeout=60, allow_errors=False).execute()
    records = [json.loads(line) for line in trace.read_text().splitlines()]
    numbers = json.loads(trace.with_suffix(".numbers").read_text()) if name == "trapezoid" else None
    os.chdir("/tmp")

assert [c.execution_count for c in code] == [1, 2, 3, 4, 5]
assert [c.source for c in code] == source
images = [(i, o) for i, c in enumerate(book.cells, 1)
          for o in c.get("outputs", []) if "image/png" in o.get("data", {})]
assert [i for i, _ in images] == ([8] if name == "trapezoid" else [9, 12])
assert len(records) == len(images)
for (i, out), record in zip(images, records, strict=True):
    rule = measure(record, numbers)
    record["cell"] = i
    png = base64.b64decode(out.data["image/png"])
    assert record["rendered"] == hashlib.sha256(png).hexdigest()
    out.metadata["replay_v1"] = dict(png=hashlib.sha256(png).hexdigest(),
                                      data=digest(record["data"]), axes=digest(record["axes"]), **rule)
    print(name, mode, i, record["style"], rule)

dest = Path("/output")
(dest / f"{name}-{mode}.json").write_text(canonical({"figures": records, "quadrature": numbers}) + "\n")
nbformat.validate(book)
nbformat.write(book, dest / f"{name}-{mode}.ipynb")
if mode in {"base", "dpi"}:
    for _, out in images:
        if mode == "base":
            out.metadata.replay_v1["threshold"] = 0.9 if name == "trapezoid" else -0.15
        else:
            del out.metadata["replay_v1"]
    suffix = "rule" if mode == "base" else "untagged"
    nbformat.validate(book)
    nbformat.write(book, dest / f"{name}-{suffix}.ipynb")
