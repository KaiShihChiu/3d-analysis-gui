"""Debouncer and Throttle: one run after a burst, a name that is always released (problem P-JOB-8),
and work that keeps coming during a long gesture (problem P-JOB-9)."""
import time
import unittest

from tests.kit._a_helper import KitCase
from tkkit.runtime.debounce import Debouncer, Throttle


class FakeWidget(object):
    """`after` and `after_cancel` without Tk: timers fire when the test moves the clock."""

    def __init__(self):
        self.now = 0.0             # seconds
        self._next = 0
        self.timers = {}           # id -> (due seconds, fn)

    def clock(self):
        return self.now

    def after(self, ms, fn):
        self._next += 1
        self.timers["after#%d" % self._next] = (self.now + ms / 1000.0, fn)
        return "after#%d" % self._next

    def after_cancel(self, after_id):
        self.timers.pop(after_id, None)

    def advance(self, ms):
        """Move the clock, running every timer that falls due, in order."""
        end = self.now + ms / 1000.0
        while True:
            due = sorted((t, k) for k, (t, _fn) in self.timers.items() if t <= end + 1e-9)
            if not due:
                break
            t, key = due[0]
            self.now = max(self.now, t)
            self.timers.pop(key)[1]()
        self.now = end


class Ledger(object):
    """Counts holds and releases per name, as an owner that waits for idle would."""

    def __init__(self):
        self.held = {}
        self.log = []

    def hold(self, name):
        self.held[name] = self.held.get(name, 0) + 1
        self.log.append(("hold", name))

    def release(self, name):
        self.held[name] = self.held.get(name, 0) - 1
        self.log.append(("release", name))

    def busy(self):
        return sorted(n for n, k in self.held.items() if k != 0)


