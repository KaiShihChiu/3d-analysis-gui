"""Many points and many values: any mix of dense and sparse series draws, overlapping series are
drawn in one mixed order, a scatter above its cap draws a seeded sample and says so, groups are
factorised once per distinct value, and a histogram takes counts that were binned in a job.

The defects behind these tests: a series of three points beside one of 5,000 raised a TypeError in
the image path (a packed colour was unpacked again), so an application switched the shading off;
of three overlapping clouds only the last was seen; `str()` ran once per point on the Tk thread to
split 200,000 points into groups; a histogram of 600,000 values built a Python list of them on
the Tk thread; an application had to cap and word its own scatter.
"""
import random
import unittest

from tkkit import plot
from tkkit.plot import _num, histogram, palette, raster, scatter, style
from tkkit.plot.rules import check_chart

from . import _b_helper as H


def tearDownModule():
    H.assert_no_window_seen(__name__)


def numpy_or_skip(case):
    np = _num.numpy_or_none()
    if np is None:
        case.skipTest("numpy is not installed: there is no image path to test")
    return np


def pixel(chart, x, y):
    """(r, g, b) of a pixel of the chart's image of marks, x and y inside the plot rectangle."""
    item = chart.find_withtag("marks")[0]
    got = chart.tk.call(chart.itemcget(item, "image"), "get", int(x), int(y))
    return tuple(int(v) for v in (got.split() if isinstance(got, str) else got))[:3]


def pixel_at(chart, x, y):
    """The image's pixel under a data point."""
    px, py = chart.to_pixel(x, y)
    ox, oy = chart.coords(chart.find_withtag("marks")[0])
    return pixel(chart, round(px - ox), round(py - oy))


def ramp(color, steps=12):
    """The shades `raster.density_shade` gives a colour, lightest to darkest."""
    c = palette.hex_to_rgb(color)
    out = []
    for i in range(steps + 1):
        t = i / float(steps)
        out.append(tuple((v + (255.0 - v) * 0.55) * (1.0 - t) + v * 0.45 * t for v in c))
    return out


def nearest_series(rgb, ramps):
    """The index of the series whose shades hold the colour nearest to `rgb`."""
    best, who = None, -1
    for i, shades in enumerate(ramps):
        for s in shades:
            d = sum((a - b) ** 2 for a, b in zip(rgb, s))
            if best is None or d < best:
                best, who = d, i
    return who


def grid_points(n_x, n_y, x0=0.0, y0=0.0, step=1.0):
    """n_x * n_y points on a grid: far enough apart on a chart that none overlaps another."""
    xs, ys = [], []
    for j in range(n_y):
        for i in range(n_x):
            xs.append(x0 + i * step)
            ys.append(y0 + j * step)
    return xs, ys


