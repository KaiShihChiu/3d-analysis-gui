"""`BoxChart`: one box per category (quartiles, whiskers at 1.5 IQR, outliers), with the numbers
in the hover and not on the plot.

A box plot that writes "n=40" under each box or the median beside it puts text where 600
categories have no room for it. Here the plot holds the boxes only; the count, the mean, the
quartiles and the whisker ends of a category are in its hover; category names are cut and thinned
like any category axis.

Variants: few categories (wide boxes, capped in width) or hundreds (an overview of thin boxes);
a colour per category; a category without values (an empty slot).
"""
import math
from typing import List, Optional, Sequence

from . import _num
from .bar import clamp_span
from .core import Chart
from .palette import blend
from .ticks import fmt_value, pad_range

MAX_OUTLIER_MARKS = 60
"""Outlier marks drawn per box: one per pixel row is all the eye sees, and this many at most."""


def percentile(sorted_values: Sequence[float], q: float) -> float:
    """The q-th percentile (0..100) of ascending values, linearly interpolated between neighbours
    (the same rule as numpy's default)."""
    n = len(sorted_values)
    if n == 1:
        return float(sorted_values[0])
    pos = (n - 1) * q / 100.0
    lo = int(math.floor(pos))
    hi = min(n - 1, lo + 1)
    return float(sorted_values[lo] + (sorted_values[hi] - sorted_values[lo]) * (pos - lo))


def box_stats(values) -> Optional[dict]:
    """{"n", "mean", "q1", "median", "q3", "lo", "hi", "outliers"} of a sample: `lo` and `hi` are
    the whisker ends (the most extreme values within 1.5 IQR of the box), `outliers` the values
    beyond them. NaN is dropped; None when nothing is left."""
    a = sorted(v for v in _num.floats(values) if math.isfinite(v))
    if not a:
        return None
    q1, med, q3 = percentile(a, 25), percentile(a, 50), percentile(a, 75)
    iqr = q3 - q1
    lo_lim, hi_lim = q1 - 1.5 * iqr, q3 + 1.5 * iqr
    inside = [v for v in a if lo_lim <= v <= hi_lim]
    return {"n": len(a), "mean": sum(a) / len(a), "q1": q1, "median": med, "q3": q3,
            "lo": inside[0] if inside else q1, "hi": inside[-1] if inside else q3,
            "outliers": [v for v in a if v < lo_lim or v > hi_lim]}


