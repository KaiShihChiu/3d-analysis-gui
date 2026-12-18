"""`HistogramChart`: counts of values in equal bins on an axis of whole numbers, and one named
marker line.

A histogram whose count axis shows 0.5 or 2.5 states counts that cannot exist, and a marker line
with its label written over the bars hides them. Here the count axis has whole ticks only, and a
marker (an observed value against a distribution, a limit) is a line that takes the x range with
it and is named in the legend, or in the caption when the legend is off.

Variants: with or without a marker; a marker inside the bins, at their edge or far outside them;
a single distinct value (one bin of width 1 around it).
"""
import bisect
import math
from typing import List, Optional, Tuple

from . import _num
from .core import Chart, LegendEntry
from .ticks import fmt_value, pad_range


def histogram_bins(values, bins: int = 30) -> Tuple[List[int], List[float]]:
    """(counts, edges) of the finite values in `bins` equal bins (the last bin holds its upper
    edge); a single distinct value gets one bin of width 1 around it; no finite value gives two
    empty lists.

    A pure function with no tkinter: for many values call it in a job and hand the result to
    `HistogramChart.set_counts`. With numpy the values are binned as one array, with no Python
    object per value (600,000 values: 66 ms through a list before, about 6 ms now); without
    numpy they are counted in a loop."""
    bins = max(1, int(bins))
    np = _num.numpy_or_none()
    if np is not None:
        try:
            a = np.asarray(values, dtype=float).ravel()
        except (TypeError, ValueError):     # a generator, or a text among the numbers
            a = np.asarray(_num.floats(values), dtype=float)
        ok = np.isfinite(a)
        if not ok.all():
            a = a[ok]
        if not a.size:
            return [], []
        lo, hi = float(a.min()), float(a.max())
        if hi <= lo:
            return [int(a.size)], [lo - 0.5, lo + 0.5]
        counts, edges = np.histogram(a, bins=bins, range=(lo, hi))
        return counts.tolist(), edges.tolist()
    a = [v for v in _num.floats(values) if math.isfinite(v)]
    if not a:
        return [], []
    lo, hi = min(a), max(a)
    if hi <= lo:
        return [len(a)], [lo - 0.5, lo + 0.5]
    width = (hi - lo) / bins
    counts = [0] * bins
    for v in a:
        counts[min(bins - 1, int((v - lo) / width))] += 1
    return counts, [lo + i * width for i in range(bins)] + [hi]


