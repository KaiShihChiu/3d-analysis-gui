"""W6-plot-grid (D-47 keeps the grid inside the plot): every chart kind that draws a grid has its
grid lines, of kind `grid`, inside the plot rectangle at the ticks, on the canvas and in the export,
at 480x360, 720x540 and 900x520 and at display 1.0 and 1.25 (R-189).

After W5-plot-outside the legend and the caption take room beside and under the plot, so plots got
a few pixels lower. `_numeric_ticks` asked `tick_step` for int(height / 42 k) ticks, and the step
nearest such an n can halve the ticks when n drops by one: the parity plot at 480x360 (export, 249
px high) went from 7 y ticks to 3 (n 6 -> 5: 25, 30, 35), and its grid with it, three faint lines
that read as none; the die map at 900x520 from 9 to 4. A numeric axis now takes n or n + 1,
whichever gives a count nearer the height's own target. `GridDensityTest` holds that: a numeric y
axis draws at least `MIN_SHARE` of the grid lines its height asks for (one per 42 k px).

Each size is a fresh withdrawn window (nothing is shown; R-102)."""
import os
import shutil
import tempfile
import tkinter as tk
import unittest

from semlab.plot import PLOT_KINDS, Histogram, gallery, set_auto_scale, set_plot_scale
from semlab.plot import core
from semlab.plot.core import KIND_GRID, _CanvasPainter, _PilPainter

from tests.plot.test_outside import inside_faults, tolerance

SIZES = ((480, 360), (720, 540), (900, 520))
DISPLAYS = (1.0, 1.25)
# the gallery charts that draw a grid, one or more per chart kind
GRID_CHARTS = ("scatter", "parity", "raster", "line", "box", "bars", "vbars", "diemap", "wpoints",
               "hist_far")
TARGET_Y = 42.0          # px per y tick at k 1 (`Chart._numeric_ticks`)
# the y grid lines drawn, at least this share of the count the plot's height asks for: of two nice
# steps (2 or 2.5 apart) the count nearer the target keeps about 2/3 of it, less a line at the ends
MIN_SHARE = 0.6


def grid_charts(parent, w, h):
    frames = [tk.Frame(parent) for _ in range(2)]
    for f in frames:
        f.pack()
    ws = gallery.build(frames[0], w, h, columns=3)
    fw = gallery.build_folds(frames[1], (w, h))
    gallery.fill(ws)
    gallery.fill_folds(fw)
    ws.update(fw)
    return {n: ws[n] for n in GRID_CHARTS}


def canvas_grid(c):
    """(x of the vertical grid lines, y of the horizontal ones) of kind grid, drawn in the GRID
    colour (the die map's guides are of kind grid too, in their own colours)."""
    xs, ys = [], []
    for i in c.find_withtag("kind:" + KIND_GRID):
        if c.type(i) != "line" or c.itemcget(i, "fill").lower() != core.GRID:
            continue
        x0, y0, x1, y1 = c.coords(i)[:4]
        if abs(x0 - x1) < 0.01:
            xs.append(x0)
        elif abs(y0 - y1) < 0.01:
            ys.append(y0)
    return sorted(xs), sorted(ys)


def numeric_y(c, p, tr):
    """True when the chart's y ticks are `_numeric_ticks`' (not whole numbers, counts or categories;
    a histogram's counts take `int_ticks`, which may agree by chance)."""
    if isinstance(c, Histogram):
        return False
    return c._ticks_y(p, tr) == c._numeric_ticks(p, tr.ylo, tr.yhi, tr.y1 - tr.y0, False)


def share(ys, rect, k):
    """The y grid lines drawn, over the number the plot's height asks for (one per 42 k px)."""
    return len(ys) / ((rect[3] - rect[1]) / (TARGET_Y * k))


class _GridPil(_PilPainter):
    """A Pillow painter that keeps the grid lines it draws (and the plot's transform)."""

    def __init__(self, *a, **kw):
        _PilPainter.__init__(self, *a, **kw)
        self.grid = []

    def line(self, coords, color, width=1.0, dash=False, arrow=False, capstyle="round"):
        if self.kind == KIND_GRID and color == core.GRID and len(coords) == 4:
            self.grid.append(tuple(float(v) for v in coords))
        return _PilPainter.line(self, coords, color, width, dash, arrow, capstyle)


class _Walk(unittest.TestCase):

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

    def tearDown(self):
        set_plot_scale(1.0)
        set_auto_scale(True)
        self.root.tk.call("tk", "scaling", self.scaling)

    def walk(self, check):
        cases = 0
        for display in DISPLAYS:
            self.root.tk.call("tk", "scaling", display * 96.0 / 72.0)
            for w, h in SIZES:
                top = tk.Toplevel(self.root)
                top.withdraw()
                try:
                    charts = grid_charts(top, w, h)
                    self.root.update()
                    for name, c in charts.items():
                        c.redraw()
                        where = "%s %dx%d display %.2f" % (name, w, h, display)
                        self.assertAlmostEqual(c._display, display, places=2, msg=where)
                        self.assertIsNotNone(c._tr, where)
                        check(c, where)
                        cases += 1
                finally:
                    top.destroy()
        self.assertEqual(cases, len(DISPLAYS) * len(SIZES) * len(GRID_CHARTS))


