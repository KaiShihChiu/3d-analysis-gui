"""`HeatMap` and `Histogram` (contracts.md 3.3, decision D-14): the pure helpers, and the widgets on a
withdrawn root at the sizes of the brief (2 by 3, 24 by 12, 72 by 40, 600 by 40)."""
import math
import os
import shutil
import tempfile
import tkinter as tk
import types
import unittest

import numpy as np
from PIL import Image

from semlab.plot import HeatMap, Histogram
from semlab.plot.gallery import fold_coefficients, permutation_r2
from semlab.plot.heatmap import column_label_plan, column_label_extent, thinned, truncate_middle
from semlab.plot.histogram import histogram_bins, marker_label_side


def ev(**kw):
    base = {"x": 0, "y": 0, "delta": 0, "num": None, "keysym": "", "width": 0, "height": 0}
    base.update(kw)
    return types.SimpleNamespace(**base)


def text_items(c):
    return [i for i in c.find_all() if c.type(i) == "text"]


def texts(c):
    return [c.itemcget(i, "text") for i in text_items(c)]


class PureTest(unittest.TestCase):
    def test_column_label_plan(self):
        self.assertEqual(column_label_plan(120, 100, 15), (0, 1))      # fits flat
        self.assertEqual(column_label_plan(40, 110, 15), (45, 1))      # slanted, all of them
        self.assertEqual(column_label_plan(18, 110, 15), (90, 1))      # upright, all of them
        angle, k = column_label_plan(8, 110, 15)                         # upright, every k-th
        self.assertEqual(angle, 90)
        self.assertIn(k, (2, 5))
        self.assertGreaterEqual(k * 8, 17)

    def test_extent_grows_with_the_label(self):
        for angle in (0, 45, 90):
            a = column_label_extent(angle, 60, 15)
            b = column_label_extent(angle, 120, 15)
            self.assertGreaterEqual(b[0], a[0])
        self.assertAlmostEqual(column_label_extent(90, 120, 15)[0], 120)

    def test_thinned_keeps_first_and_last(self):
        self.assertEqual(thinned(5, 1), [0, 1, 2, 3, 4])
        self.assertEqual(thinned(40, 2)[0], 0)
        self.assertEqual(thinned(40, 2)[-1], 39)
        self.assertEqual(thinned(41, 2)[-2:], [38, 40])
        self.assertEqual(thinned(11, 5), [0, 5, 10])
        self.assertEqual(thinned(12, 5), [0, 5, 11])       # 11 replaces 10, one apart
        self.assertEqual(thinned(0, 3), [])

    def test_truncate_middle_keeps_both_ends(self):
        p = types.SimpleNamespace(text_width=lambda s, size=11: 6.0 * len(s))
        a = truncate_middle(p, "IMG_Topography3_glcm_homogeneity", 126)
        b = truncate_middle(p, "IMG_Topography3_glcm_contrast", 126)
        self.assertLessEqual(len(a) * 6.0, 126)
        self.assertTrue(a.startswith("IMG_") and a.endswith("homogeneity"), a)
        self.assertTrue(b.startswith("IMG_") and b.endswith("contrast"), b)
        self.assertIn("...", a)
        self.assertEqual(truncate_middle(p, "SWA_L0", 126), "SWA_L0")
        self.assertEqual(truncate_middle(p, "abc", 0), "")

    def test_histogram_bins(self):
        counts, edges = histogram_bins([0.0, 0.1, 0.2, np.nan, 1.0], bins=10)
        self.assertEqual(int(counts.sum()), 4)
        self.assertEqual(len(edges), 11)
        self.assertTrue(np.allclose(np.diff(edges), 0.1))
        counts, edges = histogram_bins([2.0, 2.0], bins=5)
        self.assertEqual(int(counts.sum()), 2)
        self.assertLess(edges[0], 2.0)
        self.assertGreater(edges[-1], 2.0)
        counts, edges = histogram_bins([np.nan])
        self.assertEqual(len(counts), 0)

    def test_marker_label_side(self):
        self.assertEqual(marker_label_side(100, 50, 500, 120), "w")
        self.assertEqual(marker_label_side(480, 50, 500, 120), "e")
        self.assertEqual(marker_label_side(260, 50, 300, 400), "e")


class TkCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = tk.Tk()
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.root.update_idletasks()
        cls.root.destroy()

    def make(self, cls, w=560, h=420):
        c = cls(self.root, width=w, height=h)
        c.pack()
        self.root.update()
        self.addCleanup(c.destroy)
        return c

    def assert_texts_inside(self, c, w, h):
        for i in text_items(c):
            x0, y0, x1, y1 = c.bbox(i)
            self.assertGreaterEqual(x0, -1, c.itemcget(i, "text"))
            self.assertGreaterEqual(y0, -1, c.itemcget(i, "text"))
            self.assertLessEqual(x1, w + 1, c.itemcget(i, "text"))
            self.assertLessEqual(y1, h + 1, c.itemcget(i, "text"))


