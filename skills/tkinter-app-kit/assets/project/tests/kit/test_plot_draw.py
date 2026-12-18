"""How a chart draws: one image for many marks, one draw per Tk pass, named result lines, markers,
the heat map's colour bar, the hover, and the time each of these takes.

The defects behind these tests: 3,900 ovals that took 360 ms to paint, a redraw per resize event, a
chart in a hidden tab that drew anyway, a fitted line nobody could tell from y = x, value colours
that a shading pass turned into other values, dashes that looked different once the line became an
image, an image item whose image had been freed.
"""
import gc
import math
import os
import random
import re
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
import unittest
import weakref

from tkkit import plot
from tkkit.plot import _num, gallery, palette, raster, scatter, style
from tkkit.plot.rules import check_chart

from . import _b_helper as H


def tearDownModule():
    H.assert_no_window_seen(__name__)


def cloud(n, seed=1):
    rnd = random.Random(seed)
    xs = [rnd.gauss(50.0, 15.0) for _ in range(n)]
    return xs, [0.8 * x + rnd.gauss(8.0, 6.0) for x in xs]


def arrays(n, seed=1):
    """n points as numpy arrays when numpy is there (the usual input of a large chart), else lists."""
    np = _num.numpy_or_none()
    if np is None:
        return cloud(n, seed)
    rs = np.random.RandomState(seed)
    x = rs.normal(50.0, 15.0, n)
    return x, 0.8 * x + rs.normal(8.0, 6.0, n)


def kinds(chart, tag="marks"):
    out = {}
    for item in chart.find_withtag(tag):
        out[chart.type(item)] = out.get(chart.type(item), 0) + 1
    return out


def pixel(chart, item, x, y):
    """(r, g, b) of a pixel of the photo behind an image item."""
    got = chart.tk.call(chart.itemcget(item, "image"), "get", int(x), int(y))
    return tuple(int(v) for v in (got.split() if isinstance(got, str) else got))[:3]


