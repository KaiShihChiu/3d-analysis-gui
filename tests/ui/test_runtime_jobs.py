"""semlab.runtime.jobs without a display: poll() is called by the test."""
import threading
import time
import unittest

from semlab.runtime import CANCELLED, DONE, ERROR, Cancelled, JobManager
from semlab.runtime import demo
from tests.ui.helpers import pump


class ThreadJobTest(unittest.TestCase):
    def setUp(self):
        self.m = JobManager(io_threads=3, cpu_processes=1)
        self.unhandled = []
        self.m.on_unhandled_error = lambda h, e, tb: self.unhandled.append((h, e, tb))

    def tearDown(self):
        self.m.shutdown(wait=True)

    def test_order_of_callbacks_and_states(self):
        log = []
        states = []
        go = threading.Event()

        def fn(ctx, a, b=0):
            ctx.progress(0.5, "half")
            go.wait(5)
            return a + b

        self.m.subscribe(lambda h: states.append(h.state))
        h = self.m.submit(fn, 2, b=3, name="add", on_done=lambda r: log.append(("done", r)),
                          on_progress=lambda f, msg: log.append(("progress", f, msg)))
        self.assertEqual(h.state, "queued")
        self.assertTrue(h.active)
        self.assertTrue(pump(self.m, lambda: log))
        go.set()
        self.assertTrue(pump(self.m, lambda: not h.active))
        self.assertEqual(log, [("progress", 0.5, "half"), ("done", 5)])
        self.assertEqual(h.state, DONE)
        self.assertEqual(h.fraction, 1.0)
        self.assertEqual(states[0], "queued")
        self.assertIn("running", states)
        self.assertEqual(states[-1], "done")
        self.assertEqual(self.unhandled, [])

    def test_superseded_job_calls_nothing(self):
        calls = []
        release = threading.Event()

        def slow(ctx, tag):
            release.wait(5)
            ctx.progress(1.0, "late")
            return tag

        def cbs(tag):
            return dict(on_done=lambda r: calls.append((tag, "done", r)),
                        on_error=lambda e, tb: calls.append((tag, "error")),
                        on_progress=lambda f, m: calls.append((tag, "progress")),
                        on_cancel=lambda: calls.append((tag, "cancel")))

        old = self.m.submit(slow, "old", name="old", key="view.chart", **cbs("old"))
        pump(self.m, lambda: old.state == "running", timeout=3)
        queued_old = self.m.submit(slow, "old2", name="old2", key="view.chart", **cbs("old2"))
        new = self.m.submit(lambda ctx: "new", name="new", key="view.chart", **cbs("new"))
        self.assertEqual(old.state, CANCELLED)
        self.assertEqual(queued_old.state, CANCELLED)
        self.assertTrue(old.superseded)
        release.set()
        self.assertTrue(pump(self.m, lambda: new.state == DONE))
        pump(self.m, lambda: False, timeout=0.3)
        self.assertEqual(calls, [("new", "done", "new")])

    def test_cancelled_thread_job_stops_at_next_check(self):
        seen = {"iterations_after_cancel": 0, "raised": False}
        cancelled_at = []
        on_cancel = []

        def loop(ctx):
            try:
                while True:
                    if cancelled_at:
                        seen["iterations_after_cancel"] += 1
                    ctx.check()
                    time.sleep(0.01)
            except Cancelled:
                seen["raised"] = True
                raise

        h = self.m.submit(loop, name="loop", on_cancel=lambda: on_cancel.append(1),
                          on_done=lambda r: self.fail("on_done after cancel"))
        pump(self.m, lambda: h.state == "running", timeout=3)
        time.sleep(0.05)
        cancelled_at.append(time.perf_counter())
        h.cancel()
        self.assertEqual(h.state, CANCELLED)
        self.assertTrue(pump(self.m, lambda: seen["raised"], timeout=2))
        pump(self.m, lambda: False, timeout=0.1)
        self.assertLessEqual(seen["iterations_after_cancel"], 2)
        self.assertEqual(on_cancel, [1])
        h.cancel()                       # a second cancel changes nothing
        pump(self.m, lambda: False, timeout=0.05)
        self.assertEqual(on_cancel, [1])

    def test_error_reaches_on_error_with_traceback(self):
        got = []

        def boom(ctx):
            raise KeyError("missing-column")

        h = self.m.submit(boom, name="boom", on_error=lambda e, tb: got.append((e, tb)))
        self.assertTrue(pump(self.m, lambda: got))
        self.assertIsInstance(got[0][0], KeyError)
        self.assertIn("missing-column", got[0][1])
        self.assertIn("boom", got[0][1])
        self.assertEqual(h.state, ERROR)
        self.assertIn("missing-column", h.error)

    def test_error_without_on_error_goes_to_unhandled_hook(self):
        h = self.m.submit(lambda ctx: 1 / 0, name="div")
        self.assertTrue(pump(self.m, lambda: self.unhandled))
        self.assertIs(self.unhandled[0][0], h)
        self.assertIsInstance(self.unhandled[0][1], ZeroDivisionError)

    def test_token_cancelled_when_function_returns_ends_cancelled(self):
        gate = threading.Event()
        done = []

        def ignores_cancel(ctx):
            gate.wait(5)
            return "ignored"

        h = self.m.submit(ignores_cancel, name="x", on_done=done.append)
        h.cancel()
        gate.set()
        pump(self.m, lambda: False, timeout=0.3)
        self.assertEqual(done, [])
        self.assertEqual(h.state, CANCELLED)

    def test_callback_that_raises_does_not_stop_the_loop(self):
        results = []

        def bad(r):
            raise RuntimeError("callback bug")

        h1 = self.m.submit(lambda ctx: 1, name="bad", on_done=bad)
        pump(self.m, lambda: not h1.active)
        h2 = self.m.submit(lambda ctx: 2, name="good", on_done=results.append)
        self.assertTrue(pump(self.m, lambda: results == [2]))
        self.assertEqual(len(self.unhandled), 1)
        self.assertIn("callback bug", self.unhandled[0][2])
        self.assertEqual(h2.state, DONE)

    def test_progress_is_coalesced_per_poll(self):
        got = []
        gate = threading.Event()

        def chatty(ctx):
            for i in range(1000):
                ctx.progress(i / 999.0, "p%d" % i)
            gate.set()
            time.sleep(0.2)
            return "ok"

        h = self.m.submit(chatty, name="chatty", on_progress=lambda f, msg: got.append(msg))
        gate.wait(5)
        while self.m.pending_events() == 0:
            time.sleep(0.001)
        self.m.poll(50)
        self.assertEqual(got[-1], "p999")
        self.assertLessEqual(len(got), 2)       # never one call per report
        pump(self.m, lambda: not h.active)

    def test_poll_honours_its_budget(self):
        delivered = []

        def slow_cb(r):
            end = time.perf_counter() + 0.002      # spin: time.sleep on Windows rounds up to ~15 ms
            while time.perf_counter() < end:
                pass
            delivered.append(r)

        handles = [self.m.submit(lambda ctx, i=i: i, name="j%d" % i, on_done=slow_cb) for i in range(120)]
        deadline = time.monotonic() + 5
        while self.m.pending_events() < 240 and time.monotonic() < deadline:   # added + start + done
            time.sleep(0.01)
        t0 = time.perf_counter()
        n = self.m.poll(budget_ms=10)
        spent = (time.perf_counter() - t0) * 1000
        print("\n[poll budget] one poll(10 ms) ran %d callbacks in %.1f ms; %d of 120 done delivered"
              % (n, spent, len(delivered)))
        self.assertLess(spent, 10 + 2 + 8)     # the budget plus at most one callback, plus slack
        self.assertLess(len(delivered), 120)
        self.assertTrue(pump(self.m, lambda: len(delivered) == 120))
        self.assertTrue(all(h.state == DONE for h in handles))

    def test_jobs_lists_and_subscribe_unsubscribes(self):
        seen = []
        unsub = self.m.subscribe(seen.append)
        h = self.m.submit(lambda ctx: None, name="one")
        pump(self.m, lambda: not h.active)
        self.assertIn(h, self.m.jobs())          # ended jobs stay listed for 30 s
        n = len(seen)
        unsub()
        h2 = self.m.submit(lambda ctx: None, name="two")
        pump(self.m, lambda: not h2.active)
        self.assertEqual(len(seen), n)
        self.assertEqual([j.name for j in self.m.jobs()], ["one", "two"])


class ProcessJobTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = JobManager(io_threads=2, cpu_processes=2)

    @classmethod
    def tearDownClass(cls):
        cls.m.shutdown(wait=True)

    def setUp(self):
        self.unhandled = []
        self.m.on_unhandled_error = lambda h, e, tb: self.unhandled.append((h, e, tb))

    def test_process_job_result_and_error(self):
        got = []
        h = self.m.submit_process(demo.square, 7, name="square", on_done=got.append)
        self.assertTrue(pump(self.m, lambda: got, timeout=60))
        self.assertEqual(got, [49])
        self.assertEqual(h.state, DONE)
        errs = []
        h2 = self.m.submit_process(demo.fail_on, -1, name="fail",
                                   on_error=lambda e, tb: errs.append((e, tb)))
        self.assertTrue(pump(self.m, lambda: errs, timeout=30))
        self.assertIsInstance(errs[0][0], ValueError)
        self.assertIn("negative item -1", errs[0][1])
        self.assertEqual(h2.state, ERROR)

    def test_workers_run_below_normal_priority(self):
        got = []
        self.m.submit_process(demo.priority, name="priority", on_done=got.append)
        self.assertTrue(pump(self.m, lambda: got, timeout=60))
        import sys
        if sys.platform == "win32":
            self.assertEqual(got[0], 0x00004000)          # BELOW_NORMAL_PRIORITY_CLASS
        else:
            self.assertGreaterEqual(got[0], 5)

    def test_map_tolerating_errors(self):
        items_seen = []
        done = []
        h = self.m.submit_map(demo.fail_on, [1, 2, -3, 4, 5], name="map tolerant",
                              on_item=lambda i, r: items_seen.append((i, r)), on_done=done.append,
                              tolerate_errors=True)
        self.assertTrue(pump(self.m, lambda: done, timeout=60))
        self.assertEqual(done[0], [10, 20, None, 40, 50])
        self.assertEqual(sorted(items_seen), [(0, 10), (1, 20), (3, 40), (4, 50)])
        self.assertEqual(h.state, DONE)
        self.assertIn("item 2: ValueError: negative item -3", h.message)
        self.assertEqual(self.unhandled, [])

    def test_map_failing_item_ends_job_as_error(self):
        errs = []
        done = []
        items = [(0, 0.0, False), (1, 0.0, True)] + [(i, 0.3, False) for i in range(2, 30)]
        h = self.m.submit_map(demo.map_item, items, name="map strict", on_done=done.append,
                              on_error=lambda e, tb: errs.append((e, tb)))
        self.assertTrue(pump(self.m, lambda: errs, timeout=60))
        pump(self.m, lambda: False, timeout=0.5)
        self.assertEqual(done, [])
        self.assertIsInstance(errs[0][0], ValueError)
        self.assertIn("Item 1 of 30 failed", errs[0][1])
        self.assertEqual(h.state, ERROR)

    def test_map_order_progress_and_cancel(self):
        progress = []
        done = []
        h = self.m.submit_map(demo.square, list(range(12)), name="squares", on_done=done.append,
                              on_progress=lambda f, msg: progress.append(f))
        self.assertTrue(pump(self.m, lambda: done, timeout=60))
        self.assertEqual(done[0], [i * i for i in range(12)])
        self.assertTrue(all(0 <= f <= 1 for f in progress))
        self.assertEqual(h.fraction, 1.0)

        items_after = []
        cancelled = []
        items = [(i, 0.2, False) for i in range(40)]
        h2 = self.m.submit_map(demo.map_item, items, name="long map",
                               on_item=lambda i, r: items_after.append(i) if cancelled else None,
                               on_cancel=lambda: cancelled.append(1),
                               on_done=lambda r: self.fail("on_done after cancel"))
        self.assertTrue(pump(self.m, lambda: h2.state == "running", timeout=30))
        h2.cancel()
        pump(self.m, lambda: False, timeout=1.0)
        self.assertEqual(cancelled, [1])
        self.assertEqual(items_after, [])
        self.assertEqual(h2.state, CANCELLED)

    def test_superseded_process_job_calls_nothing(self):
        calls = []
        old = self.m.submit_process(demo.busy_cpu, 0.5, name="old", key="k",
                                    on_done=lambda r: calls.append("old"),
                                    on_cancel=lambda: calls.append("old-cancel"))
        new = self.m.submit_process(demo.square, 3, name="new", key="k", on_done=calls.append)
        self.assertTrue(pump(self.m, lambda: new.state == DONE, timeout=60))
        pump(self.m, lambda: False, timeout=1.0)
        self.assertEqual(calls, [9])
        self.assertEqual(old.state, CANCELLED)


