"""tkkit.runtime.jobs: what a JobManager guarantees.

Every callback runs on the polling thread; the latest job of a key wins; a cancelled job calls
nothing but on_cancel; progress is coalesced; one poll keeps to its budget; errors of jobs and of
callbacks are reported and never stop the loop; process jobs and maps answer; shutdown leaves no
thread behind.
"""
import contextlib
import io
import threading
import time
import unittest

from tests.kit import _a_helper as helper
from tests.kit import _runtime_jobfns as fns
from tkkit.runtime import jobs as jobs_mod
from tkkit.runtime.jobs import CANCELLED, DONE, ERROR, Cancelled, JobManager, fast_switch_interval

PROCESS_TIMEOUT_S = 30.0      # spawning the pool's first worker is slow on Windows


def poll_until(manager, cond, timeout=10.0, budget_ms=8.0):
    """Call manager.poll until cond() is true; returns whether it became true."""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        manager.poll(budget_ms)
        if cond():
            return True
        time.sleep(0.003)
    manager.poll(budget_ms)
    return bool(cond())


class JobsCase(unittest.TestCase):
    """A JobManager without a root (the test polls), shut down after the test."""

    WORKERS = 2
    PROCESSES = 1

    def setUp(self):
        self.jobs = JobManager(None, workers=self.WORKERS, processes=self.PROCESSES)
        self.addCleanup(self.jobs.shutdown, True)


