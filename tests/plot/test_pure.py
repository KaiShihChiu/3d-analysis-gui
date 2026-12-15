"""The pure parts of semlab.plot: ticks, palettes, layout arithmetic, box statistics, nearest-point
lookup and rasterising. No window is opened here."""
import unittest

import numpy as np

from semlab.plot import palette, ticks
from semlab.plot.box import box_stats
from semlab.plot.core import PointLayer, Transform, fit_equal_aspect, pad_range, rasterize_points
from semlab.plot.diemap import boxes_overlap, group_series, label_sides
from semlab.plot.line import finite_runs
from semlab.plot.scatter import group_codes, least_squares
from semlab.plot.wafermap import int_ticks, scale_limits


class NiceTicksTest(unittest.TestCase):
    def test_unit_range(self):
        self.assertEqual(ticks.nice_ticks(0, 1), [0.0, 0.2, 0.4, 0.6, 0.8, 1.0])

    def test_values_are_inside_and_evenly_spaced(self):
        for lo, hi, n in [(-3.2, 17.9, 6), (0.001, 0.0043, 5), (1e6, 5.5e6, 4), (-50, -2, 7), (21.5, 38.9, 3)]:
            t = ticks.nice_ticks(lo, hi, n)
            self.assertGreaterEqual(len(t), 2, (lo, hi, n, t))
            self.assertTrue(all(lo - 1e-9 <= v <= hi + 1e-9 for v in t), (lo, hi, t))
            d = np.diff(t)
            self.assertTrue(np.allclose(d, d[0], rtol=1e-6), t)
            self.assertLessEqual(abs(len(t) - n), max(2, n // 2), (lo, hi, n, t))

    def test_narrow_axis_still_gets_two_ticks(self):
        # a 270 px x axis asks for 3 ticks; one tick at 30 alone was the bug seen in the PNG
        self.assertEqual(ticks.nice_ticks(21.5, 38.9, 3), [25.0, 30.0, 35.0])
        # 2 ticks (step 1) and 4 ticks (step 0.5) are equally far from 3: the finer one wins
        self.assertEqual(ticks.nice_ticks(-0.7, 1.1, 3), [-0.5, 0.0, 0.5, 1.0])

    def test_swapped_equal_and_bad(self):
        self.assertEqual(ticks.nice_ticks(1, 0), ticks.nice_ticks(0, 1))
        self.assertEqual(ticks.nice_ticks(2.5, 2.5), [2.5])
        self.assertEqual(ticks.nice_ticks(float("nan"), 1), [])
        self.assertEqual(ticks.nice_ticks(0, float("inf")), [])

    def test_no_float_noise(self):
        self.assertIn(0.3, ticks.nice_ticks(0, 1, 10))
        for v in ticks.nice_ticks(0, 1, 10):
            self.assertEqual(v, round(v, 6))


class FormatTickTest(unittest.TestCase):
    def test_decimals_follow_step(self):
        self.assertEqual(ticks.format_tick(0.5, 0.25), "0.50")
        self.assertEqual(ticks.format_tick(2, 1), "2")
        self.assertEqual(ticks.format_tick(0.2, 0.2), "0.2")
        self.assertEqual(ticks.format_tick(40, 10), "40")

    def test_never_minus_zero(self):
        self.assertEqual(ticks.format_tick(-1e-17, 0.1), "0.0")
        self.assertEqual(ticks.format_tick(-0.0, 1), "0")

    def test_scientific_for_extremes(self):
        self.assertEqual(ticks.format_tick(1.5e7, 5e6), "1.5e7")
        self.assertEqual(ticks.format_tick(0.00012, 0.00005), "1.2e-4")
        self.assertEqual(ticks.format_tick(float("nan"), 1), "")


class PaletteTest(unittest.TestCase):
    def test_categorical_distinct_and_safe_first_eight(self):
        c8 = palette.categorical(8)
        self.assertEqual(c8[0].lower(), "#0072b2")  # Okabe-Ito
        for n in (1, 8, 12, 40):
            cols = palette.categorical(n)
            self.assertEqual(len(cols), n)
            self.assertEqual(len(set(c.lower() for c in cols)), n)
            for c in cols:
                self.assertRegex(c, r"^#[0-9a-fA-F]{6}$")
        self.assertEqual(palette.categorical(0), [])

    def test_sequential_ends_and_missing(self):
        cols = palette.sequential([0.0, 1.0, float("nan")])
        self.assertEqual(cols[0], "#440154")
        self.assertEqual(cols[1], "#fde725")
        self.assertEqual(cols[2], palette.MISSING_COLOR)
        self.assertEqual(palette.sequential([]), [])

    def test_sequential_limits_clip(self):
        self.assertEqual(palette.sequential([-5, 50], vmin=0, vmax=10), ["#440154", "#fde725"])

    def test_sequential_rgb_shape(self):
        a = palette.sequential_rgb(np.linspace(0, 1, 7))
        self.assertEqual(a.shape, (7, 3))
        self.assertEqual(a.dtype, np.uint8)
        # viridis gets lighter overall from start to end
        lum = a.astype(float) @ np.array([0.299, 0.587, 0.114])
        self.assertTrue(np.all(np.diff(lum) > 0))

    def test_diverging_symmetric(self):
        cols = palette.diverging([-2.0, 0.0, 2.0])
        self.assertEqual(cols[1], "#f7f7f7")
        lo, hi = palette.hex_to_rgb(cols[0]), palette.hex_to_rgb(cols[2])
        self.assertGreater(lo[2], lo[0])   # blue below the centre
        self.assertGreater(hi[0], hi[2])   # red above
        self.assertEqual(palette.diverging([1.0], center=1.0)[0], "#f7f7f7")

    def test_colors_to_rgb(self):
        a = palette.colors_to_rgb(["#ff0000", "#00ff00", "#ff0000", "not-a-colour"])
        self.assertEqual(a.tolist()[:3], [[255, 0, 0], [0, 255, 0], [255, 0, 0]])
        self.assertEqual(tuple(a[3]), palette.hex_to_rgb(palette.MISSING_COLOR))


class LayoutArithmeticTest(unittest.TestCase):
    def test_transform_round_trip(self):
        for y_down in (False, True):
            tr = Transform((50, 20, 450, 320), (-1, 3, 10, 20), y_down)
            for x, y in [(-1, 10), (3, 20), (0.5, 12.5)]:
                self.assertAlmostEqual(tr.dx(tr.px(x)), x)
                self.assertAlmostEqual(tr.dy(tr.py(y)), y)
        tr = Transform((50, 20, 450, 320), (0, 1, 0, 1))
        self.assertEqual((tr.px(0), tr.py(0)), (50, 320))   # y up: data origin bottom-left
        tr = Transform((50, 20, 450, 320), (0, 1, 0, 1), y_down=True)
        self.assertEqual(tr.py(0), 20)

    def test_equal_aspect(self):
        v = fit_equal_aspect((0, 10, 0, 10), (0, 0, 400, 200))
        self.assertAlmostEqual((v[1] - v[0]) / 400, (v[3] - v[2]) / 200)
        self.assertAlmostEqual((v[0] + v[1]) / 2, 5)
        self.assertLessEqual(v[0], 0)

    def test_pad_range(self):
        self.assertEqual(pad_range(0, 10), (-0.5, 10.5))
        lo, hi = pad_range(5, 5)
        self.assertLess(lo, 5)
        self.assertGreater(hi, 5)

    def test_int_ticks(self):
        t = int_ticks(-5.7, 5.7, 400, 44)
        vals = [v for v, _ in t]
        self.assertTrue(all(float(v).is_integer() for v in vals))
        self.assertIn(0.0, vals)
        self.assertGreaterEqual(len(vals), 3)

    def test_scale_limits(self):
        self.assertEqual(scale_limits([1, 2, 3]), (1.0, 3.0))
        self.assertEqual(scale_limits([-1, 3], diverging_scale=True), (-3.0, 3.0))
        self.assertEqual(scale_limits([float("nan")]), (None, None))
        self.assertEqual(scale_limits([1, 2], vmin=0, vmax=5), (0.0, 5.0))

    def test_label_sides(self):
        nl, na = label_sides(100, 0)            # a row running right
        self.assertLess(nl[1], 0)               # labels above
        self.assertGreater(na[1], 0)            # arrow below
        nl2, _ = label_sides(-100, 0)           # the same row reversed: labels still above
        self.assertLess(nl2[1], 0)
        nl3, na3 = label_sides(0, -100)         # a column running up
        self.assertGreater(nl3[0], 0)           # labels on the right
        self.assertLess(na3[0], 0)

    def test_boxes_overlap(self):
        self.assertTrue(boxes_overlap((0, 0, 10, 10), (5, 5, 15, 15)))
        self.assertFalse(boxes_overlap((0, 0, 10, 10), (20, 0, 30, 10)))


class StatsTest(unittest.TestCase):
    def test_box_stats_known(self):
        s = box_stats([1, 2, 3, 4, 5, 6, 7, 8, 9, 100, float("nan")])
        self.assertEqual(s["n"], 10)
        self.assertAlmostEqual(s["median"], 5.5)
        self.assertAlmostEqual(s["q1"], 3.25)
        self.assertAlmostEqual(s["q3"], 7.75)
        self.assertEqual(s["lo"], 1.0)
        self.assertEqual(s["hi"], 9.0)              # 100 lies past q3 + 1.5 IQR = 14.5
        self.assertEqual(s["outliers"].tolist(), [100.0])

    def test_box_stats_empty_and_single(self):
        self.assertIsNone(box_stats([]))
        self.assertIsNone(box_stats([float("nan")]))
        s = box_stats([4.0])
        self.assertEqual((s["q1"], s["median"], s["q3"], s["lo"], s["hi"]), (4.0, 4.0, 4.0, 4.0, 4.0))

    def test_least_squares(self):
        b, a, r2 = least_squares([0, 1, 2, 3], [1, 3, 5, 7])
        self.assertAlmostEqual(b, 2.0)
        self.assertAlmostEqual(a, 1.0)
        self.assertAlmostEqual(r2, 1.0)
        self.assertIsNone(least_squares([1, 1], [2, 3]))
        self.assertIsNone(least_squares([1], [2]))

    def test_group_codes_natural_order(self):
        names, code = group_codes(["W10", "W2", "W1", "W2"])
        self.assertEqual(names, ["W1", "W2", "W10"])
        self.assertEqual(code.tolist(), [2, 1, 0, 1])

    def test_finite_runs(self):
        self.assertEqual(finite_runs(np.array([1, 1, 0, 1, 0, 0, 1, 1, 1], bool)), [(0, 2), (3, 4), (6, 9)])
        self.assertEqual(finite_runs(np.array([], bool)), [])

    def test_group_series(self):
        x = np.array([3.0, 1.0, 2.0, 5.0])
        y = np.array([0.0, 0.0, 0.0, 9.0])
        g = group_series(np.array([0, 0, 0, -1]), x, y)
        self.assertEqual(list(g), [0])
        self.assertEqual(g[0].tolist(), [1, 2, 0])


class _Recorder:
    """A stand-in painter: records what a layer asks for."""
    is_canvas = True
    scale = 1
    k = 1.0
    grid_px = ((), ())

    def __init__(self):
        self.ovals_n = 0
        self.rasters = []

    def ovals(self, xs, ys, r, fills, outline="", width=1.0):
        self.ovals_n += len(xs)

    def raster(self, x0, y0, w, h, fn):
        self.rasters.append(fn(1))


class PointLayerTest(unittest.TestCase):
    def _layer(self, n, seed=0):
        rs = np.random.RandomState(seed)
        x, y = rs.uniform(0, 1, n), rs.uniform(0, 1, n)
        lay = PointLayer()
        idx = np.arange(n) * 2 + 1          # original indices differ from positions
        lay.set(x, y, np.zeros((n, 3), np.uint8), idx)
        return lay, x, y, idx

    def test_vector_and_nearest(self):
        lay, x, y, idx = self._layer(500)
        tr = Transform((0, 0, 800, 500), (0, 1, 0, 1))
        rec = _Recorder()
        lay.draw(rec, tr)
        self.assertEqual(rec.ovals_n, 500)
        self.assertFalse(rec.rasters)
        k = 123
        hit = lay.hit(tr.px(x[k]) + 1, tr.py(y[k]) - 1)
        self.assertEqual(hit, int(idx[k]))
        self.assertIsNone(lay.hit(-50, -50))

    def test_raster_above_4000_and_nearest(self):
        lay, x, y, idx = self._layer(20000)
        tr = Transform((0, 0, 800, 500), (0, 1, 0, 1))
        rec = _Recorder()
        lay.draw(rec, tr)
        self.assertEqual(rec.ovals_n, 0)
        self.assertEqual(len(rec.rasters), 1)
        self.assertEqual(rec.rasters[0].size, (800, 500))
        self.assertTrue(lay.rastered)
        k = 777
        px, py = tr.px(x[k]), tr.py(y[k])
        got = lay.hit(px, py)
        d = (tr.px(x) - px) ** 2 + (tr.py(y) - py) ** 2
        self.assertAlmostEqual(d[(got - 1) // 2], 0.0)   # an exact nearest (ties allowed)

    def test_data_of(self):
        lay, x, y, idx = self._layer(10)
        self.assertEqual(lay.data_of(int(idx[3])), (x[3], y[3]))
        self.assertIsNone(lay.data_of(0))
        self.assertIsNone(lay.data_of(10 ** 6))

    def test_rasterize_points_is_opaque_rgb(self):
        img = rasterize_points(50, 40, [10, 49.6, -3], [10, 20, 5], np.array([[255, 0, 0]] * 3, np.uint8), 2.0,
                               grid_x=[25], grid_y=[30])
        self.assertEqual(img.mode, "RGB")
        a = np.asarray(img)
        self.assertEqual(tuple(a[10, 10]), (255, 0, 0))
        self.assertEqual(tuple(a[0, 0]), (255, 255, 255))
        self.assertNotEqual(tuple(a[0, 25]), (255, 255, 255))   # the grid line
        self.assertEqual(a.shape, (40, 50, 3))


class TipRepaintTest(unittest.TestCase):
    def test_far_jump_paints_the_old_tip_apart(self):
        from semlab.plot.core import _far_from
        box = (100, 100, 240, 220)                  # a tip of 140 x 120 px
        self.assertFalse(_far_from(box, 10, 4))     # the pointer moved to a neighbour: one repaint
        self.assertFalse(_far_from(box, 0, 0))
        self.assertTrue(_far_from(box, 192, 0))     # 200 points along the 600-point line
        self.assertTrue(_far_from(box, -150, 0))
        self.assertTrue(_far_from(box, 0, 130))
        self.assertTrue(_far_from(box, 80, 60))     # (140+80) x (120+60) > 2 x 140 x 120


if __name__ == "__main__":
    unittest.main()
