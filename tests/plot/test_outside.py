"""W5-plot-outside (D-47; contracts 3.1 "The plot area holds the data only"): inside a chart's plot
rectangle lie only the data, the grid, the axes, result lines and the selection. Legends, captions,
names, colour bars, notes and the busy mark stand outside; what does not fit gives way and never
moves back in, and `chart.shown` says what was drawn outside and what was left out.

Every canvas item carries a kind tag ("kind:<name>", `semlab.plot.core.KIND_*`): the walk asks the
tags, not the pixels, over every widget of the three gallery pages and four real-shaped charts (the
Alignment tab's diagram with 30 rows and 16 structures across and up, scatters with 12 and 30 long
group names, a line chart with six long series names, a Radius chart of three shapes with six
long wafer names and both lines named), at 320x260, 480x360, 640x480 and 1000x600
and at 100, 150 and 250 %. Each size is a fresh withdrawn window (no window is shown)."""
import os
import shutil
import tempfile
import tkinter as tk
import unittest

import numpy as np

from semlab.plot import (OUT_CAPTION, OUT_COLORBAR, OUT_LABELS, OUT_LEGEND, OUT_LEGEND_ENTRIES, OUT_MARKER,
                         OUT_NOTE, PLOT_KINDS, SHOWN_DATA, SHOWN_TOO_SMALL, DieMap, Histogram, ImageView,
                         LineChart, LineSeries, ScatterChart, WaferMap, set_auto_scale, set_plot_scale)
from semlab.plot import core, gallery
from semlab.plot.core import _CanvasPainter, _PilPainter, round_factor

SIZES = ((320, 260), (480, 360), (640, 480), (1000, 600))
USERS = (1.0, 1.5, 2.5)


def real_shaped(parent, w, h):
    """The charts with real-shaped data the gallery lacks (name -> chart, filled)."""
    out = {}
    rs = np.random.RandomState(4)
    r, c = np.meshgrid(np.arange(30), np.arange(20), indexing="ij")
    r, c = r.ravel(), c.ravel()
    x = 0.4 + 0.3 * c + rs.normal(0, 0.01, r.size)
    y = 0.5 + 0.25 * r + rs.normal(0, 0.01, r.size)
    for name, sel in (("align_row29", (r == 29) & (c >= 2) & (c <= 17)), ("align_col5", (c == 5) & (r >= 4) & (r <= 19))):
        dm = DieMap(parent, width=w, height=h)
        dm.set_title("Positions in die (3,-1): IMG_Topography3_glcm_homogeneity")
        dm.set_axis_labels("XLOCAL (um)", "YLOCAL (um)")
        dm.set_points(x, y, row=r, col=c, values=40 + 0.1 * x - 0.2 * y, unit="nm")
        s = np.nonzero(sel)[0]
        dm.set_alignment(x[s], y[s], ["T%d" % (k + 1) for k in range(len(s))], direction=True)
        out[name] = dm
    for n in (12, 30):
        sc = ScatterChart(parent, width=w, height=h)
        m = 900
        g = np.array(["LOT01 / W%02d (forward, offset +0)" % (i % n + 1) for i in range(m)])
        t = rs.normal(30, 3, m)
        sc.set_title("GLR_FSW_L0_LE1000 against TEM, %d wafers" % n)
        sc.set_axis_labels("TEM thickness (nm)", "GLR_FSW_L0_LE1000")
        sc.set_data(t, 0.9 * t + rs.normal(0, 1, m), groups=g, fit=True,
                    annotation="R2 = 0.84 (chance 0.05)   RMSE 1.35   n = %d   slope +0.90" % m)
        out["scatter_%d" % n] = sc
    # W7-plot-lines-markers: the Radius chart's shapes, six long wafer names, the fit and y = x entries
    rd = ScatterChart(parent, width=w, height=h)
    m = 240
    rad = rs.uniform(0, 140, m)
    rd.set_title("Predicted TEM per die against the wafer radius (LOWO)")
    rd.set_axis_labels("Wafer radius", "Predicted TEM")
    rd.set_data(rad, 40 + 0.02 * rad + rs.normal(0, 0.6, m), groups=["LOT01 / LOT01_grid_W%02d" % (i % 6 + 1)
                                                                    for i in range(m)],
                marker=np.array(["circle", "circle", "diamond", "ring"])[np.arange(m) % 4],
                marker_names={"circle": "predicted", "diamond": "TEM", "ring": "training die"},
                fit=True, identity=True, fit_label="least-squares fit", identity_label="y = x")
    out["radius_shapes"] = rd
    ln = LineChart(parent, width=w, height=h)
    series = [LineSeries("die %d" % d, 40 + rs.normal(0, 0.3, 16)) for d in range(30)]
    for k in range(6):
        series.append(LineSeries("LOT01 / W%02d mean of the care area" % (k + 1), 40 + rs.normal(0, 0.3, 16),
                                 emphasis=True))
    ln.set_title("IMG_Topography3_glcm_homogeneity across structures")
    ln.set_axis_labels("Position", "IMG_Topography3_glcm_homogeneity")
    ln.set_series(series, categories=["T%d" % (i + 1) for i in range(16)])
    out["line_long"] = ln
    im = ImageView(parent, width=w, height=h)       # no title: the zoom needs a row of its own
    im.set_image(gallery.demo_image(600, 400))
    out["image_untitled"] = im
    return out


