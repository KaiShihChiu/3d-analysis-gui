"""`DieMap`, the position diagram: a feature's points inside one die at equal scales, the rows and
columns they fall into (faint guides named outside the frame), and the aligned TEM series: its points
ringed, with an arrow from the first to the last, and named in a band outside the frame at their
place (D-47: the plot holds the data only)."""
import math
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from .core import (AXIS, BG, HILITE, KIND_AXIS, KIND_GRID, KIND_LABEL, OUT_LABELS, POINTS_VECTOR_MAX, SMALL_PX,
                   TICK_PX, Chart, PointLayer, drawing, fmt_value, one_value, truncate_text)
from .palette import blend, hex_to_rgb, rgb_rows_to_hex, sequential_rgb

POINT = "#3c4b5c"
ROW = "#7fb0dc"
ROW_TEXT = "#2b6297"
COL = "#cf9bcf"
COL_TEXT = "#874487"
ALIGN = "#D55E00"
ALIGN_TEXT = "#8f3300"


def group_series(keys, primary, secondary) -> Dict[int, np.ndarray]:
    """{key: indices sorted by `primary` then `secondary`} for every key >= 0."""
    out = {}
    keys = np.asarray(keys)
    for k in np.unique(keys[keys >= 0]).tolist():
        idx = np.nonzero(keys == k)[0]
        order = np.lexsort((secondary[idx], primary[idx]))
        out[int(k)] = idx[order]
    return out


_STRIDES = (1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000)


def thin_labels(pos, size, gap: float = 4.0) -> List[int]:
    """Indices of the labels to show along a series whose labels sit at pixel positions `pos` (in
    series order) and are `size` pixels long along it (one number or one per label): the first, the
    last and every k-th, k the smallest round stride (1, 2, 5, 10, 20, 25, 50...) at which they do not
    overlap at the series' typical spacing; any that still overlaps its kept neighbour is dropped, the
    last replacing the one before it. The stride is anchored on the series index, so a zoom that
    spreads the points shows more labels and keeps the ones already shown."""
    n = len(pos)
    if n == 0:
        return []
    if n == 1:
        return [0]
    p = np.asarray(pos, dtype=float)
    sizes = np.broadcast_to(np.asarray(size, dtype=float), (n,))
    steps = np.abs(np.diff(p))
    step = float(np.median(steps))
    need = float(sizes.max()) + gap
    k_raw = n if step <= 1e-9 else int(math.ceil(need / step))
    k = next((s for s in _STRIDES if s >= k_raw), n)
    cand = list(range(0, n, k))
    if cand[-1] != n - 1:
        cand.append(n - 1)
    out = [cand[0]]
    for i in cand[1:]:
        room = (sizes[i] + sizes[out[-1]]) / 2 + gap
        if abs(p[i] - p[out[-1]]) >= room:
            out.append(i)
        elif i == n - 1 and len(out) > 1:
            out[-1] = i   # the last always shows; it takes the place of the one before
    return out


def typical_spacing(xs, ys, rows, cols, idx) -> float:
    """The median distance between neighbours along the rows and columns, in data units; without
    rows and columns, the side of the square each point would get in the bounding box."""
    ds = []
    for g in rows.values():
        if len(g) >= 2:
            ds.append(np.abs(np.diff(xs[g])))
    for g in cols.values():
        if len(g) >= 2:
            ds.append(np.abs(np.diff(ys[g])))
    if ds:
        d = np.concatenate(ds)
        d = d[d > 0]
        if len(d):
            return float(np.median(d))
    if len(idx) < 2:
        return 0.0
    wx = float(np.ptp(xs[idx]))
    wy = float(np.ptp(ys[idx]))
    if wx > 0 and wy > 0:
        return math.sqrt(wx * wy / len(idx))
    return max(wx, wy) / (len(idx) - 1)