class ThreadJobTests(JobsCase):

    def test_result_arrives_through_poll_on_the_polling_thread(self):
        seen = {}

        def work(ctx, a, b=0):
            seen["worker"] = threading.get_ident()
            return a + b

        job = self.jobs.submit(work, 2, b=3, on_done=lambda r: seen.update(done=threading.get_ident(), r=r))
        deadline = time.monotonic() + 5.0
        while "worker" not in seen and time.monotonic() < deadline:
            time.sleep(0.002)
        time.sleep(0.02)
        self.assertNotIn("done", seen, "on_done ran before poll was called: it came from the worker")
        self.assertTrue(poll_until(self.jobs, lambda: "done" in seen))
        self.assertEqual(seen["r"], 5)
        self.assertEqual(seen["done"], threading.get_ident())
        self.assertNotEqual(seen["worker"], threading.get_ident())
        self.assertEqual((job.state, job.result, job.fraction, job.name), (DONE, 5, 1.0, "work"))
        self.assertTrue(self.jobs.idle())

    def test_latest_job_of_a_key_wins(self):
        gate = threading.Event()
        calls = []

        def slow(ctx, tag):
            gate.wait(5.0)
            return tag

        first = self.jobs.submit(slow, "first", key="view", on_done=calls.append,
                                 on_cancel=lambda: calls.append("first cancelled"),
                                 on_error=lambda e, t: calls.append("first error"))
        second = self.jobs.submit(slow, "second", key="view", on_done=calls.append)
        self.assertEqual(first.state, CANCELLED)
        self.assertTrue(first.superseded)
        self.assertTrue(second.active)
        gate.set()
        self.assertTrue(poll_until(self.jobs, lambda: second.state == DONE))
        poll_until(self.jobs, self.jobs.idle, timeout=2.0)
        self.assertEqual(calls, ["second"], "the superseded job called back")

    def test_a_key_does_not_touch_other_keys(self):
        done = []
        a = self.jobs.submit(lambda ctx: "a", key="one", on_done=done.append)
        b = self.jobs.submit(lambda ctx: "b", key="two", on_done=done.append)
        c = self.jobs.submit(lambda ctx: "c", on_done=done.append)
        self.assertTrue(poll_until(self.jobs, lambda: len(done) == 3))
        self.assertEqual(sorted(done), ["a", "b", "c"])
        self.assertEqual([j.state for j in (a, b, c)], [DONE] * 3)

    def test_cancel_calls_on_cancel_and_never_on_done(self):
        calls = []
        ended = threading.Event()

        def loop(ctx):
            try:
                while not ctx.cancelled():
                    time.sleep(0.003)
                return "finished anyway"
            finally:
                ended.set()

        job = self.jobs.submit(loop, on_done=calls.append, on_cancel=lambda: calls.append("cancelled"))
        self.assertTrue(poll_until(self.jobs, lambda: job.state == "running"))
        job.cancel()
        self.assertEqual(job.state, CANCELLED)
        self.assertFalse(job.superseded)
        self.assertTrue(ended.wait(5.0))
        poll_until(self.jobs, self.jobs.idle, timeout=2.0)
        self.jobs.poll()
        self.assertEqual(calls, ["cancelled"])

    def test_check_stops_a_cooperative_loop(self):
        ended = threading.Event()
        turns = []

        def loop(ctx):
            try:
                while True:
                    ctx.check()
                    turns.append(1)
                    time.sleep(0.002)
            except Cancelled:
                ended.set()
                raise

        job = self.jobs.submit(loop)
        self.assertTrue(poll_until(self.jobs, lambda: len(turns) > 2))
        job.cancel()
        self.assertTrue(ended.wait(5.0), "ctx.check() did not raise Cancelled in the worker")
        n = len(turns)
        time.sleep(0.03)
        self.assertEqual(len(turns), n, "the loop went on after the cancel")

    def test_cancel_key(self):
        gate = threading.Event()
        a = self.jobs.submit(lambda ctx: gate.wait(5.0), key="k")
        b = self.jobs.submit(lambda ctx: gate.wait(5.0), key="other")
        self.assertEqual(self.jobs.cancel_key("k"), 1)
        self.assertEqual(a.state, CANCELLED)
        self.assertTrue(b.active)
        gate.set()

    def test_progress_is_coalesced_and_the_last_one_arrives(self):
        reported = threading.Event()
        got = []

        def chatty(ctx):
            for i in range(10000):
                ctx.progress((i + 1) / 10000.0, "step %d" % (i + 1))
            reported.set()
            return "ok"

        job = self.jobs.submit(chatty, on_progress=lambda f, m: got.append((f, m)))
        self.assertTrue(reported.wait(10.0))
        self.assertTrue(poll_until(self.jobs, lambda: job.state == DONE))
        self.assertLess(len(got), 100, "10,000 reports were delivered one by one")
        self.assertGreaterEqual(len(got), 1)
        self.assertEqual(got[-1], (1.0, "step 10000"))

    def test_progress_updates_the_job_and_listeners(self):
        gate = threading.Event()
        states = []
        unsubscribe = self.jobs.subscribe(lambda j: states.append((j.state, j.fraction)))

        def work(ctx):
            ctx.progress(0.25, "a quarter")
            gate.wait(5.0)
            ctx.progress(2.0, "clamped")
            return 1

        job = self.jobs.submit(work)
        self.assertTrue(poll_until(self.jobs, lambda: job.fraction == 0.25))
        self.assertEqual(job.message, "a quarter")
        gate.set()
        self.assertTrue(poll_until(self.jobs, lambda: job.state == DONE))
        self.assertIn(("running", 0.25), states)
        self.assertEqual(states[-1], (DONE, 1.0))
        unsubscribe()
        n = len(states)
        self.jobs.submit(lambda ctx: None)
        poll_until(self.jobs, self.jobs.idle, timeout=2.0)
        self.assertEqual(len(states), n, "a listener was called after it unsubscribed")

    def test_poll_keeps_to_its_budget(self):
        n_jobs = 2000
        ran = []
        lock = threading.Lock()
        delivered = []

        def quick(ctx, i):
            with lock:
                ran.append(i)
            return i

        def slow_callback(result):
            end = time.perf_counter() + 0.0002
            while time.perf_counter() < end:
                pass
            delivered.append(result)

        for i in range(n_jobs):
            self.jobs.submit(quick, i, on_done=slow_callback)
        deadline = time.monotonic() + 20.0
        while len(ran) < n_jobs and time.monotonic() < deadline:
            time.sleep(0.005)
        self.assertEqual(len(ran), n_jobs)
        time.sleep(0.05)                       # the workers' last events reach the queue
        best = None
        first_count = None
        for _ in range(3):                     # three measured polls: the best one is the reading
            t0 = time.perf_counter()
            self.jobs.poll(budget_ms=8.0)
            took = (time.perf_counter() - t0) * 1000.0
            best = took if best is None else min(best, took)
            if first_count is None:
                first_count = len(delivered)
        self.assertLess(first_count, n_jobs, "one poll delivered everything: the budget was ignored")
        self.assertLess(len(delivered), n_jobs)
        self.assertGreater(self.jobs.pending_events(), 0)
        helper.budget(self, best, 16.0, "JobManager.poll(budget_ms=8) with 2,000 results waiting")
        self.assertTrue(poll_until(self.jobs, lambda: len(delivered) == n_jobs, timeout=20.0))
        self.assertEqual(sorted(delivered), list(range(n_jobs)))
        self.assertTrue(self.jobs.idle())

    def test_an_error_reaches_on_error_with_its_traceback(self):
        got = []

        def broken(ctx):
            raise ValueError("no such column")

        job = self.jobs.submit(broken, on_error=lambda exc, text: got.append((exc, text)),
                               on_done=lambda r: got.append("done"))
        self.assertTrue(poll_until(self.jobs, lambda: got))
        exc, text = got[0]
        self.assertIsInstance(exc, ValueError)
        self.assertIn("Traceback", text)
        self.assertIn("no such column", text)
        self.assertIn("in broken", text)
        self.assertEqual(job.state, ERROR)
        self.assertEqual(job.error, text)
        self.assertEqual(job.message, "ValueError: no such column")
        self.assertEqual(len(got), 1)

    def test_an_error_nobody_handles_reaches_on_unhandled_error(self):
        got = []
        self.jobs.on_unhandled_error = lambda job, exc, text: got.append((job.name, type(exc).__name__, text))

        def broken(ctx):
            raise KeyError("missing")

        self.jobs.submit(broken, name="Reading the table")
        self.assertTrue(poll_until(self.jobs, lambda: got))
        self.assertEqual(got[0][:2], ("Reading the table", "KeyError"))
        self.assertIn("Traceback", got[0][2])

    def test_an_exception_in_a_callback_does_not_stop_the_loop(self):
        unhandled = []
        done = []
        self.jobs.on_unhandled_error = lambda job, exc, text: unhandled.append(str(exc))

        def bad_callback(result):
            raise RuntimeError("the callback failed")

        self.jobs.submit(lambda ctx: 1, on_done=bad_callback)
        self.jobs.submit(lambda ctx: 2, on_done=done.append)
        self.assertTrue(poll_until(self.jobs, lambda: done and unhandled))
        self.assertEqual(done, [2])
        self.assertEqual(unhandled, ["the callback failed"])
        # and the manager still works
        self.jobs.submit(lambda ctx: 3, on_done=done.append)
        self.assertTrue(poll_until(self.jobs, lambda: done == [2, 3]))

    def test_without_a_hook_an_unhandled_error_goes_to_stderr(self):
        err = io.StringIO()

        def broken(ctx):
            raise ValueError("said on stderr")

        with contextlib.redirect_stderr(err):
            job = self.jobs.submit(broken)
            self.assertTrue(poll_until(self.jobs, lambda: job.state == ERROR))
        self.assertIn("said on stderr", err.getvalue())
        self.assertIn("unhandled error in job", err.getvalue())

    def test_jobs_lists_active_and_recently_ended(self):
        gate = threading.Event()
        a = self.jobs.submit(lambda ctx: gate.wait(5.0), name="waits")
        self.assertEqual([j.id for j in self.jobs.active_jobs()], [a.id])
        self.assertFalse(self.jobs.idle())
        gate.set()
        self.assertTrue(poll_until(self.jobs, lambda: a.state == DONE))
        self.assertEqual(self.jobs.active_jobs(), [])
        self.assertEqual([j.id for j in self.jobs.jobs()], [a.id])

    def test_unknown_kind_is_refused(self):
        with self.assertRaises(ValueError):
            self.jobs.submit(lambda ctx: None, kind="fiber")