def every_chart(parent, w, h):
    frames = [tk.Frame(parent) for _ in range(4)]
    for f in frames:
        f.pack()
    ws = gallery.build(frames[0], w, h, columns=3)
    sw = gallery.build_scale(frames[1], (w, h))
    fw = gallery.build_folds(frames[2], (w, h))
    gallery.fill(ws)
    gallery.fill_scale(sw)
    gallery.fill_folds(fw)
    ws.update(sw)
    ws.update(fw)
    ws.update(real_shaped(frames[3], w, h))
    return ws


def kind_of(c, i):
    kinds = [t[5:] for t in c.gettags(i) if t.startswith("kind:")]
    return kinds[0] if len(kinds) == 1 else None


def tolerance(k):
    """Tk's bbox of a line or a filled rectangle reaches a pixel or two past its edge (and half a
    stroke): an item that only touches the frame is not inside the plot."""
    return 2.0 + 1.5 * k


def inside_faults(c, tags=None):
    """Items of a kind other than PLOT_KINDS that reach into the plot rectangle, and items with no
    single kind tag (`tags`: only items with one of these tags)."""
    tr = c._tr
    if tr is None:
        return []
    x0, y0, x1, y1 = tr.rect
    e = tolerance(c._k)
    out = []
    items = c.find_all() if tags is None else [i for t in tags for i in c.find_withtag(t)]
    for i in items:
        kind = kind_of(c, i)
        if kind is None:
            out.append("item %d (%s, tags %s) has no kind" % (i, c.type(i), c.gettags(i)))
            continue
        if kind in PLOT_KINDS:
            continue
        bb = c.bbox(i)
        if not bb:
            continue
        if bb[2] > x0 + e and bb[0] < x1 - e and bb[3] > y0 + e and bb[1] < y1 - e:
            text = c.itemcget(i, "text") if c.type(i) == "text" else ""
            out.append("%s %s %r at %s inside the plot %s" % (kind, c.type(i), text, bb, tr.rect))
    return out


MOVED = ("legend", "caption", "label", "colorbar", "note")


def moved_text_faults(c):
    """A text of a kind that stands outside the plot (MOVED) that leaves the canvas or lies over
    another text (R-99: whole, or not drawn)."""
    w, h = c._size()
    texts = [i for i in c.find_all() if c.type(i) == "text" and c.itemcget(i, "text").strip()]
    boxes = {i: c.bbox(i) for i in texts}
    out = []
    for i in texts:
        if kind_of(c, i) not in MOVED:
            continue
        a = boxes[i]
        t = c.itemcget(i, "text")
        if a[0] < -1 or a[1] < -1 or a[2] > w + 1 or a[3] > h + 1:
            out.append("%r leaves the canvas %s" % (t, a))
        for j in texts:
            if j == i or float(c.itemcget(j, "angle") or 0) % 180:
                continue      # a slanted label's bbox is its rotated box (test_fit.text_faults)
            b = boxes[j]
            if min(a[2], b[2]) - max(a[0], b[0]) > 2 and min(a[3], b[3]) - max(a[1], b[1]) > 2:
                out.append("%r over %r" % (t, c.itemcget(j, "text")))
    return out


