"""`BoxChart`: quartiles, whiskers at 1.5 IQR, outliers and counts, one box per category."""
from typing import Optional, Sequence

import numpy as np

from .core import ACCENT, BG, HILITE, KIND_LABEL, MUTED, TICK_PX, drawing, fmt_value, pad_range
from .palette import blend
from ._category import CategoryChart


def box_stats(values) -> Optional[dict]:
    """n, mean, q1, median, q3, lo and hi (the whisker ends: the most extreme values within 1.5 IQR of
    the box), and the outliers beyond them. NaN values are dropped; None when nothing is left."""
    a = np.asarray(values, dtype=float).ravel()
    a = a[np.isfinite(a)]
    if not len(a):
        return None
    q1, med, q3 = np.percentile(a, [25, 50, 75])
    iqr = q3 - q1
    lo_lim, hi_lim = q1 - 1.5 * iqr, q3 + 1.5 * iqr
    inside = a[(a >= lo_lim) & (a <= hi_lim)]
    lo = float(inside.min()) if len(inside) else float(q1)
    hi = float(inside.max()) if len(inside) else float(q3)
    out = a[(a < lo_lim) | (a > hi_lim)]
    return {"n": int(len(a)), "mean": float(a.mean()), "q1": float(q1), "median": float(med),
            "q3": float(q3), "lo": lo, "hi": hi, "outliers": out}


class BoxChart(CategoryChart):
    SLOT_MIN = 56.0
    SLOT_MAX = 140.0
    _pan_axes = "x"

    def __init__(self, master, width: int = 480, height: int = 320, **kw) -> None:
        self._cats = []
        self._stats = []
        self._colors = None
        self._vrange = (0.0, 1.0)
        self._selected = None
        CategoryChart.__init__(self, master, width, height, **kw)

    def set_data(self, categories: Sequence[str], samples: Sequence[Sequence[float]],
                 colors: Optional[Sequence[str]] = None) -> None:
        cats = [str(c) for c in categories]
        n = min(len(cats), len(samples))
        self._cats = cats[:n]
        self._stats = [box_stats(samples[i]) for i in range(n)]
        self._colors = list(colors)[:n] if colors is not None else None
        self._n_cat = n
        lows = [s["lo"] for s in self._stats if s] + \
               [float(s["outliers"].min()) for s in self._stats if s and len(s["outliers"])]
        highs = [s["hi"] for s in self._stats if s] + \
                [float(s["outliers"].max()) for s in self._stats if s and len(s["outliers"])]
        self._vrange = pad_range(min(lows), max(highs), 0.06) if lows else (0.0, 1.0)
        self._selected = None
        self._view = None
        self._state = "data"
        self.redraw()

    # ------------------------------------------------------------------------------------ hooks

    def _has_data(self):
        return any(s is not None for s in self._stats)

    def _clear_data(self):
        self._cats, self._stats, self._n_cat, self._selected = [], [], 0, None

    def _value_range(self, rect):
        return self._vrange

    def _grid_x(self):
        return False

    def _ticks_x(self, p, tr):
        return self._category_ticks(p, tr, self._cats, horizontal=True)

    def _margins_extra(self, p, w, h):
        return 0, 14 * p.k, 0, p.text_height(TICK_PX)

    def _colors_of(self, i):
        c = self._colors[i] if self._colors is not None and i < len(self._colors) else ACCENT
        return blend(c, BG, 0.72), c

    def _half(self, tr):
        return min(0.32 * tr.sx, 34.0 * self._k)

    def _draw_plot(self, p, tr):
        first, last = self._first_visible(tr)
        half = self._half(tr)
        for i in range(first, last + 1):
            s = self._stats[i]
            if s is None:
                continue
            fill, line = self._colors_of(i)
            X = tr.px(float(i))
            p.line([X, tr.py(s["q3"]), X, tr.py(s["hi"])], line, 1.2)
            p.line([X, tr.py(s["q1"]), X, tr.py(s["lo"])], line, 1.2)
            p.line([X - half * 0.45, tr.py(s["hi"]), X + half * 0.45, tr.py(s["hi"])], line, 1.2)
            p.line([X - half * 0.45, tr.py(s["lo"]), X + half * 0.45, tr.py(s["lo"])], line, 1.2)
            y_top, y_bot = tr.py(s["q3"]), tr.py(s["q1"])
            if y_bot - y_top < 1:
                y_top, y_bot = y_top - 0.5, y_bot + 0.5
            p.rect(X - half, y_top, X + half, y_bot, fill=fill, outline=line, width=1.2)
            p.line([X - half, tr.py(s["median"]), X + half, tr.py(s["median"])], "#1a1a1a", 2.2,
                   capstyle="butt")
            out = s["outliers"]
            if len(out):
                ys = np.unique(np.round(tr.py(out)))   # one mark per pixel row is all the eye sees
                p.ovals([X] * len(ys), ys.tolist(), 2.4 * p.k, [BG] * len(ys), line, 1.0)

    def _draw_decor(self, p, tr, w, h):
        th = p.text_height(TICK_PX)
        with drawing(p, KIND_LABEL):   # "n=40" under each category's tick label, outside the plot
            for v, _ in self._ticks_x(p, tr):
                i = int(v)
                s = self._stats[i]
                p.text(tr.px(v), tr.y1 + 6 * p.k + th, "n=%d" % (s["n"] if s else 0), anchor="n",
                       color=MUTED, size=TICK_PX - 1)
        self._draw_scroll_hint(p, tr)

    def _draw_overlay(self, p, tr):
        i = self._selected
        if i is None or not (0 <= i < self._n_cat) or self._stats[i] is None:
            return
        X = tr.px(float(i))
        if not (tr.x0 <= X <= tr.x1):
            return
        half = self._half(tr) + 5 * p.k
        p.rect(X - half, tr.y0 + 2 * p.k, X + half, tr.y1 - 2 * p.k, outline=HILITE, width=1.5)

    def _hit(self, x, y):
        tr = self._tr
        if tr is None or not tr.inside(x, y):
            return None
        i = int(round(tr.dx(x)))
        if 0 <= i < self._n_cat:
            return i
        return None

    def _tip_text(self, i):
        s = self._stats[i]
        if s is None:
            return "%s\nno values" % self._cats[i]
        lines = [self._cats[i], "n = %d   mean %s" % (s["n"], fmt_value(s["mean"])),
                 "median %s" % fmt_value(s["median"]),
                 "Q1 %s   Q3 %s" % (fmt_value(s["q1"]), fmt_value(s["q3"])),
                 "whiskers %s to %s" % (fmt_value(s["lo"]), fmt_value(s["hi"]))]
        if len(s["outliers"]):
            lines.append("%d outlier%s" % (len(s["outliers"]), "" if len(s["outliers"]) == 1 else "s"))
        return "\n".join(lines)

    def _on_pick(self, i):
        self._selected = i
