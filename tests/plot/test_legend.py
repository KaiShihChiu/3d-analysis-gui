"""The line chart's legend (builder-ui request E-84): a dashed series gets a dashed swatch, and the
series marked `keep_in_legend` stay listed when the legend is cut to "+N more" (the TEM lines)."""
import os
import shutil
import tempfile
import tkinter as tk
import unittest

import numpy as np
from PIL import Image

from semlab.plot import LineChart, LineSeries, set_auto_scale, set_plot_scale


def series(n_dies=10, keep=True):
    rs = np.random.RandomState(3)
    out = [LineSeries("die %d" % d, 40 + rs.normal(0, 0.3, 12)) for d in range(30)]
    out += [LineSeries("die %02d (selected)" % d, 40 + rs.normal(0, 0.3, 12), emphasis=True) for d in range(n_dies)]
    out.append(LineSeries("mean of the dies shown", np.full(12, 40.0), emphasis=True, width=2.5))
    tem = 30 + 2 * np.sin(np.arange(12) / 2.0)
    out.append(LineSeries("TEM (right axis)", tem, color="#009E73", emphasis=True, width=2.2, axis="right",
                          keep_in_legend=keep))
    out.append(LineSeries("TEM of this die", tem + 0.7, color="#0072B2", emphasis=True, width=1.6, dashed=True,
                          axis="right", keep_in_legend=keep))
    return out


class LegendTest(unittest.TestCase):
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

    def chart(self, w, h, ser):
        # a withdrawn window keeps the size of its first content: one fresh withdrawn Toplevel each
        top = tk.Toplevel(self.root)
        top.withdraw()
        self.addCleanup(top.destroy)
        c = LineChart(top, width=w, height=h)
        c.pack()
        c.set_title("GLR_FSW_L0 across structures, Row 0")
        c.set_axis_labels("Position", "GLR_FSW_L0")
        c.set_series(ser, categories=["P%d" % i for i in range(12)])
        self.root.update()
        c.redraw()
        self.assertEqual(c._size(), (w, h))
        return c

    def legend_texts(self, c):
        x1 = c._tr.x1
        return [c.itemcget(i, "text") for i in c.find_all()
                if c.type(i) == "text" and c.coords(i)[0] > x1 + 20 * c._k
                and c.itemcget(i, "state") != "hidden"]

    def swatches(self, c):
        """Legend swatches: short horizontal lines right of the plot and the right axis, by their text."""
        out = {}
        texts = [(c.coords(i)[1], c.itemcget(i, "text")) for i in c.find_all()
                 if c.type(i) == "text" and c.itemcget(i, "text") in {s.name for s in series()}]
        for i in c.find_all():
            if c.type(i) != "line":
                continue
            xy = c.coords(i)
            if len(xy) != 4 or xy[1] != xy[3] or xy[0] <= c._tr.x1 + 20 * c._k:
                continue
            if not (12 * c._k <= xy[2] - xy[0] <= 20 * c._k):
                continue
            near = [t for y, t in texts if abs(y - xy[1]) < 2]
            if near:
                out[near[0]] = (i, xy)
        return out

    def test_dashed_series_gets_a_dashed_swatch(self):
        set_auto_scale(False)
        for u in (1.0, 2.0):
            set_plot_scale(u)
            c = self.chart(int(720 * u), int(480 * u), series(n_dies=2))
            sw = self.swatches(c)
            self.assertIn("TEM of this die", sw, "user %.1f: %s" % (u, sorted(sw)))
            self.assertIn("TEM (right axis)", sw)
            self.assertTrue(c.itemcget(sw["TEM of this die"][0], "dash"), "user %.1f" % u)
            self.assertFalse(c.itemcget(sw["TEM (right axis)"][0], "dash"))
            self.assertFalse(c.itemcget(sw["mean of the dies shown"][0], "dash"))

    def test_export_draws_the_dashed_swatch(self):
        # rule R-32: the Pillow painter's swatch where the canvas has it, with gaps
        set_auto_scale(False)
        c = self.chart(720, 480, series(n_dies=2))
        sw = self.swatches(c)
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "legend.png")
        c.export_png(path, scale=1)
        a = np.asarray(Image.open(path).convert("L"), dtype=float)

        def runs(name):
            x0, y, x1, _ = sw[name][1]
            row = a[int(round(y)), int(x0):int(x1) + 1] < 200
            self.assertGreater(row.sum(), 4, name)
            return int(np.sum(np.diff(row.astype(int)) == 1) + (1 if row[0] else 0))
        self.assertGreaterEqual(runs("TEM of this die"), 2)     # dashes: separate runs of ink
        self.assertEqual(runs("TEM (right axis)"), 1)           # solid: one run

    def test_kept_series_stay_when_the_legend_is_cut(self):
        set_auto_scale(False)
        set_plot_scale(1.0)
        c = self.chart(520, 300, series(n_dies=10))
        texts = self.legend_texts(c)
        more = [t for t in texts if t.startswith("+")]
        self.assertTrue(more, "the legend must be cut here: %s" % texts)
        self.assertIn("TEM (right axis)", texts)
        self.assertIn("TEM of this die", texts)
        # the order of the series is kept: the TEM lines come last, after the dies shown
        names = [t for t in texts if not t.startswith("+")]
        self.assertEqual(names[-2:], ["TEM (right axis)", "TEM of this die"])
        n_more = int(more[0][1:].split()[0])
        self.assertEqual(len(names) + n_more, 13)

    def test_without_keep_the_first_entries_stay(self):
        set_auto_scale(False)
        c = self.chart(520, 300, series(n_dies=10, keep=False))
        texts = self.legend_texts(c)
        self.assertTrue([t for t in texts if t.startswith("+")])
        self.assertNotIn("TEM of this die", texts)
        self.assertIn("die 00 (selected)", texts)

    def test_kept_at_the_largest_factor(self):
        set_plot_scale(3.0)
        c = self.chart(1280, 640, series(n_dies=10))
        texts = self.legend_texts(c)
        if texts:     # the legend may not be shown at all where it has no room
            self.assertIn("TEM of this die", texts)
            self.assertIn("TEM (right axis)", texts)


if __name__ == "__main__":
    unittest.main()