class Raster(H.HeadlessCase):
    """Guarantee 6: above the threshold the marks are one image."""

    def test_points_above_the_threshold_are_one_image(self):
        c = self.chart(plot.ScatterChart, (640, 420))
        xs, ys = cloud(800)
        c.set_data(xs, ys, name="few")
        self.draw(c)
        self.assertFalse(c.rastered)
        self.assertEqual(kinds(c), {"oval": 800})
        xs, ys = cloud(5000)
        c.set_data(xs, ys, name="many")
        lay = self.draw(c)
        self.assertTrue(c.rastered)
        self.assertEqual(kinds(c), {"image": 1})
        self.assertEqual(c.drawn_points, 5000)
        self.assertEqual(lay.left_out, [])
        self.assertEqual(check_chart(c), [])
        self.assertEqual(c.test_state()["photos"], 1)

    def test_the_image_holds_background_grid_and_points(self):
        """Opaque: the background and the grid are painted into it (a sparse RGBA image costs Tk
        a clip region per transparent run)."""
        c = self.chart(plot.ScatterChart, (640, 420), style=style.DEFAULT.with_(density_shade=False))
        xs, ys = cloud(5000)
        c.set_data(xs, ys, name="many", color="#D55E00", marker="square")
        lay = self.draw(c)
        item = c.find_withtag("marks")[0]
        seen = set()
        w, h = int(lay.plot.width), int(lay.plot.height)
        for y in range(2, h - 2, 7):
            for x in range(2, w - 2, 5):
                seen.add(pixel(c, item, x, y))
        self.assertEqual(seen, set([(255, 255, 255), palette.hex_to_rgb(c.style.grid), palette.hex_to_rgb("#D55E00")]))
        gx = int(round(lay.ticks["x"][1] - lay.plot.x0))
        self.assertIn(palette.hex_to_rgb(c.style.grid), set(pixel(c, item, gx, y) for y in range(1, 12)))

    def test_without_numpy_points_are_thinned_and_the_chart_says_so(self):
        c = self.chart(plot.ScatterChart, (640, 420))
        _num.FORCE_PURE = True
        try:
            xs, ys = cloud(5000)
            c.set_data(xs, ys, name="many")
            lay = self.draw(c)
            self.assertFalse(c.rastered)
            self.assertLessEqual(c.drawn_points, c.style.raster_threshold)
            self.assertEqual(kinds(c), {"oval": c.drawn_points})
            said = [s for s in lay.left_out if s.startswith("marks:")]
            self.assertEqual(len(said), 1, lay.left_out)
            self.assertIn("every 5-th point", said[0])
            self.assertIn("numpy is not installed", said[0])
            self.assertEqual(check_chart(c), [])
            hit = c.hover_at(*self.centre_of_first_oval(c))
            self.assertIsNotNone(hit)
        finally:
            _num.FORCE_PURE = False

    @staticmethod
    def centre_of_first_oval(c):
        x0, y0, x1, y1 = c.coords([i for i in c.find_withtag("marks") if c.type(i) == "oval"][0])
        return (x0 + x1) / 2.0, (y0 + y1) / 2.0

    def test_without_pillow_tk_reads_the_image_itself(self):
        np = _num.numpy_or_none()
        if np is None:
            self.skipTest("numpy is not installed")
        _num.pillow_or_none()
        had = _num._CACHE["pil"]
        _num._CACHE["pil"] = None
        try:
            c = self.chart(plot.ScatterChart, (640, 420))
            xs, ys = cloud(5000)
            c.set_data(xs, ys, name="many")
            lay = self.draw(c)
            self.assertTrue(c.rastered)
            self.assertEqual(kinds(c), {"image": 1})
            self.assertEqual(lay.left_out, [])
            self.assertEqual(c.tk.call(c.itemcget(c.find_withtag("marks")[0], "image"), "cget", "-format") or "ppm",
                             "ppm")
            line = self.chart(gallery.line_200000, (640, 420))
            lay = self.draw(line)
            self.assertFalse(line.rastered)
            self.assertEqual(set(kinds(line)), set(["line"]))
            self.assertTrue(any("Pillow is not installed" in s for s in lay.left_out), lay.left_out)
            widths = set(float(line.itemcget(i, "width")) for i in line.find_withtag("marks"))
            self.assertEqual(widths, set([1.0]), "crowded canvas lines stay one pixel wide")
            self.assertEqual(check_chart(line), [])
            heat = self.chart(gallery.heatmap_large, (640, 420))
            self.draw(heat)
            self.assertTrue(heat.rastered)
            self.assertEqual(check_chart(heat), [])
        finally:
            _num._CACHE["pil"] = had

    def test_a_long_line_is_reduced_per_pixel_column_and_drawn_as_one_image(self):
        if _num.numpy_or_none() is None or _num.pillow_or_none() is None:
            self.skipTest("numpy and Pillow are not both installed")
        c = self.chart(gallery.line_200000, (900, 520))
        lay = self.draw(c)
        self.assertTrue(c.rastered)
        self.assertEqual(kinds(c), {"image": 1})
        self.assertLessEqual(c.drawn_vertices, 4 * (lay.plot.width + 1))
        self.assertEqual(lay.left_out, [])
        payload = c.hover_at((lay.plot.x0 + lay.plot.x1) / 2.0, (lay.plot.y0 + lay.plot.y1) / 2.0)
        if payload is not None:
            self.assertIn("x", c.point(payload))

    def test_without_numpy_a_long_line_is_thinned_and_says_so(self):
        _num.FORCE_PURE = True
        try:
            c = self.chart(plot.LineChart, (640, 420))
            c.set_data([plot.Series("long", y=[math.sin(i / 50.0) for i in range(20000)])])
            lay = self.draw(c)
            self.assertFalse(c.rastered)
            self.assertLessEqual(c.drawn_vertices, c.style.raster_threshold + 2)
            self.assertTrue(any(s.startswith("marks: every 20-th vertex") for s in lay.left_out), lay.left_out)
            self.assertEqual(check_chart(c), [])
            heat = self.chart(plot.HeatmapChart, (640, 420))
            heat.set_data([[float((r * c2) % 17) for c2 in range(50)] for r in range(600)])
            lay = self.draw(heat)
            self.assertFalse(heat.rastered)
            self.assertTrue(any(s.startswith("marks:") for s in lay.left_out), lay.left_out)
            self.assertLessEqual(len(heat.find_withtag("marks")), 4 * heat.style.raster_threshold)
            self.assertEqual(check_chart(heat), [])
        finally:
            _num.FORCE_PURE = False

    def test_an_image_item_never_outlives_its_photo(self):
        """Tk reads an image item's image again on any itemconfigure, also one that hides it."""
        if _num.numpy_or_none() is None:
            self.skipTest("numpy is not installed")
        c = self.chart(plot.ScatterChart, (640, 420))
        xs, ys = cloud(3000)
        c.set_data(xs, ys, name="a")
        self.draw(c)
        names = len(c.tk.call("image", "names"))
        for i in range(20):
            c.set_data(xs, ys, name="a %d" % i)
            self.draw(c)
            c.itemconfigure("marks", state="hidden")
            c.itemconfigure("marks", state="normal")
        c.suspend()
        c.set_data(xs[:2000], ys[:2000], name="b")
        H.pump(self.root, 40)
        c.itemconfigure("marks", state="hidden")
        c.resume()
        self.draw(c)
        self.assertEqual(c.test_state()["photos"], 1)
        self.assertLessEqual(len(c.tk.call("image", "names")), names + 1, "a photo is let go with its item")
        c.set_data(xs[:10], ys[:10], name="few")
        self.draw(c)
        self.assertEqual(c.test_state()["photos"], 0)

    def test_fonts_are_let_go_on_the_tk_thread(self):
        """A Font object left to the garbage collector deletes its Tk font from whichever thread
        collects it; from a thread that is not Tk's that call waits a second per font for a main
        loop. The chart deletes its fonts itself, when the scale changes and when it is destroyed
        (alone or with its window), so a collection on a worker thread has no Tk call to make."""
        c = self.chart(plot.ScatterChart, (480, 320))
        c.set_titles("t", x="x", y="y")
        c.set_data([1, 2, 3], [1, 2, 3], name="a")
        self.draw(c)
        first = c.test_state()["fonts"]
        self.assertGreaterEqual(len(first), 3)
        self.assertTrue(set(first) <= set(tkfont.names(self.root)))
        c.set_scale(1.25)
        self.draw(c)
        second = c.test_state()["fonts"]
        self.assertFalse(set(first) & set(second))
        self.assertFalse(set(first) & set(tkfont.names(self.root)), "the old scale's fonts are gone")
        self._charts.remove(c)
        c.destroy()
        self.assertEqual(c.test_state()["fonts"], [])
        self.assertFalse(set(second) & set(tkfont.names(self.root)))
        del c
        gc.collect()                    # what earlier tests left is not this test's
        gc.disable()
        try:
            root = H.make_root((480, 320), 1.0)
            try:
                other = plot.LineChart(root)
                other.set_titles("t", x="x", y="y")
                other.set_data({"a": [3, 1, 2], "b": [1, 2, 3]})
                H.show(root, other, (480, 320))
                self.assertGreaterEqual(len(other.test_state()["fonts"]), 3)
            finally:
                H.close(root)
            self.assertEqual(other.test_state()["fonts"], [], "a chart destroyed with its window lets go as well")
            gone = weakref.ref(other)
            del other
            took = []

            def collect():
                t0 = time.perf_counter()
                gc.collect()
                took.append(time.perf_counter() - t0)
            worker = threading.Thread(target=collect, daemon=True)
            worker.start()
            worker.join(30.0)
            self.assertTrue(took, "the collection on a worker thread came back")
            self.assertIsNone(gone(), "the chart was collected on the worker thread")
            self.assertLess(took[0], 0.8, "no Font waited for Tk there (a second each when one does)")
        finally:
            gc.enable()

    def test_value_colours_are_never_shaded(self):
        """A cell's pixel is the colour the colour bar gives its value, in the image as in items."""
        np = _num.numpy_or_none()
        vals = [[float((r * 7 + col * 3) % 23) for col in range(50)] for r in range(600)]
        vals[300][25] = float("nan")
        heat = self.chart(plot.HeatmapChart, (700, 700))
        heat.set_data(vals, colorbar_title="value")
        lay = self.draw(heat)
        self.assertTrue(lay.value_coded)
        self.assertFalse(lay.shaded)
        if np is not None:
            self.assertTrue(heat.rastered)
            item = heat.find_withtag("marks")[0]
            cw, ch = lay.plot.width / 50.0, lay.plot.height / 600.0
            for r, col in ((0, 0), (10, 4), (299, 49), (599, 0), (300, 25), (451, 17)):
                want = palette.value_colors([vals[r][col]], (0.0, 22.0), "sequential", heat.style.missing)[0]
                got = pixel(heat, item, (col + 0.5) * cw, (r + 0.5) * ch)
                self.assertEqual(got, palette.hex_to_rgb(want), "cell %d, %d" % (r, col))
        small = self.chart(plot.HeatmapChart, (480, 360))
        grid = [[0.0, 1.0, 2.0], [3.0, float("nan"), 5.0]]
        small.set_data(grid, rows=["a", "b"], cols=["x", "y", "z"])
        self.draw(small)
        fills = [small.itemcget(i, "fill") for i in small.find_withtag("marks") if small.type(i) == "rectangle"]
        want = palette.value_colors([v for row in grid for v in row], (0.0, 5.0), "sequential", small.style.missing)
        self.assertEqual(sorted(fills), sorted(want))
        sc = self.chart(plot.ScatterChart, (480, 360))
        xs, ys = cloud(50)
        sc.set_data(xs, ys)
        lay = self.draw(sc)
        self.assertEqual((lay.value_coded, lay.shaded), (False, True), "a series colour names a group: it may shade")


