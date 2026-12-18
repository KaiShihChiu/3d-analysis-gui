"""tkkit.testing.harness: a test root is never visible and never the foreground window; the loop
is pumped in bounded steps; closing leaves no window and no after-callback; the size and the dpi
scale are the ones asked.

The module watches its own process while it runs (tkkit.testing.watch) and fails when a window of
it was seen.
"""
import io
import os
import sys
import time
import tkinter as tk
import unittest

from tkkit.testing import harness, watch

WIN = sys.platform == "win32"
WATCH = None


def setUpModule():
    global WATCH
    WATCH = watch.begin()


def tearDownModule():
    watch.end(WATCH, __name__)


class MakeRootTest(unittest.TestCase):
    def test_a_root_is_never_visible_and_never_the_foreground(self):
        watcher = watch.Watcher(os.getpid())
        watcher.poll()                                  # before the root exists
        root = harness.make_root((1280, 775), 96)
        try:
            tk.Label(root, text="a test window").pack()
            for _ in range(5):
                harness.pump(root, 30)
                watcher.poll()
                self.assertTrue(harness.is_background(root))
                self.assertFalse(harness.foreground_is(root))
            self.assertTrue(root.winfo_viewable(), "the root is mapped: Tk lays it out and paints it")
            if WIN:
                self.assertEqual(harness.mode_of(root), harness.CLOAKED)
                hwnd = harness.frame_hwnd(root)
                mine = [w for w in watch.window_list([os.getpid()]) if w["hwnd"] == hwnd]
                self.assertEqual(len(mine), 1, "the watcher's window list holds the root's frame")
                self.assertTrue(mine[0]["visible"] and mine[0]["cloaked"],
                                "mapped for Windows, cloaked for the eye: %r" % (mine[0],))
                self.assertGreaterEqual(watcher.polls, 6)
        finally:
            harness.close(root)
        self.assertEqual(watcher.stop(), [], "the watcher saw a window of the harness")

    def test_size_and_dpi_scale_are_the_ones_asked(self):
        for size in ((1280, 775), (2048, 1152)):
            for dpi, scale in ((96, 1.0), (120, 1.25)):
                root = harness.make_root(size, dpi)
                try:
                    harness.pump(root, 20)
                    self.assertEqual((root.winfo_width(), root.winfo_height()), size)
                    self.assertEqual(root.winfo_fpixels("1i"), float(dpi))
                    self.assertEqual(harness.scale_of(root), scale)
                    self.assertAlmostEqual(float(root.tk.call("tk", "scaling")), dpi / 72.0, places=2)
                    # a length in points follows the scale: 72 points are one inch
                    self.assertAlmostEqual(tk.Misc.winfo_fpixels(root, "72p"), dpi, delta=0.6)
                    self.assertTrue(harness.is_background(root))
                finally:
                    harness.close(root)

    def test_the_default_font_does_not_depend_on_the_root_before(self):
        def label_height(dpi):
            root = harness.make_root((400, 300), dpi)
            try:
                lab = tk.Label(root, text="Hg")
                lab.pack()
                harness.pump(root, 20)
                return lab.winfo_height()
            finally:
                harness.close(root)
        first = label_height(96)
        large = label_height(120)
        self.assertGreater(large, first, "text is larger at 125 %")
        self.assertEqual(label_height(96), first, "the same after a root of another dpi")
        self.assertEqual(label_height(120), large)

    def test_close_puts_the_screen_scaling_back(self):
        a = harness.make_root((300, 200), 120)
        before = a._tkkit_scaling_before
        harness.close(a)
        b = harness.make_root((300, 200), 96)
        try:
            self.assertAlmostEqual(b._tkkit_scaling_before, before, places=4)
        finally:
            harness.close(b)

    def test_frame_changing_calls_keep_the_window_in_the_background(self):
        root = harness.make_root((500, 300), 96)
        try:
            root.resizable(False, False)
            root.title("renamed")
            root.minsize(200, 100)
            harness.pump(root, 30)
            self.assertTrue(harness.is_background(root))
            self.assertEqual(root.transient(), "")
            harness.resize(root, (640, 400))
            self.assertEqual((root.winfo_width(), root.winfo_height()), (640, 400))
            self.assertTrue(harness.is_background(root))
        finally:
            harness.close(root)

    def test_a_toplevel_is_a_background_window_too(self):
        root = harness.make_root((500, 300), 96)
        try:
            top = harness.make_toplevel(root, (320, 200))
            harness.pump(root, 30)
            self.assertTrue(harness.is_background(top))
            self.assertFalse(harness.foreground_is(top))
            self.assertEqual((top.winfo_width(), top.winfo_height()), (320, 200))
            self.assertEqual(top.transient(), str(root))
        finally:
            harness.close(root)


