"""Reserved bands: a chart that was told what room to keep has one plot rectangle, whatever it shows.

The defect behind these tests: between "empty" and "loaded" the plot rectangle of a chart went
from (83, 230, 563, 342) to (94, 252, 386, 294), because the legend, the title and the tick labels
took their room only when they had something to show. A panel around the chart kept its box, and
the picture inside it jumped all the same.

`chart.reserve()` fixes the bands. Every chart kind is taken through no data, one series, twelve
series with the longest names, a message, an error and busy, at two sizes and at 100 % and 125 %:
the plot rectangle is the same pixels in all of them, the chart rules hold in all of them, and
what does not fit its band is cut inside the band (an ellipsis with the whole text in the hover,
"+N more"), never by taking room from the plot.
"""
import random
import unittest

from tkkit import plot
from tkkit.plot import _num
from tkkit.plot.core import GIVE_WAY, RESERVE_DEFAULTS
from tkkit.plot.rules import check_chart
from tkkit.plot.style import ELLIPSIS

from . import _b_helper as H

LONG = "a group whose name is far longer than any band beside a plot could ever hold, number %02d"
SIZES = ((640, 420), (1100, 700))
SCALES = (1.0, 1.25)
TOL = 1.0


def tearDownModule():
    H.assert_no_window_seen(__name__)


def cloud(n, seed=1, scale=1.0):
    rnd = random.Random(seed)
    xs = [rnd.gauss(50.0, 15.0) * scale for _ in range(n)]
    return xs, [0.8 * x + rnd.gauss(8.0, 6.0) * scale for x in xs]


# ---------------------------------------------------------------- the states of every chart kind
# each: (name of the state, a function that puts the chart in it)

def scatter_states():
    x1, y1 = cloud(1)
    x, y = cloud(360)
    big_x, big_y = cloud(200, 3, 12345.678)
    return [("one point", lambda c: c.set_data(x1, y1, name="one")),
            ("one series", lambda c: c.set_data(x, y, name="held out", fit=True)),
            ("twelve series, long names", lambda c: c.set_data(x, y, groups=[LONG % (i % 12) for i in range(360)],
                                                                 fit=True)),
            ("large values", lambda c: c.set_data(big_x, big_y, name="large")),
            ("5,000 points", lambda c: c.set_data(*cloud(5000), groups=["abc"[i % 3] for i in range(5000)]))]


def line_states():
    return [("one series", lambda c: c.set_data([plot.Series("one", y=[3.0, 1.0, 2.0, 5.0])])),
            ("twelve series, long names", lambda c: c.set_data(
                [plot.Series(LONG % i, y=[float((i * j) % 7) for j in range(40)]) for i in range(12)])),
            ("large values", lambda c: c.set_data([plot.Series("large", y=[1.0e5 + 0.001 * j for j in range(9)])])),
            ("categories", lambda c: c.set_data({"a": [1.0, 2.0, 3.0]}, categories=[LONG % i for i in range(3)]))]


def bar_states():
    names = [LONG % i for i in range(12)]
    return [("one bar", lambda c: c.set_data(["only"], [3.0])),
            ("twelve series, long names", lambda c: c.set_data(
                ["first", "second", "third"], [[float(i + j) for j in range(3)] for i in range(12)],
                series_names=names)),
            ("twelve categories, long names", lambda c: c.set_data(names, [float(i) - 4.5 for i in range(12)])),
            ("horizontal, long names", lambda c: c.set_data(names, [float(i) * 1000.0 for i in range(12)],
                                                              horizontal=True))]


def box_states():
    rnd = random.Random(5)
    return [("one box", lambda c: c.set_data(["only"], [[1.0, 2.0, 3.0, 4.0, 9.0]])),
            ("twelve boxes, long names", lambda c: c.set_data(
                [LONG % i for i in range(12)], [[rnd.gauss(i * 1000.0, 300.0) for _ in range(40)] for i in range(12)]))]


def histogram_states():
    rnd = random.Random(6)
    values = [rnd.gauss(0.0, 1.0) for _ in range(3000)]
    return [("one value", lambda c: c.set_data([4.0])),
            ("values", lambda c: c.set_data(values, bins=30)),
            ("a marker with a long name", lambda c: c.set_data(values, bins=30, marker=0.3, marker_label=LONG % 1)),
            ("counts of 600,000", lambda c: c.set_counts([20000 * (1 + i % 5) for i in range(30)],
                                                          [float(i) for i in range(31)]))]