class Scheduling(H.HeadlessCase):
    """Guarantee 7: one draw per Tk pass, a debounced resize, no draw while unseen."""

    def test_many_requests_in_one_pass_are_one_draw(self):
        c = self.chart(plot.ScatterChart, (640, 420))
        xs, ys = cloud(100)
        c.set_data(xs, ys)
        self.draw(c)
        before = c.test_state()["draws"]
        c.set_data(xs, ys, groups=["ab"[i % 2] for i in range(100)])
        c.set_titles("a title", "x", "y")
        c.set_legend("bottom")
        c.set_note("note")
        for _ in range(5):
            c.redraw()
        self.assertTrue(c.test_state()["pending"])
        self.assertEqual(c.test_state()["draws"], before, "nothing is drawn before the pass ends")
        self.draw(c)
        self.assertEqual(c.test_state()["draws"], before + 1)
        self.assertFalse(c.test_state()["pending"])

    def test_a_resize_is_waited_out(self):
        c = self.chart(plot.ScatterChart, (640, 420), style=style.DEFAULT.with_(resize_debounce_ms=400))
        xs, ys = cloud(100)
        c.set_data(xs, ys)
        self.draw(c)
        before = c.test_state()["draws"]
        t0 = time.perf_counter()
        for i in range(12):
            c.place(x=0, y=0, width=640 - 10 * i, height=420 - 5 * i)
            self.root.update()
        took = time.perf_counter() - t0
        if took < 0.35:
            self.assertEqual(c.test_state()["draws"], before, "no draw while the size keeps changing")
            self.assertTrue(c.test_state()["pending"])
        self.assertEqual(c.layout().size, (530, 365), "the layout is of the new size already")
        self.draw(c)
        self.assertEqual(c.test_state()["draws"], before + 1, "one draw for twelve sizes")
        self.assertEqual(c.test_state()["size"], (530, 365))

    def test_the_first_size_draws_without_waiting(self):
        c = plot.ScatterChart(self.root, scale=1.0, style=style.DEFAULT.with_(resize_debounce_ms=5000))
        self._charts.append(c)
        c.set_data([1, 2, 3], [1, 2, 3])
        c.place(x=0, y=0, width=500, height=300)
        for _ in range(5):
            self.root.update()
        self.assertGreaterEqual(c.test_state()["draws"], 1)
        self.assertEqual(c.test_state()["size"], (500, 300))
        self.assertEqual(c.test_state()["shown"], "data")

    def test_a_chart_that_is_not_shown_does_not_draw(self):
        holder = tk.Frame(self.root)            # never given a place: its chart is not viewable
        c = plot.ScatterChart(holder, scale=1.0)
        c.pack()
        self._charts.append(c)
        xs, ys = cloud(100)
        c.set_data(xs, ys, name="a")
        H.pump(self.root, 80)
        state = c.test_state()
        self.assertEqual((state["draws"], state["stale"]), (0, True))
        self.assertTrue(c.is_stale())
        self.assertEqual(c.find_all(), ())
        self.assertEqual(c.layout().shown, "data", "the layout is planned without a draw")
        self.assertEqual(check_chart(c), [])
        holder.place(x=0, y=0, width=480, height=320)
        self.draw(c)
        self.assertGreaterEqual(c.test_state()["draws"], 1)
        self.assertFalse(c.is_stale())
        self.assertTrue(c.find_withtag("marks"))
        holder.destroy()

    def test_draw_now_draws_a_chart_nobody_sees(self):
        """For a capture: a chart in a window that was never mapped still has a picture."""
        holder = tk.Frame(self.root)
        c = plot.BarChart(holder, scale=1.0, width=400, height=260)
        c.pack()
        self._charts.append(c)
        c.set_data(["a", "b", "c"], [1, 2, 3])
        c.draw_now()
        self.assertEqual(kinds(c), {"rectangle": 3})
        self.assertEqual(c.test_state()["size"], (400, 260))
        holder.destroy()

    def test_a_suspended_chart_waits_for_resume(self):
        c = self.chart(plot.LineChart, (640, 420))
        c.set_data([1, 2, 3, 2])
        self.draw(c)
        before = c.test_state()["draws"]
        c.suspend()
        c.set_data([3, 2, 1, 2, 3])
        c.set_titles("changed while hidden")
        H.pump(self.root, 80)
        self.assertEqual(c.test_state()["draws"], before)
        self.assertTrue(c.is_stale())
        self.assertEqual([t.text for t in c.layout().texts if t.role == "title"], ["changed while hidden"])
        c.resume()
        self.draw(c)
        self.assertEqual(c.test_state()["draws"], before + 1)
        self.assertFalse(c.is_stale())

    def test_text_is_measured_through_one_cache(self):
        """A Tk measure is a round trip: 95 of them were half of a chart's build time."""
        here = os.path.dirname(os.path.abspath(plot.__file__))
        uses = {}
        for name in sorted(os.listdir(here)):
            if name.endswith(".py"):
                with open(os.path.join(here, name), encoding="utf-8") as fh:
                    text = fh.read()
                uses[name] = (len(re.findall(r"\.measure\(", text)), len(re.findall(r"create_text\(", text)))
        self.assertEqual(dict((k, v[0]) for k, v in uses.items() if v[0]), {"core.py": 1}, "one measure call: _tw")
        self.assertEqual(dict((k, v[1]) for k, v in uses.items() if v[1]), {"core.py": 2},
                         "texts are drawn by the plan's painter and the hover tip only")
        c = self.chart(gallery.scatter_groups, (640, 420))
        self.draw(c)
        calls = []
        real = tkfont.Font.measure
        tkfont.Font.measure = lambda font, text, *a, **k: calls.append(text) or real(font, text, *a, **k)
        try:
            c.redraw()
            self.draw(c)
            c.place(x=0, y=0, width=641, height=420)
            self.draw(c)
        finally:
            tkfont.Font.measure = real
        self.assertEqual(calls, [], "a redraw of the same texts measures nothing again")


