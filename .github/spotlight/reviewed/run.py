"""Replay only the two reviewed upstream blobs, once per isolated container."""
import hashlib
import os
import sys
import tempfile
from pathlib import Path

import nbformat
from nbclient import NotebookClient


allowed = {
    "trapezoid": "cdb6691ef1b72257132fceb06af679d960185ee030443b575b5046aab58a3f66",
    "iris": "fd9121fe9faa8d081687be1696cba20ce35ed9697d47fe26767d44ebf90a3448",
}
name, run = sys.argv[1:]
assert run in ("fresh", "repeat")
raw = Path(f"/input/{name}.ipynb").read_bytes()
if hashlib.sha256(raw).hexdigest() != allowed[name]:
    raise ValueError("Unreviewed input")
book = nbformat.reads(raw.decode("utf-8"), as_version=4)
if name == "iris":
    # The last cell only prints an external generated API reference.
    assert len(book.cells) == 14 and "scatter_hist.md" in book.cells[-1].source
    book.cells.pop()
code = [cell for cell in book.cells if cell.cell_type == "code"]
assert len(code) == 5 and all(c.execution_count for c in code)
src = [c.source for c in code]
if run == "fresh":
    nbformat.write(book, f"/output/{name}-saved.ipynb")
for cell in code:
    cell.outputs = []
    cell.execution_count = None
with tempfile.TemporaryDirectory() as work:
    os.chdir(work)
    NotebookClient(book, kernel_name="python3", timeout=60, allow_errors=False).execute()
assert [c.execution_count for c in code] == [1, 2, 3, 4, 5]
assert [c.source for c in code] == src
count = sum("image/png" in out.get("data", {}) for cell in code for out in cell.outputs)
assert count == {"trapezoid": 1, "iris": 2}[name]
nbformat.validate(book)
nbformat.write(book, f"/output/{name}-{run}.ipynb")
print(name, run, "completed", len(code), "code cells,", count, "PNG outputs")
