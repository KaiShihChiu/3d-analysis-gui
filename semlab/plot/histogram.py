"""`Histogram`: counts of values in equal bins and one vertical marker line with its label (the
observed R2 against the shuffled ones of a permutation test, decision D-14). The x range takes in the
marker, so the line and its label stay inside the plot wherever the marker lies: inside the bins, at
an edge, or far outside them."""
import math
from typing import Optional

import numpy as np

from .core import ACCENT, BG, HILITE, SMALL_PX, Chart, fmt_value, pad_range
from .wafermap import int_ticks

MARKER_COLOR = "#D55E00"
BAR_COLOR = ACCENT


def histogram_bins(values, bins: int = 30):
    """(counts, edges) of the finite values in `bins` equal bins; a single value gets a bin of
    width 1 around it; no finite value gives empty arrays."""
    a = np.asarray(values, dtype=float).ravel()
    a = a[np.isfinite(a)]
    if not len(a):
        return np.zeros(0, np.int64), np.zeros(0)
    bins = max(1, int(bins))
    lo, hi = float(a.min()), float(a.max())
    if hi <= lo:
        lo, hi = lo - 0.5, hi + 0.5
    counts, edges = np.histogram(a, bins=bins, range=(lo, hi))
    return counts.astype(np.int64), edges


def marker_label_side(marker_px: float, x0: float, x1: float, label_w: float, gap: float = 6.0) -> str:
    """'w' (label right of the line) or 'e' (left of it): the side with room, else the wider one."""
    right, left = x1 - marker_px - gap, marker_px - x0 - gap
    if right >= label_w:
        return "w"
    if left >= label_w:
        return "e"
    return "w" if right >= left else "e"


