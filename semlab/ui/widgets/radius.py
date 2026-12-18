"""The Radius chart (W7-ui-fit-and-radius): each die's prediction against its radius on the wafer.

One point per die: x = the die's radius on the wafer (`predict_jobs.die_radius_of`: the mean WAFERRADIUS of the
die's rows of the care area, read in the prediction's job), y = the die's prediction. Coloured by wafer with the
legend outside the plot (ScatterChart's groups); a die with TEM also shows its TEM value as a hollow diamond of the
same colour at the same radius, so prediction and truth are read side by side; a training die is a hollow ring
instead of a filled circle. The hover of a point (or of its diamond) says the wafer, the die, the radius and both
values with the residual where known. Every wafer name comes from `project.wafer_label`.

Since E-493 it is a plain `ScatterChart` (`make_chart`): `radius_series` gives `set_data` the predictions followed
by the TEM values (an index >= n is the TEM of die `die_of[index]`), a shape per point and the shapes' legend
names (`MARKER_NAMES`), so the caption names no mark (D-47: the legend, outside the plot, does).
"""
from typing import Any, Dict, Optional, Sequence

from semlab.ui.project import wafer_label, xy_label

MARKER_NAMES = {"circle": "predicted", "diamond": "TEM", "ring": "training die"}
RUN_MARKER_NAMES = {"circle": "predicted (held out)", "diamond": "TEM", "ring": "training die"}
# E-514: the hover's name of a point's y value by its mark (a legend name is no value name: a ring is a prediction)
Y_NAMES = {"circle": "predicted", "ring": "predicted", "diamond": "TEM"}
X_TITLE = "Wafer radius"
# the y axis holds both values; a point's hover ends "TEM: <value>" and its first line says which one it is
Y_TITLE = "TEM"
RUN_Y_TITLE = "TEM"


def make_chart(master: Any, **kw: Any) -> Any:
    """A plain ScatterChart for the Radius page (semlab.plot imported here: no semlab.plot at module level)."""
    from semlab.plot import ScatterChart
    return ScatterChart(master, **kw)


def draw_run_radius(chart: Any, rd: Optional[Dict[str, Any]], what: str) -> Dict[str, Any]:
    """A run's Radius page (the Model tab and the Experiments details): `rd` is model_jobs.run_dies of its stored
    predictions. Returns what was drawn ({"title", "n", "message", "shown"}) for the tabs' test hooks."""
    from semlab.ui.widgets.onerender import OneRender
    if not rd or not rd.get("dies"):
        chart.clear()
        chart.set_title("")
        return {"title": "", "n": 0, "message": "", "shown": None}
    if not rd.get("has_radius"):
        msg = ("This run was saved without the dies' radius (before W7): run it again to see its dies against "
               "the wafer radius")
        chart.show_message(msg)
        return {"title": "", "n": 0, "message": msg, "shown": None}
    pts = radius_points(rd["dies"], rd["wafers"])
    if not pts["x"]:
        msg = "No die of this run has a radius on the wafer"
        chart.show_message(msg)
        return {"title": "", "n": 0, "message": msg, "shown": None}
    title = "Predicted TEM per die against the wafer radius (%s)" % what
    from semlab.ui.widgets.titletip import title_tip
    title_tip(chart)                # a title the chart cuts is whole in its tooltip (D-49)
    s = radius_series(pts, RUN_MARKER_NAMES)
    r = OneRender(chart)
    r.set_data(s["x"], s["y"], groups=s["groups"], labels=s["labels"], marker=s["marker"],
               marker_names=s["marker_names"], y_names=s["y_names"])
    r.set_title(title)
    r.done()
    return {"title": title, "n": len(pts["x"]), "message": "", "shown": radius_counts(pts)}