def heatmap_states():
    return [("one cell", lambda c: c.set_data([[1.0]])),
            ("a colour bar", lambda c: c.set_data([[float(r * col) for col in range(8)] for r in range(6)],
                                                   colorbar_title="value")),
            ("twelve rows, long names, a long colour bar title", lambda c: c.set_data(
                [[float(r * col) * 12345.678 for col in range(5)] for r in range(12)],
                rows=[LONG % i for i in range(12)], cols=[LONG % i for i in range(5)],
                colorbar_title="a colour bar title that is far too long for its band")),
            ("diverging", lambda c: c.set_data([[-3.0, 0.0], [1.5, 2.5]], cmap="diverging", center=0.0))]


KINDS = [("scatter", plot.ScatterChart, scatter_states, {}),
         ("scatter, legend under", plot.ScatterChart, scatter_states, {"legend": "bottom", "legend_lines": 2}),
         ("line", plot.LineChart, line_states, {}),
         ("bar", plot.BarChart, bar_states, {"y_tick_chars": 12}),
         ("box", plot.BoxChart, box_states, {"legend": "none"}),
         ("histogram", plot.HistogramChart, histogram_states, {"legend": "bottom", "legend_lines": 1}),
         ("heatmap", plot.HeatmapChart, heatmap_states, {})]


def inside(box, band, tol=TOL + 1.0):
    return box.within(band, tol)