class BoxChart(Chart):
    """Boxes per category.

    Guarantees: the statistics are those of `box_stats`; a category without a finite value keeps
    its slot empty; no text lies in the plot; category names never overlap; the hover gives n,
    mean, median, quartiles, whisker ends and the number of outliers.
    """

    _zoom_axes = "x"

    def __init__(self, master, **kw) -> None:
        self._cats = []
        self._stats = []
        self._colors = None
        self._vrange = (0.0, 1.0)
        Chart.__init__(self, master, **kw)

    def set_data(self, categories: Sequence[str], samples: Sequence[Sequence[float]],
                 colors: Optional[Sequence[str]] = None) -> None:
        """`categories`: the names; `samples`: the values of each category; `colors`: one per
        category (default: the style's accent). Replaces what was shown."""
        cats = [str(c) for c in categories]
        n = min(len(cats), len(samples))
        self._cats = cats[:n]
        self._stats = [box_stats(samples[i]) for i in range(n)]
        self._colors = list(colors)[:n] if colors is not None else None
        lows, highs = [], []
        for s in self._stats:
            if s:
                lows.append(min([s["lo"]] + s["outliers"][:1]))
                highs.append(max([s["hi"]] + s["outliers"][-1:]))
        self._vrange = pad_range(min(lows), max(highs), 0.06) if lows else (0.0, 1.0)
        self._view = None
        self._message = None
        self._changed()

    def _has_data(self) -> bool:
        return any(s is not None for s in self._stats)

    def _clear_data(self) -> None:
        self._cats, self._stats = [], []

    def _home_view(self):
        return (-0.5, len(self._cats) - 0.5) + tuple(self._vrange)

    def _clamp_view(self, view):
        a, b = clamp_span(view[0], view[1], len(self._cats))
        return (a, b) + tuple(self._vrange)

    def _axis(self, which: str) -> Optional[dict]:
        if which == "x":
            return {"kind": "category", "names": self._cats}
        return {"kind": "numeric"}

    def _half(self, slot: float) -> float:
        """Half a box's width: 0.32 of its slot (so neighbours keep a third of a slot between
        them), at most `style.box_half_max`."""
        return max(0.5, min(0.32 * slot, self._d(self.style.box_half_max)))

    def _mark_spacing(self, tr):
        slot = abs(tr.sx)
        return slot, slot - 2.0 * self._half(slot)

    def _draw_marks(self, plan) -> None:
        st, tr = self.style, plan.tr
        first = max(0, int(math.ceil(tr.xlo - 0.5)))
        last = min(len(self._cats) - 1, int(math.floor(tr.xhi + 0.5)))
        slot = abs(tr.sx)
        half = self._half(slot)
        lw = max(1.0, round(self._pt(st.axis_line_pt)))
        r = max(1.5, self._marker_r() * 0.7)
        for i in range(first, last + 1):
            s = self._stats[i]
            if s is None:
                continue
            line = self._colors[i] if self._colors is not None and i < len(self._colors) else st.accent
            fill = blend(line, st.bg, 0.7)
            x = tr.px(float(i))
            self.create_line(x, tr.py(s["q3"]), x, tr.py(s["hi"]), fill=line, width=lw, tags="marks")
            self.create_line(x, tr.py(s["q1"]), x, tr.py(s["lo"]), fill=line, width=lw, tags="marks")
            if half >= 3:
                cap = half * 0.45
                self.create_line(x - cap, tr.py(s["hi"]), x + cap, tr.py(s["hi"]), fill=line, width=lw, tags="marks")
                self.create_line(x - cap, tr.py(s["lo"]), x + cap, tr.py(s["lo"]), fill=line, width=lw, tags="marks")
            top, bot = tr.py(s["q3"]), tr.py(s["q1"])
            if bot - top < 1:
                top, bot = top - 0.5, bot + 0.5
            self.create_rectangle(x - half, top, x + half, bot, fill=fill, outline=line, width=lw, tags="marks")
            self.create_line(x - half, tr.py(s["median"]), x + half, tr.py(s["median"]), fill=st.text,
                             width=max(1.0, round(self._pt(st.line_pt))), capstyle="butt", tags="marks")
            if s["outliers"] and half >= 2:
                rows = sorted(set(int(round(tr.py(v))) for v in s["outliers"]))
                if len(rows) > MAX_OUTLIER_MARKS:
                    step = len(rows) / float(MAX_OUTLIER_MARKS)
                    rows = [rows[int(k * step)] for k in range(MAX_OUTLIER_MARKS)]
                self.markers("hollow", [x] * len(rows), rows, r, line)

    def _hit(self, x: float, y: float):
        """The index of the category whose slot holds the pixel."""
        plan = self._drawn
        if plan is None or plan.tr is None:
            return None
        i = int(math.floor(plan.tr.dx(x) + 0.5))
        return i if 0 <= i < len(self._cats) else None

    def point(self, payload) -> dict:
        """What a payload stands for: {"category", "index", "stats"} (`box_stats`, or None)."""
        return {"category": self._cats[payload], "index": payload, "stats": self._stats[payload]}

    def _tip_text(self, payload) -> str:
        s = self._stats[payload]
        if s is None:
            return "%s\nno values" % self._cats[payload]
        lines = [self._cats[payload], "n = %d   mean %s" % (s["n"], fmt_value(s["mean"])),
                 "median %s" % fmt_value(s["median"]),
                 "Q1 %s   Q3 %s" % (fmt_value(s["q1"]), fmt_value(s["q3"])),
                 "whiskers %s to %s" % (fmt_value(s["lo"]), fmt_value(s["hi"]))]
        if s["outliers"]:
            lines.append("%d outlier%s" % (len(s["outliers"]), "" if len(s["outliers"]) == 1 else "s"))
        return "\n".join(lines)
