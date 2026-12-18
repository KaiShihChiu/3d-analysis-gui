"""tkkit.runtime.stall: a StallMonitor reports every hold of the Tk thread, with numbers.

Driven by a schedule and a clock of the test's own, the numbers are exact; with a real root, a
deliberate 120 ms hold shows in the report, and `stop` leaves no timer behind.
"""
import time
import unittest

from tests.kit import _a_helper as helper
from tkkit.runtime.stall import StallMonitor, StallReport, percentile


class FakeLoop(object):
    """An `after` of the test's own: `fire(late_ms)` moves the clock to the pending tick's due time
    plus `late_ms` and calls it."""

    def __init__(self):
        self.now = 100.0
        self.pending = {}
        self.cancelled = []
        self._ids = 0

    def clock(self):
        return self.now

    def schedule(self, ms, fn):
        self._ids += 1
        self.pending[self._ids] = (self.now + ms / 1000.0, fn)
        return self._ids

    def cancel(self, after_id):
        self.cancelled.append(after_id)
        self.pending.pop(after_id, None)

    def fire(self, late_ms=0.0):
        after_id = min(self.pending)
        due, fn = self.pending.pop(after_id)
        self.now = due + late_ms / 1000.0
        fn()


class PercentileTests(unittest.TestCase):

    def test_nearest_rank(self):
        values = [float(v) for v in range(1, 101)]
        self.assertEqual(percentile(values, 50), 50.0)
        self.assertEqual(percentile(values, 95), 95.0)
        self.assertEqual(percentile(values, 99), 99.0)
        self.assertEqual(percentile(values, 100), 100.0)
        self.assertEqual(percentile([7.0], 99), 7.0)
        self.assertEqual(percentile([], 50), 0.0)


class FakeScheduleTests(unittest.TestCase):

    def make(self, interval_ms=5):
        loop = FakeLoop()
        return loop, StallMonitor(loop.schedule, interval_ms=interval_ms, cancel=loop.cancel, clock=loop.clock)

    def test_lateness_is_recorded_tick_by_tick(self):
        loop, mon = self.make()
        mon.start()
        self.assertTrue(mon.running)
        for late in (0.0, 3.0, 0.0, 70.0, 0.0, 130.0, 12.0):
            loop.fire(late)
        got = mon.samples()
        self.assertEqual(len(got), 7)
        for want, have in zip((0.0, 3.0, 0.0, 70.0, 0.0, 130.0, 12.0), got):
            self.assertAlmostEqual(have, want, places=6)

    def test_report_counts_and_orders_the_worst(self):
        loop, mon = self.make(interval_ms=10)
        mon.start()
        lates = [0.0] * 94 + [20.0, 60.0, 60.0, 80.0, 150.0, 110.0]
        for late in lates:
            loop.fire(late)
        rep = mon.stop()
        self.assertIsInstance(rep, StallReport)
        self.assertEqual(rep.n, 100)
        self.assertAlmostEqual(rep.p50, 0.0, places=6)
        self.assertAlmostEqual(rep.p95, 20.0, places=6)
        self.assertAlmostEqual(rep.p99, 110.0, places=6)
        self.assertAlmostEqual(rep.max, 150.0, places=6)
        self.assertEqual(rep.over_50, 5)
        self.assertEqual(rep.over_100, 2)
        worst_late = [round(late, 3) for _at, late in rep.worst]
        self.assertEqual(worst_late, [150.0, 110.0, 80.0, 60.0, 60.0])
        at_150 = rep.worst[0][0]
        # the 99th tick: 98 ticks of 10 ms and their lateness came before it was due
        self.assertAlmostEqual(at_150, 0.010 * 99 + sum(lates[:98]) / 1000.0, places=6)
        self.assertFalse(rep.ok())
        self.assertIn(">50ms=5", str(rep))
        self.assertIn(">100ms=2", str(rep))
        self.assertIn("150.0 ms at", str(rep))
        d = rep.as_dict()
        self.assertEqual((d["n"], d["over_50"], d["over_100"]), (100, 5, 2))
        self.assertEqual(len(d["worst"]), 5)

    def test_a_quiet_run_is_ok(self):
        loop, mon = self.make()
        mon.start()
        for late in (0.0, 1.0, 4.0, 9.0, 2.0) * 20:
            loop.fire(late)
        rep = mon.report()
        self.assertTrue(rep.ok())
        self.assertEqual((rep.over_50, rep.over_100), (0, 0))
        self.assertTrue(mon.running, "report() stopped the monitor")
        self.assertTrue(str(rep).startswith("stall report: n=100"))
        self.assertFalse(rep.ok(p99_ms=5.0))

    def test_stop_drops_the_pending_tick_and_a_stale_tick_never_counts(self):
        loop, mon = self.make()
        mon.start()
        loop.fire(0.0)
        stale = dict(loop.pending)
        mon.stop()
        self.assertFalse(mon.running)
        self.assertEqual(loop.pending, {})
        self.assertEqual(len(loop.cancelled), 1)
        mon.start()
        for _due, fn in stale.values():        # a tick of the first run that fires all the same
            fn()
        self.assertEqual(len(mon.samples()), 1)
        loop.fire(2.0)
        self.assertEqual(len(mon.samples()), 2)

    def test_reset_and_a_report_over_chosen_samples(self):
        loop, mon = self.make()
        mon.start()
        for late in (0.0, 90.0, 0.0):
            loop.fire(late)
        part = mon.report([0.0, 0.0])
        self.assertEqual((part.n, part.max, part.worst), (2, 0.0, []))
        self.assertEqual(len(mon.timed_samples()), 3)
        mon.reset()
        self.assertEqual(mon.samples(), [])
        loop.fire(1.0)
        self.assertEqual(len(mon.samples()), 1)
        self.assertEqual(StallReport().n, 0)
        self.assertTrue(StallReport().ok())

    def test_an_early_tick_counts_as_on_time(self):
        loop, mon = self.make()
        mon.start()
        loop.fire(-2.0)
        self.assertEqual(mon.samples(), [0.0])


