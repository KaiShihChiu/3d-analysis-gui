"""W3-plot-fit: one render for title, labels and data (`Chart.batch`, E-207); moving the selection
frame repaints only the frame (E-208); a plot size that leaves too small a plot falls back to the
largest factor that draws (`drawn_scale`, `shown_scale`) instead of saying "Too small"."""
import statistics
import time
import tkinter as tk
import unittest

import numpy as np

from semlab.plot import (BarChart, BoxChart, DieMap, HeatMap, Histogram, ImageView, LineChart, LineSeries,
                         ScatterChart, WaferMap, set_auto_scale, set_plot_scale)
from semlab.plot.core import round_factor

from ._background import background

# ------------------------------------------------------------------------------------ shared parts

PARITY_TITLE = "Predicted against TEM (DIE, LOWO); 66 dies, 3 wafers"
LONG_NAMES = ["GLR_FSW_L0_LE1000", "IMG_Topography3_glcm_homogeneity", "GLR_BSW_L1_LE500",
              "IMG_Topography1_glcm_contrast", "EDGE_RGH_L1_LE250", "HEIGHT_L1_mean"]


def make_chart(kind, parent, w, h):
    """One of the four charts of the plot-size check, filled as the application fills it: the
    parity square (Model tab), the die map with its colour bar, a bar chart with long feature names
    and a share column, a line chart with a legend."""
    rs = np.random.RandomState(7)
    if kind == "parity":
        c = ScatterChart(parent, width=w, height=h)
        y = rs.normal(30, 3, 66)
        c.set_title(PARITY_TITLE)
        c.set_axis_labels("TEM thickness (nm)", "Predicted (nm)")
        c.set_data(y, y + rs.normal(0, 0.9, 66), groups=["W%02d" % (i % 3 + 1) for i in range(66)],
                   identity=True, annotation="R2 = 0.90 (chance 0.05)   RMSE 1.35   n 66")
    elif kind == "diemap":
        from semlab.plot.gallery import demo_die_layout
        c = DieMap(parent, width=w, height=h)
        xs, ys, rows, cols, vals = demo_die_layout()
        c.set_title("Positions in die (3,-1): GLR_FSW_L0")
        c.set_axis_labels("XLOCAL (um)", "YLOCAL (um)")
        c.set_points(xs, ys, row=rows, col=cols, values=vals, unit="nm")
    elif kind == "bars":
        c = BarChart(parent, width=w, height=h)
        c.set_title("Selected features (DIE, LOWO)")
        c.set_axis_labels("standardised coefficient", "")
        c.set_data(LONG_NAMES, [0.82, -0.45, 0.31, -1.24, 1.86, -0.0444],
                   secondary=[1.0, 0.9, 0.75, 0.4, 0.3, 0.2], value_format="{:.3g}")
    else:
        c = LineChart(parent, width=w, height=h)
        series = [LineSeries("die %d" % d, 40 + rs.normal(0, 0.3, 12)) for d in range(20)]
        series.append(LineSeries("die 7 (current)", 40 + rs.normal(0, 0.3, 12), emphasis=True))
        series.append(LineSeries("Wafer mean", np.full(12, 40.0), emphasis=True))
        series.append(LineSeries("TEM (right axis)", 30 + rs.normal(0, 1, 12), emphasis=True, axis="right",
                                 keep_in_legend=True))
        c.set_title("GLR_FSW_L0 across structures, Row 0")
        c.set_axis_labels("Position", "GLR_FSW_L0")
        c.set_series(series, categories=["P%d" % i for i in range(12)])
    return c


KINDS = ("parity", "diemap", "bars", "line")
SIZES = ((320, 260), (480, 360), (640, 480))
USERS = (1.0, 1.5, 2.5)


def text_items(c):
    return [i for i in c.find_all() if c.type(i) == "text" and c.itemcget(i, "state") != "hidden"
            and c.itemcget(i, "text").strip()]


