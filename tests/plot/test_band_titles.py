"""W3-plot-band: a line chart's band stands at the x of the series it belongs to, and an axis title
stays under (or beside) its own axis when a square plot leaves part of the canvas free."""
import tkinter as tk
import unittest

import numpy as np

from semlab.plot import DieMap, LineChart, LineSeries, ScatterChart, WaferMap
from semlab.plot.core import square_rect, title_shift
from semlab.plot.gallery import demo_die_layout, demo_wafer_dies
from semlab.plot.line import BAND, band_points


def prepared(x, emphasis=False):
    return {"x": np.asarray(x, dtype=float), "emphasis": emphasis}


class BandPointsTest(unittest.TestCase):
    def test_band_takes_the_x_of_its_series(self):
        x, lo, hi = band_points(([1, 2, 3, 4], [2, 3, 4, 5]), [prepared([1, 2, 3, 4])])
        self.assertEqual(x.tolist(), [1, 2, 3, 4])          # was 0..3: one step to the left
        self.assertEqual(lo.tolist(), [1, 2, 3, 4])

    def test_emphasised_series_of_the_same_length_wins(self):
        series = [prepared([10, 20, 30]), prepared([1, 2, 3, 4]), prepared([5, 6, 7, 8], emphasis=True)]
        x, _, _ = band_points(([0] * 4, [1] * 4), series)
        self.assertEqual(x.tolist(), [5, 6, 7, 8])
        x, _, _ = band_points(([0] * 3, [1] * 3), series)
        self.assertEqual(x.tolist(), [10, 20, 30])          # no emphasised one of 3: the first of 3

    def test_explicit_x_and_fallback(self):
        x, lo, hi = band_points(([3, 5, 7], [0, 0, 0], [1, 1, 1]), [prepared([1, 2, 3])])
        self.assertEqual(x.tolist(), [3, 5, 7])
        x, _, _ = band_points(([0, 0], [1, 1]), [prepared([1, 2, 3])])
        self.assertEqual(x.tolist(), [0, 1])                 # no series of 2: category positions
        self.assertIsNone(band_points(None, []))
        self.assertIsNone(band_points(([], []), []))


class SquareRectTest(unittest.TestCase):
    def test_square_is_centred_across_and_at_the_top(self):
        self.assertEqual(square_rect((0, 0, 100, 40)), (30.0, 0.0, 70.0, 40.0))
        self.assertEqual(square_rect((0, 0, 40, 100)), (0.0, 0.0, 40.0, 40.0))
        self.assertEqual(title_shift((30, 0, 70, 40), (0, 0, 100, 40)), (30, 0))
        self.assertEqual(title_shift((0, 0, 40, 40), (0, 0, 40, 100)), (0, 60))
        self.assertEqual(title_shift((0, 0, 40, 40), None), (0.0, 0.0))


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
        # a fresh withdrawn Toplevel per size: a withdrawn window keeps the size of its first content
        top = tk.Toplevel(self.root)
        top.withdraw()
        self.addCleanup(top.destroy)
        c = cls(top, width=w, height=h)
        c.pack()
        top.update()
        return c

    def item(self, c, text):
        found = [i for i in c.find_all() if c.type(i) == "text" and c.itemcget(i, "text") == text]
        self.assertTrue(found, "no text item %r" % text)
        return found[0]


