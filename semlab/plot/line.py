"""`LineChart`: many thin pale lines, a few emphasised ones, an optional band and a right-hand axis."""
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

import numpy as np

from .core import (AXIS, BG, KIND_AXIS, LABEL_PX, MUTED, SYMBOLS, TICK_PX, Chart, Transform, drawing, fmt_value,
                   pad_range, truncate_words)
from .palette import blend, categorical
from .ticks import all_whole

PALE = "#b4bfcb"
BAND = "#dde7f1"
BAND_EDGE = "#5f84ad"
CROWD_VERTICES = 2000     # context lines holding more points than this stay 1 screen pixel wide


@dataclass
class LineSeries:
    name: str
    y: Sequence[float]                      # one value per category or per x; NaN breaks the line
    x: Optional[Sequence[float]] = None     # None: positions 0..len(y)-1
    color: Optional[str] = None
    width: float = 1.0
    emphasis: bool = False                  # drawn on top, thicker, with markers
    dashed: bool = False
    axis: str = "left"                      # 'left' | 'right' (a second y axis, used for TEM over SEM)
    keep_in_legend: bool = False            # an emphasised series that stays listed when the legend
                                            # is cut to "+N more" (the TEM lines); order is kept
    marker: Optional[str] = None            # None, or "circle" | "square" | "cross" | "diamond": a symbol
                                            # at every finite point; such a series is drawn on top of
                                            # the lines and listed in the legend (as emphasised)
    marker_size: float = 3.5                # half extent of the symbol, reference pixels (times k)
    filled: bool = True                     # False: an outline only (a cross is always strokes)
    line: bool = True                       # False: the symbols alone (a marker layer)
    plain: bool = False                     # True: a context line (not emphasised: no marks, not listed in
                                            # the legend) drawn in exactly its `color` and `width`, on the
                                            # canvas and in `render_image`; the default draws a context
                                            # line pale (its colour 55 % toward the background). Needs a
                                            # `color`; has no effect on an emphasised series (those are
                                            # drawn in their colour already)


def finite_runs(mask: np.ndarray) -> List[Tuple[int, int]]:
    """[start, stop) index pairs of the runs of True in `mask`."""
    if not len(mask):
        return []
    m = np.concatenate([[False], np.asarray(mask, dtype=bool), [False]])
    d = np.diff(m.astype(np.int8))
    starts = np.nonzero(d == 1)[0]
    stops = np.nonzero(d == -1)[0]
    return list(zip(starts.tolist(), stops.tolist()))


def band_points(band, series) -> Optional[Tuple[np.ndarray, np.ndarray, np.ndarray]]:
    """(x, lo, hi) of a band given to `LineChart.set_series`, or None.

    `band` is `(lo, hi)` or `(x, lo, hi)`. With explicit x the band stands there. Without, it belongs
    to a series of the same length and takes that series' x: the first emphasised series with
    `len(lo)` points, else the first series of any kind with that many; with none (or no series at
    all) the band stands at positions 0..n-1, the category positions. `series` are the prepared
    dicts of `set_series` (keys "x", "emphasis")."""
    if band is None:
        return None
    parts = list(band)
    if len(parts) not in (2, 3):
        return None
    arrs = [np.asarray(a, dtype=float).ravel() for a in parts]
    if len(arrs) == 3:
        n = min(len(a) for a in arrs)
        if not n:
            return None
        return arrs[0][:n], arrs[1][:n], arrs[2][:n]
    lo, hi = arrs
    n = min(len(lo), len(hi))
    if not n:
        return None
    same = [s for s in series if len(s["x"]) == n]
    owner = next((s for s in same if s["emphasis"]), same[0] if same else None)
    x = owner["x"].copy() if owner is not None else np.arange(n, dtype=float)
    return x, lo[:n], hi[:n]


