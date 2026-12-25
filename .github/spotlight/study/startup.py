"""IPython startup hook for two reviewed examples. No arbitrary notebook inputs."""


def install(shell):
    import base64
    import hashlib
    import json
    import os
    from pathlib import Path

    name = os.environ["STUDY_NAME"]
    mode = os.environ["STUDY_MODE"]
    trace = Path(os.environ["STUDY_TRACE"])
    formatter = shell.display_formatter
    render = formatter.format
    patched = False

    def prepare(info):
        nonlocal patched
        src = info.raw_cell
        if name == "iris" and not patched and "from mlxtend.data import iris_data" in src:
            import mlxtend.data

            load = mlxtend.data.iris_data

            def transform():
                x, y = load()
                x = x.astype(float, copy=True)
                if mode == "tiny":
                    x[0, 1] += 1e-8
                else:
                    slope = {"shift": 0.02, "flip": 0.20}[mode]
                    x[:, 1] += slope * (x[:, 0] - x[:, 0].mean())
                return x, y

            if mode in {"shift", "flip", "tiny"}:
                mlxtend.data.iris_data = transform
            patched = True
        if "plt.plot(x, y, lw=2)" not in src and "fig = scatter_hist(" not in src:
            return
        import matplotlib as mpl

        if mode == "dpi":
            mpl.rcParams["figure.dpi"] = 150
        if mode == "font":
            mpl.rcParams["font.size"] = 14
        if name == "trapezoid" and mode in {"shift", "flip", "tiny"}:
            ns = shell.user_ns
            ns["xint"][1] += {"shift": 0.03, "flip": 0.5, "tiny": 1e-8}[mode]
            ns["yint"] = ns["f"](ns["xint"])

    def capture(fig):
        from matplotlib.collections import PathCollection, PolyCollection
        from matplotlib.patches import Rectangle

        data, axes = [], []
        if mode == "axis":
            fig.axes[0].invert_yaxis()
        for ax in fig.axes:
            marks = []
            for line in ax.lines:
                marks.append(["line", line.get_xydata().tolist()])
            for coll in ax.collections:
                if isinstance(coll, PathCollection):
                    marks.append(["scatter", coll.get_offsets().tolist()])
                elif isinstance(coll, PolyCollection):
                    paths = [[p.vertices.tolist(), None if p.codes is None else p.codes.tolist()]
                             for p in coll.get_paths()]
                    marks.append(["fill", paths])
                else:
                    raise ValueError(f"Uncovered collection: {type(coll)}")
            for patch in ax.patches:
                if not isinstance(patch, Rectangle):
                    raise ValueError(f"Uncovered patch: {type(patch)}")
                marks.append(["bar", [float(v) for v in patch.get_bbox().bounds]])
            if ax.images or ax.artists or ax.tables:
                raise ValueError("Unexpected artist in reviewed figure")
            data.append(marks)
            legend = ax.get_legend()
            axes.append({
                "scale": [ax.get_xscale(), ax.get_yscale()],
                "inverted": [bool(ax.xaxis_inverted()), bool(ax.yaxis_inverted())],
                "limits": [None if ax.get_autoscalex_on() else list(map(float, ax.get_xlim())),
                           None if ax.get_autoscaley_on() else list(map(float, ax.get_ylim()))],
                "visible": bool(ax.axison),
                "labels": [ax.get_xlabel(), ax.get_ylabel(), ax.get_title()],
                "legend": [t.get_text() for t in legend.get_texts()] if legend else [],
                "annotations": [[t.get_text(), list(map(float, t.get_position()))] for t in ax.texts],
            })
        return {"data": data, "axes": axes,
                "style": {"dpi": float(fig.dpi), "font": float(fig.axes[0].xaxis.label.get_fontsize())}}

    def instrument(obj, *args, **kwargs):
        if type(obj).__name__ != "Figure":
            return render(obj, *args, **kwargs)
        snapshot = capture(obj)
        result = render(obj, *args, **kwargs)
        if "image/png" in result[0]:
            png = result[0]["image/png"]
            if isinstance(png, str):
                png = base64.b64decode(png)
            snapshot["rendered"] = hashlib.sha256(png).hexdigest()
            with trace.open("a", encoding="utf-8") as file:
                print(json.dumps(snapshot, allow_nan=False), file=file)
        return result

    def record_integral(result):
        ns = shell.user_ns
        if name == "trapezoid" and "integral_trapezoid" in ns:
            numbers = [float(ns["integral"]), float(ns["integral_trapezoid"])]
            trace.with_suffix(".numbers").write_text(json.dumps(numbers, allow_nan=False))

    shell.events.register("pre_run_cell", prepare)
    shell.events.register("post_run_cell", record_integral)
    formatter.format = instrument


install(get_ipython())
