"""`BarChart`: horizontal or vertical bars from a zero line, negative values the other way, value
labels, an optional secondary 0..1 marker per bar, scrolling when there are more bars than fit."""
import math
from typing import Optional, Sequence

import numpy as np

from .core import (HILITE, KIND_AXIS, KIND_NOTE, KIND_VALUE, LABEL_PX, MUTED, SMALL_PX, TEXT, TICK_PX, drawing,
                   fmt_value)
from .ticks import all_whole
from ._category import CategoryChart

POSITIVE = "#0072B2"
NEGATIVE = "#D55E00"
TRACK = "#e4e4e4"
MARKER = "#4d4d4d"
SHARE_W = 66          # reference pixels of the share column beside horizontal bars
BAR_MIN = 60          # reference pixels the bars keep beside their value labels, else no labels
BAR_TOO_SMALL = 32    # reference pixels of bar length below which the chart says "Too small"
MIN_BARS = 3          # bars in view (all, when fewer) for the chart to count as drawn


class BarChart(CategoryChart):
    SLOT_MAX = 44.0

    def __init__(self, master, width: int = 480, height: int = 320, **kw) -> None:
        self._labels = []
        self._values = np.zeros(0)
        self._colors = None
        self._secondary = None
        self._fmt = "{:.3g}"
        self._texts = []
        self._selected = None
        self._pad_pos = 0.0
        self._pad_neg = 0.0
        CategoryChart.__init__(self, master, width, height, **kw)
        self._set_orientation(True)

    def _set_orientation(self, horizontal):
        self._horizontal = bool(horizontal)
        self._cat_horizontal = not self._horizontal
        self._y_down = self._horizontal
        self._pan_axes = "y" if self._horizontal else "x"
        self.SLOT_MIN = 20.0 if self._horizontal else 28.0

    # ------------------------------------------------------------------------------- public API

    def set_data(self, labels: Sequence[str], values: Sequence[float],
                 colors: Optional[Sequence[str]] = None, horizontal: bool = True,
                 secondary: Optional[Sequence[float]] = None, value_format: str = "{:.3g}") -> None:
        labels = [str(v) for v in labels]
        vals = np.asarray(values, dtype=float).ravel()
        n = min(len(labels), len(vals))
        self._labels = labels[:n]
        self._values = vals[:n]
        self._colors = list(colors)[:n] if colors is not None else None
        self._secondary = (np.clip(np.asarray(secondary, dtype=float).ravel()[:n], 0.0, 1.0)
                           if secondary is not None else None)
        self._fmt = value_format or "{:.3g}"
        self._texts = [self._format(v) for v in self._values.tolist()]
        self._n_cat = n
        self._set_orientation(horizontal)
        f = self._font(TICK_PX)
        pos = [self._text_width(t) for t, v in zip(self._texts, self._values) if not (v < 0)]
        neg = [self._text_width(t) for t, v in zip(self._texts, self._values) if v < 0]
        if self._horizontal:
            self._pad_pos = (max(pos) + 8) if pos else 0.0
            self._pad_neg = (max(neg) + 8) if neg else 0.0
        else:
            th = f.metrics("linespace") + 4
            self._pad_pos = th if pos else 0.0
            self._pad_neg = th if neg else 0.0
        self._selected = None
        self._view = None
        self._state = "data"
        self.redraw()

    def set_selected(self, index: Optional[int]) -> None:
        self._selected = None if index is None else int(index)
        if self._selected is not None and self._tr is not None and 0 <= self._selected < self._n_cat:
            before = self._tr.view
            self._scroll_into_view(self._selected)
            if self._view is not None and self._view != before:
                self.redraw()
                return
        self._paint_overlay()

    # ------------------------------------------------------------------------------------ hooks

    def _format(self, v):
        if not math.isfinite(v):
            return "n/a"
        try:
            s = self._fmt.format(v)
        except (ValueError, IndexError, KeyError):
            s = fmt_value(v)
        if s.startswith("-") and s[1:].replace("0", "").replace(".", "").strip() == "":
            s = s[1:]   # "-0.00" for a value that rounds to zero
        return s

    def _has_data(self):
        return self._n_cat > 0

    def _clear_data(self):
        self._labels, self._values, self._n_cat, self._selected = [], np.zeros(0), 0, None
        self._secondary = None

    def _pads(self):
        """(pad for positive labels, pad for negative labels) in pixels at the chart's factor."""
        f = self._k     # the pads were measured at the reference size
        return self._pad_pos * f, self._pad_neg * f

    def _labels_fit(self, length):
        """Value labels are drawn only when the bars keep `BAR_MIN` pixels beside their pads;
        otherwise none (the hover has the value): the bars come before their numbers."""
        pos, neg = self._pads()
        return length - pos - neg - 4 * self._k >= BAR_MIN * self._k

    def _share_shown(self, p, w):
        """The share column beside horizontal bars, only when the bars and their labels keep their
        room with it (it comes last: category labels, bars, value labels, then the share)."""
        if self._secondary is None or not self._horizontal:
            return self._secondary is not None
        k = p.k
        longest = max(self._labels, key=len) if self._labels else ""
        lw = min(p.text_width(longest, TICK_PX), w * 0.4)
        ylab = p.text_height(LABEL_PX) + 4 * k if self._ylabel else 0
        plot = w - 10 * k - ylab - lw - 8 * k - 16 * k - SHARE_W * k
        return self._labels_fit(plot)

    def _min_plot(self, p):
        """A bar chart is drawn when `MIN_BARS` bars (all, when fewer) stand in view at once: one
        bar of six that scrolls is no chart. Below that the chart draws at a smaller factor
        (`_fit_scale`), and says "Too small" only when they do not fit even at the display's."""
        slots = min(self._n_cat, MIN_BARS) * self.SLOT_MIN * p.k
        if self._horizontal:
            return BAR_TOO_SMALL * p.k, max(10 * p.k, slots)
        return max(10 * p.k, slots), BAR_TOO_SMALL * p.k

    def _value_range(self, rect):
        v = self._values[np.isfinite(self._values)]
        lo = min(0.0, float(v.min())) if len(v) else 0.0
        hi = max(0.0, float(v.max())) if len(v) else 1.0
        if hi == lo:
            hi = lo + 1.0
        length = (rect[2] - rect[0]) if self._horizontal else (rect[3] - rect[1])
        f = self._k
        pad_pos, pad_neg = self._pads() if self._labels_fit(length) else (0.0, 0.0)
        pad_pos = pad_pos if hi > 0 else 0.0
        pad_neg = pad_neg if lo < 0 else 0.0
        usable = max(length * 0.4, length - pad_pos - pad_neg - 4 * f)
        k = (hi - lo) / usable   # data units per pixel
        return lo - (pad_neg + 2 * f) * k, hi + (pad_pos + 2 * f) * k

    def _grid_x(self):
        return self._horizontal

    def _grid_y(self):
        return not self._horizontal

    def _ticks_x(self, p, tr):
        if self._horizontal:
            if all_whole(self._values):     # counts: whole steps, never a half
                return self._whole_ticks(p, tr.xlo, tr.xhi, tr.x1 - tr.x0, True)
            return CategoryChart._ticks_x(self, p, tr)
        return self._category_ticks(p, tr, self._labels, horizontal=True)

    def _ticks_y(self, p, tr):
        if self._horizontal:
            return self._category_ticks(p, tr, self._labels, horizontal=False)
        if all_whole(self._values):
            return self._whole_ticks(p, tr.ylo, tr.yhi, tr.y1 - tr.y0, False)
        return CategoryChart._ticks_y(self, p, tr)

    def _margins_extra(self, p, w, h):
        top = 14 * p.k
        right = 0
        if self._share_shown(p, w):
            if self._horizontal:
                right = SHARE_W * p.k
            else:
                top += 12 * p.k
        return 0, top, right, 0

    def _bar_color(self, i):
        if self._colors is not None and i < len(self._colors) and self._colors[i]:
            return self._colors[i]
        return NEGATIVE if self._values[i] < 0 else POSITIVE

    def _bar_box(self, tr, i):
        v = float(self._values[i])
        if self._horizontal:
            Y = tr.py(float(i))
            half = min(0.36 * tr.sy, 13.0 * self._k)
            return tr.px(0.0), Y - half, tr.px(v), Y + half
        X = tr.px(float(i))
        half = min(0.36 * tr.sx, 18.0 * self._k)
        return X - half, tr.py(v), X + half, tr.py(0.0)

    def _draw_plot(self, p, tr):
        first, last = self._first_visible(tr)
        for i in range(first, last + 1):
            v = float(self._values[i])
            if not math.isfinite(v):
                continue
            x0, y0, x1, y1 = self._bar_box(tr, i)
            p.rect(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1), fill=self._bar_color(i))
        with drawing(p, KIND_AXIS):     # the zero line
            if self._horizontal:
                X = tr.px(0.0)
                p.line([X, tr.y0, X, tr.y1], "#4d4d4d", 1.2, capstyle="butt")
            else:
                Y = tr.py(0.0)
                p.line([tr.x0, Y, tr.x1, Y], "#4d4d4d", 1.2, capstyle="butt")
        length = (tr.x1 - tr.x0) if self._horizontal else (tr.y1 - tr.y0)
        if not self._labels_fit(length):
            return
        with drawing(p, KIND_VALUE):    # each bar's value at its end: part of its mark (D-47)
            self._draw_values(p, tr, first, last)

    def _draw_values(self, p, tr, first, last):
        k = p.k
        th = p.text_height(TICK_PX)
        for i in range(first, last + 1):
            # a value label is drawn whole inside the plot or not at all: "-1.24" cut to ".24" by
            # the margin mask would read as another number; the hover tip always has the value
            v = float(self._values[i])
            text = self._texts[i]
            tw = p.text_width(text, TICK_PX)
            color = TEXT if math.isfinite(v) else MUTED
            if self._horizontal:
                Y = tr.py(float(i))
                end = tr.px(v) if math.isfinite(v) else tr.px(0.0)
                if v < 0:
                    if end - 4 * k - tw >= tr.x0:
                        p.text(end - 4 * k, Y, text, anchor="e", color=TEXT, size=TICK_PX)
                elif end + 4 * k + tw <= tr.x1:
                    p.text(end + 4 * k, Y, text, anchor="w", color=color, size=TICK_PX)
            else:
                X = tr.px(float(i))
                if tw > abs(tr.sx) - 2 * k or X - tw / 2 < tr.x0 or X + tw / 2 > tr.x1:
                    continue
                end = tr.py(v) if math.isfinite(v) else tr.py(0.0)
                if v < 0:
                    if end + 2 * k + th <= tr.y1:
                        p.text(X, end + 2 * k, text, anchor="n", color=TEXT, size=TICK_PX)
                elif end - 2 * k - th >= tr.y0:
                    p.text(X, end - 2 * k, text, anchor="s", color=color, size=TICK_PX)

    def _draw_decor(self, p, tr, w, h):
        with drawing(p, KIND_NOTE):     # the share column: right of the plot, or above it
            self._draw_share(p, tr, w)
        self._draw_scroll_hint(p, tr)

    def _draw_share(self, p, tr, w):
        k = p.k
        if self._share_shown(p, w):
            first, last = self._first_visible(tr)
            for i in range(first, last + 1):
                s = float(self._secondary[i])
                if not math.isfinite(s):
                    continue
                if self._horizontal:
                    Y = tr.py(float(i))
                    if not (tr.y0 <= Y <= tr.y1):
                        continue
                    x = tr.x1 + 12 * k
                    p.rect(x, Y - 2.5 * k, x + 34 * k, Y + 2.5 * k, fill=TRACK)
                    p.rect(x, Y - 2.5 * k, x + 34 * k * s, Y + 2.5 * k, fill=MARKER)
                    p.text(x + 38 * k, Y, "%d%%" % int(round(s * 100)), anchor="w", color=MUTED,
                           size=SMALL_PX - 1)
                else:
                    X = tr.px(float(i))
                    if not (tr.x0 <= X <= tr.x1):
                        continue
                    half = min(0.36 * tr.sx, 18.0 * k)
                    y = tr.y0 - 8 * k
                    p.rect(X - half, y - 2.5 * k, X + half, y + 2.5 * k, fill=TRACK)
                    p.rect(X - half, y - 2.5 * k, X - half + 2 * half * s, y + 2.5 * k, fill=MARKER)

    def _draw_overlay(self, p, tr):
        i = self._selected
        if i is None or not (0 <= i < self._n_cat):
            return
        first, last = self._first_visible(tr)
        if not (first <= i <= last):
            return
        v = float(self._values[i])
        k = p.k
        if self._horizontal:
            Y = tr.py(float(i))
            half = min(0.5 * tr.sy, 16.0 * k)
            p.rect(tr.x0 + k, Y - half, tr.x1 - k, Y + half, outline=HILITE, width=1.5)
        else:
            X = tr.px(float(i))
            half = min(0.5 * tr.sx, 22.0 * k)
            p.rect(X - half, tr.y0 + k, X + half, tr.y1 - k, outline=HILITE, width=1.5)

    def _hit(self, x, y):
        tr = self._tr
        if tr is None:
            return None
        if self._horizontal:
            if not (tr.y0 <= y <= tr.y1) or x > tr.x1 + 70 * self._k:
                return None
            i = int(round(tr.dy(y)))
        else:
            if not (tr.x0 <= x <= tr.x1) or y < tr.y0 - 14 * self._k:
                return None
            i = int(round(tr.dx(x)))
        if 0 <= i < self._n_cat:
            return i
        return None

    def _tip_text(self, i):
        lines = [self._labels[i], "value: %s" % fmt_value(self._values[i])]
        if self._secondary is not None and math.isfinite(self._secondary[i]):
            lines.append("share: %d%%" % int(round(self._secondary[i] * 100)))
        return "\n".join(lines)

    def _on_pick(self, i):
        self._selected = i
