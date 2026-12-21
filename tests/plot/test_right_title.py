"""W14-plot-right-title (E-651): a title for the right axis of a LineChart, drawn rotated beside the right
tick labels (canvas and render_image), its room counted so the legend stays right of it; and a line in
the export is never lighter than the canvas's."""
import tkinter as tk
import unittest

import numpy as np

from semlab.plot import LineChart, LineSeries
from semlab.plot.core import BG, _PilPainter
from semlab.plot.palette import blend

TITLE = "Read-on curve (detrended)"
RED = "#cc0000"
# the plot rectangle of `chart()` below at 1200 x 400, measured on the code before the right title existed
RECT_BEFORE = (59.2, 13.2, 925.2, 350.4)


def count(img, hex_color, box):
    a = np.asarray(img.convert("RGB"))
    x0, y0, x1, y1 = [int(v) for v in box]
    c = tuple(int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    return int(np.all(a[max(0, y0):y1, max(0, x0):x1] == c, axis=2).sum())


class RightTitleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = tk.Tk()
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.root.update_idletasks()
        cls.root.destroy()

    def chart(self, labels=("x (um)", "Signal"), right=True, w=1200, h=400, **kw):
        top = tk.Toplevel(self.root)
        top.withdraw()
        self.addCleanup(top.destroy)
        c = LineChart(top, width=w, height=h)
        c.pack()
        top.update_idletasks()
        xs = np.arange(200.0)
        raw = np.sin(xs / 9) * 30 + 100 + np.random.RandomState(1).normal(0, 3, 200)
        series = [LineSeries("raw", raw, x=xs, color="#1f3a5f", width=1.5)]
        if right:
            series += [LineSeries("read_on", np.sin(xs / 9) * 5, x=xs, color="#6e6e6e", width=0.75, axis="right"),
                       LineSeries("curve the peaks are read on", np.full(200, np.nan), x=xs, color="#6e6e6e",
                                  width=0.75, emphasis=True, axis="right")]
        c.set_series(series)
        c.set_axis_labels(*labels, **kw)
        self.assertEqual(c._size(), (w, h))
        return c

    def items(self, c, text):
        return [i for i in c.find_all() if c.type(i) == "text" and c.itemcget(i, "text") == text]

    def test_no_title_moves_nothing(self):
        c = self.chart()
        self.assertEqual(tuple(round(v, 3) for v in c._tr.rect), tuple(round(v, 3) for v in RECT_BEFORE))
        self.assertEqual(self.chart(y_right="")._tr.rect, c._tr.rect)
        self.assertEqual(self.chart(y_right=None)._tr.rect, c._tr.rect)
        self.assertEqual(self.chart(y_right_color=RED)._tr.rect, c._tr.rect)     # a colour alone is no title
        # a title with no series on the right axis has nothing to stand beside: no room either
        left_only = self.chart(right=False)
        self.assertEqual(self.chart(right=False, y_right=TITLE)._tr.rect, left_only._tr.rect)
        self.assertEqual(self.items(self.chart(right=False, y_right=TITLE), TITLE), [])

    def test_old_calls_still_work(self):
        c = self.chart(labels=("x", "y"))
        c.set_axis_labels("a")
        c.set_axis_labels(x="a", y="b")
        c.set_axis_labels("a", "b", TITLE)
        self.assertEqual(len(self.items(c, TITLE)), 1)
        c.set_axis_labels("a", "b")                       # the title goes with the call that omits it
        self.assertEqual(self.items(c, TITLE), [])

    def test_room_is_counted_and_the_legend_stays_outside(self):
        for w in (1200, 700):
            plain, titled = self.chart(w=w), self.chart(w=w, y_right=TITLE)
            a, b = plain._tr.rect, titled._tr.rect
            self.assertEqual((a[0], a[1], a[3]), (b[0], b[1], b[3]))
            self.assertGreater(a[2] - b[2], 8)                          # the room came from the plot's right
            (t,) = self.items(titled, TITLE)
            tb = titled.bbox(t)
            ticks = [titled.bbox(i) for i in titled.find_all() if titled.type(i) == "text"
                     and titled.itemcget(i, "text") in ("-4", "-2", "0", "2", "4")
                     and titled.bbox(i)[0] > b[2]]
            self.assertTrue(ticks)
            self.assertGreaterEqual(tb[0], max(x[2] for x in ticks) - 1)   # no overlap with the right ticks
            self.assertGreaterEqual(tb[1], b[1] - 1)                      # whole inside the plot's height
            self.assertLessEqual(tb[3], b[3] + 1)
            right_of = [titled.bbox(i) for i in titled.find_all()
                        if "kind:legend" in titled.gettags(i) and titled.bbox(i)]
            beside = [box for box in right_of if box[0] > b[2]]          # the legend right of the plot
            if w == 1200:
                self.assertTrue(beside)
            for box in beside:
                self.assertGreaterEqual(box[0], tb[2] - 1, "legend inside the title")
            self.assertLessEqual(tb[2], w)

    def test_colour_default_and_given_on_the_canvas(self):
        c = self.chart(y_right=TITLE)
        (t,) = self.items(c, TITLE)
        tick = next(i for i in c.find_all() if c.type(i) == "text" and c.itemcget(i, "text") == "2")
        self.assertEqual(c.itemcget(t, "fill"), c.itemcget(tick, "fill"))
        self.assertEqual(c.itemcget(t, "angle"), "90.0")
        c.set_axis_labels("x (um)", "Signal", TITLE, y_right_color=RED)
        (t,) = self.items(c, TITLE)
        self.assertEqual(c.itemcget(t, "fill"), RED)

    def test_export_draws_the_title_in_the_colour_beside_the_ticks(self):
        c = self.chart(y_right=TITLE, y_right_color=RED)
        plain = self.chart(y_right_color=RED)
        k = c._k
        x1 = c._tr.x1
        strip = (2 * (x1 + 6 * k), 2 * c._tr.y0, 2 * (x1 + 6 * k + 140 * k), 2 * c._tr.y1)
        self.assertGreater(count(c.render_image(2), RED, strip), 150)
        self.assertEqual(count(plain.render_image(2), RED, (0, 0, 2400, 800)), 0)
        # the PNG's own fit lays it out as the screen does: the plot rectangle's right edge agrees
        dflt = self.chart(y_right=TITLE).render_image(2)
        self.assertEqual(count(dflt, RED, (0, 0, 2400, 800)), 0)
        self.assertEqual(dflt.size, (2400, 800))

    def test_title_is_cut_by_words_or_left_out(self):
        c = self.chart(w=1200, h=240, y_right="A very long title of the right axis that cannot fit")
        shown = [c.itemcget(i, "text") for i in c.find_all() if c.type(i) == "text"
                 and "title" in c.itemcget(i, "text").lower() and "axis" in c.itemcget(i, "text")]
        for t in shown:
            self.assertTrue(t.endswith("...") or t.endswith("axis"), t)
            self.assertNotIn("(", t)


class PlainLineTest(unittest.TestCase):
    """`LineSeries(plain=True)`: a context line in exactly its colour and width; off by default."""
    GREY = "#7a5e6e"          # a colour nothing else on the chart (tick labels, axes) has

    @classmethod
    def setUpClass(cls):
        cls.root = tk.Tk()
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.root.update_idletasks()
        cls.root.destroy()

    def chart(self, **kw):
        top = tk.Toplevel(self.root)
        top.withdraw()
        self.addCleanup(top.destroy)
        c = LineChart(top, width=1200, height=400)
        c.pack()
        top.update_idletasks()
        xs = np.arange(120.0)
        c.set_series([LineSeries("raw", np.sin(xs / 9) * 30 + 100, x=xs, color="#1f3a5f", width=1.5),
                      LineSeries("read_on", np.sin(xs / 9) * 5, x=xs, color=self.GREY, width=1.0,
                                 axis="right", **kw)])
        self.assertEqual(c._size(), (1200, 400))
        return c

    def test_default_is_unchanged_and_plain_is_the_series_colour(self):
        off, on = self.chart(), self.chart(plain=True)
        self.assertEqual(off._series[1]["draw_color"], blend(self.GREY, BG, 0.55))        # the pale blend, as before
        self.assertEqual(on._series[1]["draw_color"], self.GREY)
        self.assertEqual(self.chart(plain=False)._tr.rect, off._tr.rect)
        self.assertEqual(on._tr.rect, off._tr.rect)                        # nothing moves
        self.assertEqual(count(off.render_image(2), self.GREY, (0, 0, 2400, 800)), 0)
        n = count(on.render_image(2), self.GREY, (0, 0, 2400, 800))
        self.assertGreater(n, 400)                                         # the line's own pixels
        # the canvas draws it in that colour at that width too
        fills = [on.itemcget(i, "fill") for i in on.find_all() if on.type(i) == "line"]
        self.assertIn(self.GREY, fills)
        self.assertNotIn(self.GREY, [off.itemcget(i, "fill") for i in off.find_all() if off.type(i) == "line"])

    def test_plain_line_is_not_thinned_in_a_crowd_and_is_not_listed(self):
        c = self.chart(plain=True)
        c.set_series(c._series and [LineSeries("n%d" % i, np.random.RandomState(i).normal(size=200),
                                               color="#336699") for i in range(15)]
                     + [LineSeries("read_on", np.sin(np.arange(200.0) / 9), color=self.GREY, width=1.0,
                                   plain=True)])
        self.assertEqual([e[0] for e in c._legend_entries()], [])
        self.assertEqual(c._series[-1]["draw_color"], self.GREY)


class ExportLineWidthTest(unittest.TestCase):
    """E-651 part 2: the export's line is never lighter than the canvas's (Tk: int(w k + 0.5), >= 1 px)."""

    def thickness(self, width, k, s):
        p = _PilPainter(60, 20, s, k=k)
        p.line([5, 10, 55, 10], "#000000", width)
        a = np.asarray(p.img.convert("L"))
        return int((a[:, 30] < 128).sum())

    def test_never_lighter_than_tk(self):
        for k in (1.0, 1.1, 1.25, 1.5, 2.0):
            for width in (0.5, 0.75, 1.0, 1.3, 1.5, 2.2, 3.0):
                tk_px = max(1, int(width * k + 0.5))
                for s in (1, 2, 3):
                    self.assertGreaterEqual(self.thickness(width, k, s), tk_px * s, (width, k, s))

    def test_widths_under_one_are_scaled_not_rounded_down(self):
        self.assertEqual(self.thickness(0.75, 1.0, 2), 2)       # 0.75 x 2 = 1.5 px of the PNG
        self.assertGreater(self.thickness(0.75, 1.0, 4), self.thickness(0.75, 1.0, 2))
        self.assertGreaterEqual(self.thickness(1.5, 1.1, 2), 4)  # was 3 of 6 below Tk's 2 px


if __name__ == "__main__":
    unittest.main()