class GalleryOutsideTest(unittest.TestCase):
    """The walk: every widget, four sizes, three factors (display 1.0)."""

    @classmethod
    def setUpClass(cls):
        cls.root = tk.Tk()
        cls.root.withdraw()
        cls.scaling = cls.root.tk.call("tk", "scaling")
        cls.root.tk.call("tk", "scaling", 96.0 / 72.0)

    @classmethod
    def tearDownClass(cls):
        cls.root.tk.call("tk", "scaling", cls.scaling)
        cls.root.update_idletasks()
        cls.root.destroy()

    def tearDown(self):
        set_plot_scale(1.0)
        set_auto_scale(True)
        self.root.tk.call("tk", "scaling", 96.0 / 72.0)

    def test_nothing_but_data_inside_the_plot(self):
        self.walk(1.0)

    def test_at_the_owners_display(self):
        """Display 1.25 (2048x1152 at 125 %): the factors are 1.25 times larger."""
        self.walk(1.25)

    def walk(self, display):
        self.root.tk.call("tk", "scaling", display * 96.0 / 72.0)
        gave = []
        cases = 0
        for w, h in SIZES:
            for u in USERS:
                set_plot_scale(u)
                top = tk.Toplevel(self.root)
                top.withdraw()
                try:
                    charts = every_chart(top, w, h)
                    self.root.update()
                    for name, c in charts.items():
                        where = "%s %dx%d %d %% display %.2f" % (name, w, h, round(u * 100), display)
                        c.redraw()
                        self.assertEqual(c._size(), (w, h), where)
                        self.assertAlmostEqual(c._display, display, places=2)
                        s = c.shown
                        cases += 1
                        self.assertEqual(inside_faults(c), [], where)
                        self.assertEqual(moved_text_faults(c), [], where)
                        # the busy mark: never over the data
                        c.set_busy(True)
                        self.assertTrue(c.find_withtag("busy"), where)
                        self.assertEqual(inside_faults(c, ("busy",)), [], where + " busy")
                        c.set_busy(False)
                        self.check_give_way(c, s, where, gave)
                finally:
                    top.destroy()
        n = len(gallery.WIDGETS) + len(gallery.SCALE_WIDGETS) + len(gallery.FOLD_WIDGETS) + 7
        self.assertEqual(cases, len(SIZES) * len(USERS) * n)
        # at these sizes every chart fits at a smaller factor with all it has outside; what gives
        # way is walked in ShownOutsideTest on lower canvases
        print("outside: display %.2f, %d charts walked, %d drew after something gave way%s"
              % (display, cases, len(gave), (": " + "; ".join(gave[:4])) if gave else ""))

    def check_give_way(self, c, s, where, gave):
        """What is left out gave way only because the plot would not fit with it; with "Too small"
        everything that could give way did."""
        steps = c._give_way()
        if s.what == SHOWN_TOO_SMALL:
            self.assertEqual(s.left_out[:len(steps)], steps, where)
            return
        if s.what != SHOWN_DATA:
            return
        self.assertEqual(s.left_out[:c._room], steps[:c._room], where)
        if c._room:
            gave.append("%s: %s" % (where, ", ".join(steps[:c._room])))
            # one step back (the room before the last that gave way) the plot did not fit, even at
            # the display's factor
            keep = (c._room, c._k)
            c._room -= 1
            c._k = round_factor(min(c.effective_scale(), c._display)) if c._fit_search else c.effective_scale()
            try:
                self.assertLess(c._plot_slack(_CanvasPainter(c), *c._size()), 0, where)
            finally:
                c._room, c._k = keep
                c._layout_memo = None
        for what in s.outside:
            self.assertNotIn(what, steps[:c._room], where)


class ShownOutsideTest(unittest.TestCase):
    """`shown.outside` and `shown.left_out` on single charts."""

    @classmethod
    def setUpClass(cls):
        cls.root = tk.Tk()
        cls.root.withdraw()
        cls.scaling = cls.root.tk.call("tk", "scaling")
        cls.root.tk.call("tk", "scaling", 96.0 / 72.0)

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

    def charts(self, w, h):
        top = tk.Toplevel(self.root)
        top.withdraw()
        self.addCleanup(top.destroy)
        cs = real_shaped(top, w, h)
        self.root.update()
        for c in cs.values():
            c.redraw()
        return cs

    def test_wide_and_narrow(self):
        cs = self.charts(640, 480)
        s = cs["scatter_12"].shown
        self.assertEqual(s.what, SHOWN_DATA)
        self.assertEqual(s.outside, (OUT_LEGEND, OUT_CAPTION))
        self.assertEqual(s.left_out, ())
        self.assertTrue(cs["scatter_12"]._legend_shown(_CanvasPainter(cs["scatter_12"]), 640))
        s = cs["scatter_30"].shown
        self.assertIn(OUT_LEGEND_ENTRIES, s.left_out)        # 30 entries: 12 listed, "+N more"
        s = cs["align_row29"].shown
        self.assertEqual(set(s.outside), {OUT_LABELS, OUT_COLORBAR})
        self.assertEqual(cs["image_untitled"].shown.outside, (OUT_NOTE,))
        cs = self.charts(320, 260)          # narrow: the legend under the plot, in rows
        c = cs["scatter_12"]
        s = c.shown
        self.assertEqual(s.what, SHOWN_DATA)
        self.assertIn(OUT_LEGEND, s.outside)
        self.assertFalse(c._legend_shown(_CanvasPainter(c), 320))
        legend = [i for i in c.find_withtag("kind:legend") if c.type(i) == "text"]
        self.assertTrue(legend)
        self.assertTrue(all(c.bbox(i)[1] >= c._tr.y1 for i in legend))
        self.assertIn(OUT_LEGEND_ENTRIES, s.left_out)

    def test_a_low_canvas_lets_the_legend_and_labels_give_way(self):
        """At 150 % on a canvas too low for the legend under the plot and the caption, they give
        way in order, and the chart still draws (it would have said "Too small")."""
        set_plot_scale(1.5)
        cs = self.charts(320, 170)
        c = cs["scatter_30"]
        s = c.shown
        self.assertEqual(s.what, SHOWN_DATA, s)
        self.assertTrue(c._room >= 1, s)
        self.assertEqual(s.left_out[:c._room], c._give_way()[:c._room])
        d = cs["align_col5"]
        self.assertIn(d.shown.what, (SHOWN_DATA, SHOWN_TOO_SMALL))
        if d.shown.what == SHOWN_TOO_SMALL:
            self.assertIn(OUT_LABELS, d.shown.left_out)

    def hist(self, w, h):
        top = tk.Toplevel(self.root)
        top.withdraw()
        self.addCleanup(top.destroy)
        c = Histogram(top, width=w, height=h)
        c.pack()
        c.set_title("Permutation test")
        c.set_data(gallery.permutation_r2(), marker=0.9, marker_label="observed R2 0.90   p = 0.005")
        self.root.update()
        c.redraw()
        self.assertEqual(c._size(), (w, h))
        return c

    def test_histogram_marker_label_gives_way(self):
        c = self.hist(300, 320)
        self.assertEqual(c.shown.outside, (OUT_MARKER,))
        self.assertEqual(c.shown.left_out, ())
        for h in range(160, 60, -4):        # lower until the label gives way, then "Too small"
            c = self.hist(300, h)
            s = c.shown
            if s.left_out:
                self.assertEqual(s.left_out, (OUT_MARKER,), h)
                self.assertNotIn(OUT_MARKER, s.outside)
                self.assertFalse([i for i in c.find_withtag("kind:label")], h)
                break
        else:
            self.fail("the marker label never gave way")