class ShutdownTests(unittest.TestCase):

    def test_shutdown_leaves_no_thread_and_is_safe_twice(self):
        before = set(threading.enumerate())
        jobs = JobManager(None, workers=3, processes=1)
        gate = threading.Event()
        calls = []
        stuck = jobs.submit(lambda ctx: gate.wait(1.0), on_done=calls.append,
                            on_cancel=lambda: calls.append("cancelled"))
        quick = jobs.submit(lambda ctx: 1, on_done=calls.append)
        poll_until(jobs, lambda: quick.state == DONE)
        mine = [t for t in threading.enumerate() if t not in before and t.name.startswith("tkkit-io-")]
        self.assertEqual(len(mine), 3)
        gate.set()
        jobs.shutdown(wait=True)
        jobs.shutdown(wait=True)
        self.assertTrue(jobs.closed)
        left = [t.name for t in threading.enumerate() if t not in before and t.name.startswith("tkkit-")]
        self.assertEqual(left, [])
        jobs.poll()
        self.assertEqual(calls, [1], "a job cancelled by shutdown called back")
        self.assertEqual(stuck.state, CANCELLED)

    def test_submit_after_shutdown_raises(self):
        jobs = JobManager(None)
        jobs.shutdown()
        with self.assertRaises(RuntimeError):
            jobs.submit(lambda ctx: None)
        with self.assertRaises(RuntimeError):
            jobs.map(fns.square, [1, 2])

    def test_start_needs_a_root(self):
        jobs = JobManager(None)
        self.addCleanup(jobs.shutdown)
        with self.assertRaises(RuntimeError):
            jobs.start()


