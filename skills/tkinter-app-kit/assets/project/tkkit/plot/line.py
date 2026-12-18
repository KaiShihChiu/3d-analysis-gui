"""`LineChart`: series as lines over a numeric or a category x axis, NaN as a gap, and one image
in place of the canvas lines when the vertices are many.

Tk draws a line wider than one pixel through a slow pen (50 lines of 600 points: 15 ms at 1 px,
several hundred at 2 px), and a line of 200,000 vertices redraws all of them at every exposure.
Here a long line is first reduced to four vertices per pixel column (the same pixels), and above
`style.raster_threshold` vertices all lines are drawn with Pillow into one image. An x axis of
600 categories gets labels at a round stride, never 600 labels.

Variants: one series or many; x given, or positions 0..n-1; `categories` along x; dashed lines;
markers on a line whose points stand apart; few vertices (canvas lines) or many (one image).
"""
import math
from typing import Any, List, Optional, Sequence

from . import _num, raster
from .core import Chart, LegendEntry, OUT_MARKS
from .scatter import Series
from .ticks import fmt_value, pad_range


def finite_runs(ok: Sequence[bool]) -> List[tuple]:
    """[start, stop) index pairs of the runs of True in `ok`: a line breaks where a value is missing."""
    runs, start = [], None
    for i, v in enumerate(ok):
        if v and start is None:
            start = i
        elif not v and start is not None:
            runs.append((start, i))
            start = None
    if start is not None:
        runs.append((start, len(ok)))
    return runs