class ResultLines(H.HeadlessCase):
    """Guarantee 8: fit and reference lines are named; markers are a per-series option."""

    def test_fit_and_identity_are_named_with_slope_and_intercept(self):
        xs, ys = cloud(300, seed=4)
        n = float(len(xs))
        mx, my = sum(xs) / n, sum(ys) / n
        slope = sum((a - mx) * (b - my) for a, b in zip(xs, ys)) / sum((a - mx) ** 2 for a in xs)
        icept = my - slope * mx
        c = self.chart(plot.ScatterChart, (760, 480))
        c.set_data(xs, ys, name="sample", fit=True, identity=True)
        lay = self.draw(c)
        names = [t.full for t in lay.texts if t.role == "legend"]
        self.assertEqual(names[0], "sample")
        self.assertEqual(names[-1], "y = x")
        m = re.match(r"fit: y = (-?[\d.]+) x ([+-]) ([\d.]+)$", names[1])
        self.assertTrue(m, names[1])
        self.assertAlmostEqual(float(m.group(1)), slope, delta=0.006)
        named = float(m.group(3)) * (-1 if m.group(2) == "-" else 1)
        self.assertAlmostEqual(named, icept, delta=0.006 * abs(icept) + 0.01)
        got = plot.least_squares(xs, ys)
        self.assertAlmostEqual(got[0], slope, places=9)
        self.assertAlmostEqual(got[1], icept, places=7)
        self.assertEqual(names[1], scatter.fit_text(got, with_r2=False))
        self.assertEqual([t.text for t in lay.texts if t.role == "legend"], names, "no legend name is cut")
        self.assertEqual(lay.plot.width, lay.plot.height, "y = x is drawn in a square plot")
        ref = c.find_withtag("reference")
        self.assertGreater(len(ref), 5, "the fitted line and the pieces of the dashed y = x")
        self.assertEqual(set(c.itemcget(i, "fill") for i in ref), set([c.style.reference]))
        entries = c._legend_entries()
        self.assertEqual([(e.kind, e.dashed) for e in entries], [("marker", False), ("line", False), ("line", True)])
        c.set_legend("none")
        lay = self.draw(c)
        caption = [t.full for t in lay.texts if t.role == "caption"]
        self.assertEqual(caption, ["solid line: %s; dashed line: y = x" % scatter.fit_text(got)])
        self.assertRegex(caption[0], r"\(R2 0\.\d+\)", "the caption has the room to add the R2")
        c.set_data(xs, ys, name="sample")
        lay = self.draw(c)
        self.assertEqual([t for t in lay.texts if t.role == "caption"], [])
        self.assertEqual(c.find_withtag("reference"), ())

    def test_a_fit_needs_two_points_and_a_spread(self):
        self.assertIsNone(plot.least_squares([1.0], [2.0]))
        self.assertIsNone(plot.least_squares([1.0, 1.0, 1.0], [2.0, 3.0, 4.0]))
        self.assertEqual(plot.least_squares([0.0, 1.0, 2.0], [1.0, 3.0, 5.0])[:2], (2.0, 1.0))
        c = self.chart(plot.ScatterChart, (480, 360))
        c.set_data([1.0], [2.0], fit=True, identity=True)
        self.assertEqual(check_chart(c), [])
        c.set_data([float("nan"), 1.0, 2.0], [1.0, float("inf"), 2.0], fit=True)
        lay = self.draw(c)
        self.assertEqual(c.drawn_points, 1)
        self.assertEqual(check_chart(c), [])
        self.assertEqual(lay.shown, "data")

    def test_markers_are_an_option_of_the_series(self):
        xs, ys = cloud(30)
        c = self.chart(plot.ScatterChart, (640, 420))
        c.set_data(series=[plot.Series("hollow", xs[:10], ys[:10], marker="hollow"),
                           plot.Series("diamond", xs[10:20], ys[10:20], marker="diamond"),
                           plot.Series("ringed", xs[20:], ys[20:], marker="ringed", color="#000000")])
        self.draw(c)
        self.assertEqual(kinds(c), {"oval": 10 + 20, "polygon": 10})
        hollow = [i for i in c.find_withtag("marks") if c.type(i) == "oval"][0]
        self.assertEqual(c.itemcget(hollow, "fill"), c.style.bg)
        self.assertEqual(c.itemcget(hollow, "outline"), c.style.palette[0])
        self.assertEqual(kinds(c, "legend"), {"oval": 1 + 2, "polygon": 1}, "the legend shows each series' marker")
        self.assertEqual(check_chart(c), [])

    def test_markers_look_the_same_in_the_image(self):
        np = _num.numpy_or_none()
        if np is None:
            self.skipTest("numpy is not installed")
        rs = np.random.RandomState(2)
        c = self.chart(plot.ScatterChart, (640, 420), style=style.DEFAULT.with_(density_shade=False))
        tr_of = lambda: c._drawn.tr     # noqa: E731
        for marker, centre_filled in (("circle", True), ("hollow", False), ("square", True)):
            x, y = rs.uniform(0, 100, 1500), rs.uniform(0, 100, 1500)
            x[0], y[0] = 50.0, 200.0                # one point far from the others
            c.set_data(x, y, name=marker, marker=marker, color="#0072B2")
            lay = self.draw(c)
            self.assertTrue(c.rastered, marker)
            item = c.find_withtag("marks")[0]
            px = float(tr_of().px(50.0)) - lay.plot.x0
            py = float(tr_of().py(200.0)) - lay.plot.y0
            got = pixel(c, item, round(px), round(py))
            ring = set(pixel(c, item, round(px) + dx, round(py)) for dx in (-4, -3, -2, 2, 3, 4))
            if centre_filled:
                self.assertEqual(got, palette.hex_to_rgb("#0072B2"), marker)
            else:
                self.assertNotEqual(got, palette.hex_to_rgb("#0072B2"), "a hollow marker is open in the image too")
                self.assertIn(palette.hex_to_rgb("#0072B2"), ring)

    def test_after_ten_series_the_marker_changes(self):
        xs, ys = cloud(24)
        c = self.chart(plot.ScatterChart, (900, 520))
        c.set_data(xs, ys, groups=["g%02d" % (i % 12) for i in range(24)])
        self.draw(c)
        entries = c._legend_entries()
        self.assertEqual(len(entries), 12)
        self.assertEqual(len(set(e.color for e in entries[:10])), 10)
        self.assertEqual(entries[10].color, entries[0].color)
        self.assertNotEqual(entries[10].marker, entries[0].marker)
        lines = self.chart(plot.LineChart, (900, 520))
        lines.set_data(dict(("s%02d" % i, [i, i + 1, i]) for i in range(12)))
        self.draw(lines)
        entries = lines._legend_entries()
        self.assertEqual((entries[0].dashed, entries[10].dashed), (False, True))
        self.assertEqual(entries[10].color, entries[0].color)

    def test_a_dashed_line_has_the_same_dashes_as_items_and_in_an_image(self):
        """Tk's own dash option becomes one of two system pens on Windows: it is never used."""
        c = self.chart(plot.LineChart, (640, 420))
        ys = [1.0, 4.0, 2.0, 5.0, 3.0]
        c.set_data([plot.Series("solid", y=ys, dashed=False)])
        self.draw(c)
        solid = [i for i in c.find_withtag("marks") if c.type(i) == "line"]
        self.assertEqual(len(solid), 1)
        coords = c.coords(solid[0])
        width = int(float(c.itemcget(solid[0], "width")))
        c.set_data([plot.Series("dashed", y=ys, dashed=True)])
        self.draw(c)
        pieces = [i for i in c.find_withtag("marks") if c.type(i) == "line"]
        want = raster.dash_segments(coords, c.style.dash_on * width, c.style.dash_off * width)
        self.assertEqual(len(pieces), len(want))
        for item, seg in zip(sorted(pieces), want):
            for a, b in zip(c.coords(item), seg):
                self.assertAlmostEqual(a, b, delta=0.01)
            self.assertEqual(int(float(c.itemcget(item, "width"))), width)
        for build in (gallery.scatter_parity, gallery.line_bottom, gallery.histogram_marker):
            g = self.chart(build, (640, 420))
            self.draw(g)
            self.assertEqual([i for i in g.find_all() if g.type(i) == "line" and g.itemcget(i, "dash")], [],
                             build.__name__)
            g.destroy()
        if _num.pillow_or_none() is None:
            return
        photo = raster.lines_photo(c, 200, 20, [([0, 10, 200, 10], "#ff0000", 2, True)], "#ffffff", dash=(5.0, 3.0))
        got = "".join("1" if c.tk.call(str(photo), "get", x, 10)[0] == 255 and c.tk.call(str(photo), "get", x, 10)[1]
                      == 0 else "0" for x in range(1, 190))
        runs = [len(r) for r in re.findall(r"1+", got)[1:-1]]
        gaps = [len(r) for r in re.findall(r"0+", got)[1:-1]]
        self.assertTrue(all(9 <= r <= 11 for r in runs), "dashes of 5 line widths: %r" % runs)
        self.assertTrue(all(5 <= g <= 7 for g in gaps), "gaps of 3 line widths: %r" % gaps)


