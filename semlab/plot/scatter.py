"""`ScatterChart`: points with groups and a legend, a marker shape per point (filled circle, hollow
diamond, hollow ring), the fit line and the identity line with their legend entries, an annotation
(a caption line under the plot), and a raster path above 1,000 visible points."""
from typing import Dict, Optional, Sequence, Union

import numpy as np

from .core import (ACCENT, BG, HILITE, KIND_RESULT, MARKERS, Chart, PointLayer, drawing, fmt_value,
                   natural_key, pad_range)
from .palette import categorical, colors_to_rgb, hex_to_rgb
from .ticks import all_whole

FIT_COLOR = "#333333"        # the least-squares line
IDENTITY_COLOR = "#8a8a8a"   # the y = x line (dashed)
KEY_COLOR = "#4d4d4d"        # the sample of a shape in the legend (the points take their group's colour)


def marker_codes(marker, n: int):
    """None (every point a filled circle) or a uint8 code per point (MARKERS) for `marker`: None, one
    shape name, or one name per point. An unknown name is a ValueError."""
    if marker is None:
        return None
    if isinstance(marker, str):
        if marker not in MARKERS:
            raise ValueError("unknown marker %r (one of %s)" % (marker, ", ".join(MARKERS)))
        return np.full(n, MARKERS.index(marker), dtype=np.uint8)
    arr = np.asarray(marker if isinstance(marker, np.ndarray) else list(marker)).astype(str).ravel()
    if len(arr) < n:
        raise ValueError("marker has %d shapes for %d points" % (len(arr), n))
    uniq, inv = np.unique(arr[:n], return_inverse=True)     # 60,000 names: a few ms, not a loop
    bad = [u for u in uniq.tolist() if u not in MARKERS]
    if bad:
        raise ValueError("unknown marker %r (one of %s)" % (bad[0], ", ".join(MARKERS)))
    table = np.array([MARKERS.index(u) for u in uniq.tolist()], dtype=np.uint8)
    return table[inv].astype(np.uint8) if n else np.zeros(0, dtype=np.uint8)