class LineBandTest(TkCase):
    def test_band_drawn_under_its_line(self):
        # the Model tab's "Wafers needed": RMSE against k = 1..4 with a 10-90 % band
        c = self.make(LineChart, 600, 400)
        k = [1, 2, 3, 4]
        c.set_series([LineSeries("RMSE", [1.6, 1.4, 1.3, 1.25], x=k, emphasis=True)],
                     band=([1.4, 1.25, 1.2, 1.18], [1.9, 1.6, 1.45, 1.35]))
        c.update()
        tr = c._tr
        polys = [i for i in c.find_all() if c.type(i) == "polygon" and c.itemcget(i, "fill") == BAND]
        self.assertTrue(polys)
        xs = np.array(c.coords(polys[0])[0::2])
        self.assertAlmostEqual(xs.min(), tr.px(1.0), delta=1.0)
        self.assertAlmostEqual(xs.max(), tr.px(4.0), delta=1.0)
        self.assertLess(tr.xlo, 1.0)
        self.assertGreater(tr.xlo, 0.5)                      # the home view no longer reaches 0

    def test_categories_without_x_unchanged(self):
        c = self.make(LineChart, 600, 400)
        c.set_series([LineSeries("mean", [1, 2, 3], emphasis=True)], categories=["a", "b", "c"],
                     band=([0.5, 1.5, 2.5], [1.5, 2.5, 3.5]))
        self.assertEqual(c._band[0].tolist(), [0, 1, 2])

    def test_nan_x_breaks_the_band(self):
        c = self.make(LineChart, 600, 400)
        c.set_series([LineSeries("m", [1, 2, 3, 4, 5], x=[1, 2, np.nan, 4, 5], emphasis=True)],
                     band=([0, 1, 2, 3, 4], [2, 3, 4, 5, 6]))
        c.update()
        polys = [i for i in c.find_all() if c.type(i) == "polygon" and c.itemcget(i, "fill") == BAND]
        self.assertEqual(len(polys), 2)                       # two runs, none through the NaN


class AxisTitlesTest(TkCase):
    SIZES = [(640, 760), (560, 440), (900, 300), (480, 320), (300, 700)]

    def check(self, c, xlabel, ylabel):
        c.update()
        x0, y0, x1, y1 = c._tr.rect
        k = c._k
        bx = c.bbox(self.item(c, xlabel))
        self.assertGreaterEqual(bx[1], y1)
        self.assertLessEqual(bx[1] - y1, 50 * k, "x title %d px under its axis" % (bx[1] - y1))
        self.assertAlmostEqual((bx[0] + bx[2]) / 2, (x0 + x1) / 2, delta=2)
        by = c.bbox(self.item(c, ylabel))
        self.assertLessEqual(by[2], x0)
        self.assertLessEqual(x0 - by[2], 90 * k, "y title %d px left of its axis" % (x0 - by[2]))
        self.assertAlmostEqual((by[1] + by[3]) / 2, (y0 + y1) / 2, delta=2)

    def test_parity(self):
        rs = np.random.RandomState(0)
        y = rs.normal(20, 2, 300)
        groups = ["LOT01 / W%02d" % (i % 5 + 1) for i in range(300)]
        for w, h in self.SIZES:
            with self.subTest(size=(w, h)):
                c = self.make(ScatterChart, w, h)
                c.set_title("Predicted against TEM")
                c.set_axis_labels("TEM", "Predicted")
                c.set_data(y, y + rs.normal(0, 1, 300), groups=groups, identity=True)
                self.check(c, "TEM", "Predicted")
                x0, y0, x1, y1 = c._tr.rect
                self.assertAlmostEqual(x1 - x0, y1 - y0, delta=1)
                if c._legend_shown(_P(c), w):
                    lx = c.bbox(self.item(c, "LOT01 / W01"))[0]
                    self.assertLessEqual(lx - x1, 50 * c._k)   # the legend stays beside the plot

    def test_wafer_map(self):
        xi, yi, v = demo_wafer_dies()
        for w, h in self.SIZES:
            with self.subTest(size=(w, h)):
                c = self.make(WaferMap, w, h)
                c.set_axis_labels("XINDEX", "YINDEX")
                c.set_dies(xi, yi, v, unit="nm")
                self.check(c, "XINDEX", "YINDEX")

    def test_die_map(self):
        xs, ys, rows, cols, vals = demo_die_layout()
        for w, h in self.SIZES:
            with self.subTest(size=(w, h)):
                c = self.make(DieMap, w, h)
                c.set_axis_labels("XLOCAL (um)", "YLOCAL (um)")
                c.set_points(xs, ys, row=rows, col=cols, values=vals, unit="nm")
                self.check(c, "XLOCAL (um)", "YLOCAL (um)")


class _P:
    """The painter's k for `_legend_shown`."""
    def __init__(self, c):
        self.k = c._k


if __name__ == "__main__":
    unittest.main()
