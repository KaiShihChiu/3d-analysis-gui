"""The chart gallery: every chart in every variant on one window (`python -m tkkit.plot.gallery`),
and the list a test walks to prove the rules on all of them.

A chart is usually looked at with the one dataset its author had; the cases that break it (forty
series, 600 categories, names of 40 characters, 200,000 points, no data, no room) are met later,
in the application. The gallery holds those cases as named variants. A person opens it to look;
a test builds it without showing it and runs `rules.check_chart` on every chart at several window
sizes and scales (tests/kit/test_plot_gallery.py).

Pages are frames stacked in one place and raised; the charts of a hidden page are suspended, so
they cost nothing until their page is shown.

    python -m tkkit.plot.gallery [--size 1280x775] [--scale 1.25] [--page Scatter]
"""
import math
import random
import sys
import tkinter as tk
from tkinter import ttk
from typing import Callable, List, Optional, Tuple

from . import _num
from .bar import BarChart
from .box import BoxChart
from .core import Chart
from .heatmap import HeatmapChart
from .histogram import HistogramChart
from .line import LineChart
from .scatter import ScatterChart, Series
from .style import DEFAULT, ChartStyle, current_scale

COLUMNS = 3
"""Charts in a row of a page; a page of six is two rows."""


def _gauss(n: int, mean: float = 0.0, sd: float = 1.0, seed: int = 1):
    """`n` normal values: a numpy array when numpy is installed, else a list."""
    np = _num.numpy_or_none()
    if np is not None:
        return np.random.RandomState(seed).normal(mean, sd, n)
    rnd = random.Random(seed)
    return [rnd.gauss(mean, sd) for _ in range(n)]


def _cloud(n: int, slope: float = 0.8, seed: int = 1):
    """(x, y) of `n` points around a line."""
    x = _gauss(n, 50.0, 12.0, seed)
    e = _gauss(n, 0.0, 6.0, seed + 100)
    np = _num.numpy_or_none()
    if np is not None:
        return x, x * slope + 8.0 + e
    return x, [a * slope + 8.0 + b for a, b in zip(x, e)]


# ------------------------------------------------------------------------------- the variants

def scatter_groups(parent, **kw) -> Chart:
    """Three groups, a fitted line named in a legend at the right, a caption."""
    c = ScatterChart(parent, **kw)
    x, y = _cloud(240)
    c.set_titles("Three groups, a fit", "Reference (unit)", "Measured (unit)", "240 points in 3 groups")
    c.set_data(x, y, groups=["group %d" % (i % 3 + 1) for i in range(240)], fit=True)
    return c


def scatter_parity(parent, **kw) -> Chart:
    """A parity plot: y = x and a fit in a square plot, the legend under it."""
    c = ScatterChart(parent, **kw)
    x, y = _cloud(180, 1.0, 3)
    c.set_titles("Parity: legend at the bottom", "Reference (unit)", "Predicted (unit)")
    c.set_legend("bottom")
    c.set_data(x, y, name="held out", fit=True, identity=True)
    return c


def scatter_no_legend(parent, **kw) -> Chart:
    """No legend: the fitted line and y = x are named in the caption."""
    c = ScatterChart(parent, **kw)
    x, y = _cloud(120, 0.6, 5)
    c.set_titles("No legend: the lines are named in the caption", "x", "y", "n = 120")
    c.set_legend("none")
    c.set_data(x, y, fit=True, identity=True, square=False)
    return c


def scatter_5000(parent, **kw) -> Chart:
    """5,000 points in two series: above the raster threshold, so one image."""
    c = ScatterChart(parent, **kw)
    x, y = _cloud(5000, 0.7, 7)
    c.set_titles("5,000 points: one image", "x", "y")
    c.set_data(x, y, groups=["a" if i % 2 else "b" for i in range(5000)])
    return c


def scatter_200000(parent, **kw) -> Chart:
    """200,000 points as one image shaded by density, with a note in the title row."""
    c = ScatterChart(parent, **kw)
    x, y = _cloud(200000, 0.5, 9)
    c.set_titles("200,000 points, shaded by density", "x", "y")
    c.set_note("200,000 points")
    c.set_data(x, y, name="all", fit=True)
    return c


