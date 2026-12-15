"""`WaferMap`: one square per die coloured by value with a colour bar, corner marks, selection and
arrow keys; or measured points at their wafer coordinates inside the wafer outline."""
import math
from typing import Optional, Sequence, Tuple

import numpy as np
from PIL import ImageDraw

from .core import (AXIS, BG, HILITE, KIND_VALUE, RASTER_ABOVE, TICK_PX, Chart, PointLayer, drawing, fmt_value,
                   one_value, pad_range)
from .palette import (MISSING_COLOR, diverging_rgb, hex_to_rgb, luminance, rgb_rows_to_hex,
                      sequential_rgb)

MARK = "#1a1a1a"


def scale_limits(values, diverging_scale=False, vmin=None, vmax=None):
    """(lo, hi) of the colour scale; symmetric about 0 for a diverging scale; (None, None) with no
    finite value and no limits given."""
    a = np.asarray(values, dtype=float)
    f = a[np.isfinite(a)]
    if diverging_scale:
        if vmin is not None or vmax is not None:
            m = max(abs(float(v)) for v in (vmin, vmax) if v is not None)
        elif len(f):
            m = float(np.max(np.abs(f)))
        else:
            return None, None
        m = m or 1.0
        return -m, m
    lo = float(vmin) if vmin is not None else (float(f.min()) if len(f) else None)
    hi = float(vmax) if vmax is not None else (float(f.max()) if len(f) else None)
    if lo is None or hi is None:
        return None, None
    return lo, hi


def int_ticks(lo: float, hi: float, length: float, min_px: float):
    """(value, label) at whole numbers in lo..hi, a 1-2-5 step apart, at least `min_px` pixels apart."""
    if not (math.isfinite(lo) and math.isfinite(hi)) or hi <= lo or length <= 0:
        return []
    px_per_unit = length / (hi - lo)
    step = 1
    for s in (1, 2, 5, 10, 20, 50, 100, 200, 500, 1000):
        step = s
        if s * px_per_unit >= min_px:
            break
    first = int(math.ceil(lo / step)) * step
    return [(float(v), str(v)) for v in range(first, int(math.floor(hi)) + 1, step)]


