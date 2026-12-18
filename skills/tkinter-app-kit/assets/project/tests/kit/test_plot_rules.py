"""`check_chart` both ways: clean charts give nothing, and every rule catches its fault.

A check that only ever ran on correct charts proves nothing: here each rule is shown a layout that
breaks it (a real chart's layout with one thing moved) and must name it.
"""
import copy
import unittest

from tkkit import plot
from tkkit.plot import gallery, rules
from tkkit.plot.core import AxisInfo, ChartLayout, Rect, TextBox
from tkkit.plot.rules import check_chart, check_layout

from . import _b_helper as H


def tearDownModule():
    H.assert_no_window_seen(__name__)


def moved(box, dx=0.0, dy=0.0):
    b = box.bbox
    return box._replace(bbox=Rect(b.x0 + dx, b.y0 + dy, b.x1 + dx, b.y1 + dy))


def retext(lay, role, change, axis=None):
    """A copy of the layout's texts with `change(box)` applied to the first box of `role`."""
    done = [False]

    def one(t):
        if not done[0] and t.role == role and (axis is None or t.axis == axis):
            done[0] = True
            return change(t)
        return t
    lay.texts = [one(t) for t in lay.texts]
    lay.tick_labels = [t for t in lay.texts if t.role == "tick"]
    assert done[0], role
    return lay


