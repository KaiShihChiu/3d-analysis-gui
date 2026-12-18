"""The die map's points as one canvas image (W3-plot-diemap-paint, inbox E-229).

Up to `POINTS_VECTOR_MAX` visible points, `DieMap` draws its points and the guides under them into
one image (`PointLayer.draw(image_max=)`), so a tab switch paints one image instead of 600 ovals. What
must not change: the items around it (rings, labels, arrow), hover, the PNG export, and, on Windows,
the pixels on the screen: the image is drawn with Tk's own GDI calls (`semlab.plot._tklook`).

The pixel tests read a cloaked window (tests/plot/_background.py, D-18) with PrintWindow
(`tests.plot.paint_probe.capture`); elsewhere than Windows they are skipped.
"""
import os
import shutil
import sys
import tempfile
import tkinter as tk
import types
import unittest

import numpy as np
from PIL import Image

from semlab.plot import DieMap, set_auto_scale, set_plot_scale
from semlab.plot.core import POINTS_VECTOR_MAX, TK_LOOK
from semlab.plot.gallery import scale_grid_layout, scale_line_layout


def kinds(c):
    out = {}
    for i in c.find_withtag("content"):
        out[c.type(i)] = out.get(c.type(i), 0) + 1
    return out


def fill_grid(c, n=600):
    x, y, r, col, v = scale_grid_layout()
    x, y, r, col, v = x[:n], y[:n], r[:n], col[:n], v[:n]
    sel = np.nonzero((r == 7) & (col >= 3) & (col <= 26))[0]
    with c.batch():
        c.set_points(x, y, row=r, col=col, values=v, unit="nm")
        if len(sel):
            c.set_alignment(x[sel], y[sel], ["T%d" % (k + 1) for k in range(len(sel))])
    return x, y, sel


class ImageItemsTest(unittest.TestCase):
    """What the canvas holds, on a withdrawn root (no paint needed)."""

    @classmethod
    def setUpClass(cls):
        cls.root = tk.Tk()
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.root.update_idletasks()
        cls.root.destroy()

    def make(self, w=700, h=500):
        top = tk.Toplevel(self.root)       # its own window: a sized chart is never clipped (R-102)
        top.withdraw()
        self.addCleanup(top.destroy)
        c = DieMap(top, width=w, height=h)
        c.pack()
        top.update()
        self.assertEqual(c._size(), (w, h))
        return c

    def test_600_points_are_one_image_and_the_rest_stays(self):
        c = self.make()
        x, y, sel = fill_grid(c)
        got = kinds(c)
        self.assertTrue(c._pts.imaged)
        self.assertFalse(c._pts.rastered)
        self.assertEqual(got.get("image"), 1, got)
        # the aligned series stays canvas items: a ring and a point per aligned position
        self.assertEqual(got.get("oval"), 2 * len(sel), got)
        arrows = [i for i in c.find_all() if c.type(i) == "line" and c.itemcget(i, "arrow") == "last"]
        self.assertEqual(len(arrows), 1)
        for i in (0, 123, 599):       # hover names any point, as before
            tr = c._tr
            self.assertEqual(c._hit(tr.px(x[i]), tr.py(y[i])), i)
        self.assertLess(sum(got.values()), 250, got)    # 837 items before

    def test_zero_draws_ovals_as_before(self):
        c = self.make()
        DieMap.POINTS_IMAGE_MAX = 0
        self.addCleanup(setattr, DieMap, "POINTS_IMAGE_MAX", POINTS_VECTOR_MAX)
        fill_grid(c)
        got = kinds(c)
        self.assertFalse(c._pts.imaged)
        self.assertNotIn("image", got)
        self.assertGreaterEqual(got.get("oval"), 600)

    def test_every_count_up_to_the_vector_limit_is_an_image(self):
        c = self.make()
        for n in (1, 15, 150, 600):
            fill_grid(c, n)
            self.assertTrue(c._pts.imaged, n)
            self.assertEqual(kinds(c).get("image"), 1, n)

    def test_selection_paints_the_overlay_only(self):
        c = self.make()
        x, y, _ = fill_grid(c)
        content = c.find_withtag("content")
        tr = c._tr
        c._on_press(types.SimpleNamespace(x=tr.px(x[10]), y=tr.py(y[10])))
        c._on_release(types.SimpleNamespace(x=tr.px(x[10]), y=tr.py(y[10])))
        self.assertEqual(c.find_withtag("content"), content)
        self.assertTrue(c.find_withtag("overlay"))

    def test_the_export_is_drawn_as_before(self):
        c = self.make()
        fill_grid(c)
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        c.export_png(os.path.join(d, "image.png"), 1)
        DieMap.POINTS_IMAGE_MAX = 0
        self.addCleanup(setattr, DieMap, "POINTS_IMAGE_MAX", POINTS_VECTOR_MAX)
        c.redraw()
        c.export_png(os.path.join(d, "ovals.png"), 1)
        a = np.asarray(Image.open(os.path.join(d, "image.png")))
        b = np.asarray(Image.open(os.path.join(d, "ovals.png")))
        self.assertTrue((a == b).all())