class LoopTest(unittest.TestCase):
    def setUp(self):
        self.root = harness.make_root((400, 300), 96)
        self.addCleanup(harness.close, self.root)

    def test_pump_returns_although_a_callback_reschedules_itself_for_ever(self):
        calls = []

        def again():
            calls.append(1)
            self.root.after(1, again)
        self.root.after(1, again)
        t0 = time.perf_counter()
        harness.pump(self.root, 120)
        took = time.perf_counter() - t0
        self.assertGreaterEqual(took, 0.11)
        self.assertLess(took, 1.5, "pump is bounded by its time")
        self.assertGreater(len(calls), 3, "timers fire while pumping")

    def test_pump_returns_when_the_root_is_destroyed_meanwhile(self):
        root = harness.make_root((300, 200), 96)
        root.after(20, root.destroy)
        t0 = time.perf_counter()
        harness.pump(root, 5000)
        self.assertLess(time.perf_counter() - t0, 3.0)
        harness.close(root)

    def test_wait_for_is_true_when_the_condition_comes_and_false_at_the_timeout(self):
        hit = []
        self.root.after(40, hit.append, 1)
        self.assertTrue(harness.wait_for(self.root, lambda: bool(hit), 5.0))
        t0 = time.perf_counter()
        self.assertFalse(harness.wait_for(self.root, lambda: False, 0.2))
        took = time.perf_counter() - t0
        self.assertGreaterEqual(took, 0.2)
        self.assertLess(took, 2.0, "wait_for is bounded by its timeout")

    def test_tick_sampler_reports_the_lateness_of_the_tk_thread(self):
        sampler = harness.TickSampler(self.root, interval_ms=10).start()
        self.root.after(60, lambda: time.sleep(0.12))       # the Tk thread held for 120 ms
        harness.pump(self.root, 400)
        rep = sampler.stop()
        self.assertGreater(rep["n"], 5)
        self.assertGreaterEqual(rep["max"], 90.0)
        self.assertGreaterEqual(rep["over_50"], 1)
        self.assertEqual(rep["worst"][0][1], round(rep["max"], 2))
        for key in ("p50", "p95", "p99", "max", "over_50", "over_100", "worst"):
            self.assertIn(key, rep)
        self.assertEqual(harness.pending_after(self.root), [], "the sampler's callback is cancelled")

    def test_idle_lateness_is_a_baseline_the_timing_rule_takes(self):
        from tkkit.testing import timing
        rep = harness.idle_lateness(self.root, 0.2)
        for key in ("cpu_pct", "tk_p95_ms", "late_p95_ms", "p95", "n"):
            self.assertIn(key, rep)
        self.assertIn(timing.is_loaded(rep), (True, False))
        self.assertIn("idle Tk loop", timing.baseline_text([rep]))

    def test_stack_sampler_names_where_the_thread_was(self):
        sampler = harness.StackSampler(interval_ms=2).start()

        def busy_here():
            end = time.perf_counter() + 0.15
            while time.perf_counter() < end:
                pass
        busy_here()
        places = sampler.stop()
        self.assertTrue(places)
        self.assertIn("busy_here", places[0][1])


class CloseTest(unittest.TestCase):
    def test_close_leaves_no_window_and_no_after_callback(self):
        root = harness.make_root((400, 300), 96)
        top = harness.make_toplevel(root, (200, 100))
        ran = []
        root.after(1, ran.append, "soon")
        root.after(10000, ran.append, "late")
        root.after_idle(ran.append, "idle")
        handles = [harness.frame_hwnd(root), harness.frame_hwnd(top)]
        self.assertEqual(len(harness.pending_after(root)), 3)
        harness.close(root)
        self.assertEqual(ran, [], "a cancelled callback ran")
        self.assertEqual(harness.pending_after(root), [])
        self.assertFalse(harness._alive(root))
        if WIN:
            self.assertEqual([harness.window_exists(h) for h in handles], [False, False])
            self.assertEqual([w for w in watch.window_list([os.getpid()]) if w["hwnd"] in handles], [])
        harness.close(root)                             # twice is safe

    def test_the_interpreter_is_released_on_this_thread(self):
        root = harness.make_root((300, 200), 96)
        kept = len(harness._kept)
        self.assertGreaterEqual(kept, 1)
        harness.close(root)
        del root
        harness._release()
        self.assertLess(len(harness._kept), kept)


