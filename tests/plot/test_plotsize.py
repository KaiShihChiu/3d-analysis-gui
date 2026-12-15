"""The size of what is drawn (contracts.md 3.1, decision D-17): the automatic, user and display
factors, measured from the items the charts draw, and layout at factor 2.0 (no text overlaps another
or leaves the canvas)."""
import os
import shutil
import tempfile
import tkinter as tk
import tkinter.font as tkfont
import types
import unittest

import numpy as np
from PIL import Image

import semlab.plot as plot
from semlab.plot import (LineChart, LineSeries, ScatterChart, auto_factor, get_auto_scale, get_plot_scale,
                         set_auto_scale, set_plot_scale)
from semlab.plot.core import COMBINED_MAX, combined_factor, round_factor
from semlab.plot.gallery import build_folds, build_scale, fill_folds, fill_scale, step_scale

from ._background import background


def text_items(c):
    return [i for i in c.find_all() if c.type(i) == "text" and c.itemcget(i, "state") != "hidden"
            and c.itemcget(i, "text").strip()]


def font_px(c, item):
    return abs(int(tkfont.Font(root=c, font=c.itemcget(item, "font")).actual("size")))


class PureFactorTest(unittest.TestCase):
    def tearDown(self):
        set_plot_scale(1.0)
        set_auto_scale(True)

    def test_auto_factor(self):
        self.assertEqual(auto_factor(480, 320), 1.0)
        self.assertEqual(auto_factor(300, 300), 1.0)            # never below 1
        self.assertAlmostEqual(auto_factor(960, 640), 2 ** 0.5)
        self.assertAlmostEqual(auto_factor(1440, 960), 3 ** 0.5)
        self.assertEqual(auto_factor(4000, 3000), 1.8)          # never above 1.8
        self.assertAlmostEqual(auto_factor(1440, 320), 1.0)     # the smaller ratio counts

    def test_user_and_auto_capped(self):
        # contracts 3.1: min(user x auto, max(user, 2.5)); auto never pushes past 2.5 on its own
        self.assertEqual(COMBINED_MAX, 2.5)
        self.assertAlmostEqual(combined_factor(1.0, 1.8), 1.8)
        self.assertAlmostEqual(combined_factor(1.3, 1.732), 1.3 * 1.732)    # 2.25: under the cap
        self.assertAlmostEqual(combined_factor(2.0, 1.732), 2.5)            # was 3.46
        self.assertAlmostEqual(combined_factor(1.5, 1.8), 2.5)
        self.assertAlmostEqual(combined_factor(2.5, 1.8), 2.5)              # the user's 2.5 exactly
        self.assertAlmostEqual(combined_factor(3.0, 1.8), 3.0)              # the user's 3.0 exactly
        self.assertAlmostEqual(combined_factor(3.0, 1.0), 3.0)
        self.assertAlmostEqual(combined_factor(0.8, 1.0), 0.8)

    def test_rounding(self):
        self.assertEqual(round_factor(1.732), 1.75)
        self.assertEqual(round_factor(1.677), 1.7)
        self.assertEqual(round_factor(1.0), 1.0)

    def test_user_factor_clamped(self):
        set_plot_scale(9.0)
        self.assertEqual(get_plot_scale(), 3.0)
        set_plot_scale(0.1)
        self.assertEqual(get_plot_scale(), 0.5)
        set_plot_scale(1.5)
        self.assertEqual(get_plot_scale(), 1.5)
        set_auto_scale(False)
        self.assertFalse(get_auto_scale())

    def test_steps_of_the_keys(self):
        self.assertEqual(step_scale(1.0, 1), 1.15)
        self.assertEqual(step_scale(1.0, -1), 0.9)
        self.assertEqual(step_scale(2.5, 1), 2.5)
        self.assertEqual(step_scale(0.8, -1), 0.8)
        self.assertEqual(step_scale(1.7, 0), 1.0)

    def test_exported_names(self):
        for name in ("REFERENCE_SIZE", "SCALE_STEPS", "auto_factor", "get_auto_scale", "get_plot_scale",
                     "set_auto_scale", "set_plot_scale"):
            self.assertIn(name, plot.__all__)
        self.assertEqual(plot.REFERENCE_SIZE, (480, 320))


class TkCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = tk.Tk()
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.root.update_idletasks()
        cls.root.destroy()

    def tearDown(self):
        set_plot_scale(1.0)
        set_auto_scale(True)

    def scatter(self, w, h, parent=None):
        c = ScatterChart(parent or self.root, width=w, height=h)
        c.pack()
        self.addCleanup(c.destroy)
        c.set_title("Size")
        c.set_axis_labels("x", "y")
        c.set_data([1, 2, 3, 4, 5], [2, 1, 4, 3, 5])
        self.root.update()
        c.redraw()
        return c

    def measure(self, c):
        """(title font px, oval diameter px)"""
        title = [i for i in text_items(c) if c.itemcget(i, "text") == "Size"][0]
        ovals = [i for i in c.find_all() if c.type(i) == "oval" and c.itemcget(i, "state") != "hidden"]
        x0, y0, x1, y1 = c.coords(ovals[0])
        return font_px(c, title), x1 - x0


class FactorTest(TkCase):
    def test_auto_on_grows_with_the_chart(self):
        small = self.measure(self.scatter(480, 320))
        large_chart = self.scatter(1440, 960)
        large = self.measure(large_chart)
        k = large_chart._k / large_chart._display
        self.assertAlmostEqual(k, 1.75, delta=0.06)
        print("size: 480x320 font %d px oval %.1f px; 1440x960 auto font %d px oval %.1f px (k %.2f)"
              % (small + large + (large_chart._k,)))
        self.assertGreaterEqual(large[0] / small[0], 1.55)
        self.assertGreaterEqual(large[1] / small[1], 1.55)
        self.assertLessEqual(large[1] / small[1], 1.95)

    def test_auto_off_stays_the_same(self):
        set_auto_scale(False)
        small = self.measure(self.scatter(480, 320))
        large = self.measure(self.scatter(1440, 960))
        self.assertLessEqual(abs(large[0] - small[0]), 1)
        self.assertLessEqual(abs(large[1] - small[1]), 1.0)

    def test_user_factors(self):
        set_auto_scale(False)
        base = None
        for u in (0.8, 1.0, 1.5, 2.0, 2.5):
            set_plot_scale(u)
            c = self.scatter(480, 320)
            font, dia = self.measure(c)
            self.assertAlmostEqual(c._k, round_factor(u * c._display), places=6)
            if base is None:
                base = (font / c._k, dia / c._k)
            print("size: user %.1f k %.2f font %d px oval %.1f px" % (u, c._k, font, dia))
            self.assertAlmostEqual(font / c._k, base[0], delta=1.2 / c._k + 0.6)
            self.assertAlmostEqual(dia / c._k, base[1], delta=1.0)

    def test_user_on_auto_is_capped_on_a_chart(self):
        rows = []
        for u, want in ((1.0, 1.75), (1.3, 2.25), (2.0, 2.5), (2.5, 2.5), (3.0, 3.0)):
            set_plot_scale(u)
            # a withdrawn window keeps the size of its first content: one fresh withdrawn Toplevel each
            top = tk.Toplevel(self.root)
            top.withdraw()
            self.addCleanup(top.destroy)
            c = self.scatter(1440, 960, parent=top)
            self.assertEqual(c._size(), (1440, 960))
            font, dia = self.measure(c)
            rows.append("user %.1f k %.2f font %d px oval %.1f px" % (u, c._k, font, dia))
            self.assertAlmostEqual(round_factor(combined_factor(u, auto_factor(1440, 960))), want, places=6)
            self.assertAlmostEqual(c._k, round_factor(combined_factor(u, auto_factor(1440, 960)) * c._display),
                                   places=6, msg="user %.1f" % u)
        print("size: 1440x960 auto on: " + "; ".join(rows))

    def test_set_scale_overrides_the_process(self):
        set_auto_scale(False)
        set_plot_scale(2.0)
        c = self.scatter(480, 320)
        c.set_scale(1.0)
        self.assertEqual(c.effective_scale(), round_factor(c._display))
        c.set_scale(None)
        self.assertEqual(c.effective_scale(), round_factor(2.0 * c._display))

    def test_hit_uses_the_scaled_radius(self):
        set_auto_scale(False)
        set_plot_scale(2.5)
        c = self.scatter(480, 320)
        tr = c._tr
        X, Y = tr.px(3.0), tr.py(4.0)
        # 15 px away: outside the reference hit distance (8 px), inside 8 x 2.5
        self.assertEqual(c._hit(X + 15, Y), 2)
        set_plot_scale(1.0)
        self.root.update()
        c.redraw()
        tr = c._tr
        X, Y = tr.px(3.0), tr.py(4.0)
        self.assertIsNone(c._hit(X + 15, Y))

    def test_export_shows_the_factor(self):
        set_auto_scale(False)
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        sums = []
        for u in (1.0, 2.0):
            set_plot_scale(u)
            c = self.scatter(480, 320)
            path = os.path.join(folder, "s%.0f.png" % u)
            c.export_png(path, scale=1)
            a = np.asarray(Image.open(path).convert("L"), dtype=float)
            sums.append(float((a < 128).sum()))       # dark pixels: text, points, axes
        self.assertGreater(sums[1], 2.0 * sums[0])

    def test_process_change_redraws_shown_charts(self):
        set_auto_scale(False)
        top = tk.Toplevel(self.root)
        self.addCleanup(top.destroy)
        background(top, "520x360")     # mapped and cloaked (D-18), so a process change redraws it
        c = self.scatter(480, 320, parent=top)
        self.root.update()
        k0 = c._k
        set_plot_scale(2.0)
        for _ in range(20):
            self.root.update()
            if c._k != k0:
                break
            self.root.after(20)
        self.assertEqual(c._k, round_factor(2.0 * c._display))
        top.withdraw()

    def test_ctrl_wheel_does_not_zoom(self):
        c = self.scatter(480, 320)
        view = c._tr.view
        tr = c._tr
        mid = ((tr.x0 + tr.x1) / 2, (tr.y0 + tr.y1) / 2)
        c._on_wheel(types.SimpleNamespace(x=mid[0], y=mid[1], delta=120, num=None, state=0x4))
        self.root.update()
        self.assertEqual(c._tr.view, view)


