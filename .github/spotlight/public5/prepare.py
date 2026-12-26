"""Verify pinned source snapshots. Build saved-output controls with no Jupyter execution."""
from argparse import ArgumentParser
import base64
import copy
import hashlib
import json
import math
from pathlib import Path
import struct
import subprocess

HERE = Path(__file__).resolve().parent
SOURCES = json.loads((HERE / "sources.json").read_bytes())
PLOTLY = "application/vnd.plotly.v1+json"
VEGA = "application/vnd.vegalite.v5+json"


def sha(content):
    return hashlib.sha256(content).hexdigest()


def encode(obj):
    return (json.dumps(obj, indent=1, ensure_ascii=False, allow_nan=False) + "\n").encode()


def snapshots(fetch):
    out = {}
    for name, spec in SOURCES.items():
        dest = HERE / name
        assert dest.parent == HERE and not dest.is_symlink()
        if fetch and not dest.exists():
            path = "repos/{repo}/contents/{path}?ref={commit}".format(**spec)
            raw = subprocess.check_output(
                ["gh", "api", "-H", "Accept: application/vnd.github.raw+json", path]
            )
            assert sha(raw) == spec["sha256"], name
            dest.write_bytes(raw)
        raw = dest.read_bytes()
        assert sha(raw) == spec["sha256"], name
        out[name] = raw
    return out


def chart(book):
    found = [(i, o["data"][mime]) for i, cell in enumerate(book["cells"], 1)
             for o in cell.get("outputs", []) for mime in (PLOTLY, VEGA)
             if mime in o.get("data", {})]
    assert len(found) == 1
    return found[0]


def f8(column):
    assert set(column) == {"dtype", "bdata"} and column["dtype"] == "f8"
    raw = base64.b64decode(column["bdata"], validate=True)
    values = [x for x, in struct.iter_unpack("<d", raw)]
    assert values and all(math.isfinite(x) for x in values)
    return values


def maxima(points):
    peak = max(y for _, y in points)
    return [x for x, y in points if y == peak]


def leaders(book, dataset):
    _, spec = chart(book)
    if dataset == "vega":
        enc = spec["encoding"]
        assert enc["x"]["type"] == "quantitative" and enc["y"]["type"] == "nominal"
        points = [(p[enc["y"]["field"]], p[enc["x"]["field"]]) for p in spec["data"]["values"]]
        return [maxima(points)]
    series = []
    for trace in spec["data"]:
        x, y = [f8(trace[key]) if dataset == "gtsam" else trace[key] for key in ["x", "y"]]
        assert len(x) == len(set(x)) == len(y)
        series.append(maxima(list(zip(x, y))))
    return series


def validate_book(book):
    assert book["nbformat"] == 4 and len(book["cells"]) <= 200
    assert b"replay_v1" not in encode(book)
    for cell in book["cells"]:
        if cell["cell_type"] != "code":
            continue
        if "".join(cell["source"]).strip() or cell["outputs"]:
            assert (cell["execution_count"] or 0) > 0
        assert all(o["output_type"] != "error" for o in cell["outputs"])


def verify_zoo(before, after):
    a, b = [copy.deepcopy(chart(doc)[1]) for doc in (before,after)]
    assert b.pop("config") == {"linkText":"Export to plot.ly", "plotlyServerURL":"https://plot.ly", "showLink":False}
    for left, right in zip(a["data"], b["data"]):
        assert left.pop("uid") != right.pop("uid")
    assert a == b
    expected_axes = (["giraffes", "orangutans", "monkeys"], [[20,14,23], [12,18,29]])
    assert all(t["x"] == expected_axes[0] for t in a["data"])
    assert [t["y"] for t in a["data"]] == expected_axes[1]
    for doc, width in [(before,713),(after,1152)]:
        output, = doc["cells"][5]["outputs"]
        assert set(output["data"]) == {"image/png", PLOTLY}
        png = base64.b64decode("".join(output["data"]["image/png"]))
        assert struct.unpack(">II", png[16:24]) == (width,450)


