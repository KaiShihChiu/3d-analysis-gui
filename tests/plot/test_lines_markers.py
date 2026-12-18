"""W7-plot-lines-markers (E-455, E-483): ScatterChart names its fit and y = x lines in the legend with a
line sample, draws a marker shape per point (filled circle, hollow diamond, hollow ring) with an entry
per named shape, and a legend name with no room is cut in the middle with the whole in a tooltip,
while the legend keeps the room it reserved (D-55: the plot does not move when the names change).

Every case runs at tk scaling 1.0 and 1.25 (R-189) in a fresh withdrawn window per size (R-102)."""
import os
import shutil
import tempfile
import tkinter as tk
import types
import unittest

import numpy as np
from PIL import Image

from semlab.plot import MARKERS, ScatterChart, set_auto_scale, set_plot_scale
from semlab.plot import core
from semlab.plot.core import (DIAMOND_SIZE, KIND_LEGEND, NameTip, _PilPainter, rasterize_points,
                              shape_offsets)
from semlab.plot.scatter import FIT_COLOR, IDENTITY_COLOR, KEY_COLOR, fit_mask, marker_codes

from .test_outside import inside_faults

DISPLAYS = (1.0, 1.25)
LONG = "LOT01 / LOT01_grid_W%02d"
NAMES = {"circle": "predicted", "diamond": "TEM", "ring": "training die"}
# the Model > Radius chart at 1280x775 / 120 dpi (measured in the application: its page is 528 x 340)
RADIUS_SIZE = (528, 340)


def radius_points(n_wafers=6, dies=30, names=LONG, seed=5):
    """(x, y, groups, marker): predictions (circle, a quarter ringed as training dies) and a TEM
    diamond for every third die, per wafer."""
    rs = np.random.RandomState(seed)
    x, y, groups, marker = [], [], [], []
    for w in range(n_wafers):
        rad = rs.uniform(0, 140, dies)
        pred = 40 + 0.02 * rad + rs.randn(dies) * 0.6
        for i in range(dies):
            x.append(rad[i])
            y.append(pred[i])
            groups.append(names % (w + 1))
            marker.append("ring" if i % 4 == 0 else "circle")
        for i in range(0, dies, 3):
            x.append(rad[i])
            y.append(pred[i] + 0.5)
            groups.append(names % (w + 1))
            marker.append("diamond")
    return np.array(x), np.array(y), groups, marker


class _Charts(unittest.TestCase):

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

    def chart(self, w, h, display):
        self.root.tk.call("tk", "scaling", display * 96.0 / 72.0)
        top = tk.Toplevel(self.root)
        top.withdraw()
        self.addCleanup(top.destroy)
        c = ScatterChart(top, width=w, height=h)
        c.pack()
        self.root.update()
        return c

    def settle(self, c):
        c.redraw()
        self.root.update()

    def legend_items(self, c, typ=None):
        return [i for i in c.find_withtag("kind:" + KIND_LEGEND) if typ is None or c.type(i) == typ]