class DebouncerFakeTests(unittest.TestCase):
    def setUp(self):
        self.w = FakeWidget()
        self.owner = Ledger()
        self.d = Debouncer(self.w, on_hold=self.owner.hold, on_release=self.owner.release)
        self.ran = []

    def test_ten_calls_in_a_burst_run_once_after_the_delay(self):
        for i in range(10):
            self.d.call("filter", 120, lambda i=i: self.ran.append(i))
            self.w.advance(10)
        self.assertEqual(self.ran, [], "nothing ran during the burst")
        self.assertEqual(self.d.pending(), ["filter"])
        self.w.advance(109)
        self.assertEqual(self.ran, [], "120 ms after the LAST call, not the first")
        self.w.advance(2)
        self.assertEqual(self.ran, [9], "once, with the newest function")
        self.assertEqual(self.d.pending(), [])
        self.assertEqual(self.w.timers, {}, "the nine replaced timers were cancelled")

    def test_hold_and_release_are_balanced_when_the_timer_fires(self):
        for _ in range(10):
            self.d.call("filter", 120, lambda: None)
        self.assertEqual(self.owner.busy(), ["filter"])
        self.assertEqual(self.owner.log.count(("hold", "filter")), 1, "held once per pending name")
        self.w.advance(200)
        self.assertEqual(self.owner.busy(), [])
        self.assertEqual(self.owner.log.count(("release", "filter")), 1)

    def test_cancel_releases_the_name(self):
        """P-JOB-8: a timer cancelled by hand must not leave the owner busy for ever."""
        self.d.call("notes", 500, lambda: self.ran.append("saved"))
        self.assertTrue(self.d.cancel("notes"))
        self.assertEqual(self.owner.busy(), [])
        self.assertEqual(self.w.timers, {})
        self.w.advance(1000)
        self.assertEqual(self.ran, [])
        self.assertFalse(self.d.cancel("notes"), "nothing pending: nothing to cancel")
        self.assertEqual(self.owner.busy(), [], "a second cancel releases nothing twice")

    def test_flush_runs_now_and_releases(self):
        self.d.call("notes", 500, lambda: self.ran.append("saved"))
        self.d.call("filter", 120, lambda: self.ran.append("filtered"))
        self.assertEqual(self.d.flush("notes"), 1)
        self.assertEqual(self.ran, ["saved"])
        self.assertEqual(self.owner.busy(), ["filter"])
        self.assertEqual(self.d.flush(), 1, "every pending call")
        self.assertEqual(self.ran, ["saved", "filtered"])
        self.assertEqual(self.owner.busy(), [])
        self.assertEqual(self.d.flush(), 0)
        self.w.advance(1000)
        self.assertEqual(self.ran, ["saved", "filtered"], "a flushed call does not run again")

    def test_cancel_all_releases_every_name(self):
        for name in ("a", "b", "c"):
            self.d.call(name, 300, lambda name=name: self.ran.append(name))
        self.d.cancel_all()
        self.assertEqual((self.d.pending(), self.owner.busy(), self.w.timers), ([], [], {}))
        self.w.advance(1000)
        self.assertEqual(self.ran, [])

    def test_two_names_are_independent(self):
        self.d.call("a", 100, lambda: self.ran.append("a"))
        self.w.advance(60)
        self.d.call("b", 100, lambda: self.ran.append("b"))
        self.w.advance(50)
        self.assertEqual(self.ran, ["a"], "b's call did not restart a's timer")
        self.assertEqual(self.owner.busy(), ["b"])
        self.w.advance(60)
        self.assertEqual(self.ran, ["a", "b"])

    def test_a_function_that_raises_still_released_its_name(self):
        def boom():
            raise ValueError("in the debounced function")
        self.d.call("x", 10, boom)
        with self.assertRaises(ValueError):
            self.w.advance(20)
        self.assertEqual(self.owner.busy(), [])
        self.assertEqual(self.d.pending(), [])

    def test_a_call_from_inside_its_own_function_is_a_new_hold(self):
        def again():
            self.ran.append("first")
            self.d.call("x", 10, lambda: self.ran.append("second"))
        self.d.call("x", 10, again)
        self.w.advance(15)
        self.assertEqual(self.owner.busy(), ["x"])
        self.w.advance(15)
        self.assertEqual((self.ran, self.owner.busy()), (["first", "second"], []))

    def test_without_an_owner(self):
        d = Debouncer(self.w)
        d.call("x", 10, lambda: self.ran.append(1))
        self.w.advance(20)
        self.assertEqual(self.ran, [1])


class DebouncerRealRootTests(KitCase):
    def _afters(self):
        return set(self.root.tk.splitlist(self.root.tk.call("after", "info")))

    def test_a_burst_on_a_real_root_runs_once(self):
        owner = Ledger()
        ran = []
        d = Debouncer(self.root, on_hold=owner.hold, on_release=owner.release)
        for i in range(10):
            d.call("filter", 40, lambda i=i: ran.append(i))
            self.pump(3)
        self.assertEqual(ran, [])
        self.assertTrue(self.wait_for(lambda: ran, 3.0))
        self.pump(80)
        self.assertEqual(ran, [9])
        self.assertEqual(owner.busy(), [])

    def test_cancel_all_leaves_no_timer_in_the_interpreter(self):
        before = self._afters()
        d = Debouncer(self.root)
        ran = []
        for name in ("a", "b", "c"):
            d.call(name, 5000, lambda: ran.append(1))
        self.assertEqual(len(self._afters() - before), 3)
        d.cancel_all()
        self.assertEqual(self._afters() - before, set(), "no timer of the debouncer is left")
        self.assertEqual(ran, [])

    def test_cancel_after_the_widget_is_gone_does_not_raise(self):
        import tkinter as tk
        frame = tk.Frame(self.root)
        owner = Ledger()
        d = Debouncer(frame, on_hold=owner.hold, on_release=owner.release)
        d.call("x", 5000, lambda: None)
        frame.destroy()
        d.cancel_all()
        self.assertEqual(owner.busy(), [])


