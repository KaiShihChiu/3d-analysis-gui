"""The points' image when the Windows GDI calls fail (W3-plot-image-fallback).

`core.PointLayer._draw_point_image` draws the die map's points into one image with Tk's own GDI
calls (`semlab.plot._tklook.TkLookPainter`). When those fail (no device context or bitmap: handles
used up, an image too large; a pen, brush, Pie, Arc or Polyline that returns 0), the chart still
draws: the points become canvas ovals, as with `DieMap.POINTS_IMAGE_MAX = 0`, which show the same
pixels; the failure is said once on stderr, and the next render tries GDI again. No GDI object is
left behind, half way through `__init__` or half way through a drawing.

Each failure is forced with `GdiStub` in place of `_tklook._gdi()`: the real gdi32 functions, one of
them returning 0 after a number of calls (or `_gdi()` itself raising), every handle made and deleted
recorded. Windows only.
"""
import contextlib
import ctypes
import io
import sys
import tkinter as tk
import unittest
from unittest import mock

import numpy as np

from semlab.plot import DieMap, core, set_plot_scale
from semlab.plot.core import TK_LOOK
from .test_point_image import fill_grid, kinds

WIN = sys.platform == "win32" and TK_LOOK
MAKERS = ("CreateCompatibleDC", "CreateDIBSection", "CreatePen", "ExtCreatePen", "CreateSolidBrush")


def tklook():
    from semlab.plot import _tklook
    return _tklook


class GdiStub:
    """gdi32 as `_tklook._gdi()` gives it, but `fail` returns 0 from its call number `after + 1` on
    (without calling the real function); records the handles made and deleted and every object
    selected."""

    def __init__(self, fail=None, after=0):
        self._real = tklook()._gdi()
        self.fail, self.after = fail, after
        self.calls = {}
        self.made, self.deleted, self.selected = [], [], []

    def __getattr__(self, name):
        real = getattr(self._real, name)

        def call(*a):
            n = self.calls[name] = self.calls.get(name, 0) + 1
            if name == self.fail and n > self.after:
                return 0
            res = real(*a)
            if name in MAKERS and res:
                self.made.append(int(res))
            elif name in ("DeleteObject", "DeleteDC"):
                self.deleted.append(int(a[0]))
            elif name == "SelectObject":
                self.selected.append(a[1])
            return res
        return call

    def forced(self):
        return self.calls.get(self.fail, 0) > self.after

    def leaked(self):
        """Handles made and not deleted (a multiset difference)."""
        left = list(self.made)
        for h in self.deleted:
            if h in left:
                left.remove(h)
        return left


def gui_objects():
    """The process' count of GDI objects (user32 GetGuiResources(process, GR_GDIOBJECTS))."""
    u = ctypes.WinDLL("user32")
    k = ctypes.WinDLL("kernel32")
    k.GetCurrentProcess.restype = ctypes.c_void_p
    u.GetGuiResources.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    return int(u.GetGuiResources(k.GetCurrentProcess(), 0))