class LineEntriesTest(_Charts):
    """Part 1: the fit and y = x lines have legend entries with a line sample, outside the plot."""

    def parity(self, c, **kw):
        rs = np.random.RandomState(2)
        t = 20 + rs.randn(120) * 3
        c.set_title("Predicted against TEM")
        c.set_axis_labels("TEM (nm)", "Predicted (nm)")
        c.set_data(t, t + rs.randn(120) * 0.8, groups=["W%02d" % (i % 3 + 1) for i in range(120)], fit=True,
                   identity=True, **kw)
        self.settle(c)

    def test_the_lines_are_named_first_with_their_own_samples(self):
        for d in DISPLAYS:
            for size in ((480, 360), RADIUS_SIZE, (900, 600)):
                c = self.chart(size[0], size[1], d)
                self.parity(c, fit_label="least-squares fit", identity_label="y = x")
                where = "%s display %.2f" % (size, d)
                self.assertEqual(c._size(), size, where)
                entries = c._legend_all()
                self.assertEqual(entries[0], ("least-squares fit", FIT_COLOR, False, "line"), where)
                self.assertEqual(entries[1], ("y = x", IDENTITY_COLOR, True, "line"), where)
                self.assertEqual([e[0] for e in entries[2:]], ["W01", "W02", "W03"], where)
                # the samples are lines in the legend's kind, right of the plot; the plot holds data only
                x1 = c._tr.rect[2]
                lines = self.legend_items(c, "line")
                self.assertEqual(len(lines), 2, where)
                self.assertEqual(sorted(c.itemcget(i, "fill") for i in lines), sorted([FIT_COLOR, IDENTITY_COLOR]))
                for i in lines:
                    self.assertGreater(c.bbox(i)[0], x1, where)
                texts = [c.itemcget(i, "text") for i in self.legend_items(c, "text")]
                self.assertEqual(texts[:2], ["least-squares fit", "y = x"], where)
                self.assertEqual(inside_faults(c), [], where)
                self.assertEqual(c.shown.what, "data", where)
                self.assertIn("legend", c.shown.outside, where)

    def test_no_label_no_entry(self):
        c = self.chart(480, 360, 1.0)
        self.parity(c)
        self.assertEqual([e[0] for e in c._legend_all()], ["W01", "W02", "W03"])
        c.set_data([1, 2, 3], [1, 2, 3.5], fit=True, identity=True)
        self.assertEqual(c._legend_all(), [])
        self.assertEqual(self.legend_items(c), [])
        # a label without its line: no entry
        c.set_data([1, 2, 3], [1, 2, 3.5], fit=False, identity=False, fit_label="fit", identity_label="y = x")
        self.assertEqual(c._legend_all(), [])

    def test_the_export_draws_the_samples(self):
        drawn = []

        class Rec(_PilPainter):
            def line(self, coords, color, width=1.0, dash=False, arrow=False, capstyle="round"):
                if self.kind == KIND_LEGEND:
                    drawn.append((color, bool(dash)))
                return _PilPainter.line(self, coords, color, width, dash, arrow, capstyle)

        orig = core._PilPainter
        core._PilPainter = Rec
        self.addCleanup(setattr, core, "_PilPainter", orig)
        folder = tempfile.mkdtemp(prefix="plot-lines-")
        self.addCleanup(shutil.rmtree, folder, True)
        c = self.chart(480, 360, 1.25)
        self.parity(c, fit_label="fit", identity_label="y = x")
        c.export_png(os.path.join(folder, "p.png"), scale=1)
        self.assertEqual(sorted(drawn), sorted([(FIT_COLOR, False), (IDENTITY_COLOR, True)]))

    def test_fit_on_some_points(self):
        x = np.arange(10.0)
        y = np.where(x < 5, 2 * x, 100.0)
        on = x < 5
        c = self.chart(480, 360, 1.0)
        c.set_data(x, y, fit=on, fit_label="fit")
        self.assertAlmostEqual(c._fit[0], 2.0)
        self.assertAlmostEqual(c._fit[1], 0.0)
        self.assertIsNone(fit_mask(False, 3))
        self.assertTrue(fit_mask(True, 3).all())
        with self.assertRaises(ValueError):
            fit_mask([True], 3)