class LayoutAtFactor2Test(TkCase):
    """No text overlaps another and none leaves the canvas at factor 2.0."""

    def setUp(self):
        set_auto_scale(False)
        set_plot_scale(2.0)

    def assert_clean(self, c, name):
        w, h = c._size()
        boxes = []
        for i in text_items(c):
            x0, y0, x1, y1 = c.bbox(i)
            t = c.itemcget(i, "text")
            self.assertGreaterEqual(x0, -1, "%s: %r leaves the canvas" % (name, t))
            self.assertGreaterEqual(y0, -1, "%s: %r leaves the canvas" % (name, t))
            self.assertLessEqual(x1, w + 1, "%s: %r leaves the canvas" % (name, t))
            self.assertLessEqual(y1, h + 1, "%s: %r leaves the canvas" % (name, t))
            boxes.append((x0, y0, x1, y1, t, c.itemcget(i, "angle")))
        for a in range(len(boxes)):
            for b in range(a + 1, len(boxes)):
                p, q = boxes[a], boxes[b]
                if float(p[5] or 0) % 180 and float(q[5] or 0) % 180 and p[5] == q[5] and float(p[5]) % 90:
                    continue    # two slanted labels: their boxes overlap, their glyphs do not
                ox = min(p[2], q[2]) - max(p[0], q[0])
                oy = min(p[3], q[3]) - max(p[1], q[1])
                self.assertFalse(ox > 2 and oy > 2, "%s: %r overlaps %r" % (name, p[4], q[4]))

    def test_gallery_scale_page(self):
        frame = tk.Frame(self.root)
        frame.pack()
        self.addCleanup(frame.destroy)
        widgets = build_scale(frame)
        fill_scale(widgets)
        self.root.update()
        for name in ("diemap_grid", "diemap_line", "parity30k", "wafer_w01", "wafer_w02"):
            c = widgets[name]
            c.redraw()
            self.assertAlmostEqual(c._k, round_factor(2.0 * c._display), places=6)
            self.assert_clean(c, name)
        a, b = widgets["wafer_w01"], widgets["wafer_w02"]
        self.assertGreaterEqual(b.winfo_x(), a.winfo_x() + a.winfo_width())    # side by side

    def test_heat_72_by_40(self):
        frame = tk.Frame(self.root)
        frame.pack()
        self.addCleanup(frame.destroy)
        widgets = build_folds(frame)
        fill_folds(widgets)
        self.root.update()
        for name in ("heat_72x40", "heat_24x12", "hist_far"):
            widgets[name].redraw()
            self.assert_clean(widgets[name], name)

    def test_line_chart_12_series_with_legend(self):
        # the legend needs 360 px per unit of factor: 720 at 2.0
        c = LineChart(self.root, width=960, height=640)
        c.pack()
        self.addCleanup(c.destroy)
        rs = np.random.RandomState(4)
        # the legend lists the emphasised series: twelve of them, so it must wrap or cap
        series = [LineSeries("die %02d" % d, 40 + rs.normal(0, 0.3, 12), emphasis=True) for d in range(11)]
        series.append(LineSeries("Wafer mean", np.full(12, 40.0), emphasis=True))
        c.set_title("GLR_FSW_L0 across structures, Row 0")
        c.set_axis_labels("Position", "GLR_FSW_L0")
        c.set_series(series, categories=["P%d" % i for i in range(12)])
        self.root.update()
        c.redraw()
        self.assert_clean(c, "line 12")
        legend = [c.itemcget(i, "text") for i in text_items(c) if c.itemcget(i, "text").startswith(("die", "+"))]
        self.assertTrue(legend)


