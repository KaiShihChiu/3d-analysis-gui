"""W7-plot-hover-names (E-512): `ScatterChart.set_data(y_names={shape: name})` names a point's y value in
its hover by the point's marker shape ("predicted: 23.1" for a circle, "TEM: 22.8" for a diamond) in
place of the y axis title; a shape without a name, or no `y_names`, keeps the axis title as before.

Runs below and above the raster threshold (`POINTS_VECTOR_MAX`), at tk scaling 1.0 and 1.25 (R-189),
in a fresh withdrawn window per chart (R-102). The tip keeps its place: it does not cover the mark's
hover ring."""
import tkinter as tk
import types
import unittest

import numpy as np

from semlab.plot import ScatterChart, set_auto_scale, set_plot_scale
from semlab.plot.core import POINTS_VECTOR_MAX, fmt_value

DISPLAYS = (1.0, 1.25)
Y_NAMES = {"circle": "predicted", "ring": "predicted", "diamond": "TEM"}


def radius_like(n_bulk, seed=3):
    """(x, y, marker, picks): a bulk of circles, rings and diamonds in the middle, and three lone points
    at known places, one per shape (`picks` {shape: index}), so a hover at each hits it alone."""
    rs = np.random.RandomState(seed)
    x = list(rs.uniform(40, 60, n_bulk))
    y = list(rs.uniform(40, 60, n_bulk))
    marker = [("circle", "ring", "diamond")[i % 3] for i in range(n_bulk)]
    picks = {}
    for shape, (px, py) in (("circle", (5.0, 23.1)), ("diamond", (95.0, 22.8)), ("ring", (5.0, 95.0))):
        picks[shape] = len(x)
        x.append(px)
        y.append(py)
        marker.append(shape)
    return np.array(x), np.array(y), marker, picks


class HoverNamesTest(unittest.TestCase):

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

    def setUp(self):
        set_plot_scale(1.0)
        set_auto_scale(True)

    def tearDown(self):
        set_plot_scale(1.0)
        set_auto_scale(True)
        self.root.tk.call("tk", "scaling", self.scaling)

    def chart(self, display, w=528, h=340):
        self.root.tk.call("tk", "scaling", display * 96.0 / 72.0)
        top = tk.Toplevel(self.root)
        top.withdraw()
        self.addCleanup(top.destroy)
        c = ScatterChart(top, width=w, height=h)
        c.pack()
        self.root.update()
        c.set_axis_labels("Wafer radius", "TEM")
        return c

    def hover(self, c, i):
        """The tip's text lines and box when the pointer is on point i (asserting it hits i)."""
        X, Y = c._tr.px(float(c._xs[i])), c._tr.py(float(c._ys[i]))
        c._on_motion(types.SimpleNamespace(x=X, y=Y))
        self.assertEqual(c._hover_payload, i)
        texts = [t for t in c.find_withtag("tip") if c.type(t) == "text"]
        self.assertEqual(len(texts), 1)
        return c.itemcget(texts[0], "text").split("\n"), c.bbox(texts[0]), (X, Y)

    def test_each_shape_names_its_value(self):
        for n_bulk in (60, POINTS_VECTOR_MAX + 500):
            for d in DISPLAYS:
                c = self.chart(d)
                x, y, marker, picks = radius_like(n_bulk)
                c.set_data(x, y, marker=marker, y_names=Y_NAMES,
                           marker_names={"circle": "predicted (held out)", "diamond": "TEM",
                                         "ring": "training die"})
                c.redraw()
                self.root.update()
                where = "%d points, display %.2f" % (len(x), d)
                self.assertEqual(c._pts.rastered, n_bulk > POINTS_VECTOR_MAX, where)
                for shape, i in sorted(picks.items()):
                    lines, box, (X, Y) = self.hover(c, i)
                    self.assertEqual(lines[0], "Wafer radius: %s" % fmt_value(x[i]), (where, shape))
                    self.assertEqual(lines[-1], "%s: %s" % (Y_NAMES[shape], fmt_value(y[i])), (where, shape))
                    # the tip stands clear of the hover ring (7 k) of the mark it names
                    k = c._k
                    ring = (X - 7 * k, Y - 7 * k, X + 7 * k, Y + 7 * k)
                    apart = box[2] <= ring[0] or box[0] >= ring[2] or box[3] <= ring[1] or box[1] >= ring[3]
                    self.assertTrue(apart, (where, shape, box, ring))
                self.assertEqual(c._tip_text(picks["circle"]).split("\n")[-1], "predicted: 23.1", where)
                self.assertEqual(c._tip_text(picks["diamond"]).split("\n")[-1], "TEM: 22.8", where)

    def test_without_names_the_axis_title_names_every_value(self):
        for n_bulk in (60, POINTS_VECTOR_MAX + 500):
            c = self.chart(1.0)
            x, y, marker, picks = radius_like(n_bulk)
            c.set_data(x, y, marker=marker)
            c.redraw()
            self.root.update()
            for shape, i in picks.items():
                lines, _, _ = self.hover(c, i)
                self.assertEqual(lines[-1], "TEM: %s" % fmt_value(y[i]), shape)
            # a shape left out of y_names keeps the axis title; a later set_data without them forgets them
            c.set_data(x, y, marker=marker, y_names={"circle": "predicted"})
            self.assertEqual(c._tip_text(picks["circle"]).split("\n")[-1], "predicted: 23.1")
            self.assertEqual(c._tip_text(picks["diamond"]).split("\n")[-1], "TEM: 22.8")
            c.set_data(x, y, marker=marker)
            self.assertEqual(c._tip_text(picks["circle"]).split("\n")[-1], "TEM: 23.1")

    def test_points_without_a_marker_are_circles(self):
        c = self.chart(1.0)
        c.set_data([1, 2, 3], [4, 5, 6], y_names={"circle": "predicted"})
        self.assertEqual(c._tip_text(1).split("\n")[-1], "predicted: 5")
        c.set_axis_labels("x", "")
        c.set_data([1, 2, 3], [4, 5, 6], marker="diamond", y_names={"circle": "predicted"})
        self.assertEqual(c._tip_text(1).split("\n")[-1], "y: 5")

    def test_an_unknown_shape_is_refused(self):
        c = self.chart(1.0)
        with self.assertRaises(ValueError):
            c.set_data([1, 2], [1, 2], y_names={"square": "predicted"})


if __name__ == "__main__":
    unittest.main()