class LineChart(Chart):
    MAX_LEGEND = 12

    def __init__(self, master, width: int = 480, height: int = 320, **kw) -> None:
        self._series = []
        self._categories = None
        self._band = None
        self._right_home = None
        self._left_home = None
        self._hit_px = np.zeros(0)
        self._hit_py = np.zeros(0)
        self._hit_s = np.zeros(0, dtype=np.int64)
        self._hit_i = np.zeros(0, dtype=np.int64)
        self._colors = []
        self._yr_label = ""       # the right axis' title (`set_axis_labels(y_right=)`)
        self._yr_color = None     # its colour; None: the tick labels' colour
        self._x_whole = None      # the distinct x when every x is a whole number (and no categories)
        self._y_whole = False     # every left-axis value is a whole number (a count)
        Chart.__init__(self, master, width, height, **kw)

    # ------------------------------------------------------------------------------- public API

    def set_series(self, series: Sequence[LineSeries], categories: Optional[Sequence[str]] = None,
                   band: Optional[Tuple[Sequence[float], ...]] = None) -> None:
        """`band`: (lo, hi), drawn at the x of the series it belongs to (the first emphasised series
        of the same length, else the first series of that length, else positions 0..n-1); or
        (x, lo, hi) with explicit x. See `band_points`."""
        out = []
        for s in series or []:
            y = np.asarray(s.y, dtype=float).ravel()
            x = np.arange(len(y), dtype=float) if s.x is None else np.asarray(s.x, dtype=float).ravel()
            n = min(len(x), len(y))
            mk = getattr(s, "marker", None)
            if mk is not None and mk not in SYMBOLS:
                raise ValueError("marker must be one of %s, not %r" % (", ".join(SYMBOLS), mk))
            out.append({"name": str(s.name), "x": x[:n], "y": y[:n], "color": s.color,
                        "marker": mk, "msize": max(0.5, float(getattr(s, "marker_size", 3.5))),
                        "filled": bool(getattr(s, "filled", True)),
                        "line": bool(getattr(s, "line", True)),
                        "width": float(s.width or 1.0), "emphasis": bool(s.emphasis) or mk is not None,
                        "dashed": bool(s.dashed), "axis": "right" if s.axis == "right" else "left",
                        "keep": bool(getattr(s, "keep_in_legend", False)),
                        "plain": bool(getattr(s, "plain", False))})
        self._series = out
        self._categories = [str(c) for c in categories] if categories is not None else None
        self._band = band_points(band, out)
        self._compute_home()
        self._whole_axes()
        self._assign_colors()
        self._view = None
        self._state = "data"
        self.redraw()

    def set_axis_labels(self, x: str = "", y: str = "", y_right: str = "",
                        y_right_color: Optional[str] = None) -> None:
        """The axis titles. `y_right` titles the right-hand axis (drawn rotated beside its tick
        labels, in `y_right_color`, default the colour of those labels; its room is counted in the
        layout so the legend stands right of it). It shows only while a series is on the right axis."""
        self._yr_label = y_right or ""
        self._yr_color = y_right_color or None
        Chart.set_axis_labels(self, x, y)

    def set_emphasis(self, names: Sequence[str]) -> None:
        keep = set(str(n) for n in names)
        for s in self._series:
            s["emphasis"] = s["name"] in keep
        self._assign_colors()
        self.redraw()

    # ---------------------------------------------------------------------------------- helpers

    def _whole_axes(self):
        """Which axes hold only whole numbers: x (the number of wafers) ticks those values, a left
        axis of counts ticks whole steps. Category charts keep their category ticks."""
        xs = [s["x"][np.isfinite(s["y"])] for s in self._series]
        if self._band is not None:
            xs.append(self._band[0])
        xv = np.concatenate(xs) if xs else np.zeros(0)
        xv = xv[np.isfinite(xv)]
        self._x_whole = np.unique(xv) if self._categories is None and all_whole(xv) else None
        ys = [s["y"] for s in self._series if s["axis"] == "left"]
        if self._band is not None:
            ys += [self._band[1], self._band[2]]
        yv = np.concatenate(ys) if ys else np.zeros(0)
        self._y_whole = all_whole(yv)

    def _compute_home(self):
        xs, yl, yr = [], [], []
        for s in self._series:
            ok = np.isfinite(s["y"]) & np.isfinite(s["x"])
            if not ok.any():
                continue
            xs += [s["x"][ok].min(), s["x"][ok].max()]
            (yr if s["axis"] == "right" else yl).extend([s["y"][ok].min(), s["y"][ok].max()])
        if self._band is not None:
            bx, lo, hi = self._band
            for a in (lo, hi):
                ok = np.isfinite(a) & np.isfinite(bx)
                if ok.any():
                    yl += [a[ok].min(), a[ok].max()]
                    xs += [bx[ok].min(), bx[ok].max()]
        if not xs:
            self._left_home = None
            self._right_home = None
            return
        if self._categories is not None:
            xs += [0.0, float(len(self._categories) - 1)]
            xlo, xhi = min(xs) - 0.35, max(xs) + 0.35
        else:
            xlo, xhi = pad_range(min(xs), max(xs), 0.03)
        if not yl and yr:
            yl, yr = yr, []
            for s in self._series:
                s["axis"] = "left"
        ylo, yhi = pad_range(min(yl), max(yl), 0.06)
        self._left_home = (xlo, xhi, ylo, yhi)
        self._right_home = pad_range(min(yr), max(yr), 0.06) if yr else None

    def _assign_colors(self):
        emph = [s for s in self._series if s["emphasis"]]
        pal = categorical(max(1, len(emph)))
        k = 0
        for s in self._series:
            if s["emphasis"]:
                s["draw_color"] = s["color"] or pal[k]
                k += 1
            else:
                s["draw_color"] = s["color"] if s["plain"] and s["color"] else \
                    blend(s["color"], BG, 0.55) if s["color"] else PALE

    def _right_tr(self, tr):
        """The transform of the right-hand axis: the left view mapped linearly onto the right range."""
        if self._right_home is None or self._left_home is None:
            return None
        l0, l1 = self._left_home[2], self._left_home[3]
        r0, r1 = self._right_home
        k = (r1 - r0) / ((l1 - l0) or 1.0)
        return Transform(tr.rect, (tr.xlo, tr.xhi, r0 + (tr.ylo - l0) * k, r0 + (tr.yhi - l0) * k))

    # ------------------------------------------------------------------------------------ hooks

    def _has_data(self):
        return self._left_home is not None

    def _clear_data(self):
        self._series = []
        self._categories = None
        self._band = None
        self._left_home = None
        self._right_home = None
        self._x_whole = None
        self._y_whole = False

    def _home_view(self):
        return self._left_home or (0.0, 1.0, 0.0, 1.0)

    def _legend_entries(self):
        return [self._entry(s) for s in self._series if s["emphasis"]]

    @staticmethod
    def _entry(s):
        """A legend entry: (name, colour, dashed), and for a marker series the 4th and 5th fields
        "mark" and (shape, size, filled, has_line) so the swatch shows the same symbol."""
        if s["marker"] is None:
            return (s["name"], s["draw_color"], s["dashed"])
        return (s["name"], s["draw_color"], s["dashed"], "mark",
                (s["marker"], s["msize"], s["filled"], s["line"]))

    def _legend_pick(self, fit):
        """The `fit` entries shown when the legend is cut: every kept series first (`keep_in_legend`),
        then the others in order; listed in the series' order."""
        listed = [s for s in self._series if s["emphasis"]]
        if fit >= len(listed):
            chosen = listed
        else:
            kept = [i for i, s in enumerate(listed) if s["keep"]][:fit]
            rest = [i for i, s in enumerate(listed) if not s["keep"]][:fit - len(kept)]
            chosen = [listed[i] for i in sorted(kept + rest)]
        return [self._entry(s) for s in chosen]

    def _right_axis_width(self, p):
        """The room right of the plot: the tick labels, and the right axis' title when it has one."""
        if self._right_home is None:
            return 0
        lo, hi = self._right_home
        labels = self._numeric_ticks(p, lo, hi, 300 * p.k, horizontal=False)
        room = int(max([p.text_width(t) for _, t in labels] or [0]) + 12 * p.k)
        if self._yr_label:
            room += int(p.text_height(LABEL_PX) + 4 * p.k)
        return room

    def _legend_shown(self, p, w):
        """The legend stands right of the plot (else under it, or given way: `_legend_plan`)."""
        plan = self._legend_plan(p, w)
        return plan is not None and plan["place"] == "right"

    # the legend is drawn by the base outside the plot: right of the right axis, or under the plot
    # on a narrow canvas (W5-plot-outside, D-47)
    _legend_kind = "line"

    def _legend_all(self):
        return self._legend_entries()

    def _legend_x0(self, p, tr):
        return tr.x1 + self._right_axis_width(p) + 12 * p.k

    def _margins_extra(self, p, w, h):
        return 0, 0, self._right_axis_width(p), 0

    def _ticks_x(self, p, tr):
        if self._categories is not None:
            return self._category_ticks(p, tr, self._categories, horizontal=True)
        if self._x_whole is not None:
            return self._whole_ticks(p, tr.xlo, tr.xhi, tr.x1 - tr.x0, True, self._x_whole)
        return Chart._ticks_x(self, p, tr)

    def _ticks_y(self, p, tr):
        if self._y_whole:
            return self._whole_ticks(p, tr.ylo, tr.yhi, tr.y1 - tr.y0, False)
        return Chart._ticks_y(self, p, tr)

    def _draw_plot(self, p, tr):
        tr2 = self._right_tr(tr)
        if self._band is not None:
            bx, lo, hi = self._band
            ok = np.isfinite(lo) & np.isfinite(hi) & np.isfinite(bx)
            for a, b in finite_runs(ok):
                if b - a < 2:
                    continue
                X = tr.px(bx[a:b])
                top = np.column_stack([X, tr.py(hi[a:b])]).ravel().tolist()
                bot = np.column_stack([X[::-1], tr.py(lo[a:b][::-1])]).ravel().tolist()
                p.polygon(top + bot, fill=BAND)
        hp, hq, hs, hi_ = [], [], [], []
        pale = [i for i, s in enumerate(self._series) if not s["emphasis"]]
        loose = [i for i in pale if not self._series[i]["plain"]]    # a plain line is no part of a crowd
        # Tk paints a line wider than one pixel through a slow pen: 50 lines of 600 points take 15 ms
        # at 1 px and 240 to 470 ms at 1.5 to 3.5 px. A crowd of context lines therefore stays one
        # screen pixel wide at every factor (on export too, so the PNG matches); the emphasised ones grow.
        crowd = sum(len(self._series[i]["x"]) for i in loose) > CROWD_VERTICES
        order = pale + [i for i, s in enumerate(self._series) if s["emphasis"]]
        for k, si in enumerate(order):
            if k == len(pale):
                self._draw_band_edges(p, tr)
            s = self._series[si]
            t = tr2 if (s["axis"] == "right" and tr2 is not None) else tr
            X = t.px(s["x"])
            Y = t.py(s["y"])
            ok = np.isfinite(X) & np.isfinite(Y)
            # pixels between neighbouring points: 600 positions leave about one
            gaps = np.abs(np.diff(X[ok])) if ok.sum() >= 2 else np.zeros(0)
            spread = float(np.median(gaps)) if len(gaps) else 99.0 * p.k
            if s["emphasis"]:
                width = max(2.2, s["width"] * 2.0) if spread >= 3 * p.k else max(1.5, s["width"] * 1.3)
            elif crowd and p.k > 1.0 and not s["plain"]:
                width = min(s["width"], 1.0) / p.k
            else:
                width = s["width"]
            color = s["draw_color"]
            for a, b in (finite_runs(ok) if s["line"] else []):
                if b - a >= 2:
                    p.line(np.column_stack([X[a:b], Y[a:b]]).ravel().tolist(), color, width,
                           dash=s["dashed"])
                else:
                    p.oval(float(X[a]), float(Y[a]), max(1.5, width) * p.k, fill=color)
            if s["marker"] is not None:
                idx = np.nonzero(ok)[0]
                p.marks(X[idx].tolist(), Y[idx].tolist(), s["marker"], s["msize"] * p.k, color, s["filled"])
            elif s["emphasis"]:
                idx = np.nonzero(ok)[0]
                # markers only where they stand apart, never wider than half the gap between them
                if spread >= 7 * p.k and len(idx) <= 400:
                    mr = min(3.2 * p.k, 0.5 * spread)
                    p.ovals(X[idx].tolist(), Y[idx].tolist(), mr, [color] * len(idx), BG, 1.0)
            if p.is_canvas:
                idx = np.nonzero(ok)[0]
                hp.append(X[idx])
                hq.append(Y[idx])
                hs.append(np.full(len(idx), si, dtype=np.int64))
                hi_.append(idx.astype(np.int64))
        if len(pale) == len(order):
            self._draw_band_edges(p, tr)
        if p.is_canvas:
            if hp:
                self._hit_px = np.concatenate(hp)
                self._hit_py = np.concatenate(hq)
                self._hit_s = np.concatenate(hs)
                self._hit_i = np.concatenate(hi_)
            else:
                self._hit_px = self._hit_py = np.zeros(0)
                self._hit_s = self._hit_i = np.zeros(0, dtype=np.int64)

    def _draw_band_edges(self, p, tr):
        """The band's two edges over the pale lines, which would otherwise hide its fill."""
        if self._band is None:
            return
        bx, lo, hi = self._band
        X = tr.px(bx)
        for a in (lo, hi):
            Y = tr.py(a)
            for s, e in finite_runs(np.isfinite(Y) & np.isfinite(X)):
                if e - s >= 2:
                    p.line(np.column_stack([X[s:e], Y[s:e]]).ravel().tolist(), BAND_EDGE, 1.3, dash=True)

    def _draw_decor(self, p, tr, w, h):
        tr2 = self._right_tr(tr)
        if tr2 is not None:
            labels = self._numeric_ticks(p, tr2.ylo, tr2.yhi, tr.y1 - tr.y0, horizontal=False)
            rcol = next((s["draw_color"] for s in self._series if s["axis"] == "right" and s["emphasis"]),
                        MUTED)
            with drawing(p, KIND_AXIS):
                p.line([tr.x1, tr.y0, tr.x1, tr.y1], AXIS, 1)
                drawn = 0.0
                for v, t in labels:
                    Y = tr2.py(v)
                    p.line([tr.x1, Y, tr.x1 + 4 * p.k, Y], AXIS, 1)
                    p.text(tr.x1 + 6 * p.k, Y, t, anchor="w", color=rcol, size=TICK_PX)
                    drawn = max(drawn, p.text_width(t, TICK_PX))
                if self._yr_label:
                    # 4 k past the widest tick label drawn, as the left title stands from its labels
                    lh = p.text_height(LABEL_PX)
                    title = truncate_words(p, self._yr_label, tr.y1 - tr.y0, LABEL_PX)
                    if title:
                        p.text(tr.x1 + 6 * p.k + drawn + 4 * p.k + lh / 2, (tr.y0 + tr.y1) / 2, title,
                               anchor="center", color=self._yr_color or rcol, size=LABEL_PX, angle=90)

    def _hit(self, x, y):
        if not len(self._hit_px):
            return None
        d2 = (self._hit_px - x) ** 2 + (self._hit_py - y) ** 2
        k = int(np.argmin(d2))
        if d2[k] > (8.0 * self._k) ** 2:
            return None
        return (self._series[int(self._hit_s[k])]["name"], int(self._hit_i[k]))

    def _find(self, payload):
        name, i = payload
        for s in self._series:
            if s["name"] == name and 0 <= i < len(s["y"]):
                return s
        return None

    def _mark_xy(self, payload):
        s = self._find(payload)
        if s is None or self._tr is None:
            return None
        t = self._right_tr(self._tr) if s["axis"] == "right" else self._tr
        t = t or self._tr
        return t.px(s["x"][payload[1]]), t.py(s["y"][payload[1]])

    def _draw_hover(self, p, tr, payload):
        s = self._find(payload)
        if s is None or s["emphasis"]:
            return
        t = (self._right_tr(tr) if s["axis"] == "right" else tr) or tr
        X, Y = t.px(s["x"]), t.py(s["y"])
        ok = np.isfinite(X) & np.isfinite(Y)
        for a, b in finite_runs(ok):
            if b - a >= 2:
                coords = np.column_stack([np.clip(X[a:b], tr.x0, tr.x1), np.clip(Y[a:b], tr.y0, tr.y1)])
                p.line(coords.ravel().tolist(), "#3d4a57", 1.8, dash=s["dashed"])   # width scaled by p

    def _tip_text(self, payload):
        s = self._find(payload)
        if s is None:
            return ""
        i = payload[1]
        if self._categories is not None and 0 <= int(round(s["x"][i])) < len(self._categories) \
                and float(s["x"][i]).is_integer():
            where = self._categories[int(s["x"][i])]
        else:
            where = "%s %s" % (self._xlabel or "x", fmt_value(s["x"][i]))
        side = " (right axis)" if s["axis"] == "right" and self._right_home is not None else ""
        return "%s\n%s: %s%s" % (s["name"], where, fmt_value(s["y"][i]), side)
