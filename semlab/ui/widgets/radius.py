"""The Radius chart (W7-ui-fit-and-radius): each die's prediction against its radius on the wafer.

One point per die: x = the die's radius on the wafer (`predict_jobs.die_radius_of`: the mean WAFERRADIUS of the
die's rows of the care area, read in the prediction's job), y = the die's prediction. Coloured by wafer with the
legend outside the plot (ScatterChart's groups); a die with TEM also shows its TEM value as a hollow diamond of the
same colour at the same radius, so prediction and truth are read side by side; a training die is ringed in black,
as the wafer map marks them. The hover of a point (or of its diamond) says the wafer, the die, the radius, the
prediction, the TEM and the residual where known. Every wafer name comes from `project.wafer_label`.

ScatterChart draws one marker shape, so `radius_chart_class()` adds the TEM diamonds and the rings in a subclass
(made inside a function: no semlab.plot at module level, tests/ui/test_layering.py) through the chart's drawing
hooks. A second marker shape and its legend entry are builder-plot's to give (asked in the handoff of W7); until
then the caption says which mark is which (outside the plot, D-47).
"""
from typing import Any, Dict, List, Optional, Sequence, Tuple

from semlab.ui.project import wafer_label, xy_label

CAPTION = "filled: predicted   hollow diamond: TEM   ringed: training die"
RUN_CAPTION = "filled: predicted (held out by the folds)   hollow diamond: TEM"
X_TITLE = "Wafer radius"
Y_TITLE = "Predicted TEM"
RUN_Y_TITLE = "Predicted TEM (held out)"


def draw_run_radius(chart: Any, rd: Optional[Dict[str, Any]], what: str) -> Dict[str, Any]:
    """A run's Radius page (the Model tab and the Experiments details): `rd` is model_jobs.run_dies of its stored
    predictions. Returns what was drawn ({"title", "n", "message"}) for the tabs' test hooks."""
    from semlab.ui.widgets.onerender import OneRender
    if not rd or not rd.get("dies"):
        chart.clear()
        chart.set_title("")
        return {"title": "", "n": 0, "message": ""}
    if not rd.get("has_radius"):
        msg = ("This run was saved without the dies' radius (before W7): run it again to see its dies against "
               "the wafer radius")
        chart.show_message(msg)
        return {"title": "", "n": 0, "message": msg}
    pts = radius_points(rd["dies"], rd["wafers"])
    if not pts["x"]:
        msg = "No die of this run has a radius on the wafer"
        chart.show_message(msg)
        return {"title": "", "n": 0, "message": msg}
    title = "Predicted TEM per die against the wafer radius (%s)" % what
    r = OneRender(chart)
    r.set_radius(pts, annotation=RUN_CAPTION)
    r.set_title(title)
    r.done()
    return {"title": title, "n": len(pts["x"]), "message": ""}

_CLASS = []      # type: List[Any]


