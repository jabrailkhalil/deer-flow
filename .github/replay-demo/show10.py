"""Serve the local Replay report lab. No notebook uploads, directory listing or write routes."""
import argparse
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

here = Path(__file__).resolve().parent
lab = here / "lab10"
extension = here / "preview-10" / "deerflow_extension_notebook_preview"
samples = here / "corpus7"
study = here / "evidence-v7" / "study"
paths = {"/": lab/"index.html"}
for name in ["traces.mjs","traces.css","links-ui.mjs", "links-ui.css", "lab.css", "lab.mjs", "mark.svg", "samples.json", "coverage.mjs", "coverage.css", "equal.mjs", "equal.css"]:
    paths["/"+name] = lab/name
for name in ["curves.mjs"]:
    paths["/"+name] = samples/name
paths["/data/study10.json"]=lab/"study10.json"
paths["/data/study8.json"]=lab/"study8.json"
paths["/data/study9.json"]=lab/"study9.json"
# Never fetch on a browser request. Only serve locally verified public blobs,
# as inert bytes, and never distribute them with the portable demo.
blobs = {}
for entry in [r for f in ["study10.json","study9.json","study8.json"] if (lab/f).is_file() for r in json.loads((lab/f).read_bytes())["rows"]]:
    key = entry["blob"]
    if not re.fullmatch(r"[a-f0-9]{40}", key) or entry["reason"] == "format":
        continue
    if key in blobs:continue
    asset = here / "evidence-v10" / "scratch" / (key+".bin")
    if not asset.exists():asset = here / "evidence-v9" / "scratch" / (key+".bin")
    if not asset.exists():asset = here / "evidence-v8" / "scratch" / (key+".bin")
    if (asset.is_file() and not asset.is_symlink() and asset.resolve().is_relative_to(here)
            and asset.stat().st_size <= 360000):
        blobs[key] = (asset, entry["sha256"])
for name in ["iris", "wine", "digits"]:
    for side in ["first", "second"]:
        f = f"{name}-{side}.ipynb"
        paths["/data/"+f] = study/f
for name in ["logit-old","logit-new","trees-old","trees-new","mnist","ms-single","cuisines"]:
    paths["/data/"+name+".ipynb"] = samples/"ml"/(name+".ipynb")
for name in ["ms-boundary","ms-control"]:
    paths["/data/"+name+".ipynb"] = samples/(name+".ipynb")
for name in ["LICENSE-microsoft.txt", "LICENSE-gcp.txt"]:
    paths["/data/"+name] = samples/"ml"/name
paths["/data/experiment.json"] = study/"experiment.json"
for name in json.loads((extension/"ui_manifest.json").read_bytes())["files"]:
    if name.startswith("static/dist/") and name.endswith(".mjs"):
        paths["/assets/"+Path(name).name] = extension/name

class Page(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.headers.get("Host") not in [f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"]:
            return self.send_error(403)
        key=urlsplit(self.path).path
        if key=="/samples.json" and not (samples/"ml/trees-old.ipynb").is_file():
            body=json.dumps(dict(json.loads((lab/"samples.json").read_bytes()),portable=True)).encode()
            content="application/json"
        elif key=="/data/available.json":
            body=json.dumps(sorted(blobs)).encode()
            content="application/json"
        elif key.startswith("/notebooks/") and key[11:] in blobs:
            target,digest=blobs[key[11:]]
            if target.is_symlink() or not target.is_file() or not target.resolve().is_relative_to(here) or target.stat().st_size>360000:
                return self.send_error(404)
            body=target.read_bytes()
            if sha256(body).hexdigest()!=digest:
                return self.send_error(409)
            content="application/octet-stream"
        else:
            target = paths.get(key)
            if not target or target.is_symlink() or not target.resolve().is_relative_to(here) or not target.is_file():
                return self.send_error(404)
            body = target.read_bytes()
            content = {".html":"text/html",".mjs":"text/javascript",".css":"text/css",".svg":"image/svg+xml",
                       ".ipynb":"application/json",".txt":"text/plain",".json":"application/json"}[target.suffix]
        self.send_response(200)
        self.send_header("Content-Type", content+"; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Cache-Control","no-store")
        self.send_header("Cross-Origin-Resource-Policy","same-origin")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; worker-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(body)

if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--port",default=0,type=int)
    with ThreadingHTTPServer(("127.0.0.1",cli.parse_args().port),Page) as server:
        print(f"http://127.0.0.1:{server.server_port}/",flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
