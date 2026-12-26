"""Read bounded public Git blobs via gh. Never trust or run notebook source."""
from pathlib import Path
import base64, json, re, subprocess as sp, hashlib
ROOT = Path(__file__).resolve().parents[1]
EV=ROOT/"evidence-v8"
def sha(data): return hashlib.sha256(data).hexdigest()
def get(item):
    repo,obj=item["repo"],item["blob"]
    if not (re.fullmatch(r"[a-zA-Z0-9._-]+/[a-zA-Z0-9._-]+",repo) and
            re.fullmatch(r"[0-9a-f]{40}",obj)):
        raise ValueError("Invalid manifest entry")
    payload=json.loads(sp.check_output(["gh","api",f"repos/{repo}/git/blobs/{obj}"],timeout=30))
    if payload["size"]>360000 or payload["encoding"]!="base64": raise ValueError("Unexpected content")
    raw=base64.b64decode(payload["content"])
    check=hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()
    if obj!=check or len(raw)!=payload["size"]: raise ValueError("Wrong blob")
    return raw
def read(group): return json.loads((EV/f"{group}.json").read_bytes())