def fit_mask(fit, n: int):
    """The points the fit line is fitted on: None (no fit), every point for True, or the booleans
    given per point."""
    if fit is None or fit is False:
        return None
    if fit is True or isinstance(fit, (int, np.bool_)):
        return np.ones(n, dtype=bool) if fit else None
    m = np.asarray(list(fit) if not isinstance(fit, np.ndarray) else fit, dtype=bool).ravel()
    if len(m) < n:
        raise ValueError("fit has %d flags for %d points" % (len(m), n))
    return m[:n]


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
        self._codes = None       # the marker code per point (None: every point a circle)
        self._y_names = {}       # {marker code: the hover's name of the y value}
        self._selected = np.zeros(0, dtype=np.int64)
        self._xs = np.zeros(0)
        self._ys = np.zeros(0)
        self._x_whole = None     # the distinct x when every x is a whole number
        self._y_whole = False
        Chart.__init__(self, master, width, height, **kw)

    # ------------------------------------------------------------------------------- public API

    def set_data(self, x, y, color: Optional[Sequence[str]] = None,
                 groups: Optional[Sequence[str]] = None, labels: Optional[Sequence[str]] = None,
                 fit: Union[bool, Sequence[bool]] = False, identity: bool = False,
                 annotation: Optional[str] = None,
                 marker: Union[None, str, Sequence[str]] = None,
                 marker_names: Optional[Dict[str, str]] = None,
                 fit_label: Optional[str] = None, identity_label: Optional[str] = None,
                 y_names: Optional[Dict[str, str]] = None) -> None:
        """`marker`: the shape of every point (one of MARKERS: "circle" filled, "diamond" and
        "ring" hollow in the point's colour), or one per point; `marker_names` {shape: legend name}
        gives each named shape that is drawn a legend entry with that shape as its sample. `fit`:
        True fits the line on every point, a sequence of booleans on those points only.
        `fit_label` / `identity_label`: the legend entries of the fit and the y = x lines (a line
        sample, outside the plot like every legend entry); None: the line has no entry. Entries:
        the lines, the shapes, then the groups (so "+N more" never takes the key).
        `y_names` {shape: name}: the hover names the y value of a point of that shape so
        ("predicted: 23.1") in place of the y axis title; a shape without a name keeps the title.
        An unknown shape is a ValueError."""
        bad = [s for s in (y_names or {}) if s not in MARKERS]
        if bad:
            raise ValueError("unknown marker %r in y_names (one of %s)" % (bad[0], ", ".join(MARKERS)))
        xs = np.asarray(x, dtype=float).ravel()
        ys = np.asarray(y, dtype=float).ravel()
        n = min(len(xs), len(ys))
        xs, ys = xs[:n], ys[:n]
        ok = np.isfinite(xs) & np.isfinite(ys)
        idx = np.nonzero(ok)[0]
        codes = marker_codes(marker, n)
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
        self._pts.set(xs[idx], ys[idx], rgb, idx, shape=codes[idx] if codes is not None else None)
        self._x_whole = np.unique(xs[idx]) if all_whole(xs[idx]) else None
        self._y_whole = all_whole(ys[idx])
        on = fit_mask(fit, n)
        self._fit = least_squares(xs[on & ok], ys[on & ok]) if on is not None else None
        self._identity = bool(identity)
        key = []
        if self._fit is not None and fit_label:
            key.append((str(fit_label), FIT_COLOR, False, "line"))
        if self._identity and identity_label:
            key.append((str(identity_label), IDENTITY_COLOR, True, "line"))
        if marker_names:
            drawn = set(codes[idx].tolist()) if codes is not None else ({0} if len(idx) else set())
            for c, shape in enumerate(MARKERS):
                if c in drawn and marker_names.get(shape):
                    key.append((str(marker_names[shape]), KEY_COLOR, False, shape))
        self._legend = key + self._legend
        self._annotation = annotation
        self._codes = codes
        self._y_names = {MARKERS.index(s): str(v) for s, v in (y_names or {}).items() if v}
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
        """The legend stands right of the plot (else under it, or given way: `_legend_plan`)."""
        plan = self._legend_plan(p, w)
        return plan is not None and plan["place"] == "right"

    # the legend (right of the plot, or under it on a narrow canvas) and the annotation (a caption
    # line under the plot) are drawn by the base outside the plot (W5-plot-outside, D-47)
    def _legend_all(self):
        return self._legend

    def _caption_text(self):
        return self._annotation or ""

    def _draw_plot(self, p, tr):
        r = 3.5 if len(self._pts) <= 400 else (3.0 if len(self._pts) <= 1500 else 2.5)
        self._pts.draw(p, tr, r=r, outline=BG, raster_r=1.6 if len(self._pts) > 50000 else 2.0,
                       shade=not self._explicit_colors)
        with drawing(p, KIND_RESULT):
            if self._identity:
                # after the points: an opaque raster would hide it otherwise
                lo = max(tr.xlo, tr.ylo)
                hi = min(tr.xhi, tr.yhi)
                if hi > lo:
                    p.line([tr.px(lo), tr.py(lo), tr.px(hi), tr.py(hi)], IDENTITY_COLOR, 1.2, dash=True)
            if self._fit is not None:
                b, a, _ = self._fit
                xa, xb = tr.xlo, tr.xhi
                p.line([tr.px(xa), tr.py(a + b * xa), tr.px(xb), tr.py(a + b * xb)], FIT_COLOR, 1.6)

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
        if self._y_names:
            code = int(self._codes[i]) if self._codes is not None else 0      # no marker: a circle
            y = self._y_names.get(code, y)
        lines.append("%s: %s" % (x, fmt_value(self._xs[i])))
        lines.append("%s: %s" % (y, fmt_value(self._ys[i])))
        return "\n".join(lines)

    def _on_pick(self, payload):
        self._selected = np.asarray([int(payload)], dtype=np.int64)
