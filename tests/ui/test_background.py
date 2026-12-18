"""Decision D-18 as built in W3-ui-cloak: a background window is cloaked inside the screen, so it is
never seen nor the foreground, and `capture` still reads its real pixels, its whole frame included.

Every window here is made through tests/ui/helpers.background_root or semlab.ui.background.follow;
the watcher of checks/_watch.py runs over each test and must see nothing."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def watcher():
    if sys.platform != "win32":
        raise unittest.SkipTest("the window watcher works on Windows only")
    path = os.path.join(ROOT, "checks")
    if path not in sys.path:
        sys.path.insert(0, path)
    import _watch
    return _watch.Watcher(os.getpid(), interval=0.02).start()


def colours(img, box):
    return len(img.crop(box).getcolors(1 << 22) or [])


@unittest.skipUnless(sys.platform == "win32", "cloaking is a Windows feature")
class CloakedRootTest(unittest.TestCase):
    def setUp(self):
        self.watch = watcher()
        from tests.ui.helpers import background_root
        self.root = background_root("640x480")

    def tearDown(self):
        try:
            self.root.destroy()
        finally:
            seen = self.watch.stop()
        self.assertEqual(seen, [], "the watcher saw: %s" % seen)

    def test_cloaked_inside_the_screen_with_real_pixels_of_the_whole_frame(self):
        import tkinter as tk
        import numpy as np
        from semlab.plot import ScatterChart
        from semlab.ui import background as bg
        root = self.root
        menu = tk.Menu(root, tearoff=0)
        menu.add_command(label="File")
        root.configure(menu=menu)                       # a menu bar set after mapping keeps the frame
        tk.Label(root, text="top", bg="#c00000", fg="white").pack(side="top", fill="x")
        bottom = tk.Label(root, text="the bottom strip", bg="#00a000", fg="white")
        bottom.pack(side="bottom", fill="x")
        chart = ScatterChart(root, width=600, height=360)
        chart.pack(fill="both", expand=True)
        rng = np.random.RandomState(1)
        chart.set_data(rng.normal(size=2000), rng.normal(size=2000))
        for _ in range(5):
            root.update()
        self.assertEqual(bg.mode_of(root), bg.CLOAKED)
        self.assertTrue(root.winfo_ismapped())
        self.assertGreater(root.winfo_rootx(), -10000, "a cloaked window lies inside the screen")
        self.assertTrue(bg.is_background(root))
        self.assertFalse(bg.foreground_is(root))
        img = bg.capture(root).convert("RGB")
        left, top, right, bottom_px = bg.frame_rect(root)
        self.assertEqual(img.size, (right - left, bottom_px - top), "the whole frame, menu bar included")
        self.assertGreater(img.size[1], root.winfo_height(), "the menu bar is part of the frame")
        n = colours(img, bg.widget_box(root, chart))
        print("\n  cloaked root at %d,%d, frame %s; chart area %d colours" % (
            root.winfo_rootx(), root.winfo_rooty(), img.size, n), end="")
        self.assertGreater(n, 2, "the chart's canvas is in the capture (E-61)")
        box = bg.widget_box(root, bottom)
        self.assertLessEqual(box[3], img.size[1], "the bottom strip lies inside the capture")
        green = sum(c for c, (r, g, b) in img.crop(box).getcolors(1 << 20) if g > 140 and r < 60 and b < 60)
        self.assertGreater(green, 100, "the bottom strip's pixels are in the capture")

    def test_frame_replacing_calls_keep_the_cloak(self):
        """transient, resizable and overrideredirect replace a mapped toplevel's frame (Tk 8.6), and a
        Toplevel made transient before its master mapped gets a new frame when it does: transient is
        only recorded, the others run withdrawn and the new frame is treated before it is mapped."""
        import tkinter as tk
        from semlab.ui import background as bg
        # the fault needs a Toplevel made transient before follow; it is withdrawn before any update
        top = tk.Toplevel(self.root); top.withdraw()   # desktop-ok: withdrawn at once, follow() places it
        top.transient(self.root)                   # before the master was ever mapped
        self.assertTrue(bg.follow(top, self.root, "200x120"))
        self.root.update()
        before = bg.frame_hwnd(top)
        top.transient(self.root)
        self.root.update()
        self.assertEqual(bg.frame_hwnd(top), before, "transient keeps the frame of a background window")
        top.resizable(False, False)
        self.root.resizable(True, True)
        self.root.update()
        self.assertNotEqual(bg.frame_hwnd(top), before, "Tk made a new frame for resizable")
        for w in (self.root, top):
            self.assertTrue(w.winfo_ismapped())
            self.assertTrue(bg.is_background(w), w)
            self.assertEqual(bg.mode_of(w), bg.CLOAKED)
        self.assertEqual(str(top.transient()), str(self.root))

    def test_capture_keeps_only_a_drawn_frame_of_the_window_size(self):
        """E-502: a read before the window drew (its own background, black), a read of another size or a
        frame still changing is read again; the tries running out name the case and save the last read."""
        from PIL import Image
        from semlab.ui import background as bg
        root = self.root
        tk_label = __import__("tkinter").Label(root, text="drawn", bg="#3060c0", fg="white")
        tk_label.pack(fill="both", expand=True)
        root.update()
        left, top, right, bottom = bg.frame_rect(root)
        size = (right - left, bottom - top)
        bg_rgb = tuple(v // 257 for v in root.winfo_rgb(root.cget("background")))
        drawn = Image.new("RGB", size, (48, 96, 192))
        drawn.paste((255, 255, 255), (0, 0, 20, 20))
        other = drawn.copy()
        other.paste((0, 255, 0), (30, 30, 40, 40))
        real = bg._print_window
        reads = []

        def feed(*images):
            seq = list(images)

            def fake(win):
                reads.append(1)
                return seq.pop(0) if len(seq) > 1 else seq[0]
            bg._print_window = fake
        try:
            # the window's own background, then black, then a changing frame, then the drawn one twice
            feed(Image.new("RGB", size, bg_rgb), Image.new("RGB", size, bg_rgb), Image.new("RGB", size),
                 Image.new("RGB", size), drawn, other, drawn, drawn)
            img = bg.capture(root)
            self.assertEqual(img.info["tries"], 4)
            self.assertEqual(img.tobytes(), drawn.tobytes())
            for flat, why in ((Image.new("RGB", size, bg_rgb), "not drawn"), (Image.new("RGB", size), "not drawn"),
                              (Image.new("RGB", (size[0] - 8, size[1]), (48, 96, 192)), "wrong size")):
                feed(flat)
                with self.assertRaises(bg.CaptureFault) as caught:
                    bg.capture(root, tries=3)
                self.assertEqual(caught.exception.case, why)
                self.assertEqual(caught.exception.tries, 3)
                self.assertTrue(os.path.isfile(caught.exception.saved), caught.exception.saved)
                os.remove(caught.exception.saved)
            # a real difference in pixels is not a capture fault: the read is returned as it is
            feed(other)
            self.assertEqual(bg.capture(root).tobytes(), other.tobytes())
        finally:
            bg._print_window = real
        img = bg.capture(root)
        self.assertEqual(img.size, size)
        self.assertGreaterEqual(img.info["tries"], 1)


@unittest.skipUnless(sys.platform == "win32", "cloaking is a Windows feature")
class FallbackTest(unittest.TestCase):
    def test_without_a_cloak_the_window_goes_off_screen_and_capture_refuses(self):
        from semlab.ui import background as bg
        from tests.ui.helpers import background_root
        watch = watcher()
        real = bg._cloak
        bg._cloak = lambda hwnd: False
        root = background_root("300x200")
        try:
            root.update()
            self.assertEqual(bg.mode_of(root), bg.OFF_SCREEN)
            self.assertLess(root.winfo_rootx(), -10000)
            self.assertTrue(bg.is_background(root))
            self.assertFalse(bg.can_capture(root))
            with self.assertRaises(bg.CaptureUnavailable):
                bg.capture(root)
        finally:
            bg._cloak = real
            root.destroy()
            seen = watch.stop()
        self.assertEqual(seen, [])


class FirstWindowForegroundTest(unittest.TestCase):
    """Tk activates the first frame window of a thread before the cloak is on it (W3-ui-tabs-b probe).
    The steal is simulated with stubs: a test may not take the owner's foreground to prove it."""

    def test_a_foreground_taken_by_this_process_is_given_back_and_logged(self):
        import io
        from semlab.ui import background as bg
        other, mine = 0x111, 0x222
        pids = {other: os.getpid() + 1, mine: os.getpid()}
        given, log = [], io.StringIO()
        did = bg._give_back_foreground(other, now=mine, pid_of=pids.get,
                                       set_fg=lambda h: given.append(h) or True, log=log)
        self.assertTrue(did)
        self.assertEqual(given, [other])
        self.assertIn("took the foreground from window 0x111; given back: yes", log.getvalue())

    def test_nothing_is_done_when_nothing_was_taken(self):
        import io
        from semlab.ui import background as bg
        other, mine, third = 0x111, 0x222, 0x333
        pids = {other: os.getpid() + 1, third: os.getpid() + 2, mine: os.getpid()}
        given, log = [], io.StringIO()
        setf = lambda h: given.append(h) or True  # noqa: E731
        self.assertFalse(bg._give_back_foreground(other, now=other, pid_of=pids.get, set_fg=setf, log=log))
        self.assertFalse(bg._give_back_foreground(other, now=third, pid_of=pids.get, set_fg=setf, log=log))
        self.assertFalse(bg._give_back_foreground(mine, now=mine, pid_of=pids.get, set_fg=setf, log=log))
        self.assertFalse(bg._give_back_foreground(other, now=0, pid_of=pids.get, set_fg=setf, log=log))
        self.assertEqual((given, log.getvalue()), ([], ""))

    def test_the_foreground_is_locked_while_the_frame_is_made_when_the_right_is_held(self):
        """W3-ui-train-facts: stop the take, not only give it back. LSFW_LOCK succeeds only for a
        process that holds the foreground right; then it is released after the frame is made."""
        import io
        from semlab.ui import background as bg
        other, mine = 0x111, 0x222
        pids = {other: os.getpid() + 1, mine: os.getpid()}
        calls, log = [], io.StringIO()
        granted = lambda code: calls.append(code) or True      # noqa: E731
        refused = lambda code: calls.append(code) or False     # noqa: E731
        self.assertTrue(bg._lock_foreground(other, lock=granted, pid_of=pids.get, log=log))
        bg._unlock_foreground(True, lock=granted)
        self.assertEqual(calls, [bg.LSFW_LOCK, bg.LSFW_UNLOCK])
        self.assertIn("could take the foreground from window 0x111", log.getvalue())
        calls[:] = []
        log = io.StringIO()
        self.assertFalse(bg._lock_foreground(other, lock=refused, pid_of=pids.get, log=log))
        bg._unlock_foreground(False, lock=refused)
        self.assertEqual((calls, log.getvalue()), ([bg.LSFW_LOCK], ""))
        calls[:] = []
        self.assertFalse(bg._lock_foreground(mine, lock=granted, pid_of=pids.get, log=log))
        self.assertFalse(bg._lock_foreground(0, lock=granted, pid_of=pids.get, log=log))
        self.assertEqual(calls, [])

    @unittest.skipUnless(sys.platform == "win32", "Windows foreground")
    def test_make_background_locks_around_the_frame_and_always_unlocks(self):
        from semlab.ui import background as bg
        from tests.ui.helpers import background_root
        seen, real_lock, real_unlock = [], bg._lock_foreground, bg._unlock_foreground
        bg._lock_foreground = lambda before: seen.append(("lock", before)) or True
        bg._unlock_foreground = lambda locked: seen.append(("unlock", locked))
        try:
            root = background_root("4x4")
        finally:
            bg._lock_foreground, bg._unlock_foreground = real_lock, real_unlock
        try:
            self.assertEqual([s[0] for s in seen], ["lock", "unlock"])
            self.assertEqual(seen[1], ("unlock", True))
        finally:
            root.destroy()

    @unittest.skipUnless(sys.platform == "win32", "Windows foreground")
    def test_a_real_background_root_leaves_the_foreground_where_it_was(self):
        from semlab.ui import background as bg
        from tests.ui.helpers import background_root
        watch = watcher()
        before = bg._foreground()
        root = background_root("4x4")
        try:
            root.update()
            self.assertFalse(bg.foreground_is(root))
            now = bg._foreground()
            self.assertTrue(not now or bg._pid_of(now) != os.getpid(), "the foreground is not this process's")
        finally:
            root.destroy()
            seen = watch.stop()
        self.assertEqual(seen, [])
        self.assertIsInstance(before, int)


if __name__ == "__main__":
    unittest.main()
