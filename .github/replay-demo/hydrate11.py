import json
from pathlib import Path
import sys
sys.path.insert(0,"../replay-trace")
from corpus10.evaluate import load_blob,sha
from corpus11.results import load,render

selection=json.loads(Path("lab11/selection.json").read_bytes())
data=load("evidence-v11/final")
results=render(data,Path("lab11"))
expected=json.loads(Path("expected11.json").read_bytes())
assert results==expected
dest=Path("evidence-v11/scratch")
dest.mkdir(exist_ok=True,parents=True)
for info in selection['notes']+selection['lessons']:
    t=dest/(info["blob"]+".bin")
    if t.exists():continue
    data=load_blob(info)
    assert sha(data)==info["sha256"]
    t.write_bytes(data)
assert len(list(dest.glob("*.bin")))==40
print("Pinned examples verified")
