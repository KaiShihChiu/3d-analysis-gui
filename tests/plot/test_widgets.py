"""The widgets on a real, withdrawn Tk root: the states, hover, select, zoom, pan, scrolling, the
contract's signatures, and PNG export of every widget."""
import inspect
import os
import shutil
import tempfile
import time
import tkinter as tk
import types
import unittest

import numpy as np
from PIL import Image

import semlab.plot as plot
from semlab.plot import (BarChart, BoxChart, Chart, DieMap, HeatMap, Histogram, ImageView, LineChart,
                         LineSeries, ScatterChart, WaferMap)


def ev(**kw):
    base = {"x": 0, "y": 0, "delta": 0, "num": None, "keysym": "", "width": 0, "height": 0}
    base.update(kw)
    return types.SimpleNamespace(**base)


def texts(c):
    return [c.itemcget(i, "text") for i in c.find_all() if c.type(i) == "text"]


def joined(c):
    return "\n".join(texts(c))


class TkCase(unittest.TestCase):
    root = None

    @classmethod
    def setUpClass(cls):
        cls.root = tk.Tk()
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.root.update_idletasks()
        cls.root.destroy()
        cls.root = None

    def make(self, cls, w=600, h=400):
        c = cls(self.root, width=w, height=h)
        c.pack()
        self.root.update()
        self.addCleanup(c.destroy)
        return c

    def click(self, c, x, y):
        c._on_press(ev(x=x, y=y))
        c._on_release(ev(x=x, y=y))


class ContractTest(unittest.TestCase):
    """Names, arguments and defaults of contracts.md section 3, which builder-ui codes against."""

    def sig(self, f):
        out = []
        for name, p in inspect.signature(f).parameters.items():
            if name == "self" or p.kind in (p.VAR_KEYWORD, p.VAR_POSITIONAL):
                continue
            out.append((name, None if p.default is p.empty else p.default))
        return out

    def test_exports(self):
        for name in ["Chart", "ScatterChart", "LineSeries", "LineChart", "BoxChart", "BarChart", "WaferMap",
                     "DieMap", "ImageView", "HeatMap", "Histogram", "categorical", "sequential", "diverging", "sequential_rgb",
                     "MISSING_COLOR", "nice_ticks", "format_tick"]:
            self.assertTrue(hasattr(plot, name), name)
        self.assertIsInstance(plot.MISSING_COLOR, str)

    def test_chart_base(self):
        self.assertEqual(self.sig(Chart.__init__), [("master", None), ("width", 480), ("height", 320)])
        self.assertEqual(self.sig(Chart.set_title), [("text", None)])
        self.assertEqual(self.sig(Chart.set_axis_labels), [("x", ""), ("y", "")])
        self.assertEqual(self.sig(Chart.clear), [])
        self.assertEqual(self.sig(Chart.set_empty_message), [("text", None)])
        self.assertEqual(self.sig(Chart.show_message), [("text", None), ("kind", "info")])
        self.assertEqual(self.sig(Chart.set_busy), [("busy", None), ("text", "Updating...")])
        self.assertEqual(self.sig(Chart.on_select), [("callback", None)])
        self.assertEqual(self.sig(Chart.on_hover), [("callback", None)])
        self.assertEqual(self.sig(Chart.reset_view), [])
        self.assertEqual(self.sig(Chart.export_png), [("path", None), ("scale", 2)])
        self.assertEqual(self.sig(Chart.render_image), [("scale", 2)])
        self.assertEqual(self.sig(Chart.redraw), [])

    def test_widgets(self):
        self.assertEqual(self.sig(ScatterChart.set_data),
                         [("x", None), ("y", None), ("color", None), ("groups", None), ("labels", None),
                          ("fit", False), ("identity", False), ("annotation", None),
                          ("marker", None), ("marker_names", None), ("fit_label", None),
                          ("identity_label", None), ("y_names", None)])
        self.assertEqual(self.sig(ScatterChart.set_selected), [("indices", None)])
        self.assertEqual(self.sig(LineChart.set_series), [("series", None), ("categories", None), ("band", None)])
        self.assertEqual(self.sig(LineChart.set_emphasis), [("names", None)])
        s = LineSeries("a", [1.0])
        self.assertEqual((s.x, s.color, s.width, s.emphasis, s.dashed, s.axis), (None, None, 1.0, False, False, "left"))
        self.assertEqual(self.sig(BoxChart.set_data), [("categories", None), ("samples", None), ("colors", None)])
        self.assertEqual(self.sig(BarChart.set_data),
                         [("labels", None), ("values", None), ("colors", None), ("horizontal", True),
                          ("secondary", None), ("value_format", "{:.3g}")])
        self.assertEqual(self.sig(BarChart.set_selected), [("index", None)])
        self.assertEqual(self.sig(WaferMap.set_dies),
                         [("xindex", None), ("yindex", None), ("values", None), ("labels", None), ("marked", None),
                          ("diverging_scale", False), ("vmin", None), ("vmax", None), ("unit", "")])
        self.assertEqual(self.sig(WaferMap.set_points),
                         [("x", None), ("y", None), ("values", None), ("radius", None), ("unit", "")])
        self.assertEqual(self.sig(WaferMap.set_selected), [("die", None)])
        self.assertEqual(self.sig(DieMap.set_points),
                         [("x", None), ("y", None), ("row", None), ("col", None), ("values", None), ("unit", "")])
        self.assertEqual(self.sig(DieMap.set_alignment),
                         [("x", None), ("y", None), ("labels", None), ("direction", True)])
        self.assertEqual(self.sig(DieMap.clear_alignment), [])
        self.assertEqual(self.sig(ImageView.set_image), [("image", None)])
        self.assertEqual(self.sig(ImageView.fit), [])
        self.assertEqual(self.sig(ImageView.actual_size), [])
        self.assertEqual(self.sig(HeatMap.set_data),
                         [("values", None), ("row_labels", None), ("col_labels", None),
                          ("diverging_scale", True), ("vmin", None), ("vmax", None), ("unit", ""),
                          ("value_format", "{:.3g}")])
        self.assertEqual(self.sig(HeatMap.set_selected), [("cell", None)])
        self.assertEqual(self.sig(Histogram.set_data),
                         [("values", None), ("bins", 30), ("marker", None), ("marker_label", ""), ("unit", "")])
        for cls in (ScatterChart, LineChart, BoxChart, BarChart, WaferMap, DieMap, ImageView, HeatMap,
                    Histogram):
            self.assertTrue(issubclass(cls, Chart))
            self.assertTrue(issubclass(cls, tk.Canvas))


