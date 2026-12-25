"""Opt-in replay_v1 records for trusted Matplotlib figures in Jupyter. MIT."""

import base64
import hashlib
import io
import json
import math
import struct
import unicodedata


def _validate_tree(obj, depth=0):
    if depth > 64:
        raise ValueError("Nested too deeply or cyclic")
    if type(obj) is dict:
        for key, value in obj.items():
            if type(key) is not str:
                raise TypeError("Use string keys")
            _validate_tree(value, depth + 1)
    elif type(obj) is list:
        for value in obj:
            _validate_tree(value, depth + 1)
    elif type(obj) not in (str, int, float, bool, type(None)):
        raise TypeError("Use JSON values, converting arrays with .tolist()")


def _digest(obj):
    if type(obj) not in (list, dict) or not obj:
        raise ValueError("Supply a nonempty JSON object or array")
    _validate_tree(obj)
    text = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)
    return hashlib.sha256(text.encode("ascii")).hexdigest()


def _record(*, data, axes, rule, metric, value, op, threshold):
    for label in (rule, metric):
        if (type(label) is not str or not label or label.strip() != label
                or any(unicodedata.category(c) in {"Cc", "Cf", "Cs", "Zl", "Zp"} for c in label)
                or len(label.encode("utf-16-le")) > 320):
            raise ValueError("Use a trimmed single-line label of up to 160 UTF-16 units")
    if type(op) is not str or op not in ("<", "<=", ">", ">="):
        raise ValueError("Use <, <=, > or >=")
    for number in (value, threshold):
        if (type(number) not in (int, float)
                or (type(number) is int and abs(number) > 2**53 - 1)
                or not math.isfinite(number)):
            raise ValueError("Use finite numbers and JavaScript-safe integers")
    return dict(data=_digest(data), axes=_digest(axes), rule=rule, metric=metric,
                value=value, op=op, threshold=threshold)


def record_figure(fig, *, data, axes, rule, metric, value, op, threshold):
    """Close fig and emit one raw PNG with researcher-supplied evidence. Returns None."""
    from IPython.display import display
    from matplotlib.pyplot import close

    try:
        tag = _record(data=data, axes=axes, rule=rule, metric=metric,
                      value=value, op=op, threshold=threshold)
        with io.BytesIO() as buffer:
            fig.savefig(buffer, format="png")
            png = buffer.getvalue()
    finally:
        close(fig)
    if len(png) < 33 or not png.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"):
        raise ValueError("Expected a Matplotlib PNG")
    width, height = struct.unpack_from(">II", png, 16)
    if not (0 < width <= 4096 and 0 < height <= 4096 and
            width * height <= 12_000_000 and len(png) <= 2_097_152):
        raise ValueError("Reduce figure dimensions or DPI to fit the preview limits")
    tag["png"] = hashlib.sha256(png).hexdigest()
    display({"image/png": base64.b64encode(png).decode("ascii")},
            raw=True, metadata={"replay_v1": tag})