def text_faults(c):
    """Texts leaving the canvas or lying over one another (as LayoutAtFactor2Test.assert_clean)."""
    w, h = c._size()
    faults, boxes = [], []
    for i in text_items(c):
        x0, y0, x1, y1 = c.bbox(i)
        t = c.itemcget(i, "text")
        if x0 < -1 or y0 < -1 or x1 > w + 1 or y1 > h + 1:
            faults.append("%r leaves the canvas" % t)
        boxes.append((x0, y0, x1, y1, t, c.itemcget(i, "angle")))
    for a in range(len(boxes)):
        for b in range(a + 1, len(boxes)):
            p, q = boxes[a], boxes[b]
            if float(p[5] or 0) % 180 and float(q[5] or 0) % 180 and p[5] == q[5] and float(p[5]) % 90:
                continue
            if min(p[2], q[2]) - max(p[0], q[0]) > 2 and min(p[3], q[3]) - max(p[1], q[1]) > 2:
                faults.append("%r overlaps %r" % (p[4], q[4]))
    return faults


CUT_ENDS = " ,;:(-"     # what truncate_words strips before its "..."


def ellipsis_faults(c, titles=()):
    """Drawn texts cut against contracts 3.3: an ellipsis anywhere but at the end ("Pred...nm)"),
    a cut inside a parenthesis ("die 7 (cu..."), and a title (one of `titles`) cut inside a word
    ("standardi..."). A heat map's column names are cut in the middle on purpose (R-30): a middle
    ellipsis there is allowed when both of its ends belong to one column name."""
    # heat map column names and legend names (E-483) may be cut in the middle
    cols = [str(s) for s in getattr(c, "_cols", [])] + [str(e[0]) for e in c._legend_all()]
    faults = []
    for i in text_items(c):
        for line in c.itemcget(i, "text").split("\n"):
            at = line.find("...")
            if at < 0:
                continue
            if at != len(line) - 3:
                a, b = line[:at], line[at + 3:]
                if not any(s.startswith(a) and s.endswith(b) for s in cols):
                    faults.append("%r: an ellipsis inside" % line)
                continue
            head = line[:-3]
            if head.count("(") > head.count(")"):
                faults.append("%r: cut inside a parenthesis" % line)
            for t in titles:
                if t.startswith(head) and len(t) > len(head) and t[len(head)] not in CUT_ENDS:
                    faults.append("%r: title %r cut inside a word" % (line, t))
    return faults


def titles_of(c):
    """The chart's title, axis titles and colour bar title, as set."""
    return [t for t in (c._title_text, c._xlabel, c._ylabel, getattr(c, "_unit", "")) if t]


def bars_in_view(c):
    first, last = c._first_visible(c._tr)
    return last - first + 1


def says_too_small(c):
    return any(c.itemcget(i, "text") == "Too small" for i in text_items(c))


def count_renders(c):
    box = {"n": 0}
    orig = c._render

    def counted(*a, **k):
        box["n"] += 1
        return orig(*a, **k)
    c._render = counted
    return box


# ----------------------------------------------------------------------------------- E-207: batch

class BatchTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = tk.Tk()
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.root.update_idletasks()
        cls.root.destroy()

    CASES = [
        (ScatterChart, lambda c: c.set_data([1, 2, 3], [2, 1, 3])),
        (LineChart, lambda c: c.set_series([LineSeries("a", [1.0, 2.0, 1.5])])),
        (BoxChart, lambda c: c.set_data(["a", "b"], [[1.0, 2.0, 3.0], [2.0, 3.0, 4.0]])),
        (BarChart, lambda c: c.set_data(["a", "b"], [1.0, -1.0])),
        (WaferMap, lambda c: c.set_dies([0, 1, 0], [0, 0, 1], [1.0, 2.0, 3.0])),
        (DieMap, lambda c: c.set_points([0.0, 1.0, 2.0], [0.0, 1.0, 0.5])),
        (HeatMap, lambda c: c.set_data(np.arange(4.0).reshape(2, 2), ["r1", "r2"], ["c1", "c2"])),
        (Histogram, lambda c: c.set_data([1.0, 2.0, 2.5, 3.0, 4.0])),
        (ImageView, lambda c: c.set_image(__import__("PIL.Image").Image.new("L", (40, 30), 128))),
    ]

    def chart(self, cls):
        c = cls(self.root, width=480, height=320)
        c.pack()
        self.addCleanup(c.destroy)
        self.root.update()
        return c

    def test_one_render_for_title_labels_and_data(self):
        for cls, fill in self.CASES:
            c = self.chart(cls)
            n = count_renders(c)
            with c.batch():
                c.set_title("Title of %s" % cls.__name__)
                c.set_axis_labels("x title", "y title")
                fill(c)
                self.assertEqual(n["n"], 0, cls.__name__)
            self.assertEqual(n["n"], 1, "%s: renders for title, labels and data" % cls.__name__)
            texts = [c.itemcget(i, "text") for i in text_items(c)]
            self.assertIn("Title of %s" % cls.__name__, " ".join(texts), cls.__name__)
            self.assertEqual(c._state, "data", cls.__name__)
            # without the block: one render per call, as before
            n["n"] = 0
            c.set_title("again")
            c.set_axis_labels("a", "b")
            fill(c)
            self.assertEqual(n["n"], 3, cls.__name__)

    def test_nested_and_empty_blocks(self):
        c = self.chart(ScatterChart)
        n = count_renders(c)
        with c.batch():
            with c.batch():
                c.set_title("inner")
            self.assertEqual(n["n"], 0)
            c.set_data([1, 2], [1, 2])
        self.assertEqual(n["n"], 1)
        with c.batch():
            pass
        self.assertEqual(n["n"], 1)      # nothing asked for a redraw: none

    def test_an_exception_still_renders(self):
        c = self.chart(ScatterChart)
        n = count_renders(c)
        with self.assertRaises(ValueError):
            with c.batch():
                c.set_title("before the fault")
                raise ValueError("x")
        self.assertEqual(n["n"], 1)
        self.assertEqual(c._hold, 0)


