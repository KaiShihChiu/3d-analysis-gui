"""The shared part of the charts with one slot per category (`BoxChart`, `BarChart`): a window of
categories that scrolls by dragging or by the wheel when there are more than fit."""
import math

from .core import AXIS, KIND_NOTE, MUTED, OUT_NOTE, SMALL_PX, Chart, drawing


class CategoryChart(Chart):
    _zoomable = False
    _wheel_scrolls = True
    SLOT_MIN = 40.0     # pixels per category below which the chart scrolls
    SLOT_MAX = 1e9      # pixels per category above which the slots stop growing

    def __init__(self, master, width=480, height=320, **kw):
        self._n_cat = 0
        self._cat_horizontal = True   # categories along x
        Chart.__init__(self, master, width, height, **kw)

    def _value_range(self, rect):
        """(lo, hi) of the value axis for a plot rectangle; always derived from the data."""
        return 0.0, 1.0

    def _cat_len(self, rect):
        return (rect[2] - rect[0]) if self._cat_horizontal else (rect[3] - rect[1])

    def _n_visible(self, rect):
        length = max(1.0, self._cat_len(rect))
        # a hair of tolerance: a plot of exactly 3 slots (`BarChart._min_plot`) holds 3, not 2.999
        nvis = max(1, int(length / (self.SLOT_MIN * self._k) + 1e-6))
        return nvis

    def _window(self, lo_req, rect):
        """(lo, hi) of the category axis: a window of whole slots starting near `lo_req`. Slot sizes
        are reference pixels times the chart's factor."""
        n = self._n_cat
        nvis = self._n_visible(rect)
        length = max(1.0, self._cat_len(rect))
        span = max(float(min(n, nvis)), length / (self.SLOT_MAX * self._k))
        if n <= nvis:
            return -0.5, -0.5 + span
        lo = min(max(-0.5, lo_req), n - 0.5 - nvis)
        lo = math.floor(lo + 0.5) - 0.5
        return lo, lo + nvis

    def _home_view(self):
        return (-0.5, self._n_cat - 0.5, 0.0, 1.0) if self._cat_horizontal else \
            (0.0, 1.0, -0.5, self._n_cat - 0.5)

    def _fit_view(self, view, rect):
        vlo, vhi = self._value_range(rect)
        if self._cat_horizontal:
            lo, hi = self._window(view[0], rect)
            return lo, hi, vlo, vhi
        lo, hi = self._window(view[2], rect)
        return vlo, vhi, lo, hi

    def _clamp_view(self, view):
        xlo, xhi, ylo, yhi = view
        n = self._n_cat
        if self._cat_horizontal:
            span = xhi - xlo
            xlo = min(max(-0.5, xlo), max(-0.5, n - 0.5 - span))
            return xlo, xlo + span, ylo, yhi
        span = yhi - ylo
        ylo = min(max(-0.5, ylo), max(-0.5, n - 0.5 - span))
        return xlo, xhi, ylo, ylo + span

    def _first_visible(self, tr):
        lo = tr.xlo if self._cat_horizontal else tr.ylo
        hi = tr.xhi if self._cat_horizontal else tr.yhi
        return max(0, int(math.ceil(lo))), min(self._n_cat - 1, int(math.floor(hi)))

    def _scroll_into_view(self, index):
        tr = self._tr
        if tr is None:
            return
        first, last = self._first_visible(tr)
        if first <= index <= last:
            return
        xlo, xhi, ylo, yhi = tr.view
        if self._cat_horizontal:
            span = xhi - xlo
            lo = index - 0.5 if index < first else index + 0.5 - span
            self._view = self._clamp_view((lo, lo + span, ylo, yhi))
        else:
            span = yhi - ylo
            lo = index - 0.5 if index < first else index + 0.5 - span
            self._view = self._clamp_view((xlo, xhi, lo, lo + span))

    def _draw_scroll_hint(self, p, tr):
        """Above the plot (or right of it, for horizontal bars): where the window of slots is."""
        first, last = self._first_visible(tr)
        n = self._n_cat
        shown = last - first + 1
        if n <= 0 or shown >= n:
            return
        with drawing(p, KIND_NOTE):
            self._draw_scroll_items(p, tr, first, last, n)
        self._said_outside(p, OUT_NOTE)

    def _draw_scroll_items(self, p, tr, first, last, n):
        k = p.k
        # whole or shorter, above the plot's own width (left of it stand the row names: W5-plot-
        # outside found "1-28 of 600 (drag...)" over "Fold 1"): the hint, else the range alone, else none
        room = tr.x1 - tr.x0
        text = ""
        for t in ("%d-%d of %d  (drag or wheel to scroll)" % (first + 1, last + 1, n),
                  "%d-%d of %d" % (first + 1, last + 1, n)):
            if p.text_width(t, SMALL_PX - 1) <= room:
                text = t
                break
        if self._cat_horizontal:
            y = tr.y0 - 5 * k
            p.line([tr.x0, y, tr.x1, y], "#e3e3e3", 3, capstyle="butt")
            a = tr.x0 + (tr.x1 - tr.x0) * first / n
            b = tr.x0 + (tr.x1 - tr.x0) * (last + 1) / n
            p.line([a, y, b, y], AXIS, 3, capstyle="butt")
            if text:
                p.text(tr.x1, y - 4 * k, text, anchor="se", color=MUTED, size=SMALL_PX - 1)
        else:
            x = tr.x1 + 5 * k
            p.line([x, tr.y0, x, tr.y1], "#e3e3e3", 3, capstyle="butt")
            a = tr.y0 + (tr.y1 - tr.y0) * first / n
            b = tr.y0 + (tr.y1 - tr.y0) * (last + 1) / n
            p.line([x, a, x, b], AXIS, 3, capstyle="butt")
            if text:
                p.text(tr.x1, tr.y0 - 4 * k, text, anchor="se", color=MUTED, size=SMALL_PX - 1)