class Histogram(Chart):
    _zoomable = False
    _pan_axes = ""

    def __init__(self, master, width: int = 480, height: int = 320, **kw) -> None:
        self._counts = np.zeros(0, np.int64)
        self._edges = np.zeros(0)
        self._n = 0
        self._marker = None
        self._marker_label = ""
        self._unit = ""
        self._selected = None
        Chart.__init__(self, master, width, height, **kw)

    # ------------------------------------------------------------------------------- public API

    def set_data(self, values, bins: int = 30, marker: Optional[float] = None,
                 marker_label: str = "", unit: str = "") -> None:
        self._counts, self._edges = histogram_bins(values, bins)
        self._n = int(self._counts.sum())
        m = None if marker is None else float(marker)
        self._marker = m if m is not None and math.isfinite(m) else None
        self._marker_label = marker_label or ""
        self._unit = unit or ""
        self._selected = None
        self._view = None
        self._state = "data"
        self.redraw()

    # ------------------------------------------------------------------------------------ hooks

    def _has_data(self):
        return len(self._counts) > 0

    def _clear_data(self):
        self._counts, self._edges, self._n, self._marker, self._selected = \
            np.zeros(0, np.int64), np.zeros(0), 0, None, None

    def _home_view(self):
        if not len(self._counts):
            return 0.0, 1.0, 0.0, 1.0
        lo, hi = float(self._edges[0]), float(self._edges[-1])
        if self._marker is not None:
            lo, hi = min(lo, self._marker), max(hi, self._marker)
        lo, hi = pad_range(lo, hi, 0.04)
        top = float(self._counts.max()) or 1.0
        return lo, hi, 0.0, top

    def _fit_view(self, view, rect):
        # headroom over the tallest bar for the marker label
        xlo, xhi, ylo, yhi = view
        h = max(20.0, rect[3] - rect[1])
        room = (26.0 if self._marker is not None else 8.0) * self._k
        return xlo, xhi, 0.0, yhi * h / max(h * 0.5, h - room)

    def _grid_x(self):
        return False

    def _ticks_y(self, p, tr):
        return int_ticks(0.0, tr.yhi, tr.y1 - tr.y0, 28.0 * p.k)

    def _bar_box(self, tr, i):
        return tr.px(float(self._edges[i])), tr.py(float(self._counts[i])), \
            tr.px(float(self._edges[i + 1])), tr.py(0.0)

    def _draw_plot(self, p, tr):
        nb = len(self._counts)
        bw = abs(tr.sx) * (self._edges[1] - self._edges[0]) if nb else 0
        g = p.k if bw >= 4 * p.k else 0.0
        boxes = []
        for i in range(nb):
            if self._counts[i] <= 0:
                continue
            a, b, c, d = self._bar_box(tr, i)
            boxes.append((a + g / 2, b, c - g / 2, d))
        p.rects(boxes, [BAR_COLOR] * len(boxes))
        p.line([tr.x0, tr.py(0.0), tr.x1, tr.py(0.0)], "#4d4d4d", 1.0, capstyle="butt")

    def _marker_text(self):
        if self._marker is None:
            return ""
        unit = (" " + self._unit) if self._unit else ""
        return self._marker_label or (fmt_value(self._marker) + unit)

    def _draw_decor(self, p, tr, w, h):
        if self._marker is None:
            return
        k = p.k
        X = tr.px(self._marker)
        X = min(max(X, tr.x0 + 1.5 * k), tr.x1 - 1.5 * k)
        p.line([X, tr.y0 + 2 * k, X, tr.y1], MARKER_COLOR, 2.0, capstyle="butt")
        text = self._marker_text()
        tw = p.text_width(text, SMALL_PX, True)
        th = p.text_height(SMALL_PX)
        room = tr.x1 - tr.x0 - 6 * k
        if tw > room:
            # wider than the plot (a small chart at a large factor): one part per line, split where
            # the label leaves wide spaces; a part wider than the plot is left out, as a text beside
            # a mark is whole or absent ("40.1..." would read as another number; the tip has it)
            parts = [s.strip() for s in text.split("   ") if s.strip()] or [text]
            parts = [s for s in parts if p.text_width(s, SMALL_PX, True) <= room]
            if not parts:
                return
            text = "\n".join(parts)
            tw = max(p.text_width(s, SMALL_PX, True) for s in parts)
            th = th * len(parts)
        side = marker_label_side(X, tr.x0, tr.x1, tw, 6.0 * k)
        lx = X + 6 * k if side == "w" else X - 6 * k - tw
        lx = min(max(lx, tr.x0 + 3 * k), tr.x1 - 3 * k - tw)
        y = tr.y0 + 4 * k
        p.rect(lx - 3 * k, y - k, lx + tw + 3 * k, y + th + k, fill=BG)
        p.text(lx, y, text, anchor="nw", color=MARKER_COLOR, size=SMALL_PX, bold=True)

    def _draw_overlay(self, p, tr):
        i = self._selected
        if i is None or not (0 <= i < len(self._counts)):
            return
        a, b, c, d = self._bar_box(tr, i)
        p.rect(a, min(b, d - 2 * p.k), c, d, outline=HILITE, width=2)

    def _hit(self, x, y):
        tr = self._tr
        if tr is None or not tr.inside(x, y) or not len(self._counts):
            return None
        v = tr.dx(x)
        i = int(np.searchsorted(self._edges, v, side="right")) - 1
        if v == self._edges[-1]:
            i = len(self._counts) - 1
        if 0 <= i < len(self._counts):
            return i
        return None

    def _draw_hover(self, p, tr, i):
        a, b, c, d = self._bar_box(tr, i)
        p.rect(a, min(b, d - 2 * p.k), c, d, outline="#333333", width=1.5)

    def _tip_text(self, i):
        unit = (" " + self._unit) if self._unit else ""
        lo, hi = float(self._edges[i]), float(self._edges[i + 1])
        return "%s to %s%s\ncount: %d of %d" % (fmt_value(lo), fmt_value(hi), unit,
                                                int(self._counts[i]), self._n)

    def _on_pick(self, i):
        self._selected = i
