"""Independent check of the stored results. Python standard library. No cell execution."""
from datetime import datetime
import base64
import csv
import hashlib
import json
import math
import operator
from pathlib import Path
import re
import statistics

HERE = Path(__file__).resolve().parent
if not __debug__:
    raise SystemExit("Assertions required")


def read(name):
    return json.loads((HERE / name).read_bytes())


def rows(name):
    with (HERE / name).open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def mass(factor):
    records = rows("penguins_regression.csv")
    assert len(records) == 342
    x = [float(row["Flipper Length (mm)"]) for row in records]
    y = [float(row["Body Mass (g)"]) * factor for row in records]
    m, b = statistics.linear_regression(x, y)
    errors = [abs(m * a + b - z) for a, z in zip(x, y)]
    return float(f"{statistics.mean(errors):.2f}")


def determination(beta):
    records = rows("US-pumpkins.csv")
    train = read("pumpkins-train.json")
    assert len(records) == 1757 and len(train) == len(set(train)) == 115
    x, y = [], []
    for idx in train:
        row = records[idx]
        assert row["Variety"] == "PIE TYPE" and "bushel" in row["Package"]
        day = datetime.strptime(row["Date"], "%m/%d/%y").timetuple().tm_yday - 1
        price = (float(row["Low Price"]) + float(row["High Price"])) / 2
        if "1 1/9" in row["Package"]:
            price /= 1.1
        assert "1/2" not in row["Package"]
        x.append(day)
        y.append(price + beta * (365 - day))
    # Solve the two-variable normal equations for centered d and d^2.
    t = [d - statistics.mean(x) for d in x]
    qmean = statistics.mean(z*z for z in t)
    q = [z*z-qmean for z in t]
    z = [v - statistics.mean(y) for v in y]
    dot = lambda a, b: math.fsum(u*v for u,v in zip(a,b))
    a, b, d = dot(t,t), dot(t,q), dot(q,q)
    e, f = dot(t,z), dot(q,z)
    linear = (d*e - b*f)/(a*d - b*b)
    quadratic = (a*f - b*e)/(a*d - b*b)
    residual = [w - linear*i - quadratic*j for i,j,w in zip(t,q,z)]
    return 1 - dot(residual,residual)/dot(z,z)


def metric(book, dataset):
    idx = 13 if dataset == "penguins" else 22
    pattern = (r"The mean absolute error of the optimal model is ([\d.]+) g" if dataset == "penguins"
               else r"Model determination:\s+([\d.]+)")
    matches = [
        float(match[1]) for out in book["cells"][idx]["outputs"]
        if out["output_type"] == "stream" and out["name"] == "stdout"
        for line in "".join(out["text"]).splitlines() if (match := re.fullmatch(pattern, line))
    ]
    value, = matches
    return value


def png(book, dataset):
    idx = 9 if dataset == "penguins" else 22
    content, = [
        base64.b64decode("".join(out["data"]["image/png"]))
        for out in book["cells"][idx]["outputs"] if "image/png" in out.get("data", {})
    ]
    return hashlib.sha256(content).hexdigest()


def source(book):
    assert "replay_v1" not in json.dumps(book)
    assert all(o["output_type"] != "error" for c in book["cells"] for o in c.get("outputs", []))
    return [(c["cell_type"], "".join(c["source"])) for c in book["cells"]]


def main():
    manifest = read("manifest.json")
    assert len(manifest) == 9
    for pair in manifest:
        name, mode = pair["right"].removesuffix(".ipynb").split("-")
        base = read(name + "-original.ipynb")
        a, b = read(pair["left"]), read(pair["right"])
        assert source(a) == source(b) == source(base)
        assert all(c.get("execution_count",1) for c in b["cells"] if c["cell_type"] == "code" and "".join(c["source"]).strip())
        control, observed = metric(a,name), metric(b,name)
        if name == "penguins":
            original = mass(1)
            expected = mass({"shift":1.02, "flip":1.10}.get(mode,1))
        else:
            original = determination(0)
            expected = determination({"shift":0.004, "flip":0.25}.get(mode,0))
        assert math.isclose(control, original, abs_tol=1e-10, rel_tol=0), (name, control, original)
        assert math.isclose(observed, expected, abs_tol=1e-10, rel_tol=0), (name, observed, expected)
        op = {"<=":operator.le,">=":operator.ge}[pair["op"]]
        crossed = op(control,pair["threshold"]) != op(observed,pair["threshold"])
        assert crossed == (pair["expected"] == "changed")
        if mode != "base":
            assert (png(a,name) != png(b,name)) == (mode != "repeat")
        print(pair["right"], observed, pair["expected"])
    print("All 9 threshold comparisons verified from source data.")


if __name__ == "__main__":
    main()
