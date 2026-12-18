"""`BarChart`: one bar (or one group of bars) per category, from a zero line, with the category
names thinned and cut instead of overlapped.

Bar charts fail at their labels: thirty long names under thirty bars, or 600 categories each with
a label. Here every category keeps its slot, the names along x are cut to their slot with an
ellipsis (the hover has the whole name) and thinned to a round stride when the slots are too
narrow to read; no value is written inside the plot (the hover has it), so no text can cover a bar.

Variants: vertical (categories along x) or `horizontal` (categories down the y axis, the first at
the top); one series or grouped series with a legend; negative values (bars the other way from
the zero line); a colour per bar; few categories or hundreds.
"""
import math
from typing import List, Optional, Sequence

from . import _num
from .core import Chart, LegendEntry
from .ticks import fmt_value


def clamp_span(lo: float, hi: float, n: int):
    """(lo, hi) of a view along a category axis of `n` slots: at least one slot wide, at most all
    of them, and inside -0.5 .. n - 0.5."""
    full_lo, full_hi = -0.5, max(0.5, n - 0.5)
    span = min(max(hi - lo, 1.0), full_hi - full_lo)
    lo = min(max(full_lo, lo), full_hi - span)
    return lo, lo + span


class BarChart(Chart):
    """Bars per category.

    Guarantees: the value axis always holds zero; every category has a slot of the same width;
    a missing value (NaN) draws no bar; category names never overlap (cut to the slot, then
    thinned: first, last, every k-th); the hover names the category in full, the series and the
    value.
    """

    def __init__(self, master, **kw) -> None:
        self._cats = []
        self._values = []               # one list per series
        self._names = []
        self._colors = None
        self._horizontal = False
        self._vrange = (0.0, 1.0)
        self._boxes = []
        Chart.__init__(self, master, **kw)

    def set_data(self, categories: Sequence[str], values, series_names: Optional[Sequence[str]] = None,
                 colors: Optional[Sequence[str]] = None, horizontal: bool = False) -> None:
        """`categories`: the names; `values`: one number per category, or one such list per series
        (grouped bars, named by `series_names` in the legend). `colors`: one per series, or with a
        single series one per bar. `horizontal`: categories down the y axis. Replaces what was
        shown and returns to the home view."""
        cats = [str(c) for c in categories]
        rows = list(values) if values is not None else []
        if rows and not hasattr(rows[0], "__len__"):
            rows = [rows]
        series = [_num.floats(r)[:len(cats)] for r in rows]
        series = [r + [float("nan")] * (len(cats) - len(r)) for r in series]
        self._cats = cats
        self._values = series
        self._names = [str(s) for s in (series_names or [])][:len(series)]
        self._names += [""] * (len(series) - len(self._names))
        self._colors = list(colors) if colors is not None else None
        self._horizontal = bool(horizontal)
        self._y_down = self._horizontal
        self._zoom_axes = "y" if self._horizontal else "x"
        finite = [v for r in series for v in r if math.isfinite(v)]
        lo, hi = min([0.0] + finite), max([0.0] + finite)
        if hi == lo:
            hi = lo + 1.0
        pad = (hi - lo) * 0.05
        self._vrange = (lo - (pad if lo < 0 else 0.0), hi + (pad if hi > 0 else 0.0))
        self._view = None
        self._message = None
        self._changed()

    # ----------------------------------------------------------------------------------- hooks

    def _has_data(self) -> bool:
        return bool(self._cats) and bool(self._values)

    def _clear_data(self) -> None:
        self._cats, self._values, self._names, self._boxes = [], [], [], []

    def _home_view(self):
        n = len(self._cats)
        lo, hi = self._vrange
        if self._horizontal:
            return lo, hi, -0.5, n - 0.5
        return -0.5, n - 0.5, lo, hi

    def _clamp_view(self, view):
        xlo, xhi, ylo, yhi = view
        lo, hi = self._vrange
        if self._horizontal:
            a, b = clamp_span(ylo, yhi, len(self._cats))
            return lo, hi, a, b
        a, b = clamp_span(xlo, xhi, len(self._cats))
        return a, b, lo, hi

    def _axis(self, which: str) -> Optional[dict]:
        if (which == "y") == self._horizontal:
            return {"kind": "category", "names": self._cats}
        return {"kind": "numeric"}

    def _series_color(self, si: int) -> str:
        if self._colors is not None and len(self._values) > 1 and si < len(self._colors):
            return self._colors[si]
        return self.style.series_color(si)

    def _legend_entries(self) -> List[LegendEntry]:
        if len(self._values) < 2 and not any(self._names):
            return []
        return [LegendEntry(nm or "series %d" % (i + 1), self._series_color(i), "box")
                for i, nm in enumerate(self._names)]

    def _mark_spacing(self, tr):
        """A group of bars takes 0.8 of its slot, so neighbours keep a gap; under 3 pixels a slot
        the bars fill it and read as one outline."""
        slot = abs(tr.sy if self._horizontal else tr.sx)
        group = max(1.0, slot * 0.8) if slot >= 3 else slot
        return slot, slot - group

    def _draw_marks(self, plan) -> None:
        st, tr = self.style, plan.tr
        n, m = len(self._cats), len(self._values)
        along_lo, along_hi = (tr.ylo, tr.yhi) if self._horizontal else (tr.xlo, tr.xhi)
        first = max(0, int(math.ceil(min(along_lo, along_hi) - 0.5)))
        last = min(n - 1, int(math.floor(max(along_lo, along_hi) + 0.5)))
        slot = abs(tr.sy if self._horizontal else tr.sx)
        group = max(1.0, slot * 0.8) if slot >= 3 else slot
        bar = group / m
        zero = tr.px(0.0) if self._horizontal else tr.py(0.0)
        call, path = self.tk.call, self._w
        per_bar = self._colors if (self._colors is not None and m == 1) else None
        boxes = []
        for si, vals in enumerate(self._values):
            color = self._series_color(si)
            for i in range(first, last + 1):
                v = vals[i]
                if not math.isfinite(v):
                    continue
                c = per_bar[i] if per_bar is not None and i < len(per_bar) else color
                if self._horizontal:
                    a = tr.py(float(i)) - group / 2.0 + si * bar
                    x0, x1 = sorted((zero, tr.px(v)))
                    box = (x0, a, max(x1, x0 + 1.0), a + max(1.0, bar))
                else:
                    a = tr.px(float(i)) - group / 2.0 + si * bar
                    y0, y1 = sorted((zero, tr.py(v)))
                    box = (a, y0, a + max(1.0, bar), max(y1, y0 + 1.0))
                call(path, "create", "rectangle", box[0], box[1], box[2], box[3], "-fill", c, "-outline", "",
                     "-width", 0, "-tags", "marks")
                boxes.append((box, i, si))
        self._boxes = boxes
        lo, hi = self._vrange
        if lo < 0 < hi:                 # the zero line, where bars go both ways
            width = max(1.0, round(self._pt(st.axis_line_pt)))
            if self._horizontal:
                self.create_line(zero, tr.y0, zero, tr.y1, fill=st.axis, width=width, tags="reference")
            else:
                self.create_line(tr.x0, zero, tr.x1, zero, fill=st.axis, width=width, tags="reference")

    def _hit(self, x: float, y: float):
        """(category index, series index) of the bar whose slot holds the pixel."""
        plan = self._drawn
        if plan is None or plan.tr is None or not self._cats:
            return None
        tr = plan.tr
        pos = tr.dy(y) if self._horizontal else tr.dx(x)
        i = int(math.floor(pos + 0.5))
        if not 0 <= i < len(self._cats):
            return None
        m = len(self._values)
        slot = abs(tr.sy if self._horizontal else tr.sx)
        group = max(1.0, slot * 0.8) if slot >= 3 else slot
        centre = tr.py(float(i)) if self._horizontal else tr.px(float(i))
        off = ((y if self._horizontal else x) - (centre - group / 2.0)) / (group / m)
        return (i, min(m - 1, max(0, int(off))))

    def point(self, payload) -> dict:
        """What a payload stands for: {"category", "series", "value", "index"}."""
        i, si = payload
        return {"category": self._cats[i], "series": self._names[si], "value": self._values[si][i], "index": i}

    def _tip_text(self, payload) -> str:
        p = self.point(payload)
        lines = [p["category"]]
        if p["series"]:
            lines.append(p["series"])
        value = self._x_title if self._horizontal else self._y_title
        lines.append("%s: %s" % (value or "value", fmt_value(p["value"])))
        return "\n".join(lines)