class HeatmapBar(H.HeadlessCase):
    """Guarantee 9: the colour bar has its own band; its labels are thinned like an axis'."""

    def test_the_colour_bar_stands_beside_the_plot(self):
        for size in ((320, 240), (480, 360), (640, 200), (900, 600)):
            c = self.chart(gallery.heatmap_small, size)
            lay = self.draw(c)
            self.assertEqual(check_chart(c), [], size)
            if lay.too_small:
                continue
            self.assertIsNotNone(lay.colorbar, size)
            self.assertGreaterEqual(lay.colorbar.x0, lay.plot.x1, size)
            self.assertFalse(lay.colorbar.intersects(lay.plot), size)
            labels = [t for t in lay.tick_labels if t.axis == "colorbar"]
            self.assertGreaterEqual(lay.axes["colorbar"].ticks, 3)
            self.assertGreaterEqual(len(labels), 1)
            self.assertLessEqual(len(labels), lay.axes["colorbar"].ticks)
            for a, b in zip(labels, labels[1:]):
                self.assertFalse(a.bbox.intersects(b.bbox, 0.5), "%r over %r at %s" % (a.text, b.text, size))
            for t in labels:
                self.assertGreaterEqual(t.bbox.x0, lay.plot.x1)
            c.destroy()
        tall = self.chart(gallery.heatmap_small, (640, 600))
        low = self.chart(gallery.heatmap_small, (640, 190))
        n_tall = len([t for t in self.draw(tall).tick_labels if t.axis == "colorbar"])
        n_low = len([t for t in self.draw(low).tick_labels if t.axis == "colorbar"])
        self.assertLess(n_low, n_tall, "a lower bar shows fewer labels")

    def test_sequential_and_diverging(self):
        c = self.chart(plot.HeatmapChart, (560, 380))
        grid = [[-2.0, -1.0, 0.0], [0.5, 1.0, 4.0]]
        c.set_data(grid, cmap="diverging", colorbar_title="difference")
        lay = self.draw(c)
        texts = [t.text for t in lay.tick_labels if t.axis == "colorbar"]
        nums = [float(t) for t in texts]
        self.assertAlmostEqual(min(nums), -max(nums), msg="a diverging scale is symmetric about zero: %r" % texts)
        self.assertEqual([t.text for t in lay.texts if t.role == "colorbar_title"], ["difference"])
        fills = [c.itemcget(i, "fill") for i in c.find_withtag("marks") if c.type(i) == "rectangle"]
        self.assertEqual(sorted(fills), sorted(palette.value_colors([v for r in grid for v in r], (-4.0, 4.0),
                                                                    "diverging", c.style.missing)))
        self.assertGreater(len(c.find_withtag("colorbar")), 10)
        c.set_data(grid, cmap="sequential", vmin=0.0, vmax=1.0)
        lay = self.draw(c)
        nums = [float(t.text) for t in lay.tick_labels if t.axis == "colorbar"]
        self.assertEqual((min(nums), max(nums)), (0.0, 1.0))
        self.assertRaises(Exception, c.set_data, grid, cmap="rainbow")

    def test_hover_names_the_cell(self):
        c = self.chart(plot.HeatmapChart, (560, 380))
        c.set_data([[1.0, 2.0, 3.0], [4.0, 5.0, 6.0]], rows=["first", "second"], cols=["a", "b", "c"])
        lay = self.draw(c)
        x = lay.plot.x0 + lay.plot.width * 5 / 6.0
        y = lay.plot.y0 + lay.plot.height * 3 / 4.0
        p = c.point(c.hover_at(x, y))
        self.assertEqual((p["row_name"], p["column_name"], p["value"]), ("second", "c", 6.0))
        self.assertIn("6", c.test_state()["tip"])


