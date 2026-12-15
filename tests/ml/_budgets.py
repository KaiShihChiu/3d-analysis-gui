"""Several budgets of one test through the shared check (tests/_timing.py; inbox E-132).

One baseline pair is taken per test, around all its timed runs (a pair per call made builder-plot's
timing tests 8x slower). Every budget is checked before any skip is raised, so a budget not shown on a
loaded machine never hides another budget's miss on a quiet one. Call it as the test's last statement:
a skip must never hide a correctness assertion.
"""
import unittest

from tests._timing import check_budget, quiet_baseline

__all__ = ["check_budget", "check_budgets", "quiet_baseline"]


def check_budgets(testcase, items, baselines):
    """`items`: (seconds, budget_s, what) tuples. A miss on a quiet machine fails at once (after the
    checks before it passed or were noted); misses on a loaded machine are skipped after all are read."""
    skipped = []
    for seconds, budget_s, what in items:
        try:
            check_budget(testcase, seconds, budget_s, what, baselines)
        except unittest.SkipTest as e:
            skipped.append(str(e))
    if skipped:
        raise unittest.SkipTest("; ".join(skipped))
