"""tkkit.testing.watch: a window of the watched process that is visible on the screen, or the
foreground window, is reported with its title; a cloaked window, one outside the screen, a
minimised one and a console are not. The decision is tested on a made-up window list; the watcher
itself is proved once on real windows (`self_check`).
"""
import os
import subprocess
import sys
import unittest
from unittest import mock

from tkkit.testing import harness, watch

WIN = sys.platform == "win32"
SCREEN = (0, 0, 2560, 1440)


def window(hwnd, pid=100, visible=True, iconic=False, cloaked=False, rect=(10, 10, 400, 300),
           title="a window", cls="TkTopLevel"):
    return {"hwnd": hwnd, "pid": pid, "visible": visible, "iconic": iconic, "cloaked": cloaked,
            "rect": rect, "title": title, "cls": cls}


class DecisionTest(unittest.TestCase):
    def test_a_visible_window_of_the_tree_is_reported_with_its_title(self):
        got = watch.violations([window(1, title="Results")], {100}, 0, SCREEN)
        self.assertEqual([(k, w["title"]) for k, w in got], [("visible on the screen", "Results")])
        line = watch.describe(got[0][0], got[0][1], 1.25)
        self.assertIn("'Results'", line)
        self.assertIn("pid 100", line)
        self.assertIn("1.25 s into the run", line)

    def test_what_is_not_seen_is_not_reported(self):
        unseen = [window(1, cloaked=True, title="cloaked"),
                  window(2, rect=(-32000, -32000, -31000, -31300), title="off screen"),
                  window(3, iconic=True, title="minimised"),
                  window(4, visible=False, title="withdrawn"),
                  window(5, cls="ConsoleWindowClass", title="a console"),
                  window(6, pid=999, title="somebody else's window")]
        self.assertEqual(watch.violations(unseen, {100}, 0, SCREEN), [])

    def test_the_foreground_window_is_reported_even_when_cloaked(self):
        got = watch.violations([window(7, cloaked=True, title="took it")], {100}, 7, SCREEN)
        self.assertEqual([k for k, _ in got], ["took the foreground"])
        both = watch.violations([window(8)], {100}, 8, SCREEN)
        self.assertEqual(sorted(k for k, _ in both), ["took the foreground", "visible on the screen"])
        self.assertEqual(watch.violations([window(9, pid=999)], {100}, 9, SCREEN), [],
                         "another program's foreground window is not ours to report")

    def test_on_screen_needs_more_than_a_pixel_line_inside(self):
        self.assertTrue(watch.on_screen((2550, 1430, 2700, 1500), SCREEN))
        self.assertFalse(watch.on_screen((2559, 0, 2700, 100), SCREEN))
        self.assertFalse(watch.on_screen((-500, -500, 0, 0), SCREEN))
        self.assertFalse(watch.on_screen(None, SCREEN))
        self.assertTrue(watch.on_screen((-100, -100, 50, 50), SCREEN))

    def test_lines_found_in_a_run_s_output(self):
        out = "\n".join(["ok", "[background] Tk's first frame window took the foreground from window "
                         "0x1a2b; given back: yes", "[background] tests: 12 window poll(s), 0 violation(s)",
                         "[callback] an exception inside a Tk callback: KeyError: 'x' (tab.py:12 in fill)"])
        self.assertEqual(len(watch.foreground_lines(out)), 1)
        self.assertEqual(len(watch.callback_lines(out)), 1)

    def test_the_child_environment(self):
        env = watch.background_env({"OMP_NUM_THREADS": "4", "X": "1"})
        self.assertEqual(env["TKKIT_BACKGROUND"], "1")
        self.assertEqual(env["PYTHONIOENCODING"], "utf-8")
        self.assertEqual(env["OMP_NUM_THREADS"], "4", "a value already set is kept")
        self.assertEqual(env["OPENBLAS_NUM_THREADS"], "1")
        self.assertEqual(env["X"], "1")