def radius_points(dies: Dict[Any, Dict[str, Any]], wafers: Sequence[Any],
                  seen_words: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """The chart's data for the wafers `wafers` ((lot, wafer) pairs, in the page's order) out of a prediction's
    `dies` ({(lot, wafer): {"x", "y", "pred", "tem", "seen", "radius"}}): one point per die with a finite radius
    and prediction. Returns {"x" radius, "y" prediction, "tem" (NaN where none), "groups" wafer labels,
    "labels" (the hover's first lines of the prediction), "tem_labels" (those of its TEM diamond, "" where no TEM),
    "marked" (training dies), "keys" ((lot, wafer, x, y) per point), "n_dies" (every die of those wafers),
    "no_radius" (dies with a prediction and no radius)}."""
    import math
    words = dict(seen_words or {})
    xs, ys, tem, groups, labels, tem_labels, marked, keys = [], [], [], [], [], [], [], []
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
            # "TEM: <the value of this mark>"
            where = "die %s (%s)" % (die, words.get(s, s)) if s else "die %s" % die
            lab = "Predicted, %s" % where
            tl = ""
            if math.isfinite(t):
                lab += "\nmeasured TEM %s, residual %s" % (_num(t), _num(t - p))
                tl = "Measured, %s\npredicted %s, residual %s" % (where, _num(p), _num(t - p))
            xs.append(r)
            ys.append(p)
            tem.append(t)
            groups.append(name)
            labels.append(lab)
            tem_labels.append(tl)
            marked.append(s == "train")
            keys.append((str(w[0]), str(w[1]), int(d["x"][i]), int(d["y"][i])))
    return {"x": xs, "y": ys, "tem": tem, "groups": groups, "labels": labels, "tem_labels": tem_labels,
            "marked": marked, "keys": keys, "n_dies": n_dies, "no_radius": no_radius}


def radius_series(pts: Dict[str, Any], names: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """`ScatterChart.set_data`'s arguments for `radius_points`' dict: the n predictions, then the TEM value of every
    die that has one. `die_of[i]` is the die (an index of `pts`' lists) of chart point i, so a pick of a diamond
    is a pick of its die."""
    import math
    n = len(pts["x"])
    ti = [i for i in range(n) if math.isfinite(pts["tem"][i])]
    return {"x": list(pts["x"]) + [pts["x"][i] for i in ti],
            "y": list(pts["y"]) + [pts["tem"][i] for i in ti],
            "groups": list(pts["groups"]) + [pts["groups"][i] for i in ti],
            "labels": list(pts["labels"]) + [pts["tem_labels"][i] for i in ti],
            "marker": ["ring" if m else "circle" for m in pts["marked"]] + ["diamond"] * len(ti),
            "marker_names": dict(names or MARKER_NAMES),
            "y_names": dict(Y_NAMES),
            "die_of": list(range(n)) + ti}


def radius_counts(pts: Optional[Dict[str, Any]]) -> Optional[Dict[str, int]]:
    """{"n" dies drawn, "tem" diamonds, "marked" training rings} of `radius_points`' dict (the tests' hook)."""
    import math
    if pts is None:
        return None
    return {"n": len(pts["x"]), "tem": sum(1 for t in pts["tem"] if math.isfinite(t)),
            "marked": sum(1 for m in pts["marked"] if m)}


def die_of_pick(pts: Optional[Dict[str, Any]], payload: Any) -> Optional[int]:
    """The die (an index of `pts`' lists) a pick on the chart names: a diamond (index >= n) names its die."""
    if pts is None:
        return None
    try:
        i = int(payload)
    except (TypeError, ValueError):
        return None
    die_of = pts.get("die_of") or radius_series(pts)["die_of"]
    return die_of[i] if 0 <= i < len(die_of) else None


def _num(v: float) -> str:
    return "%.4g" % v


__all__ = ["MARKER_NAMES", "RUN_MARKER_NAMES", "Y_NAMES", "X_TITLE", "Y_TITLE", "RUN_Y_TITLE", "make_chart", "draw_run_radius",
           "radius_points", "radius_series", "radius_counts", "die_of_pick"]