class DenseAndSparse(H.HeadlessCase):
    """Finding 1: any mix of dense and sparse series draws as one image."""

    def cloud(self, np, n, seed, mean=0.0):
        rs = np.random.RandomState(seed)
        return rs.normal(mean, 1.0, n), rs.normal(mean, 1.0, n)

    def test_a_packed_colour_is_a_colour(self):
        """What raised: `density_shade` gives a series without overlap one packed colour, and
        `stamp_points` unpacked it again."""
        np = numpy_or_skip(self)
        packed, order = raster.density_shade(np, np.array([5.0, 50.0, 90.0]), np.array([5.0, 50.0, 90.0]),
                                             "#D55E00", 100, 100)
        self.assertIsNone(order, "three points far apart do not overlap")
        self.assertEqual(int(raster._pack(np, packed)), int(raster._pack(np, "#D55E00")))
        self.assertEqual(int(raster._pack(np, (213, 94, 0))), int(packed))
        data = raster.stamp_points(np, 100, 100, [(np.array([50.0]), np.array([50.0]), packed, [(0, 0)])], "#ffffff")
        self.assertEqual(tuple(bytearray(data[(50 * 100 + 50) * 3:(50 * 100 + 50) * 3 + 3])), (213, 94, 0))
        empty, order = raster.density_shade(np, np.zeros(0), np.zeros(0), "#D55E00", 100, 100)
        self.assertIsNone(order)
        raster.stamp_points(np, 100, 100, [(np.zeros(0), np.zeros(0), empty, [(0, 0)])], "#ffffff")

    def test_a_later_point_lies_over_an_earlier_one_exactly(self):
        """The order of a layer is the order on the image: stamping a marker's parts one after
        the other for all points let the right half of an earlier point cover a later one."""
        np = numpy_or_skip(self)
        offsets = raster.marker_offsets("circle", 3.0)
        blue, orange = "#0072B2", "#E69F00"
        cols = np.array([raster._pack(np, blue), raster._pack(np, orange)], dtype="<u4")

        def rgb(data, x, y, w=30):
            return tuple(bytearray(data[(y * w + x) * 3:(y * w + x) * 3 + 3]))
        for how in ("pairs", "dilate", None):
            for xs in ((10.0, 13.0), (13.0, 10.0), (10.0, 10.0)):
                data = raster.stamp_points(np, 30, 20, [(np.array(xs), np.array([10.0, 11.0]), cols, offsets)],
                                           "#ffffff", how=how)
                later = int(xs[1])
                for x in range(later - 2, later + 3):       # all of the later point's marker is seen
                    for y in (10, 11, 12):
                        self.assertEqual(rgb(data, x, y), palette.hex_to_rgb(orange), (how, xs, x, y))
                self.assertEqual(rgb(data, int(xs[0]), 7), palette.hex_to_rgb(blue), "the earlier one shows beside it")
        rs = np.random.RandomState(4)
        n = 20000
        layer = [(rs.uniform(-5, 205, n), rs.uniform(-5, 155, n), rs.randint(0, 2 ** 24, n).astype("<u4"),
                  raster.marker_offsets("diamond", 2.4))]
        self.assertEqual(raster.stamp_points(np, 200, 150, layer, "#ffffff", how="pairs"),
                         raster.stamp_points(np, 200, 150, layer, "#ffffff", how="dilate"),
                         "the two ways of keeping the order give one picture")

    def test_every_mix_of_dense_and_sparse_series_draws(self):
        np = numpy_or_skip(self)
        dense = self.cloud(np, 5000, 1)
        other = self.cloud(np, 5000, 2, 0.5)
        three = ([-4.0, 0.0, 4.0], [4.0, -4.5, 4.0])
        one = ([3.5], [-3.5])
        none = ([], [])
        gx, gy = grid_points(30, 20, -4.0, -4.0, 0.25)          # 600 points that do not touch
        hx, hy = grid_points(30, 20, -3.875, -3.875, 0.25)      # 600 more, between them
        mixes = [("dense + 3 points", [dense, three]),
                 ("3 points + dense", [three, dense]),
                 ("dense + 1 point", [dense, one]),
                 ("dense + an empty series + 3 points", [dense, none, three]),
                 ("two dense + 3 points + 1 point", [dense, other, three, one]),
                 ("two sparse", [(gx, gy), (hx, hy)]),
                 ("two sparse + an empty series", [(gx, gy), none, (hx, hy)]),
                 ("an empty series first", [none, dense, three])]
        for scale in (1.0, 1.25):
            for what, parts in mixes:
                c = self.chart(plot.ScatterChart, (640, 420), scale)
                series = [plot.Series("series %d" % i, x, y) for i, (x, y) in enumerate(parts)]
                c.set_data(series=series)
                c.draw_now()                    # at once: an exception in a draw is this test's
                total = sum(len(x) for x, _ in parts)
                self.assertTrue(c.rastered, what)
                self.assertEqual(c.drawn_points, total, what)
                self.assertEqual(check_chart(c), [], what)
                self.assertEqual(c.layout().legend_total, sum(1 for x, _ in parts if len(x)), what)
                for i, (x, y) in enumerate(parts):      # a sparse series is seen, in its own colour
                    if 0 < len(x) <= 3:
                        want = palette.hex_to_rgb(c.style.series_color(i))
                        for px, py in zip(x, y):
                            self.assertEqual(pixel_at(c, px, py), want, "%s: series %d at (%s, %s), scale %s"
                                             % (what, i, px, py, scale))
                c.destroy()
                self._charts.remove(c)

    def test_one_point_alone_and_a_few_points_are_canvas_items(self):
        c = self.chart(plot.ScatterChart, (640, 420))
        c.set_data(series=[plot.Series("one", [1.0], [2.0])])
        c.draw_now()
        self.assertFalse(c.rastered)
        self.assertEqual(len(c.find_withtag("marks")), 1)
        self.assertEqual(check_chart(c), [])
        c.set_data(series=[plot.Series("none", [], []), plot.Series("three", [1.0, 2.0, 3.0], [3.0, 1.0, 2.0])])
        c.draw_now()
        self.assertEqual(len(c.find_withtag("marks")), 3)
        self.assertEqual(check_chart(c), [])

    def test_the_last_of_three_overlapping_series_does_not_cover_the_others(self):
        """Three clouds in one place: in the image every series holds its part of the pixels."""
        np = numpy_or_skip(self)
        clouds = [self.cloud(np, 20000, seed) for seed in (1, 2, 3)]
        for shade in (False, True):
            c = self.chart(plot.ScatterChart, (640, 420), style=style.DEFAULT.with_(density_shade=shade))
            c.set_data(series=[plot.Series("series %d" % i, x, y) for i, (x, y) in enumerate(clouds)])
            c.draw_now()
            self.assertEqual(c.mixed_series, 3)
            ramps = [ramp(c.style.series_color(i)) if shade else [palette.hex_to_rgb(c.style.series_color(i))]
                     for i in range(3)]
            lay = c.layout()
            w, h = int(lay.plot.width), int(lay.plot.height)
            seen = [0, 0, 0]
            grid = palette.hex_to_rgb(c.style.grid)
            for y in range(int(h * 0.4), int(h * 0.6), 2):      # the core, where all three are dense
                for x in range(int(w * 0.4), int(w * 0.6), 2):
                    rgb = pixel(c, x, y)
                    if rgb not in ((255, 255, 255), grid):
                        seen[nearest_series(rgb, ramps)] += 1
            total = float(sum(seen))
            self.assertGreater(total, 500)
            for i in range(3):
                self.assertGreater(seen[i] / total, 0.2, "series %d holds %d of %d pixels of the core (shade %s): "
                                   "it is covered" % (i, seen[i], total, shade))
            c.destroy()
            self._charts.remove(c)

    def test_a_small_series_is_not_buried_under_a_large_one(self):
        """Each series is on top in proportion to the share of its own points in a place: 2,000
        points among 60,000 keep about half of the pixels both cover, and three points lie on top."""
        np = numpy_or_skip(self)
        big, small = self.cloud(np, 60000, 1), self.cloud(np, 2000, 2)
        three = ([-0.2, 0.0, 0.2], [0.0, 0.1, -0.1])
        c = self.chart(plot.ScatterChart, (640, 420), style=style.DEFAULT.with_(density_shade=False))
        c.set_data(series=[plot.Series("small", *small), plot.Series("three", *three), plot.Series("big", *big)])
        c.draw_now()
        colors = [palette.hex_to_rgb(c.style.series_color(i)) for i in range(3)]
        for px, py in zip(*three):
            self.assertEqual(pixel_at(c, px, py), colors[1])
        lay = c.layout()
        w, h = int(lay.plot.width), int(lay.plot.height)
        seen = {}
        for y in range(int(h * 0.42), int(h * 0.58), 2):
            for x in range(int(w * 0.42), int(w * 0.58), 2):
                rgb = pixel(c, x, y)
                seen[rgb] = seen.get(rgb, 0) + 1
        covered = float(seen.get(colors[0], 0) + seen.get(colors[2], 0))
        self.assertGreater(seen.get(colors[0], 0) / covered, 0.25, "the small series is buried: %r" % (seen,))
        self.assertGreater(seen.get(colors[2], 0) / covered, 0.25, "the large series is buried: %r" % (seen,))

    def test_the_mixed_order_is_the_same_every_time(self):
        np = numpy_or_skip(self)
        parts = []
        for seed in (1, 2):
            x, y = self.cloud(np, 3000, seed)
            parts.append((x, y, "#0072B2" if seed == 1 else "#E69F00", np.arange(3000)))
        a = raster.mix_series(np, parts)
        b = raster.mix_series(np, parts)
        for u, v in zip(a, b):
            self.assertTrue((u == v).all())
        self.assertEqual(len(a[0]), 6000)
        first = int(raster._pack(np, "#0072B2"))
        runs = int((np.diff((a[2] == first).astype(np.int8)) != 0).sum())
        self.assertGreater(runs, 2000, "the two series are interleaved, not one after the other")
        empty = raster.mix_series(np, [(np.zeros(0), np.zeros(0), "#0072B2")])
        self.assertEqual(len(empty[0]), 0)

    def test_series_of_another_marker_shape_are_their_own_layer(self):
        np = numpy_or_skip(self)
        c = self.chart(plot.ScatterChart, (640, 420), style=style.DEFAULT.with_(density_shade=False))
        a, b, d = self.cloud(np, 3000, 1), self.cloud(np, 3000, 2), self.cloud(np, 3000, 3)
        few = ([-0.3, 0.0, 0.3], [0.2, -0.2, 0.2])
        c.set_data(series=[plot.Series("few", *few), plot.Series("a", *a), plot.Series("b", *b),
                           plot.Series("d", d[0], d[1], marker="square")])
        c.draw_now()
        self.assertTrue(c.rastered)
        self.assertEqual(c.mixed_series, 2, "the two series of circles are mixed; the squares are a layer")
        self.assertEqual(check_chart(c), [])
        for px, py in zip(*few):        # the first series, of circles, lies over the squares drawn after it
            self.assertEqual(pixel_at(c, px, py), palette.hex_to_rgb(c.style.series_color(0)))
        self.assertEqual(raster.size_tiers([3, 3000, 0, 3000, 40, 3000]), [[1, 3, 5], [0, 4]])
        self.assertEqual(raster.size_tiers([0, 0]), [])
        self.assertEqual(raster.size_tiers([100000, 2000, 3]), [[0, 1], [2]])