class StatesTest(TkCase):
    def test_every_widget_states(self):
        for cls in (ScatterChart, LineChart, BoxChart, BarChart, WaferMap, DieMap, ImageView, HeatMap,
                    Histogram):
            c = self.make(cls)
            self.assertIn("No data", texts(c), cls.__name__)
            c.set_empty_message("Pick a feature on the left")
            self.assertIn("Pick a feature on the left", texts(c), cls.__name__)
            c.show_message("Only 1 wafer has TEM", "error")
            self.assertIn("Only 1 wafer has TEM", texts(c))
            c.set_title("Title here")
            self.assertIn("Title here", "\n".join(texts(c)))
            c.clear()
            self.assertIn("Pick a feature on the left", texts(c))

    def test_empty_arrays_show_the_empty_message(self):
        calls = [
            (ScatterChart, lambda c: c.set_data([], [])),
            (LineChart, lambda c: c.set_series([])),
            (LineChart, lambda c: c.set_series([LineSeries("a", [])])),
            (BoxChart, lambda c: c.set_data([], [])),
            (BarChart, lambda c: c.set_data([], [])),
            (WaferMap, lambda c: c.set_dies([], [], [])),
            (WaferMap, lambda c: c.set_points([], [], [])),
            (DieMap, lambda c: c.set_points([], [])),
            (ImageView, lambda c: c.set_image(None)),
            (HeatMap, lambda c: c.set_data([], [], [])),
            (HeatMap, lambda c: c.set_data(np.zeros((2, 0)), ["a", "b"], [])),
            (Histogram, lambda c: c.set_data([])),
            (Histogram, lambda c: c.set_data([np.nan, np.nan], marker=0.5)),
        ]
        for cls, call in calls:
            c = self.make(cls)
            c.set_empty_message("Nothing to show")
            call(c)
            self.root.update()
            self.assertIn("Nothing to show", texts(c), cls.__name__)
        c = self.make(ScatterChart)
        c.set_empty_message("Nothing to show")
        c.set_data([np.nan, 1.0], [2.0, np.nan])   # every pair has a NaN
        self.assertIn("Nothing to show", texts(c))

    def test_busy_keeps_the_drawing(self):
        c = self.make(ScatterChart)
        c.set_data([1, 2, 3], [3, 1, 2])
        # without a title there is no row above the plot for the text: a bar at the frame alone,
        # nothing over the data (W5-plot-outside, D-47)
        c.set_busy(True)
        self.assertNotIn("Updating...", texts(c))
        bar = c.find_withtag("busy")
        self.assertEqual([c.type(i) for i in bar], ["line"])
        self.assertLessEqual(c.bbox(bar[0])[3], c._tr.y0)
        c.set_busy(False)
        c.set_title("Scatter")      # the title row holds the text right of the title
        before = len(c.find_withtag("content"))
        c.set_busy(True)
        self.assertIn("Updating...", texts(c))
        self.assertEqual(len(c.find_withtag("content")), before)
        c.redraw()   # a redraw while busy keeps the note
        self.assertIn("Updating...", texts(c))
        c.set_busy(True, "Loading features...")
        self.assertIn("Loading features...", texts(c))
        c.set_busy(False)
        self.assertNotIn("Updating...", texts(c))
        self.assertEqual(len(c.find_withtag("busy")), 0)
        self.assertEqual(len(c.find_withtag("content")), before)

    def test_never_draws_under_40_pixels(self):
        c = self.make(ScatterChart, 30, 300)
        c.set_data([1, 2], [1, 2])
        self.assertEqual(len(c.find_all()), 0)

    def test_resize_is_debounced(self):
        c = self.make(ScatterChart)
        c.set_data([1, 2, 3], [1, 2, 3])
        count = {"n": 0}
        orig = c.redraw

        def counting():
            count["n"] += 1
            orig()
        c.redraw = counting
        c._on_configure(ev(width=600, height=400))   # a new widget's first size draws at once
        self.assertEqual(count["n"], 1)
        count["n"] = 0
        for w in (500, 510, 520, 530):
            c._on_configure(ev(width=w, height=300))
        self.assertEqual(count["n"], 0)
        time.sleep(0.06)
        self.root.update()
        self.assertEqual(count["n"], 1)


