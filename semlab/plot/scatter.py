"""`ScatterChart`: points with groups and a legend, the fit line, the identity line, an annotation,
and a raster path above 4,000 visible points."""
from typing import Optional, Sequence

import numpy as np

from .core import ACCENT, BG, HILITE, Chart, PointLayer, fmt_value, natural_key, pad_range
from .palette import categorical, colors_to_rgb, hex_to_rgb
from .ticks import all_whole


def group_codes(groups) -> tuple:
    """(names in natural order, code per item) for a sequence of group labels."""
    g = np.asarray([str(v) for v in groups]) if not isinstance(groups, np.ndarray) else groups.astype(str)
    if g.size == 0:
        return [], np.zeros(0, dtype=np.int64)
    uniq, inv = np.unique(g, return_inverse=True)
    names = list(uniq.tolist())
    order = sorted(range(len(names)), key=lambda i: natural_key(names[i]))
    rank = np.empty(len(names), dtype=np.int64)
    rank[np.asarray(order, dtype=np.int64)] = np.arange(len(names))
    return [names[i] for i in order], rank[inv]


def least_squares(x, y):
    """(slope, intercept, r2) of y on x, or None with fewer than 2 points or no spread in x."""
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    if len(x) < 2:
        return None
    mx, my = x.mean(), y.mean()
    sxx = float(((x - mx) ** 2).sum())
    if sxx <= 0:
        return None
    sxy = float(((x - mx) * (y - my)).sum())
    b = sxy / sxx
    a = my - b * mx
    syy = float(((y - my) ** 2).sum())
    r2 = (sxy * sxy) / (sxx * syy) if syy > 0 else float("nan")
    return b, a, r2