@unittest.skipUnless(WIN, "GDI: Windows only")
class PainterFailureTest(unittest.TestCase):
    """`TkLookPainter` itself: every failure raises OSError and frees what was made."""

    def painter(self, stub, w=60, h=40):
        with mock.patch.object(tklook(), "_gdi", lambda: stub):
            return tklook().TkLookPainter(w, h, 0, 0, 1.0, "#ffffff")

    def test_free_when_init_fails_before_the_bitmap_is_selected(self):
        # CreateDIBSection fails: __init__ calls _free before _old_bmp, _pens and _brushes exist
        stub = GdiStub("CreateDIBSection")
        with self.assertRaises(OSError):        # not AttributeError from _free
            self.painter(stub)
        self.assertTrue(stub.forced())
        self.assertEqual(stub.calls.get("DeleteDC"), 1)
        self.assertEqual(stub.leaked(), [])
        self.assertEqual(len(stub.made), 1)     # the device context, deleted
        # the same state built by hand: only _g and _dc set; _free twice, then __del__
        stub = GdiStub()
        p = tklook().TkLookPainter.__new__(tklook().TkLookPainter)
        p._g = stub
        p._dc = stub.CreateCompatibleDC(None)
        for name in ("_old_bmp", "_pens", "_brushes", "_bmp", "_old_pen"):
            self.assertFalse(hasattr(p, name), name)
        p._free()
        p._free()
        p.__del__()
        self.assertEqual(stub.calls.get("DeleteDC"), 1)
        self.assertEqual(stub.leaked(), [])

    def test_no_device_context(self):
        stub = GdiStub("CreateCompatibleDC")
        with self.assertRaises(OSError):
            self.painter(stub)
        self.assertEqual(stub.leaked(), [])     # a bitmap made with no DC is deleted too

    def test_bitmap_not_selected(self):
        stub = GdiStub("SelectObject")
        with self.assertRaises(OSError):
            self.painter(stub)
        self.assertEqual(stub.leaked(), [])

    def test_an_image_too_large_for_gdi(self):
        before = gui_objects()
        for _ in range(50):
            with self.assertRaises(OSError):
                tklook().TkLookPainter(100000, 100000, 0, 0, 1.0, "#ffffff")    # 40 GB
        self.assertLessEqual(gui_objects(), before)

    def draw_all(self, p):
        p.line([2, 3, 50, 3], "#ebebeb", 1)
        p.line([2, 6, 50, 9], "#00a000", 1, dash=True)
        p.line([2, 12, 50, 12], "#0000a0", 2.0)
        p.line([2, 16, 50, 18], "#a00000", 2.0, dash=True)
        p.ovals([10, 20, 30], [30, 30, 30], 3.5, ["#3355aa", "#aa5533", "#33aa55"], "#ffffff", 1.0)

    def test_every_call_that_fails_raises_and_frees(self):
        for fail in ("CreatePen", "ExtCreatePen", "CreateSolidBrush", "Pie", "Arc", "Polyline"):
            with self.subTest(fail=fail):
                stub = GdiStub(fail, after=1)   # one made (or drawn) before the failure
                p = self.painter(stub)
                with self.assertRaises(OSError):
                    self.draw_all(p)
                self.assertTrue(stub.forced())
                self.assertNotIn(0, list(p._pens.values()) + list(p._brushes.values()))
                self.assertNotIn(0, stub.selected)
                self.assertNotIn(None, stub.selected)
                p._free()
                self.assertEqual(stub.leaked(), [], fail)

    def test_nothing_fails_nothing_left(self):
        stub = GdiStub()
        p = self.painter(stub)
        self.draw_all(p)
        img = p.image()
        self.assertEqual(img.size, (60, 40))
        self.assertGreater(len(stub.made), 5)
        self.assertEqual(stub.leaked(), [])


# a chart's failures: what fails, after how many calls, and the drawing that reaches it
CASES = (
    ("_gdi raises", None, 0, "grid"),
    ("CreateCompatibleDC", "CreateCompatibleDC", 0, "grid"),
    ("CreateDIBSection", "CreateDIBSection", 0, "grid"),
    ("CreatePen", "CreatePen", 2, "grid"),
    ("ExtCreatePen", "ExtCreatePen", 1, "grid x2"),  # plot factor 2: lines 2 px and more, geometric
    ("CreateSolidBrush", "CreateSolidBrush", 2, "grid"),
    ("Pie", "Pie", 300, "grid"),                     # half the points drawn
    ("Arc", "Arc", 50, "outlined"),                  # 150 points: white outlines
    ("Polyline", "Polyline", 3, "grid"),
)


def draw(c, layout):
    n = 150 if layout == "outlined" else 600
    fill_grid(c, n)
    return n


@contextlib.contextmanager
def failing(case):
    name, fail, after, _ = case
    stub = GdiStub(fail, after)
    if fail is None:
        def gdi():
            stub.calls["_gdi"] = stub.calls.get("_gdi", 0) + 1
            raise OSError("no gdi32 (forced)")
        stub.fail, stub.after = "_gdi", 0
    else:
        def gdi():
            return stub
    with mock.patch.object(tklook(), "_gdi", gdi):
        yield stub