class ScatterTest(TkCase):
    def setUp(self):
        self.c = self.make(ScatterChart)
        self.x = np.array([0.0, 1.0, np.nan, 3.0, 4.0, 5.0])
        self.y = np.array([0.0, 2.0, 1.0, 1.0, 5.0, 3.0])
        self.c.set_data(self.x, self.y, labels=["p%d" % i for i in range(6)], fit=True, annotation="R2 = 0.5   n = 5")

    def pix(self, i):
        tr = self.c._tr
        return tr.px(self.x[i]), tr.py(self.y[i])

    def test_hover_and_select_give_the_index_as_passed(self):
        hovered, selected = [], []
        self.c.on_hover(hovered.append)
        self.c.on_select(selected.append)
        x, y = self.pix(3)
        self.c._on_motion(ev(x=x + 2, y=y))
        self.assertEqual(hovered, [3])
        self.assertIn("p3", "\n".join(texts(self.c)))   # the tooltip
        self.c._on_motion(ev(x=5, y=5))
        self.assertEqual(hovered, [3, None])
        self.click(self.c, *self.pix(4))
        self.assertEqual(selected, [4])
        self.assertTrue(self.c.find_withtag("overlay"))

    def test_annotation_fit_and_selection(self):
        self.assertIn("R2 = 0.5   n = 5", texts(self.c))
        self.c.set_selected([0, 1, 5])
        self.assertEqual(len(self.c.find_withtag("overlay")), 3)
        self.c.set_selected([])
        self.assertEqual(len(self.c.find_withtag("overlay")), 0)

    def test_zoom_pan_reset(self):
        tr = self.c._tr
        cx, cy = (tr.x0 + tr.x1) / 2, (tr.y0 + tr.y1) / 2
        span0 = tr.xhi - tr.xlo
        self.c._on_wheel(ev(x=cx, y=cy, delta=120))
        self.c.redraw()
        self.assertAlmostEqual(self.c._tr.xhi - self.c._tr.xlo, span0 * 0.8, places=6)
        before = self.c._tr.xlo
        self.c._on_press(ev(x=cx, y=cy))
        self.c._on_drag(ev(x=cx + 50, y=cy))
        self.c._on_release(ev(x=cx + 50, y=cy))
        self.c.redraw()
        self.assertLess(self.c._tr.xlo, before)   # dragged right: the view moved left
        self.c._on_double(ev(x=cx, y=cy))
        self.assertIsNone(self.c._view)
        self.assertAlmostEqual(self.c._tr.xhi - self.c._tr.xlo, span0)

    def test_groups_legend_more(self):
        g = ["G%d" % (i % 15) for i in range(30)]
        self.c.set_data(np.arange(30.0), np.arange(30.0), groups=g)
        t = texts(self.c)
        self.assertIn("G0", t)
        self.assertIn("+3 more", t)

    def test_color_wins_over_groups(self):
        self.c.set_data([1, 2], [1, 2], color=["#ff0000", "#00ff00"], groups=["a", "b"])
        self.assertNotIn("a", texts(self.c))   # no legend when colours are given

    def test_identity_equal_ranges(self):
        self.c.set_data([0, 10], [5, 30], identity=True)
        v = self.c._home_view()
        self.assertEqual((v[0], v[1]), (v[2], v[3]))
        tr = self.c._tr
        self.assertAlmostEqual(tr.x1 - tr.x0, tr.y1 - tr.y0)

    def test_raster_path(self):
        rs = np.random.RandomState(0)
        n = 50000
        self.c.set_data(rs.randn(n), rs.randn(n))
        self.assertTrue(self.c._pts.rastered)
        self.assertLess(len(self.c.find_all()), 200)     # one image, not 50,000 ovals
        self.assertEqual(len([i for i in self.c.find_all() if self.c.type(i) == "image"]), 1)
        tr = self.c._tr
        got = self.c._hit((tr.x0 + tr.x1) / 2, (tr.y0 + tr.y1) / 2)
        self.assertIsNotNone(got)
        self.assertTrue(0 <= got < n)