class RealRootTests(helper.KitCase):

    SIZE = (300, 200)

    def test_a_deliberate_hold_shows_in_the_report(self):
        mon = StallMonitor(self.root, interval_ms=5)
        mon.start()
        self.pump(60)
        self.root.after(1, lambda: time.sleep(0.12))      # the Tk thread held for 120 ms
        self.pump(250)
        rep = mon.stop()
        self.assertGreater(rep.n, 5)
        self.assertGreaterEqual(rep.max, 100.0)
        self.assertGreaterEqual(rep.over_100, 1)
        self.assertGreaterEqual(rep.over_50, 1)
        self.assertFalse(rep.ok())
        at, late = rep.worst[0]
        self.assertAlmostEqual(late, rep.max)
        self.assertGreater(at, 0.03)                      # after the quiet start, not at time 0

    def test_stop_leaves_no_timer_in_the_interpreter(self):
        tcl = self.root.tk
        before = set(tcl.splitlist(tcl.call("after", "info")))
        mon = StallMonitor(self.root, interval_ms=5)
        mon.start()
        self.pump(40)
        during = set(tcl.splitlist(tcl.call("after", "info")))
        self.assertEqual(len(during - before), 1, "a running monitor holds one pending tick")
        mon.stop()
        self.assertEqual(set(tcl.splitlist(tcl.call("after", "info"))) - before, set())
        n = len(mon.samples())
        self.pump(40)
        self.assertEqual(len(mon.samples()), n, "a tick arrived after stop()")

    def test_an_idle_loop_reads_quiet(self):
        mon = StallMonitor(self.root, interval_ms=5)
        mon.start()
        self.pump(400)
        rep = mon.stop()
        self.assertGreater(rep.n, 10)
        # an idle loop is late by the timer's granularity only; a loaded machine skips
        helper.budget(self, rep.p95, 40.0, "idle Tk loop lateness p95")


if __name__ == "__main__":
    unittest.main()