class ProcessTest(unittest.TestCase):
    def test_alive_knows_a_running_process_from_an_ended_one(self):
        self.assertTrue(watch.alive(os.getpid()))
        child = subprocess.Popen([sys.executable, "-c", "pass"], creationflags=watch.CREATE_NO_WINDOW)
        child.wait()
        self.assertFalse(watch.alive(child.pid))

    @unittest.skipUnless(WIN, "process creation times are read on Windows only")
    def test_alive_tells_a_process_from_a_later_one_with_its_id(self):
        made = watch.created(os.getpid())
        self.assertIsNotNone(made)
        self.assertTrue(watch.alive(os.getpid(), made))
        self.assertFalse(watch.alive(os.getpid(), made - 1), "the same id, another creation time")

    @unittest.skipUnless(WIN, "the watcher works on Windows only")
    def test_a_process_older_than_the_root_is_not_taken_into_the_tree(self):
        watcher = watch.Watcher(os.getpid())
        watcher._root_made = 1000
        with mock.patch.object(watch, "_created", side_effect=lambda pid: {7: 400, 8: 1500}.get(pid)):
            self.assertFalse(watcher._ours(7), "an id reused by a program that ran before us")
            self.assertTrue(watcher._ours(8))
            self.assertFalse(watcher._ours(9), "ended since the snapshot")
        self.assertEqual(watcher._made, {8: 1500})

    @unittest.skipUnless(WIN, "the watcher works on Windows only")
    def test_an_id_given_to_another_program_brings_none_of_its_children(self):
        # pid 20 was a child of ours (made at 1100) and ended; Windows gives the id 20 to another
        # program (made at 1300, parent 999), which starts pid 30. Neither is ours: `leftover`
        # ends what the tree holds, so taking 30 in would end a stranger's process.
        root = 10
        times = {root: 1000, 20: 1100}
        parents = {20: root}
        watcher = watch.Watcher(root)
        watcher._root_made = 1000
        with mock.patch.object(watch, "_created", side_effect=lambda pid: times.get(pid)), \
                mock.patch.object(watch, "_parents", side_effect=lambda: dict(parents)):
            watcher._grow()
            self.assertEqual(watcher._tree, {root, 20})
            times[20] = 1300
            parents[20] = 999
            times[30] = 1400
            parents[30] = 20
            watcher._grow()
            self.assertEqual(watcher._tree, {root}, "the reused id leaves the tree, its child never enters")
            self.assertNotIn(30, watcher._made)
            self.assertNotIn(20, watcher._made)

    @unittest.skipUnless(WIN, "the watcher works on Windows only")
    def test_a_child_older_than_its_parent_in_the_tree_is_not_ours(self):
        # pid 40 is ours (made at 1500) under an id that an earlier program had; pid 41 was started
        # by that earlier program (made at 1200, after our root) and still names 40 as its parent.
        root = 10
        times = {root: 1000, 40: 1500, 41: 1200, 42: 1600}
        parents = {40: root, 41: 40, 42: 40}
        watcher = watch.Watcher(root)
        watcher._root_made = 1000
        with mock.patch.object(watch, "_created", side_effect=lambda pid: times.get(pid)), \
                mock.patch.object(watch, "_parents", side_effect=lambda: dict(parents)):
            watcher._grow()
        self.assertEqual(watcher._tree, {root, 40, 42})
        self.assertNotIn(41, watcher._made)

    @unittest.skipUnless(WIN, "the watcher works on Windows only")
    def test_the_roots_id_given_away_adopts_nothing(self):
        root = 10
        times = {root: 1000}
        parents = {}
        watcher = watch.Watcher(root)
        watcher._root_made = 1000
        with mock.patch.object(watch, "_created", side_effect=lambda pid: times.get(pid)), \
                mock.patch.object(watch, "_parents", side_effect=lambda: dict(parents)):
            times[root] = 2000              # the root ended; its id names another program
            times[50] = 2100
            parents[50] = root
            watcher._grow()
        self.assertEqual(watcher._tree, {root})

    @unittest.skipUnless(WIN, "the watcher works on Windows only")
    def test_a_process_left_behind_is_named(self):
        code = ("import subprocess, sys, time\n"
                "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'], creationflags=%d)\n"
                "time.sleep(0.6)\n" % watch.CREATE_NO_WINDOW)
        parent = subprocess.Popen([sys.executable, "-c", code], creationflags=watch.CREATE_NO_WINDOW)
        watcher = watch.Watcher(parent.pid, interval=0.02).start()
        parent.wait()
        watcher.stop()
        left = watcher.leftover(wait=0.3)
        try:
            # one sleeping Python; a virtual environment's launcher and a console host may stand
            # beside it, and each of them is a process left behind as well
            self.assertTrue(any("python" in exe.lower() for _, exe in left), left)
            self.assertTrue(all(watch.alive(pid) for pid, _ in left), left)
            self.assertNotIn(parent.pid, [pid for pid, _ in left])
        finally:
            for pid, _ in left:             # by the pid the watcher saw being started, never by name
                subprocess.run(["taskkill", "/PID", str(pid), "/F"], stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, creationflags=watch.CREATE_NO_WINDOW)
        self.assertEqual(watcher.leftover(wait=2.0), [])


class WatcherTest(unittest.TestCase):
    @unittest.skipUnless(WIN, "the watcher works on Windows only")
    @unittest.skipIf(os.environ.get("TKKIT_CHECK_PID"),
                     "inside a check: it proved the watcher at its start, and its own watcher would "
                     "(rightly) report this probe's window")
    def test_the_watcher_reports_a_window_on_the_screen_and_no_other(self):
        # the one window the kit ever puts on the screen: 4 x 4 pixels, 1/255 opaque, under every
        # other window, never activated, for 0.4 s (see watch._probe_child)
        got = watch.self_check(0.4)
        self.assertTrue(got["ok"], got)
        self.assertEqual(len(got["seen"]), 1)
        self.assertIn(watch.PROBE_SHOWN, got["seen"][0])
        self.assertGreater(got["polls"], 5)

    def test_a_harness_root_in_this_process_is_not_reported_and_the_polls_are_counted(self):
        watcher = watch.Watcher(os.getpid(), interval=0.01).start()
        root = harness.make_root((300, 200))
        try:
            harness.pump(root, 150)
        finally:
            harness.close(root)
        self.assertEqual(watcher.stop(), [])
        if WIN:
            self.assertGreaterEqual(watcher.polls, 3)

    def test_end_says_the_count_and_raises_on_a_violation(self):
        class Err(object):
            text = ""

            def write(self, s):
                Err.text += s
        watcher = watch.Watcher(os.getpid())
        watcher.polls = 12
        with mock.patch.object(sys, "stderr", Err()):
            watch.end(watcher, "a module")
        self.assertEqual(Err.text, "[background] a module: 12 window poll(s), 0 violation(s)\n")
        watcher._found[("visible on the screen", 1)] = "visible on the screen: window 'Oops'"
        with mock.patch.object(sys, "stderr", Err()):
            with self.assertRaises(AssertionError) as caught:
                watch.end(watcher, "a module")
        self.assertIn("Oops", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