class LineTest(TkCase):
    def test_series_emphasis_legend_hover(self):
        c = self.make(LineChart)
        series = [LineSeries("die %d" % i, [1.0 + i * 0.1, 2.0, np.nan, 3.0]) for i in range(5)]
        series.append(LineSeries("mean", [1.2, 2.1, 2.5, 3.1], emphasis=True))
        series.append(LineSeries("TEM", [30, 31, 33, 34], axis="right", dashed=True, emphasis=True))
        c.set_series(series, categories=["P0", "P1", "P2", "P3"], band=([1, 1.8, 2.2, 2.8], [1.5, 2.4, 2.8, 3.4]))
        t = texts(c)
        self.assertIn("mean", t)
        self.assertIn("TEM", t)
        self.assertNotIn("die 0", t)          # the legend lists only the emphasised series
        self.assertIn("P0", t)
        self.assertIsNotNone(c._right_tr(c._tr))
        got = []
        c.on_hover(got.append)
        s = c._series[5]
        x, y = c._tr.px(s["x"][1]), c._tr.py(s["y"][1])
        c._on_motion(ev(x=x, y=y + 1))
        self.assertEqual(got[-1][1], 1)
        self.assertIsInstance(got[-1], tuple)
        c.set_emphasis(["die 2"])
        self.assertIn("die 2", texts(c))
        self.assertNotIn("mean", texts(c))


