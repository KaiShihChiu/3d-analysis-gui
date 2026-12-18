"""Where a chart puts things: bands around the plot, sizes from tokens, ticks, "Too small", the
give-way order, the minimum size, the busy state and the message states.

Each test here is a defect that was once found by a person looking at a picture: a legend over the
points, text that grew with the canvas, labels over each other, a plot with no grid left, a chart
that silently dropped its legend, an axis title far from its axis.
"""
import random
import tkinter.font as tkfont
import unittest

from tkkit import plot
from tkkit.plot import gallery, style
from tkkit.plot.core import GIVE_WAY, Rect
from tkkit.plot.rules import check_chart

from . import _b_helper as H

TOL = 3.0       # Tk's bbox of a text reaches a pixel or two past the measured width


def tearDownModule():
    H.assert_no_window_seen(__name__)


def cloud(n, seed=1, slope=0.8):
    rnd = random.Random(seed)
    xs = [rnd.gauss(50.0, 15.0) for _ in range(n)]
    return xs, [slope * x + rnd.gauss(8.0, 6.0) for x in xs]


def titled_scatter(case, size=(640, 420), legend="right", scale=None, n=90):
    c = case.chart(plot.ScatterChart, size, scale)
    xs, ys = cloud(n)
    c.set_titles("Measured against reference", "Reference (unit)", "Measured (unit)", "n = %d" % n)
    c.set_data(xs, ys, groups=["abc"[i % 3] for i in range(n)], fit=True)
    c.set_legend(legend)
    return c


def item_font(chart, item):
    return tkfont.Font(root=chart, name=chart.itemcget(item, "font"), exists=True).actual()


def item_px(chart, item):
    """The pixel size a text item's font was made with (Tk holds pixel sizes as negative numbers)."""
    return -int(tkfont.Font(root=chart, name=chart.itemcget(item, "font"), exists=True).cget("size"))


def item_box(chart, item):
    return Rect(*[float(v) for v in chart.bbox(item)])


