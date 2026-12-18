"""What the window tests share: the application in a window nobody sees, and the walk's states.

    class MyTest(support.AppCase):
        def test_it(self):
            shell = self.open_app((1280, 775), 120)
            for tab, state in support.tour(self, shell):
                ...                                  # the window is in that state now

`open_app` builds the real application (`build_app`) on a root of `tkkit.testing.harness`; at the
end of the test the window is closed, its jobs and processes are ended, and the test fails when the
window was visible, when an exception was raised inside a Tk callback, or when the application's
error log holds anything.

`tour` goes through the steps of tools/walk/steps.py, the written list of every tab and state, and
checks at each what the step expects before it hands the state to the test: a layout or a chart is
only judged in a state that was really reached.
"""
import unittest

from app.ui.app import build_app
from tkkit.testing import harness
from tools.walk import steps as walk_steps
from tools.walk import walk

SIZES = tuple(tuple(size) for size in walk_steps.SIZES)
DPIS = tuple(walk_steps.DPIS)
SETTLE_MS = 60


def cases():
    """Every (size, dpi) a window test runs at, as (name, size, dpi)."""
    return [("%dx%d_at_%d_dpi" % (size[0], size[1], dpi), size, dpi) for size in SIZES for dpi in DPIS]


def left_out(size, dpi):
    """Under `check.py --quick` only the smallest window at 125 % is walked."""
    return harness.quick() and (tuple(size), dpi) != (SIZES[0], DPIS[-1])


def per_case(method_name, doc):
    """A class decorator: one test per (size, dpi), each calling `self.<method_name>(size, dpi)`.
    A case left out by --quick is skipped and says so."""
    def decorate(cls):
        for name, size, dpi in cases():
            def test(self, size=size, dpi=dpi):
                if left_out(size, dpi):
                    self.skipTest("left out by --quick: %d x %d at %d dpi" % (size[0], size[1], dpi))
                getattr(self, method_name)(size, dpi)
            test.__doc__ = "%s at %d x %d, %d dpi" % (doc, size[0], size[1], dpi)
            setattr(cls, "test_%s" % name, test)
        return cls
    return decorate


class AppCase(unittest.TestCase):
    """A TestCase whose windows are the application's, unseen."""

    def open_app(self, size=SIZES[0], dpi=DPIS[0], data=None):
        """The application's AppShell on a new background root of `size` at `dpi`."""
        root = harness.make_root(size, dpi)
        try:
            shell = build_app(root, data=data)
        except Exception:
            harness.close(root)
            raise
        self.addCleanup(self.close_app, shell)
        harness.pump(root, SETTLE_MS)
        return shell

    def close_app(self, shell):
        """Close the window and end its jobs; fail on what must never happen in it."""
        if shell.closed:
            return
        root = shell.root
        unseen = harness.is_background(root) and not harness.foreground_is(root)
        raised = list(harness.callback_errors(root)) + [str(e) for e in shell.errors]
        shell.close()
        shell.jobs.shutdown(wait=True)
        harness.close(root)
        if not unseen:
            self.fail("the application's window was visible or the foreground window")
        if raised:
            self.fail("%d exception(s) inside Tk callbacks or jobs:\n  %s" % (len(raised), "\n  ".join(raised)))

    def settle(self, shell, timeout_s=60.0):
        """Pump until nothing is on its way, then let the draws that followed happen."""
        harness.pump(shell.root, SETTLE_MS)
        self.assertTrue(shell.wait_idle(timeout_s), "the application was not idle within %.0f s" % timeout_s)
        harness.pump(shell.root, SETTLE_MS)
        shell.root.update_idletasks()

    def wait(self, shell, predicate, timeout_s=30.0, what="the condition"):
        self.assertTrue(harness.wait_for(shell.root, predicate, timeout_s),
                        "%s did not come within %.0f s" % (what, timeout_s))
        harness.pump(shell.root, SETTLE_MS)

    def state(self, shell, tab):
        """The test_state() of one tab."""
        return shell.tab(tab).test_state()


def run_step(case, shell, step):
    """Do one step of the walk's list as tools/walk/walk.py does (tab, set, call, wait), then check
    its "expect". Returns the state's name, None for a step that records nothing."""
    root = shell.root
    name = "step %r" % (step.get("state") or walk._describe(step),)
    if step.get("tab") is not None:
        shell.select(step["tab"])
    for key, value in (step.get("set") or {}).items():
        shell.set_context(key, value)
    if step.get("call") is not None:
        step["call"](shell, *step.get("args", ()), **step.get("kwargs", {}))
    wait, timeout = step.get("wait", True), float(step.get("timeout", 30.0))
    if callable(wait):
        case.assertTrue(harness.wait_for(root, lambda: bool(wait(shell)), timeout),
                        "%s: what it waits for did not come within %.0f s" % (name, timeout))
    else:
        harness.pump(root, SETTLE_MS)
        case.assertTrue(shell.wait_idle(timeout), "%s: not idle within %.0f s" % (name, timeout))
    harness.pump(root, SETTLE_MS)
    root.update_idletasks()
    wrong = ["%s is %s, expected %s" % (row["key"], row["got"], row["expected"])
             for row in walk.check_expected(shell, step.get("expect") or {}) if not row["ok"]]
    case.assertEqual(wrong, [], "%s on tab %r was not reached" % (name, shell.current))
    return step.get("state")


def tour(case, shell, steps=None):
    """Go through the walk's steps; yields (tab, state) at every recorded state, the window being
    in it. Two states of one tab never share a name."""
    seen = set()
    for step in (walk_steps.STEPS if steps is None else steps):
        state = run_step(case, shell, step)
        if state is not None:
            key = (shell.current, state)
            case.assertNotIn(key, seen, "two steps of the walk record the same state")
            seen.add(key)
            yield key
