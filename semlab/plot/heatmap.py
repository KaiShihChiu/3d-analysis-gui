"""`HeatMap`: a matrix of values as coloured cells with a colour bar (decision D-14: validation folds
down, features across, coloured by the coefficient). `NaN` is a white cell with a thin grey outline,
never a colour of the scale. Rows scroll by drag or wheel when there are more than fit; columns
always fit, their labels slanted (45 or 90 degrees) and thinned when they would overlap. More than
`RASTER_ABOVE` visible cells are drawn as one opaque raster."""
import math
from typing import Optional, Sequence, Tuple

import numpy as np
from PIL import Image

from .core import (AXIS, BG, HILITE, KIND_COLORBAR, KIND_VALUE, LABEL_PX, MUTED, RASTER_ABOVE, SMALL_PX, TEXT,
                   TICK_PX, TITLE_PX, _control_held, drawing, fmt_value, one_value, truncate_text,
                   truncate_words)
from ._category import CategoryChart
from .palette import diverging_rgb, sequential_rgb
from .wafermap import scale_limits

NAN_OUTLINE = "#a6a6a6"         # cells of 16 pixels and more
NAN_OUTLINE_SMALL = "#d2d2d2"   # smaller cells: a darker outline on every blank cell reads as a grid
COL_MAX = 110.0          # pixels per column above which the matrix stops growing
ROW_READ = 18.0          # pixels per row while every row label can be read
ROW_DENSE = 3.0          # pixels per row of the overview of many rows
DENSE_ROWS = 120         # above this many rows the map is an overview (labels thinned, hover names)
SMALL_CELL = 4.0         # cells narrower or lower than this are always drawn as a raster
HEAT_VECTOR_MAX = 1500   # visible cells drawn as canvas rectangles; more are one raster. Under
                         # RASTER_ABOVE on purpose: 4,000 rectangles of a 600-row overview took
                         # 100-130 ms on a loaded machine (W2g), the raster 20 ms.
LABEL_CAP = 150.0        # the longest column label in pixels; longer names end in an ellipsis
_STRIDES = (1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000)
_SIN45 = math.sqrt(0.5)


def column_label_plan(spacing: float, label_w: float, text_h: float, k: float = 1.0) -> Tuple[int, int]:
    """(angle, stride) of the column labels: flat when the widest fits its column, slanted at 45
    degrees while a slanted line of text fits, upright (90) below that, and every `stride`-th label
    (a round stride) when even upright labels would overlap. `k`: the size factor of the gaps."""
    if spacing <= 0:
        return 90, 1
    if label_w + 6 * k <= spacing:
        return 0, 1
    if spacing >= text_h / _SIN45 + k:
        return 45, 1
    k_raw = max(1, int(math.ceil((text_h + 2 * k) / spacing)))
    k = next((s for s in _STRIDES if s >= k_raw), k_raw)
    return 90, k


def column_label_extent(angle: int, label_w: float, text_h: float) -> Tuple[float, float]:
    """(down, left) pixels a column label takes below the plot and left of its column centre."""
    if angle == 0:
        return text_h, label_w / 2
    if angle == 45:
        return (label_w + text_h) * _SIN45, label_w * _SIN45 + text_h * 0.35
    return label_w, text_h / 2


def thinned(n: int, stride: int):
    """Indices 0, k, 2k... of n positions plus the last one, which replaces the one before when they
    would be closer than a stride."""
    if n <= 0:
        return []
    idx = list(range(0, n, max(1, stride)))
    if idx[-1] != n - 1:
        if len(idx) > 1 and (n - 1 - idx[-1]) < stride:
            idx[-1] = n - 1
        else:
            idx.append(n - 1)
    return idx


def truncate_middle(p, s: str, max_w: float, size: int = TICK_PX) -> str:
    """`s` cut in the middle ("IMG_Topogr...homogeneity") so that it fits `max_w` pixels: feature
    names share their beginnings and differ at the end, so both ends are kept (a third of the kept
    characters from the start, two thirds from the end)."""
    if max_w <= 0:
        return ""
    if p.text_width(s, size) <= max_w:
        return s
    lo, hi = 0, len(s) - 1
    best = ""
    while lo <= hi:                       # binary search on the number of kept characters
        keep = (lo + hi) // 2
        head = keep // 3
        cand = s[:head] + "..." + s[len(s) - (keep - head):] if keep > 0 else "..."
        if p.text_width(cand, size) <= max_w:
            best, lo = cand, keep + 1
        else:
            hi = keep - 1
    return best