class ScatterChart(Chart):
    MAX_LEGEND = 12

    def __init__(self, master, width: int = 480, height: int = 320, **kw) -> None:
        self._pts = PointLayer()
        self._explicit_colors = False
        self._n = 0
        self._labels = None
        self._group_names = []
        self._group_code = None
        self._legend = []
        self._fit = None
        self._identity = False
        self._annotation = None
        self._selected = np.zeros(0, dtype=np.int64)
        self._xs = np.zeros(0)
        self._ys = np.zeros(0)
        self._x_whole = None     # the distinct x when every x is a whole number
        self._y_whole = False
        Chart.__init__(self, master, width, height, **kw)

    # ------------------------------------------------------------------------------- public API

    def set_data(self, x, y, color: Optional[Sequence[str]] = None,
                 groups: Optional[Sequence[str]] = None, labels: Optional[Sequence[str]] = None,
                 fit: bool = False, identity: bool = False,
                 annotation: Optional[str] = None) -> None:
        xs = np.asarray(x, dtype=float).ravel()
        ys = np.asarray(y, dtype=float).ravel()
        n = min(len(xs), len(ys))
        xs, ys = xs[:n], ys[:n]
        ok = np.isfinite(xs) & np.isfinite(ys)
        idx = np.nonzero(ok)[0]
        self._n = n
        self._xs, self._ys = xs, ys
        self._labels = list(labels) if labels is not None else None
        self._legend = []
        self._group_names = []
        self._group_code = None
        self._explicit_colors = False
        if color is not None and len(color) >= n:
            rgb = colors_to_rgb(list(color)[:n] if not isinstance(color, np.ndarray) else color[:n])[idx]
            self._explicit_colors = True   # they may encode a value: no density shading
        elif groups is not None and len(groups) >= n:
            names, code = group_codes(list(groups)[:n] if not isinstance(groups, np.ndarray) else groups[:n])
            self._group_names, self._group_code = names, code
            cols = categorical(len(names))
            table = np.array([hex_to_rgb(c) for c in cols], dtype=np.uint8).reshape(-1, 3)
            rgb = table[code[idx]] if len(idx) else np.zeros((0, 3), np.uint8)
            present = set(code[idx].tolist())
            self._legend = [(names[i], cols[i]) for i in range(len(names)) if i in present]
        else:
            rgb = np.tile(np.array(hex_to_rgb(ACCENT), dtype=np.uint8), (len(idx), 1))
        self._pts.set(xs[idx], ys[idx], rgb, idx)
        self._x_whole = np.unique(xs[idx]) if all_whole(xs[idx]) else None
        self._y_whole = all_whole(ys[idx])
        self._fit = least_squares(xs[idx], ys[idx]) if fit else None
        self._identity = bool(identity)
        self._annotation = annotation
        self._selected = np.zeros(0, dtype=np.int64)
        self._view = None
        self._state = "data"
        self.redraw()

    def set_selected(self, indices: Sequence[int]) -> None:
        a = np.asarray(list(indices) if not isinstance(indices, np.ndarray) else indices, dtype=np.int64)
        self._selected = a.ravel()
        self._paint_overlay()

    # ------------------------------------------------------------------------------------ hooks

    def _has_data(self):
        return len(self._pts) > 0

    def _clear_data(self):
        self._pts.set(np.zeros(0), np.zeros(0), np.zeros((0, 3), np.uint8), np.zeros(0, np.int64))
        self._legend = []
        self._fit = None
        self._annotation = None
        self._selected = np.zeros(0, dtype=np.int64)
        self._x_whole = None
        self._y_whole = False

    def _home_view(self):
        b = self._pts.bounds()
        if b is None:
            return 0.0, 1.0, 0.0, 1.0
        xlo, xhi, ylo, yhi = b
        if self._identity:
            lo, hi = pad_range(min(xlo, ylo), max(xhi, yhi))
            return lo, hi, lo, hi
        xlo, xhi = pad_range(xlo, xhi)
        ylo, yhi = pad_range(ylo, yhi)
        return xlo, xhi, ylo, yhi

    def _ticks_x(self, p, tr):
        if self._x_whole is not None:
            return self._whole_ticks(p, tr.xlo, tr.xhi, tr.x1 - tr.x0, True, self._x_whole)
        return Chart._ticks_x(self, p, tr)

    def _ticks_y(self, p, tr):
        if self._y_whole:
            return self._whole_ticks(p, tr.ylo, tr.yhi, tr.y1 - tr.y0, False)
        return Chart._ticks_y(self, p, tr)

    def _square_plot(self):
        # the parity plot: equal ranges on a square, so y = x is the diagonal at 45 degrees
        return self._identity

    def _legend_shown(self, p, w):
        return bool(self._legend) and w >= 360 * p.k

    def _margins_extra(self, p, w, h):
        if not self._legend_shown(p, w):
            return 0, 0, 0, 0
        entries = self._legend[:self.MAX_LEGEND]
        return 0, 0, self._legend_width(p, entries, max_w=min(200, w * 0.3 / p.k)) + 12 * p.k, 0

    def _draw_plot(self, p, tr):
        r = 3.5 if len(self._pts) <= 400 else (3.0 if len(self._pts) <= 1500 else 2.5)
        self._pts.draw(p, tr, r=r, outline=BG, raster_r=1.6 if len(self._pts) > 50000 else 2.0,
                       shade=not self._explicit_colors)
        if self._identity:
            # after the points: an opaque raster would hide it otherwise
            lo = max(tr.xlo, tr.ylo)
            hi = min(tr.xhi, tr.yhi)
            if hi > lo:
                p.line([tr.px(lo), tr.py(lo), tr.px(hi), tr.py(hi)], "#8a8a8a", 1.2, dash=True)
        if self._fit is not None:
            b, a, _ = self._fit
            xa, xb = tr.xlo, tr.xhi
            p.line([tr.px(xa), tr.py(a + b * xa), tr.px(xb), tr.py(a + b * xb)], "#333333", 1.6)

    def _draw_decor(self, p, tr, w, h):
        if self._annotation:
            self._draw_annotation(p, tr, self._annotation)
        if self._legend_shown(p, w):
            # as many rows as fit the height beside the plot, then "+N more"
            fit = self._legend_fit(p, h - tr.y0 - 6 * p.k, len(self._legend), self.MAX_LEGEND)
            entries = self._legend[:fit]
            width = self._legend_width(p, self._legend[:self.MAX_LEGEND], max_w=min(200, w * 0.3 / p.k))
            self._draw_legend(p, tr.x1 + 14 * p.k, tr.y0, entries, width, len(entries),
                              extra=max(0, len(self._legend) - len(entries)))

    def _draw_overlay(self, p, tr):
        sel = self._selected
        if not len(sel):
            return
        drawn = 0
        for i in sel.tolist():
            d = self._pts.data_of(int(i))
            if d is None:
                continue
            X, Y = tr.px(d[0]), tr.py(d[1])
            if not tr.inside(X, Y):
                continue
            p.oval(X, Y, 6 * p.k, fill="", outline=HILITE, width=2)
            drawn += 1
            if drawn >= 2000:
                break

    def _hit(self, x, y):
        return self._pts.hit(x, y)

    def _mark_xy(self, payload):
        d = self._pts.data_of(int(payload))
        if d is None or self._tr is None:
            return None
        return self._tr.px(d[0]), self._tr.py(d[1])

    def _tip_text(self, i):
        lines = []
        if self._labels is not None and i < len(self._labels):
            lines.append(str(self._labels[i]))
        if self._group_code is not None and self._group_names:
            lines.append(self._group_names[int(self._group_code[i])])
        x = self._xlabel or "x"
        y = self._ylabel or "y"
        lines.append("%s: %s" % (x, fmt_value(self._xs[i])))
        lines.append("%s: %s" % (y, fmt_value(self._ys[i])))
        return "\n".join(lines)

    def _on_pick(self, payload):
        self._selected = np.asarray([int(payload)], dtype=np.int64)
