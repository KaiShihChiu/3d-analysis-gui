"""Draw times on a 900 by 600 canvas against ui.md section 9, with a factor of 2 of slack.

Each case runs once to warm up and then three times; every time is printed (`timing: ...` lines), so
a slow machine shows where it is slow, and the worst of the three goes through tests/_timing.py
(`timed`, `check_budget`): within the limit passes, a miss fails on a quiet machine and is skipped as
"budget not shown" when the machine was loaded around the measurement.

Unlike the other tests this root is *mapped*: a withdrawn canvas is never painted, and painting is
most of the cost (3,900 canvas ovals: 19 ms to create, 134 ms to paint). It is a background window
(decision D-18, `semlab.ui.background.make_background`): cloaked inside the screen, so it is painted
for real and never seen nor activated. Windows paints nothing of a window outside the screen, so the
old root at -4000,-4000 is gone. The root is withdrawn and destroyed in tearDownClass.
"""
import time
import tkinter as tk
import types
import unittest

import numpy as np

from semlab.plot import LineChart, LineSeries, ScatterChart, WaferMap, set_auto_scale, set_plot_scale
from tests._timing import check_budget, timed

from ._background import background

SLACK = 2.0
BUDGET_5K = 100.0      # ms, "Chart with 5,000 points: draw, and redraw on resize"
BUDGET_200K = 150.0    # ms, "Chart with 200,000 points (raster)"
BUDGET_HOVER = 30.0    # ms, "Hover tooltip over a chart"
BUDGET_CHART = 100.0   # ms, the 5,000-point budget applied to the other charts
BUDGET_DIEMAP = 100.0  # ms, "Position diagram of one die, 600 points with guides"
BUDGET_ACROSS = 150.0  # ms, "Across structures, 50 dies of 600 positions"
# ms, the median paint of a notebook tab holding only a DieMap of 600 points, when it is selected
# again: half of "Switching to a tab already built: first paint under 50 ms" (ui.md 9, G3), the rest
# is the tab's other widgets. The median of 20 switches, no slack. At 900 by 600, 600 ovals took about
# 25 ms, their one image 11.5 ms; at 1600 by 1000 the image took 15 to 17 ms (W3-plot-diemap-paint).
BUDGET_SWITCH = 25.0


def ms(fn, root):
    t = time.perf_counter()
    fn()
    root.update_idletasks()
    root.update()
    return (time.perf_counter() - t) * 1000.0


