"""W3-plot-ticks: whole-number axes tick whole numbers, a text drawn next to a mark is whole or
absent, titles end at a word, and the y title keeps the x title's clearance from its tick labels."""
import re
import tkinter as tk
import unittest

import numpy as np

from semlab.plot import BarChart, Histogram, LineChart, LineSeries, ScatterChart, WaferMap
from semlab.plot.core import annotation_fields, fit_annotation, truncate_text, truncate_words
from semlab.plot.gallery import demo_wafer_dies
from semlab.plot.ticks import all_whole, whole_ticks

NUMBER = re.compile(r"^[-+]?\d+(\.\d+)?$")


class FakePainter:
    """Text widths of 7 px per character."""
    k = 1.0

    def text_width(self, s, size=11, bold=False):
        return 7.0 * len(s)


class WholeTicksTest(unittest.TestCase):
    def test_few_values_each_once(self):
        self.assertEqual(whole_ticks(0.91, 4.09, 320, 30, [1, 2, 3, 4]), [1, 2, 3, 4])
        self.assertEqual(whole_ticks(0.91, 4.09, 600, 30, [1, 2, 3, 4]), [1, 2, 3, 4])

    def test_crowded_values_take_a_whole_step(self):
        got = whole_ticks(0.91, 4.09, 60, 30, [1, 2, 3, 4])
        self.assertEqual(got, [2.0, 4.0])
        got = whole_ticks(0, 40, 300, 30, list(range(41)))
        self.assertTrue(all(v == int(v) for v in got))
        self.assertEqual(got[:3], [0.0, 5.0, 10.0])

    def test_never_a_half(self):
        for length in (40, 80, 160, 320, 640, 1280):
            for hi in (1, 2, 3, 7, 12, 50, 1000):
                got = whole_ticks(-0.2, hi + 0.2, length, 25)
                self.assertTrue(all(v == int(v) for v in got), (length, hi, got))

    def test_all_whole(self):
        self.assertTrue(all_whole([1, 2.0, np.nan, 4]))
        self.assertFalse(all_whole([1, 2.5]))
        self.assertFalse(all_whole([np.nan]))
        self.assertFalse(all_whole([]))


class TextRulesTest(unittest.TestCase):
    def test_title_ends_at_a_word(self):
        p = FakePainter()
        s = "Predicted against TEM (STR, LOWO)"
        self.assertEqual(truncate_words(p, s, 7 * 30), "Predicted against TEM...")
        self.assertEqual(truncate_words(p, s, 7 * 40), s)
        # never inside a word or a parenthesis, never in the middle (W3-plot-fit-b): "Pred...nm)"
        # read as neither; the first word alone, else nothing
        self.assertEqual(truncate_words(p, "Predicted (nm)", 7 * 12), "Predicted...")
        self.assertEqual(truncate_words(p, "Predicted (nm)", 7 * 11), "")
        self.assertEqual(truncate_words(p, "GLR_FSW_L0_LE1000", 7 * 10), "")
        self.assertEqual(truncate_words(p, "standardised coefficient", 7 * 15), "standardised...")
        self.assertEqual(truncate_words(p, "Positions in die (3,-1): GLR_FSW_L0", 7 * 26),
                         "Positions in die (3,-1)...")
        self.assertEqual(truncate_words(p, "Positions in die (3,-1): GLR_FSW_L0", 7 * 22),
                         "Positions in die...")

    def test_end_cut_never_inside_a_parenthesis(self):
        p = FakePainter()
        p.text_width = lambda s, size=11, bold=False: 7.0 * len(s)
        self.assertEqual(truncate_text(p, "die 7 (current)", 7 * 12), "die 7...")
        self.assertEqual(truncate_text(p, "TEM (right axis)", 7 * 10), "TEM...")
        self.assertEqual(truncate_text(p, "(a) b", 7 * 4), "")
        self.assertEqual(truncate_text(p, "GLR_FSW_L0_LE1000", 7 * 10), "GLR_FSW...")

    def test_annotation_drops_last_fields(self):
        p = FakePainter()
        p.text_width = lambda s, size=11, bold=False: 7.0 * len(s)
        text = "R2 = 0.90 (chance 0.05)   RMSE 1.35   n = 1056"
        self.assertEqual(annotation_fields(text), ["R2 = 0.90 (chance 0.05)", "RMSE 1.35", "n = 1056"])
        self.assertEqual(fit_annotation(p, text, 7 * 40), ["R2 = 0.90 (chance 0.05)   RMSE 1.35"])
        self.assertEqual(fit_annotation(p, text, 7 * 24), ["R2 = 0.90 (chance 0.05)"])
        self.assertEqual(fit_annotation(p, text, 7 * 10), [])


class TkCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = tk.Tk()
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.root.update_idletasks()
        cls.root.destroy()

    def make(self, cls, w, h):
        top = tk.Toplevel(self.root)
        top.withdraw()
        self.addCleanup(top.destroy)
        c = cls(top, width=w, height=h)
        c.pack()
        top.update()
        return c

    def texts(self, c):
        return [(c.itemcget(i, "text"), c.bbox(i)) for i in c.find_all()
                if c.type(i) == "text" and c.itemcget(i, "text")]


def wafers_needed(c):
    c.set_axis_labels("Training wafers", "RMSE")
    c.set_series([LineSeries("median RMSE", [1.62, 1.41, 1.33, 1.28], x=[1, 2, 3, 4], emphasis=True)],
                 band=([1.42, 1.27, 1.22, 1.2], [1.95, 1.62, 1.46, 1.37]))


class WholeAxisTest(TkCase):
    def x_labels(self, c):
        y1 = c._tr.y1
        return [t for t, b in self.texts(c) if NUMBER.match(t) and y1 < b[1] < y1 + 30 * c._k]

    def test_wafers_needed_ticks_each_count(self):
        for w, h in ((560, 440), (1000, 400), (320, 300)):
            with self.subTest(size=(w, h)):
                c = self.make(LineChart, w, h)
                wafers_needed(c)
                c.update()
                self.assertEqual(self.x_labels(c), ["1", "2", "3", "4"])

    def test_counts_never_a_half(self):
        c = self.make(LineChart, 480, 320)
        c.set_series([LineSeries("dies", [0, 1, 3, 2, 1, 0, 2], emphasis=True)])
        c.update()
        x0 = c._tr.x0
        ylabels = [t for t, b in self.texts(c) if NUMBER.match(t) and b[2] <= x0]
        self.assertTrue(ylabels)
        self.assertTrue(all("." not in t for t in ylabels), ylabels)
        self.assertTrue(all("." not in t for t in self.x_labels(c)))

    def test_scatter_whole_x(self):
        c = self.make(ScatterChart, 480, 320)
        c.set_data([1, 2, 3, 1, 2, 3], [0.5, 0.7, 0.9, 0.6, 0.8, 1.0])
        c.update()
        self.assertEqual(self.x_labels(c), ["1", "2", "3"])

    def test_vertical_count_bars(self):
        c = self.make(BarChart, 480, 320)
        c.set_data(["a", "b", "c"], [1, 3, 2], horizontal=False)
        c.update()
        x0 = c._tr.x0
        ylabels = [t for t, b in self.texts(c) if NUMBER.match(t) and b[2] <= x0]
        self.assertTrue(ylabels)
        self.assertTrue(all("." not in t for t in ylabels), ylabels)


class ValueLabelTest(TkCase):
    NAMES = ["GLR_FSW_L0", "GLR_HGT_L0", "GLR_SWA_L0", "GLR_BSW_L0", "GLR_BCD_L0"]
    VALUES = [1.86, 1.08, -1.24, -1.14, -0.0444]

    def coefficient_bars(self, w, h):
        c = self.make(BarChart, w, h)
        c.set_title("Selected features (coefficient; share of folds)")
        c.set_data(self.NAMES, self.VALUES, secondary=[1, 1, 1, 0.8, 0.4])
        c.update()
        return c

    def test_value_labels_whole_or_absent(self):
        for w in (200, 240, 250, 320, 480, 640):
            with self.subTest(width=w):
                c = self.coefficient_bars(w, 420)
                shown = self.texts(c)
                if c._tr is None:
                    self.assertIn("Too small", [t for t, _ in shown])
                    continue
                x0, y0, x1, y1 = c._tr.rect
                self.assertGreaterEqual(x1 - x0, 32 * c._k - 1)
                for t, b in shown:
                    if t in c._texts:
                        self.assertGreaterEqual(b[0], x0 - 1, "%r cut at the left at %d" % (t, w))
                        self.assertLessEqual(b[2], x1 + 1, "%r cut at the right at %d" % (t, w))
                # the category labels come first: every name shows, whole or with an ellipsis
                for name in self.NAMES:
                    self.assertTrue(any(t == name or (t.endswith("...") and name.startswith(t[:-3]))
                                        for t, _ in shown), name)

    def test_wide_chart_keeps_its_labels(self):
        c = self.coefficient_bars(640, 420)
        shown = [t for t, _ in self.texts(c)]
        for t in ("1.86", "-1.24", "-0.0444", "100%"):
            self.assertIn(t, shown)

    def test_vertical_labels_fit_their_slot(self):
        c = self.make(BarChart, 240, 300)
        c.set_data(["W%02d" % i for i in range(6)], [0.912, -0.153, 0.5, 0.77, 0.31, -0.02],
                   horizontal=False, value_format="{:.3f}")
        c.update()
        tr = c._tr
        for t, b in self.texts(c):
            if t in c._texts:
                self.assertLessEqual(b[2] - b[0], abs(tr.sx) + 1, t)
                self.assertGreaterEqual(b[1], tr.y0 - 1, t)