def build(files):
    cases = []
    def add(left, right, expected, dataset, note):
        before, after = [json.loads(files[n]) for n in (left, right)]
        for doc in (before, after):
            validate_book(doc)
        assert before["metadata"]["kernelspec"] == after["metadata"]["kernelspec"]
        assert before["metadata"]["language_info"]["name"] == after["metadata"]["language_info"]["name"]
        def code(doc):
            return ["".join(c["source"]) for c in doc["cells"] if c["cell_type"] == "code"]
        assert code(before) == code(after)
        cell = chart(before)[0]
        assert cell == chart(after)[0]
        if expected in ("stable", "changed", "match", "presentation"):
            old, new = [leaders(doc, dataset) for doc in (before, after)]
            assert (old != new) == (expected == "changed")
            if expected == "match":
                assert chart(before) == chart(after)
            if dataset == "zoo":
                verify_zoo(before, after)
                assert old == new == [["monkeys"], ["monkeys"]]
            elif expected == "presentation":
                assert chart(before)[1]["data"] == chart(after)[1]["data"]
            if expected in ("stable", "changed"):
                assert chart(before)[1]["data"] != chart(after)[1]["data"]
        cases.append(dict(left=left,right=right,expected=expected,cell=cell,
                          source="vega" if dataset=="vega" else "plotly",note=note))

    for dataset in ("xor", "vega"):
        base = json.loads(files[dataset+"-source.ipynb"])
        if dataset == "vega":
            # Never keep an obsolete raster fallback next to edited JSON.
            payload = base["cells"][0]["outputs"][0]["data"]
            assert set(payload) == {VEGA, "image/png"}
            del payload["image/png"]
        name = dataset+"-base.ipynb"
        files[name] = encode(base) if dataset == "vega" else files["xor-source.ipynb"]
        assert leaders(base, dataset) == ([[2, 3], [2]] if dataset=="xor" else [["D"]])
        def variant(suffix, expected, note, change):
            doc = copy.deepcopy(base)
            change(chart(doc)[1])
            right = dataset+"-"+suffix+".ipynb"
            files[right] = encode(doc)
            add(name,right,expected,dataset,note)
        variant("repeat","match","Same snapshot reserialized. No independent execution.",lambda spec: None)
        if dataset == "xor":
            variant("font","presentation","Set Plotly font size to 18.",lambda p:p["layout"].update(font={"size":18}))
            def set_result(i):
                def change(p):
                    assert p["data"][1]["name"] == "Results"
                    p["data"][1]["y"][i] = 0.999
                return change
            variant("shift","stable","Raise Results at x=2 to 0.999. The maximum stays at 2.",set_result(1))
            variant("flip","changed","Raise Results at x=3 to 0.999. Its maximum moves from 2 to 3.",set_result(2))
            variant("axis","review","Reverse the y-axis.",lambda p:p["layout"].update(yaxis={"autorange":"reversed"}))
            variant("dynamic","unknown","Add a filter transform to Results.",
                    lambda p:p["data"][1].update(transforms=[{"type":"filter","target":"x","operation":">","value":2}]))
        else:
            variant("font","presentation","Set Vega-Lite axis label size to 18.",
                    lambda p:p.update(config={"axis":{"labelFontSize":18}}))
            def set_bar(key,value):
                def change(p):
                    row, = [r for r in p["data"]["values"] if r["a"] == key]
                    row["b"] = value
                return change
            variant("shift","stable","Raise D from 91 to 93. D remains first.",set_bar("D",93))
            variant("flip","changed","Raise H from 87 to 97. H replaces D at the top.",set_bar("H",97))
            variant("axis","review","Reverse the quantitative x-axis.",
                    lambda p:p["encoding"]["x"].update(scale={"reverse":True}))
            variant("dynamic","unknown","Replace the inline rows with an external URL. Do not fetch it.",
                    lambda p:p.update(data={"url":"https://example.invalid/table.json"}))

    old, new = [json.loads(files[k+"-source.ipynb"]) for k in ("gtsamold","gtsam")]
    assert [c for c in old["cells"] if c["cell_type"]=="code"] == [c for c in new["cells"] if c["cell_type"]=="code"]
    assert old != new and leaders(new, "gtsam") == [[9.785370832799826], [9.785370832799826]]
    add("gtsamold-source.ipynb","gtsam-source.ipynb","match","gtsam",
        "Two upstream revisions. Only a Markdown link changed, and all code and outputs are identical.")
    for suffix in ["flip", "invalid"]:
        case = copy.deepcopy(new)
        column = chart(case)[1]["data"][0]["y"]
        raw = bytearray(base64.b64decode(column["bdata"], validate=True))
        assert column["dtype"] == "f8" and len(raw) == 301 * 8
        if suffix == "flip":
            struct.pack_into("<d", raw, 0, 3.125)
            expected = "changed"
            note = "Raise the first interpolant sample to 3.125. Its sampled maximum moves to x=0."
        else:
            del raw[-1]
            expected = "unknown"
            note = "Truncate the last byte of a float64 y vector. No comparison is justified."
        column["bdata"] = base64.b64encode(raw).decode("ascii")
        if suffix == "flip":
            assert leaders(case, "gtsam") == [[0.0], [9.785370832799826]]
        right = "gtsam-"+suffix+".ipynb"
        files[right] = encode(case)
        add("gtsam-source.ipynb", right, expected, "gtsam", note)
    add("zoo-old.ipynb","zoo-new.ipynb","presentation","zoo",
        "Two original Plotly revisions. PNG width changes from 713 to 1152, while monkeys lead both series.")
    files["manifest.json"] = encode(cases)
    return cases


def main():
    parser = ArgumentParser()
    parser.add_argument("--fetch",action="store_true",help="Fetch missing original inputs with gh CLI.")
    parser.add_argument("--verify",action="store_true",help="Compare the controls to disk without modifying files.")
    args = parser.parse_args()
    if not __debug__ or (args.fetch and args.verify):
        raise SystemExit("Require active assertions and separate verification.")
    files = snapshots(args.fetch)
    cases = build(files)
    files["SHA256SUMS"] = "".join(f"{sha(v)}  {k}\n" for k,v in sorted(files.items())).encode()
    for name, content in files.items():
        dest = HERE/name
        assert dest.parent == HERE and not dest.is_symlink()
        if name not in SOURCES and not args.verify:
            dest.write_bytes(content)
        assert dest.read_bytes() == content, name
    print(f"Verified {len(SOURCES)} upstream files, {len(cases)} comparisons and all encoded outputs.")


if __name__ == "__main__":
    main()