class ProcessJobTests(JobsCase):
    """One pool process is enough to show that process jobs answer; the pool is spawned once per
    test that needs it."""

    PROCESSES = 2

    def test_a_process_job_result_and_error_arrive(self):
        import os
        got = {}
        ok = self.jobs.submit(fns.pid_and_sum, [1, 2, 3], kind="process", on_done=lambda r: got.update(ok=r),
                              on_progress=lambda f, m: got.update(progress=True))
        bad = self.jobs.submit(fns.fail, "wrong shape", kind="process",
                               on_error=lambda exc, text: got.update(bad=(exc, text)))
        self.assertEqual(ok.kind, "process")
        self.assertTrue(poll_until(self.jobs, lambda: "ok" in got and "bad" in got, timeout=PROCESS_TIMEOUT_S),
                        "the process jobs did not answer in %g s" % PROCESS_TIMEOUT_S)
        pid, total = got["ok"]
        self.assertEqual(total, 6)
        self.assertNotEqual(pid, os.getpid(), "the process job ran in this process")
        exc, text = got["bad"]
        self.assertIsInstance(exc, ValueError)
        self.assertIn("wrong shape", text)
        self.assertIn("fail", text)           # the remote traceback names the function
        self.assertEqual((ok.state, bad.state), (DONE, ERROR))
        self.assertNotIn("progress", got)

    def test_a_process_job_of_a_key_is_superseded(self):
        done = []
        first = self.jobs.submit(fns.slow_square, 2, kind="process", key="fit", on_done=done.append)
        second = self.jobs.submit(fns.square, 3, kind="process", key="fit", on_done=done.append)
        self.assertTrue(first.superseded)
        self.assertTrue(poll_until(self.jobs, lambda: second.state == DONE, timeout=PROCESS_TIMEOUT_S))
        poll_until(self.jobs, self.jobs.idle, timeout=5.0)
        self.assertEqual(done, [9])

    def test_map_delivers_items_progress_and_the_list(self):
        items, progress, done = {}, [], []
        job = self.jobs.map(fns.square, range(8), on_item=items.__setitem__,
                            on_progress=lambda f, m: progress.append(f), on_done=done.append)
        self.assertEqual(job.kind, "map")
        self.assertTrue(poll_until(self.jobs, lambda: done, timeout=PROCESS_TIMEOUT_S))
        self.assertEqual(done[0], [i * i for i in range(8)])
        self.assertEqual(items, dict((i, i * i) for i in range(8)))
        self.assertEqual(progress, sorted(progress))
        self.assertEqual(job.message, "8 of 8")

    def test_map_error_and_tolerated_error(self):
        errors, item_errors, done = [], [], []
        strict = self.jobs.map(fns.square_or_fail, range(6), on_error=lambda exc, text: errors.append(text),
                               on_done=lambda r: done.append("strict"))
        lenient = self.jobs.map(fns.square_or_fail, range(6), tolerate_errors=True,
                                on_item_error=lambda i, why: item_errors.append((i, why)), on_done=done.append)
        self.assertTrue(poll_until(self.jobs, lambda: errors and len(done) == 1, timeout=PROCESS_TIMEOUT_S))
        self.assertIn("Item 3 of 6 failed", errors[0])
        self.assertEqual(strict.state, ERROR)
        self.assertEqual(done[0], [0, 1, 4, None, 16, 25])
        self.assertEqual(item_errors, [(3, "item three")])
        self.assertIn("1 failed", lenient.message)

    def test_warm_up_and_an_empty_map(self):
        done = []
        self.jobs.warm_up(modules=("json", "no_such_module_for_the_kit"))
        self.jobs.warm_up()
        self.jobs.map(fns.square, [], on_done=done.append)
        job = self.jobs.submit(fns.square, 7, kind="process", on_done=done.append)
        self.assertTrue(poll_until(self.jobs, lambda: len(done) == 2, timeout=PROCESS_TIMEOUT_S))
        self.assertEqual(sorted(done, key=str), [49, []])
        self.assertEqual(job.result, 49)

    def test_shutdown_with_a_busy_pool_returns(self):
        job = self.jobs.map(fns.slow_square, range(200))
        self.assertTrue(poll_until(self.jobs, lambda: (job.fraction or 0) > 0, timeout=PROCESS_TIMEOUT_S))
        t0 = time.monotonic()
        self.jobs.shutdown(wait=True)
        self.assertLess(time.monotonic() - t0, 20.0)
        self.assertEqual(job.state, CANCELLED)