class Bands(H.HeadlessCase):
    """Guarantee 1: nothing lies over the plot."""

    def test_legend_right_bottom_none(self):
        for size in ((320, 260), (480, 360), (640, 420), (1000, 600)):
            for pos in ("right", "bottom", "none"):
                c = titled_scatter(self, size, pos)
                lay = self.draw(c)
                what = "%s at %dx%d" % (pos, size[0], size[1])
                self.assertEqual(check_chart(c), [], what)
                self.assertEqual(lay.legend_position, pos)
                if pos == "none":
                    self.assertIsNone(lay.legend, what)
                    self.assertTrue(any("fit: y =" in t.text for t in lay.texts if t.role == "caption"),
                                    "with the legend off the caption names the fitted line: %s" % what)
                elif lay.legend is not None:
                    if pos == "right":
                        self.assertGreaterEqual(lay.legend.x0, lay.plot.x1, what)
                    else:
                        self.assertGreaterEqual(lay.legend.y0, lay.plot.y1, what)
                    self.assertFalse(lay.legend.intersects(lay.plot), what)
                else:
                    self.assertIn("legend", lay.gave_way, "a legend that is not drawn is named: %s" % what)
                c.destroy()

    def test_an_unknown_position_is_refused(self):
        c = self.chart(plot.ScatterChart)
        self.assertRaises(ValueError, c.set_legend, "inside")
        self.assertRaises(ValueError, c.set_legend, "top")

    def test_no_canvas_item_but_marks_in_the_plot(self):
        """Read from the canvas itself: texts, legend swatches and the colour bar lie outside."""
        for build in (gallery.scatter_groups, gallery.line_bottom, gallery.heatmap_small, gallery.histogram_marker,
                      gallery.bar_grouped, gallery.state_busy):
            c = self.chart(build, (560, 380))
            lay = self.draw(c)
            inner = Rect(lay.plot.x0 + TOL, lay.plot.y0 + TOL, lay.plot.x1 - TOL, lay.plot.y1 - TOL)
            for tag in ("text", "legend", "colorbar", "busy"):
                for item in c.find_withtag(tag):
                    self.assertFalse(item_box(c, item).intersects(inner),
                                     "%s: a %s item %s lies in the plot %s" % (build.__name__, tag, c.bbox(item),
                                                                               tuple(lay.plot)))
            self.assertTrue(c.find_withtag("marks"), build.__name__)
            c.destroy()

    def test_layout_is_what_is_on_the_canvas(self):
        """`layout()` is the picture: every text item has its TextBox, same text, same place."""
        for build in (gallery.scatter_groups, gallery.line_categories, gallery.heatmap_small,
                      gallery.state_long_texts, gallery.state_error):
            c = self.chart(build, (600, 400))
            lay = self.draw(c)
            items = sorted(c.find_withtag("text"))
            self.assertEqual(len(items), len(lay.texts), build.__name__)
            for item, box in zip(items, lay.texts):
                self.assertEqual(c.itemcget(item, "text"), box.text)
                got = item_box(c, item)
                for a, b in zip(got, box.bbox):
                    self.assertAlmostEqual(a, b, delta=TOL + 1, msg="%s %r: canvas %s, layout %s"
                                           % (box.role, box.text, tuple(got), tuple(box.bbox)))
            c.destroy()

    def test_many_entries_take_columns_then_say_how_many_more(self):
        c = self.chart(gallery.line_bottom, (900, 240))
        c.set_legend("right")
        lay = self.draw(c)
        self.assertEqual(lay.legend_total, 14)
        xs = set(round(t.bbox.x0) for t in lay.texts if t.role == "legend")
        self.assertGreater(len(xs), 1, "14 entries beside a plot 130 px high take a second column")
        self.assertEqual(check_chart(c), [])
        for pos in ("right", "bottom"):
            d = self.chart(gallery.line_many, (420, 300))
            d.set_legend(pos)
            lay = self.draw(d)
            self.assertEqual(lay.legend_total, 40)
            self.assertLess(lay.legend_shown, 40, pos)
            more = [t.text for t in lay.texts if t.role == "legend_more"]
            self.assertEqual(more, ["+%d more" % (40 - lay.legend_shown)], pos)
            self.assertTrue(any(s.startswith("legend entries: %d of 40 shown" % lay.legend_shown)
                                for s in lay.left_out), lay.left_out)
            self.assertEqual(check_chart(d), [], pos)
            if pos == "bottom":
                rows = set(round(t.bbox.y0) for t in lay.texts if t.role in ("legend", "legend_more"))
                self.assertEqual(len(rows), style.DEFAULT.legend_max_rows)
            d.destroy()

    def test_axis_titles_stay_at_their_axis(self):
        """A square plot in a tall or a wide canvas: the titles follow the plot, not the canvas."""
        for size in ((640, 760), (300, 700), (900, 300), (480, 360), (1200, 500)):
            c = self.chart(gallery.scatter_parity, size)
            lay = self.draw(c)
            self.assertEqual(check_chart(c), [], size)
            by = dict((t.role, t.bbox) for t in lay.texts)
            if "x_title" in by:
                self.assertLessEqual(by["x_title"].y0 - lay.plot.y1, 40, size)
            if "y_title" in by:
                self.assertLessEqual(lay.plot.x0 - by["y_title"].x1, 60, size)
            c.destroy()