@unittest.skipUnless(WIN, "GDI: Windows only")
class ChartFallbackTest(unittest.TestCase):
    """A DieMap whose image cannot be drawn draws its points as ovals; said once; tried again."""

    @classmethod
    def setUpClass(cls):
        cls.root = tk.Tk()
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.root.update_idletasks()
        cls.root.destroy()

    def setUp(self):
        self.addCleanup(setattr, core, "_GDI_FAILURE_SAID", core._GDI_FAILURE_SAID)
        self.addCleanup(set_plot_scale, 1.0)
        core._GDI_FAILURE_SAID = False

    def make(self):
        top = tk.Toplevel(self.root)
        top.withdraw()
        self.addCleanup(top.destroy)
        c = DieMap(top, width=700, height=500)
        c.pack()
        top.update()
        self.assertEqual(c._size(), (700, 500))
        return c

    def test_each_failure_draws_ovals_says_once_and_retries(self):
        for case in CASES:
            with self.subTest(case=case[0]):
                core._GDI_FAILURE_SAID = False
                set_plot_scale(2.0 if case[3] == "grid x2" else 1.0)
                c = self.make()
                err = io.StringIO()
                with contextlib.redirect_stderr(err), failing(case) as stub:
                    n = draw(c, case[3])          # nothing raises
                    for _ in range(3):
                        c.redraw()
                self.assertTrue(stub.forced(), "the failure was not reached")
                self.assertEqual(stub.leaked(), [])
                got = kinds(c)
                self.assertFalse(c._pts.imaged)
                self.assertNotIn("image", got)
                self.assertGreaterEqual(got.get("oval", 0), n, got)
                said = err.getvalue()
                self.assertEqual(said.count("semlab.plot:"), 1, said)   # once in 4 renders
                self.assertIn("ovals", said)
                i = int(c._pts.index[c._pts._vis[0]])   # hover still names the points
                self.assertEqual(c._pts.hit(c._pts._px[0], c._pts._py[0]), i)
                c.redraw()                       # GDI back: the next render is an image again
                self.assertTrue(c._pts.imaged)
                self.assertEqual(kinds(c).get("image"), 1)

    def test_the_fallback_is_the_ovals_drawing(self):
        """The same items as `POINTS_IMAGE_MAX = 0` (the drawing tested pixel for pixel against
        the image in test_point_image.SamePixelsTest)."""
        c = self.make()
        with contextlib.redirect_stderr(io.StringIO()), failing(CASES[2]):
            fill_grid(c)
            failed = [(c.type(i), tuple(c.coords(i))) for i in c.find_withtag("content")]
        DieMap.POINTS_IMAGE_MAX = 0
        try:
            c.redraw()
            ovals = [(c.type(i), tuple(c.coords(i))) for i in c.find_withtag("content")]
        finally:
            DieMap.POINTS_IMAGE_MAX = core.POINTS_VECTOR_MAX
        self.assertEqual(failed, ovals)

    def test_gdi_objects_do_not_grow_over_200_renders(self):
        c = self.make()
        fill_grid(c)
        for _ in range(5):
            c.redraw()
        self.root.update_idletasks()
        counts = {"start": gui_objects()}
        for _ in range(200):
            c.redraw()
        self.root.update_idletasks()
        counts["no failure"] = gui_objects()
        self.assertTrue(c._pts.imaged)
        for case in (CASES[2], CASES[3], CASES[6]):    # in __init__, a pen, half the ovals
            with contextlib.redirect_stderr(io.StringIO()), failing(case) as stub:
                for _ in range(200):
                    c.redraw()
            self.root.update_idletasks()
            counts[case[0]] = gui_objects()
            self.assertTrue(stub.forced())
            self.assertEqual(stub.leaked(), [], case[0])
            self.assertFalse(c._pts.imaged)
        # the count sees a painter's objects: a DC, a bitmap and its pens and brushes while it is open
        base = gui_objects()
        p = tklook().TkLookPainter(60, 40, 0, 0, 1.0, "#ffffff")
        PainterFailureTest.draw_all(None, p)
        counts["one painter open"] = opened = gui_objects()
        p.image()
        counts["closed"] = gui_objects()
        self.assertGreaterEqual(opened - base, 6, counts)
        self.assertEqual(counts["closed"], base, counts)
        print("\n  GDI objects of the process: %s" % counts, end="")
        for k, v in counts.items():
            if k != "one painter open":
                self.assertLessEqual(v, counts["start"] + 4, (k, counts))


@unittest.skipUnless(WIN, "GDI: Windows only")
class FallbackPixelsTest(unittest.TestCase):
    """On a cloaked window the fallback shows the same pixels as the image."""

    def setUp(self):
        from ._background import background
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
        self.addCleanup(setattr, core, "_GDI_FAILURE_SAID", core._GDI_FAILURE_SAID)

    def shot(self, c):
        from .paint_probe import capture
        self.root.update()
        return np.asarray(capture(c, int(self.root.wm_frame(), 16)).convert("RGB")).astype(int)

    def test_failed_image_shows_the_same_pixels(self):
        c = DieMap(self.root, width=700, height=500)
        c.pack()
        self.root.update()
        fill_grid(c)
        img = self.shot(c)
        self.assertTrue(c._pts.imaged)
        for case in (CASES[2], CASES[6]):        # no bitmap; Pie fails half way
            with self.subTest(case=case[0]):
                with contextlib.redirect_stderr(io.StringIO()), failing(case):
                    c.redraw()
                self.assertFalse(c._pts.imaged)
                got = self.shot(c)
                self.assertGreater((np.abs(got - 255).sum(axis=2) > 30).sum(), 5000)  # points drawn
                diff = int((np.abs(img - got).sum(axis=2) > 30).sum())
                self.assertEqual(diff, 0, case[0])


if __name__ == "__main__":
    unittest.main()