class TitleAnnotationTest(TkCase):
    def test_parity_annotation_and_title(self):
        rs = np.random.RandomState(0)
        y = rs.normal(20, 2, 200)
        for w, h in ((240, 240), (320, 300), (480, 320), (640, 760)):
            with self.subTest(size=(w, h)):
                c = self.make(ScatterChart, w, h)
                c.set_title("Predicted against TEM (STR, LOWO)")
                c.set_axis_labels("TEM", "Predicted")
                c.set_data(y, y + rs.normal(0, 1, 200), identity=True,
                           annotation="R2 = 0.90 (chance 0.05)   RMSE 1.35   n = 1056")
                c.update()
                shown = self.texts(c)
                title = [t for t, _ in shown if t.startswith("Predicted against") or t.startswith("Predicted...")]
                self.assertTrue(title)
                t = title[0]
                if t.endswith("..."):
                    self.assertTrue("Predicted against TEM (STR, LOWO)".startswith(t[:-3]))
                    self.assertIn(t[:-3].split(" ")[-1], ("Predicted", "against", "TEM"))
                # the annotation is a caption under the plot (W5-plot-outside): on the canvas, below
                # the plot, whole fields only
                ann = [(t, b) for t, b in shown if t.startswith("R2")]
                for t, b in ann:
                    self.assertLessEqual(b[2], w, "caption past the canvas at %d" % w)
                    self.assertGreaterEqual(b[1], c._tr.y1, "caption over the plot at %d" % w)
                    self.assertTrue("R2 = 0.90 (chance 0.05)   RMSE 1.35   n = 1056".startswith(t))
                self.assertEqual(bool(ann), "caption" in c.shown.outside)


class YTitleClearanceTest(TkCase):
    def check(self, c, ylabel):
        c.update()
        x0 = c._tr.x0
        k = c._k
        shown = self.texts(c)
        yb = [b for t, b in shown if t == ylabel][0]
        ticks = [b for t, b in shown if b[2] <= x0 - 3 * k and b[0] > yb[0] and t != ylabel
                 and b[1] >= c._tr.y0 - 12 * k and b[3] <= c._tr.y1 + 12 * k]
        self.assertTrue(ticks)
        left = min(b[0] for b in ticks)
        self.assertGreaterEqual(left - yb[2], 2 * k, "y title %d px from its tick labels" % (left - yb[2]))
        self.assertLessEqual(left - yb[2], 12 * k)

    def test_parity_sizes(self):
        rs = np.random.RandomState(1)
        y = rs.normal(20, 2, 300)
        for w, h in ((640, 760), (560, 440), (480, 320), (1000, 400), (300, 700)):
            with self.subTest(size=(w, h)):
                c = self.make(ScatterChart, w, h)
                c.set_axis_labels("TEM", "Predicted")
                c.set_data(y, y + rs.normal(0, 1.3, 300), identity=True)
                self.check(c, "Predicted")

    def test_other_charts(self):
        c = self.make(LineChart, 560, 440)
        wafers_needed(c)
        self.check(c, "RMSE")
        xi, yi, v = demo_wafer_dies()
        c = self.make(WaferMap, 640, 760)
        c.set_axis_labels("XINDEX", "YINDEX")
        c.set_dies(xi, yi, v)
        self.check(c, "YINDEX")
        c = self.make(Histogram, 420, 300)
        c.set_axis_labels("R2", "count")
        c.set_data(np.random.RandomState(2).normal(0, 0.1, 200), bins=30)
        self.check(c, "count")


if __name__ == "__main__":
    unittest.main()