@unittest.skipUnless(sys.platform == "win32" and TK_LOOK, "Tk's GDI look: Windows only")
class SamePixelsTest(unittest.TestCase):
    """The screen shows the same pixels with the image as with the ovals."""

    def setUp(self):
        from ._background import background
        set_auto_scale(True)
        self.root = tk.Tk()
        try:
            self.mode = background(self.root, "740x540")
        except unittest.SkipTest:
            self.root.destroy()
            raise
        if self.mode != "cloaked":
            self.root.destroy()
            self.skipTest("not cloaked (%s): no pixels to read" % self.mode)
        self.addCleanup(self.root.destroy)
        self.addCleanup(set_plot_scale, 1.0)

    def shot(self, c):
        from .paint_probe import capture
        self.root.update()
        return np.asarray(capture(c, int(self.root.wm_frame(), 16)).convert("RGB")).astype(int)

    def both(self, c, fill):
        fill(c)
        img = self.shot(c)
        self.assertTrue(c._pts.imaged)
        DieMap.POINTS_IMAGE_MAX = 0
        try:
            c.redraw()
            ovals = self.shot(c)
        finally:
            DieMap.POINTS_IMAGE_MAX = POINTS_VECTOR_MAX
        self.assertFalse(c._pts.imaged)
        diff = (np.abs(img - ovals).sum(axis=2) > 30).sum()
        return diff, img.shape[0] * img.shape[1]

    def test_grid_and_line_at_100_and_150_percent(self):
        for user in (1.0, 1.5):
            set_plot_scale(user)
            for layout in ("grid", "line"):
                c = DieMap(self.root, width=700, height=500)
                c.pack()
                self.root.update()

                def fill(c, layout=layout):
                    if layout == "grid":
                        fill_grid(c)
                    else:
                        x, y, r, col, v = scale_line_layout()
                        with c.batch():
                            c.set_points(x, y, row=r, col=col, values=v, unit="nm")
                            c.set_alignment(x[200:280], y[200:280], ["T%d" % (k + 1) for k in range(80)])
                diff, n = self.both(c, fill)
                c.destroy()
                print("\n  %s at %d %%: %d of %d pixels differ" % (layout, user * 100, diff, n), end="")
                self.assertEqual(diff, 0, (layout, user))

    def test_outlined_points(self):
        c = DieMap(self.root, width=700, height=500)
        c.pack()
        self.root.update()
        diff, n = self.both(c, lambda c: fill_grid(c, 150))     # up to OUTLINE_MAX: white outlines
        self.assertLessEqual(diff, n // 1000)                    # 129 when probed (the outline's arc)


@unittest.skipUnless(sys.platform == "win32", "GDI: Windows only")
class TkLookPainterTest(unittest.TestCase):
    """`TkLookPainter` against Tk's canvas items, lines of every pen width and dash style used.

    The capture (`paint_probe.capture`) waits for this window's drawn frame and retries a read that
    is not drawn, of the wrong size or of another window (E-494); it never looks at the content, so
    one wrong pixel on either side still fails (the two `one_wrong_pixel` cases)."""

    def window(self):
        from ._background import background
        root = tk.Tk()
        try:
            mode = background(root, "620x440")
        except unittest.SkipTest:
            root.destroy()
            raise
        self.addCleanup(root.destroy)
        if mode != "cloaked":
            self.skipTest("not cloaked: no pixels to read")
        return root

    def both(self, wrong_on=None):
        """(Tk's pixels, the painter's pixels, tries the capture took); `wrong_on` "tk" or "painter"
        adds one pixel of another colour at (300, 200) on that side."""
        from semlab.plot._tklook import TkLookPainter
        from .paint_probe import capture
        root = self.window()
        W, H = 600, 420
        c = tk.Canvas(root, width=W, height=H, bg="white", highlightthickness=0)
        c.pack()
        rs = np.random.RandomState(7)
        lines = []
        y = 10.3
        for k in (1.0, 1.25, 1.55, 1.9, 2.3, 2.75, 3.2):
            for gw in (1.0, 1.5):
                for dash in (False, True):
                    lines.append(([20.3, y, 300.7, y + 3.4, 580.2, y + 1.1], k, gw, dash))
                    y += 9
        ovals = [(rs.uniform(15, 585), rs.uniform(275, 410), rs.choice([1.6, 2.5, 3.6, 4.5, 5.58, 6.97]))
                 for _ in range(80)]
        c.create_line(150.3, 5, 150.3, 270, fill="#ebebeb", width=1.0)   # under the dashes: their gaps show it
        for co, k, gw, dash in lines:
            kw = {"fill": "#00a000", "width": gw * k, "capstyle": "round"}
            if dash:
                kw["dash"] = (max(1, int(round(4 * k))), max(1, int(round(3 * k))))
            c.create_line(*co, **kw)
        for cx, cy, r in ovals:
            c.create_oval(cx - r, cy - r, cx + r, cy + r, fill="#3355aa", outline="", width=0)
        if wrong_on == "tk":
            c.create_rectangle(300, 200, 301, 201, fill="#ff0000", outline="", width=0)
        root.update()
        shot = capture(c, int(root.wm_frame(), 16))
        tk_px = np.asarray(shot.convert("RGB")).astype(int)
        p = TkLookPainter(W, H, 0, 0, 1.0, "#ffffff")
        p.line([150.3, 5, 150.3, 270], "#ebebeb", 1.0)
        for co, k, gw, dash in lines:
            p.k = k
            p.line(co, "#00a000", gw, dash=dash)
        p.k = 1.0
        for cx, cy, r in ovals:
            p.oval(cx, cy, r, fill="#3355aa")
        if wrong_on == "painter":
            p.rect(300, 200, 301, 201, fill="#ff0000")
        ours = np.asarray(p.image()).astype(int)
        return tk_px, ours, shot.info["tries"]

    def test_lines_and_ovals_match_tk(self):
        tk_px, ours, tries = self.both()
        diff = np.abs(ours - tk_px).sum(axis=2) > 30
        self.assertEqual(int(diff.sum()), 0, "pixels unlike Tk's at rows %s (capture: this window's drawn frame, "
                         "try %d)" % (sorted(set(np.nonzero(diff)[0].tolist()))[:12], tries))

    def test_one_wrong_pixel_still_fails(self):
        for side in ("painter", "tk"):
            with self.subTest(side=side):
                tk_px, ours, tries = self.both(side)
                diff = np.abs(ours - tk_px).sum(axis=2) > 30
                # the capture took this window's frame as it is, the wrong pixel in it or not ...
                self.assertGreaterEqual(tries, 1)
                # ... and the comparison finds that one pixel, no more, no less
                self.assertEqual(np.argwhere(diff).tolist(), [[200, 300]], side)


if __name__ == "__main__":
    unittest.main()