class ShutdownTest(unittest.TestCase):
    def test_shutdown_with_jobs_in_flight(self):
        m = JobManager(io_threads=2, cpu_processes=2)
        calls = []
        stop_seen = threading.Event()

        def long_thread(ctx):
            try:
                while True:
                    ctx.check()
                    time.sleep(0.01)
            finally:
                stop_seen.set()

        t = m.submit(long_thread, name="thread", on_done=calls.append, on_cancel=lambda: calls.append("c"))
        p = m.submit_process(demo.busy_cpu, 60.0, name="process", on_done=calls.append)
        mp = m.submit_map(demo.map_item, [(i, 5.0, False) for i in range(10)], name="map",
                          on_done=calls.append)
        self.assertTrue(pump(m, lambda: p.state == "running" and mp.state == "running", timeout=60))
        procs = list((getattr(m._pool, "_processes", None) or {}).values())
        self.assertTrue(procs)
        t0 = time.perf_counter()
        m.shutdown(wait=False)
        self.assertLess(time.perf_counter() - t0, 0.2)       # wait=False does not block
        m.shutdown(wait=True)
        took = time.perf_counter() - t0
        print("\n[shutdown] with a 60 s process job and a map in flight: %.2f s" % took)
        self.assertLess(took, 10)
        self.assertTrue(stop_seen.is_set())
        self.assertTrue(all(not pr.is_alive() for pr in procs))
        self.assertEqual([h.state for h in (t, p, mp)], [CANCELLED] * 3)
        m.poll(50)
        self.assertEqual(calls, [])
        with self.assertRaises(RuntimeError):
            m.submit(long_thread, name="after")


if __name__ == "__main__":
    unittest.main()