class ForegroundTest(unittest.TestCase):
    """The give-back and the lock, on stubs: no real foreground is touched."""

    def test_a_take_is_given_back_and_said(self):
        log = io.StringIO()
        me = os.getpid()
        given = []
        took = harness._give_back_foreground(0x10, now=0x20, pid_of=lambda h: me if h == 0x20 else 1,
                                             set_fg=lambda h: given.append(h) or True, log=log)
        self.assertTrue(took)
        self.assertEqual(given, [0x10])
        self.assertEqual(len(watch.foreground_lines(log.getvalue())), 1, log.getvalue())

    def test_nothing_is_said_when_the_foreground_did_not_move_to_us(self):
        log = io.StringIO()
        me = os.getpid()
        self.assertFalse(harness._give_back_foreground(0x10, now=0x10, pid_of=lambda h: 1,
                                                       set_fg=lambda h: True, log=log))
        self.assertFalse(harness._give_back_foreground(0x10, now=0x30, pid_of=lambda h: 1,
                                                       set_fg=lambda h: True, log=log))
        self.assertFalse(harness._give_back_foreground(0x10, now=0x20, pid_of=lambda h: me,
                                                       set_fg=lambda h: True, log=log))
        self.assertEqual(log.getvalue(), "")

    def test_the_lock_is_taken_only_from_another_process(self):
        log = io.StringIO()
        me = os.getpid()
        asked = []
        self.assertTrue(harness._lock_foreground(0x10, lock=lambda f: asked.append(f) or True,
                                                 pid_of=lambda h: 1, log=log))
        self.assertEqual(asked, [harness.LSFW_LOCK])
        self.assertFalse(harness._lock_foreground(0x10, lock=lambda f: True, pid_of=lambda h: me, log=log))
        self.assertFalse(harness._lock_foreground(0, lock=lambda f: True, pid_of=lambda h: 1, log=log))
        harness._unlock_foreground(True, lock=asked.append)
        self.assertEqual(asked[-1], harness.LSFW_UNLOCK)


class HeadlessCaseTest(harness.HeadlessCase):
    SIZE = (640, 400)
    DPI = 120

    def test_the_case_gives_a_background_root_of_its_size_and_dpi(self):
        self.assert_unseen()
        self.assertEqual((self.root.winfo_width(), self.root.winfo_height()), (640, 400))
        self.assertEqual(harness.scale_of(self.root), 1.25)
        hit = []
        self.root.after(20, hit.append, 1)
        self.assertTrue(self.wait_for(lambda: bool(hit), 2.0))
        self.pump(10)

    def test_subprocess_arguments_keep_a_child_unseen(self):
        kw = harness.background_subprocess_kwargs({"X": "1"})
        self.assertEqual(kw["env"]["TKKIT_BACKGROUND"], "1")
        self.assertEqual(kw["env"]["X"], "1")
        if WIN:
            self.assertEqual(kw["startupinfo"].wShowWindow, 4)
            self.assertTrue(kw["creationflags"])

    def test_the_case_has_a_home_of_its_own(self):
        self.assertTrue(os.path.isdir(self.home))
        self.assertEqual(os.environ["TKKIT_HOME"], self.home)


def _run_case(case):
    """Run one TestCase class out of sight of this run; returns (result, what it wrote to stderr).
    Each test is run by itself: a suite's run would call this module's setUpModule and
    tearDownModule again and end the module's own window watcher."""
    err = io.StringIO()
    result = unittest.TestResult()
    old, sys.stderr = sys.stderr, err
    try:
        for test in unittest.defaultTestLoader.loadTestsFromTestCase(case):
            test.run(result)
    finally:
        sys.stderr = old
    return result, err.getvalue()