class ReservedBands(H.HeadlessCase):
    """Finding 2: with reserved bands the plot rectangle is one pixel rectangle in every state."""

    SIZE = (1280, 775)

    def through_states(self, kind, cls, states, options, size, scale, reserve=True):
        """{state: layout} of a chart of `cls` taken through every state at one size and scale."""
        c = self.chart(cls, size, scale)
        c.set_titles("A chart that keeps its plot", "The x axis (unit)", "The y axis (unit)")
        if reserve:
            c.reserve(**options)
        seen = []

        def record(state):
            c.draw_now()
            lay = c.layout()
            what = "%s / %s at %d x %d, scale %.2f" % ((kind, state) + tuple(size) + (scale,))
            self.assertEqual(check_chart(c), [], what)
            self.assertFalse(lay.too_small, what)
            seen.append((state, lay))
        record("empty")
        for state, put in states():
            put(c)
            record(state)
            self.assertEqual(seen[-1][1].shown, "data", state)
        c.set_note("showing 2,000 of 10,000")
        record("a note")
        c.set_busy(True, "Reading the next file of the folder")
        record("busy")
        c.set_busy(False)
        c.show_message("Select a group on the left to see its series")
        record("a message")
        c.show_message("Could not read the file: it has no column named value", "error")
        record("an error")
        c.clear_message()
        c.set_titles(title="A title that is much longer than the row it is written in can hold, at any of the sizes",
                     x="An x axis title that is much longer than the plot is wide, whatever the plot shows today",
                     y="A y axis title that is much longer than the plot is high, whatever it shows")
        record("the longest titles")
        c.set_titles(title="", x="", y="")
        record("no titles")
        c.clear()
        record("empty again")
        self._charts.remove(c)
        c.destroy()
        return seen

    def test_the_plot_is_the_same_rectangle_in_every_state(self):
        for kind, cls, states, options in KINDS:
            for size in SIZES:
                for scale in SCALES:
                    seen = self.through_states(kind, cls, states, options, size, scale)
                    first = seen[0][1]
                    self.assertTrue(first.reserved, kind)
                    for state, lay in seen:
                        self.assertEqual(tuple(lay.plot), tuple(first.plot),
                                         "%s at %d x %d, scale %.2f: the plot of %r is not the plot of 'empty'"
                                         % ((kind,) + tuple(size) + (scale, state)))
                        self.assertEqual(lay.reserved, first.reserved, (kind, state))

    def test_without_reserve_the_same_states_move_the_plot(self):
        """The states above do move a chart that reserves nothing: the test above can see."""
        for kind, cls, states, options in KINDS[:1] + KINDS[5:]:
            seen = self.through_states(kind, cls, states, options, SIZES[0], 1.0, reserve=False)
            self.assertGreater(len(set(tuple(lay.plot) for _, lay in seen)), 1, kind)
            self.assertEqual([lay.reserved for _, lay in seen if lay.reserved], [], kind)

    def test_what_is_drawn_stays_inside_its_band(self):
        for kind, cls, states, options in KINDS:
            for scale in SCALES:
                for state, lay in self.through_states(kind, cls, states, options, SIZES[0], scale):
                    what = "%s / %s at scale %.2f" % (kind, state, scale)
                    rooms = lay.reserved
                    for band in rooms.values():
                        self.assertFalse(band.intersects(lay.plot, TOL), what)
                    for t in lay.texts:
                        if t.role == "tick" and t.axis == "y":
                            self.assertGreaterEqual(t.bbox.x0, rooms["y_ticks"].x0 - TOL - 1.0, (what, t.text))
                            self.assertLessEqual(t.bbox.x1, rooms["y_ticks"].x1 + TOL + 1.0, (what, t.text))
                        elif t.role == "tick" and t.axis == "colorbar":
                            self.assertLessEqual(t.bbox.x1, rooms["colorbar"].x1 + TOL + 1.0, (what, t.text))
                        elif t.role in ("legend", "legend_more"):
                            self.assertTrue(inside(t.bbox, rooms["legend"]), (what, t.text, tuple(t.bbox),
                                                                              tuple(rooms["legend"])))
                        elif t.role == "colorbar_title":
                            self.assertLessEqual(t.bbox.x1, rooms["colorbar"].x1 + TOL + 1.0, (what, t.text))
                        elif t.role in ("title", "note", "busy"):
                            self.assertTrue(inside(t.bbox, rooms["title"]), (what, t.text))
                        elif t.role == "x_title":
                            self.assertTrue(inside(t.bbox, rooms["x_title"]), (what, t.text))
                    if lay.legend is not None:
                        self.assertTrue(inside(lay.legend, rooms["legend"]), what)
                    if lay.colorbar is not None:
                        self.assertLessEqual(lay.colorbar.x1, rooms["colorbar"].x1 + TOL, what)

    def test_long_names_are_cut_in_the_legend_and_the_hover_shows_them_whole(self):
        for position in ("right", "bottom"):
            c = self.chart(plot.ScatterChart, (640, 420))
            c.reserve(legend=position, legend_lines=2)
            x, y = cloud(360)
            c.set_data(x, y, groups=[LONG % (i % 12) for i in range(360)])
            c.draw_now()
            lay = c.layout()
            names = [t for t in lay.texts if t.role == "legend"]
            self.assertGreater(len(names), 0, position)
            for t in names:
                self.assertIn(ELLIPSIS, t.text)
                self.assertEqual(t.full, LONG % int(t.full[-2:]))
            self.assertEqual(len(set(t.text for t in names)), len(names),
                             "names that differ only at their end are cut where they still read apart: %r"
                             % [t.text for t in names][:3])
            more = [t for t in lay.texts if t.role == "legend_more"]
            if lay.legend_shown < 12:
                self.assertEqual([t.text for t in more], ["+%d more" % (12 - lay.legend_shown)])
                self.assertTrue(any(s.startswith("legend entries:") for s in lay.left_out), lay.left_out)
            if position == "bottom":
                self.assertEqual((lay.legend_shown, [t.text for t in more]), (5, ["+7 more"]),
                                 "two rows of three cells: five names and what is left")
                self.assertLessEqual(lay.legend.height, lay.reserved["legend"].height + TOL)
            b = names[0].bbox
            c.hover_at((b.x0 + b.x1) / 2.0, (b.y0 + b.y1) / 2.0)
            self.assertEqual(c.test_state()["tip"], names[0].full, "the hover over a cut name shows it whole")
            self.assertEqual(check_chart(c), [])

    def test_short_names_use_the_band_they_have(self):
        c = self.chart(plot.ScatterChart, (640, 420))
        c.reserve()
        x, y = cloud(240)
        c.set_data(x, y, groups=["g%02d" % (i % 24) for i in range(240)])
        c.draw_now()
        lay = c.layout()
        self.assertEqual(lay.legend_shown, 24, "24 short names: columns inside the reserved band, none left out")
        self.assertTrue(lay.legend.within(lay.reserved["legend"], TOL + 1.0))

    def test_a_tick_label_wider_than_its_room_is_cut_and_never_reads_like_another(self):
        c = self.chart(plot.LineChart, (640, 420))
        c.reserve(y_tick_chars=6)
        c.set_data([plot.Series("drift", y=[123456.7891 + 0.0001 * j for j in range(6)])])
        c.draw_now()
        lay = c.layout()
        labels = [t for t in lay.tick_labels if t.axis == "y"]
        self.assertGreaterEqual(len(labels), 3)
        self.assertEqual(len(set(t.text for t in labels)), len(labels), [t.text for t in labels])
        for t in labels:
            self.assertIn(ELLIPSIS, t.text)
            self.assertTrue(t.full.startswith("123456.78"), t.full)
            self.assertLessEqual(t.bbox.width, lay.reserved["y_ticks"].width + TOL)
        b = labels[0].bbox
        c.hover_at((b.x0 + b.x1) / 2.0, (b.y0 + b.y1) / 2.0)
        self.assertEqual(c.test_state()["tip"], labels[0].full)
        self.assertEqual(check_chart(c), [])
        c.reserve(y_tick_chars=12)
        c.draw_now()
        self.assertEqual([t.text for t in c.layout().tick_labels if t.axis == "y" and ELLIPSIS in t.text], [])
        wide = self.chart(plot.ScatterChart, (640, 420))
        wide.reserve()
        wide.set_data([0.0, 1.0, 2.0], [-0.00125, 0.0, 123456.5])
        wide.draw_now()
        self.assertEqual([t.text for t in wide.layout().tick_labels if ELLIPSIS in t.text], [],
                         "the default room holds what the tick formats usually write")

    def test_caption_lines_are_reserved_and_no_more_are_drawn(self):
        c = self.chart(plot.ScatterChart, (640, 420))
        c.reserve(caption_lines=2, legend="none")
        empty = c.layout()
        self.assertIn("caption", empty.reserved)
        c.set_titles(caption="first line\nsecond line\nthird line")
        x, y = cloud(60)
        c.set_data(x, y, fit=True, identity=True, square=False)
        c.draw_now()
        lay = c.layout()
        self.assertEqual(lay.plot, empty.plot)
        self.assertEqual([t.text for t in lay.texts if t.role == "caption"], ["first line", "second line"])
        self.assertTrue(any(s.startswith("caption: 2 of 4 lines shown (the chart reserves 2)") for s in lay.left_out),
                        lay.left_out)
        self.assertTrue(lay.caption.within(lay.reserved["caption"], TOL + 1.0))
        none = self.chart(plot.ScatterChart, (640, 420))
        none.reserve()
        none.set_titles(caption="a caption with no line reserved")
        none.set_data(x, y)
        none.draw_now()
        lay = none.layout()
        self.assertEqual([t for t in lay.texts if t.role == "caption"], [])
        self.assertTrue(any(s.startswith("caption: 0 of 1 lines shown") for s in lay.left_out), lay.left_out)

    def test_a_band_that_is_not_reserved_is_said(self):
        c = self.chart(plot.HeatmapChart, (640, 420))
        c.reserve(title=False, x_title=False, y_title=False, colorbar=False)
        empty = c.layout()
        c.set_titles("A title", "x", "y")
        c.set_note("a note")
        c.set_data([[1.0, 2.0], [3.0, 4.0]])
        c.draw_now()
        lay = c.layout()
        self.assertEqual(lay.plot, empty.plot)
        self.assertEqual(sorted(set(t.role for t in lay.texts)), ["tick"])
        for what in ("title:", "x axis title:", "y axis title:", "note:", "colour bar:"):
            self.assertTrue(any(s.startswith(what) for s in lay.left_out), (what, lay.left_out))
        self.assertTrue(lay.value_coded)
        self.assertEqual(check_chart(c), [])

    def test_a_square_plot_can_be_reserved(self):
        c = self.chart(plot.ScatterChart, (640, 420))
        c.reserve(square=True, legend="bottom", legend_lines=1)
        empty = c.layout()
        self.assertEqual(empty.plot.width, empty.plot.height)
        x, y = cloud(120, 2)
        c.set_data(x, y, name="held out", identity=True)
        c.draw_now()
        self.assertEqual(c.layout().plot, empty.plot)
        loose = self.chart(plot.ScatterChart, (640, 420))
        loose.reserve(legend="bottom", legend_lines=1)
        before = loose.layout().plot
        loose.set_data(x, y, name="held out", identity=True)
        loose.draw_now()
        self.assertNotEqual(loose.layout().plot, before, "square None follows the data, as the text says")

    def test_bands_give_way_by_the_canvas_size_alone(self):
        """Too little room: whole bands give way in the old order, the same ones with and
        without data, so the plot still does not move."""
        x, y = cloud(360)
        met = set()
        for w, h in ((640, 420), (420, 300), (330, 230), (300, 190), (260, 170), (220, 140), (200, 120), (150, 100)):
            c = self.chart(plot.ScatterChart, (w, h))
            c.set_titles("A chart", "x axis", "y axis")
            c.reserve(caption_lines=1)
            empty = c.layout()
            c.set_data(x, y, groups=[LONG % (i % 12) for i in range(360)], fit=True)
            c.draw_now()
            lay = c.layout()
            what = "%d x %d" % (w, h)
            self.assertEqual(lay.gave_way, empty.gave_way, what)
            self.assertEqual(tuple(lay.plot), tuple(empty.plot), what)
            gone = [n for n in lay.gave_way if n != "plot"]
            self.assertEqual(gone, [n for n in GIVE_WAY if n in gone], what)
            self.assertNotIn("legend entries", gone, "a reserved legend is not made smaller: it gives way whole")
            self.assertEqual(lay.too_small, empty.too_small, what)
            self.assertEqual(check_chart(c), [], what)
            met.add(len(gone))
            self._charts.remove(c)
            c.destroy()
        self.assertGreaterEqual(len(met), 4, "several levels of giving way were met: %r" % (met,))

    def test_min_size_of_a_reserved_chart_is_the_same_with_and_without_data(self):
        c = self.chart(plot.ScatterChart, (640, 420))
        c.set_titles("A chart", "x axis", "y axis")
        c.reserve()
        empty = c.min_size()
        x, y = cloud(360)
        c.set_data(x, y, groups=[LONG % (i % 12) for i in range(360)])
        self.assertEqual(c.min_size(), empty)
        c.place(x=0, y=0, width=empty[0], height=empty[1])
        lay = self.draw(c)
        self.assertEqual(lay.gave_way, [])
        self.assertFalse(lay.too_small)
        self.assertEqual(check_chart(c), [])

    def test_reserve_is_said_once_and_can_be_taken_back(self):
        c = self.chart(plot.ScatterChart, (640, 420))
        self.assertIsNone(c.reserved())
        self.assertFalse(c.test_state()["reserved"])
        bare = c.layout().plot
        c.reserve()
        kept = c.reserved()
        self.assertEqual(kept["legend"], "right")
        for key, value in RESERVE_DEFAULTS.items():
            self.assertEqual(kept[key], value, key)
        c.reserve(y_tick_chars=10)
        self.assertEqual((c.reserved()["y_tick_chars"], c.reserved()["title"]), (10, True), "a second call adds")
        c.reserve(legend="bottom")
        self.assertEqual((c.reserved()["legend"], c.test_state()["legend"]), ("bottom", "bottom"))
        with self.assertRaises(ValueError):
            c.reserve(legend="inside")
        c.reserve(False)
        self.assertIsNone(c.reserved())
        c.set_legend("right")
        self.assertEqual(c.layout().plot, bare)
        made = plot.ScatterChart(self.root, scale=1.0, reserve=True)
        self._charts.append(made)
        self.assertEqual(made.reserved()["y_tick_chars"], RESERVE_DEFAULTS["y_tick_chars"])
        told = plot.HeatmapChart(self.root, scale=1.0, reserve={"y_tick_chars": 20, "legend": "none"})
        self._charts.append(told)
        self.assertEqual((told.reserved()["y_tick_chars"], told.reserved()["colorbar"], told.reserved()["legend"]),
                         (20, True, "none"), "the heat map reserves its colour bar unless told otherwise")
        plain = plot.BarChart(self.root, scale=1.0)
        self._charts.append(plain)
        self.assertIsNone(plain.reserved(), "a bare chart keeps bands that follow its content")

    def test_a_million_points_and_none_have_one_plot(self):
        np = _num.numpy_or_none()
        if np is None:
            self.skipTest("numpy is not installed")
        for scale in SCALES:
            c = self.chart(plot.ScatterChart, (1100, 700), scale)
            c.set_titles("A million points", "x", "y")
            c.reserve()
            empty = c.layout().plot
            rs = np.random.RandomState(1)
            x, y = rs.normal(0.0, 1.0, 1000000), rs.normal(0.0, 1000.0, 1000000)
            c.set_data(series=[plot.Series("first half", x[:500000], y[:500000]),
                               plot.Series("second half", x[500000:], y[500000:])])
            c.draw_now()
            lay = c.layout()
            self.assertEqual(lay.plot, empty)
            self.assertEqual(c.sampled(), (c.style.point_cap, 1000000))
            self.assertEqual([t.text for t in lay.texts if t.role == "note"], ["showing 400,000 of 1,000,000"],
                             "the chart's own note has its place in the reserved title row")
            self.assertEqual(check_chart(c), [])
            c.set_data([1.0], [1.0], name="one")
            c.draw_now()
            self.assertEqual(c.layout().plot, empty)


if __name__ == "__main__":
    unittest.main()
