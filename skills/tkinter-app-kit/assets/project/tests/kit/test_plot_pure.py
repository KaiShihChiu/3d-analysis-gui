"""The chart parts that need no window: ticks, label thinning, colours and the raster helpers.

A tick rule tuned on one chart broke another (7 grid lines fell to 3 on a plot a few pixels lower;
thinning made for 600 labels also thinned 8). These tests hold the rules on ranges and sizes no
single chart shows.
"""
import math
import random
import unittest

from tkkit.plot import _num, palette, raster, style, ticks


def _width(s):
    """A stand-in for a font: 7 pixels a character."""
    return 7.0 * len(s)


def _cut(s, room):
    """End cut with an ellipsis, by the stand-in font."""
    if _width(s) <= room:
        return s
    keep = int(room // 7) - 1
    return (s[:keep] + style.ELLIPSIS) if keep >= 1 else ""


class NumericTicks(unittest.TestCase):
    def test_at_least_three_ticks_on_any_range(self):
        """Guarantee 4: whatever the range and however few ticks the length asks for."""
        rnd = random.Random(7)
        for _ in range(3000):
            lo = rnd.uniform(-1e4, 1e4) * 10 ** rnd.randint(-6, 3)
            hi = lo + abs(rnd.uniform(1e-3, 1e3)) * 10 ** rnd.randint(-6, 3)
            for target in (1.0, 2.0, 3.0, 4.6, 5.9, 8.0, 12.0):
                got = ticks.nice_ticks(lo, hi, target, 3)
                self.assertGreaterEqual(len(got), 3, "%r..%r target %r gave %r" % (lo, hi, target, got))
                self.assertTrue(all(lo - 1e-9 * abs(lo) <= v <= hi + 1e-9 * abs(hi) or abs(v) < 1e-12 for v in got),
                                "ticks outside %r..%r: %r" % (lo, hi, got))

    def test_count_follows_the_length(self):
        """The past defect: a target of 5.9 was cut to 5 and the step doubled. The count stays within
        0.6 of what the length asks for."""
        rnd = random.Random(11)
        worst = 1.0
        for _ in range(3000):
            lo = rnd.uniform(-500, 500)
            hi = lo + rnd.uniform(0.5, 900)
            target = rnd.uniform(3.0, 12.0)
            n = len(ticks.nice_ticks(lo, hi, target, 3))
            worst = min(worst, n / target)
        self.assertGreaterEqual(worst, 0.6, "a range drew %.2f of the ticks its length asks for" % worst)

    def test_a_plot_a_few_pixels_lower_keeps_its_grid(self):
        """7 ticks at 300 px must not fall to 3 at 249 px (42 px a tick, range 0..30)."""
        counts = [len(ticks.nice_ticks(0.0, 30.0, h / 42.0, 3)) for h in range(240, 301)]
        self.assertGreaterEqual(min(counts), 4, counts)
        self.assertLessEqual(max(counts) - min(counts), 3, counts)

    def test_round_values_and_labels(self):
        got = ticks.nice_ticks(0.0, 1.0, 6.0)
        self.assertEqual(got, [0.0, 0.2, 0.4, 0.6, 0.8, 1.0])
        step = ticks.tick_step_of(got)
        labels = [ticks.format_tick(v, step) for v in got]
        self.assertEqual(labels, ["0.0", "0.2", "0.4", "0.6", "0.8", "1.0"], "one number of decimals on an axis")
        self.assertNotIn("-0", [ticks.format_tick(-0.0, 0.5), ticks.format_tick(-1e-17, 0.5)])
        self.assertEqual(ticks.nice_ticks(float("nan"), 1.0), [])
        self.assertEqual(len(ticks.nice_ticks(5.0, 5.0)), 1)

    def test_counts_are_whole_numbers(self):
        """An axis of counts never shows 0.5 or 2.5."""
        for hi in (1, 2, 3, 4, 7, 12, 40, 999):
            got = ticks.whole_ticks(0, hi, 6.0, 3)
            self.assertTrue(all(float(v).is_integer() for v in got), got)
            self.assertGreaterEqual(len(got), min(3, hi + 1), (hi, got))

    def test_pad_range(self):
        lo, hi = ticks.pad_range(3.0, 3.0)
        self.assertLess(lo, 3.0)
        self.assertGreater(hi, 3.0)
        self.assertEqual(ticks.pad_range(float("nan"), 1.0), (0.0, 1.0))


class LabelThinning(unittest.TestCase):
    def test_numeric_labels_never_touch(self):
        """Guarantee 3: every k-th label, the rounder values first, none past the limits."""
        values = ticks.nice_ticks(0, 100000, 12.0)
        step = ticks.tick_step_of(values)
        texts = [ticks.format_tick(v, step) for v in values]
        for length in (60, 100, 160, 300, 900):
            pos = [v / 100000.0 * length for v in values]
            sizes = [_width(t) for t in texts]
            keep = ticks.thin_numeric(values, pos, sizes, 6.0, -10.0, length + 10.0)
            self.assertTrue(keep, length)
            for a, b in zip(keep, keep[1:]):
                self.assertGreaterEqual(pos[b] - pos[a], (sizes[a] + sizes[b]) / 2.0 + 6.0 - 1e-9, (length, keep))
            for i in keep:
                self.assertGreaterEqual(pos[i] - sizes[i] / 2.0, -10.5)
                self.assertLessEqual(pos[i] + sizes[i] / 2.0, length + 10.5)

    def test_all_eight_labels_are_drawn_on_a_small_chart(self):
        """Thinning made for 600 positions must leave the 8 labels of a small chart alone."""
        names = ["group %d" % i for i in range(8)]
        got = ticks.category_labels(names, 0, 7, 70.0, _width, _cut, 120.0, 6.0)
        self.assertEqual([i for i, _ in got], list(range(8)))
        self.assertEqual([t for _, t in got], names)

    def test_six_hundred_categories(self):
        names = ["position %d" % i for i in range(600)]
        slot = 520.0 / 600
        got = ticks.category_labels(names, 0, 599, slot, _width, _cut, 120.0, 6.0)
        idx = [i for i, _ in got]
        self.assertEqual(idx[0], 0)
        self.assertGreaterEqual(len(idx), 3)
        self.assertLessEqual(len(idx), 12)
        gaps = set(b - a for a, b in zip(idx, idx[1:-1]))
        self.assertEqual(len(gaps), 1, "one stride between the inner labels: %r" % idx)
        self.assertIn(gaps.pop(), ticks.STRIDES)
        for (a, ta), (b, tb) in zip(got, got[1:]):
            self.assertGreaterEqual((b - a) * slot, (_width(ta) + _width(tb)) / 2.0 + 6.0, (a, b))

    def test_first_and_last_are_kept(self):
        self.assertEqual(ticks.thin_indices(0, 599, 100), [0, 100, 200, 300, 400, 599],
                         "599 stands 99 from 500: it takes its place rather than crowd it")
        self.assertEqual(ticks.thin_indices(0, 600, 100), [0, 100, 200, 300, 400, 500, 600])
        self.assertEqual(ticks.thin_indices(3, 47, 10), [3, 20, 30, 47])
        self.assertEqual(ticks.thin_indices(0, 7, 1), list(range(8)))
        for lo, hi, s in ((0, 599, 50), (3, 47, 10), (12, 13, 5), (0, 0, 1)):
            idx = ticks.thin_indices(lo, hi, s)
            self.assertTrue(all(b - a >= s for a, b in zip(idx, idx[1:])), idx)
        self.assertEqual(ticks.thin_indices(0, 599, 100, ok=lambda i: i != 599)[-1], 500)

    def test_long_names_are_cut_not_dropped(self):
        names = ["a rather long category name number %d" % i for i in range(9)]
        got = ticks.category_labels(names, 0, 8, 66.0, _width, _cut, 120.0, 6.0)
        self.assertEqual(len(got), 9)
        for i, t in got:
            self.assertTrue(t.endswith(style.ELLIPSIS), t)
            self.assertLessEqual(_width(t), 60.0)

    def test_three_labels_on_the_smallest_plot(self):
        """Guarantee 4 for categories: 96 px wide and long names still give three labels."""
        for n in (3, 4, 9, 12, 60):
            names = ["measurement (named %d)" % i for i in range(n)]
            got = ticks.category_labels(names, 0, n - 1, 96.0 / n, _width, _cut, 120.0, 6.0)
            self.assertGreaterEqual(len(got), 3, (n, got))
            for (a, ta), (b, tb) in zip(got, got[1:]):
                self.assertGreaterEqual((b - a) * 96.0 / n + 1e-6, (_width(ta) + _width(tb)) / 2.0 + 6.0, (n, got))
        for n in (3, 4, 8, 14, 600):            # along y: lines of 15 px in 64 px
            got = ticks.category_labels(["row %d" % i for i in range(n)], 0, n - 1, 64.0 / n, _width, _cut, 80.0,
                                        2.0, along=False, line_px=15.0)
            self.assertGreaterEqual(len(got), 3, (n, got))
            idx = [i for i, _ in got]
            self.assertTrue(all((b - a) * 64.0 / n >= 15.0 for a, b in zip(idx, idx[1:])), (n, idx))


class Colours(unittest.TestCase):
    def test_ten_series_can_be_told_apart(self):
        """Guarantee 9: the smallest CIELAB distance of any two palette colours, and of each from
        the white background."""
        p = style.PALETTE
        self.assertEqual(len(p), 10)
        self.assertEqual(len(set(c.lower() for c in p)), 10)
        pairs = [palette.color_distance(a, b) for i, a in enumerate(p) for b in p[i + 1:]]
        self.assertGreaterEqual(min(pairs), 26.0, "closest pair %.1f" % min(pairs))
        self.assertGreaterEqual(min(palette.color_distance(c, "#ffffff") for c in p), 47.0)

    def test_after_the_palette_the_marker_changes(self):
        st = style.DEFAULT
        self.assertEqual([st.series_color(i) for i in range(10)], list(style.PALETTE))
        self.assertEqual(st.series_color(10), st.series_color(0))
        self.assertNotEqual(st.series_marker(10), st.series_marker(0))
        looks = set((st.series_color(i), st.series_marker(i)) for i in range(70))
        self.assertEqual(len(looks), 70, "70 series, 70 different colour and marker pairs")
        lines = set((st.series_color(i), st.series_dashed(i)) for i in range(20))
        self.assertEqual(len(lines), 20)

    def test_maps(self):
        seq = palette.scale_stops("sequential", 9)
        self.assertEqual(len(seq), 9)
        light = [palette.lab(c)[0] for c in seq]
        self.assertTrue(all(b > a for a, b in zip(light, light[1:])), "sequential: lightness rises: %r" % light)
        div = palette.scale_stops("diverging", 9)
        self.assertGreater(palette.lab(div[4])[0], max(palette.lab(div[0])[0], palette.lab(div[8])[0]))
        self.assertGreater(palette.color_distance(div[0], div[8]), 60.0)
        self.assertEqual(palette.value_limits([-1.0, 3.0], "diverging"), (-3.0, 3.0))
        self.assertEqual(palette.value_limits([1.0, 3.0], "sequential"), (1.0, 3.0))
        self.assertEqual(palette.value_limits([-1.0, 3.0], "diverging", center=1.0), (-1.0, 3.0))
        cols = palette.value_colors([0.0, 1.0, float("nan"), 5.0], (0.0, 1.0))
        self.assertEqual(cols[2], palette.MISSING)
        self.assertEqual(cols[3], cols[1], "a value outside the scale takes the end's colour")
        self.assertNotEqual(cols[0], cols[1])

    def test_raster_colours_are_the_colour_bar_s(self):
        np = _num.numpy_or_none()
        if np is None:
            self.skipTest("numpy is not installed")
        vals = [0.0, 0.25, 0.5, 1.0, float("nan")]
        arr = palette.value_rgb_array(np, np.array(vals), (0.0, 1.0), "sequential")
        self.assertEqual([palette.rgb_to_hex(c) for c in arr.tolist()],
                         palette.value_colors(vals, (0.0, 1.0), "sequential"))

    def test_hex_helpers(self):
        self.assertEqual(palette.hex_to_rgb("#fff"), (255, 255, 255))
        self.assertEqual(palette.rgb_to_hex((300, -4, 127.6)), "#ff0080")
        self.assertEqual(palette.blend("#000000", "#ffffff", 0.5), "#808080")


class RasterHelpers(unittest.TestCase):
    def test_marker_shapes_differ_and_hold_the_centre(self):
        seen = {}
        for shape in style.MARKERS:
            offs = raster.marker_offsets(shape, 4.0, 1.0)
            self.assertTrue(offs, shape)
            self.assertEqual(len(offs), len(set(offs)), shape)
            self.assertTrue(all(abs(dx) <= 7 and abs(dy) <= 7 for dx, dy in offs), shape)
            seen[shape] = frozenset(offs)
        self.assertEqual(len(set(seen.values())), len(style.MARKERS), "every shape stamps its own pixels")
        self.assertNotIn((0, 0), seen["hollow"], "a hollow marker is open")
        self.assertIn((0, 0), seen["circle"])
        self.assertIn((0, 0), raster.marker_offsets("circle", 0.2))

    def test_radius_is_capped_by_the_stamp_budget(self):
        self.assertEqual(raster.cap_radius(3.0, 100), 3.0)
        r = raster.cap_radius(6.0, 2000000)
        self.assertGreaterEqual(r, 1.0)
        self.assertLessEqual(2000000 * math.pi * r * r, raster.STAMP_BUDGET * 4.1)

    def test_dashes_carry_across_vertices(self):
        segs = raster.dash_segments([0, 0, 100, 0], 5.0, 3.0)
        self.assertEqual(len(segs), 13)
        self.assertAlmostEqual(sum(s[2] - s[0] for s in segs), 64.0)    # 12 dashes of 5 and 4 px of the 13th
        bent = raster.dash_segments([0, 0, 4, 0, 4, 100], 5.0, 3.0)
        drawn = sum(math.hypot(s[2] - s[0], s[3] - s[1]) for s in bent)
        straight = sum(s[2] - s[0] for s in raster.dash_segments([0, 0, 104, 0], 5.0, 3.0))
        self.assertAlmostEqual(drawn, straight, msg="a vertex must not restart the dash")

    def test_column_reduction_keeps_the_envelope(self):
        np = _num.numpy_or_none()
        if np is None:
            self.skipTest("numpy is not installed")
        rnd = np.random.RandomState(3)
        px = np.linspace(0.0, 400.0, 50000)
        py = rnd.normal(0.0, 30.0, 50000)
        keep = raster.decimate_columns(np, px, py)
        self.assertIsNotNone(keep)
        self.assertLessEqual(len(keep), 4 * 401)
        self.assertTrue((np.diff(keep) > 0).all(), "kept in their order")
        col = np.floor(px).astype(int)
        for c in (0, 17, 399):
            m = col == c
            k = col[keep] == c
            self.assertEqual(py[keep][k].min(), py[m].min())
            self.assertEqual(py[keep][k].max(), py[m].max())
        self.assertIsNone(raster.decimate_columns(np, np.arange(40.0), np.arange(40.0)))

    def test_stamped_image_is_opaque_rgb_with_the_grid_painted_in(self):
        """Tk builds a clip region per transparent run: the image handed to it has none."""
        np = _num.numpy_or_none()
        if np is None:
            self.skipTest("numpy is not installed")
        offs = raster.marker_offsets("square", 1.0)
        data = raster.stamp_points(np, 40, 30, [(np.array([10.0]), np.array([10.0]), "#ff0000", offs)], "#ffffff",
                                   [20.0], [], "#ebebeb", 1)
        self.assertEqual(len(data), 40 * 30 * 3)
        px = lambda x, y: tuple(bytearray(data[(y * 40 + x) * 3:(y * 40 + x) * 3 + 3]))  # noqa: E731
        self.assertEqual(px(10, 10), (255, 0, 0))
        self.assertEqual(px(20, 5), (0xeb, 0xeb, 0xeb))
        self.assertEqual(px(30, 20), (255, 255, 255))

    def test_the_kit_imports_and_answers_without_the_accelerators(self):
        _num.FORCE_PURE = True
        try:
            self.assertIsNone(_num.numpy_or_none())
            self.assertIsNone(_num.pillow_or_none())
            self.assertEqual(_num.floats([1, "x", None, 2.5])[0], 1.0)
            self.assertTrue(math.isnan(_num.floats([1, "x"])[1]))
            self.assertIsNone(raster.lines_photo(None, 10, 10, [], "#ffffff"))
        finally:
            _num.FORCE_PURE = False


if __name__ == "__main__":
    unittest.main()