class Hover(H.HeadlessCase):
    def test_hover_select_and_zoom(self):
        c = self.chart(plot.ScatterChart, (640, 420))
        xs, ys = cloud(40)
        c.set_data(xs, ys, name="s", labels=["point %d" % i for i in range(40)])
        lay = self.draw(c)
        hovered, picked = [], []
        c.on_hover(hovered.append)
        c.on_select(picked.append)
        x0, y0, x1, y1 = c.coords(c.find_withtag("marks")[7])
        px, py = (x0 + x1) / 2.0, (y0 + y1) / 2.0
        payload = c.hover_at(px, py)
        self.assertIsNotNone(payload)
        p = c.point(payload)
        self.assertEqual(p["label"], "point %d" % p["index"])
        self.assertEqual((p["x"], p["y"]), (xs[p["index"]], ys[p["index"]]))
        self.assertIn(p["label"], c.test_state()["tip"])
        self.assertTrue(c.find_withtag("tip"))
        self.assertEqual(len(c.layout().texts), len(lay.texts), "the tip is not part of the layout")
        self.assertEqual(hovered, [payload])
        c.hover_at(lay.plot.x1 - 1, lay.plot.y0 + 1)
        c.event_generate("<Leave>")
        self.assertEqual(hovered[-1], None)
        self.assertEqual(c.find_withtag("tip"), ())
        c.event_generate("<ButtonPress-1>", x=int(px), y=int(py))
        c.event_generate("<ButtonRelease-1>", x=int(px), y=int(py))
        self.assertEqual(picked, [payload])
        ticks_before = lay.ticks["x"]
        c.zoom(0.5)
        zoomed = self.draw(c)
        self.assertNotEqual(zoomed.ticks["x"], ticks_before)
        self.assertEqual(check_chart(c), [])
        # the canvas cannot clip: what a zoom pushes past the plot is covered by four masks drawn
        # after the marks, and the texts are drawn after the masks
        masks, marks, texts = c.find_withtag("mask"), c.find_withtag("marks"), c.find_withtag("text")
        self.assertEqual(len(masks), 4)
        self.assertLess(max(marks), min(masks))
        self.assertLess(max(masks), min(texts))
        covered = [tuple(c.coords(i)) for i in masks]
        p = zoomed.plot
        self.assertIn((0.0, 0.0, 640.0, p.y0), covered)
        self.assertIn((0.0, p.y0, p.x0, p.y1 + 1), covered)
        outside = [i for i in marks if c.coords(i)[2] < p.x0 or c.coords(i)[0] > p.x1]
        self.assertEqual(outside, [], "points far outside the view are not drawn at all")
        self.assertLess(len(c.find_withtag("marks")), 40 + 1)
        c.reset_view()
        self.assertEqual(self.draw(c).ticks["x"], ticks_before)

    def test_every_chart_answers_a_hover(self):
        for build in (gallery.bar_few, gallery.box_few, gallery.histogram_plain, gallery.line_few,
                      gallery.heatmap_small, gallery.bar_grouped):
            c = self.chart(build, (640, 420))
            lay = self.draw(c)
            hits = 0
            for i in range(1, 20):
                for j in range(1, 8):
                    payload = c.hover_at(lay.plot.x0 + lay.plot.width * i / 20.0,
                                         lay.plot.y0 + lay.plot.height * j / 8.0)
                    if payload is not None:
                        hits += 1
                        self.assertTrue(c.test_state()["tip"], build.__name__)
                        self.assertIsInstance(c.point(payload), dict)
            self.assertGreater(hits, 0, build.__name__)
            c.destroy()