class LineChart(Chart):
    """Lines, one per series.

    Guarantees: a NaN breaks its line and is never joined across; every vertex is drawn, or
    (reduced per pixel column) the same pixels; above `style.raster_threshold` vertices the lines
    are one image (canvas lines one pixel wide without Pillow, every k-th vertex without numpy,
    both said in `layout().left_out`); category names along x are thinned and cut, never overlapped.
    """

    def __init__(self, master, **kw) -> None:
        self._series = []
        self._categories = None
        self._total = 0
        self._home = None
        self._hit_data = None
        self.rastered = False
        self.drawn_vertices = 0
        Chart.__init__(self, master, **kw)

    def set_data(self, series, categories: Optional[Sequence[str]] = None) -> None:
        """The lines. `series`: a list of `Series` (name, y, optional x, colour, dashed, width in
        points, marker), or a dict of name -> y values, or one plain sequence of y values. `x` None
        means positions 0..n-1. `categories`: names of the positions along x (a category axis).
        Replaces what was shown and returns to the home view."""
        st = self.style
        if isinstance(series, dict):
            series = [Series(name=str(k), y=v) for k, v in series.items()]
        elif series is not None and len(series) and not isinstance(series[0], Series):
            # plain numbers are one series; plain sequences are one unnamed series each
            series = [Series(y=s) for s in series] if hasattr(series[0], "__len__") else [Series(y=series)]
        np = _num.numpy_or_none()
        out, total = [], 0
        xs_all, ys_all = [], []
        for i, s in enumerate(series or []):
            if np is not None:
                y = np.asarray(s.y if s.y is not None else [], dtype=float).ravel()
                x = np.arange(len(y), dtype=float) if s.x is None else np.asarray(s.x, dtype=float).ravel()
                n = min(len(x), len(y))
                x, y = x[:n], y[:n]
                ok = np.isfinite(x) & np.isfinite(y)
                if ok.any():
                    xs_all += [float(x[ok].min()), float(x[ok].max())]
                    ys_all += [float(y[ok].min()), float(y[ok].max())]
            else:
                y = _num.floats(s.y if s.y is not None else [])
                x = [float(j) for j in range(len(y))] if s.x is None else _num.floats(s.x)
                n = min(len(x), len(y))
                x, y = x[:n], y[:n]
                fin = [(a, b) for a, b in zip(x, y) if math.isfinite(a) and math.isfinite(b)]
                if fin:
                    xs_all += [min(a for a, _ in fin), max(a for a, _ in fin)]
                    ys_all += [min(b for _, b in fin), max(b for _, b in fin)]
            total += n
            dashed = st.series_dashed(i) if s.dashed is None else bool(s.dashed)
            out.append({"name": str(s.name or ""), "x": x, "y": y, "color": s.color or st.series_color(i),
                        "dashed": dashed, "width": float(s.width) if s.width else st.line_pt,
                        "marker": s.marker or ""})
        self._series = out
        self._total = total
        self._categories = [str(c) for c in categories] if categories is not None else None
        self._home = None
        if xs_all:
            if self._categories is not None:
                xlo, xhi = -0.5, max(len(self._categories) - 0.5, max(xs_all) + 0.5)
            else:
                xlo, xhi = pad_range(min(xs_all), max(xs_all), 0.03)
            ylo, yhi = pad_range(min(ys_all), max(ys_all), 0.06)
            self._home = (xlo, xhi, ylo, yhi)
        self._hit_data = None
        self._view = None
        self._message = None
        self._changed()

    # ----------------------------------------------------------------------------------- hooks

    def _has_data(self) -> bool:
        return self._home is not None

    def _clear_data(self) -> None:
        self._series, self._categories, self._total, self._home, self._hit_data = [], None, 0, None, None

    def _home_view(self):
        return self._home or (0.0, 1.0, 0.0, 1.0)

    def _clamp_view(self, view):
        if self._categories is None or self._home is None:
            return view
        xlo, xhi, ylo, yhi = view
        lo, hi = self._home[0], self._home[1]
        span = min(max(xhi - xlo, 1.0), hi - lo)
        xlo = min(max(lo, xlo), hi - span)
        return xlo, xlo + span, ylo, yhi

    def _axis(self, which: str) -> Optional[dict]:
        if which == "x" and self._categories is not None:
            return {"kind": "category", "names": self._categories}
        return {"kind": "numeric"}

    def _legend_entries(self) -> List[LegendEntry]:
        return [LegendEntry(s["name"], s["color"], "line", s["marker"], s["dashed"])
                for s in self._series if s["name"]]

    def _stride(self) -> int:
        if _num.numpy_or_none() is not None or self._total <= self.style.raster_threshold:
            return 1
        return int(math.ceil(self._total / float(self.style.raster_threshold)))

    def _marks_left_out(self) -> List[str]:
        if self._total <= self.style.raster_threshold:
            return []
        k = self._stride()
        if k > 1:
            return ["%s: every %d-th vertex is drawn (about %d of %d); numpy is not installed, so the lines "
                    "cannot be reduced per pixel column" % (OUT_MARKS, k, int(math.ceil(self._total / float(k))),
                                                             self._total)]
        if _num.pillow_or_none() is None:
            return ["%s: the %d vertices are drawn as canvas lines one pixel wide; Pillow is not installed, so "
                    "the lines cannot be drawn as one image" % (OUT_MARKS, self._total)]
        return []

    def _polylines(self, np, tr, rect, ox: float = 0.0, oy: float = 0.0):
        """(lines, hits): the lines as ([x0, y0, x1, y1 ...], series) per unbroken run, in canvas
        pixels less the origin (ox, oy), reduced per pixel column where that saves vertices; and
        per run the drawn canvas pixel positions with their vertex indices, for the hover."""
        lines, hits = [], []
        stride = self._stride()
        for si, s in enumerate(self._series):
            if np is not None:
                X, Y = tr.px(s["x"]), tr.py(s["y"])
                ok = np.isfinite(X) & np.isfinite(Y)
                if ok.all():
                    runs = [(0, len(X))] if len(X) else []
                else:
                    edges = np.diff(np.concatenate(([0], ok.astype(np.int8), [0])))
                    runs = list(zip(np.nonzero(edges == 1)[0].tolist(), np.nonzero(edges == -1)[0].tolist()))
                for a, b in runs:
                    px, py = X[a:b], Y[a:b]
                    idx = np.arange(a, b)
                    if b - a > 4 * max(1.0, rect.width) and bool((np.diff(px) >= 0).all()):
                        keep = raster.decimate_columns(np, px - rect.x0, py)
                        if keep is not None:
                            px, py, idx = px[keep], py[keep], idx[keep]
                    lines.append((np.column_stack((px - ox, py - oy)).ravel().tolist(), s))
                    hits.append((px, py, np.full(len(px), si, dtype=np.int64), idx))
            else:
                ok = [math.isfinite(a) and math.isfinite(b) for a, b in zip(s["x"], s["y"])]
                for a, b in finite_runs(ok):
                    idx = list(range(a, b, stride))
                    if idx[-1] != b - 1:
                        idx.append(b - 1)
                    px = [tr.px(s["x"][i]) for i in idx]
                    py = [tr.py(s["y"][i]) for i in idx]
                    coords = []
                    for u, v in zip(px, py):
                        coords += [u, v]
                    lines.append((coords, s))
                    hits.append((px, py, [si] * len(px), idx))
        return lines, hits

    def _draw_marks(self, plan) -> None:
        st, tr, rect = self.style, plan.tr, plan.rect
        np = _num.numpy_or_none()
        many = self._total > st.raster_threshold
        as_image = many and np is not None and _num.pillow_or_none() is not None
        lines, hits = self._polylines(np, tr, rect, rect.x0, rect.y0) if as_image else self._polylines(np, tr, rect)
        self.drawn_vertices = sum(len(c) // 2 for c, _ in lines)
        self.rastered = as_image
        if as_image:
            drawn = [(c if len(c) > 2 else c + [c[0] + 0.5, c[1]], s["color"], self.line_width(self._pt(s["width"])),
                      s["dashed"]) for c, s in lines]
            photo = raster.lines_photo(self, int(rect.width), int(rect.height), drawn, st.bg, plan.grid_x,
                                       plan.grid_y, st.grid, int(max(1.0, round(self._pt(st.grid_line_pt)))),
                                       (st.dash_on, st.dash_off))
            self.image(rect.x0, rect.y0, photo)
        else:
            r = self._marker_r() * 0.8
            for coords, s in lines:
                # crowded lines stay one pixel wide: Tk paints wider lines with a slow pen
                width = 1.0 if many else max(1.0, self._pt(s["width"]))
                if len(coords) >= 4:
                    self.polyline(coords, s["color"], width, s["dashed"], round_ends=True)
                elif len(coords) == 2:      # a single value between two gaps: a dot, not nothing
                    self.markers("circle", [coords[0]], [coords[1]], max(1.5, width), s["color"])
                if s["marker"] and not many and len(coords) >= 2:
                    xs, ys = coords[0::2], coords[1::2]
                    gaps = [abs(b - a) for a, b in zip(xs, xs[1:])]
                    if not gaps or sorted(gaps)[len(gaps) // 2] >= 2.5 * r:     # only where they stand apart
                        self.markers(s["marker"], xs, ys, r, s["color"], len(xs) <= st.outline_max)
        if np is not None and hits:
            self._hit_data = tuple(np.concatenate([np.asarray(h[k]) for h in hits]) for k in range(4))
        elif hits:
            self._hit_data = tuple([v for h in hits for v in h[k]] for k in range(4))
        else:
            self._hit_data = None

    def _hit(self, x: float, y: float):
        """(series index, vertex index) of the drawn vertex nearest to the pixel, within
        `style.hit_px`."""
        hd = self._hit_data
        if hd is None or not len(hd[0]):
            return None
        px, py, si, ii = hd
        limit = self._d(self.style.hit_px) ** 2
        np = _num.numpy_or_none()
        if np is not None and hasattr(px, "shape"):
            d2 = (px - x) ** 2 + (py - y) ** 2
            k = int(np.argmin(d2))
            best = float(d2[k])
        else:
            k, best = -1, limit + 1.0
            for j in range(len(px)):
                d = (px[j] - x) ** 2 + (py[j] - y) ** 2
                if d < best:
                    k, best = j, d
        if k < 0 or best > limit:
            return None
        self._hit_xy = (float(px[k]), float(py[k]))
        return (int(si[k]), int(ii[k]))

    def point(self, payload) -> dict:
        """What a hover or select payload stands for: {"series", "index", "x", "y", "category"}."""
        si, i = payload
        s = self._series[si]
        xv = float(s["x"][i])
        cat = ""
        if self._categories is not None and xv == int(xv) and 0 <= int(xv) < len(self._categories):
            cat = self._categories[int(xv)]
        return {"series": s["name"], "index": i, "x": xv, "y": float(s["y"][i]), "category": cat}

    def _mark_xy(self, payload):
        return getattr(self, "_hit_xy", None)

    def _tip_text(self, payload) -> str:
        p = self.point(payload)
        where = p["category"] or "%s: %s" % (self._x_title or "x", fmt_value(p["x"]))
        lines = [t for t in (p["series"], where) if t]
        lines.append("%s: %s" % (self._y_title or "y", fmt_value(p["y"])))
        return "\n".join(lines)
