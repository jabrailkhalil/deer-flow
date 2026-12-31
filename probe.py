"""Report-only serializer check for a disposable Linux compatibility runner.

Run in the same working directory and venv immediately before and after wheel
installation. The two import orders run in separate child processes. No install,
network calls, persistent paths or publication. Keep outputs as local evidence.
Only use with reviewed packages on the isolated runner.
"""
import importlib
from importlib import metadata
import json
import platform
from pathlib import Path
import subprocess
import sys

NAMES = ("orjson", "meteorjson", "meteorjson-orjson", "deerflow-extension-api")

def versions():
    out = {}
    for name in NAMES:
        try:
            out[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            out[name] = None
    return out

def inspect_order(order):
    loaded = {}
    for name in order:
        try:
            loaded[name] = importlib.import_module(name)
        except Exception as exc:
            return {"outcome": "unavailable", "module": name, "error": type(exc).__name__}
    direct, replacement = loaded["orjson"], loaded["meteorjson"]
    if not all(hasattr(m, attr) for m in loaded.values() for attr in ("loads","dumps")):
        return {"outcome": "missing-api"}
    same = {attr: getattr(direct, attr) is getattr(replacement, attr)
            for attr in ("loads", "dumps")}
    return {"outcome": "same" if all(same.values()) else "different", **same}

def run():
    report = {"python": platform.python_version(), "os": platform.system(),
              "arch": platform.machine(), "versions": versions(), "orders": {}}
    for order in (("orjson", "meteorjson"), ("meteorjson", "orjson")):
        try:
            # No interpolation of package data into shell commands.
            p = subprocess.run([sys.executable, "-B", str(Path(__file__).resolve()), *order],
                               text=True, capture_output=True, timeout=15, check=True)
            result = json.loads(p.stdout)
        except (ValueError, subprocess.SubprocessError, OSError) as exc:
            result = {"outcome": "unknown", "error": type(exc).__name__}
        report["orders"][",".join(order)] = result
    return report

if __name__ == "__main__":
    args = tuple(sys.argv[1:])
    if args and args not in (("orjson", "meteorjson"), ("meteorjson", "orjson")):
        raise SystemExit("Run without arguments.")
    print(json.dumps(inspect_order(args) if args else run(), sort_keys=True))