class CallbackErrorTest(unittest.TestCase):
    def test_an_exception_inside_a_callback_fails_the_test_that_caused_it(self):
        class Inner(harness.HeadlessCase):
            SIZE = (320, 200)

            def test_it(self):
                self.root.after(1, lambda: {}["no such key"])
                self.pump(40)           # tkinter prints the KeyError and goes on: the body passes

        result, err = _run_case(Inner)
        self.assertEqual(len(result.failures), 1, "the test with the broken callback must fail")
        text = result.failures[0][1]
        self.assertIn("1 exception(s) inside Tk callbacks", text)
        self.assertIn("KeyError", text)
        self.assertIn("test_testing_harness.py", text, "the file that raised is named")
        self.assertEqual(len(watch.callback_lines(err)), 1, "one [callback] line for the check to count")

    def test_a_test_without_one_passes_and_an_expected_one_can_be_taken_out(self):
        class Inner(harness.HeadlessCase):
            SIZE = (320, 200)

            def test_clean(self):
                self.root.after(1, lambda: None)
                self.pump(30)
                self.assertEqual(self.callback_errors(), [])

            def test_expected(self):
                self.root.after(1, lambda: 1 // 0)
                self.pump(30)
                self.assertEqual(len(self.callback_errors()), 1)
                del self.callback_errors()[:]

        result, _ = _run_case(Inner)
        self.assertTrue(result.wasSuccessful(), result.failures + result.errors)
        self.assertEqual(result.testsRun, 2)

    def test_a_bare_harness_root_records_too(self):
        root = harness.make_root((320, 200))
        try:
            old, sys.stderr = sys.stderr, io.StringIO()
            try:
                root.after(1, lambda: int("x"))
                harness.pump(root, 30)
            finally:
                sys.stderr = old
            self.assertEqual(len(harness.callback_errors(root)), 1)
            self.assertIn("ValueError", harness.callback_errors(root)[0])
        finally:
            harness.close(root)


class ScratchHomeTest(unittest.TestCase):
    def test_the_variables_point_at_a_fresh_folder_and_come_back(self):
        os.environ["TKKIT_TEST_HOME_A"] = "before"
        os.environ.pop("TKKIT_TEST_HOME_B", None)
        try:
            with harness.ScratchHome(("TKKIT_TEST_HOME_A", "TKKIT_TEST_HOME_B")) as home:
                self.assertTrue(os.path.isdir(home))
                self.assertEqual(os.listdir(home), [])
                self.assertEqual(os.environ["TKKIT_TEST_HOME_A"], home)
                self.assertEqual(os.environ["TKKIT_TEST_HOME_B"], home)
                with open(os.path.join(home, "settings.json"), "w") as fh:
                    fh.write("{}")
            self.assertFalse(os.path.exists(home), "the folder is removed with what the test wrote")
            self.assertEqual(os.environ["TKKIT_TEST_HOME_A"], "before")
            self.assertNotIn("TKKIT_TEST_HOME_B", os.environ)
        finally:
            os.environ.pop("TKKIT_TEST_HOME_A", None)

    def test_user_dirs_are_redirected_only_when_asked(self):
        before = dict((k, os.environ.get(k)) for k in harness.ScratchHome.USER_DIRS)
        scratch = harness.ScratchHome(("TKKIT_TEST_HOME_A",), user_dirs=True)
        home = scratch.start()
        try:
            for name in harness.ScratchHome.USER_DIRS:
                self.assertEqual(os.environ[name], home)
        finally:
            scratch.stop()
        self.assertEqual(dict((k, os.environ.get(k)) for k in harness.ScratchHome.USER_DIRS), before)
        self.assertNotIn("TKKIT_TEST_HOME_A", os.environ)


class ProbeTest(unittest.TestCase):
    def test_the_premise_is_read_back_from_the_system(self):
        got = harness.premise((320, 200))
        self.assertTrue(got["ok"], got)
        self.assertEqual(got["watcher"], [])
        self.assertTrue(got["state"]["mapped"] and got["state"]["background"])
        self.assertFalse(got["state"]["foreground"])
        if WIN:
            self.assertGreaterEqual(got["polls"], 5)
            self.assertTrue(got["state"]["cloaked"] and got["state"]["no_activate"]
                            and got["state"]["tool_window"])
            self.assertIn("320x200 px read", got["capture"])

    def test_readings_say_what_read_them_and_how_many_samples(self):
        root = harness.make_root((320, 200))
        try:
            sampler = harness.TickSampler(root, 5).start()
            stacks = harness.StackSampler(interval_ms=2).start()
            harness.pump(root, 120)
            places = stacks.stop()
            rep = sampler.stop()
        finally:
            harness.close(root)
        self.assertIn("TickSampler", rep["source"])
        self.assertGreater(rep["n"], 3)
        self.assertEqual(stacks.samples, sum(n for n, _ in places))
        self.assertGreater(stacks.samples, 3)
        self.assertEqual(stacks.errors, 0)
        said = stacks.describe()
        self.assertIn("%d sample(s)" % stacks.samples, said)
        self.assertIn("does not judge a budget", said)

    def test_the_configure_counter_names_the_widget_that_keeps_resizing(self):
        root = harness.make_root((320, 200))
        try:
            calm = tk.Label(root, text="calm")
            calm.pack()
            busy = tk.Label(root, text="x")
            busy.pack()
            harness.pump(root, 30)
            counter = harness.ConfigureCounter(root).start()
            for i in range(12):
                busy.configure(text="x" * (i + 2))
                harness.pump(root, 5)
            counts = counter.stop()
        finally:
            harness.close(root)
        self.assertEqual(counts[0][1], str(busy))
        self.assertGreaterEqual(counts[0][0], 8)
        self.assertEqual([n for n, name in counts if name == str(calm)], [])


if __name__ == "__main__":
    unittest.main()