class TimingTest(unittest.TestCase):
    SIZE = (900, 600)      # the chart; the root is 20 px larger
    USER = 1.0             # the process's user factor (D-17)
    AUTO = True            # the automatic factor from the chart size
    TAG = ""

    @classmethod
    def setUpClass(cls):
        set_plot_scale(cls.USER)
        set_auto_scale(cls.AUTO)
        cls.root = tk.Tk()
        try:
            cls.mode = background(cls.root, "%dx%d" % (cls.SIZE[0] + 20, cls.SIZE[1] + 20))
        except unittest.SkipTest:
            cls.root.destroy()
            raise
        print("timing: %s root %s" % (cls.TAG or "[900x600]", cls.mode))
        cls.rs = np.random.RandomState(42)

    @classmethod
    def tearDownClass(cls):
        cls.root.withdraw()
        cls.root.update_idletasks()
        cls.root.destroy()
        set_plot_scale(1.0)
        set_auto_scale(True)

    def widget(self, cls):
        c = cls(self.root, width=self.SIZE[0], height=self.SIZE[1])
        c.pack()
        self.root.update()
        self.addCleanup(c.destroy)
        c.set_title("timing")
        c.set_axis_labels("x", "y")
        return c

    def measure(self, label, fn, budget):
        """The worst of three runs against the limit (budget x SLACK), through tests/_timing.py: within
        it passes, a miss fails on a quiet machine and is skipped as "budget not shown" on a loaded one
        (the machine's load is read before and after the three runs)."""
        fn()
        self.root.update()
        times, _, baselines = timed(lambda: [ms(fn, self.root) for _ in range(3)])
        worst = max(times)
        if self.TAG:
            label = "%s %s" % (self.TAG, label)
        print("timing: %-34s %6.1f ms worst of %s (budget %d, limit %d)"
              % (label, worst, ", ".join("%.1f" % t for t in times), budget, budget * SLACK))
        check_budget(self, worst / 1000.0, budget * SLACK / 1000.0, label, baselines)
        print()      # check_budget ends its line without a newline
        return worst

    def test_scatter_5000(self):
        c = self.widget(ScatterChart)
        x = self.rs.randn(5000)
        y = x + self.rs.randn(5000) * 0.4
        g = np.array(["W%d" % (i % 6) for i in range(5000)])
        self.measure("scatter 5,000 points, set_data", lambda: c.set_data(x, y, groups=g, fit=True), BUDGET_5K)
        self.measure("scatter 5,000 points, redraw", c.redraw, BUDGET_5K)
        c.set_data(x[:3900], y[:3900], groups=g[:3900], fit=True)
        self.assertTrue(c._pts.rastered)
        self.measure("scatter 3,900 points (raster), redraw", c.redraw, BUDGET_5K)

    def test_scatter_200000_and_hover(self):
        c = self.widget(ScatterChart)
        n = 200000
        x = self.rs.randn(n)
        y = x + self.rs.randn(n) * 0.4
        g = np.where(x > 1, "edge", "centre")
        self.measure("scatter 200,000 points, set_data", lambda: c.set_data(x, y, groups=g, fit=True), BUDGET_200K)
        self.assertTrue(c._pts.rastered)
        self.measure("scatter 200,000 points, redraw", c.redraw, BUDGET_200K)
        tr = c._tr
        pos = [(tr.x0 + (tr.x1 - tr.x0) * f, tr.y0 + (tr.y1 - tr.y0) * (1 - f)) for f in (0.3, 0.5, 0.7)]
        k = {"i": 0}

        def hover():
            px, py = pos[k["i"] % 3]
            k["i"] += 1
            c._on_motion(types.SimpleNamespace(x=px, y=py))
        self.measure("hover over 200,000 points", hover, BUDGET_HOVER)
        self.assertIsNotNone(c._hover_payload)

    def test_scatter_60000_three_shapes(self):
        """W7-plot-lines-markers: 60,000 points as discs, then a third each disc, diamond and ring
        (one raster; hollow marks stamp their outline), against the 200,000-point budget."""
        c = self.widget(ScatterChart)
        n = 60000
        x = self.rs.randn(n)
        y = x + self.rs.randn(n) * 0.4
        g = np.where(x > 1, "edge", "centre")
        mk = np.array(["circle", "diamond", "ring"])[np.arange(n) % 3]
        names = {"circle": "predicted", "diamond": "TEM", "ring": "training die"}
        c.set_data(x, y, groups=g, fit=True, fit_label="fit")
        self.assertTrue(c._pts.rastered)
        self.measure("scatter 60,000 discs, redraw", c.redraw, BUDGET_200K)
        self.measure("scatter 60,000 three shapes, set_data",
                     lambda: c.set_data(x, y, groups=g, fit=True, fit_label="fit", marker=mk, marker_names=names),
                     BUDGET_200K)
        self.assertTrue(c._pts.rastered)
        self.assertIsNotNone(c._pts.shape)
        self.measure("scatter 60,000 three shapes, redraw", c.redraw, BUDGET_200K)

    def test_wafer_60_dies(self):
        c = self.widget(WaferMap)
        xi, yi = np.meshgrid(np.arange(-4, 5), np.arange(-4, 5))
        xi, yi = xi.ravel(), yi.ravel()
        keep = xi ** 2 + yi ** 2 <= 4.6 ** 2
        xi, yi = xi[keep][:60], yi[keep][:60]
        self.assertEqual(len(xi), 60)
        v = self.rs.randn(60)
        self.measure("wafer map 60 dies, set_dies",
                     lambda: c.set_dies(xi, yi, v, marked=(xi == 0), unit="nm"), BUDGET_CHART)

    # ---------------------------------------------------- the owner's scale (D-8): 600 per die, 50 dies

    def test_oval_path_margin(self):
        """The most points still drawn as ovals (POINTS_VECTOR_MAX), with a fit line across them."""
        from semlab.plot.core import POINTS_VECTOR_MAX
        c = self.widget(ScatterChart)
        n = POINTS_VECTOR_MAX
        x = self.rs.randn(n)
        c.set_data(x, x + self.rs.randn(n) * 0.4, groups=["W%d" % (i % 6) for i in range(n)], fit=True)
        self.assertFalse(c._pts.rastered)
        self.measure("scatter %d points (ovals), redraw" % n, c.redraw, BUDGET_5K)

    def test_diemap_600_grid_and_line(self):
        from semlab.plot import DieMap
        from semlab.plot.gallery import scale_grid_layout, scale_line_layout
        c = self.widget(DieMap)
        x, y, r, col, v = scale_grid_layout()
        sel = np.nonzero((r == 7) & (col >= 3) & (col <= 26))[0]
        labels = ["T%d" % (k + 1) for k in range(len(sel))]

        def grid():
            c.set_points(x, y, row=r, col=col, values=v, unit="nm")
            c.set_alignment(x[sel], y[sel], labels)
        self.measure("die map 600 grid + 24 aligned", grid, BUDGET_DIEMAP)
        self.measure("die map 600 grid, redraw", c.redraw, BUDGET_DIEMAP)
        x2, y2, r2, col2, v2 = scale_line_layout()
        sel2 = np.arange(200, 280)
        labels2 = ["T%d" % (k + 1) for k in range(80)]

        def line():
            c.set_points(x2, y2, row=r2, col=col2, values=v2, unit="nm")
            c.set_alignment(x2[sel2], y2[sel2], labels2)
        self.measure("die map 600 line + 80 aligned", line, BUDGET_DIEMAP)
        tr = c._tr
        spots = [(tr.px(x2[i]), tr.py(y2[i])) for i in (100, 300, 500)]
        k = {"i": 0}

        def hover():   # a different point each time, so the tooltip really changes
            sx, sy = spots[k["i"] % 3]
            k["i"] += 1
            c._on_motion(types.SimpleNamespace(x=sx, y=sy))
        self.measure("hover over die map 600 line", hover, BUDGET_HOVER)
        self.assertIsNotNone(c._hover_payload)

    def test_diemap_tab_switch(self):
        """A notebook tab holding the DieMap of 600 points (E-229), selected again after another
        tab: the paint of the switch, the median of 20, against BUDGET_SWITCH. No render runs in it."""
        from tkinter import ttk
        from semlab.plot import DieMap
        from semlab.plot.gallery import scale_grid_layout
        nb = ttk.Notebook(self.root, width=self.SIZE[0], height=self.SIZE[1] - 30)
        nb.pack()
        self.addCleanup(nb.destroy)
        tab, other = ttk.Frame(nb), ttk.Frame(nb)
        nb.add(tab, text="Alignment")
        nb.add(other, text="Other")
        c = DieMap(tab)
        c.pack(fill="both", expand=True)
        self.root.update()
        x, y, r, col, v = scale_grid_layout()
        sel = np.nonzero((r == 7) & (col >= 3) & (col <= 26))[0]
        with c.batch():
            c.set_points(x, y, row=r, col=col, values=v, unit="nm")
            c.set_alignment(x[sel], y[sel], ["T%d" % (k + 1) for k in range(len(sel))])
        self.root.update()
        self.assertTrue(c._pts.imaged, "the 600 points are not one image")
        renders = {"n": 0}
        render = c._render

        def counted(*a, **kw):
            renders["n"] += 1
            return render(*a, **kw)
        c._render = counted

        def switches():
            out = []
            for _ in range(20):
                nb.select(other)
                self.root.update()
                time.sleep(0.02)
                self.root.update()
                t = time.perf_counter()
                nb.select(tab)
                self.root.update_idletasks()
                self.root.update()
                out.append((time.perf_counter() - t) * 1000.0)
            return out
        switches()
        times, _, baselines = timed(switches)
        self.assertEqual(renders["n"], 0, "a tab switch rendered the die map")
        times.sort()
        med, p95 = times[len(times) // 2], times[int(0.95 * (len(times) - 1))]
        label = ("%s " % self.TAG if self.TAG else "") + "die map 600 tab switch paint (median)"
        print("timing: %-34s %6.1f ms median, p95 %.1f of 20 (budget %d)" % (label, med, p95, BUDGET_SWITCH))
        check_budget(self, med / 1000.0, BUDGET_SWITCH / 1000.0, label, baselines)
        print()

    def test_line_600_positions_50_series(self):
        from semlab.plot.gallery import scale_profiles
        c = self.widget(LineChart)
        prof = scale_profiles()
        series = [LineSeries("die %d" % d, prof[d]) for d in range(50)]
        mean = np.nanmean(prof, axis=0)
        sd = np.nanstd(prof, axis=0)
        series.append(LineSeries("die 7", prof[7], emphasis=True))
        series.append(LineSeries("mean", mean, emphasis=True))
        series.append(LineSeries("TEM", 20 + mean[200:280], x=np.arange(200.0, 280.0), emphasis=True,
                                 dashed=True, axis="right"))
        cats = ["P%d" % i for i in range(600)]
        self.measure("line chart 600 positions x 50 dies",
                     lambda: c.set_series(series, categories=cats, band=(mean - sd, mean + sd)), BUDGET_ACROSS)

    def test_parity_30000_points_50_groups(self):
        c = self.widget(ScatterChart)
        n = 30000
        die = np.repeat(np.arange(50), 600)
        tem = 20 + self.rs.randn(n) * 3
        pred = tem + self.rs.randn(n) * 0.8
        groups = np.array(["die %02d" % d for d in die])
        self.measure("parity 30,000 points, 50 groups",
                     lambda: c.set_data(tem, pred, groups=groups, identity=True, annotation="R2 0.93   n 30,000"),
                     BUDGET_200K)
        self.assertTrue(c._pts.rastered)

    def test_two_wafer_maps_300(self):
        from semlab.plot.gallery import scale_wafer_dies
        maps = []
        for _ in range(2):
            m = WaferMap(self.root, width=300, height=300)
            m.pack(side="left")
            self.addCleanup(m.destroy)
            maps.append(m)
        self.root.update()
        xi, yi = scale_wafer_dies()
        vals = [self.rs.randn(len(xi)), self.rs.randn(len(xi)) + 0.3]

        def both():
            for m, v in zip(maps, vals):
                m.set_dies(xi, yi, v, marked=(xi == 0), vmin=-2.5, vmax=2.8, unit="nm")
        self.measure("two wafer maps 300x300, 25 dies each", both, BUDGET_CHART)

    # ------------------------------------------- validation folds (D-14): heat map, permutation test

    def test_heatmaps_72_and_600_by_40(self):
        from semlab.plot import HeatMap
        from semlab.plot.gallery import fold_coefficients
        c = self.widget(HeatMap)
        v, rows, cols = fold_coefficients(72, 40)
        self.measure("heat map 72 x 40, set_data", lambda: c.set_data(v, rows, cols), BUDGET_5K)
        self.measure("heat map 72 x 40, redraw", c.redraw, BUDGET_5K)
        v2, rows2, cols2 = fold_coefficients(600, 40)
        self.measure("heat map 600 x 40, set_data", lambda: c.set_data(v2, rows2, cols2), BUDGET_5K)
        if not self.TAG:   # larger factors show fewer, larger rows: those may stay vector
            self.assertTrue(c.rastered)
        self.measure("heat map 600 x 40, redraw", c.redraw, BUDGET_5K)
        tr = c._tr
        spots = [(tr.px(float(col)), tr.py(float(r))) for r, col in ((5, 3), (40, 20), (90, 35))]
        k = {"i": 0}

        def hover():
            sx, sy = spots[k["i"] % 3]
            k["i"] += 1
            c._on_motion(types.SimpleNamespace(x=sx, y=sy))
        self.measure("hover over heat map 600 x 40", hover, BUDGET_HOVER)
        self.assertIsNotNone(c._hover_payload)

    def test_histogram_200_values(self):
        from semlab.plot import Histogram
        from semlab.plot.gallery import permutation_r2
        c = self.widget(Histogram)
        r2 = permutation_r2()
        self.measure("histogram 200 values, marker",
                     lambda: c.set_data(r2, bins=30, marker=0.9, marker_label="observed R2 0.90"), BUDGET_5K)

    def test_line_300_series(self):
        c = self.widget(LineChart)
        cats = ["P%d" % i for i in range(12)]
        series = [LineSeries("die %d" % d, 40 + self.rs.randn(12) * 0.3) for d in range(300)]
        series.append(LineSeries("mean", np.full(12, 40.0), emphasis=True))
        band = (np.full(12, 39.7), np.full(12, 40.3))
        self.measure("line chart 300 series, set_series",
                     lambda: c.set_series(series, categories=cats, band=band), BUDGET_CHART)


# ------------------------------------------------- the same cases with larger drawings (D-17)
# A maximised chart on the owner's screen, with what it draws grown: every case of TimingTest again
# at 1,600 by 1,000, once with the factor at 1.8 (the automatic maximum) and once with the user's
# factor 3.0 and auto on: user x auto is capped at max(user, 2.5) (contracts 3.1), so this is k 3.0,
# the largest drawing the settings allow anywhere (user 2.0 there gives 2.5, between the two).

class TimingLargeFactorTest(TimingTest):
    SIZE = (1600, 1000)
    USER = 1.8
    AUTO = False
    TAG = "[1600x1000 f1.8]"

    def test_factor_is_as_named(self):
        c = self.widget(ScatterChart)
        c.set_data([1, 2, 3], [1, 2, 3])
        print("timing: %s effective factor %.2f" % (self.TAG, c._k))
        self.assertAlmostEqual(c._k / c._display, 1.8, delta=0.06)


class TimingLargeUserTest(TimingTest):
    SIZE = (1600, 1000)
    USER = 3.0
    AUTO = True
    TAG = "[1600x1000 user3]"

    def test_factor_is_as_named(self):
        c = self.widget(ScatterChart)
        c.set_data([1, 2, 3], [1, 2, 3])
        print("timing: %s effective factor %.2f" % (self.TAG, c._k))
        self.assertAlmostEqual(c._k / c._display, 3.0, delta=0.06)    # the user maximum, not 3.0 x 1.8


if __name__ == "__main__":
    unittest.main()