class FontFamilyTest(TkCase):
    """Every text of every chart kind is drawn in the interface family (Segoe UI on Windows, as
    semlab.ui.theme), never in a fallback: a family Tk cannot resolve becomes a serif face."""

    def families(self, c):
        return {(tkfont.Font(root=c, font=c.itemcget(i, "font")).actual("family"), c.itemcget(i, "text"))
                for i in text_items(c)}

    def walk(self, user, size=(480, 320)):
        from semlab.plot.core import ui_family
        from semlab.plot.gallery import build, fill
        set_plot_scale(user)
        frame = tk.Frame(self.root)
        frame.pack()
        self.addCleanup(frame.destroy)
        charts = {}
        charts.update(build(frame, size[0], size[1], columns=4))
        fill(charts)
        sub = tk.Frame(frame)
        sub.grid(row=9, column=0)
        scale = build_scale(sub)
        fill_scale(scale)
        charts.update({"scale_" + k: v for k, v in scale.items()})
        sub2 = tk.Frame(frame)
        sub2.grid(row=10, column=0)
        folds = build_folds(sub2)
        fill_folds(folds)
        charts.update({"folds_" + k: v for k, v in folds.items()})
        # the empty and the message states as well
        empty = type(charts["scatter"])(frame, width=480, height=320)
        empty.grid(row=11, column=0)
        empty.set_empty_message("No TEM dataset: create or load TEM data in Registry.")
        msg = type(charts["line"])(frame, width=480, height=320)
        msg.grid(row=11, column=1)
        msg.show_message("No TEM")
        charts.update({"empty": empty, "message": msg})
        self.root.update()
        want = ui_family(frame)
        if os.name == "nt":
            self.assertEqual(want, "Segoe UI")
        n = 0
        for name, c in charts.items():
            c.redraw()
            for fam, text in self.families(c):
                n += 1
                self.assertEqual(fam, want, "%s at user %.1f: %r drawn in %s" % (name, user, text, fam))
        self.assertGreater(n, 100)

    def test_at_factor_1(self):
        set_auto_scale(False)
        self.walk(1.0)

    def test_at_the_largest_factor(self):
        # the user maximum (auto on adds nothing above it: the cap, contracts 3.1). At k 3 a 480x320
        # chart is a 160x107 reference chart and says "Too small" (W3-plot-ticks), so the basic page
        # is built twice as large here to have its texts drawn.
        self.walk(3.0, (960, 640))

    def test_export_face(self):
        from semlab.plot.core import _pil_font, ui_family
        if os.name != "nt":
            self.skipTest("the Windows face")
        for bold in (False, True):
            f = _pil_font(15, bold)
            self.assertEqual(f.getname()[0], ui_family(self.root))