class GridInsideTest(_Walk):
    """Every chart kind with a grid: its lines are of kind grid, inside the plot, at the ticks."""

    def test_grid_lines_inside_the_plot_at_the_ticks(self):
        self.walk(self.check)

    def check(self, c, where):
        tr = c._tr
        x0, y0, x1, y1 = tr.rect
        e = tolerance(c._k)
        p = _CanvasPainter(c)
        xs, ys = canvas_grid(c)
        self.assertIn(KIND_GRID, PLOT_KINDS)
        self.assertEqual(inside_faults(c), [], where)
        if c._grid_x():
            want = sorted(tr.px(v) for v, _ in c._ticks_x(p, tr))
            self.assertGreaterEqual(len(want), 2, where + ": x ticks")
            self.assertEqual(len(xs), len(want), where + ": a vertical grid line per x tick")
            for a, b in zip(xs, want):
                self.assertAlmostEqual(a, b, delta=0.5, msg=where)
                self.assertTrue(x0 - e <= a <= x1 + e, where)
        else:
            self.assertEqual(xs, [], where)
        if c._grid_y():
            want = sorted(tr.py(v) for v, _ in c._ticks_y(p, tr))
            self.assertGreaterEqual(len(want), 2, where + ": y ticks")
            self.assertEqual(len(ys), len(want), where + ": a horizontal grid line per y tick")
            for a, b in zip(ys, want):
                self.assertAlmostEqual(a, b, delta=0.5, msg=where)
                self.assertTrue(y0 - e <= a <= y1 + e, where)
        else:
            self.assertEqual(ys, [], where)
        # every grid line spans the plot, no further
        for i in c.find_withtag("kind:" + KIND_GRID):
            if c.type(i) == "line" and c.itemcget(i, "fill").lower() == core.GRID:
                bb = c.bbox(i)
                self.assertTrue(bb[0] >= x0 - e and bb[2] <= x1 + e and bb[1] >= y0 - e and bb[3] <= y1 + e,
                                "%s: grid line %s outside the plot %s" % (where, bb, tr.rect))


class GridDensityTest(_Walk):
    """A numeric y axis draws at least `MIN_SHARE` of the grid lines its height asks for, on the
    canvas and in the export (where Pillow's text heights make the plot a few pixels lower)."""

    def judge(self, what, seen):
        """Every case short of `MIN_SHARE`, listed at once (a chart kind each line)."""
        self.assertTrue(seen)
        if os.environ.get("GRID_VERBOSE"):
            for r, n, where in seen:
                print("%s %-34s %2d lines  share %.2f" % (what, where, n, r))
        short = ["%s: %d y grid lines, %.2f of the %.1f its height asks for" % (where, n, r, n / r)
                 for r, n, where in seen if r < MIN_SHARE]
        print("grid: %s, fewest y grid lines for the height %.2f (%d lines, %s)" % ((what,) + min(seen)))
        self.assertEqual(short, [], what)

    def test_canvas(self):
        seen = []

        def check(c, where):
            if not c._grid_y() or not numeric_y(c, _CanvasPainter(c), c._tr):
                return
            ys = canvas_grid(c)[1]
            seen.append((share(ys, c._tr.rect, c._k), len(ys), where))

        self.walk(check)
        self.judge("canvas", seen)

    def test_export(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        made = []
        orig = core._PilPainter

        def painter(*a, **kw):
            q = _GridPil(*a, **kw)
            made.append(q)
            return q

        core._PilPainter = painter
        self.addCleanup(setattr, core, "_PilPainter", orig)
        seen = []

        def check(c, where):
            if not c._grid_y() or not numeric_y(c, _CanvasPainter(c), c._tr):
                return
            del made[:]
            drawn = []
            render = c._render

            def keep(p, w, h):
                tr = render(p, w, h)
                drawn.append((p, tr))
                return tr

            c._render = keep
            try:
                c.export_png(os.path.join(folder, "c.png"), scale=1)
            finally:
                del c._render
            q, tr = drawn[-1]
            self.assertIs(q, made[-1], where)
            self.assertIsNotNone(tr, where)
            ys = sorted(y0 for x0, y0, x1, y1 in q.grid if abs(y0 - y1) < 0.01)
            seen.append((share(ys, tr.rect, q.k), len(ys), where))

        self.walk(check)
        self.judge("export", seen)


if __name__ == "__main__":
    unittest.main()