class Tokens(H.HeadlessCase):
    """Guarantee 2: sizes are tokens in points, scaled by the display only."""

    def sizes(self, size, scale=None):
        c = titled_scatter(self, size, scale=scale)
        lay = self.draw(c)
        out = {}
        for item, box in zip(sorted(c.find_withtag("text")), lay.texts):
            out[box.role] = item_px(c, item)
        ovals = [i for i in c.find_withtag("marks") if c.type(i) == "oval"]
        x0, _, x1, _ = c.coords(ovals[0])
        out["marker"] = round(x1 - x0, 2)
        out["fit line"] = float(c.itemcget(c.find_withtag("reference")[0], "width"))
        out["axis line"] = float(c.itemcget(c.find_withtag("axis")[0], "width"))
        out["pad"] = round(lay.title.x0, 1)
        c.destroy()
        return out

    def test_a_large_canvas_draws_the_same_sizes(self):
        small, large = self.sizes((640, 420)), self.sizes((1440, 960))
        self.assertEqual(small, large)
        self.assertEqual((small["title"], small["x_title"], small["y_title"], small["tick"], small["legend"],
                          small["caption"]), (15, 13, 13, 12, 12, 12), "points x 96/72, whole pixels")
        self.assertAlmostEqual(small["marker"], 5.0 * 96 / 72, delta=0.05)
        self.assertEqual(small["pad"], 8.0)

    def test_everything_follows_the_display_scale(self):
        one, big = self.sizes((640, 420), 1.0), self.sizes((800, 525), 1.25)
        self.assertEqual((big["title"], big["x_title"], big["tick"], big["legend"]), (18, 17, 15, 15))
        self.assertAlmostEqual(big["marker"] / one["marker"], 1.25, delta=0.02)
        self.assertEqual(big["pad"], 10.0)
        self.assertEqual((one["fit line"], big["fit line"]), (2.0, 2.0), "1.2 pt is 1.6 and 2.0 px: whole pixels")

    def test_set_scale_redraws_with_new_sizes(self):
        c = titled_scatter(self, (800, 525))
        before = self.draw(c).min_plot
        c.set_scale(1.25)
        lay = self.draw(c)
        self.assertEqual(lay.scale, 1.25)
        self.assertEqual(lay.min_plot, (before[0] * 1.25, before[1] * 1.25))
        self.assertEqual(item_px(c, sorted(c.find_withtag("text"))[0]), 18)

    def test_the_documented_table_is_the_defaults(self):
        doc = style.__doc__
        st = style.DEFAULT
        for name in ("title_pt", "axis_title_pt", "tick_pt", "legend_pt", "caption_pt", "message_pt", "tip_pt",
                     "marker_pt", "marker_dense_pt", "line_pt", "axis_line_pt", "grid_line_pt", "tick_len_pt",
                     "busy_line_pt", "pad", "gap", "legend_swatch", "legend_name_max", "category_label_max",
                     "colorbar_width", "x_tick_spacing", "y_tick_spacing", "hit_px", "box_half_max"):
            lines = [ln.split() for ln in doc.splitlines() if ln.split()[:1] == [name]]
            self.assertEqual(len(lines), 1, "one table line for %s" % name)
            self.assertEqual(float(lines[0][1]), float(getattr(st, name)), name)
            if name.endswith("_pt") and "bold" not in lines[0] and name.endswith(("title_pt", "tick_pt", "legend_pt",
                                                                                    "caption_pt", "message_pt")):
                self.assertEqual(int(lines[0][2]), st.font_px(getattr(st, name), 1.0), name)
                self.assertEqual(int(lines[0][3]), st.font_px(getattr(st, name), 1.25), name)
        self.assertIn("96 x 64", doc)
        self.assertEqual((st.min_plot_w, st.min_plot_h, st.min_ticks, st.raster_threshold), (96.0, 64.0, 3, 1000))

    def test_the_font_is_an_installed_family(self):
        """A named font passed as a family silently becomes a serif face."""
        c = titled_scatter(self)
        lay = self.draw(c)
        self.assertIn(lay.font_family, tkfont.families(c))
        self.assertEqual(lay.font_family.lower(), lay.font_asked.lower())
        self.assertFalse(lay.font_asked.startswith("Tk"))
        for item in c.find_withtag("text"):
            self.assertEqual(item_font(c, item)["family"], lay.font_family)

    def test_style_works_without_the_theme(self):
        st = style.ChartStyle()
        self.assertEqual(st.px(9.0, 1.25), 15.0)
        self.assertEqual(st.with_(tick_pt=10).tick_pt, 10)
        self.assertRaises(Exception, setattr, st, "tick_pt", 3)
        self.assertGreater(style.current_scale(self.root), 0.5)
        self.assertIsInstance(style.from_theme(), style.ChartStyle)
        import sys
        import tkkit
        absent = object()
        module, attr = sys.modules.get("tkkit.theme", absent), getattr(tkkit, "theme", absent)
        sys.modules["tkkit.theme"] = None           # as on a project that ships the charts alone
        if attr is not absent:
            del tkkit.theme
        try:
            self.assertIsNone(style._theme())
            self.assertEqual(style.from_theme(), style.ChartStyle())
            self.assertIsNone(style.theme_family(self.root))
            self.assertEqual(style.current_scale(self.root), 1.0, "from tk scaling: 96 dpi")
            self.assertEqual(style.current_scale(None), 1.0)
            c = plot.ScatterChart(self.root)
            self._charts.append(c)
            H.show(self.root, c, (480, 320))
            c.set_data([1, 2, 3], [3, 1, 2], name="a")
            lay = self.draw(c)
            self.assertEqual(lay.scale, 1.0)
            self.assertIn(lay.font_family, tkfont.families(c))
            self.assertEqual(check_chart(c), [])
        finally:
            if module is absent:
                sys.modules.pop("tkkit.theme", None)
            else:
                sys.modules["tkkit.theme"] = module
            if attr is not absent:
                tkkit.theme = attr


