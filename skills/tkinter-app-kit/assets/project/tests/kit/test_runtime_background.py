"""tkkit.runtime.background: a background window is painted, but never seen and never active.

A root made the tests' way is a background window and not the foreground window; a Toplevel that
follows it is one too and stays one through the calls that make Tk replace a window's frame; the
foreground is locked while a frame is made and given back when it moved anyway.
"""
import io
import os
import sys
import unittest

from tests.kit import _a_helper as helper
from tkkit.runtime import background

WIN = sys.platform == "win32"


class BackgroundRootTests(helper.KitCase):

    SIZE = (640, 400)

    def test_a_test_root_is_a_background_window(self):
        root = self.root
        self.assertIn(background.mode_of(root), (background.CLOAKED, background.OFF_SCREEN))
        self.assertTrue(background.is_background(root))
        self.assertFalse(background.foreground_is(root))
        self.assertTrue(background.in_background(root))
        self.assertTrue(root.winfo_ismapped(), "a background window is mapped: Tk lays out only a mapped window")
        self.assertEqual((root.winfo_width(), root.winfo_height()), self.SIZE)

    @unittest.skipUnless(WIN, "the frame's styles are read from Windows")
    def test_the_frame_is_cloaked_and_cannot_activate(self):
        hwnd = background.frame_hwnd(self.root)
        self.assertTrue(hwnd)
        if background.mode_of(self.root) == background.CLOAKED:
            self.assertTrue(background.is_cloaked_hwnd(hwnd))
            self.assertGreater(self.root.winfo_rootx(), -10000)     # inside the screen: it is painted
        else:
            self.assertLess(self.root.winfo_rootx(), -10000)
        self.assertTrue(background._styles_ok(hwnd), "WS_EX_NOACTIVATE and WS_EX_TOOLWINDOW are set")

    def test_a_toplevel_that_follows_is_a_background_window(self):
        import tkinter as tk
        from tkinter import ttk
        # tkkit: allow test-window - `follow` is what is tested: it hides the window before its first update
        top = tk.Toplevel(self.root)
        self.assertTrue(background.follow(top, self.root, "300x200"))
        ttk.Label(top, text="details").pack()
        self.pump(30)
        self.assertTrue(background.is_background(top))
        self.assertFalse(background.foreground_is(top))
        self.assertIn(background.mode_of(top), (background.CLOAKED, background.OFF_SCREEN))
        # transient only records its master: a real transient would get a new, visible frame
        self.assertEqual(top.transient(), str(self.root))
        self.assertEqual(top.transient(self.root), "")
        self.assertEqual(top.transient(), str(self.root))
        # the calls that make Tk replace the frame go through a withdrawn state and are treated again
        top.resizable(False, False)
        top.title("Details")
        self.pump(30)
        self.assertTrue(background.is_background(top))
        self.assertEqual(tuple(bool(int(v)) for v in top.resizable()), (False, False))
        self.assertEqual(helper.WATCH.violations(), [])
        top.destroy()

    def test_a_child_widget_knows_its_window_is_in_the_background(self):
        from tkinter import ttk
        child = ttk.Frame(self.root)
        child.pack()
        self.assertTrue(background.in_background(child))

    def test_a_second_treatment_keeps_the_window_in_the_background(self):
        background.make_background(self.root, "500x300")
        self.pump(30)
        self.assertTrue(background.is_background(self.root))
        self.assertEqual((self.root.winfo_width(), self.root.winfo_height()), (500, 300))


class RequestedTests(unittest.TestCase):

    def test_requested_reads_the_environment(self):
        old = os.environ.get(background.ENV)
        try:
            for value, want in (("1", True), ("yes", True), ("0", False), ("", False)):
                os.environ[background.ENV] = value
                self.assertEqual(background.requested(), want, value)
            del os.environ[background.ENV]
            self.assertFalse(background.requested())
        finally:
            if old is None:
                os.environ.pop(background.ENV, None)
            else:
                os.environ[background.ENV] = old


class ForegroundTests(unittest.TestCase):
    """The two defences against Tk activating a thread's first frame window, with stubs in place
    of the desktop."""

    OTHER, OURS = 0x111, 0x222

    def pid_of(self, hwnd):
        return os.getpid() if hwnd == self.OURS else os.getpid() + 1

    def test_the_foreground_is_given_back_when_it_moved_to_this_process(self):
        calls, log = [], io.StringIO()
        took = background._give_back_foreground(self.OTHER, now=self.OURS, pid_of=self.pid_of,
                                                set_fg=lambda hwnd: calls.append(hwnd) or True, log=log)
        self.assertTrue(took)
        self.assertEqual(calls, [self.OTHER])
        self.assertIn("[background]", log.getvalue())
        self.assertIn("given back: yes", log.getvalue())

    def test_nothing_is_done_when_nothing_was_taken(self):
        calls, log = [], io.StringIO()
        set_fg = lambda hwnd: calls.append(hwnd) or True  # noqa: E731
        # the foreground did not move
        self.assertFalse(background._give_back_foreground(self.OTHER, now=self.OTHER, pid_of=self.pid_of,
                                                          set_fg=set_fg, log=log))
        # it moved, but to another program
        self.assertFalse(background._give_back_foreground(self.OTHER, now=0x333, pid_of=self.pid_of,
                                                          set_fg=set_fg, log=log))
        # this process had it already
        self.assertFalse(background._give_back_foreground(self.OURS, now=self.OURS, pid_of=self.pid_of,
                                                          set_fg=set_fg, log=log))
        # there is no foreground window at all
        self.assertFalse(background._give_back_foreground(self.OTHER, now=0, pid_of=self.pid_of,
                                                          set_fg=set_fg, log=log))
        self.assertEqual(calls, [])
        self.assertEqual(log.getvalue(), "")

    def test_a_take_that_cannot_be_given_back_is_said(self):
        log = io.StringIO()
        self.assertTrue(background._give_back_foreground(self.OTHER, now=self.OURS, pid_of=self.pid_of,
                                                         set_fg=lambda hwnd: False, log=log))
        self.assertIn("given back: no", log.getvalue())

    def test_the_lock_is_taken_only_when_this_process_could_take_the_foreground(self):
        flags, log = [], io.StringIO()

        def lock_ok(flag):
            flags.append(flag)
            return True

        self.assertTrue(background._lock_foreground(self.OTHER, lock=lock_ok, pid_of=self.pid_of, log=log))
        self.assertEqual(flags, [background.LSFW_LOCK])
        self.assertIn("locked it meanwhile", log.getvalue())
        background._unlock_foreground(True, lock=lock_ok)
        self.assertEqual(flags, [background.LSFW_LOCK, background.LSFW_UNLOCK])
        background._unlock_foreground(False, lock=lock_ok)
        self.assertEqual(len(flags), 2)

    def test_no_lock_without_the_right_or_without_someone_to_protect(self):
        log = io.StringIO()
        refused = lambda flag: False  # noqa: E731
        never = lambda flag: self.fail("the lock was asked for")  # noqa: E731
        self.assertFalse(background._lock_foreground(self.OTHER, lock=refused, pid_of=self.pid_of, log=log))
        self.assertFalse(background._lock_foreground(0, lock=never, pid_of=self.pid_of, log=log))
        self.assertFalse(background._lock_foreground(self.OURS, lock=never, pid_of=self.pid_of, log=log))
        self.assertEqual(log.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