class WaferMap(Chart):
    _equal_aspect = True

    def __init__(self, master, width: int = 480, height: int = 320, **kw) -> None:
        self._mode_kind = None          # 'dies' | 'points'
        self._xi = np.zeros(0, dtype=np.int64)
        self._yi = np.zeros(0, dtype=np.int64)
        self._vals = np.zeros(0)
        self._labels = None
        self._marked = None
        self._fills = []
        self._lookup = {}
        self._diverging = False
        self._lim = (None, None)
        self._unit = ""
        self._selected = None
        self._pts = PointLayer()
        self._radius = None
        self._picked_point = None
        Chart.__init__(self, master, width, height, **kw)
        for key in ("<Left>", "<Right>", "<Up>", "<Down>"):
            self.bind(key, self._on_arrow, add="+")

    # ------------------------------------------------------------------------------- public API

    def set_dies(self, xindex, yindex, values, labels: Optional[Sequence[str]] = None,
                 marked: Optional[Sequence[bool]] = None, diverging_scale: bool = False,
                 vmin: Optional[float] = None, vmax: Optional[float] = None, unit: str = "") -> None:
        xi = np.asarray(xindex, dtype=float).ravel()
        yi = np.asarray(yindex, dtype=float).ravel()
        v = np.asarray(values, dtype=float).ravel()
        n = min(len(xi), len(yi), len(v))
        ok = np.isfinite(xi[:n]) & np.isfinite(yi[:n])
        self._xi = np.round(xi[:n][ok]).astype(np.int64)
        self._yi = np.round(yi[:n][ok]).astype(np.int64)
        self._vals = v[:n][ok]
        keep = np.nonzero(ok)[0]
        self._labels = [str(labels[i]) for i in keep] if labels is not None and len(labels) >= n else None
        self._marked = (np.asarray(marked, dtype=bool).ravel()[:n][ok]
                        if marked is not None and len(marked) >= n else None)
        self._diverging = bool(diverging_scale)
        self._lim = scale_limits(self._vals, self._diverging, vmin, vmax)
        self._one_value = one_value(self._vals, vmin, vmax)
        lo, hi = self._lim
        if lo is None:
            rgb = np.tile(np.array(hex_to_rgb(MISSING_COLOR), np.uint8), (len(self._vals), 1))
        elif self._diverging:
            rgb = diverging_rgb(self._vals, 0.0, hi)
        else:
            rgb = sequential_rgb(self._vals, lo, hi)
        self._fills = rgb_rows_to_hex(rgb)
        self._lookup = {(int(a), int(b)): k for k, (a, b) in enumerate(zip(self._xi.tolist(), self._yi.tolist()))}
        self._unit = unit or ""
        self._mode_kind = "dies"
        if self._selected is not None and tuple(self._selected) not in self._lookup:
            self._selected = None
        self._view = None
        self._state = "data"
        self.redraw()

    def set_points(self, x, y, values, radius: Optional[float] = None, unit: str = "") -> None:
        xs = np.asarray(x, dtype=float).ravel()
        ys = np.asarray(y, dtype=float).ravel()
        v = np.asarray(values, dtype=float).ravel()
        n = min(len(xs), len(ys), len(v))
        ok = np.isfinite(xs[:n]) & np.isfinite(ys[:n])
        idx = np.nonzero(ok)[0]
        self._vals = v[:n]
        self._diverging = False
        self._lim = scale_limits(v[:n][ok])
        self._one_value = one_value(v[:n][ok])
        lo, hi = self._lim
        rgb = sequential_rgb(v[:n][ok], lo, hi) if lo is not None else \
            np.tile(np.array(hex_to_rgb(MISSING_COLOR), np.uint8), (len(idx), 1))
        self._pts.set(xs[:n][ok], ys[:n][ok], rgb, idx)
        self._radius = float(radius) if radius is not None and radius > 0 else None
        self._unit = unit or ""
        self._mode_kind = "points"
        self._picked_point = None
        self._view = None
        self._state = "data"
        self.redraw()

    def set_selected(self, die: Optional[Tuple[int, int]]) -> None:
        """Repaints the selection frame alone (tag 'overlay'), never the map; the same die again
        touches nothing (every redraw paints the frame of `_selected`)."""
        new = None if die is None else (int(die[0]), int(die[1]))
        if new == self._selected:
            return
        self._selected = new
        self._paint_overlay()

    # ------------------------------------------------------------------------------------ hooks

    def _has_data(self):
        if self._mode_kind == "dies":
            return len(self._xi) > 0
        if self._mode_kind == "points":
            return len(self._pts) > 0
        return False

    def _clear_data(self):
        self._mode_kind = None
        self._xi = self._yi = np.zeros(0, dtype=np.int64)
        self._lookup = {}
        self._selected = None
        self._pts.set(np.zeros(0), np.zeros(0), np.zeros((0, 3), np.uint8), np.zeros(0, np.int64))

    def _home_view(self):
        if self._mode_kind == "dies" and len(self._xi):
            return (self._xi.min() - 0.7, self._xi.max() + 0.7, self._yi.min() - 0.7, self._yi.max() + 0.7)
        if self._mode_kind == "points":
            b = self._pts.bounds()
            if b is None:
                return 0.0, 1.0, 0.0, 1.0
            xlo, xhi, ylo, yhi = b
            if self._radius:
                r = self._radius
                xlo, xhi, ylo, yhi = min(xlo, -r), max(xhi, r), min(ylo, -r), max(yhi, r)
            xlo, xhi = pad_range(xlo, xhi, 0.04)
            ylo, yhi = pad_range(ylo, yhi, 0.04)
            return xlo, xhi, ylo, yhi
        return 0.0, 1.0, 0.0, 1.0

    def _grid_x(self):
        return self._mode_kind == "points"

    _grid_y = _grid_x

    def _int_ticks(self, p, lo, hi, length, horizontal):
        if self._mode_kind != "dies":
            return self._numeric_ticks(p, lo, hi, length, horizontal)
        return int_ticks(lo, hi, length, (44.0 if horizontal else 30.0) * p.k)

    def _ticks_x(self, p, tr):
        return self._int_ticks(p, tr.xlo, tr.xhi, tr.x1 - tr.x0, True)

    def _ticks_y(self, p, tr):
        return self._int_ticks(p, tr.ylo, tr.yhi, tr.y1 - tr.y0, False)

    def _margins_extra(self, p, w, h):
        lo, hi = self._lim
        return 0, 0, self._colorbar_width(p, lo, hi, self._unit), 0   # scaled by the painter's k

    def _cell(self, tr, k):
        x, y = float(self._xi[k]), float(self._yi[k])
        g = 0.05
        return tr.px(x - 0.5 + g), tr.py(y + 0.5 - g), tr.px(x + 0.5 - g), tr.py(y - 0.5 + g)

    def _draw_plot(self, p, tr):
        if self._mode_kind == "points":
            if self._radius:
                cx, cy = tr.px(0.0), tr.py(0.0)
                r = self._radius * tr.sx
                c = 5 * p.k
                p.oval(cx, cy, r, fill="#fafafa", outline=AXIS, width=1.2)
                p.line([cx - c, cy, cx + c, cy], AXIS, 1)
                p.line([cx, cy - c, cx, cy + c], AXIS, 1)
            n = len(self._pts)
            self._pts.draw(p, tr, r=4.0 if n <= 300 else (3.0 if n <= 2000 else 2.5),
                           outline=BG, raster_r=2.0)
            return
        n = len(self._xi)
        X0 = tr.px(self._xi - 0.45)
        X1 = tr.px(self._xi + 0.45)
        Y0 = tr.py(self._yi + 0.45)
        Y1 = tr.py(self._yi - 0.45)
        vis = np.nonzero((X1 >= tr.x0) & (X0 <= tr.x1) & (Y1 >= tr.y0) & (Y0 <= tr.y1))[0]
        if len(vis) > RASTER_ABOVE:
            x0, y0 = tr.x0, tr.y0
            w, h = int(round(tr.x1 - tr.x0)), int(round(tr.y1 - tr.y0))
            fills = self._fills

            def fn(scale):
                from PIL import Image
                img = Image.new("RGB", (int(w * scale), int(h * scale)), BG)
                d = ImageDraw.Draw(img)
                for k in vis.tolist():
                    d.rectangle([(X0[k] - x0) * scale, (Y0[k] - y0) * scale, (X1[k] - x0) * scale,
                                 (Y1[k] - y0) * scale], fill=fills[k])
                return img
            p.raster(x0, y0, w, h, fn)
        else:
            boxes = list(zip(X0[vis].tolist(), Y0[vis].tolist(), X1[vis].tolist(), Y1[vis].tolist()))
            p.rects(boxes, [self._fills[k] for k in vis.tolist()])
        cell = abs(X1[0] - X0[0]) if n else 0
        f = p.k
        if self._marked is not None and cell >= 6 * f:
            t = min(10.0 * f, cell * 0.3)
            for k in vis.tolist():
                if self._marked[k]:
                    p.polygon([X1[k] - t, Y0[k], X1[k], Y0[k], X1[k], Y0[k] + t], fill=MARK)
        if cell >= 38 * f and len(vis) <= 600:
            size = TICK_PX - 1 if cell < 52 * f else TICK_PX
            with drawing(p, KIND_VALUE):    # each die's own value on it: part of its mark (D-47)
                for k in vis.tolist():
                    v = self._vals[k]
                    if not math.isfinite(v):
                        continue
                    col = "#ffffff" if luminance(self._fills[k]) < 0.5 else "#1a1a1a"
                    p.text((X0[k] + X1[k]) / 2, (Y0[k] + Y1[k]) / 2, fmt_value(v, 3), anchor="center",
                           color=col, size=size)

    def _draw_decor(self, p, tr, w, h):
        lo, hi = self._lim
        self._draw_colorbar(p, tr.x1 + 14 * p.k, tr.y0, tr.y1, lo, hi, self._diverging, self._unit,
                            right=w)

    def _draw_overlay(self, p, tr):
        if self._mode_kind == "dies" and self._selected is not None:
            k = self._lookup.get(self._selected)
            if k is None:
                return
            x0, y0, x1, y1 = self._cell(tr, k)
            if x1 < tr.x0 or x0 > tr.x1 or y1 < tr.y0 or y0 > tr.y1:
                return
            g = 2 * p.k
            p.rect(x0 - g, y0 - g, x1 + g, y1 + g, outline=HILITE, width=2.5)
            p.rect(x0, y0, x1, y1, outline="#ffffff", width=1)
        elif self._mode_kind == "points" and self._picked_point is not None:
            d = self._pts.data_of(self._picked_point)
            if d is not None:
                X, Y = tr.px(d[0]), tr.py(d[1])
                if tr.inside(X, Y):
                    p.oval(X, Y, 6.5 * p.k, outline=HILITE, width=2)

    def _hit(self, x, y):
        tr = self._tr
        if tr is None or not tr.inside(x, y):
            return None
        if self._mode_kind == "points":
            return self._pts.hit(x, y)
        key = (int(round(tr.dx(x))), int(round(tr.dy(y))))
        return key if key in self._lookup else None

    def _mark_xy(self, payload):
        if self._mode_kind == "points" and self._tr is not None:
            d = self._pts.data_of(int(payload))
            return None if d is None else (self._tr.px(d[0]), self._tr.py(d[1]))
        return None

    def _draw_hover(self, p, tr, payload):
        if self._mode_kind == "dies":
            k = self._lookup.get(payload)
            if k is not None:
                x0, y0, x1, y1 = self._cell(tr, k)
                p.rect(x0 - p.k, y0 - p.k, x1 + p.k, y1 + p.k, outline="#555555", width=1.5)

    def _tip_text(self, payload):
        unit = (" " + self._unit) if self._unit else ""
        if self._mode_kind == "points":
            i = int(payload)
            d = self._pts.data_of(i)
            v = self._vals[i] if i < len(self._vals) else float("nan")
            return "Point %d\nx %s, y %s\nvalue: %s%s" % (i, fmt_value(d[0]), fmt_value(d[1]),
                                                         fmt_value(v), unit)
        k = self._lookup[payload]
        head = self._labels[k] if self._labels is not None else "Die (%d, %d)" % payload
        lines = [head, "value: %s%s" % (fmt_value(self._vals[k]), unit)]
        if self._labels is not None:
            lines.insert(1, "Die (%d, %d)" % payload)
        if self._marked is not None and self._marked[k]:
            lines.append("marked")
        return "\n".join(lines)

    def _on_pick(self, payload):
        if self._mode_kind == "dies":
            self._selected = payload
        else:
            self._picked_point = int(payload)

    def _on_arrow(self, event):
        if self._mode_kind != "dies" or not self._has_data() or self._state != "data":
            return
        if self._selected is None or self._selected not in self._lookup:
            cx, cy = float(np.median(self._xi)), float(np.median(self._yi))
            k = int(np.argmin((self._xi - cx) ** 2 + (self._yi - cy) ** 2))
            target = (int(self._xi[k]), int(self._yi[k]))
        else:
            sx, sy = self._selected
            dx, dy = {"Left": (-1, 0), "Right": (1, 0), "Up": (0, 1), "Down": (0, -1)}[event.keysym]
            target = None
            if dx:
                cand = [x for (x, y) in self._lookup if y == sy and (x - sx) * dx > 0]
                if cand:
                    target = (min(cand, key=lambda x: abs(x - sx)), sy)
            else:
                cand = [y for (x, y) in self._lookup if x == sx and (y - sy) * dy > 0]
                if cand:
                    target = (sx, min(cand, key=lambda y: abs(y - sy)))
            if target is None:
                return "break"
        self._selected = target
        self._paint_overlay()
        if self._select_cb is not None:
            self._select_cb(target)
        return "break"