class MarkerShapesTest(_Charts):
    """Part 2: a marker shape per point, an entry per named shape drawn, the fast paths kept."""

    def test_codes(self):
        self.assertEqual(MARKERS, ("circle", "diamond", "ring"))
        self.assertIsNone(marker_codes(None, 3))
        self.assertEqual(marker_codes("ring", 2).tolist(), [2, 2])
        self.assertEqual(marker_codes(["circle", "diamond", "ring"], 3).tolist(), [0, 1, 2])
        self.assertEqual(marker_codes(np.array(["ring", "circle"]), 2).tolist(), [2, 0])
        for bad in ("square", ["circle", "star"]):
            with self.assertRaises(ValueError):
                marker_codes(bad, 2)
        with self.assertRaises(ValueError):
            marker_codes(["circle"], 2)

    def test_vector_marks_and_their_entries(self):
        x, y, groups, marker = radius_points()
        n = len(x)
        for d in DISPLAYS:
            c = self.chart(RADIUS_SIZE[0], RADIUS_SIZE[1], d)
            c.set_data(x, y, groups=groups, marker=marker, marker_names=NAMES)
            self.settle(c)
            where = "display %.2f" % d
            self.assertFalse(c._pts.rastered, where)
            data = c.find_withtag("kind:data")
            ovals = [i for i in data if c.type(i) == "oval"]
            filled = [i for i in ovals if c.itemcget(i, "fill")]
            rings = [i for i in ovals if not c.itemcget(i, "fill")]
            diamonds = [i for i in data if c.type(i) == "polygon"]
            want = {s: sum(1 for m in marker if m == s) for s in MARKERS}
            self.assertEqual((len(filled), len(diamonds), len(rings)),
                             (want["circle"], want["diamond"], want["ring"]), where)
            self.assertEqual(len(filled) + len(diamonds) + len(rings), n)
            # hollow marks take their point's (group's) colour
            colours = {c.itemcget(i, "outline") for i in rings + diamonds}
            self.assertEqual(colours, {c.itemcget(i, "fill") for i in filled}, where)
            # the hollow marks are drawn after the discs (on top)
            self.assertLess(max(filled), min(rings + diamonds), where)
            entries = c._legend_all()
            self.assertEqual(entries[:3], [("predicted", KEY_COLOR, False, "circle"), ("TEM", KEY_COLOR, False, "diamond"),
                                           ("training die", KEY_COLOR, False, "ring")], where)
            self.assertEqual([e[0] for e in entries[3:]], [LONG % (i + 1) for i in range(6)], where)
            self.assertEqual(inside_faults(c), [], where)
            # the legend's samples: a filled oval, a polygon-like line and a hollow oval in the key colour
            key = [i for i in self.legend_items(c) if c.type(i) != "text"]
            self.assertTrue(any(c.type(i) == "oval" and not c.itemcget(i, "fill") for i in key), where)
            self.assertTrue(any(c.type(i) == "polygon" for i in key), where)

    def test_only_shapes_drawn_and_named_get_an_entry(self):
        c = self.chart(480, 360, 1.0)
        c.set_data([1, 2, 3], [1, 2, 3], marker=["circle", "circle", "ring"], marker_names={"circle": "predicted",
                                                                                            "diamond": "TEM"})
        self.assertEqual([e[0] for e in c._legend_all()], ["predicted"])
        c.set_data([1, 2, 3], [1, 2, 3], marker_names={"circle": "predicted"})     # all circles by default
        self.assertEqual([e[0] for e in c._legend_all()], ["predicted"])
        c.set_data([1, 2, np.nan], [1, 2, 3], marker=["circle", "circle", "diamond"], marker_names=NAMES)
        self.assertEqual([e[0] for e in c._legend_all()], ["predicted"])           # the diamond is not drawn

    def test_the_view_holds_every_shape_and_hover_names_the_point(self):
        c = self.chart(480, 360, 1.0)
        c.set_data([0, 1, 2, 1], [1, 1, 1, 9], labels=["a", "b", "c", "b TEM"],
                   marker=["circle", "circle", "circle", "diamond"])
        self.settle(c)
        self.assertGreaterEqual(c._tr.view[3], 9)
        X, Y = c._tr.px(1.0), c._tr.py(9.0)
        self.assertEqual(c._hit(X, Y), 3)
        self.assertTrue(c._tip_text(3).startswith("b TEM"))

    def test_raster_stamps_each_shape(self):
        r, t = 6.0, 1.0
        img = rasterize_points(60, 20, [10, 30, 50], [10, 10, 10], np.array([[200, 0, 0]] * 3, np.uint8), r,
                               shapes=np.array([0, 1, 2], np.uint8), stroke=t)
        a = np.asarray(img)
        red = (a[..., 0] == 200) & (a[..., 1] == 0)
        self.assertTrue(red[10, 10])                     # a disc is filled
        self.assertFalse(red[10, 30])                    # a diamond is hollow
        self.assertFalse(red[10, 50])                    # a ring is hollow
        self.assertTrue(red[10, 30 + int(r * DIAMOND_SIZE)])   # the diamond's right corner
        self.assertTrue(red[10, 50 + int(r)])            # the ring's edge
        self.assertTrue(red[10 - int(r * DIAMOND_SIZE), 30])
        for code in (1, 2):
            self.assertLess(len(shape_offsets(code, r, t)), len(shape_offsets(0, r, t)))

    def test_many_points_keep_the_raster_with_shapes(self):
        rs = np.random.RandomState(1)
        n = 6000
        x = rs.randn(n)
        mk = np.array(MARKERS)[np.arange(n) % 3]
        for d in DISPLAYS:
            c = self.chart(900, 600, d)
            c.set_data(x, x + rs.randn(n) * 0.3, marker=mk, marker_names=NAMES, fit=True, fit_label="fit")
            self.settle(c)
            where = "display %.2f" % d
            self.assertTrue(c._pts.rastered, where)
            self.assertEqual(len([i for i in c.find_withtag("kind:data") if c.type(i) == "image"]), 1, where)
            self.assertEqual(len(c.find_withtag("kind:data")), 1, where)
            self.assertEqual(inside_faults(c), [], where)

    def test_the_export_draws_the_shapes(self):
        folder = tempfile.mkdtemp(prefix="plot-shapes-")
        self.addCleanup(shutil.rmtree, folder, True)
        c = self.chart(300, 240, 1.0)
        c.set_data([0, 1, 2], [0, 1, 2], color=["#d00000"] * 3, marker=list(MARKERS))
        self.settle(c)
        path = os.path.join(folder, "s.png")
        c.export_png(path, scale=1)
        a = np.asarray(Image.open(path).convert("RGB")).astype(int)
        tr = c._tr
        for i in range(3):
            X, Y = int(round(tr.px(float(i)))), int(round(tr.py(float(i))))
            centre = a[Y, X]
            red_centre = centre[0] > 180 and centre[1] < 80
            self.assertEqual(red_centre, i == 0, "shape %s at %d,%d: %s" % (MARKERS[i], X, Y, centre))
            ring = a[Y - 6:Y + 7, X - 6:X + 7]
            self.assertTrue(((ring[..., 0] > 180) & (ring[..., 1] < 80)).any(), MARKERS[i])