class BlasThreadTests(unittest.TestCase):
    """A pool of N processes whose numeric library starts N threads each is slower than one
    process: each pool process gets `blas_threads` threads, and a value already set wins."""

    def test_pool_processes_get_the_blas_threads_asked_for(self):
        import os
        from tkkit.runtime.jobs import BLAS_THREAD_VARS
        saved = dict((var, os.environ.pop(var, None)) for var in BLAS_THREAD_VARS)
        left_alone = JobManager(None, processes=1, blas_threads=None)
        jobs = JobManager(None, processes=1, blas_threads=2)
        try:
            left_alone._get_pool()
            self.assertEqual([var for var in BLAS_THREAD_VARS if var in os.environ], [],
                             "blas_threads=None changed the environment")
            os.environ["OMP_NUM_THREADS"] = "6"                  # what was set before wins
            got = []
            jobs.submit(fns.environment, BLAS_THREAD_VARS, kind="process", on_done=got.append)
            self.assertTrue(poll_until(jobs, lambda: bool(got), timeout=PROCESS_TIMEOUT_S))
            self.assertEqual(got[0], {"OPENBLAS_NUM_THREADS": "2", "OMP_NUM_THREADS": "6",
                                      "MKL_NUM_THREADS": "2"})
            self.assertEqual(JobManager(None).blas_threads, 1, "the default is one thread")
        finally:
            left_alone.shutdown(True)
            jobs.shutdown(True)
            for var, value in saved.items():
                os.environ.pop(var, None)
                if value is not None:
                    os.environ[var] = value


class SwitchIntervalTests(unittest.TestCase):

    def test_fast_switch_interval_sets_and_restores(self):
        import sys
        old = sys.getswitchinterval()
        fast = fast_switch_interval()
        try:
            self.assertAlmostEqual(sys.getswitchinterval(), jobs_mod.GIL_SWITCH_INTERVAL_S)
        finally:
            fast.restore()
        fast.restore()
        self.assertAlmostEqual(sys.getswitchinterval(), old)
        with fast_switch_interval(0.001):
            self.assertAlmostEqual(sys.getswitchinterval(), 0.001)
        self.assertAlmostEqual(sys.getswitchinterval(), old)


class WithRootTests(helper.KitCase):
    """With a root the manager polls by itself: the test only runs the Tk loop."""

    SIZE = (400, 300)

    def setUp(self):
        super(WithRootTests, self).setUp()
        self.jobs = JobManager(self.root, workers=2, processes=1)
        self.addCleanup(self.jobs.shutdown, True)

    def test_start_delivers_results_while_the_test_only_pumps(self):
        got = []
        self.jobs.start()
        self.jobs.start()                      # twice: still one loop
        self.assertTrue(self.jobs.polling)
        self.jobs.submit(lambda ctx: "from a thread", on_done=lambda r: got.append((r, threading.get_ident())))
        self.assertTrue(self.wait_for(lambda: got))
        self.assertEqual(got, [("from a thread", threading.get_ident())])
        self.jobs.stop()
        self.assertFalse(self.jobs.polling)
        self.jobs.submit(lambda ctx: "after stop", on_done=lambda r: got.append(r))
        self.pump(80)
        self.assertEqual(len(got), 1, "a result was delivered after stop()")
        self.jobs.poll()
        self.assertTrue(self.wait_for(lambda: len(got) == 2, jobs=self.jobs))

    def test_call_in_tk_from_a_job_runs_on_the_tk_thread(self):
        from tkkit.runtime import call_in_tk
        seen = []

        def work(ctx):
            call_in_tk(self.root, lambda: seen.append(("call", threading.get_ident())))
            seen.append(("worker", threading.get_ident()))
            return None

        self.jobs.start()
        self.jobs.submit(work)
        self.assertTrue(self.wait_for(lambda: len(seen) == 2))
        idents = dict(seen)
        self.assertEqual(idents["call"], threading.get_ident())
        self.assertNotEqual(idents["worker"], threading.get_ident())

    def test_shutdown_stops_the_loop_and_leaves_no_timer(self):
        before = set(self.root.tk.splitlist(self.root.tk.call("after", "info")))
        self.jobs.start()
        self.pump(40)
        self.jobs.shutdown(wait=True)
        self.pump(40)
        after = set(self.root.tk.splitlist(self.root.tk.call("after", "info")))
        self.assertEqual(after - before, set())


if __name__ == "__main__":
    unittest.main()