class BoxBarTest(TkCase):
    def test_box_scrolls_and_selects(self):
        c = self.make(BoxChart)
        rs = np.random.RandomState(0)
        cats = ["C%d" % i for i in range(40)]
        c.set_data(cats, [rs.randn(20) + i for i in range(40)])
        joined_t = "\n".join(texts(c))
        self.assertIn("of 40", joined_t)
        self.assertIn("n=20", texts(c))
        first0, _ = c._first_visible(c._tr)
        tr = c._tr
        c._on_wheel(ev(x=(tr.x0 + tr.x1) / 2, y=(tr.y0 + tr.y1) / 2, delta=-120))
        c.redraw()
        self.assertEqual(c._first_visible(c._tr)[0], first0 + 1)
        sel = []
        c.on_select(sel.append)
        tr = c._tr
        self.click(c, tr.px(3.0), (tr.y0 + tr.y1) / 2)
        self.assertEqual(sel, [3])

    def test_bars_negative_secondary_scroll(self):
        c = self.make(BarChart)
        c.set_data(["a", "b", "c"], [2.0, -1.0, 0.5], secondary=[1.0, 0.5, 0.0])
        tr = c._tr
        zero = tr.px(0.0)
        x0, _, x1, _ = c._bar_box(tr, 1)
        self.assertLess(min(x0, x1), zero - 1)    # the negative bar grows left of the zero line
        self.assertIn("50%", texts(c))
        self.assertIn("-1", texts(c))
        c.set_data(["f%d" % i for i in range(200)], np.arange(200.0) - 100, horizontal=True)
        self.assertIn("of 200", "\n".join(texts(c)))
        c.set_selected(150)
        first, last = c._first_visible(c._tr)
        self.assertTrue(first <= 150 <= last, (first, last))
        self.assertTrue(c.find_withtag("overlay"))
        c.set_data(["v%d" % i for i in range(5)], [1, 2, 3, -4, 5], horizontal=False)
        sel = []
        c.on_select(sel.append)
        tr = c._tr
        self.click(c, tr.px(2.0), (tr.y0 + tr.y1) / 2)
        self.assertEqual(sel, [2])
        c.set_selected(None)
        self.assertFalse(c.find_withtag("overlay"))

    def test_value_format_and_minus_zero(self):
        c = self.make(BarChart)
        c.set_data(["a", "b"], [-0.001, 0.25], value_format="{:.2f}")
        self.assertIn("0.00", texts(c))
        self.assertIn("0.25", texts(c))


class WaferTest(TkCase):
    def dies(self):
        xi, yi = np.meshgrid(np.arange(-4, 5), np.arange(-4, 5))
        xi, yi = xi.ravel(), yi.ravel()
        keep = xi ** 2 + yi ** 2 <= 17
        return xi[keep], yi[keep]

    def test_dies_hover_select_arrows(self):
        c = self.make(WaferMap)
        xi, yi = self.dies()
        v = xi * 1.0 + yi
        v[0] = np.nan
        c.set_dies(xi, yi, v, marked=(xi == 0), unit="nm")
        self.assertIn("nm", texts(c))
        tr = c._tr
        sel = []
        c.on_select(sel.append)
        self.click(c, tr.px(1.0), tr.py(2.0))
        self.assertEqual(sel, [(1, 2)])
        c._on_arrow(ev(keysym="Right"))
        self.assertEqual(sel[-1], (2, 2))
        c._on_arrow(ev(keysym="Down"))
        self.assertEqual(sel[-1], (2, 1))
        c._on_arrow(ev(keysym="Up"))
        self.assertEqual(sel[-1], (2, 2))
        c.set_selected((0, 0))
        self.assertTrue(c.find_withtag("overlay"))
        c.set_selected(None)
        self.assertFalse(c.find_withtag("overlay"))
        self.assertIsNone(c._hit(1, 1))

    def test_points_with_outline(self):
        c = self.make(WaferMap)
        c.set_points([0, 50, -50], [0, 20, -30], [1.0, 2.0, 3.0], radius=150.0)
        tr = c._tr
        self.assertEqual(c._hit(tr.px(50.0), tr.py(20.0)), 1)
        self.assertLessEqual(tr.xlo, -150)


class DieMapTest(TkCase):
    def setUp(self):
        self.c = self.make(DieMap, 700, 450)
        xs, ys, rows, cols = [], [], [], []
        for r in range(3):
            for k in range(5):
                xs.append(10.0 + 20 * k)
                ys.append(10.0 + 15 * r)
                rows.append(r)
                cols.append(k)
        self.xs, self.ys = np.array(xs), np.array(ys)
        self.c.set_points(self.xs, self.ys, row=rows, col=cols, values=self.xs + self.ys, unit="nm")

    def test_guides_labels_and_equal_scale(self):
        t = texts(self.c)
        for s in ("Row 0", "Row 2", "Col 0", "Col 4"):
            self.assertIn(s, t)
        tr = self.c._tr
        self.assertAlmostEqual(tr.sx, tr.sy)

    def test_alignment_labels_arrow_and_clear(self):
        idx = [9, 8, 7, 6, 5]   # row 1, reversed
        self.c.set_alignment(self.xs[idx], self.ys[idx], ["T1", "T2", "T3", "T4", "T5"], direction=True)
        t = texts(self.c)
        for s in ("T1", "T5"):
            self.assertIn(s, t)
        self.assertTrue("TEM order" in t or "TEM" in t)     # the band's name, outside the frame
        arrows = [i for i in self.c.find_all() if self.c.type(i) == "line" and self.c.itemcget(i, "arrow") == "last"]
        self.assertEqual(len(arrows), 1)
        x0, y0, x1, y1 = self.c.coords(arrows[0])
        self.assertLess(x1, x0)    # reversed: the arrow points left
        self.assertIn("T1", self.c._tip_text(9))
        self.c.clear_alignment()
        self.assertNotIn("T1", texts(self.c))
        self.c.set_alignment(self.xs[idx], self.ys[idx], ["T1", "T2", "T3", "T4", "T5"], direction=False)
        arrows = [i for i in self.c.find_all() if self.c.type(i) == "line" and self.c.itemcget(i, "arrow") == "last"]
        self.assertEqual(arrows, [])

    def test_hover_gives_point_index(self):
        got = []
        self.c.on_hover(got.append)
        tr = self.c._tr
        self.c._on_motion(ev(x=tr.px(self.xs[7]), y=tr.py(self.ys[7])))
        self.assertEqual(got, [7])
        self.assertIn("Row 1", self.c._tip_text(7))