def boxes_overlap(a, b, gap: float = 2.0) -> bool:
    return not (a[2] + gap <= b[0] or b[2] + gap <= a[0] or a[3] + gap <= b[1] or b[3] + gap <= a[1])


def label_sides(dx: float, dy: float) -> Tuple[Tuple[float, float], Tuple[float, float]]:
    """(label normal, arrow normal) for a series running along (dx, dy) in pixels: the labels go on
    the upper side of a row-like series and on the right of a column-like one, the arrow opposite."""
    ln = math.hypot(dx, dy)
    if ln <= 1e-9:
        return (0.0, -1.0), (0.0, 1.0)
    n = (-dy / ln, dx / ln)
    m = (-n[0], -n[1])

    def score(v):
        return -v[1] if abs(v[1]) >= abs(v[0]) else v[0]
    return (n, m) if score(n) >= score(m) else (m, n)


class DieMap(Chart):
    _equal_aspect = True
    # Up to this many visible points (every count the vector path draws) the points and the guides
    # under them are one image on the canvas (`PointLayer.draw(image_max=)`), not one oval each: a
    # tab switch then paints one image instead of 600 ovals (W3-plot-diemap-paint, E-229). 0 draws
    # canvas ovals, as before.
    POINTS_IMAGE_MAX = POINTS_VECTOR_MAX

    def __init__(self, master, width: int = 480, height: int = 320, **kw) -> None:
        self._pts = PointLayer()
        self._x = np.zeros(0)
        self._y = np.zeros(0)
        self._row = None
        self._col = None
        self._rows = {}
        self._cols = {}
        self._vals = None
        self._lim = (None, None)
        self._unit = ""
        self._fills = []
        self._al = None              # (x, y, labels, direction, matched point index per entry)
        self._al_of_point = {}
        self._picked = None
        self._spacing = 0.0
        self._lab = None
        Chart.__init__(self, master, width, height, **kw)

    # ------------------------------------------------------------------------------- public API

    def set_points(self, x, y, row: Optional[Sequence[int]] = None, col: Optional[Sequence[int]] = None,
                   values: Optional[Sequence[float]] = None, unit: str = "") -> None:
        xs = np.asarray(x, dtype=float).ravel()
        ys = np.asarray(y, dtype=float).ravel()
        n = min(len(xs), len(ys))
        xs, ys = xs[:n], ys[:n]
        ok = np.isfinite(xs) & np.isfinite(ys)
        idx = np.nonzero(ok)[0]
        self._x, self._y = xs, ys

        def ints(a):
            if a is None:
                return None
            v = np.asarray(a, dtype=float).ravel()
            if len(v) < n:
                return None
            v = v[:n].copy()
            v[~np.isfinite(v)] = -1
            out = np.round(v).astype(np.int64)
            out[~ok] = -1
            return out
        self._row = ints(row)
        self._col = ints(col)
        self._rows = group_series(self._row, xs, ys) if self._row is not None else {}
        self._cols = group_series(self._col, ys, xs) if self._col is not None else {}
        self._vals = None
        self._lim = (None, None)
        self._one_value = False
        if values is not None and len(values) >= n:
            v = np.asarray(values, dtype=float).ravel()[:n]
            self._vals = v
            f = v[ok & np.isfinite(v)]
            self._one_value = one_value(f)
            if len(f):
                self._lim = (float(f.min()), float(f.max()))
                rgb = sequential_rgb(v[idx], self._lim[0], self._lim[1])
            else:
                rgb = sequential_rgb(v[idx])
        else:
            rgb = np.tile(np.array(hex_to_rgb(POINT), np.uint8), (len(idx), 1))
        self._unit = unit or ""
        self._spacing = typical_spacing(xs, ys, self._rows, self._cols, idx)
        self._lab = None
        self._pts.set(xs[idx], ys[idx], rgb, idx)
        self._fills = {int(i): c for i, c in zip(idx.tolist(), rgb_rows_to_hex(rgb))} if len(idx) <= 20000 else {}
        self._picked = None
        if self._al is not None:
            self._match_alignment()
        self._view = None
        self._state = "data"
        self.redraw()

    def set_alignment(self, x: Sequence[float], y: Sequence[float], labels: Sequence[str],
                      direction: bool = True) -> None:
        ax = np.asarray(x, dtype=float).ravel()
        ay = np.asarray(y, dtype=float).ravel()
        n = min(len(ax), len(ay), len(labels))
        ok = np.isfinite(ax[:n]) & np.isfinite(ay[:n])
        self._al = {"x": ax[:n][ok], "y": ay[:n][ok],
                    "labels": [str(labels[i]) for i in np.nonzero(ok)[0].tolist()],
                    "direction": bool(direction), "point": []}
        self._match_alignment()
        self.redraw()

    def clear_alignment(self) -> None:
        self._al = None
        self._al_of_point = {}
        self.redraw()

    # ---------------------------------------------------------------------------------- helpers

    def _match_alignment(self):
        """Which point of `set_points` each aligned position is (the nearest one at that place)."""
        al = self._al
        al["point"] = []
        self._al_of_point = {}
        b = self._pts.bounds()
        if b is None:
            al["point"] = [None] * len(al["x"])
            return
        tol = 1e-6 * (abs(b[1] - b[0]) + abs(b[3] - b[2]) + 1.0)
        px, py = self._pts.x, self._pts.y
        for k, (a, c) in enumerate(zip(al["x"].tolist(), al["y"].tolist())):
            d2 = (px - a) ** 2 + (py - c) ** 2
            j = int(np.argmin(d2))
            if d2[j] <= tol * tol:
                orig = int(self._pts.index[j])
                al["point"].append(orig)
                self._al_of_point.setdefault(orig, al["labels"][k])
            else:
                al["point"].append(None)

    def _col_label_h(self, p):
        return p.text_height(SMALL_PX) + 6 * p.k if self._cols else 0

    def _row_label_w(self, p):
        if not self._rows:
            return 0
        widest = max(self._rows, key=lambda r: len(str(r)))
        return int(p.text_width("Row %d" % widest, SMALL_PX) + 12 * p.k)

    # ------------------------------------------------------------------------------------ hooks

    def _has_data(self):
        return len(self._pts) > 0

    def _clear_data(self):
        self._pts.set(np.zeros(0), np.zeros(0), np.zeros((0, 3), np.uint8), np.zeros(0, np.int64))
        self._rows, self._cols, self._al, self._al_of_point, self._picked = {}, {}, None, {}, None

    def _home_view(self):
        b = self._pts.bounds()
        if b is None:
            return 0.0, 1.0, 0.0, 1.0
        xlo, xhi, ylo, yhi = b
        if self._al is not None and len(self._al["x"]):
            xlo, xhi = min(xlo, self._al["x"].min()), max(xhi, self._al["x"].max())
            ylo, yhi = min(ylo, self._al["y"].min()), max(yhi, self._al["y"].max())
        span = max(xhi - xlo, yhi - ylo)
        if span <= 0:
            span = max(abs(xlo), abs(ylo), 1.0)
        pad = 0.12 * span
        return xlo - pad, xhi + pad, ylo - pad, yhi + pad

    # The names of the aligned (TEM) structures stand outside the frame (D-47), in a band of their
    # own at the tick of each named point: above the plot for a series that runs across (a row),
    # right of it for one that runs up (a column). The band gives way when the plot would not fit.
    BAND_NAME_MAX = 120     # reference pixels a structure name may take in the right band

    def _give_way_own(self):
        return (OUT_LABELS,) if self._al is not None and len(self._al["x"]) else ()

    def _al_across(self) -> bool:
        """True: the aligned series runs across (its names go above the plot), else up (right)."""
        ax, ay = self._al["x"], self._al["y"]
        if len(ax) < 2:
            return True
        return abs(float(ax[-1] - ax[0])) >= abs(float(ay[-1] - ay[0]))

    def _band(self, p):
        """("top" | "right", pixels) of the structure names' band, or None (none, or given way)."""
        al = self._al
        if al is None or not len(al["x"]) or self._gave(OUT_LABELS):
            return None
        k = p.k
        if self._al_across():
            return "top", p.text_height(SMALL_PX) + 6 * k
        cap = self.BAND_NAME_MAX * k
        widest = max(min(p.text_width(t, SMALL_PX, True), cap) for t in al["labels"])
        return "right", widest + 10 * k

    def _band_sizes(self, p):
        band = self._band(p)
        if band is None:
            return 0.0, 0.0
        return (band[1], 0.0) if band[0] == "right" else (0.0, band[1])

    def _margins_extra(self, p, w, h):
        lo, hi = self._lim
        bw, bh = self._band_sizes(p)
        right = bw + self._row_label_w(p) + (self._colorbar_width(p, lo, hi, self._unit) + 8 * p.k
                                             if lo is not None else 0)
        top = self._col_label_h(p) + bh
        if bw and not self._cols:     # a row above the plot for the right band's name
            top += p.text_height(SMALL_PX - 1) + 4 * p.k
        return 0, top, right, 0

    def _gap_px(self, tr):
        """The typical distance between neighbouring points on screen, or None."""
        tr = tr or self._tr
        if tr is not None and self._spacing > 0:
            return self._spacing * tr.sx
        return None

    def _point_r(self, tr=None):
        """Marker radius in pixels from the typical spacing of the points on screen: 4.5 (times the
        size factor) where there is room, down to 1.6 where 600 points share one line, and never
        more than half the distance between neighbours, so a larger factor never merges them."""
        k = self._k
        gap = self._gap_px(tr)
        if gap is not None:
            return float(min(4.5 * k, max(1.6 * k, 0.36 * gap), max(1.0, 0.5 * gap)))
        n = len(self._pts)
        return (4.5 if n <= 200 else (3.5 if n <= 1500 else 2.5)) * k

    def _labelled_guides(self, p, tr):
        """(rows, cols) whose labels are shown: first, last and every k-th of each, k from the pixel
        spacing, so the labels never overlap and more appear as the user zooms in."""
        X = tr.px(self._x)
        Y = tr.py(self._y)
        rows = sorted(self._rows)
        cols = sorted(self._cols)
        th = p.text_height(SMALL_PX)
        rk = thin_labels([Y[self._rows[r][-1]] for r in rows], th, gap=1.0 * p.k)
        widths = [p.text_width("Col %d" % c, SMALL_PX) for c in cols] if len(cols) <= 60 else \
            [p.text_width("Col %d" % max(cols, key=abs), SMALL_PX)] * len(cols)
        ck = thin_labels([X[self._cols[c][-1]] for c in cols], widths, gap=4.0 * p.k)
        return [rows[i] for i in rk], [cols[i] for i in ck]

    def _draw_guides(self, p, tr, rows_lab, cols_lab):
        with drawing(p, KIND_GRID):     # the rows and columns are the die's grid
            self._draw_guide_lines(p, tr, rows_lab, cols_lab)

    def _draw_guide_lines(self, p, tr, rows_lab, cols_lab):
        X = tr.px(self._x)
        Y = tr.py(self._y)
        rows_lab, cols_lab = set(rows_lab), set(cols_lab)
        lead_row, lead_col = blend(ROW, BG, 0.45), blend(COL, BG, 0.45)
        many = len(self._rows) + len(self._cols) > 16
        gw = 1.0 if many else 1.5      # a lattice of 50 guides stays faint
        row_c, col_c = (blend(ROW, BG, 0.2), blend(COL, BG, 0.3)) if many else (ROW, COL)
        for r, idx in self._rows.items():
            if len(idx) >= 2:
                p.line(np.column_stack([X[idx], Y[idx]]).ravel().tolist(), row_c, gw)
            last = idx[-1]
            if r in rows_lab and X[last] < tr.x1:   # a leader to the label in the margin
                p.line([X[last], Y[last], tr.x1, Y[last]], lead_row, 1, dash=True)
        for c, idx in self._cols.items():
            if len(idx) >= 2:
                p.line(np.column_stack([X[idx], Y[idx]]).ravel().tolist(), col_c, gw, dash=True)
            top = idx[-1]
            if c in cols_lab and Y[top] > tr.y0:
                p.line([X[top], Y[top], X[top], tr.y0], lead_col, 1, dash=True)

    def _draw_plot(self, p, tr):
        k = p.k
        vis, _, _ = self._pts.visible(tr, 6 * k)
        guides_on_top = len(vis) > POINTS_VECTOR_MAX   # an opaque raster would hide them
        lab = self._lab = self._labelled_guides(p, tr)
        r = self._point_r(tr)
        gap = self._gap_px(tr)
        # the guides lie under the points: drawn into the points' image when there is one; they join
        # points (any, in view or not) and run to the right and top edges (the leaders)
        under, ubox = None, None
        if not guides_on_top and (self._rows or self._cols):
            under = (lambda q: self._draw_guides(q, tr, *lab))
            ok = np.isfinite(self._x) & np.isfinite(self._y)
            X, Y = tr.px(self._x[ok]), tr.py(self._y[ok])
            m = 3.0 * k + 2.0                      # half the widest guide pen and its round cap
            ubox = (float(X.min()) - m, tr.y0, tr.x1, float(Y.max()) + m)
        # the layer multiplies by k again: hand it the reference radius of the pixel one
        self._pts.draw(p, tr, r=r / k, outline=BG, raster_r=min(2.0, r / k),
                       r_max=None if gap is None else max(1.0, 0.5 * gap), underlay=under,
                       image_max=self.POINTS_IMAGE_MAX, underlay_box=ubox)
        if guides_on_top:
            self._draw_guides(p, tr, *self._lab)
        al = self._al
        if al is None or not len(al["x"]):
            return
        PX, PY = tr.px(al["x"]), tr.py(al["y"])
        if len(PX) >= 2:
            p.line(np.column_stack([PX, PY]).ravel().tolist(), ALIGN, 2.0)
        if al["direction"] and len(PX) >= 2:
            dx, dy = PX[-1] - PX[0], PY[-1] - PY[0]
            if math.hypot(dx, dy) > 12 * k:
                _, na = label_sides(dx, dy)
                off = 17.0 * k
                ln = math.hypot(dx, dy)
                ux, uy = dx / ln, dy / ln
                ax0, ay0 = PX[0] + na[0] * off - ux * 4 * k, PY[0] + na[1] * off - uy * 4 * k
                ax1, ay1 = PX[-1] + na[0] * off + ux * 6 * k, PY[-1] + na[1] * off + uy * 6 * k
                p.line([ax0, ay0, ax1, ay1], ALIGN, 2.2, arrow=True)
        r = self._point_r(tr)
        big = r >= 3 * k
        ring = r + (3.5 if big else 2.5) * k
        if gap is not None:
            # rings of neighbours must not run into one another at a large factor: at most half
            # the distance between points, at least 2 pixels outside the point
            ring = min(ring, max(r + 2.0, 0.5 * gap))
        # the stroke (painter-scaled) never wider than the room between point and ring
        rw = min(2.4 if big else 1.6, max(1.0, 0.8 * (ring - r)) / k)
        vis = [j for j in range(len(PX)) if tr.inside(PX[j], PY[j], ring + 2 * k)]
        # every ring first, then every point: with 80 points a pixel apart the rings would hide them
        for j in vis:
            p.oval(float(PX[j]), float(PY[j]), ring, fill=BG, outline=ALIGN, width=rw)
        for j in vis:
            m = al["point"][j] if j < len(al["point"]) else None
            fill = self._fills.get(m, ALIGN) if m is not None else ALIGN
            p.oval(float(PX[j]), float(PY[j]), r, fill=fill)

    def _draw_decor(self, p, tr, w, h):
        """Outside the frame only (D-47): the frame's top and right edges (so what stands beyond
        them reads as outside), the structure names' band, the row names right of it, the column
        names above it, the colour bar."""
        k = p.k
        X = tr.px(self._x)
        Y = tr.py(self._y)
        bw, bh = self._band_sizes(p)
        with drawing(p, KIND_AXIS):
            p.line([tr.x0, tr.y0, tr.x1, tr.y0, tr.x1, tr.y1], AXIS, 1, capstyle="projecting")
        rows_lab, cols_lab = getattr(self, "_lab", None) or self._labelled_guides(p, tr)
        boxes = []
        th = p.text_height(SMALL_PX)
        with drawing(p, KIND_LABEL):
            # row names right of the frame (beyond the band), at the height of each row's last point
            for r in rows_lab:
                yy = float(Y[self._rows[r][-1]])
                if tr.y0 - 2 * k <= yy <= tr.y1 + 2 * k:
                    t = "Row %d" % r
                    x = tr.x1 + bw + 6 * k
                    p.text(x, yy, t, anchor="w", color=ROW_TEXT, size=SMALL_PX)
                    boxes.append((x, yy - th / 2, x + p.text_width(t, SMALL_PX), yy + th / 2))
            # column names above the frame (above the band), over each column's top point
            for c in cols_lab:
                xx = float(X[self._cols[c][-1]])
                if tr.x0 - 2 * k <= xx <= tr.x1 + 2 * k:
                    t = "Col %d" % c
                    y = tr.y0 - bh - 3 * k
                    tw = p.text_width(t, SMALL_PX)
                    # never left of the frame, where the top y tick label stands
                    xx = max(xx, tr.x0 + tw / 2 - 2 * k)
                    p.text(xx, y, t, anchor="s", color=COL_TEXT, size=SMALL_PX)
                    boxes.append((xx - tw / 2, y - th, xx + tw / 2, y))
        if rows_lab or cols_lab:
            self._said_outside(p, OUT_LABELS)
        lo, hi = self._lim
        if lo is not None:
            self._draw_colorbar(p, tr.x1 + bw + self._row_label_w(p) + 10 * k, tr.y0, tr.y1, lo, hi, False,
                                self._unit, right=w)
        self._draw_alignment_labels(p, tr, w, boxes)

    def _draw_alignment_labels(self, p, tr, w, boxes=None):
        """The aligned structures' names in their band outside the frame, each at its point's
        place with a short tick on the frame: first, last and every k-th (`thin_labels`), so none
        overlaps; the hover names every point. "TEM order" names the band where it has room."""
        band = self._band(p)
        if band is None:
            return
        al = self._al
        k = p.k
        boxes = [] if boxes is None else boxes      # the texts already drawn outside, and these
        PX, PY = tr.px(al["x"]), tr.py(al["y"])
        top = band[0] == "top"
        idx = [j for j in range(len(PX)) if tr.x0 - 1 <= PX[j] <= tr.x1 + 1 and tr.y0 - 1 <= PY[j] <= tr.y1 + 1]
        if not idx:
            return
        th = p.text_height(SMALL_PX)
        cap = self.BAND_NAME_MAX * k
        names = [truncate_text(p, al["labels"][j], cap, SMALL_PX, True) for j in idx]
        widths = [p.text_width(t, SMALL_PX, True) for t in names]
        along = [float(PX[j] if top else PY[j]) for j in idx]
        shown = thin_labels(along, widths if top else th, gap=5.0 * k)
        tick = 3 * k
        with drawing(p, KIND_LABEL):
            for i in shown:
                j, t, tw = idx[i], names[i], widths[i]
                if not t:
                    continue
                # a tick on the frame (an axis tick, outside it) and the name beyond it
                if top:
                    X = float(PX[j])
                    with drawing(p, KIND_AXIS):
                        p.line([X, tr.y0 - tick, X, tr.y0], ALIGN, 1.5, capstyle="butt")
                    cx = min(max(X, tr.x0 + tw / 2 - 2 * k), w - tw / 2 - 2 * k)
                    p.text(cx, tr.y0 - tick - k, t, anchor="s", color=ALIGN_TEXT, size=SMALL_PX, bold=True)
                    boxes.append((cx - tw / 2, tr.y0 - tick - k - th, cx + tw / 2, tr.y0 - tick - k))
                else:
                    Y = float(PY[j])
                    with drawing(p, KIND_AXIS):
                        p.line([tr.x1, Y, tr.x1 + tick, Y], ALIGN, 1.5, capstyle="butt")
                    p.text(tr.x1 + tick + 2 * k, Y, t, anchor="w", color=ALIGN_TEXT, size=SMALL_PX, bold=True)
                    boxes.append((tr.x1 + tick + 2 * k, Y - th / 2, tr.x1 + tick + 2 * k + tw, Y + th / 2))
            # the band's name where nothing else stands: a top band's left or right end, above or
            # under a right band; else none (the arrow and the colour still tell the series)
            h = self._size()[1]
            for t in ("TEM order", "TEM"):
                tw = p.text_width(t, SMALL_PX - 1)
                if top:
                    y1 = tr.y0 - tick - k
                    places = [(tr.x0 - 6 * k - tw, y1 - th), (tr.x1 + 4 * k, y1 - th)]
                else:
                    x = tr.x1 + tick + 2 * k
                    # above it, or under the row of x tick labels (the last may reach past the frame)
                    places = [(x, tr.y0 - 3 * k - th), (x, tr.y1 + 8 * k + p.text_height(TICK_PX))]
                fit = [(x, y) for x, y in places
                       if x >= 4 * k and x + tw <= w - 4 * k and y >= 0 and y + th <= h
                       and not any(boxes_overlap((x, y, x + tw, y + th), b, 2.0 * k) for b in boxes)]
                if fit:
                    p.text(fit[0][0], fit[0][1], t, anchor="nw", color=ALIGN_TEXT, size=SMALL_PX - 1)
                    break
        self._said_outside(p, OUT_LABELS)

    def _draw_overlay(self, p, tr):
        if self._picked is None:
            return
        d = self._pts.data_of(self._picked)
        if d is None:
            return
        X, Y = tr.px(d[0]), tr.py(d[1])
        if tr.inside(X, Y):
            p.oval(X, Y, self._point_r(tr) + 4.5 * p.k, outline=HILITE, width=2)

    def _hit(self, x, y):
        tr = self._tr
        if tr is None or not tr.inside(x, y, 4 * self._k):
            return None
        return self._pts.hit(x, y)

    def _mark_xy(self, payload):
        d = self._pts.data_of(int(payload))
        if d is None or self._tr is None:
            return None
        return self._tr.px(d[0]), self._tr.py(d[1])

    def _tip_text(self, i):
        i = int(i)
        lines = ["Point %d" % i]
        if i in self._al_of_point:
            lines[0] += "   %s" % self._al_of_point[i]
        lines.append("x %s, y %s" % (fmt_value(self._x[i]), fmt_value(self._y[i])))
        rc = []
        if self._row is not None and self._row[i] >= 0:
            rc.append("Row %d" % self._row[i])
        if self._col is not None and self._col[i] >= 0:
            rc.append("Col %d" % self._col[i])
        if rc:
            lines.append(", ".join(rc))
        if self._vals is not None:
            lines.append("value: %s%s" % (fmt_value(self._vals[i]), (" " + self._unit) if self._unit else ""))
        return "\n".join(lines)

    def _on_pick(self, i):
        self._picked = int(i)
