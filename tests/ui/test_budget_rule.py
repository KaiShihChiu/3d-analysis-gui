"""The quiet-machine rule of tests/ui is the one of tests/_timing.py (W4-ui-budgets part 1).

No window: the baselines are made by hand, so each outcome is shown whatever the machine does.
"""
import unittest
from unittest import mock

from tests import _timing
from tests.ui import helpers


def base(p95, cpu):
    return {"p95_ms": p95, "cpu_pct": cpu}


def _Probe():
    return unittest.TestCase()      # a bare case to fail on; not collected as a test


class BudgetRuleTest(unittest.TestCase):
    def test_one_place_holds_the_cpu_limit(self):
        self.assertEqual(helpers.CPU_LOADED_PCT, _timing.CPU_LOADED_PCT)
        self.assertEqual(_timing._cpu_loaded_pct(16), 20.5)
        self.assertFalse(hasattr(helpers, "_system_times"))
        with open(helpers.__file__, encoding="utf-8") as f:
            src = f.read()
        self.assertNotIn("CPU_LOADED_PCT = 30", src)

    def test_met_budget_passes_even_when_loaded(self):
        helpers.check_budget(_Probe(), True, "x", [base(40.0, 90.0)])

    def test_miss_on_a_quiet_machine_fails(self):
        q = _timing.CPU_LOADED_PCT - 5.0
        with self.assertRaises(AssertionError) as cm:
            helpers.check_budget(_Probe(), False, "x budget", [base(6.0, q), base(7.0, q)])
        self.assertIn("missed on a quiet machine", str(cm.exception))

    def test_miss_with_cpu_between_the_new_and_old_limit_is_not_shown(self):
        # 25 % on 16 CPUs: quiet under the old fixed 30, loaded under _timing's 20.5
        cpu = (_timing.CPU_LOADED_PCT + 30.0) / 2.0 if _timing.CPU_LOADED_PCT < 30 else 50.0
        with mock.patch.object(_timing, "STRICT", False):
            with self.assertRaises(unittest.SkipTest) as cm:
                helpers.check_budget(_Probe(), False, "x budget", [base(6.0, 10.0), base(6.0, cpu)])
        msg = str(cm.exception)
        self.assertIn("budget not shown", msg)
        self.assertIn("CPU 10/%.0f %%" % cpu, msg)

    def test_late_tk_loop_or_unread_cpu_is_loaded(self):
        self.assertTrue(helpers.is_loaded(base(20.0, 5.0)))
        self.assertTrue(helpers.is_loaded(base(6.0, float("nan"))))
        self.assertFalse(helpers.is_loaded(base(6.0, 5.0)))

    def test_readings_go_through_the_owners_outlier_rule(self):
        """2026-12-17: a quiet miss with `readings` is judged by tests/_timing.judge_reading: noted (the test
        passes) inside median + 5 sd of the key's own quiet readings or with fewer than 5, an outlier fails."""
        import os
        import tempfile
        q = _timing.CPU_LOADED_PCT - 5.0
        quiet = [base(6.0, q), base(6.5, q)]
        tmp = tempfile.mkdtemp(prefix="semlab-budget-rule-")
        hist = os.path.join(tmp, "history.json")
        try:
            with mock.patch.dict(os.environ, {"SEMLAB_BUDGET_HISTORY": hist, "SEMLAB_BUDGET_LOG": ""}):
                key = "ui.test_rule.p99"
                # few readings yet: a miss is noted, the test goes on
                helpers.check_budget(_Probe(), False, "x budget", quiet, readings=[(key, 55.0, 50.0)])
                for v in (20.0, 22.0, 21.0, 23.0, 22.0):           # met readings are recorded too
                    helpers.check_budget(_Probe(), True, "x budget", quiet, readings=[(key, v, 50.0)])
                self.assertEqual(len(_timing._history()[key]), 6)
                # median 22, sd of (55, 20, 22, 21, 23, 22) about 13.4: limit about 89
                helpers.check_budget(_Probe(), False, "x budget", quiet, readings=[(key, 60.0, 50.0)])
                with self.assertRaises(AssertionError) as cm:
                    helpers.check_budget(_Probe(), False, "x budget", quiet, readings=[(key, 400.0, 50.0)])
                self.assertIn("outlier", str(cm.exception))
                # loaded: not shown, nothing recorded
                n = len(_timing._history()[key])
                with mock.patch.object(_timing, "STRICT", False):
                    with self.assertRaises(unittest.SkipTest):
                        helpers.check_budget(_Probe(), False, "x budget", [base(6.0, 90.0)],
                                             readings=[(key, 400.0, 50.0)])
                self.assertEqual(len(_timing._history()[key]), n)
        finally:
            import shutil
            shutil.rmtree(tmp, ignore_errors=True)

    def test_strict_turns_not_shown_into_a_failure(self):
        with mock.patch.object(_timing, "STRICT", True):
            with self.assertRaises(AssertionError) as cm:
                helpers.check_budget(_Probe(), False, "x budget", [base(30.0, 80.0)])
        self.assertIn("SEMLAB_E2E_STRICT", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