class Budgets(H.HeadlessCase):
    """Guarantee 6, the times: on the Tk thread, paint included (`update()` after the draw). A
    reading is the median of five draws, or the slowest of 24 hover moves; a budget is held by the
    best of at most three readings, and one missed on a loaded machine is skipped, not failed
    (`_b_helper.measure_budget`)."""

    SIZE = (1280, 775)
    CANVAS = (900, 600)

    def median_of(self, fn, repeats=5):
        """A `measure` for `measure_budget`: the median of `repeats` runs of `fn`, the best in the detail."""
        def measure():
            best, median = H.best_of(fn, repeats)
            return median, "median of %d at %dx%d, scale %.2f; best %.1f" % ((repeats,) + self.CANVAS
                                                                                + (self.SCALE, best))
        return measure

    def slowest_move(self, c, points):
        """A `measure`: the slowest of the hover moves over `points`, each with its repaint."""
        def measure():
            times = []
            for px, py in points:
                t0 = time.perf_counter()
                c.hover_at(px, py)
                self.root.update()
                times.append((time.perf_counter() - t0) * 1000.0)
            times.sort()
            return times[-1], "slowest of %d moves at %dx%d, scale %.2f; median %.1f" % (
                (len(times),) + self.CANVAS + (self.SCALE, times[len(times) // 2]))
        return measure

    def draw_and_paint(self, c):
        c.draw_now()
        self.root.update()

    def test_5000_points_draw_and_resize(self):
        c = self.chart(plot.ScatterChart, self.CANVAS)
        x, y = arrays(5000)
        groups = ["abc"[i % 3] for i in range(5000)]

        def draw():
            c.set_data(x, y, groups=groups, fit=True)
            self.draw_and_paint(c)
        draw()
        self.assertTrue(c.rastered or _num.numpy_or_none() is None)
        sizes = [(self.CANVAS[0] - 20 * (i % 2), self.CANVAS[1] - 10 * (i % 2)) for i in range(1, 7)]

        def resize(state=[0]):
            w, h = sizes[state[0] % len(sizes)]
            state[0] += 1
            c.place(x=0, y=0, width=w, height=h)
            self.root.update_idletasks()
            self.draw_and_paint(c)
            self.assertEqual(c.test_state()["size"], (w, h))
        marks = c.test_state()["mark_draws"]
        H.measure_budget(self, "5,000 points, set_data + draw + paint", self.median_of(draw), 100.0)
        H.measure_budget(self, "5,000 points, redraw on resize", self.median_of(resize, 6), 100.0)
        self.assertGreaterEqual(c.test_state()["mark_draws"], marks + 11, "every timed draw painted the marks")

    def test_200000_points(self):
        if _num.numpy_or_none() is None:
            self.skipTest("numpy is not installed: 200,000 points are drawn thinned (see the Raster tests)")
        c = self.chart(plot.ScatterChart, self.CANVAS)
        x, y = arrays(200000)
        t0 = time.perf_counter()
        c.set_data(x, y, name="all")
        set_ms = (time.perf_counter() - t0) * 1000.0
        self.draw_and_paint(c)

        def redraw():
            c.redraw()
            self.draw_and_paint(c)
        self.assertTrue(c.rastered)
        self.assertEqual(c.drawn_points, 200000)
        lay = c.layout()
        pts = [(lay.plot.x0 + lay.plot.width * (0.2 + 0.6 * ((i * 37) % 24) / 24.0),
                lay.plot.y0 + lay.plot.height * (0.2 + 0.6 * ((i * 61) % 24) / 24.0)) for i in range(24)]
        self.assertGreater(sum(c.hover_at(px, py) is not None for px, py in pts), 0)
        marks = c.test_state()["mark_draws"]
        H.measure_budget(self, "200,000 points, draw + paint (set_data %.1f ms before it)" % set_ms,
                         self.median_of(redraw), 150.0)
        self.assertGreaterEqual(c.test_state()["mark_draws"], marks + 5)
        H.measure_budget(self, "hover over 200,000 points", self.slowest_move(c, pts), 30.0)

    def test_200000_vertices(self):
        if _num.numpy_or_none() is None or _num.pillow_or_none() is None:
            self.skipTest("numpy and Pillow are not both installed")
        c = self.chart(plot.LineChart, self.CANVAS)
        np = _num.numpy_or_none()
        y = np.cumsum(np.random.RandomState(5).normal(0, 1, 200000))
        c.set_data([plot.Series("walk", y=y)])
        self.draw_and_paint(c)

        def redraw():
            c.redraw()
            self.draw_and_paint(c)
        self.assertTrue(c.rastered)
        H.measure_budget(self, "200,000 vertices, draw + paint", self.median_of(redraw), 150.0)

    def test_hover_over_canvas_items(self):
        c = self.chart(plot.ScatterChart, self.CANVAS)
        xs, ys = cloud(680)
        c.set_data(xs, ys, name="a")
        self.draw_and_paint(c)
        centres = []
        for item in c.find_withtag("marks")[::28]:
            x0, y0, x1, y1 = c.coords(item)
            centres.append(((x0 + x1) / 2.0, (y0 + y1) / 2.0))
        centres = centres[:24]
        self.assertTrue(all(c.hover_at(px, py) is not None for px, py in centres))
        H.measure_budget(self, "hover over 680 ovals", self.slowest_move(c, centres), 30.0)

    def test_busy_and_titles_cost_no_mark_paint(self):
        if _num.numpy_or_none() is None:
            self.skipTest("numpy is not installed")
        c = self.chart(plot.ScatterChart, self.CANVAS)
        x, y = arrays(200000)
        c.set_titles("A title", "x", "y")
        c.set_data(x, y, name="all")
        self.draw_and_paint(c)
        state = [False]

        def toggle():
            state[0] = not state[0]
            c.set_busy(state[0])
            self.draw_and_paint(c)
        marks = c.test_state()["mark_draws"]
        H.measure_budget(self, "busy on or off over 200,000 points", self.median_of(toggle, 6), 30.0)
        self.assertEqual(c.test_state()["mark_draws"], marks)


class BudgetsLargeDisplay(Budgets):
    """The same budgets on a canvas of 2000 x 1100 at a display scale of 1.25: sizes that grow with
    the scale (line widths, markers) are where a draw that was fast at the reference size got slow."""

    SIZE = (2048, 1152)
    SCALE = 1.25
    CANVAS = (2000, 1100)


if __name__ == "__main__":
    unittest.main()