class ColourBarTest(TkCase):
    def test_one_value_draws_no_colour_bar(self):
        from semlab.plot import WaferMap
        c = WaferMap(self.root, width=480, height=320)
        c.pack()
        self.addCleanup(c.destroy)
        xi, yi = np.meshgrid(np.arange(-2, 3), np.arange(-2, 3))
        def bar_items():   # colour bar: the 48 stops right of the plot
            x1 = c._tr.x1
            return [i for i in c.find_all() if c.type(i) == "rectangle" and c.coords(i)[0] > x1 + 2]
        c.set_dies(xi.ravel(), yi.ravel(), np.ones(25))
        self.root.update()
        self.assertFalse(c._colorbar_shown(*c._lim))
        self.assertEqual(bar_items(), [])
        c.set_dies(xi.ravel(), yi.ravel(), np.ones(25), vmin=0, vmax=2)      # a shared scale stays
        self.root.update()
        self.assertGreaterEqual(len(bar_items()), 40)
        c.set_dies(xi.ravel(), yi.ravel(), np.arange(25.0))
        self.root.update()
        self.assertGreaterEqual(len(bar_items()), 40)


class CaptionTest(TkCase):
    def test_tem_order_clear_of_the_arrow(self):
        from semlab.plot import DieMap
        set_auto_scale(False)
        for u in (1.0, 2.0):
            set_plot_scale(u)
            for vertical in (False, True):
                c = DieMap(self.root, width=560, height=420)
                c.pack()
                self.addCleanup(c.destroy)
                g = np.arange(10, dtype=float)
                xx, yy = np.meshgrid(g, g)
                x, y = xx.ravel(), yy.ravel()
                c.set_points(x, y, values=x + y)
                sel = np.nonzero(x == 4)[0] if vertical else np.nonzero(y == 4)[0]
                c.set_alignment(x[sel], y[sel], ["T%d" % (j + 1) for j in range(len(sel))], direction=True)
                self.root.update()
                c.redraw()
                # W5-plot-outside: the band of structure names is named outside the frame ("TEM
                # order", or "TEM" where that has no room), so clear of the arrow inside it
                cap = [i for i in text_items(c) if c.itemcget(i, "text") in ("TEM order", "TEM")]
                arrows = [i for i in c.find_all() if c.type(i) == "line" and c.itemcget(i, "arrow") == "last"]
                self.assertTrue(cap and arrows)
                a, b = c.bbox(cap[0]), c.bbox(arrows[0])
                apart = a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1]
                self.assertTrue(apart, "user %.1f vertical %s: caption %s on arrow %s" % (u, vertical, a, b))
                x0, y0, x1, y1 = c._tr.rect
                self.assertTrue(a[2] <= x0 + 1 or a[0] >= x1 - 1 or a[3] <= y0 + 1, "the band's name is outside")


if __name__ == "__main__":
    unittest.main()
