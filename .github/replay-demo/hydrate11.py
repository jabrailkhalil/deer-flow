"""Verify the exact file path and revision with Git, without a worktree."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from urllib.parse import unquote

def fetch_entry(row):
    repo,blob=row["repo"],row["blob"]
    assert re.fullmatch(r"[a-zA-Z0-9._-]+/[a-zA-Z0-9._-]+",repo)
    assert re.fullmatch(r"[0-9a-f]{40}",blob)
    url="https://github.com/"+repo
    link=re.fullmatch(re.escape(url)+r"/blob/([0-9a-f]{40})/(.+)",row["url"])
    assert link and unquote(link[2])==row["path"]
    with tempfile.TemporaryDirectory() as folder:
        def git(*args):
            return subprocess.check_output(["git","-C",folder,*args], timeout=65)
        git("init","--bare","--quiet")
        git("remote","add","origin",url+".git")
        git("config","remote.origin.promisor","true")
        git("config","remote.origin.partialclonefilter","blob:none")
        git("fetch","--quiet","--depth=1","--filter=blob:none","--no-tags","origin",link[1])
        assert git("rev-parse","--verify",link[1]+":"+row["path"]).decode().strip()==blob
        data=git("cat-file","blob",blob)
        assert len(data)<=360000 and hashlib.sha256(data).hexdigest()==row["sha256"]
        return data

selection=json.loads(Path("lab11/selection.json").read_bytes())
dest=Path("evidence-v11/scratch")
dest.mkdir(exist_ok=True,parents=True)
for info in selection['notes']+selection['lessons']:
    t=dest/(info["blob"]+".bin")
    if t.exists():continue
    print(info['key'],info["blob"],flush=True)
    t.write_bytes(fetch_entry(info))
assert len(list(dest.glob("*.bin")))==40
shard=Path("evidence-v11/final/result-originalLong")
shard.mkdir(exist_ok=True,parents=True)
shutil.copyfile("observed11.json",shard/"originalLong-results.json")
shutil.copyfile("expected11.json","lab11/study11.json")
print("40 originals verified at their pinned commits")