def _packed(rgb: np.ndarray) -> np.ndarray:
    rgb = rgb.astype(np.int64)
    return (rgb[..., 0] << 16) | (rgb[..., 1] << 8) | rgb[..., 2]


class HeatMap(CategoryChart):
    SLOT_MIN = ROW_READ  # pixels per row below which the rows scroll (ROW_DENSE above DENSE_ROWS)
    SLOT_MAX = 44.0      # pixels per row above which the rows stop growing

    def __init__(self, master, width: int = 480, height: int = 320, **kw) -> None:
        self._V = np.zeros((0, 0))
        self._rows = []
        self._cols = []
        self._rgb = np.zeros((0, 0, 3), np.uint8)
        self._hex = np.zeros((0, 0), np.int64)
        self._nan = np.zeros((0, 0), bool)
        self._diverging = True
        self._lim = (None, None)
        self._unit = ""
        self._fmt = "{:.3g}"
        self._selected = None
        self._colplan = (0, 1, LABEL_CAP)
        self._scrolls = False
        self.rastered = False
        CategoryChart.__init__(self, master, width, height, **kw)
        self._cat_horizontal = False   # rows along y, row 0 at the top
        self._y_down = True
        self._pan_axes = "y"

    # ------------------------------------------------------------------------------- public API

    def set_data(self, values, row_labels: Sequence[str], col_labels: Sequence[str],
                 diverging_scale: bool = True, vmin: Optional[float] = None,
                 vmax: Optional[float] = None, unit: str = "", value_format: str = "{:.3g}") -> None:
        rows = [str(s) for s in row_labels]
        cols = [str(s) for s in col_labels]
        V = np.asarray(values, dtype=float)
        if V.ndim == 1 and rows and V.size == len(rows) * len(cols):
            V = V.reshape(len(rows), len(cols))
        if V.ndim != 2:
            V = np.zeros((0, 0))
        nr, nc = min(V.shape[0], len(rows)), min(V.shape[1], len(cols))
        if nr == 0 or nc == 0:
            nr = nc = 0
        self._V = V[:nr, :nc].copy()
        self._rows, self._cols = rows[:nr], cols[:nc]
        self._diverging = bool(diverging_scale)
        self._lim = scale_limits(self._V, self._diverging, vmin, vmax)
        self._one_value = one_value(self._V, vmin, vmax)
        lo, hi = self._lim
        flat = self._V.ravel()
        if lo is None:
            rgb = np.full((flat.size, 3), 255, np.uint8)
        elif self._diverging:
            rgb = diverging_rgb(flat, 0.0, hi)
        else:
            rgb = sequential_rgb(flat, lo, hi)
        self._nan = ~np.isfinite(self._V)
        rgb = rgb.reshape(nr, nc, 3)
        rgb[self._nan] = 255          # white: no value (the fold did not select the feature)
        self._rgb = rgb
        self._hex = _packed(rgb)
        self._unit = unit or ""
        self._fmt = value_format or "{:.3g}"
        self._n_cat = nr
        self.SLOT_MIN = ROW_DENSE if nr > DENSE_ROWS else ROW_READ
        if self._selected is not None and not (self._selected[0] < nr and self._selected[1] < nc):
            self._selected = None
        self._view = None
        self._state = "data"
        self.redraw()

    def set_selected(self, cell: Optional[Tuple[int, int]]) -> None:
        self._selected = None if cell is None else (int(cell[0]), int(cell[1]))
        if self._selected is not None and self._tr is not None and 0 <= self._selected[0] < self._n_cat:
            before = self._tr.view
            self._scroll_into_view(self._selected[0])
            if self._view is not None and self._view != before:
                self.redraw()
                return
        self._paint_overlay()

    # ------------------------------------------------------------------------------------ hooks

    def _has_data(self):
        return self._V.size > 0

    def _clear_data(self):
        self._V = np.zeros((0, 0))
        self._rows, self._cols, self._n_cat, self._selected = [], [], 0, None

    def _format(self, v):
        if not math.isfinite(v):
            return ""
        try:
            s = self._fmt.format(v)
        except (ValueError, IndexError, KeyError):
            s = fmt_value(v)
        if s.startswith("-") and s[1:].replace("0", "").replace(".", "").strip() == "":
            s = s[1:]
        return s

    def _value_range(self, rect):
        return -0.5, len(self._cols) - 0.5     # the x axis: every column, always

    def _grid_x(self):
        return False

    _grid_y = _grid_x

    def _ticks_x(self, p, tr):
        return []

    def _ticks_y(self, p, tr):
        return self._category_ticks(p, tr, self._rows, horizontal=False)

    def _legend_w(self, p):
        lo, hi = self._lim
        cbw = self._colorbar_width(p, lo, hi, self._unit)
        if self._nan.any():
            cbw = max(cbw, int((14 + 6 + 8) * p.k + p.text_width("none", SMALL_PX)))
        return cbw

    def _margins_extra(self, p, w, h):
        k = p.k
        nc, nr = len(self._cols), len(self._rows)
        th = p.text_height(TICK_PX)
        cap = min(LABEL_CAP * k, max(48.0 * k, 0.3 * h))
        longest = max(self._cols, key=len) if self._cols else ""
        lw = min(p.text_width(longest, TICK_PX), cap)
        row_long = max(self._rows, key=len) if self._rows else ""
        rlw = min(p.text_width(row_long, TICK_PX), w * 0.4)
        ylab = p.text_height(LABEL_PX) + 4 * k if self._ylabel else 0
        left = 10 * k + ylab + rlw + 8 * k
        right = (16 + 22) * k + self._legend_w(p)
        spacing = min(COL_MAX * k, max(1.0, w - left - right) / max(1, nc))
        angle, stride = column_label_plan(spacing, lw, th, k)
        self._colplan = (angle, stride, cap)
        down, overhang = column_label_extent(angle, lw, th)
        bottom = max(0.0, down - th) + 2 * k
        extra_left = max(0.0, overhang - spacing / 2 - (left - 4 * k))
        top_est = 12 * k + ((TITLE_PX + 14) * k if self._title_text else 0)
        avail = h - top_est - (6 * k + down + 6 * k + (p.text_height(LABEL_PX) + 4 * k if self._xlabel else 0))
        self._scrolls = nr * self.SLOT_MIN * k > avail
        top = (16 if self._scrolls else 4) * k
        return extra_left, top, 22 * k + self._legend_w(p), bottom

    def _layout_rect(self, p, w, h, view):
        x0, y0, x1, y1 = CategoryChart._layout_rect(self, p, w, h, view)
        nc, nr = len(self._cols), len(self._rows)
        k = p.k
        x1 = min(x1, x0 + nc * COL_MAX * k)
        if nr * self.SLOT_MIN * k <= (y1 - y0):
            y1 = min(y1, y0 + nr * self.SLOT_MAX * k)
        return x0, y0, x1, y1

    def _cell_box(self, tr, r, c):
        return tr.px(c - 0.5), tr.py(r - 0.5), tr.px(c + 0.5), tr.py(r + 0.5)

    def _draw_plot(self, p, tr):
        first, last = self._first_visible(tr)
        nc = len(self._cols)
        if last < first or nc == 0:
            return
        cw, ch = abs(tr.sx), abs(tr.sy)
        n_vis = (last - first + 1) * nc
        self.rastered = n_vis > HEAT_VECTOR_MAX or min(cw, ch) < SMALL_CELL
        if self.rastered:
            self._draw_raster(p, tr, first, last)
        else:
            k = p.k
            g = k if (cw >= 6 * k and ch >= 6 * k) else 0.0
            outline = NAN_OUTLINE if min(cw, ch) >= 16 * k else NAN_OUTLINE_SMALL
            boxes, fills, nan_boxes = [], [], []
            hexes = self._hex[first:last + 1]
            nan = self._nan[first:last + 1]
            X0 = [tr.px(c - 0.5) for c in range(nc)]
            X1 = [tr.px(c + 0.5) for c in range(nc)]
            for r in range(first, last + 1):
                ya, yb = tr.py(r - 0.5), tr.py(r + 0.5)
                row_hex = hexes[r - first].tolist()
                row_nan = nan[r - first].tolist()
                for c in range(nc):
                    if row_nan[c]:
                        nan_boxes.append((X0[c] + g + 0.5, ya + g + 0.5, X1[c] - g - 0.5, yb - g - 0.5))
                    else:
                        boxes.append((X0[c], ya, X1[c] - g, yb - g))
                        fills.append("#%06x" % row_hex[c])
            p.rects(boxes, fills)
            if nan_boxes:
                p.rects(nan_boxes, [BG] * len(nan_boxes), outline=outline, width=1.0)
        # values printed in the cells when they are large enough
        if n_vis <= 400:
            th = p.text_height(TICK_PX)
            if ch >= th + 2 * p.k:
                texts = [[self._format(v) for v in self._V[r].tolist()] for r in range(first, last + 1)]
                widest = max([p.text_width(t, TICK_PX) for row in texts for t in row if t] or [0])
                if widest and cw >= widest + 8 * p.k:
                    self._draw_values(p, tr, first, last, texts)

    def _draw_values(self, p, tr, first, last, texts):
        """Each cell's own value on it: part of its mark (D-47, KIND_VALUE)."""
        nc = len(self._cols)
        with drawing(p, KIND_VALUE):
            for r in range(first, last + 1):
                Y = tr.py(float(r))
                for c in range(nc):
                    t = texts[r - first][c]
                    if not t:
                        continue
                    rgb = self._rgb[r, c]
                    lum = (0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]) / 255.0
                    p.text(tr.px(float(c)) - 0.5, Y - 0.5, t, anchor="center",
                           color="#ffffff" if lum < 0.5 else TEXT, size=TICK_PX)

    def _draw_raster(self, p, tr, first, last):
        x0, y0 = tr.x0, tr.y0
        w, h = int(round(tr.x1 - tr.x0)), int(round(tr.y1 - tr.y0))
        rgb, nan = self._rgb, self._nan
        nr, nc = rgb.shape[0], rgb.shape[1]
        edge_rgb = np.array([int(NAN_OUTLINE_SMALL[i:i + 2], 16) for i in (1, 3, 5)], np.uint8)
        bg = np.array([255, 255, 255], np.uint8)
        ew = max(1.0, p.k)      # the outline of a blank cell, in screen pixels

        def fn(scale):
            W, H = max(1, int(w * scale)), max(1, int(h * scale))
            xs = tr.dx(x0 + (np.arange(W) + 0.5) / scale) + 0.5
            ys = tr.dy(y0 + (np.arange(H) + 0.5) / scale) + 0.5
            ci, ri = np.floor(xs).astype(np.int64), np.floor(ys).astype(np.int64)
            okc = (ci >= 0) & (ci < nc)
            okr = (ri >= max(0, first)) & (ri <= min(nr - 1, last))
            cic, ric = np.clip(ci, 0, nc - 1), np.clip(ri, 0, nr - 1)
            img = rgb[ric][:, cic]
            # the thin outline of a NaN cell: pixels within 1 screen pixel of its edge
            fx, fy = (xs - ci) * abs(tr.sx), (ys - ri) * abs(tr.sy)
            ex = (fx < ew) | (fx > abs(tr.sx) - ew)
            ey = (fy < ew) | (fy > abs(tr.sy) - ew)
            edge = (ey[:, None] | ex[None, :]) & nan[ric][:, cic]
            img = img.copy()
            img[edge] = edge_rgb
            img[~(okr[:, None] & okc[None, :])] = bg
            return Image.fromarray(np.ascontiguousarray(img), "RGB")
        p.raster(x0, y0, w, h, fn)

    def _draw_axes(self, p, tr, xt, yt, w, h, full=None):    # never a square plot: `full` unused
        k = p.k
        x0, y0, x1, y1 = tr.rect
        lw_max = tr.x0 - 14 * k - (p.text_height(LABEL_PX) + 4 * k if self._ylabel else 0)
        for v, t in yt:
            p.text(x0 - 6 * k, tr.py(v), truncate_text(p, t, lw_max), anchor="e", color=MUTED, size=TICK_PX)
        angle, stride, cap = self._colplan
        nc = len(self._cols)
        for c in thinned(nc, stride):
            X = tr.px(float(c))
            p.line([X, y1, X, y1 + 3 * k], AXIS, 1)
            t = truncate_middle(p, self._cols[c], cap)
            if angle == 0:
                p.text(X, y1 + 5 * k, t, anchor="n", color=MUTED, size=TICK_PX)
            else:
                p.text(X, y1 + 5 * k, t, anchor="e", color=MUTED, size=TICK_PX, angle=angle)
        if self._xlabel:
            p.text((x0 + x1) / 2, h - 6 * k, truncate_words(p, self._xlabel, max(40 * k, x1 - x0), LABEL_PX),
                   anchor="s", color=TEXT, size=LABEL_PX)
        if self._ylabel:
            p.text(10 * k + p.text_height(LABEL_PX) / 2, (y0 + y1) / 2,
                   truncate_words(p, self._ylabel, y1 - y0, LABEL_PX), anchor="center", color=TEXT,
                   size=LABEL_PX, angle=90)

    def _draw_decor(self, p, tr, w, h):
        k = p.k
        lo, hi = self._lim
        x = tr.x1 + (22 if self._first_visible(tr) != (0, self._n_cat - 1) else 14) * k
        y1 = tr.y1
        if self._nan.any():
            y1 = max(tr.y0 + 60 * k, tr.y1 - 22 * k)
        self._draw_colorbar(p, x, tr.y0, y1, lo, hi, self._diverging, self._unit, right=w)
        if self._nan.any():
            yb = min(y1, tr.y0 + 320 * k + (p.text_height(SMALL_PX) + 4 * k if self._unit else 0)) + 8 * k
            if yb + 12 * k <= h:
                with drawing(p, KIND_COLORBAR):
                    p.rect(x, yb, x + 14 * k, yb + 12 * k, fill=BG, outline=NAN_OUTLINE)
                    p.text(x + 20 * k, yb + 6 * k, "none", anchor="w", color=MUTED, size=SMALL_PX)
        self._draw_scroll_hint(p, tr)

    def _draw_overlay(self, p, tr):
        if self._selected is None:
            return
        r, c = self._selected
        first, last = self._first_visible(tr)
        if not (first <= r <= last and 0 <= c < len(self._cols)):
            return
        k = p.k
        a, b, cc, d = self._cell_box(tr, r, c)
        p.rect(a - k, b - k, cc + k, d + k, outline=HILITE, width=2.5)
        if cc - a >= 8 * k and d - b >= 8 * k:
            p.rect(a + k, b + k, cc - k, d - k, outline="#ffffff", width=1)

    def _hit(self, x, y):
        tr = self._tr
        if tr is None or not tr.inside(x, y):
            return None
        r, c = int(math.floor(tr.dy(y) + 0.5)), int(math.floor(tr.dx(x) + 0.5))
        first, last = self._first_visible(tr)
        if first <= r <= last and 0 <= c < len(self._cols):
            return r, c
        return None

    def _draw_hover(self, p, tr, payload):
        r, c = payload
        a, b, cc, d = self._cell_box(tr, r, c)
        p.rect(a, b, cc, d, outline="#333333", width=1.5)

    def _tip_text(self, payload):
        r, c = payload
        v = float(self._V[r, c])
        unit = (" " + self._unit) if self._unit and math.isfinite(v) else ""
        val = self._format(v) if math.isfinite(v) else "none"
        return "%s, %s: %s%s" % (self._rows[r], self._cols[c], val, unit)

    def _on_pick(self, payload):
        self._selected = payload

    def _on_wheel(self, event):
        """The wheel scrolls the rows by a tenth of the window (one row at a time is too slow for
        an overview of hundreds)."""
        if not self._active() or _control_held(event):
            return
        if getattr(event, "num", None) in (4, 5):
            up = event.num == 4
        else:
            up = event.delta > 0
        xlo, xhi, ylo, yhi = self._tr.view
        step = max(1, int((yhi - ylo) // 10))
        d = -step if up else step
        self._view = self._clamp_view((xlo, xhi, ylo + d, yhi + d))
        self._request_redraw()