class _RecordingPil(_PilPainter):
    """A Pillow painter that keeps the box of every text it draws, with its kind."""

    def __init__(self, *a, **k):
        _PilPainter.__init__(self, *a, **k)
        self.texts = []

    def text(self, x, y, s, anchor="nw", color=core.TEXT, size=core.TICK_PX, bold=False, angle=0, wrap=None,
             justify="left"):
        if s and not angle:
            lines = str(s).split("\n")
            tw = max(self.text_width(t, size, bold) for t in lines)
            th = self.text_height(size) * len(lines)
            ox, oy = core._anchor_offset(anchor, tw, th)
            self.texts.append((self.kind, s, (x + ox, y + oy, x + ox + tw, y + oy + th)))
        return _PilPainter.text(self, x, y, s, anchor, color, size, bold, angle, wrap, justify)


class ExportOutsideTest(unittest.TestCase):
    """`export_png` follows the rule: the same render with Pillow puts no text of another kind
    inside the plot, at its own fit (Pillow's widths)."""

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

    def test_export(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        orig = core._PilPainter
        core._PilPainter = _RecordingPil
        self.addCleanup(setattr, core, "_PilPainter", orig)
        checked = 0
        for (w, h) in ((320, 260), (640, 480)):
            for u in (1.0, 2.5):
                set_plot_scale(u)
                top = tk.Toplevel(self.root)
                top.withdraw()
                try:
                    charts = real_shaped(top, w, h)
                    hist = Histogram(top, width=w, height=h)
                    hist.set_data(gallery.permutation_r2(), marker=0.9, marker_label="observed R2 0.90   p = 0.005")
                    charts["hist"] = hist
                    wm = WaferMap(top, width=w, height=h)
                    xi, yi, v = gallery.demo_wafer_dies()
                    wm.set_dies(xi, yi, v, unit="nm")
                    charts["wafer"] = wm
                    self.root.update()
                    for name, c in charts.items():
                        seen = {}
                        render = c._render

                        def rec(p, ww, hh, render=render, seen=seen):
                            seen["p"], seen["tr"] = p, render(p, ww, hh)
                            return seen["tr"]
                        c._render = rec
                        c.export_png(os.path.join(folder, "x.png"), scale=1)
                        c._render = render
                        tr = seen["tr"]
                        if tr is None:
                            continue
                        x0, y0, x1, y1 = tr.rect
                        for kind, s, b in seen["p"].texts:
                            if kind in PLOT_KINDS:
                                continue
                            self.assertFalse(b[2] > x0 + 1 and b[0] < x1 - 1 and b[3] > y0 + 1 and b[1] < y1 - 1,
                                             "%s %dx%d %d%%: %s %r at %s in the plot %s"
                                             % (name, w, h, u * 100, kind, s, b, tr.rect))
                        checked += 1
                finally:
                    top.destroy()
        self.assertGreater(checked, 20)


if __name__ == "__main__":
    unittest.main()