class Groups(unittest.TestCase):
    """Finding 4: one series per group, factorised once per distinct value."""

    def names(self, raw):
        return [r[0] for r in raw]

    def test_the_groups_are_split_in_natural_order_with_their_places(self):
        x = [float(i) for i in range(12)]
        y = [float(i * 2) for i in range(12)]
        groups = ["run 10", "run 2", "run 1"] * 4
        for pure in (False, True):
            _num.FORCE_PURE = pure
            try:
                raw = scatter.split_groups(x, y, groups, None)
                self.assertEqual(self.names(raw), ["run 1", "run 2", "run 10"])
                self.assertEqual([list(r[6]) for r in raw], [[2, 5, 8, 11], [1, 4, 7, 10], [0, 3, 6, 9]])
                self.assertEqual([list(r[1]) for r in raw], [[2.0, 5.0, 8.0, 11.0], [1.0, 4.0, 7.0, 10.0],
                                                             [0.0, 3.0, 6.0, 9.0]])
                self.assertEqual(scatter.ScatterChart._split_groups(x, y, groups, None)[0][0], "run 1")
                short = scatter.split_groups(x, y, groups[:5], None)
                self.assertEqual(sum(len(r[6]) for r in short), 5, "no more points than there are groups")
                mixed = scatter.split_groups(x[:4], y[:4], [1, "1", 2, 1.5], None)
                self.assertEqual(self.names(mixed), ["1", "1.5", "2"], "1 and '1' read the same: one group")
                self.assertEqual(sorted(mixed[0][6]), [0, 1])
                lists = scatter.split_groups(x[:3], y[:3], [[1], [2], [1]], None)
                self.assertEqual(self.names(lists), ["[1]", "[2]"], "a value that cannot be a key goes by its text")
                self.assertEqual(scatter.split_groups([], [], [], None), [])
            finally:
                _num.FORCE_PURE = False

    def test_arrays_of_numbers_and_of_text_are_factorised_as_arrays(self):
        np = _num.numpy_or_none()
        if np is None:
            self.skipTest("numpy is not installed")
        x = np.arange(9, dtype=float)
        raw = scatter.split_groups(x, x * 2, np.array([3, 1, 2] * 3), None)
        self.assertEqual(self.names(raw), ["1", "2", "3"])
        self.assertEqual(raw[0][6].tolist(), [1, 4, 7])
        raw = scatter.split_groups(x, x * 2, np.array([0.5, 1.0, float("nan")] * 3), None)
        self.assertEqual(self.names(raw), ["0.5", "1.0", "nan"])
        raw = scatter.split_groups(x, x * 2, np.array(["b", "a", "c"] * 3), None)
        self.assertEqual(self.names(raw), ["a", "b", "c"])
        self.assertEqual(raw[1][6].tolist(), [0, 3, 6])

    def test_a_text_is_made_once_per_distinct_group_not_per_point(self):
        made = []

        class Group(object):
            def __init__(self, name):
                self.name = name

            def __str__(self):
                made.append(self.name)
                return self.name
        kinds = [Group("a"), Group("b"), Group("c")]
        n = 6000
        x = [float(i) for i in range(n)]
        for pure in (False, True):
            _num.FORCE_PURE = pure
            try:
                del made[:]
                raw = scatter.split_groups(x, x, [kinds[i % 3] for i in range(n)], None)
                self.assertEqual(self.names(raw), ["a", "b", "c"])
                self.assertEqual([len(r[6]) for r in raw], [2000, 2000, 2000])
                self.assertLessEqual(len(made), 30, "str() ran %d times for 3 groups of %d points" % (len(made), n))
            finally:
                _num.FORCE_PURE = False

    def test_200000_points_are_split_inside_a_frame_or_two(self):
        np = _num.numpy_or_none()
        if np is None:
            self.skipTest("numpy is not installed")
        n = 200000
        rs = np.random.RandomState(1)
        x, y = rs.normal(size=n), rs.normal(size=n)
        names = ["group_%02d" % (i % 12) for i in range(n)]

        def measure():
            best, median = H.best_of(lambda: scatter.split_groups(x, y, names, None), 5)
            return median, "median of 5; best %.1f" % best
        H.measure_budget(self, "200,000 points split into 12 groups named by text", measure, 35.0)