class Ticks(H.HeadlessCase):
    """Guarantees 3 and 4: labels never overlap or leave the canvas; never under three ticks."""

    SIZES = ((240, 200), (320, 260), (480, 360), (640, 480))

    def test_every_chart_at_small_sizes(self):
        seen = 0
        for page, name, build in gallery.variants():
            for size in self.SIZES:
                c = self.chart(build, size)
                if getattr(c, "gallery_fixed", False):
                    c.destroy()
                    continue
                self.draw(c)
                self.assertEqual(check_chart(c), [], "%s / %s at %dx%d" % (page, name, size[0], size[1]))
                seen += 1
                c.destroy()
        self.assertGreaterEqual(seen, 100)

    def test_a_small_parity_plot_keeps_its_grid(self):
        """The past defect: 7 grid lines, then 3, then none as the plot lost a few pixels."""
        c = self.chart(gallery.scatter_parity, (300, 420))
        drawn = 0
        for h in range(420, 140, -10):
            c.place(x=0, y=0, width=300, height=h)
            lay = self.draw(c)
            if lay.too_small:
                continue
            drawn += 1
            for axis in ("x", "y"):
                self.assertGreaterEqual(lay.axes[axis].ticks, 3, "%s axis at 300x%d" % (axis, h))
                self.assertEqual(lay.grid[axis], lay.axes[axis].ticks)
            self.assertEqual(len(c.find_withtag("grid")), lay.grid["x"] + lay.grid["y"], h)
            self.assertGreaterEqual(len(c.find_withtag("grid")), 6, h)
        self.assertGreaterEqual(drawn, 12)

    def test_the_grid_follows_the_plot_s_size(self):
        for size in ((480, 360), (720, 540), (900, 520)):
            for build in (gallery.scatter_groups, gallery.line_few, gallery.bar_few, gallery.histogram_plain,
                          gallery.box_few):
                c = self.chart(build, size)
                lay = self.draw(c)
                info = lay.axes["y"]
                self.assertGreaterEqual(info.ticks, 0.6 * info.wanted, "%s at %s: %r" % (build.__name__, size, info))
                self.assertEqual(len(c.find_withtag("grid")), sum(lay.grid.values()), build.__name__)
                self.assertGreaterEqual(lay.grid["y"], 3)
                c.destroy()

    def test_six_hundred_categories(self):
        for build in (gallery.line_categories, gallery.bar_600):
            for size in ((420, 300), (640, 420), (1280, 600)):
                c = self.chart(build, size)
                lay = self.draw(c)
                labels = [t for t in lay.tick_labels if t.axis == "x"]
                self.assertEqual(check_chart(c), [], size)
                self.assertGreaterEqual(len(labels), 3)
                self.assertLessEqual(len(labels), 40)
                self.assertEqual(lay.axes["x"].possible, 600)
                for a, b in zip(labels, labels[1:]):
                    self.assertLess(a.bbox.x1, b.bbox.x0, "%r and %r" % (a.text, b.text))
                c.destroy()

    def test_eight_categories_are_all_labelled(self):
        c = self.chart(gallery.box_few, (640, 420))
        lay = self.draw(c)
        self.assertEqual(len([t for t in lay.tick_labels if t.axis == "x"]), 8)
        self.assertTrue(all(t.text == t.full for t in lay.tick_labels))

    def test_long_names_end_in_an_ellipsis_and_hover_gives_them_whole(self):
        c = self.chart(gallery.bar_long_names, (560, 360))
        lay = self.draw(c)
        cut = [t for t in lay.tick_labels if t.axis == "x" and t.text != t.full]
        self.assertTrue(cut, "the names are longer than their slots")
        for t in cut:
            self.assertIn(style.ELLIPSIS, t.text)
            self.assertLessEqual(t.bbox.width, 560 / 3.0)
        self.assertEqual(len(set(t.text for t in cut)), len(cut), "names that differ at their end stay different")
        t = cut[1]
        c.hover_at((t.bbox.x0 + t.bbox.x1) / 2.0, (t.bbox.y0 + t.bbox.y1) / 2.0)
        self.assertEqual(c.test_state()["tip"], t.full)
        self.assertEqual(c.itemcget(c.find_withtag("tip")[-1], "text"), t.full)

    def test_names_that_differ_in_their_middle_stay_different(self):
        """Cut at the end or in the middle, "channel 3 (filtered)" and "channel 4 (filtered)" read
        the same: the cut then keeps the part that differs."""
        for size in ((410, 336), (640, 420), (900, 520)):
            c = self.chart(gallery.heatmap_long_names, size)
            lay = self.draw(c)
            labels = [t for t in lay.tick_labels if t.axis == "x"]
            self.assertGreaterEqual(len(labels), 3, size)
            self.assertEqual(len(set(t.text for t in labels)), len(labels), [t.text for t in labels])
            for t in labels:
                if t.text != t.full:
                    self.assertIn(style.ELLIPSIS, t.text)
            self.assertEqual(check_chart(c), [], size)
            c.destroy()
        c = self.chart(plot.BarChart, (300, 240))
        c.set_data(["the shared beginning of every name, part %d" % i for i in (1, 2, 12)], [1, 2, 3])
        texts = [t.text for t in self.draw(c).tick_labels if t.axis == "x"]
        self.assertEqual(len(set(texts)), 3, texts)

    def test_tick_labels_are_never_turned(self):
        """Labels are thinned and cut, not slanted: only the y axis title is turned."""
        for build in (gallery.bar_long_names, gallery.box_many, gallery.heatmap_long_names):
            c = self.chart(build, (520, 360))
            lay = self.draw(c)
            for item, box in zip(sorted(c.find_withtag("text")), lay.texts):
                angle = float(c.itemcget(item, "angle"))
                self.assertEqual(angle, 90.0 if box.role == "y_title" else 0.0, box)
            c.destroy()

    def test_title_cuts(self):
        c = self.chart(plot.LineChart, (640, 420))
        self.assertEqual(c._cut("Height of the part (nominal 3 mm) by lot", c._tw("Height of the part (nom", "title"),
                                "title"), "Height of the part" + style.ELLIPSIS, "not inside a parenthesis")
        text = c._cut("A title of several words that is long", 150, "title")
        self.assertTrue(text.endswith(style.ELLIPSIS))
        self.assertIn(text[:-1], ("A title of several", "A title of", "A title of several words"), "at a word's end")
        self.assertEqual(c._cut("short", 500, "title"), "short")
        self.assertEqual(c._cut("anything", 3, "title"), "")
        mid = c._cut("prefix shared by both names, first", 120, "tick", "middle")
        self.assertTrue(mid.startswith("pre") and mid.endswith("first") and style.ELLIPSIS in mid, mid)

    def test_marks_take_their_series_x(self):
        """A line whose x runs 1..4 starts at x = 1, not at position 0; a missing x breaks it."""
        c = self.chart(plot.LineChart, (640, 420))
        c.set_data([plot.Series("a", x=[1, 2, 10, 11], y=[5, 6, 7, 8])])
        lay = self.draw(c)
        coords = c.coords([i for i in c.find_withtag("marks") if c.type(i) == "line"][0])
        self.assertEqual(len(coords), 8)
        self.assertLess(coords[0] - lay.plot.x0, 0.08 * lay.plot.width)
        self.assertLess(lay.plot.x1 - coords[6], 0.08 * lay.plot.width)
        self.assertAlmostEqual((coords[4] - coords[2]) / (coords[2] - coords[0]), 8.0, delta=0.05)
        self.assertEqual(c.point(c.hover_at(coords[4], coords[5]))["x"], 10.0)
        c.set_data([plot.Series("a", x=[1, 2, float("nan"), 4, 5], y=[5, 6, 7, 8, 9])])
        self.draw(c)
        lines = [c.coords(i) for i in c.find_withtag("marks") if c.type(i) == "line"]
        self.assertEqual(sorted(len(v) for v in lines), [4, 4], "two runs, one each side of the missing x")
        s = self.chart(plot.ScatterChart, (640, 420))
        s.set_data([100.0, 101.0, 104.0], [1.0, 2.0, 3.0])
        lay = self.draw(s)
        xs = sorted((c0 + c2) / 2.0 for c0, _, c2, _ in (s.coords(i) for i in s.find_withtag("marks")))
        self.assertAlmostEqual((xs[2] - xs[1]) / (xs[1] - xs[0]), 3.0, delta=0.05)


