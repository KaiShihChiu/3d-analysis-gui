"""StallMonitor without a display: a fake `after` driven by the test."""
import time
import unittest

from semlab.runtime import StallMonitor
from semlab.runtime.stall import percentile


class FakeLoop(object):
    def __init__(self):
        self.pending = []

    def after(self, ms, fn):
        self.pending.append((time.perf_counter() + ms / 1000.0, fn))
        return len(self.pending)

    def run_once(self, extra_delay_s=0.0):
        due, fn = self.pending.pop(0)
        while time.perf_counter() < due + extra_delay_s:
            pass
        fn()


class StallMonitorTest(unittest.TestCase):
    def test_lateness_is_recorded_and_reported(self):
        loop = FakeLoop()
        mon = StallMonitor(loop.after, interval_ms=5)
        mon.start()
        for _ in range(20):
            loop.run_once()
        loop.run_once(extra_delay_s=0.06)    # one 60 ms stall
        loop.run_once(extra_delay_s=0.12)    # one 120 ms stall
        rep = mon.report()
        print("\n[stall monitor, fake loop] " + StallMonitor.format_report(rep))
        self.assertEqual(rep["n"], 22)
        self.assertGreaterEqual(rep["max_ms"], 120)
        self.assertLess(rep["max_ms"], 160)
        self.assertEqual(rep["over_50ms"], 2)
        self.assertEqual(rep["over_100ms"], 1)
        self.assertLess(rep["p50_ms"], 5)

    def test_reset_stop_and_restart(self):
        loop = FakeLoop()
        mon = StallMonitor(loop.after, interval_ms=1)
        mon.start()
        loop.run_once()
        mon.reset()
        self.assertEqual(mon.report()["n"], 0)
        mon.stop()
        loop.run_once()                     # the tick armed before stop does nothing
        self.assertEqual(mon.report()["n"], 0)
        self.assertEqual(loop.pending, [])
        mon.start()
        loop.run_once()
        self.assertEqual(mon.report()["n"], 1)

    def test_percentile_nearest_rank(self):
        values = list(range(1, 101))
        self.assertEqual(percentile(values, 50), 50)
        self.assertEqual(percentile(values, 99), 99)
        self.assertEqual(percentile(values, 100), 100)
        self.assertEqual(percentile([], 99), 0.0)


if __name__ == "__main__":
    unittest.main()
