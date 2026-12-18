"""tkkit.runtime.tkthread: the only door into the Tk thread, and interpreters let go on their thread.

`call_in_tk` may be called from any thread and its calls run on the Tk thread, in order; a call
that raises is kept and the loop goes on; one look at the queue keeps to its budget; a closed
root's interpreter is released by `release()` on the thread that made it.
"""
import contextlib
import io
import threading
import time
import unittest

from tests.kit import _a_helper as helper
from tkkit.runtime import tkthread
from tkkit.runtime.tkthread import call_in_tk


class CallInTkTests(helper.KitCase):

    SIZE = (300, 200)

    def setUp(self):
        super(CallInTkTests, self).setUp()
        self.addCleanup(tkthread.uninstall, self.root)

    def test_calls_from_four_threads_run_on_the_tk_thread_in_order(self):
        tkthread.install(self.root)
        tkthread.install(self.root)            # twice: still one loop
        seen = []

        def record(tag, i):
            seen.append((threading.get_ident(), tag, i))

        def sender(tag):
            for i in range(100):
                call_in_tk(self.root, record, tag, i)

        threads = [threading.Thread(target=sender, args=(tag,)) for tag in "abcd"]
        for t in threads:
            t.start()
        self.assertTrue(self.wait_for(lambda: len(seen) == 400, timeout_s=10.0))
        for t in threads:
            t.join(2.0)
        me = threading.get_ident()
        self.assertEqual(set(ident for ident, _tag, _i in seen), {me})
        for tag in "abcd":
            self.assertEqual([i for _ident, t, i in seen if t == tag], list(range(100)))
        self.assertEqual(tkthread.pending_calls(self.root), 0)

    def test_a_call_made_before_install_waits_and_then_runs(self):
        got = []
        t = threading.Thread(target=lambda: call_in_tk(self.root, got.append, "early"))
        t.start()
        t.join(2.0)
        self.pump(60)
        self.assertEqual(got, [])
        self.assertEqual(tkthread.pending_calls(self.root), 1)
        tkthread.install(self.root)
        self.assertTrue(self.wait_for(lambda: got == ["early"]))

    def test_a_call_that_raises_is_kept_and_the_loop_goes_on(self):
        tkthread.install(self.root)
        got = []

        def boom():
            raise RuntimeError("the call failed")

        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            call_in_tk(self.root, boom)
            call_in_tk(self.root, got.append, "after the failure")
            self.assertTrue(self.wait_for(lambda: got))
            call_in_tk(self.root, got.append, "and later")
            self.assertTrue(self.wait_for(lambda: len(got) == 2))
        errors = tkthread.call_errors(self.root)
        self.assertEqual(len(errors), 1)
        self.assertIn("the call failed", errors[0])
        self.assertIn("Traceback", errors[0])
        self.assertIn("the call failed", err.getvalue())

    def test_drain_keeps_to_its_budget(self):
        ran = []

        def slow(i):
            end = time.perf_counter() + 0.0005
            while time.perf_counter() < end:
                pass
            ran.append(i)

        for i in range(200):
            call_in_tk(self.root, slow, i)
        best = None
        first = None
        for _ in range(3):
            t0 = time.perf_counter()
            n = tkthread.drain(self.root, budget_ms=5.0)
            took = (time.perf_counter() - t0) * 1000.0
            best = took if best is None else min(best, took)
            first = n if first is None else first
        self.assertGreaterEqual(first, 1)
        self.assertLess(len(ran), 200, "one look ran everything: the budget was ignored")
        self.assertEqual(tkthread.pending_calls(self.root), 200 - len(ran))
        helper.budget(self, best, 12.0, "tkthread.drain(budget_ms=5) with 200 calls waiting")
        for _ in range(200):
            if not tkthread.drain(self.root, budget_ms=50.0):
                break
        self.assertEqual(ran, list(range(200)))

    def test_uninstall_stops_the_loop_and_leaves_no_timer(self):
        tcl = self.root.tk
        before = set(tcl.splitlist(tcl.call("after", "info")))
        tkthread.install(self.root)
        self.pump(40)
        self.assertEqual(len(set(tcl.splitlist(tcl.call("after", "info"))) - before), 1)
        tkthread.uninstall(self.root)
        self.assertEqual(set(tcl.splitlist(tcl.call("after", "info"))) - before, set())
        got = []
        call_in_tk(self.root, got.append, 1)
        self.pump(50)
        self.assertEqual(got, [], "a call ran after uninstall")
        self.assertEqual(tkthread.drain(self.root), 1)      # the door still opens by hand
        self.assertEqual(got, [1])


class KeepReleaseTests(unittest.TestCase):

    def test_a_closed_root_is_let_go_by_release(self):
        tkthread.release()
        n0 = tkthread.kept_count()
        root = helper.make_root((200, 100))                 # a background root: keeps the interpreter
        self.assertEqual(tkthread.kept_count(), n0 + 1)
        tkthread.keep(root)                                 # twice: still held once
        self.assertEqual(tkthread.kept_count(), n0 + 1)
        self.assertEqual(tkthread.release(), 0, "a living root's interpreter was let go")
        helper.close(root)
        root = None
        tkthread.release()
        self.assertEqual(tkthread.kept_count(), n0)
        self.assertEqual(helper.WATCH.violations(), [])

    def test_release_on_another_thread_lets_nothing_go(self):
        tkthread.release()
        root = helper.make_root((200, 100))
        n1 = tkthread.kept_count()
        helper.close(root)
        root = None
        freed = []
        t = threading.Thread(target=lambda: freed.append(tkthread.release()))
        t.start()
        t.join(5.0)
        self.assertEqual(freed, [0], "an interpreter was deleted from another thread")
        self.assertEqual(tkthread.kept_count(), n1)
        self.assertEqual(tkthread.release(), 1)             # here, on its own thread, it goes
        self.assertEqual(helper.WATCH.violations(), [])


if __name__ == "__main__":
    unittest.main()