class TooSmall(H.HeadlessCase):
    """Guarantee 5: below the minimum the chart says so; what gives way first is named."""

    def test_too_small_is_said(self):
        c = titled_scatter(self, (150, 100))
        lay = self.draw(c)
        self.assertTrue(lay.too_small)
        self.assertEqual(lay.shown, "too small")
        self.assertEqual([t.text for t in lay.texts], ["Too small"])
        self.assertTrue(lay.left_out[-1].startswith("plot: "), lay.left_out)
        self.assertEqual(lay.left_out_names()[:-1], [n for n in GIVE_WAY if n in lay.left_out_names()])
        for tag in ("marks", "grid", "axis", "legend"):
            self.assertEqual(c.find_withtag(tag), (), tag)
        self.assertEqual(check_chart(c), [])
        self.assertEqual(c.test_state()["shown"], "too small")

    def test_a_canvas_too_small_for_the_words_draws_nothing(self):
        for size in ((30, 12), (8, 8), (200, 10), (10, 200)):
            c = titled_scatter(self, size)
            lay = self.draw(c)
            self.assertTrue(lay.too_small, size)
            self.assertEqual(check_chart(c), [], size)
            c.destroy()

    def test_parts_give_way_in_order_and_are_named(self):
        right = titled_scatter(self, (640, 420))
        under = titled_scatter(self, (640, 420), "bottom", n=140)     # 14 names: three rows under the plot
        xs, ys = cloud(140)
        under.set_data(xs, ys, groups=["group %02d" % (i % 14) for i in range(140)], fit=True)
        seen = []
        order = list(GIVE_WAY)
        walk = [(right, 640, hh) for hh in range(420, 60, -6)] + [(right, ww, 300) for ww in range(640, 60, -6)]
        walk += [(under, 640, hh) for hh in range(420, 60, -6)]
        for c, w, h in walk:
            c.place(x=0, y=0, width=w, height=h)
            lay = self.draw(c)
            gone = [n for n in lay.gave_way if n != "plot"]
            self.assertEqual(gone, order[:len(gone)], "%dx%d: %r is not a prefix of the order" % (w, h, gone))
            for name in lay.gave_way:
                self.assertTrue(any(s.startswith(name + ":") for s in lay.left_out), (name, lay.left_out))
            self.assertEqual(lay.too_small, "plot" in lay.gave_way)
            if lay.too_small:
                self.assertEqual(gone, order, "everything gives way before the chart says too small")
            else:
                self.assertGreaterEqual(lay.plot.width, lay.min_plot[0])
                self.assertGreaterEqual(lay.plot.height, lay.min_plot[1])
            roles = set(t.role for t in lay.texts)
            if "caption" in gone:
                self.assertNotIn("caption", roles)
            if "legend" in gone:
                self.assertIsNone(lay.legend)
            if "axis titles" in gone:
                self.assertFalse(roles & set(["x_title", "y_title"]))
            if "title" in gone:
                self.assertNotIn("title", roles)
            self.assertEqual(check_chart(c), [], (w, h))
            seen.append(tuple(lay.gave_way))
        self.assertEqual(set(len(s) for s in seen), set(range(7)), "every level was met on the way down")

    def test_min_size_is_where_nothing_gives_way(self):
        for build in (gallery.scatter_groups, gallery.scatter_parity, gallery.line_bottom, gallery.bar_grouped,
                      gallery.heatmap_small, gallery.heatmap_long_names, gallery.state_long_texts,
                      gallery.histogram_marker_caption, gallery.state_empty):
            c = self.chart(build, (640, 420))
            mw, mh = c.min_size()
            self.assertEqual(c.min_size(), (mw, mh))
            for dw, dh in ((0, 0), (1, 0), (0, 1), (9, 33), (60, 0), (0, 60), (300, 200), (700, 300)):
                c.place(x=0, y=0, width=mw + dw, height=mh + dh)
                lay = self.draw(c)
                what = "%s at its minimum %dx%d plus %d, %d" % (build.__name__, mw, mh, dw, dh)
                self.assertEqual(lay.gave_way, [], what)
                self.assertFalse(lay.too_small, what)
                self.assertEqual(check_chart(c), [], what)
            c.place(x=0, y=0, width=mw, height=mh - 14)
            self.assertTrue(self.draw(c).gave_way, "%s: 14 px lower than its minimum" % build.__name__)
            self.assertLess(mw, 400)
            self.assertLess(mh, 320)
            c.destroy()

    def test_min_size_follows_titles_legend_and_scale(self):
        c = self.chart(plot.ScatterChart, (640, 420))
        xs, ys = cloud(40)
        c.set_data(xs, ys, groups=["first group" if i % 2 else "second group" for i in range(40)])
        bare = c.min_size()
        self.assertGreaterEqual(bare[0], 96 + 16)
        self.assertGreaterEqual(bare[1], 64 + 16)
        c.set_legend("none")
        none = c.min_size()
        self.assertLess(none[0], bare[0], "a legend at the right needs width")
        c.set_legend("bottom")
        self.assertGreater(c.min_size()[1], none[1], "a legend at the bottom needs height")
        c.set_legend("none")
        c.set_titles("Title", "x title", "y title", "caption")
        full = c.min_size()
        self.assertGreater(full[1], none[1] + 3 * 12)
        self.assertGreater(full[0], none[0])
        c.set_scale(1.25)
        big = c.min_size()
        self.assertAlmostEqual(big[0] / float(full[0]), 1.25, delta=0.06)
        self.assertAlmostEqual(big[1] / float(full[1]), 1.25, delta=0.06)