class HeatMapTest(TkCase):
    def heat(self, nf, nx, w=560, h=420):
        c = self.make(HeatMap, w, h)
        v, rows, cols = fold_coefficients(nf, nx)
        c.set_title("Stability")
        c.set_data(v, rows, cols, value_format="{:+.2f}")
        self.root.update()
        return c, v, rows, cols

    def cell_xy(self, c, r, col):
        tr = c._tr
        return tr.px(float(col)), tr.py(float(r))

    def test_nearly_empty_2_by_3(self):
        c, v, rows, cols = self.heat(2, 3)
        t = texts(c)
        self.assertIn("W01", t)
        self.assertIn("W02", t)
        shown = [s for s in t if s.startswith("GLR_FSW")]
        self.assertTrue(shown)
        # values are printed in cells this large; NaN cells print nothing
        for val in v[np.isfinite(v)].tolist():
            self.assertIn("%+.2f" % val, t)
        self.assertTrue(np.isnan(v).any())
        self.assertEqual(sum(1 for s in t if s.startswith("+")), int((v > 0).sum()))
        # the matrix stays compact instead of stretching 3 cells over the canvas
        tr = c._tr
        self.assertLessEqual(tr.x1 - tr.x0, 3 * 110 * c._k + 1)
        self.assertLessEqual(tr.y1 - tr.y0, 2 * 44 * c._k + 1)
        self.assert_texts_inside(c, 560, 420)

    def test_nan_is_white_with_an_outline(self):
        v = np.array([[0.0001, np.nan], [-0.5, 0.5]])
        c = self.make(HeatMap)
        c.set_data(v, ["a", "b"], ["x", "y"])
        self.root.update()
        X, Y = self.cell_xy(c, 0, 1)
        nan_items = [i for i in c.find_overlapping(X - 1, Y - 1, X + 1, Y + 1) if c.type(i) == "rectangle"]
        fills = [c.itemcget(i, "fill") for i in nan_items]
        outlines = [c.itemcget(i, "outline") for i in nan_items]
        self.assertIn("#ffffff", fills)
        self.assertTrue(any(o not in ("", "#ffffff") for o in outlines))
        # a value next to zero gets a colour of the scale, but never the outline NaN has
        X, Y = self.cell_xy(c, 0, 0)
        near_zero = [i for i in c.find_overlapping(X - 1, Y - 1, X + 1, Y + 1) if c.type(i) == "rectangle"
                     and c.itemcget(i, "fill") not in ("", "#ffffff")]
        self.assertTrue(near_zero)
        self.assertEqual(c.itemcget(near_zero[-1], "outline"), "")
        # the key says what blank means
        self.assertIn("none", texts(c))

    def test_hover_and_select_give_row_and_col(self):
        c, v, rows, cols = self.heat(24, 12)
        got = []
        c.on_select(got.append)
        hovered = []
        c.on_hover(hovered.append)
        X, Y = self.cell_xy(c, 3, 1)
        c._on_motion(ev(x=X, y=Y))
        self.assertEqual(hovered[-1], (3, 1))
        tip = "\n".join(t for t in (c.itemcget(i, "text") for i in c.find_withtag("tip")
                                    if c.type(i) == "text"))
        val = v[3, 1]
        want = "%s, %s: %s" % (rows[3], cols[1], "none" if not math.isfinite(val) else "%+.2f" % val)
        self.assertEqual(tip, want)
        c._on_press(ev(x=X, y=Y))
        c._on_release(ev(x=X, y=Y))
        self.assertEqual(got, [(3, 1)])
        self.assertTrue(c.find_withtag("overlay"))
        c._on_motion(ev(x=2, y=2))
        self.assertIsNone(hovered[-1])

    def test_24_by_12_labels(self):
        c, v, rows, cols = self.heat(24, 12)
        angle, stride, cap = c._colplan
        self.assertEqual(stride, 1)               # every feature named
        self.assertIn(angle, (45, 90))            # slanted: flat ones would overlap
        self.assert_texts_inside(c, 560, 420)
        # the rows scroll: the hint says so, and row labels do not overlap
        self.assertTrue(any("of 24" in t for t in texts(c)))
        ys = sorted(c.bbox(i)[1] for i in text_items(c) if c.itemcget(i, "text") in rows)
        self.assertTrue(all(b - a >= 12 for a, b in zip(ys, ys[1:])))

    def test_72_by_40_reads_and_scrolls(self):
        c, v, rows, cols = self.heat(72, 40)
        tr = c._tr
        self.assertGreaterEqual(abs(tr.sy), 18)     # rows tall enough to read their labels
        self.assertIn("Fold 1", texts(c))
        angle, stride, cap = c._colplan
        self.assertIn(angle, (45, 90))
        shown = [t for t in texts(c) if t in cols or "..." in t]
        self.assertGreaterEqual(len(shown), 40 // max(1, stride))
        self.assert_texts_inside(c, 560, 420)
        before = c._tr.view
        c._on_wheel(ev(delta=-120))
        c.redraw()
        self.assertGreater(c._tr.view[2], before[2])
        c.set_selected((60, 5))
        first, last = c._first_visible(c._tr)
        self.assertTrue(first <= 60 <= last)
        self.assertTrue(c.find_withtag("overlay"))

    def test_600_by_40_overview_raster(self):
        c, v, rows, cols = self.heat(600, 40)
        self.assertTrue(c.rastered)
        first, last = c._first_visible(c._tr)
        self.assertGreater(last - first, 40)          # an overview, not 12 rows of 600
        X, Y = self.cell_xy(c, first + 10, 7)
        hovered = []
        c.on_hover(hovered.append)
        c._on_motion(ev(x=X, y=Y))
        self.assertEqual(hovered[-1], (first + 10, 7))
        self.assert_texts_inside(c, 560, 420)

    def test_raster_keeps_nan_off_the_scale(self):
        v = np.full((300, 50), 0.8)
        v[::2, ::3] = np.nan
        c = self.make(HeatMap, 560, 420)
        c.set_data(v, ["r%d" % i for i in range(300)], ["c%d" % i for i in range(50)])
        self.root.update()
        self.assertTrue(c._rgb[0, 0].tolist() == [255, 255, 255])
        self.assertNotEqual(c._rgb[1, 0].tolist(), [255, 255, 255])

    def test_sequential_scale_and_limits(self):
        c = self.make(HeatMap)
        c.set_data([[1.0, 2.0], [3.0, np.nan]], ["a", "b"], ["x", "y"], diverging_scale=False,
                   vmin=0.0, vmax=4.0, unit="nm")
        self.assertEqual(c._lim, (0.0, 4.0))
        self.assertIn("nm", texts(c))

    def test_export(self):
        folder = tempfile.mkdtemp(prefix="semlab_heat_")
        self.addCleanup(shutil.rmtree, folder, True)
        for nf, nx in ((2, 3), (72, 40), (600, 40)):
            c, v, rows, cols = self.heat(nf, nx)
            p = os.path.join(folder, "h%d.png" % nf)
            c.export_png(p, scale=1)
            a = np.asarray(Image.open(p).convert("RGB")).reshape(-1, 3)
            self.assertGreater(len(np.unique(a[::5], axis=0)), 10)


class HistogramTest(TkCase):
    def hist(self, marker, label="observed"):
        c = self.make(Histogram, 420, 300)
        c.set_title("Permutation test")
        c.set_axis_labels("R2", "count")
        c.set_data(permutation_r2(), bins=30, marker=marker, marker_label=label)
        self.root.update()
        return c

    def label_box(self, c, label):
        items = [i for i in text_items(c) if c.itemcget(i, "text") == label]
        self.assertEqual(len(items), 1)
        return c.bbox(items[0])

    def test_marker_label_above_the_plot(self):
        """W5-plot-outside (D-47): the line inside the plot, its label above the frame, on the
        canvas, near the marker's place."""
        r2 = permutation_r2()
        for marker in (0.9, -0.03, float(r2.max()), float(r2.min()), -2.0):
            c = self.hist(marker, "observed R2 %.2f   p = 0.005" % marker)
            tr = c._tr
            w, h = c._size()
            x0, y0, x1, y1 = self.label_box(c, "observed R2 %.2f   p = 0.005" % marker)
            self.assertGreaterEqual(x0, 0, marker)
            self.assertLessEqual(x1, w, marker)
            self.assertLessEqual(y1, tr.y0 + 1, marker)
            X = tr.px(marker)
            self.assertTrue(tr.x0 <= X <= tr.x1, marker)
            self.assertTrue(x0 - 1 <= min(max(X, tr.x0 + 2), tr.x1 - 2) <= x1 + 1 or x1 >= w - 12 or x0 <= 12,
                            "the label stands over its marker, or at the canvas edge")
            self.assertIn("marker label", c.shown.outside)

    def test_equal_bins_and_counts(self):
        c = self.hist(None)
        self.assertEqual(len(c._counts), 30)
        self.assertEqual(int(c._counts.sum()), 200)
        self.assertTrue(np.allclose(np.diff(c._edges), c._edges[1] - c._edges[0]))

    def test_hover_and_select_give_the_bin(self):
        c = self.hist(0.9)
        i = int(np.argmax(c._counts))
        tr = c._tr
        X = tr.px((c._edges[i] + c._edges[i + 1]) / 2)
        Y = tr.py(1.0)
        got = []
        c.on_select(got.append)
        c._on_motion(ev(x=X, y=Y))
        tip = [c.itemcget(k, "text") for k in c.find_withtag("tip") if c.type(k) == "text"]
        self.assertIn("count: %d of 200" % c._counts[i], tip[0])
        c._on_press(ev(x=X, y=Y))
        c._on_release(ev(x=X, y=Y))
        self.assertEqual(got, [i])

    def test_marker_without_label_shows_its_value(self):
        c = self.make(Histogram, 420, 300)
        c.set_data([0.1, 0.2, 0.2, 0.3], bins=3, marker=0.25, unit="nm")
        self.assertTrue(any(t.startswith("0.25") and t.endswith("nm") for t in texts(c)))


if __name__ == "__main__":
    unittest.main()
