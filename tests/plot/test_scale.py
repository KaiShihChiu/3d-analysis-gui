"""The widgets at the owner's scale (decision D-8): 600 structures per die, 50 dies. Labels must never
overlap, more must appear when zooming in, hover must name any point."""
import re
import tkinter as tk
import types
import unittest

import numpy as np

from semlab.plot import DieMap, LineChart, LineSeries, ScatterChart, WaferMap
from semlab.plot.core import density_shade
from semlab.plot.diemap import thin_labels, typical_spacing
from semlab.plot.gallery import (scale_grid_layout, scale_line_layout, scale_profiles,
                                 scale_wafer_dies)


def ev(**kw):
    base = {"x": 0, "y": 0, "delta": 0, "num": None}
    base.update(kw)
    return types.SimpleNamespace(**base)


def overlaps(boxes, gap=0.0):
    out = []
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            a, b = boxes[i][1], boxes[j][1]
            if a[0] < b[2] - gap and b[0] < a[2] - gap and a[1] < b[3] - gap and b[1] < a[3] - gap:
                out.append((boxes[i][0], boxes[j][0]))
    return out


def text_boxes(c, pattern):
    rx = re.compile(pattern)
    out = []
    for i in c.find_all():
        if c.type(i) == "text":
            t = c.itemcget(i, "text")
            if rx.fullmatch(t):
                out.append((t, c.bbox(i)))
    return out


class ThinLabelsTest(unittest.TestCase):
    def test_first_last_round_stride_no_overlap(self):
        pos = np.arange(600) * 1.0          # 600 labels one pixel apart
        keep = thin_labels(pos, 30.0, gap=4.0)
        self.assertEqual(keep[0], 0)
        self.assertEqual(keep[-1], 599)
        self.assertTrue(all(i % 50 == 0 for i in keep[:-1]), keep)
        gaps = np.diff([pos[i] for i in keep])
        self.assertTrue(np.all(gaps >= 34.0), gaps)

    def test_zoom_shows_more_and_keeps_the_shown(self):
        pos = np.arange(80) * 1.0
        far = thin_labels(pos, 24.0)
        near = thin_labels(pos * 10, 24.0)
        self.assertGreater(len(near), len(far))
        self.assertTrue(set(far[:-1]) <= set(near))

    def test_small_and_sizes(self):
        self.assertEqual(thin_labels([], 10), [])
        self.assertEqual(thin_labels([5.0], 10), [0])
        self.assertEqual(thin_labels([0, 100, 200], [20, 20, 20]), [0, 1, 2])
        self.assertEqual(thin_labels([0.0, 0.0, 0.0], 10), [0])   # all on one spot

    def test_typical_spacing(self):
        x, y, r, c, _ = scale_grid_layout()
        idx = np.arange(600)
        from semlab.plot.diemap import group_series
        rows, cols = group_series(r, x, y), group_series(c, y, x)
        # 580 row gaps of 0.3 and 570 column gaps of 0.5, with jitter: the median sits at the row gap
        self.assertAlmostEqual(typical_spacing(x, y, rows, cols, idx), 0.3, delta=0.02)
        x, y, r, c, _ = scale_line_layout()
        rows, cols = group_series(r, x, y), group_series(c, y, x)
        self.assertAlmostEqual(typical_spacing(x, y, rows, cols, idx), 0.015, places=4)
        self.assertGreater(typical_spacing(np.array([0.0, 1.0]), np.array([0.0, 1.0]), {}, {}, np.arange(2)), 0)


class DensityTest(unittest.TestCase):
    def test_dense_points_darker_isolated_lighter(self):
        rs = np.random.RandomState(0)
        px = np.concatenate([rs.normal(100, 2, 2000), [400.0]])
        py = np.concatenate([rs.normal(100, 2, 2000), [400.0]])
        rgb = np.tile(np.array([[0, 114, 178]], np.uint8), (2001, 1))
        out, order = density_shade(px, py, rgb, 500, 500)
        lum = out.astype(float) @ np.array([0.299, 0.587, 0.114])
        self.assertLess(lum[:2000].min(), lum[2000])        # the cluster is darker than the lone point
        self.assertGreater(lum[2000], float(np.array([0, 114, 178]) @ np.array([0.299, 0.587, 0.114])))
        self.assertEqual(order[-1] < 2000, True)            # the densest drawn last
        same, none = density_shade(np.array([1.0, 300.0]), np.array([1.0, 300.0]), rgb[:2], 500, 500)
        self.assertIsNone(none)
        self.assertTrue(np.array_equal(same, rgb[:2]))