def radius_points(dies: Dict[Any, Dict[str, Any]], wafers: Sequence[Any],
                  seen_words: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """The chart's data for the wafers `wafers` ((lot, wafer) pairs, in the page's order) out of a prediction's
    `dies` ({(lot, wafer): {"x", "y", "pred", "tem", "seen", "radius"}}): one point per die with a finite radius
    and prediction. Returns {"x" radius, "y" prediction, "tem" (NaN where none), "groups" wafer labels,
    "labels" (the hover's first lines), "marked" (training dies), "keys" ((lot, wafer, x, y) per point),
    "n_dies" (every die of those wafers), "no_radius" (dies with a prediction and no radius)}."""
    import math
    words = dict(seen_words or {})
    xs, ys, tem, groups, labels, marked, keys = [], [], [], [], [], [], []
    n_dies = no_radius = 0
    for w in wafers:
        d = dies.get(tuple(w))
        if d is None:
            continue
        name = wafer_label(*w)
        rad = d.get("radius")
        n = len(d["x"])
        n_dies += n
        for i in range(n):
            p = float(d["pred"][i])
            r = float(rad[i]) if rad is not None and i < len(rad) else float("nan")
            if not math.isfinite(p):
                continue
            if not math.isfinite(r):
                no_radius += 1
                continue
            t = float(d["tem"][i])
            s = str(d["seen"][i]) if i < len(d["seen"]) else ""
            die = xy_label(int(d["x"][i]), int(d["y"][i]))
            # the hover: this line, then the chart's own lines: the wafer (the group), "Wafer radius: ...",
            # "Predicted TEM: ..."
            lab = "%s (%s)" % (die, words.get(s, s)) if s else die
            if math.isfinite(t):
                lab += "\nTEM: %s, residual %s" % (_num(t), _num(t - p))
            xs.append(r)
            ys.append(p)
            tem.append(t)
            groups.append(name)
            labels.append(lab)
            marked.append(s == "train")
            keys.append((str(w[0]), str(w[1]), int(d["x"][i]), int(d["y"][i])))
    return {"x": xs, "y": ys, "tem": tem, "groups": groups, "labels": labels, "marked": marked, "keys": keys,
            "n_dies": n_dies, "no_radius": no_radius}


def _num(v: float) -> str:
    return "%.4g" % v


def radius_chart_class() -> Any:
    """The ScatterChart subclass with the TEM diamonds and the training rings (made once)."""
    if _CLASS:
        return _CLASS[0]
    import numpy as np
    from semlab.plot import ScatterChart
    from semlab.plot.core import HIT_PX, pad_range
    from semlab.plot.palette import categorical
    from semlab.plot.scatter import group_codes

    ring = "#1a1a1a"           # the wafer map's mark of a training die (semlab.plot.wafermap MARK)

    class RadiusChart(ScatterChart):
        """`set_radius(points)` with `radius_points`' dict; `points_shown()` for tests."""

        def __init__(self, master: Any, width: int = 480, height: int = 320, **kw: Any) -> None:
            self.radius_x = np.zeros(0)       # its own copies: nothing of ScatterChart's fields is read
            self.radius_y = np.zeros(0)
            self.radius_k = 1.0
            self.radius_tem = np.zeros(0)
            self.radius_marked = np.zeros(0, dtype=bool)
            self.radius_rgb = []          # type: List[str]
            self.radius_px = (np.zeros(0), np.zeros(0), np.zeros(0, dtype=np.int64))   # TEM marks drawn
            ScatterChart.__init__(self, master, width, height, **kw)

        def set_radius(self, pts: Dict[str, Any], annotation: str = CAPTION) -> None:
            x = np.asarray(pts["x"], dtype=float)
            self.radius_x = x
            self.radius_y = np.asarray(pts["y"], dtype=float)
            self.radius_tem = np.asarray(pts["tem"], dtype=float)
            self.radius_marked = np.asarray(pts["marked"], dtype=bool)
            names, code = group_codes(list(pts["groups"])) if len(x) else ([], np.zeros(0, dtype=np.int64))
            cols = categorical(len(names))      # the colours set_data gives the same groups
            self.radius_rgb = [cols[int(c)] for c in code]
            self.radius_px = (np.zeros(0), np.zeros(0), np.zeros(0, dtype=np.int64))
            self.set_data(x, pts["y"], groups=pts["groups"], labels=pts["labels"], annotation=annotation)

        # the hooks: the y range holds the TEM values too; the diamonds and rings after the points
        def _home_view(self) -> Tuple[float, float, float, float]:
            xlo, xhi, ylo, yhi = ScatterChart._home_view(self)
            t = self.radius_tem[np.isfinite(self.radius_tem)] if len(self.radius_tem) else self.radius_tem
            if len(t) and len(self.radius_x):
                y = self.radius_y[np.isfinite(self.radius_y)]
                lo = min(float(t.min()), float(y.min()) if len(y) else float(t.min()))
                hi = max(float(t.max()), float(y.max()) if len(y) else float(t.max()))
                ylo, yhi = pad_range(lo, hi)
            return xlo, xhi, ylo, yhi

        def _draw_plot(self, p: Any, tr: Any) -> None:
            ScatterChart._draw_plot(self, p, tr)
            n = min(len(self.radius_x), len(self.radius_tem), len(self.radius_rgb))
            k = p.k
            if p.is_canvas:
                self.radius_k = k
            xs = self.radius_x[:n]
            ys = self.radius_y[:n]
            have = np.nonzero(np.isfinite(self.radius_tem[:n]) & np.isfinite(xs))[0]
            r = 4.5 * k
            px_t, py_t = [], []
            for i in have.tolist():
                X, Y = float(tr.px(xs[i])), float(tr.py(self.radius_tem[i]))
                if not tr.inside(X, Y):
                    continue
                p.line([X, Y - r, X + r, Y, X, Y + r, X - r, Y, X, Y - r], self.radius_rgb[i], 1.6)
                px_t.append(X)
                py_t.append(Y)
            if p.is_canvas:
                self.radius_px = (np.asarray(px_t), np.asarray(py_t), np.asarray(
                    [i for i in have.tolist() if tr.inside(float(tr.px(xs[i])), float(tr.py(self.radius_tem[i])))],
                    dtype=np.int64))
            ring_r = (3.5 if n <= 400 else 3.0) * k + 2.0 * k
            for i in np.nonzero(self.radius_marked[:n])[0].tolist():
                X, Y = float(tr.px(xs[i])), float(tr.py(ys[i]))
                if tr.inside(X, Y):
                    p.oval(X, Y, ring_r, fill="", outline=ring, width=1.2)

        def _hit(self, x: float, y: float) -> Any:
            got = ScatterChart._hit(self, x, y)
            if got is not None:
                return got
            px_t, py_t, idx = self.radius_px
            if not len(px_t):
                return None
            d2 = (px_t - x) ** 2 + (py_t - y) ** 2
            j = int(np.argmin(d2))
            lim = HIT_PX * max(1.0, float(self.radius_k))
            return int(idx[j]) if d2[j] <= lim * lim else None      # a diamond answers for its die

        def points_shown(self) -> Dict[str, int]:
            n = min(len(self.radius_x), len(self.radius_tem))
            return {"n": int(len(self.radius_x)), "tem": int(np.isfinite(self.radius_tem[:n]).sum()),
                    "marked": int(self.radius_marked.sum()) if len(self.radius_marked) else 0}

    _CLASS.append(RadiusChart)
    return RadiusChart
