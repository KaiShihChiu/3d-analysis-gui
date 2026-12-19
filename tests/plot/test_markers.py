"""W13-plot-render-image: marker kinds on a line chart (circle, square, cross, diamond; filled or
hollow; with or without the line), drawn on screen and in the export, and their legend swatches."""
import tkinter as tk
import unittest

import numpy as np

from semlab.plot import LineChart, LineSeries
from semlab.plot.core import SYMBOLS

RED, BLUE, GREEN = "#d55e00", "#0072b2", "#009e73"


def count(img, hex_color, box=None):
    """Pixels of exactly `hex_color` in the PIL image (inside `box` = (x0, y0, x1, y1) if given)."""
    a = np.asarray(img.convert("RGB"))
    if box is not None:
        x0, y0, x1, y1 = [int(v) for v in box]
        a = a[max(0, y0):y1, max(0, x0):x1]
    c = tuple(int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    return int(np.all(a == c, axis=2).sum())


class MarkerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = tk.Tk()
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.root.update_idletasks()
        cls.root.destroy()

    def chart(self, series, w=600, h=300):
        top = tk.Toplevel(self.root)
        top.withdraw()
        self.addCleanup(top.destroy)
        c = LineChart(top, width=w, height=h)
        c.pack()
        top.update_idletasks()
        c.set_series(series)
        self.assertEqual(c._size(), (w, h))
        return c

    def test_every_kind_draws_in_the_export_and_on_the_canvas(self):
        xs = np.arange(10.0)
        base = LineSeries("curve", xs * 0.5, x=xs, emphasis=True, color="#444444")
        plain = self.chart([base]).render_image(1)
        for shape in SYMBOLS:
            for filled in (True, False):
                s = LineSeries("m", xs * 0.5, x=xs, marker=shape, filled=filled, line=False, color=RED,
                               marker_size=4)
                c = self.chart([base, s])
                self.assertGreater(count(c.render_image(2), RED), 40, (shape, filled))
                self.assertEqual(count(plain, RED), 0)
                n = len(c.find_withtag("kind:data"))
                self.assertGreater(n, 12, (shape, filled))      # the canvas holds the symbols too

    def test_marker_layers_0_7_px_apart_stay_apart(self):
        """A small filled circle and a larger hollow ring at x 0.7 px apart: both colours show,
        and the ring's colour is not hidden by the dot (nor the dot by the ring)."""
        xs = np.linspace(0, 100, 50)
        ys = np.sin(xs / 9) * 10
        c = self.chart([LineSeries("curve", ys, x=xs, emphasis=True, color="#444444")])
        i = [10, 25, 40]
        c.set_series([LineSeries("curve", ys, x=xs, emphasis=True, color="#444444"),
                      LineSeries("a", ys[i], x=xs[i], marker="circle", marker_size=3.0, line=False,
                                 color=RED)])
        per_px = (c._tr.xhi - c._tr.xlo) / (c._tr.x1 - c._tr.x0)
        c.set_series([LineSeries("curve", ys, x=xs, emphasis=True, color="#444444"),
                      LineSeries("a", ys[i], x=xs[i], marker="circle", marker_size=3.0, line=False,
                                 color=RED),
                      LineSeries("b", ys[i], x=xs[i] + 0.7 * per_px, marker="circle", marker_size=5.5,
                                 filled=False, line=False, color=BLUE)])
        for sc in (1, 2):
            img = c.render_image(sc)
            for j in i:
                px, py = c._tr.px(xs[j]) * sc, c._tr.py(ys[j]) * sc
                box = (px - 9 * sc, py - 9 * sc, px + 9 * sc, py + 9 * sc)
                self.assertGreater(count(img, RED, box), 6 * sc * sc // 2, (sc, j))
                self.assertGreater(count(img, BLUE, box), 20 * sc // 2, (sc, j))

    def test_legend_swatches_show_the_symbol(self):
        xs = np.arange(6.0)
        c = self.chart([LineSeries("curve", xs, x=xs, emphasis=True, color="#444444"),
                        LineSeries("sq", xs, x=xs, marker="square", line=False, color=GREEN, marker_size=3),
                        LineSeries("ring", xs, x=xs, marker="circle", filled=False, color=RED)], 700, 300)
        ents = c._legend_entries()
        self.assertEqual(len(ents[0]), 3)                       # a plain line: as before
        self.assertEqual(ents[1][3], "mark")
        self.assertEqual(ents[1][4], ("square", 3.0, True, False))
        self.assertEqual(ents[2][4], ("circle", 3.5, False, True))
        img = c.render_image(2)
        tr = c._tr
        box = (tr.x1 * 2 + 2, tr.y0 * 2, 700 * 2, 300 * 2)      # right of the plot: the legend
        self.assertGreater(count(img, GREEN, box), 30)        # the square swatch (legend, right of plot)
        self.assertGreater(count(img, RED, box), 10)          # the ring swatch, with its line piece

    def test_unknown_marker_is_refused_and_old_calls_work(self):
        top = tk.Toplevel(self.root)
        top.withdraw()
        self.addCleanup(top.destroy)
        c = LineChart(top, width=300, height=200)
        with self.assertRaises(ValueError):
            c.set_series([LineSeries("a", [1.0, 2.0], marker="star")])
        s = LineSeries("a", [1.0, 2.0])
        self.assertEqual((s.marker, s.marker_size, s.filled, s.line), (None, 3.5, True, True))
        c.set_series([s])
        self.assertEqual(c._legend_entries(), [])               # not emphasised, not listed

    def test_hover_finds_a_marker_point(self):
        xs = np.arange(5.0)
        c = self.chart([LineSeries("found", xs * 2, x=xs, marker="cross", line=False)])
        hit = c._hit(c._tr.px(2.0), c._tr.py(4.0))
        self.assertEqual(hit, ("found", 2))


if __name__ == "__main__":
    unittest.main()
