"""The gallery, headless: every chart in every variant, checked at two window sizes and two display
scales.

A fix for one chart took the room of another, and a chart that was right at 100 % was wrong at
125 %: so the rules run on every chart of the gallery at 1280 x 775 and 2048 x 1152, at scale 1.0
and 1.25, and no chart may say "Too small" or let a part give way there.
"""
import subprocess
import sys
import unittest

from tkkit import plot
from tkkit.plot import gallery
from tkkit.plot.rules import check_chart

from . import _b_helper as H


def tearDownModule():
    H.assert_no_window_seen(__name__)


class GalleryAt(unittest.TestCase):
    CASES = (((1280, 775), 1.0), ((1280, 775), 1.25), ((2048, 1152), 1.0), ((2048, 1152), 1.25))

    def test_the_gallery_holds_every_chart_and_state(self):
        names = gallery.variants()
        self.assertGreaterEqual(len(names), 30)
        self.assertEqual(len(set((p, v) for p, v, _ in names)), len(names))
        root = H.make_root((1280, 775), 1.0)
        try:
            g = gallery.Gallery(root, scale=1.0)
            g.place(x=0, y=0, width=1280, height=775)
            root.update()
            classes = set(type(c) for _, _, c in g.charts)
            self.assertEqual(classes, set([plot.ScatterChart, plot.LineChart, plot.BarChart, plot.BoxChart,
                                           plot.HistogramChart, plot.HeatmapChart]))
            shown = set()
            legends = set()
            for page in g.pages:
                g.select(page)
                for _, c in g.charts_on(page):
                    H.settle(root, c)
                    lay = c.layout()
                    shown.add(lay.shown)
                    legends.add(lay.legend_position if lay.legend is not None else "none")
            self.assertEqual(shown, set(["data", "empty", "message", "error", "too small"]))
            self.assertEqual(legends, set(["right", "bottom", "none"]))
            self.assertTrue(any(c.is_busy() for _, _, c in g.charts))
            self.assertTrue(any(getattr(c, "rastered", False) for _, _, c in g.charts))
            self.assertRaises(KeyError, g.select, "no such page")
        finally:
            H.close(root)

    def test_every_chart_is_clean_at_every_size_and_scale(self):
        watcher = H.watcher()
        for size, scale in self.CASES:
            root = H.make_root(size, scale)
            try:
                self.assertIn(root.background_mode, ("cloaked", "off screen"))
                g = gallery.Gallery(root, scale=scale)
                g.place(x=0, y=0, width=size[0], height=size[1])
                root.update()
                checked = 0
                for page in g.pages:
                    others = [c for p, _, c in g.charts if p != page]
                    before = [c.test_state()["draws"] for c in others]
                    g.select(page)
                    self.assertEqual(g.shown, page)
                    for variant, c in g.charts_on(page):
                        self.assertTrue(H.settle(root, c), variant)
                    self.assertEqual([c.test_state()["draws"] for c in others], before,
                                     "charts of pages that are not shown do not draw")
                    for variant, c in g.charts_on(page):
                        what = "%s / %s at %dx%d, scale %.2f, canvas %s" % (page, variant, size[0], size[1], scale,
                                                                             c.layout().size)
                        self.assertEqual(check_chart(c), [], what)
                        lay = c.layout()
                        self.assertEqual(c.test_state()["size"], lay.size, what)
                        self.assertEqual(lay.scale, scale, what)
                        if getattr(c, "gallery_fixed", False):
                            self.assertTrue(lay.too_small, what)
                        else:
                            self.assertFalse(lay.too_small, what)
                            mw, mh = c.min_size()
                            if lay.size[0] >= mw and lay.size[1] >= mh:
                                self.assertEqual(lay.gave_way, [], what)
                            else:
                                self.fail("%s: the canvas is under the chart's minimum %dx%d" % (what, mw, mh))
                        checked += 1
                self.assertEqual(checked, len(g.charts))
            finally:
                H.close(root)
        self.assertEqual(watcher.report()["violations"], [])

    def test_the_window_watcher_would_see_a_window(self):
        """The watcher's rule both ways, and proof that it meets the test windows: a watcher that
        never looks reports no violation either."""
        screen = (0, 0, 2048, 1152)
        self.assertTrue(H.could_be_seen(True, False, False, (0, 0, 1280, 775), screen))
        self.assertTrue(H.could_be_seen(True, False, False, (2000, 1100, 2300, 1300), screen), "a corner shows")
        self.assertFalse(H.could_be_seen(True, False, True, (0, 0, 1280, 775), screen), "cloaked")
        self.assertFalse(H.could_be_seen(False, False, False, (0, 0, 1280, 775), screen), "not mapped")
        self.assertFalse(H.could_be_seen(True, True, False, (0, 0, 1280, 775), screen), "minimised")
        self.assertFalse(H.could_be_seen(True, False, False, (-32000, -32000, -30720, -31225), screen), "off screen")
        self.assertFalse(H.could_be_seen(True, False, False, (10, 10, 10, 10), screen), "no area")
        if not H.WIN:
            self.skipTest("the watcher reads the Windows window list")
        watcher = H.watcher()
        root = H.make_root((640, 420), 1.0)
        try:
            before = watcher.report()
            H.pump(root, 400)
            after = watcher.report()
            self.assertGreater(after["polls"], before["polls"], "the watcher is running")
            self.assertGreater(after["guarded"], before["guarded"],
                               "the watcher met the test window and found it cloaked or off the screen")
            self.assertTrue(root.winfo_viewable(), "the window is mapped: charts in it draw")
            self.assertEqual(after["violations"], [])
        finally:
            H.close(root)

    def test_the_module_runs_as_a_program(self):
        """`python -m tkkit.plot.gallery --help` answers without opening a window."""
        out = subprocess.run([sys.executable, "-B", "-m", "tkkit.plot.gallery", "--help"], stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, timeout=60)
        self.assertEqual(out.returncode, 0, out.stdout)
        text = out.stdout.decode("utf-8", "replace")
        for word in ("--size", "--scale", "--page"):
            self.assertIn(word, text)


if __name__ == "__main__":
    unittest.main()