class HistogramChart(Chart):
    """A histogram.

    Guarantees: the counts are those of `histogram_bins` (`set_data`) or the ones given
    (`set_counts`, for counts made in a job); the count axis starts at zero and ticks whole
    numbers only; a marker always lies inside the x range and is named (legend, or
    caption when the legend is "none"); the hover gives a bin's range and its count of the total.
    """

    _zoom_axes = ""

    def __init__(self, master, **kw) -> None:
        self._counts = []
        self._edges = []
        self._n = 0
        self._marker = None
        self._marker_label = ""
        Chart.__init__(self, master, **kw)

    def set_data(self, values, bins: int = 30, marker: Optional[float] = None, marker_label: str = "") -> None:
        """`values`: the sample (NaN left out); `bins`: how many equal bins; `marker`: an x value
        drawn as a vertical line, named `marker_label` (default "marker: <value>"). Replaces what
        was shown. The values are binned here, on the calling thread (`histogram_bins`: about
        1 ms per 100,000 values with numpy): for more than a frame's worth, bin in a job and call
        `set_counts`."""
        counts, edges = histogram_bins(values, bins)
        self.set_counts(counts, edges, marker, marker_label)

    def set_counts(self, counts, edges, marker: Optional[float] = None, marker_label: str = "") -> None:
        """Counts that are binned already: `counts` (one whole number per bin) and `edges` (one
        more than counts, ascending), as `histogram_bins` returns them from a job. `marker` and
        `marker_label` as in `set_data`. Costs the Tk thread nothing that grows with the number of
        values. Empty counts show the empty text. Replaces what was shown."""
        counts = [int(c) for c in (counts if counts is not None else [])]
        edges = [float(e) for e in (edges if edges is not None else [])]
        if counts and len(edges) != len(counts) + 1:
            raise ValueError("a histogram of %d bins needs %d edges, not %d"
                             % (len(counts), len(counts) + 1, len(edges)))
        self._counts, self._edges = counts, (edges if counts else [])
        self._n = sum(self._counts)
        try:
            m = None if marker is None else float(marker)
        except (TypeError, ValueError):
            m = None
        self._marker = m if m is not None and math.isfinite(m) else None
        self._marker_label = str(marker_label or "")
        self._view = None
        self._message = None
        self._changed()

    def _has_data(self) -> bool:
        return bool(self._counts)

    def _clear_data(self) -> None:
        self._counts, self._edges, self._n, self._marker = [], [], 0, None

    def _home_view(self):
        if not self._counts:
            return 0.0, 1.0, 0.0, 1.0
        lo, hi = self._edges[0], self._edges[-1]
        if self._marker is not None:
            lo, hi = min(lo, self._marker), max(hi, self._marker)
        lo, hi = pad_range(lo, hi, 0.04)
        top = max(self._counts) or 1
        return lo, hi, 0.0, float(top) + max(0.05 * top, 0.2)

    def _axis(self, which: str) -> Optional[dict]:
        return {"kind": "whole"} if which == "y" else {"kind": "numeric"}

    def _grid(self, which: str) -> bool:
        return which == "y"

    def _marker_name(self) -> str:
        if self._marker is None:
            return ""
        return self._marker_label or "marker: %s" % fmt_value(self._marker)

    def _legend_entries(self) -> List[LegendEntry]:
        name = self._marker_name()
        return [LegendEntry(name, self.style.palette[3], "line", "", False)] if name else []

    def _caption_lines_extra(self) -> List[str]:
        name = self._marker_name()
        return ["line: %s" % name] if name and self._legend_pos == "none" else []

    def _draw_marks(self, plan) -> None:
        st, tr = self.style, plan.tr
        call, path = self.tk.call, self._w
        base = tr.py(0.0)
        width = abs(tr.px(self._edges[1]) - tr.px(self._edges[0])) if len(self._edges) > 1 else 0.0
        inset = 0.5 if width >= 4 else 0.0          # a hairline between bars wide enough to show one
        for i, c in enumerate(self._counts):
            if c <= 0:
                continue
            x0, x1 = tr.px(self._edges[i]) + inset, tr.px(self._edges[i + 1]) - inset
            call(path, "create", "rectangle", x0, tr.py(float(c)), max(x1, x0 + 1.0), base, "-fill", st.accent,
                 "-outline", "", "-width", 0, "-tags", "marks")
        if self._marker is not None:
            x = min(max(tr.px(self._marker), tr.x0 + 1.0), tr.x1 - 1.0)
            self.create_line(x, tr.y0, x, tr.y1, fill=st.palette[3], width=max(1.0, self._pt(st.line_pt) * 1.3),
                             capstyle="butt", tags="reference")

    def _hit(self, x: float, y: float):
        """The index of the bin under the pixel (by x), or None beyond the bins."""
        plan = self._drawn
        if plan is None or plan.tr is None or not self._counts:
            return None
        v = plan.tr.dx(x)
        if not self._edges[0] <= v <= self._edges[-1]:
            return None
        return min(len(self._counts) - 1, max(0, bisect.bisect_right(self._edges, v) - 1))

    def point(self, payload) -> dict:
        """What a payload stands for: {"index", "low", "high", "count", "total"}."""
        return {"index": payload, "low": self._edges[payload], "high": self._edges[payload + 1],
                "count": self._counts[payload], "total": self._n}

    def _tip_text(self, payload) -> str:
        p = self.point(payload)
        return "%s to %s\ncount: %d of %d" % (fmt_value(p["low"]), fmt_value(p["high"]), p["count"], p["total"])