class LegendNamesTest(_Charts):
    """Part 3 (E-483): a name with no room is cut in the middle, the whole in a tooltip on hover; the
    legend keeps its room whatever the names."""

    def radius(self, c, names=LONG, n_wafers=6):
        x, y, groups, marker = radius_points(n_wafers, names=names)
        c.set_title("Predicted TEM per die against the wafer radius (LOWO)")
        c.set_axis_labels("Wafer radius", "Predicted TEM")
        c.set_data(x, y, groups=groups, marker=marker, marker_names=NAMES)
        self.settle(c)

    def test_long_wafer_names_are_told_apart_and_whole_on_hover(self):
        for d in DISPLAYS:
            c = self.chart(RADIUS_SIZE[0], RADIUS_SIZE[1], d)
            self.radius(c)
            where = "display %.2f" % d
            self.assertEqual(c._size(), RADIUS_SIZE, where)
            texts = [c.itemcget(i, "text") for i in self.legend_items(c, "text")]
            wafers = texts[3:]
            self.assertEqual(len(wafers), 6, (where, texts))
            self.assertEqual(len(set(wafers)), 6, (where, wafers))        # each cut name is its own
            for k, t in enumerate(wafers):
                whole = LONG % (k + 1)
                if t != whole:
                    a, b = t.split("...")
                    self.assertTrue(whole.startswith(a) and whole.endswith(b), (where, t))
                    self.assertTrue(t.endswith("W%02d" % (k + 1)), (where, t))
            tips = c.name_tip_boxes()
            self.assertEqual([b[4] for b in tips], [LONG % (k + 1) for k in range(6) if wafers[k] != LONG % (k + 1)])
            self.assertTrue(tips, where)       # at this size the names do not fit whole
            # hovering a cut name shows the whole; no hover callback hears it
            heard = []
            c.on_hover(heard.append)
            x0, y0, x1, y1, whole = tips[2]
            c._on_motion(types.SimpleNamespace(x=(x0 + x1) / 2, y=(y0 + y1) / 2))
            self.assertEqual(c._hover_payload, NameTip(whole))
            tip = [c.itemcget(i, "text") for i in c.find_withtag("tip") if c.type(i) == "text"]
            self.assertEqual(tip, [whole], where)
            self.assertEqual(heard, [], where)
            # off the name: the tip goes
            c._on_motion(types.SimpleNamespace(x=x1 + 400, y=y0 - 400))
            self.assertIsNone(c._hover_payload)
            self.assertEqual(c.find_withtag("tip"), (), where)

    def test_the_plot_keeps_its_place_when_names_change(self):
        for d in DISPLAYS:
            for size in (RADIUS_SIZE, (330, 300), (900, 600)):
                rects = []
                for names in (LONG, "W%02d", "a much longer name of wafer number %02d of the lot"):
                    c = self.chart(size[0], size[1], d)
                    self.radius(c, names)
                    rects.append(c._tr.rect)
                where = "%s display %.2f" % (size, d)
                self.assertEqual(rects[0], rects[1], where)
                self.assertEqual(rects[0], rects[2], where)

    def test_under_a_narrow_plot_the_names_wrap_into_cells(self):
        for d in DISPLAYS:
            c = self.chart(330, 300, d)
            self.radius(c)
            where = "display %.2f" % d
            plan = c._legend_plan(core._CanvasPainter(c), 330)
            self.assertEqual(plan["place"], "under", where)
            self.assertEqual(inside_faults(c), [], where)
            # "+N more" names the entries left out in its tooltip
            more = [b for b in c.name_tip_boxes() if "\n" in b[4]]
            self.assertEqual(len(more), 1, where)
            shown = [c.itemcget(i, "text") for i in self.legend_items(c, "text")]
            self.assertTrue(shown[-1].startswith("+"), shown)
            hidden = more[0][4].split("\n")
            self.assertEqual(len(hidden), int(shown[-1].split()[0][1:]), (where, hidden))
            for h in hidden:
                self.assertIn(h, [e[0] for e in c._legend_all()])
            # every drawn name stays inside its cell and the canvas
            for i in self.legend_items(c, "text"):
                self.assertLessEqual(c.bbox(i)[2], 330, where)

    def test_short_names_are_whole_and_have_no_tip(self):
        c = self.chart(*RADIUS_SIZE, display=1.25)
        self.radius(c, "W%02d")
        self.assertEqual(c.name_tip_boxes(), [])
        texts = [c.itemcget(i, "text") for i in self.legend_items(c, "text")]
        self.assertEqual(texts[3:], ["W%02d" % (k + 1) for k in range(6)])


if __name__ == "__main__":
    unittest.main()
