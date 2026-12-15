"""Acceptance A4 from inside the suite (decision D-18): no test window is on the screen or in the
foreground. Named `zz` so that unittest's discovery runs it last: it also checks that no window of
the test process is left on the screen at the end of the suite. The check itself (`checks/_watch.py`)
watches the whole run from outside; this module uses the same watcher on its own process."""
import os
import sys
import time
import unittest

from tests.e2e import _support as S


def watcher_module():
    if sys.platform != "win32":
        raise unittest.SkipTest("the window watcher works on Windows only")
    path = os.path.join(S.ROOT, "checks")
    if path not in sys.path:
        sys.path.insert(0, path)
    try:
        import _watch
    except ImportError as e:
        S._skip("needs checks/_watch.py: %s" % e)
    return _watch


def watch_while(watch, seconds, step=None):
    """Violations the watcher sees on this process while `step` runs (or for `seconds`)."""
    w = watch.Watcher(os.getpid(), interval=0.02).start()
    t0 = time.perf_counter()
    try:
        while time.perf_counter() - t0 < seconds:
            if step is not None:
                step()
            time.sleep(0.01)
    finally:
        seen = w.stop()
    return seen, w.polls


class BackgroundTest(unittest.TestCase):

    def test_A4_a_drawing_test_window_stays_in_the_background(self):
        """A chart drawn the way the e2e tests draw (S.tk_root): mapped and painting, in the background
        (`is_background`, mode cloaked; decision D-18 promises no position), never the foreground; one
        screenshot of the drawn chart comes from its own pixels (background.capture) and is not one
        colour."""
        watch = watcher_module()
        bg = S.need("semlab.ui.background", "make_background", "is_background", "mode_of", "foreground_is",
                    "capture", "widget_box", "CLOAKED", "OFF_SCREEN", "CaptureUnavailable")
        plot = S.need("semlab.plot", "ScatterChart")
        import numpy as np
        import tkinter
        tk = S.tk_root("640x480")
        try:
            tkinter.Label(tk, text="semlab e2e background", bg="#c00000", fg="white").pack()
            chart = plot.ScatterChart(tk, width=620, height=440)
            chart.pack(fill="both", expand=True)
            rng = np.random.RandomState(1)
            chart.set_data(rng.normal(size=2000), rng.normal(size=2000))
            seen, polls = watch_while(watch, 0.5, tk.update)
            self.assertTrue(tk.winfo_ismapped(), "a background window stays mapped (Tk paints only then)")
            mode = bg.mode_of(tk)
            self.assertTrue(bg.is_background(tk), "mode %s, at %d,%d" % (mode, tk.winfo_rootx(), tk.winfo_rooty()))
            self.assertIn(mode, (bg.CLOAKED, bg.OFF_SCREEN))
            self.assertFalse(bg.foreground_is(tk))
            self.assertEqual(seen, [], "the watcher saw: %s" % seen)
            self.assertGreater(polls, 5)
            if mode != bg.CLOAKED:
                # the fallback: Windows paints nothing outside the screen, capture must refuse
                with self.assertRaises(bg.CaptureUnavailable):
                    bg.capture(tk)
                S._skip("the cloak failed (mode %s): no pixels to capture" % mode)
            # one screenshot of the drawn chart, from the window's own pixels, never from the screen
            img = bg.capture(tk).convert("RGB")
            self.assertEqual(img.size, (tk.winfo_width(), tk.winfo_height()))
            self.assertIsNotNone(img.getbbox(), "the capture of the background window is all black")
            red = sum(n for n, (r, g, b) in img.getcolors(1 << 20) if r > 150 and g < 60 and b < 60)
            self.assertGreater(red, 100, "the label's pixels are not in the capture")
            area = img.crop(bg.widget_box(tk, chart))
            colours = area.getcolors(1 << 20)
            print("\n  background root %s at %d,%d, %dx%d; %d watcher polls, 0 violations; capture %s: label %d red "
                  "pixels, chart area %s %d colour(s)" % (
                      mode, tk.winfo_rootx(), tk.winfo_rooty(), tk.winfo_width(), tk.winfo_height(), polls, img.size,
                      red, area.size, len(colours)), end="")
            self.assertGreater(len(colours), 1, "the chart area of the capture is one colour %s: the canvas's "
                               "items are not in it" % (colours[0][1],))
            self.assertEqual(tk.e2e_errors, [])
        finally:
            tk.destroy()

    def test_A4_no_window_left_on_screen_at_the_end(self):
        watch = watcher_module()
        seen, polls = watch_while(watch, 0.3)
        print("\n  end of the suite: %d watcher polls of this process, %d violation(s)" % (polls, len(seen)), end="")
        self.assertEqual(seen, [], "windows of the test process on the screen or in the foreground: %s" % seen)


if __name__ == "__main__":
    unittest.main()