class Rules(H.HeadlessCase):
    def clean(self, build=gallery.scatter_groups, size=(640, 420)):
        c = self.chart(build, size)
        if build is gallery.scatter_groups:
            c.set_titles(caption="n = 240")
        lay = self.draw(c)
        self.assertEqual(check_chart(c), [], build.__name__)
        return c, copy.deepcopy(lay)

    def caught(self, chart, broken, rule, count=None):
        chart.layout = lambda: broken           # the monkeypatched, broken layout
        try:
            got = check_chart(chart)
        finally:
            del chart.layout
        names = [line.split(":", 1)[0] for line in got]
        self.assertIn(rule, names, "the rule %r did not catch its fault; reported: %r" % (rule, got))
        if count is not None:
            self.assertEqual(names.count(rule), count, got)
        self.assertEqual(check_chart(chart), [], "the chart itself is still clean")
        return got

    def test_clean_charts_give_nothing(self):
        for page, name, build in gallery.variants():
            c = self.chart(build, (640, 420))
            self.draw(c)
            self.assertEqual(check_chart(c), [], "%s / %s" % (page, name))
            self.assertEqual(check_layout(c.layout()), [])
            rules.assert_clean(self, c, name)
            c.destroy()

    def test_band_over_plot(self):
        c, lay = self.clean()
        p = lay.plot
        lay.legend = Rect(p.x1 - 120, p.y0 + 10, p.x1 - 10, p.y0 + 70)
        got = self.caught(c, lay, "band over plot", 1)
        self.assertIn("legend", got[0])
        c, lay = self.clean(gallery.heatmap_small)
        lay.colorbar = Rect(lay.plot.x1 - 30, lay.plot.y0, lay.plot.x1 - 10, lay.plot.y1)
        self.caught(c, lay, "band over plot")
        c, lay = self.clean(gallery.state_busy)
        lay.busy = Rect(lay.plot.x0, lay.plot.y0 + 20, lay.plot.x1, lay.plot.y0 + 23)
        self.caught(c, lay, "band over plot")

    def test_text_over_plot(self):
        c, lay = self.clean()
        p = lay.plot
        retext(lay, "legend", lambda t: t._replace(bbox=Rect(p.x0 + 20, p.y0 + 20, p.x0 + 80, p.y0 + 34)))
        self.caught(c, lay, "text over plot", 1)
        c, lay = self.clean()
        retext(lay, "caption", lambda t: moved(t, 60, -(t.bbox.y0 - p.y1 + 30)))
        self.caught(c, lay, "text over plot")
        c, lay = self.clean(gallery.state_message)
        self.assertTrue([t for t in lay.texts if t.role == "message" and t.bbox.intersects(lay.plot)],
                        "the message stands in the plot's place and is allowed there")

    def test_tick_labels_overlap(self):
        c, lay = self.clean()
        xs = [t for t in lay.tick_labels if t.axis == "x"]
        retext(lay, "tick", lambda t: t._replace(bbox=xs[1].bbox), axis="x")
        got = self.caught(c, lay, "tick labels overlap", 1)
        self.assertIn("x axis", got[0])
        c, lay = self.clean(gallery.heatmap_small)
        bar = [t for t in lay.tick_labels if t.axis == "colorbar"]
        retext(lay, "tick", lambda t: moved(t, 0, bar[1].bbox.y0 - t.bbox.y0 + 3), axis="colorbar")
        self.caught(c, lay, "tick labels overlap")

    def test_text_and_band_outside_canvas(self):
        c, lay = self.clean()
        retext(lay, "title", lambda t: t._replace(bbox=Rect(500, 8, 700, 23)))
        self.caught(c, lay, "text outside canvas", 1)
        c, lay = self.clean()
        retext(lay, "tick", lambda t: moved(t, 0, 420 - t.bbox.y0 - 4), axis="x")
        self.caught(c, lay, "text outside canvas")
        c, lay = self.clean()
        lay.legend = Rect(lay.legend.x0, lay.legend.y0, 660, lay.legend.y1)
        self.caught(c, lay, "band outside canvas", 1)
        c, lay = self.clean()
        lay.plot = Rect(lay.plot.x0, lay.plot.y0, lay.plot.x1, 430)
        self.caught(c, lay, "band outside canvas")

    def test_plot_too_small_and_silent_drops(self):
        c, lay = self.clean()
        lay.plot = Rect(lay.plot.x0, lay.plot.y0, lay.plot.x0 + 60, lay.plot.y1)
        self.caught(c, lay, "plot too small", 1)
        c, lay = self.clean()
        lay.too_small, lay.left_out = True, []
        self.caught(c, lay, "silent drop", 1)
        c, lay = self.clean()
        lay.legend_shown = lay.legend_total - 1
        self.caught(c, lay, "silent drop", 1)
        lay.left_out = ["legend entries: 3 of 4 shown, +1 more"]
        c.layout = lambda: lay
        self.assertEqual(check_chart(c), [], "said in left_out, it is not silent")
        del c.layout

    def test_too_few_ticks(self):
        c, lay = self.clean()
        lay.axes["y"] = lay.axes["y"]._replace(ticks=2)
        lay.grid["y"] = 2
        got = self.caught(c, lay, "too few ticks", 1)
        self.assertIn("y axis", got[0])
        c, lay = self.clean()
        lay.axes["x"] = AxisInfo("numeric", 3, 10 ** 6, 400.0, 9.0)
        lay.grid["x"] = 3
        self.caught(c, lay, "too few ticks", 1)
        c, lay = self.clean(gallery.bar_few)
        lay.axes["x"] = lay.axes["x"]._replace(ticks=1)
        self.caught(c, lay, "too few ticks", 1)
        lay.axes["x"] = AxisInfo("category", 2, 2, 300.0)
        c.layout = lambda: lay
        self.assertEqual(check_chart(c), [], "two categories cannot have three labels")
        del c.layout

    def test_cut_without_ellipsis(self):
        c, lay = self.clean()
        retext(lay, "x_title", lambda t: t._replace(text="Refer", full="Reference (unit)"))
        self.caught(c, lay, "cut without ellipsis", 1)
        c, lay = self.clean()
        retext(lay, "x_title", lambda t: t._replace(text="Refer…", full="Reference (unit)"))
        c.layout = lambda: lay
        self.assertEqual(check_chart(c), [])
        del c.layout

    def test_title_far_from_plot(self):
        c, lay = self.clean(gallery.scatter_parity, (640, 760))     # a square plot: room under it
        retext(lay, "x_title", lambda t: moved(t, 0, 90))
        got = self.caught(c, lay, "title far from plot", 1)
        self.assertIn("x axis title", got[0])
        c, lay = self.clean()
        retext(lay, "y_title", lambda t: moved(t, -30, 0))
        lay.plot = Rect(lay.plot.x0 + 60, lay.plot.y0, lay.plot.x1, lay.plot.y1)
        lay.tick_labels = [moved(t, 60, 0) if t.axis == "y" else t for t in lay.tick_labels]
        lay.texts = [moved(t, 60, 0) if (t.role == "tick" and t.axis == "y") else t for t in lay.texts]
        self.assertIn("y axis title", " ".join(self.caught(c, lay, "title far from plot")))
        c, lay = self.clean()
        retext(lay, "x_title", lambda t: moved(t, 70, 0))
        self.assertIn("centred", " ".join(self.caught(c, lay, "title far from plot")))
        c, lay = self.clean()
        lay.plot = Rect(lay.plot.x0, lay.plot.y0 + 90, lay.plot.x1, lay.plot.y1)
        lay.tick_labels, lay.texts = [], [t for t in lay.texts if t.role == "title"]
        lay.y_axis = lay.legend = None
        lay.axes, lay.grid = {}, {}
        self.caught(c, lay, "title far from plot", 1)
        c, lay = self.clean(gallery.state_busy)
        lay.busy = Rect(lay.busy.x0, lay.busy.y0 - 12, lay.busy.x1, lay.busy.y1 - 12)
        self.assertIn("busy line", " ".join(self.caught(c, lay, "title far from plot")))

    def test_grid_font_colours_and_gaps(self):
        c, lay = self.clean()
        lay.grid["y"] = lay.axes["y"].ticks - 2
        self.caught(c, lay, "grid not at ticks", 1)
        c, lay = self.clean()
        lay.font_family = "Times New Roman"
        self.caught(c, lay, "font family", 1)
        lay.font_asked = lay.font_family = "TkDefaultFont"
        self.caught(c, lay, "font family", 1)
        c, lay = self.clean(gallery.heatmap_small)
        lay.shaded = True
        self.caught(c, lay, "value colours shaded", 1)
        c, lay = self.clean(gallery.bar_few)
        self.assertGreater(lay.mark_gap, 1.0)
        lay.mark_gap = 0.0
        self.caught(c, lay, "marks touch", 1)
        c, lay = self.clean(gallery.bar_600)
        self.assertLess(lay.mark_slot, 4.0, "bars a pixel or two wide fill their slots: one outline")
        c, lay = self.clean(gallery.box_many)
        self.assertGreaterEqual(lay.mark_gap, 0.3 * lay.mark_slot)

    def test_every_rule_is_exercised_here(self):
        import inspect
        source = inspect.getsource(Rules)
        for rule in rules.RULES:
            self.assertIn('"%s"' % rule, source, "no test shows the rule %r a fault" % rule)
        self.assertEqual(len(rules.RULES), 14)
        for rule in rules.RULES:
            self.assertIn(rule, rules.__doc__)

    def test_anything_with_a_layout_can_be_checked(self):
        class Fake(object):
            def layout(self):
                lay = ChartLayout(size=(300, 200), shown="data", plot=Rect(40, 20, 280, 160), min_plot=(96.0, 64.0))
                lay.texts = [TextBox("legend", "inside", "inside", Rect(100, 50, 150, 64))]
                return lay
        got = check_chart(Fake())
        self.assertEqual([g.split(":")[0] for g in got], ["text over plot"])
        self.assertRaises(AssertionError, rules.assert_clean, self, Fake(), "fake")
        self.assertEqual(check_layout(ChartLayout(size=(300, 200), plot=Rect(40, 20, 280, 160), min_plot=(96.0, 64.0))),
                         [])

    def test_a_real_chart_that_breaks_a_rule_is_caught(self):
        """Not a doctored layout: a chart subclass that really draws its legend into the plot."""
        class Inside(plot.ScatterChart):
            def _place_legend(self, plan, entries, lp, x, y, column_major):
                r = plan.rect
                return plot.ScatterChart._place_legend(self, plan, entries, lp, r.x1 - lp["width"] - 4, r.y0 + 4,
                                                       column_major)
        c = self.chart(Inside, (640, 420))
        c.set_data([1, 2, 3, 4], [2, 1, 4, 3], groups=["a", "a", "b", "b"])
        self.draw(c)
        names = set(line.split(":")[0] for line in check_chart(c))
        self.assertEqual(names, set(["band over plot", "text over plot"]))


if __name__ == "__main__":
    unittest.main()