# ------------------------------------------------------------------------- E-208: selection frame

def wafer_dies(n=50):
    xi, yi = np.meshgrid(np.arange(-4, 5), np.arange(-4, 5))
    xi, yi = xi.ravel(), yi.ravel()
    keep = xi ** 2 + yi ** 2 <= 4.3 ** 2
    return xi[keep][:n], yi[keep][:n]


class SelectionFrameTest(unittest.TestCase):
    """The Features tab's "All wafers" view: 8 wafer maps of 50 dies; moving the selected die from
    one wafer to another calls set_selected on every map. Mapped and cloaked (D-18), so the time
    includes Tk's paint."""
    BUDGET = 5.0     # ms for the 8 maps, E-208

    @classmethod
    def setUpClass(cls):
        set_plot_scale(1.0)
        set_auto_scale(True)
        cls.root = tk.Tk()
        try:
            cls.mode = background(cls.root, "1340x560")
        except unittest.SkipTest:
            cls.root.destroy()
            raise

    @classmethod
    def tearDownClass(cls):
        cls.root.withdraw()
        cls.root.update_idletasks()
        cls.root.destroy()
        set_plot_scale(1.0)

    def setUp(self):
        self.xi, self.yi = wafer_dies()
        self.assertEqual(len(self.xi), 50)
        rs = np.random.RandomState(1)
        self.maps = []
        for i in range(8):
            m = WaferMap(self.root, width=320, height=270)
            m.grid(row=i // 4, column=i % 4)
            self.addCleanup(m.destroy)
            m.set_title("Wafer %d" % (i + 1))
            m.set_dies(self.xi, self.yi, rs.randn(50), marked=(self.xi == 0), vmin=-2.5, vmax=2.5)
            self.maps.append(m)
        self.root.update()

    def tearDown(self):
        set_plot_scale(1.0)

    def select(self, wafer, j):
        for wi, m in enumerate(self.maps):
            m.set_selected((int(self.xi[j]), int(self.yi[j])) if wi == wafer else None)

    def frame_ok(self, m):
        """The black frame lies 2 k around the selected die's cell, at the map's current drawing."""
        k = m._lookup[m._selected]
        x0, y0, x1, y1 = m._cell(m._tr, k)
        g = 2 * m._k
        outer = [i for i in m.find_withtag("overlay") if m.itemcget(i, "outline") == "#111111"]
        self.assertEqual(len(outer), 1)
        got = m.coords(outer[0])
        for a, b in zip(got, (x0 - g, y0 - g, x1 + g, y1 + g)):
            self.assertAlmostEqual(a, b, delta=0.6)

    def test_moving_the_frame_repaints_only_the_frame(self):
        renders = [count_renders(m) for m in self.maps]
        content = [m.find_withtag("content") for m in self.maps]
        top = max(max(m.find_all()) for m in self.maps)
        moves = [(0, 3), (5, 40), (2, 20), (7, 10), (5, 41), (5, 1)]
        times = []
        for _ in range(4):
            for wafer, j in moves:
                t = time.perf_counter()
                self.select(wafer, j)
                self.root.update_idletasks()
                self.root.update()
                times.append((time.perf_counter() - t) * 1000.0)
        self.assertEqual(sum(r["n"] for r in renders), 0, "a selection move rendered a map")
        for m, before in zip(self.maps, content):
            self.assertEqual(m.find_withtag("content"), before)     # not one die, text or bar redrawn
            new = [i for i in m.find_all() if i > top]
            self.assertEqual(set(new), set(m.find_withtag("overlay")))
        self.frame_ok(self.maps[5])
        med, worst = statistics.median(times), max(times)
        print("timing: [%s] selection move on 8 wafer maps of 50 dies %.2f ms median, %.2f worst of %d "
              "(budget %.0f, limit %.0f)" % (self.mode, med, worst, len(times), self.BUDGET, 2 * self.BUDGET))
        self.assertLess(med, self.BUDGET)
        self.assertLess(worst, 2 * self.BUDGET)

    def test_the_same_selection_touches_nothing(self):
        self.select(3, 12)
        self.root.update()
        before = [m.find_all() for m in self.maps]
        self.select(3, 12)
        self.assertEqual([m.find_all() for m in self.maps], before)

    def test_frame_after_a_resize_and_a_scale_change(self):
        m = self.maps[2]
        self.select(2, 25)
        self.root.update()
        self.frame_ok(m)
        m.configure(width=260, height=220)
        self.root.update()
        m.redraw()
        self.frame_ok(m)
        set_plot_scale(2.0)
        m.redraw()
        self.assertAlmostEqual(m.drawn_scale(), m._k)
        self.frame_ok(m)

    def test_heat_map_frame_alone_when_the_cell_is_shown(self):
        from semlab.plot.gallery import fold_coefficients
        c = HeatMap(self.root, width=480, height=320)
        c.grid(row=3, column=0, columnspan=2)
        self.addCleanup(c.destroy)
        v, rows, cols = fold_coefficients(6, 8)
        c.set_data(v, rows, cols)
        self.root.update()
        n = count_renders(c)
        content = c.find_withtag("content")
        c.set_selected((2, 3))
        c.set_selected((4, 1))
        self.root.update()
        self.assertEqual(n["n"], 0)
        self.assertEqual(c.find_withtag("content"), content)
        self.assertEqual(len(c.find_withtag("overlay")), 2)


# ------------------------------------------------------------------- a plot size that still draws

class FitScaleTest(unittest.TestCase):
    """At 150 % and 250 % every chart that draws a plot at 100 % draws one too, at the largest
    factor that leaves its plot (down to the display's factor), and no text is cut by the canvas
    edge or lies over another. Run at the display factors 1.0 and 1.25 (the owner's screen)."""

    @classmethod
    def setUpClass(cls):
        cls.root = tk.Tk()
        cls.root.withdraw()
        cls.scaling = cls.root.tk.call("tk", "scaling")

    @classmethod
    def tearDownClass(cls):
        cls.root.tk.call("tk", "scaling", cls.scaling)
        cls.root.update_idletasks()
        cls.root.destroy()

    def tearDown(self):
        set_plot_scale(1.0)
        set_auto_scale(True)
        self.root.tk.call("tk", "scaling", self.scaling)

    def chart(self, kind, w, h):
        top = tk.Toplevel(self.root)       # a fresh withdrawn window per size (playbook gotcha)
        top.withdraw()
        self.addCleanup(top.destroy)
        c = make_chart(kind, top, w, h)
        c.pack()
        self.root.update()
        c.redraw()
        self.assertEqual(c._size(), (w, h))
        return c

    def walk(self, display):
        self.root.tk.call("tk", "scaling", display * 96.0 / 72.0)
        rows = []
        for kind in KINDS:
            for w, h in SIZES:
                drawn = {}
                for u in USERS:
                    set_plot_scale(u)
                    c = self.chart(kind, w, h)
                    self.assertAlmostEqual(c._display, display, places=2)
                    shown = c._tr is not None
                    drawn[u] = shown
                    self.assertEqual(shown, not says_too_small(c), "%s %dx%d" % (kind, w, h))
                    where = "%s %dx%d user %.1f display %.2f" % (kind, w, h, u, display)
                    self.assertEqual(text_faults(c), [], where)
                    self.assertEqual(ellipsis_faults(c, titles_of(c)), [], where)
                    if kind == "bars" and shown:
                        # a bar chart is drawn only with min(n, 3) bars in view (W3-plot-fit-b)
                        self.assertGreaterEqual(bars_in_view(c), min(c._n_cat, 3), where)
                    want, got = c.effective_scale(), c.drawn_scale()
                    self.assertLessEqual(got, want + 1e-9, where)
                    self.assertGreaterEqual(got, min(want, round_factor(display)) - 1e-9, where)
                    if shown and got < want:
                        self.assertLess(c.shown_scale(), u, where)
                        # the largest that draws: one step more would leave too small a plot
                        c._k = round_factor(got + 0.05)
                        from semlab.plot.core import _CanvasPainter
                        self.assertFalse(c._plot_fits(_CanvasPainter(c), w, h), where)
                        c._layout_memo = None
                    else:
                        self.assertEqual(c.shown_scale(), u, where)
                    rows.append("%s k %.2f->%.2f %s%s" % (
                        where, want, got, "plot" if shown else "TOO SMALL",
                        " %d bars" % bars_in_view(c) if kind == "bars" and shown else ""))
                if drawn[1.0]:
                    self.assertTrue(drawn[1.5] and drawn[2.5], "%s %dx%d: %s" % (kind, w, h, drawn))
        print("fit: display %.2f\n  fit: " % display + "\n  fit: ".join(rows))

    def test_display_1_0(self):
        self.walk(1.0)

    def test_display_1_25(self):
        self.walk(1.25)

    def test_owner_parity_case(self):
        """A low parity plot at 150 % on the owner's screen (display 1.25), as the Model tab's at
        1280x775 that read "Too small": wanted 1.9, drawn at 1.55."""
        self.root.tk.call("tk", "scaling", 1.25 * 96.0 / 72.0)
        set_plot_scale(1.5)
        c = self.chart("parity", 500, 200)
        self.assertIsNotNone(c._tr)
        self.assertFalse(says_too_small(c))
        self.assertLess(c.drawn_scale(), c.effective_scale())
        self.assertEqual(text_faults(c), [])

    def test_the_search_costs_layouts_not_renders(self):
        set_plot_scale(2.5)
        for kind, (w, h) in (("parity", (320, 260)), ("bars", (320, 260)), ("bars", (480, 360))):
            c = self.chart(kind, w, h)
            calls = {"layout": 0}
            orig = c._layout_rect

            def layout(*a, **k):
                calls["layout"] += 1
                return orig(*a, **k)
            c._layout_rect = layout
            n = count_renders(c)
            t = time.perf_counter()
            c.redraw()
            ms = (time.perf_counter() - t) * 1000.0
            self.assertEqual(n["n"], 1, kind)
            self.assertLess(c.drawn_scale(), c.effective_scale(), kind)
            self.assertLessEqual(calls["layout"], 8, kind)
            c._layout_rect = orig
            t2 = time.perf_counter()
            k = c._fit_scale(w, h, c.effective_scale())
            search = (time.perf_counter() - t2) * 1000.0
            self.assertEqual(k, c.drawn_scale())
            extra = " %d bars in view" % bars_in_view(c) if kind == "bars" else ""
            print("fit: %s %dx%d user 2.5: k %.2f -> %.2f, 1 render, %d layouts in the redraw (%.1f ms in all); "
                  "the search alone %.2f ms (widths cached)%s"
                  % (kind, w, h, c.effective_scale(), k, calls["layout"], ms, search, extra))

    def test_export_draws_at_the_drawn_factor(self):
        import os
        import shutil
        import tempfile
        set_plot_scale(2.5)
        c = self.chart("parity", 320, 260)
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        seen = {}
        orig = c._render

        def render(p, w, h):
            seen["k"] = p.k
            seen["tr"] = orig(p, w, h)
            return seen["tr"]
        c._render = render
        self.assertLess(c.drawn_scale(), c.effective_scale())
        for kind, size in (("parity", (320, 260)), ("diemap", (480, 320)), ("diemap", (320, 260))):
            c = self.chart(kind, *size)
            orig = c._render
            c._render = render
            c.export_png(os.path.join(folder, "p.png"), scale=2)
            # the export measures with Pillow (a pixel or two from Tk): its own largest factor
            self.assertIsNotNone(seen["tr"], "%s %s: the export says Too small" % (kind, size))
            self.assertLess(seen["k"], c.effective_scale())
            self.assertAlmostEqual(seen["k"], c.drawn_scale(), delta=0.11)


if __name__ == "__main__":
    unittest.main()
