"""Execute a pinned, locally authored Iris example in a fresh container."""
import base64
import hashlib
import json
import math
import os
from pathlib import Path
import sys

import nbformat
from nbclient import NotebookClient


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


mode = sys.argv[1]
assert mode in ("base", "dpi", "flip")
assert sha(Path("replay_recorder.py").read_bytes()) == "42bdab5866aed2d936373e17747dc7514266648ba60989aec52b16721fffaff2"
raw = Path("iris.ipynb").read_bytes()
assert sha(raw) == "9ef494f9560f2a3e6c40dee096a2913ff024b5e279215566374036082c6d060c"
if mode == "dpi":
    Path("matplotlibrc").write_text("figure.dpi: 150\n")
if mode == "flip":
    profile = Path("/tmp/ipython")
    startup = profile / "profile_default/startup"
    startup.mkdir(parents=True)
    os.environ["IPYTHONDIR"] = str(profile)
    (startup / "01-measurement.py").write_text("""
import sklearn.datasets
_iris = sklearn.datasets.load_iris
def _perturb():
    iris = _iris()
    x = iris.data[:, 0]
    iris.data[:, 1] += 0.20 * (x - x.mean())
    return iris
sklearn.datasets.load_iris = _perturb
""")
book = nbformat.reads(raw.decode(), as_version=4)
NotebookClient(book, kernel_name="python3", timeout=60, allow_errors=False).execute()
nbformat.validate(book)
output, = book.cells[1].outputs
assert output.output_type == "display_data" and set(output.data) == {"image/png"}
record = output.metadata.replay_v1
assert set(record) == {"png","data","axes","value","op","threshold","metric","rule"}
assert sha(base64.b64decode(output.data["image/png"])) == record.png
assert math.isfinite(record.value) and (record.value > 0) == (mode == "flip")
assert record.op == "<" and record.threshold == 0
print(mode, json.dumps(record))
nbformat.write(book, f"/output/iris-{mode}.ipynb")