class _Recorder:
    is_canvas = False
    scale = 1
    k = 1.0
    grid_px = ((), ())

    def __init__(self):
        self.images = []

    def raster(self, x0, y0, w, h, fn):
        self.images.append(np.asarray(fn(1)))

    def ovals(self, *a, **k):
        raise AssertionError("expected a raster")


class ShadeOnlyGroupsTest(unittest.TestCase):
    def test_value_colours_stay_exact(self):
        # a colour that encodes a value (wafer and die maps, explicit colours) must match its colour
        # bar: shading it by density would turn yellow into olive (seen in the W2b PNGs)
        from semlab.plot.core import PointLayer, Transform
        rs = np.random.RandomState(2)
        n = 5000
        lay = PointLayer()
        lay.set(rs.normal(0.5, 0.01, n), rs.normal(0.5, 0.01, n), np.tile([[253, 231, 37]], (n, 1)), np.arange(n))
        tr = Transform((0, 0, 400, 300), (0, 1, 0, 1))
        plain, shaded = _Recorder(), _Recorder()
        lay.draw(plain, tr)
        lay.draw(shaded, tr, shade=True)
        self.assertEqual(tuple(plain.images[0][150, 200]), (253, 231, 37))
        self.assertLess(int(shaded.images[0][150, 200].sum()), 253 + 231 + 37)

    def test_widgets_choose(self):
        root = tk.Tk()
        root.withdraw()
        try:
            s = ScatterChart(root, width=400, height=300)
            s.set_data([1, 2], [1, 2], color=["#ff0000", "#00ff00"])
            self.assertTrue(s._explicit_colors)
            s.set_data([1, 2], [1, 2], groups=["a", "b"])
            self.assertFalse(s._explicit_colors)
        finally:
            root.destroy()


class ScaleWidgetsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = tk.Tk()
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.root.update_idletasks()
        cls.root.destroy()

    def make(self, cls, w=700, h=480):
        c = cls(self.root, width=w, height=h)
        c.pack()
        self.root.update()
        self.addCleanup(c.destroy)
        return c

    def check_no_overlap(self, c):
        for pattern in (r"Row \d+", r"Col \d+", r"T\d+"):
            boxes = text_boxes(c, pattern)
            self.assertFalse(overlaps(boxes), (pattern, overlaps(boxes)[:3]))
        return {p: len(text_boxes(c, p)) for p in (r"Row \d+", r"Col \d+", r"T\d+")}

    def test_diemap_grid_600(self):
        c = self.make(DieMap)
        x, y, r, col, v = scale_grid_layout()
        c.set_points(x, y, row=r, col=col, values=v)
        sel = np.nonzero((r == 7) & (col >= 3) & (col <= 26))[0]
        c.set_alignment(x[sel], y[sel], ["T%d" % (k + 1) for k in range(24)])
        n = self.check_no_overlap(c)
        t = [s for s, _ in text_boxes(c, r"T\d+")]
        self.assertIn("T1", t)
        self.assertIn("T24", t)
        self.assertIn("Row 0", [s for s, _ in text_boxes(c, r"Row \d+")])
        self.assertIn("Row 19", [s for s, _ in text_boxes(c, r"Row \d+")])
        self.assertIn("Col 29", [s for s, _ in text_boxes(c, r"Col \d+")])
        self.assertGreater(n[r"Col \d+"], 2)
        for i in (0, 123, 599):     # hover names any point
            tr = c._tr
            self.assertEqual(c._hit(tr.px(x[i]), tr.py(y[i])), i)
            self.assertIn("Point %d" % i, c._tip_text(i))
        self.assertIn("T1", c._tip_text(int(sel[0])))

    def test_diemap_line_600_zoom_shows_more(self):
        c = self.make(DieMap)
        x, y, r, col, v = scale_line_layout()
        c.set_points(x, y, row=r, col=col, values=v)
        sel = np.arange(200, 280)
        c.set_alignment(x[sel], y[sel], ["T%d" % (k + 1) for k in range(80)])
        before = self.check_no_overlap(c)
        self.assertIn("Col 599", [s for s, _ in text_boxes(c, r"Col \d+")])
        tr = c._tr
        cx, cy = tr.px(x[240]), tr.py(y[240])
        for _ in range(10):
            c._on_wheel(ev(x=cx, y=cy, delta=120))
            c.redraw()
        after = self.check_no_overlap(c)
        self.assertGreater(after[r"T\d+"], before[r"T\d+"])
        arrows = [i for i in c.find_all() if c.type(i) == "line" and c.itemcget(i, "arrow") == "last"]
        self.assertEqual(len(arrows), 1)
        tr = c._tr
        got = c._hit(tr.px(x[240]), tr.py(y[240]))
        self.assertEqual(got, 240)
        self.assertIn("T41", c._tip_text(240))

    def test_line_600_positions(self):
        c = self.make(LineChart)
        prof = scale_profiles()
        series = [LineSeries("die %d" % d, prof[d]) for d in range(50)]
        mean = np.nanmean(prof, axis=0)
        series.append(LineSeries("die 7", prof[7], emphasis=True))
        series.append(LineSeries("TEM", 20 + mean[200:280], x=np.arange(200.0, 280.0), emphasis=True,
                                 axis="right", dashed=True))
        c.set_series(series, categories=["P%d" % i for i in range(600)], band=(mean - 0.2, mean + 0.2))
        ticks = text_boxes(c, r"P\d+")
        self.assertFalse(overlaps(ticks))
        names = [s for s, _ in ticks]
        self.assertEqual(names[0], "P0")
        self.assertIn("P599", names)
        self.assertGreaterEqual(len(names), 4)
        tr2 = c._right_tr(c._tr)
        s = c._series[-1]
        got = c._hit(c._tr.px(s["x"][10]), tr2.py(s["y"][10]))
        self.assertEqual(got, ("TEM", 10))
        self.assertIn("P210", c._tip_text(got))

    def test_parity_30000_50_groups(self):
        c = self.make(ScatterChart)
        rs = np.random.RandomState(1)
        die = np.repeat(np.arange(50), 600)
        tem = 20 + rs.randn(30000) * 3
        c.set_data(tem, tem + rs.randn(30000), groups=["die %02d" % d for d in die], identity=True,
                   annotation="R2 0.93   n 30,000")
        t = [c.itemcget(i, "text") for i in c.find_all() if c.type(i) == "text"]
        self.assertIn("+38 more", t)
        self.assertIn("R2 0.93   n 30,000", t)
        self.assertTrue(c._pts.rastered)
        tr = c._tr
        self.assertIsNotNone(c._hit(tr.px(20.0), tr.py(20.0)))

    def test_two_wafer_maps_300(self):
        xi, yi = scale_wafer_dies()
        self.assertEqual(len(xi), 25)
        for off in (0.0, 0.3):
            c = self.make(WaferMap, 300, 300)
            c.set_title("LOT01 / W01")
            c.set_dies(xi, yi, xi * 0.1 + off, vmin=-0.5, vmax=0.7, unit="nm")
            boxes = [(c.itemcget(i, "text"), c.bbox(i)) for i in c.find_all() if c.type(i) == "text"]
            self.assertFalse(overlaps(boxes, gap=1.0), overlaps(boxes, gap=1.0)[:3])
            for name, (x0, y0, x1, y1) in boxes:
                self.assertTrue(x0 >= -1 and y0 >= -1 and x1 <= 301 and y1 <= 301, (name, x0, y0, x1, y1))


if __name__ == "__main__":
    unittest.main()