class Sampling(H.HeadlessCase):
    """Finding 5: above its cap a scatter draws a seeded sample that keeps the extremes, and says so."""

    def test_shares(self):
        self.assertEqual(scatter.shares([5, 0, 7], 100), [5, 0, 7])
        takes = scatter.shares([600000, 300000, 3, 1, 0], 200000)
        self.assertEqual(sum(takes), 200000)
        self.assertEqual(takes[2:], [3, 1, 0], "a small series keeps every point it has")
        self.assertAlmostEqual(takes[0] / float(takes[1]), 2.0, places=2)
        self.assertEqual(scatter.shares([6000, 3000, 990, 7, 3], 2000), [1195, 598, 197, 7, 3])
        self.assertEqual(scatter.shares([1, 1, 1], 2), [1, 1, 1], "a series with a point is always drawn")
        self.assertEqual(scatter.shares([10, 10], 0), [10, 10], "no cap")
        for counts, cap in (([7, 7, 7], 10), ([1000, 1], 10), ([3, 5, 9, 100], 50)):
            takes = scatter.shares(counts, cap)
            self.assertEqual(sum(takes), cap, (counts, cap, takes))
            self.assertTrue(all(0 < t <= c for t, c in zip(takes, counts)), (counts, cap, takes))

    def test_a_sample_is_seeded_and_keeps_the_extremes(self):
        rnd = random.Random(3)
        x = [rnd.gauss(0.0, 1.0) for _ in range(4000)]
        y = [rnd.gauss(5.0, 2.0) for _ in range(4000)]
        for pure in (False, True):
            _num.FORCE_PURE = pure
            try:
                pick = list(scatter.sample_points(x, y, 300, seed=4))
                self.assertEqual(len(pick), 300)
                self.assertEqual(pick, sorted(set(pick)), "ascending, no point twice")
                for values in (x, y):
                    self.assertIn(values.index(min(values)), pick)
                    self.assertIn(values.index(max(values)), pick)
                self.assertEqual(pick, list(scatter.sample_points(x, y, 300, seed=4)), "the same seed: the same sample")
                self.assertNotEqual(pick, list(scatter.sample_points(x, y, 300, seed=5)))
                self.assertEqual(list(scatter.sample_points(x[:10], y[:10], 300)), list(range(10)))
                self.assertEqual(len(scatter.sample_points(x, y, 2)), 2)
                self.assertEqual(len(scatter.sample_points(x, y, 0)), 0)
                third = len([i for i in pick if i < 4000 // 3]) / 300.0
                self.assertAlmostEqual(third, 1 / 3.0, delta=0.1, msg="the sample is spread over the input")
            finally:
                _num.FORCE_PURE = False

    def series(self, sizes, seed=1):
        rnd = random.Random(seed)
        out = []
        for i, n in enumerate(sizes):
            xs = [rnd.gauss(float(i), 1.0) for _ in range(n)]
            ys = [rnd.gauss(float(-i), 1.0) for _ in range(n)]
            out.append(plot.Series("series %d" % i, xs, ys, labels=["p%d" % j for j in range(n)]))
        return out

    def test_a_chart_above_its_cap_draws_a_sample_and_says_so(self):
        series = self.series([6000, 3000, 990, 7, 3])
        whole = self.chart(plot.ScatterChart, (640, 420))
        whole.set_titles("All of them", "x", "y")
        whole.set_data(series=series, fit=True, max_points=0)
        lay = self.draw(whole)
        self.assertIsNone(whole.sampled())
        self.assertEqual([t for t in lay.texts if t.role == "note"], [])
        c = self.chart(plot.ScatterChart, (640, 420))
        c.set_titles("A sample", "x", "y")
        c.set_data(series=series, fit=True, max_points=2000)
        lay = self.draw(c)
        self.assertEqual(c.sampled(), (2000, 10000))
        self.assertEqual([t.text for t in lay.texts if t.role == "note"], ["showing 2,000 of 10,000"])
        said = [s for s in lay.left_out if s.startswith("marks:")]
        self.assertEqual(len(said), 1, lay.left_out)
        self.assertIn("showing 2,000 of 10,000", said[0])
        self.assertEqual(check_chart(c), [])
        self.assertEqual([len(s["x"]) for s in c._series][3:], [7, 3], "a series of a few points keeps them all")
        self.assertEqual(sum(len(s["x"]) for s in c._series), 2000)
        self.assertEqual(c._home_view(), whole._home_view(), "the extremes are kept: the axes are those of all points")
        self.assertEqual(c._fit, whole._fit, "the fit is the fit of all the points")
        again = self.chart(plot.ScatterChart, (640, 420))
        again.set_data(series=series, max_points=2000)
        self.assertEqual([list(s["index"]) for s in again._series], [list(s["index"]) for s in c._series],
                         "the same data: the same sample")
        c.set_note("my own words")
        lay = self.draw(c)
        self.assertEqual([t.text for t in lay.texts if t.role == "note"], ["my own words"])
        self.assertTrue(any(s.startswith("marks:") for s in lay.left_out), "left_out still says it")
        c.clear()
        self.assertIsNone(c.sampled())
        self.assertEqual([t for t in self.draw(c).texts if t.role == "note" and t.text.startswith("showing")], [])

    def test_a_sample_keeps_each_point_s_label_and_place(self):
        series = self.series([3000, 500])
        c = self.chart(plot.ScatterChart, (640, 420))
        c.set_data(series=series, max_points=700)
        self.draw(c)
        for k, s in enumerate(c._series):
            for j in (0, len(s["x"]) // 2, len(s["x"]) - 1):
                idx = int(s["index"][j])
                p = c.point((k, idx))
                self.assertEqual(p["label"], "p%d" % idx)
                self.assertEqual((p["x"], p["y"]), (series[k].x[idx], series[k].y[idx]))

    def test_a_sample_made_in_a_job_is_named_by_the_chart(self):
        series = self.series([6000, 3000, 5])
        for pure in (False, True):
            _num.FORCE_PURE = pure
            try:
                cut, total = scatter.sample_series(series, 900, seed=2)
                self.assertEqual(total, 9005)
                self.assertEqual(sum(len(s.x) for s in cut), 900)
                self.assertEqual([s.name for s in cut], [s.name for s in series])
                self.assertEqual(len(cut[2].x), 5)
                for s, whole in zip(cut, series):
                    self.assertEqual(len(s.labels), len(s.x))
                    j = len(s.x) // 2
                    self.assertEqual(float(s.x[j]), whole.x[int(s.labels[j][1:])], "a label stays with its point")
                    self.assertEqual(min(float(v) for v in s.x), min(whole.x))
                    self.assertEqual(max(float(v) for v in s.y), max(whole.y))
            finally:
                _num.FORCE_PURE = False
        c = self.chart(plot.ScatterChart, (640, 420))
        c.set_titles("From a job", "x", "y")
        c.set_data(series=cut, total=total)
        lay = self.draw(c)
        self.assertEqual(c.sampled(), (900, 9005))
        self.assertEqual([t.text for t in lay.texts if t.role == "note"], ["showing 900 of 9,005"])
        self.assertEqual(check_chart(c), [])
        other = self.chart(plot.ScatterChart, (640, 420), style=style.DEFAULT.with_(sample_text="{shown} / {total}"))
        other.set_data(series=cut, total=total)
        self.assertEqual([t.text for t in self.draw(other).texts if t.role == "note"], ["900 / 9005"])

    def test_the_default_cap_is_the_style_s(self):
        self.assertEqual(style.DEFAULT.point_cap, 400000)
        c = self.chart(plot.ScatterChart, (640, 420), style=style.DEFAULT.with_(point_cap=500))
        xs = [float(i % 97) for i in range(3000)]
        ys = [float(i % 89) for i in range(3000)]
        c.set_data(xs, ys, groups=["ab"[i % 2] for i in range(3000)])
        self.draw(c)
        self.assertEqual(c.sampled(), (500, 3000))
        c.set_data(xs, ys, max_points=0)
        self.draw(c)
        self.assertIsNone(c.sampled())
        if _num.numpy_or_none() is not None:
            self.assertEqual(c.drawn_points, 3000)


class ManyPointsBudget(H.HeadlessCase):
    """Finding 5, the time: 1.1 million points given to a chart on the largest display are drawn
    inside the budget of a draw, because the chart draws its cap of them."""

    SIZE = (2048, 1152)
    SCALE = 1.25
    CANVAS = (2000, 1100)

    def test_1100000_points_are_drawn_inside_the_budget(self):
        np = numpy_or_skip(self)
        n = 1100000
        rs = np.random.RandomState(1)
        x, y = rs.normal(size=n), rs.normal(size=n)
        parts = np.array_split(np.arange(n), 6)
        series = [plot.Series("group_%02d" % (i + 1), x[p], y[p]) for i, p in enumerate(parts)]
        c = self.chart(plot.ScatterChart, self.CANVAS)
        c.set_titles("1.1 million points", "x", "y")
        c.set_data(series=series)
        c.draw_now()
        self.root.update()
        self.assertEqual(c.sampled(), (c.style.point_cap, n))
        self.assertEqual(c.drawn_points, c.style.point_cap)
        self.assertEqual(c.mixed_series, 6)
        self.assertEqual(check_chart(c), [])

        def redraw():
            c.redraw()
            c.draw_now()
            self.root.update()

        def measure():
            best, median = H.best_of(redraw, 5)
            return median, "median of 5 at %dx%d, scale %.2f; best %.1f" % (self.CANVAS + (self.SCALE, best))
        H.measure_budget(self, "1,100,000 points in 6 series, draw + paint of the %s shown"
                         % "{:,}".format(c.style.point_cap), measure, 150.0)


class HistogramCounts(H.HeadlessCase):
    """Finding 3: values are binned as an array, and counts made in a job are taken as they are."""

    def test_the_bins_are_the_same_with_and_without_numpy(self):
        rnd = random.Random(7)
        values = [rnd.gauss(10.0, 3.0) for _ in range(5000)] + [float("nan"), float("inf"), float("-inf")]
        _num.FORCE_PURE = True
        try:
            pure = histogram.histogram_bins(values, 25)
        finally:
            _num.FORCE_PURE = False
        got = histogram.histogram_bins(values, 25)
        self.assertEqual(got[0], pure[0])
        self.assertEqual(sum(got[0]), 5000, "NaN and the infinities are left out")
        self.assertEqual(len(got[1]), 26)
        for a, b in zip(got[1], pure[1]):
            self.assertAlmostEqual(a, b, places=9)
        self.assertTrue(all(type(v) is int for v in got[0]) and all(type(v) is float for v in got[1]),
                        "plain numbers: the result crosses a process boundary and reaches Tk")
        self.assertEqual(histogram.histogram_bins([], 10), ([], []))
        self.assertEqual(histogram.histogram_bins([float("nan")], 10), ([], []))
        self.assertEqual(histogram.histogram_bins([4.0, 4.0, 4.0], 10), ([3], [3.5, 4.5]))
        self.assertEqual(histogram.histogram_bins([1.0, "x", None, 3.0], 2)[0], [1, 1], "a text is no value")
        self.assertEqual(histogram.histogram_bins((v for v in (1.0, 2.0, 3.0, 4.0)), 2)[0], [2, 2])
        self.assertEqual(histogram.histogram_bins([1.0, 2.0], 0)[0], [2], "at least one bin")

    def test_an_array_is_binned_without_a_python_object_per_value(self):
        np = numpy_or_skip(self)
        values = np.random.RandomState(1).normal(size=20000)
        values[::1000] = np.nan
        real = _num.floats

        def refuse(_values):
            raise AssertionError("a list of every value was built")
        _num.floats = refuse
        try:
            counts, edges = histogram.histogram_bins(values, 30)
        finally:
            _num.floats = real
        self.assertEqual(sum(counts), 20000 - 20)
        want = np.histogram(values[np.isfinite(values)], bins=30)
        self.assertEqual(counts, want[0].tolist())

    def test_counts_made_elsewhere_are_shown_as_they_are(self):
        rnd = random.Random(2)
        values = [rnd.gauss(0.0, 1.0) for _ in range(4000)]
        a = self.chart(plot.HistogramChart, (640, 420))
        a.set_titles("Binned by the chart", "value", "Rows")
        a.set_data(values, bins=20, marker=0.5, marker_label="limit")
        lay_a = self.draw(a)
        counts, edges = histogram.histogram_bins(values, 20)       # what a job does
        b = self.chart(plot.HistogramChart, (640, 420))
        b.set_titles("Binned by the chart", "value", "Rows")
        b.set_counts(counts, edges, marker=0.5, marker_label="limit")
        lay_b = self.draw(b)
        self.assertEqual(lay_b.plot, lay_a.plot)
        self.assertEqual([t.text for t in lay_b.tick_labels], [t.text for t in lay_a.tick_labels])
        self.assertEqual(len(b.find_withtag("marks")), len(a.find_withtag("marks")))
        self.assertEqual([b.coords(i) for i in b.find_withtag("marks")], [a.coords(i) for i in a.find_withtag("marks")])
        self.assertEqual(check_chart(b), [])
        for i in (0, 7, 19):
            self.assertEqual(b.point(i), a.point(i))
        self.assertEqual(b.point(3)["total"], 4000)
        tr = b._drawn.tr
        mid = (edges[7] + edges[8]) / 2.0
        self.assertEqual(b.hover_at(float(tr.px(mid)), (tr.y0 + tr.y1) / 2.0), 7)
        self.assertIn("of 4000", b.test_state()["tip"])
        self.assertEqual([e for e in lay_b.texts if e.role == "legend"][0].text, "limit")
        with self.assertRaises(ValueError):
            b.set_counts([1, 2, 3], [0.0, 1.0, 2.0])
        b.set_counts([], [])
        self.assertEqual(self.draw(b).shown, "empty")
        b.set_counts(counts, edges)
        self.assertEqual(self.draw(b).shown, "data")

    def test_600000_values_are_binned_inside_a_frame(self):
        np = numpy_or_skip(self)
        values = np.random.RandomState(1).normal(size=600000)
        c = self.chart(plot.HistogramChart, (640, 420))

        def bins():
            best, median = H.best_of(lambda: histogram.histogram_bins(values, 30), 5)
            return median, "median of 5; best %.1f" % best
        H.measure_budget(self, "600,000 values binned (histogram_bins, an array)", bins, 16.0)
        counts, edges = histogram.histogram_bins(values, 30)

        def hand_over():
            best, median = H.best_of(lambda: c.set_counts(counts, edges), 5)
            return median, "median of 5; best %.2f" % best
        H.measure_budget(self, "the counts of 600,000 values handed to the chart (set_counts)", hand_over, 2.0)
        self.assertEqual(self.draw(c).shown, "data")
        self.assertEqual(c.point(0)["total"], 600000)


if __name__ == "__main__":
    unittest.main()