class ImageViewTest(TkCase):
    def test_fit_actual_size_and_visible_part_only(self):
        c = self.make(ImageView, 500, 400)
        a = (np.arange(3000 * 2000) % 251).reshape(2000, 3000).astype(np.uint16) * 200
        c.set_image(Image.fromarray(a))
        c.set_title("Site 12")
        self.assertTrue(any(s.startswith("Site 12") and s.endswith("%") for s in texts(c)))
        self.assertLess(c._tr.sx, 0.2)
        c.actual_size()
        self.assertAlmostEqual(c._tr.sx, 1.0)
        imgs = [i for i in c.find_all() if c.type(i) == "image"]
        self.assertEqual(len(imgs), 1)
        ph = c._photos[0]
        self.assertLessEqual(ph.width(), 500)
        self.assertLessEqual(ph.height(), 400)
        got = c._hit(250, 200)
        self.assertIsInstance(got, tuple)
        self.assertIn("value", c._tip_text(got))
        c.fit()
        self.assertLess(c._tr.sx, 0.2)
        c.set_image(None)
        self.assertIn("No data", texts(c))

    def test_modes(self):
        c = self.make(ImageView, 300, 200)
        for img in (Image.new("RGBA", (40, 30), (255, 0, 0, 128)), Image.new("F", (40, 30), 3.5),
                    Image.new("P", (40, 30)), Image.new("1", (40, 30))):
            c.set_image(img)
            self.assertEqual(len([i for i in c.find_all() if c.type(i) == "image"]), 1)


ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class ProcessTest(unittest.TestCase):
    def run_py(self, *args):
        import subprocess
        import sys
        # D-18: a child of a test never takes the foreground. Tk activates the first frame window a
        # process makes; the gallery's bare `tk.Tk()` took the foreground that way. The gallery child
        # runs through tests/plot/_gallery_child.py (a quiet root); the others get the same switch and
        # a STARTUPINFO that asks for no activation, as tests/ui/helpers.py does.
        env = dict(os.environ)
        env["SEMLAB_BACKGROUND"] = "1"
        kw = {"env": env}
        if sys.platform == "win32":
            si = subprocess.STARTUPINFO()
            si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            si.wShowWindow = 4          # SW_SHOWNOACTIVATE
            kw["startupinfo"] = si
        return subprocess.run([sys.executable, "-B"] + list(args), cwd=ROOT, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, universal_newlines=True, timeout=120, **kw)

    def test_import_is_light(self):
        # the window must be on screen before scipy or pandas load (ui.md section 2)
        r = self.run_py("-c", "import sys, semlab.plot; "
                              "print(sorted(m for m in ('scipy', 'pandas', 'sklearn', 'matplotlib') if m in sys.modules))")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(r.stdout.strip().splitlines()[-1], "[]")

    def test_gallery_exports(self):
        folder = tempfile.mkdtemp(prefix="semlab_gallery_")
        self.addCleanup(shutil.rmtree, folder, True)
        r = self.run_py("-m", "tests.plot._gallery_child", "--export", folder, "--resolution", "1")
        self.assertEqual(r.returncode, 0, r.stdout)
        names = sorted(os.listdir(folder))
        self.assertEqual(len(names), 24, names)     # 11 of page 1, 6 at the owner's scale, 7 folds
        self.assertIn("diemap.png", names)
        self.assertIn("scale_diemap_line.png", names)
        self.assertIn("folds_heat_600x40.png", names)
        self.assertIn("folds_hist_far.png", names)


