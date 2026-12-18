"""The capture the pixel tests read (`tests.plot.paint_probe.capture`, E-494).

On a busy desktop the compositor can hand back the frame before the draw: in the integration check
of 2026-12-17 `TkLookPainterTest` read 251,778 of 252,000 pixels unlike the painter's, exactly the
count a flat #f0f0f0 read gives (the toplevel's background where the canvas should be). The capture
now keeps only this window's drawn frame and retries the rest a bounded number of times; here the
reads are replaced by stubs (`_print_window`) to give each case, on a real cloaked window.
"""
import os
import sys
import tkinter as tk
import unittest

from PIL import Image

from . import paint_probe


@unittest.skipUnless(sys.platform == "win32", "PrintWindow: Windows only")
class CaptureCasesTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        from ._background import background
        cls.root = tk.Tk()
        try:
            mode = background(cls.root, "220x160")
        except unittest.SkipTest:
            cls.root.destroy()
            raise
        if mode != "cloaked":
            cls.root.destroy()
            raise unittest.SkipTest("not cloaked: no pixels to read")
        cls.c = tk.Canvas(cls.root, width=200, height=140, bg="white", highlightthickness=0)
        cls.c.pack()
        cls.c.create_oval(50, 40, 90, 80, fill="#3355aa", outline="")
        cls.root.update()
        cls.hwnd = int(cls.root.wm_frame(), 16)

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def setUp(self):
        self.real = paint_probe._print_window
        self.addCleanup(setattr, paint_probe, "_print_window", self.real)
        self.reads = 0

    def stub(self, frames):
        """Reads from `frames(n)` (n counts from 0): an image, or None for the real read."""
        def read(hwnd):
            n = self.reads
            self.reads += 1
            got = frames(n)
            if got is None:
                return self.real(hwnd)
            return True, got, got.size
        paint_probe._print_window = read

    def flat(self, colour, size=None):
        return Image.new("RGB", size or (self.root.winfo_width(), self.root.winfo_height()), colour)

    def test_a_drawn_frame_is_taken_at_the_first_try(self):
        shot = paint_probe.capture(self.c, self.hwnd)
        self.assertEqual(shot.info["tries"], 1)
        self.assertEqual(shot.size, (200, 140))
        self.assertEqual(shot.getpixel((70, 60)), (0x33, 0x55, 0xaa))

    def test_a_frame_not_drawn_yet_is_read_again(self):
        self.stub(lambda n: self.flat("#f0f0f0") if n < 4 else None)   # two tries of two reads
        shot = paint_probe.capture(self.c, self.hwnd)
        self.assertEqual(shot.info["tries"], 3)
        self.assertEqual(shot.getpixel((70, 60)), (0x33, 0x55, 0xaa))

    def test_each_case_is_named_when_the_tries_run_out(self):
        w, h = self.root.winfo_width(), self.root.winfo_height()
        noise = Image.effect_noise((w, h), 60).convert("RGB")
        cases = [
            ("not drawn", lambda n: self.flat("#f0f0f0"), "#f0f0f0"),
            ("not drawn", lambda n: self.flat("#000000"), "black"),
            ("not drawn", lambda n: self.flat("#ffffff") if n % 2 else noise, "changed between two reads"),
            ("wrong size", lambda n: self.flat("#ffffff", (w + 40, h)), "frame (%d, %d)" % (w + 40, h)),
            ("other window", lambda n: noise, "not the widget's background #ffffff"),
        ]
        for case, frames, words in cases:
            with self.subTest(case=case, words=words):
                self.reads = 0
                self.stub(frames)
                with self.assertRaises(paint_probe.CaptureFault) as cm:
                    paint_probe.capture(self.c, self.hwnd, tries=3)
                e = cm.exception
                self.addCleanup(os.remove, e.saved)
                self.assertEqual(e.case, case)
                self.assertEqual(e.tries, 3)
                self.assertEqual(self.reads, 6)                  # bounded: two reads a try
                self.assertIn(words, str(e))
                self.assertIn("capture: %s after 3 tries" % case, str(e))
                with Image.open(e.saved) as saved:              # the last read is kept to look at
                    self.assertEqual(saved.size, frames(5).size)

    def test_the_fault_fails_a_test_not_errors_it(self):
        self.assertTrue(issubclass(paint_probe.CaptureFault, AssertionError))


if __name__ == "__main__":
    unittest.main()