def scatter_many_series(parent, **kw) -> Chart:
    """24 series: the palette is used up after ten and the marker shape changes."""
    c = ScatterChart(parent, **kw)
    rnd = random.Random(11)
    series = [Series("series %02d" % (i + 1), [rnd.gauss(i % 6, 0.5) for _ in range(12)],
                     [rnd.gauss(i // 6, 0.4) for _ in range(12)]) for i in range(24)]
    c.set_titles("24 series: colours cycle, then the marker changes", "x", "y")
    c.set_data(series=series)
    return c


def scatter_markers(parent, **kw) -> Chart:
    """One series per marker shape, set with `marker=`."""
    c = ScatterChart(parent, **kw)
    style = kw.get("style") or DEFAULT
    series = [Series(m, [j + 0.3 * i for j in range(8)], [i + 0.2 * math.sin(j) for j in range(8)], marker=m)
              for i, m in enumerate(style.markers)]
    c.set_titles("The marker shapes", "x", "y")
    c.set_data(series=series)
    return c


def _waves(n_series: int, n: int, seed: int = 2) -> List[Series]:
    rnd = random.Random(seed)
    return [Series("series %d" % (i + 1), y=[math.sin(j / 9.0 + i * 0.7) + 0.15 * rnd.random() + i * 0.1
                                             for j in range(n)]) for i in range(n_series)]


def line_few(parent, **kw) -> Chart:
    """Three lines with the legend at the right."""
    c = LineChart(parent, **kw)
    c.set_titles("Three series", "step", "value")
    c.set_data(_waves(3, 80))
    return c


def line_bottom(parent, **kw) -> Chart:
    """14 lines, dashed after the tenth, with the legend in rows under the plot."""
    c = LineChart(parent, **kw)
    c.set_titles("14 series, legend at the bottom", "step", "value")
    c.set_legend("bottom")
    c.set_data(_waves(14, 120))
    return c


def line_many(parent, **kw) -> Chart:
    """40 lines: the legend takes columns and ends in "+N more"."""
    c = LineChart(parent, **kw)
    c.set_titles("40 series: the legend is cut with +N more", "step", "value")
    c.set_data(_waves(40, 60))
    return c


def line_categories(parent, **kw) -> Chart:
    """Two lines over 600 categories: the names are thinned to a round stride."""
    c = LineChart(parent, **kw)
    rnd = random.Random(4)
    c.set_titles("600 categories along x", "position", "value")
    c.set_data({"first": [rnd.random() + j / 300.0 for j in range(600)],
                "second": [rnd.random() * 0.5 + 2 - j / 400.0 for j in range(600)]},
               categories=["position %d" % j for j in range(600)])
    return c


def line_200000(parent, **kw) -> Chart:
    """200,000 vertices: reduced per pixel column and drawn as one image."""
    c = LineChart(parent, **kw)
    n = 200000
    np = _num.numpy_or_none()
    noise = _gauss(n, 0.0, 0.15, 6)
    if np is not None:
        y = np.sin(np.arange(n) / 9000.0) + noise
    else:
        y = [math.sin(j / 9000.0) + noise[j] for j in range(n)]
    c.set_titles("200,000 vertices: reduced per pixel column", "sample", "signal")
    c.set_data([Series("signal", y=y)])
    return c


def line_gaps(parent, **kw) -> Chart:
    """Lines broken by missing values, with markers, and no legend."""
    c = LineChart(parent, **kw)
    y = [math.sin(j / 3.0) for j in range(40)]
    for j in (11, 12, 25):
        y[j] = float("nan")
    c.set_titles("Gaps and markers, no legend", "step", "value")
    c.set_legend("none")
    c.set_data([Series("with gaps", y=y, marker="circle"), Series("dashed", y=[v * 0.5 - 1 for v in y],
                                                                dashed=True, marker="diamond")])
    return c


def bar_few(parent, **kw) -> Chart:
    """Five bars from a zero line, one of them negative."""
    c = BarChart(parent, **kw)
    c.set_titles("Five bars, one negative", "", "change (unit)")
    c.set_data(["north", "south", "east", "west", "centre"], [4.2, -1.3, 2.8, 0.4, 3.1])
    return c


def bar_long_names(parent, **kw) -> Chart:
    """Nine bars whose names are longer than their slots: cut, whole on hover."""
    c = BarChart(parent, **kw)
    rnd = random.Random(8)
    c.set_titles("Long category names are cut to their slot", "", "share")
    c.set_data(["a rather long category name, number %d" % (i + 1) for i in range(9)],
               [rnd.random() for _ in range(9)])
    return c


def bar_600(parent, **kw) -> Chart:
    """600 bars: every category keeps its slot, the labels a round stride."""
    c = BarChart(parent, **kw)
    rnd = random.Random(9)
    c.set_titles("600 categories: labels at a round stride", "category", "value")
    c.set_data(["c%d" % i for i in range(600)], [abs(math.sin(i / 40.0)) + 0.2 * rnd.random() for i in range(600)])
    return c


def bar_grouped(parent, **kw) -> Chart:
    """Grouped bars, horizontal, with the legend under the plot."""
    c = BarChart(parent, **kw)
    c.set_titles("Grouped and horizontal, legend at the bottom", "count", "")
    c.set_legend("bottom")
    c.set_data(["first quarter", "second quarter", "third quarter", "fourth quarter"],
               [[12, 15, 9, 20], [8, 11, 14, 13], [5, 7, 6, 9]], series_names=["plan", "actual", "returned"],
               horizontal=True)
    return c


def box_few(parent, **kw) -> Chart:
    """Eight boxes with whiskers and outliers."""
    c = BoxChart(parent, **kw)
    rnd = random.Random(10)
    c.set_titles("Eight boxes", "group", "value")
    c.set_data(["group %d" % (i + 1) for i in range(8)],
               [[rnd.gauss(i, 1 + 0.2 * i) for _ in range(60)] + ([i + 7.0] if i % 3 == 0 else [])
                for i in range(8)])
    return c


def box_many(parent, **kw) -> Chart:
    """120 boxes with long names: labels thinned and cut."""
    c = BoxChart(parent, **kw)
    rnd = random.Random(12)
    c.set_titles("120 boxes with long names", "batch", "value")
    c.set_data(["batch number %03d of the run" % i for i in range(120)],
               [[rnd.gauss(math.sin(i / 12.0), 0.4) for _ in range(25)] for i in range(120)])
    return c


def histogram_plain(parent, **kw) -> Chart:
    """A histogram: the count axis shows whole numbers only."""
    c = HistogramChart(parent, **kw)
    c.set_titles("A histogram", "value", "count")
    c.set_data(_gauss(3000, 10.0, 2.0, 13), bins=40)
    return c


def histogram_marker(parent, **kw) -> Chart:
    """A histogram with a marker line far outside the bins, named in the legend."""
    c = HistogramChart(parent, **kw)
    c.set_titles("A marker outside the bins", "shuffled score", "count")
    c.set_data(_gauss(400, 0.0, 0.1, 14), bins=30, marker=0.62, marker_label="observed 0.62")
    return c


def histogram_marker_caption(parent, **kw) -> Chart:
    """A histogram with a marker line and no legend: the caption names it."""
    c = HistogramChart(parent, **kw)
    c.set_titles("No legend: the marker is named in the caption", "value", "count")
    c.set_legend("none")
    c.set_data(_gauss(400, 5.0, 1.0, 15), bins=25, marker=6.5)
    return c


def heatmap_small(parent, **kw) -> Chart:
    """8 by 12 cells on a diverging scale with a missing cell and a titled colour bar."""
    c = HeatmapChart(parent, **kw)
    values = [[math.sin(r / 2.0) * math.cos(k / 3.0) for k in range(12)] for r in range(8)]
    values[2][5] = float("nan")
    c.set_titles("Diverging, with a missing cell", "feature", "fold")
    c.set_data(values, rows=["fold %d" % (r + 1) for r in range(8)], cols=["feature %d" % (k + 1) for k in range(12)],
               cmap="diverging", colorbar_title="effect (unit)")
    return c


def heatmap_large(parent, **kw) -> Chart:
    """600 by 50 cells: one image, row and column labels thinned."""
    c = HeatmapChart(parent, **kw)
    c.set_titles("600 x 50 cells: one image", "column", "row")
    c.set_data([[math.sin(r / 40.0) + math.cos(k / 6.0) for k in range(50)] for r in range(600)],
               colorbar_title="level")
    return c


def heatmap_long_names(parent, **kw) -> Chart:
    """A heat map whose row and column names do not fit: cut so that they stay different."""
    c = HeatmapChart(parent, **kw)
    c.set_titles("Long row and column names", "", "")
    c.set_data([[(r * 7 + k * 3) % 11 for k in range(9)] for r in range(14)],
               rows=["a long row name that will not fit, row %d" % r for r in range(14)],
               cols=["measurement channel %d (filtered)" % k for k in range(9)], vmin=0, vmax=10)
    return c


def state_empty(parent, **kw) -> Chart:
    """A chart without data: the empty text in the layout of a loaded chart."""
    c = ScatterChart(parent, **kw)
    c.set_titles("Empty: the same layout, no data", "Reference (unit)", "Measured (unit)")
    return c


def state_message(parent, **kw) -> Chart:
    """A chart with data and a message in the plot's place."""
    c = LineChart(parent, **kw)
    c.set_titles("A message in the plot's place", "step", "value")
    c.set_data(_waves(3, 40))
    c.show_message("Select a group on the left to see its series")
    return c


def state_error(parent, **kw) -> Chart:
    """An error message, wrapped inside the plot's rectangle."""
    c = BarChart(parent, **kw)
    c.set_titles("An error", "", "value")
    c.show_message("Could not read the file: it has no column named 'value'. Choose another file or "
                   "rename the column.", "error")
    return c


def state_busy(parent, **kw) -> Chart:
    """A busy chart: a line above the plot and the word in the title row, the data still shown."""
    c = ScatterChart(parent, **kw)
    x, y = _cloud(200, seed=5)
    c.set_titles("Busy: a line above the plot, the word in the title row", "x", "y")
    c.set_data(x, y, name="sample")
    c.set_busy(True)
    return c


def state_busy_untitled(parent, **kw) -> Chart:
    """A busy chart without a title row: the line only (and `left_out` says so)."""
    c = LineChart(parent, **kw)
    c.set_data(_waves(2, 60))
    c.set_busy(True, "Loading...")
    return c


def state_too_small(parent, **kw) -> Chart:
    """A canvas under the minimum: the chart says "Too small"."""
    scale = kw.get("scale") or 1.0
    c = ScatterChart(parent, width=int(150 * scale), height=int(84 * scale), **kw)
    x, y = _cloud(60)
    c.set_titles("Too small", "x", "y")
    c.set_data(x, y, groups=["a" if i % 2 else "b" for i in range(60)])
    c.gallery_fixed = True
    return c


def state_long_texts(parent, **kw) -> Chart:
    """Every text longer than its band: each is cut with an ellipsis, none overlaps."""
    c = LineChart(parent, **kw)
    long = "a text that is much longer than the room a chart of this size can give to it, whatever the window"
    c.set_titles("A title: " + long, "An x axis title: " + long, "A y axis title: " + long,
                 "A caption: " + long + "\nA second caption line: " + long)
    c.set_note("a note: " + long)
    c.set_data([Series("a series name, " + long, y=[1, 3, 2, 5, 4]), Series("another", y=[2, 2, 3, 3, 5])])
    return c


PAGES = [
    ("Scatter", [("3 groups, fit, legend right", scatter_groups), ("parity, legend bottom", scatter_parity),
                 ("fit and y = x, legend none", scatter_no_legend), ("5,000 points", scatter_5000),
                 ("200,000 points", scatter_200000), ("24 series", scatter_many_series)]),
    ("Line", [("3 series, legend right", line_few), ("14 series, legend bottom", line_bottom),
              ("40 series, +N more", line_many), ("600 categories", line_categories),
              ("200,000 vertices", line_200000), ("gaps, markers, legend none", line_gaps)]),
    ("Bar and box", [("5 bars", bar_few), ("long category names", bar_long_names), ("600 categories", bar_600),
                     ("grouped, horizontal, legend bottom", bar_grouped), ("8 boxes", box_few),
                     ("120 boxes, long names", box_many)]),
    ("Histogram and heatmap", [("histogram", histogram_plain), ("marker, legend right", histogram_marker),
                               ("marker, legend none", histogram_marker_caption),
                               ("heatmap 8 x 12, diverging", heatmap_small),
                               ("heatmap 600 x 50", heatmap_large), ("heatmap, long names", heatmap_long_names)]),
    ("States", [("empty", state_empty), ("message", state_message), ("error", state_error),
                ("busy", state_busy), ("too small", state_too_small), ("long texts", state_long_texts)]),
    ("More", [("marker shapes", scatter_markers), ("busy, no title row", state_busy_untitled)]),
]
"""(page name, [(variant name, builder(parent, style=, scale=) -> chart)])."""


def variants() -> List[Tuple[str, str, Callable[..., Chart]]]:
    """Every (page, variant, builder) of the gallery, in order."""
    return [(page, name, fn) for page, items in PAGES for name, fn in items]


class Gallery(ttk.Frame):
    """Every chart variant, six to a page.

    Guarantees: all pages are built at once and keep their place (frames stacked in one cell and
    raised), so `charts` lists every chart from the start; the charts of a page that is not shown
    are suspended and draw when their page is selected.
    """

    def __init__(self, parent, style: Optional[ChartStyle] = None, scale: Optional[float] = None) -> None:
        ttk.Frame.__init__(self, parent)
        self.chart_style = style or DEFAULT
        self.scale = float(scale) if scale else current_scale(parent)
        self.charts = []                # (page, variant, chart)
        self._frames = {}
        self._buttons = {}
        self.shown = ""
        pad = int(self.chart_style.d(self.chart_style.pad, self.scale))
        bar = ttk.Frame(self)
        bar.grid(row=0, column=0, sticky="ew", padx=pad, pady=(pad, 0))
        stack = ttk.Frame(self)
        stack.grid(row=1, column=0, sticky="nsew")
        self.rowconfigure(1, weight=1)
        self.columnconfigure(0, weight=1)
        stack.rowconfigure(0, weight=1)
        stack.columnconfigure(0, weight=1)
        for name, items in PAGES:
            button = ttk.Button(bar, text=name, command=lambda n=name: self.select(n))
            button.pack(side="left", padx=(0, pad // 2))
            self._buttons[name] = button
            frame = ttk.Frame(stack)
            frame.grid(row=0, column=0, sticky="nsew")
            self._frames[name] = frame
            for col in range(COLUMNS):
                frame.columnconfigure(col, weight=1, uniform="tile")
            for i, (variant, build) in enumerate(items):
                frame.rowconfigure(2 * (i // COLUMNS) + 1, weight=1, uniform="tile")
                ttk.Label(frame, text=variant, anchor="w").grid(row=2 * (i // COLUMNS), column=i % COLUMNS,
                                                               sticky="ew", padx=pad, pady=(pad, 0))
                chart = build(frame, style=self.chart_style, scale=self.scale)
                fixed = getattr(chart, "gallery_fixed", False)
                chart.grid(row=2 * (i // COLUMNS) + 1, column=i % COLUMNS, sticky="" if fixed else "nsew",
                           padx=pad, pady=pad // 2)
                chart.suspend()
                self.charts.append((name, variant, chart))
        self.pages = [name for name, _ in PAGES]
        self.select(self.pages[0])

    def test_state(self) -> dict:
        """What a test may read: the pages, the one shown, how many charts there are and how many
        of them are suspended. Read from memory, no Tk call."""
        return {"pages": list(self.pages), "shown": self.shown, "charts": len(self.charts),
                "suspended": sum(1 for _, _, c in self.charts if c.test_state()["suspended"])}

    def charts_on(self, page: str) -> List[Tuple[str, Chart]]:
        """The (variant, chart) pairs of one page."""
        return [(v, c) for p, v, c in self.charts if p == page]

    def select(self, page: str) -> None:
        """Show one page: raise its frame, resume its charts and suspend all others."""
        if page not in self._frames:
            raise KeyError("no gallery page %r; pages: %s" % (page, ", ".join(self.pages)))
        self.shown = page
        self._frames[page].tkraise()
        for p, _, chart in self.charts:
            if p == page:
                chart.resume()
            else:
                chart.suspend()
        for name, button in self._buttons.items():
            button.state(["pressed" if name == page else "!pressed"])


def main(argv: Optional[List[str]] = None) -> int:
    """Open the gallery in a window and run it until it is closed. Returns 0."""
    import argparse
    ap = argparse.ArgumentParser(prog="python -m tkkit.plot.gallery", description="Every chart and variant.")
    ap.add_argument("--size", default="1280x775", help="window size, WxH (default 1280x775)")
    ap.add_argument("--scale", type=float, default=None, help="display scale (default: the display's)")
    ap.add_argument("--page", default=None, help="the page to show first: %s" % ", ".join(n for n, _ in PAGES))
    args = ap.parse_args(argv)
    root = tk.Tk()
    root.title("tkkit.plot gallery")
    root.geometry(args.size)
    gallery = Gallery(root, scale=args.scale)
    gallery.pack(fill="both", expand=True)
    if args.page:
        gallery.select(args.page)
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