class ExportTest(TkCase):
    def test_every_widget_exports_a_real_png(self):
        from semlab.plot import gallery
        frame = tk.Frame(self.root)
        frame.pack()
        self.addCleanup(frame.destroy)
        widgets = gallery.build(frame, width=420, height=300)
        self.root.update()
        gallery.fill(widgets)
        self.root.update()
        kinds = set(type(w).__name__ for w in widgets.values())
        self.assertEqual(kinds, {"ScatterChart", "LineChart", "BoxChart", "BarChart", "WaferMap", "DieMap",
                                 "ImageView"})
        folder = tempfile.mkdtemp(prefix="semlab_plot_")
        self.addCleanup(shutil.rmtree, folder, True)
        paths = gallery.export_all(widgets, folder, scale=2)
        for path in paths:
            img = Image.open(path)
            self.assertEqual(img.size, (840, 600), path)
            a = np.asarray(img.convert("RGB")).reshape(-1, 3)
            colours = np.unique(a[::7], axis=0)
            self.assertGreater(len(colours), 10, os.path.basename(path))
        # the page at the owner's scale exports real pictures too
        page2 = tk.Frame(self.root)
        page2.pack()
        self.addCleanup(page2.destroy)
        scale_widgets = gallery.build_scale(page2)
        self.root.update()
        gallery.fill_scale(scale_widgets)
        self.root.update()
        for path in gallery.export_all(scale_widgets, folder, scale=1, prefix="scale_"):
            a = np.asarray(Image.open(path).convert("RGB")).reshape(-1, 3)
            self.assertGreater(len(np.unique(a[::5], axis=0)), 10, os.path.basename(path))
        # and the page of the validation folds (heat maps, histograms)
        page3 = tk.Frame(self.root)
        page3.pack()
        self.addCleanup(page3.destroy)
        fold_widgets = gallery.build_folds(page3)
        self.root.update()
        gallery.fill_folds(fold_widgets)
        self.root.update()
        for path in gallery.export_all(fold_widgets, folder, scale=1, prefix="folds_"):
            a = np.asarray(Image.open(path).convert("RGB")).reshape(-1, 3)
            self.assertGreater(len(np.unique(a[::5], axis=0)), 10, os.path.basename(path))
        # the states export too
        widgets["box"].show_message("No values", "error")
        p = os.path.join(folder, "msg.png")
        widgets["box"].export_png(p, scale=1)
        self.assertGreater(len(np.unique(np.asarray(Image.open(p).convert("L")))), 1)

    def test_render_image_is_what_export_png_writes(self):
        """E-632: `render_image` gives the Pillow image; `export_png` saves exactly it, and the
        image can be encoded in another thread."""
        import threading
        c = self.make(LineChart, 520, 330)
        c.set_series([LineSeries("a", [1.0, 3.0, 2.0, 4.0], x=[0, 1, 2, 3], emphasis=True),
                      LineSeries("found", [3.0, 2.0], x=[1, 2], marker="cross", line=False)])
        folder = tempfile.mkdtemp(prefix="semlab_plot_")
        self.addCleanup(shutil.rmtree, folder, True)
        for scale in (1, 2):
            img = c.render_image(scale)
            self.assertEqual(img.mode, "RGB")
            self.assertEqual(img.size, (520 * scale, 330 * scale))
            p = os.path.join(folder, "e%d.png" % scale)
            c.export_png(p, scale)
            self.assertTrue(np.array_equal(np.asarray(img), np.asarray(Image.open(p).convert("RGB"))))
        before = c.itemcget(c.find_all()[0], "tags") if c.find_all() else ""
        q = os.path.join(folder, "thread.png")
        t = threading.Thread(target=lambda: img.save(q, "PNG"))
        t.start()
        t.join()
        self.assertTrue(np.array_equal(np.asarray(img), np.asarray(Image.open(q).convert("RGB"))))
        self.assertEqual(before, c.itemcget(c.find_all()[0], "tags") if c.find_all() else "")


if __name__ == "__main__":
    unittest.main()