class ThrottleFakeTests(unittest.TestCase):
    def setUp(self):
        self.w = FakeWidget()
        self.ran = []
        self.t = Throttle(self.w, 50, lambda *a: self.ran.append((round(self.w.now * 1000), a)),
                          clock=self.w.clock)

    def test_the_first_call_runs_at_once(self):
        self.assertTrue(self.t.call("a"))
        self.assertEqual(self.ran, [(0, ("a",))])
        self.assertFalse(self.t.pending)

    def test_a_long_gesture_runs_every_interval_and_once_more_at_its_end(self):
        """P-JOB-9: an event every 5 ms for one second. A debounce would run nothing until the
        end; the throttle runs every 50 ms and its last run has the newest arguments."""
        for i in range(200):
            self.t.call(i)
            if i < 199:
                self.w.advance(5)
        during = list(self.ran)                # read at the last event, before any time passes
        self.assertEqual(len(during), 20, "one run per 50 ms of a 1,000 ms gesture")
        times = [t for t, _ in during]
        self.assertEqual(times, list(range(0, 1000, 50)))
        self.w.advance(200)
        self.assertEqual(len(self.ran), 21, "once more after the gesture ended")
        self.assertEqual(self.ran[-1][1], (199,), "with the newest arguments")
        self.w.advance(500)
        self.assertEqual(len(self.ran), 21, "and then nothing")
        self.assertEqual(self.t.runs, 21)

    def test_a_call_after_a_rest_runs_at_once(self):
        self.t.call("a")
        self.w.advance(80)
        self.assertTrue(self.t.call("b"))
        self.assertEqual([a for _, a in self.ran], [("a",), ("b",)])

    def test_calls_inside_the_interval_are_one_run_with_the_newest_arguments(self):
        self.t.call("a")
        self.w.advance(10)
        self.assertFalse(self.t.call("b"))
        self.assertTrue(self.t.pending)
        self.w.advance(10)
        self.assertFalse(self.t.call("c"))
        self.assertEqual(len(self.w.timers), 1, "one timer, not one per call")
        self.w.advance(40)
        self.assertEqual(self.ran, [(0, ("a",)), (50, ("c",))])

    def test_cancel_drops_the_run_that_is_due(self):
        self.t.call("a")
        self.w.advance(10)
        self.t.call("b")
        self.t.cancel()
        self.assertFalse(self.t.pending)
        self.assertEqual(self.w.timers, {})
        self.w.advance(200)
        self.assertEqual(len(self.ran), 1)


class ThrottleRealRootTests(KitCase):
    def test_work_arrives_during_a_gesture_on_a_real_root(self):
        runs = []
        t0 = time.perf_counter()
        t = Throttle(self.root, 50, lambda i: runs.append(((time.perf_counter() - t0) * 1000.0, i)))
        i = 0
        while (time.perf_counter() - t0) < 0.4:
            i += 1
            t.call(i)
            self.pump(3)
        gesture_ms = (time.perf_counter() - t0) * 1000.0
        during = len(runs)
        last_asked = i
        self.assertGreaterEqual(during, 4, "it ran DURING the gesture (%d runs in %.0f ms)" % (during, gesture_ms))
        self.assertLessEqual(during, int(gesture_ms / 50.0) + 2, "at most once per interval")
        self.pump(150)
        self.assertEqual(runs[-1][1], last_asked, "the last call of the gesture is never dropped")
        self.assertLessEqual(len(runs), during + 1)
        t.cancel()

    def test_cancel_leaves_no_timer_in_the_interpreter(self):
        before = set(self.root.tk.splitlist(self.root.tk.call("after", "info")))
        runs = []
        t = Throttle(self.root, 5000, lambda: runs.append(1))
        t.call()
        t.call()
        self.assertTrue(t.pending)
        t.cancel()
        after = set(self.root.tk.splitlist(self.root.tk.call("after", "info")))
        self.assertEqual(after - before, set())
        self.assertEqual(runs, [1])


if __name__ == "__main__":
    unittest.main()