class States(H.HeadlessCase):
    """Guarantee 10: a message, the empty text and the busy state keep the chart's layout."""

    def test_a_message_stands_in_the_plot_s_place(self):
        c = titled_scatter(self, (640, 420))
        loaded = self.draw(c)
        fixed = dict((t.role, t.bbox) for t in loaded.texts if t.role in ("title", "x_title", "y_title"))
        c.show_message("Could not read the file: it has no column named value", "error")
        lay = self.draw(c)
        self.assertEqual(lay.shown, "error")
        self.assertEqual(lay.plot, loaded.plot)
        self.assertEqual(dict((t.role, t.bbox) for t in lay.texts if t.role in fixed), fixed)
        msg = [t for t in lay.texts if t.role == "message"]
        self.assertEqual(len(msg), 1)
        self.assertTrue(msg[0].bbox.within(lay.plot, 1.0))
        item = sorted(c.find_withtag("text"))[-1]
        self.assertEqual(c.itemcget(item, "fill"), c.style.error)
        self.assertEqual(c.find_withtag("marks"), ())
        self.assertEqual(lay.tick_labels, [])
        self.assertEqual(check_chart(c), [])
        c.show_message("Loading")
        lay = self.draw(c)
        self.assertEqual((lay.shown, lay.plot), ("message", loaded.plot))
        self.assertEqual(c.itemcget(sorted(c.find_withtag("text"))[-1], "fill"), c.style.muted)
        c.clear_message()
        back = self.draw(c)
        self.assertEqual((back.shown, back.plot, len(back.tick_labels)), ("data", loaded.plot, len(loaded.tick_labels)))

    def test_a_long_message_is_wrapped_inside_the_plot(self):
        c = self.chart(gallery.state_error, (360, 260))
        lay = self.draw(c)
        msg = [t for t in lay.texts if t.role == "message"][0]
        self.assertIn("\n", msg.text)
        self.assertTrue(msg.bbox.within(lay.plot, 1.0), (tuple(msg.bbox), tuple(lay.plot)))
        self.assertEqual(check_chart(c), [])

    def test_empty_has_the_bands_of_a_loaded_chart(self):
        c = titled_scatter(self, (640, 420))
        loaded = self.draw(c)
        c.clear()
        lay = self.draw(c)
        self.assertEqual(lay.shown, "empty")
        self.assertEqual([t.text for t in lay.texts if t.role == "message"], ["No data"])
        self.assertEqual(lay.plot.y0, loaded.plot.y0)
        self.assertEqual(set(t.role for t in lay.texts), set(["title", "x_title", "y_title", "caption", "message"]))
        self.assertTrue(c.find_withtag("axis"), "the frame of the plot is drawn")
        self.assertIsNotNone(lay.x_axis)
        self.assertIsNotNone(lay.y_axis)
        self.assertEqual(check_chart(c), [])
        fresh = self.chart(plot.BarChart, (640, 420))
        self.assertEqual(self.draw(fresh).shown, "empty")
        self.assertEqual(check_chart(fresh), [])

    def test_busy_is_drawn_in_a_band_not_over_the_plot(self):
        c = titled_scatter(self, (640, 420))
        c.set_note("showing 90 of 90")
        before = self.draw(c)
        marks = c.test_state()["mark_draws"]
        c.set_busy(True)
        lay = self.draw(c)
        self.assertTrue(c.is_busy() and c.test_state()["busy"])
        self.assertEqual(lay.plot, before.plot, "the plot does not move")
        self.assertEqual(lay.shown, "data", "the data stays drawn")
        self.assertEqual([t.text for t in lay.texts if t.role == "busy"], ["Updating..."])
        self.assertEqual([t for t in lay.texts if t.role == "note"], [], "the word stands in the note's place")
        self.assertIsNotNone(lay.busy)
        self.assertLessEqual(lay.busy.y1, lay.plot.y0)
        self.assertGreaterEqual(lay.busy.y0, lay.title.y1 - 1)
        self.assertEqual((lay.busy.x0, lay.busy.x1), (lay.plot.x0, lay.plot.x1))
        line = c.find_withtag("busy")
        self.assertEqual(len(line), 1)
        self.assertEqual(c.itemcget(line[0], "fill"), c.style.busy)
        self.assertEqual(c.test_state()["mark_draws"], marks, "the marks are not painted again")
        self.assertTrue(c.find_withtag("marks"))
        self.assertEqual(check_chart(c), [])
        c.set_busy(False)
        lay = self.draw(c)
        self.assertEqual((c.find_withtag("busy"), lay.busy), ((), None))
        self.assertEqual([t.text for t in lay.texts if t.role == "note"], ["showing 90 of 90"])
        self.assertEqual(c.test_state()["mark_draws"], marks)

    def test_busy_without_a_title_row_shows_the_line_and_says_so(self):
        c = self.chart(gallery.state_busy_untitled, (480, 320))
        lay = self.draw(c)
        c.set_busy(False)
        plain = self.draw(c)
        self.assertEqual(lay.plot, plain.plot)
        self.assertEqual([t for t in lay.texts if t.role == "busy"], [])
        self.assertTrue(any(s.startswith("busy text:") for s in lay.left_out), lay.left_out)
        self.assertIsNotNone(lay.busy)
        self.assertGreaterEqual(lay.busy.y0, 0)
        for size in ((240, 200), (320, 260), (900, 600)):
            c.place(x=0, y=0, width=size[0], height=size[1])
            c.set_busy(True, "Loading the next page of results")
            self.draw(c)
            self.assertEqual(check_chart(c), [], size)

    def test_setting_a_title_keeps_the_marks(self):
        """A change of text repaints texts only; several setters in one pass cost one draw."""
        c = titled_scatter(self, (640, 420))
        self.draw(c)
        s0 = c.test_state()
        c.set_titles(title="Another title")
        c.set_note("a note")
        c.set_titles(caption="another caption")
        self.draw(c)
        s1 = c.test_state()
        self.assertEqual(s1["draws"], s0["draws"] + 1)
        self.assertEqual(s1["mark_draws"], s0["mark_draws"])
        self.assertEqual(c.itemcget(sorted(c.find_withtag("text"))[0], "text"), "a note")
        c.set_titles(x="")
        self.draw(c)
        self.assertEqual(c.test_state()["mark_draws"], s0["mark_draws"] + 1, "the plot grew: the marks are painted")


if __name__ == "__main__":
    unittest.main()
