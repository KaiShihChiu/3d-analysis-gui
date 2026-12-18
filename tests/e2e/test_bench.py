"""The latency bench runs and reports every scenario of acceptance.md G. The budgets are checked by the
bench's own lines; here a line over budget on a quiet machine (decision D-11) is judged by
tests/_timing.judge_reading (decision D-54): noted inside the median + 5 sd of the line's own quiet readings, a
failure only beyond. A run on a loaded machine is skipped with the reason: it proves nothing. G2/G3's budgets
keep their expectedFailure (not met as built) until main says how D-54 reads for them."""
import os
import re
import shutil
import subprocess
import tempfile
import unittest

from tests._timing import judge_reading
from tests.e2e import _support as S
from tools.bench import IDLE_P95_LOADED_MS, scenarios

# "FAIL G5   what: 123.4 ms (budget 100 ms) extra" (scenarios.within)
BENCH_LINE = re.compile(r"^FAIL\s+(G\d+)\s+(.*): ([\d.]+) ms \(budget ([\d.]+) ms\)")


def bench(*args, timeout=300):
    r = subprocess.run([S.PY, "-B", "-m", "tools.bench"] + list(args), cwd=S.ROOT, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, universal_newlines=True, timeout=timeout, **S.background_kwargs())
    return r, [l for l in r.stdout.splitlines() if l.strip()]


class BenchTest(unittest.TestCase):

    def test_bench_lists_g1_to_g7(self):
        self.assertEqual([s for s, _ in scenarios.SCENARIOS], ["G1", "G2", "G3", "G4", "G5", "G6", "G7"])

    def test_stub_line_says_not_measured(self):
        line = str(scenarios.stub("G9", "x", "semlab.nothing"))
        self.assertTrue(line.startswith("--   G9"), line)
        self.assertIn("not measured yet: needs semlab.nothing", line)

    _G23 = {}

    def g2_g3(self):
        """The bench's G2 and G3 lines, run once per process (one App at the owner's scale, about 35 s)."""
        S.need("semlab.ui.app", "App")
        if "lines" not in self._G23:
            r, lines = bench("--only", "G2,G3", timeout=600)
            print("\n    " + "\n    ".join(lines), end="")
            self._G23["r"], self._G23["lines"] = r, lines
        return self._G23["r"], self._G23["lines"]

    def test_G2_G3_run_in_the_application_and_no_switch_cancels_a_job(self):
        """G2 and G3 are measured in the App (W4-acceptance): the three jobs run at once with no application
        error, and no job seen at the first switch is cancelled or restarted by a switch."""
        r, lines = self.g2_g3()
        info = [l for l in lines if l.split()[0] == "G2" and l.split()[1] == "work:"]
        self.assertEqual(len(info), 1, r.stdout)
        self.assertIn("app errors 0", info[0])
        for job in ("Building the modelling table", "Reading BIG_237780.csv", "Scanning g2_scan"):
            self.assertIn(job, info[0])
        self.assertTrue(any(re.match(r"^OK\s+G3\s+jobs cancelled by a switch: none; restarted: none", l)
                            for l in lines), r.stdout)

    @unittest.expectedFailure
    def test_G2_G3_budgets_with_three_jobs_and_30_switches(self):
        """NOT MET AS BUILT, for builder-ui (W4-acceptance): on a quiet machine (idle Tk p95 6.1 to 6.8 ms)
        the Tk lateness outside the switches read p99 63 to 77 ms and max 129 to 136 ms (budgets 50 and
        100), and 3 to 4 of 30 switch paints were over 50 ms (worst 66 to 68 ms, Alignment; Images 51 to
        52, Features 53). The marker comes off when every G2 and G3 line of the bench is OK."""
        r, lines = self.g2_g3()
        bad = [l for l in lines if re.match(r"^(FAIL|N/V)\s+G[23] ", l)]
        if any(l.startswith("N/V") for l in bad) and not any(l.startswith("FAIL") for l in bad):
            self.skipTest("G2/G3 over budget on a loaded machine: not shown")
        self.assertEqual(bad, [], r.stdout)

    def test_over_budget_is_a_failure(self):
        self.assertEqual(scenarios.within("G9", "x", 20.0, 10.0).status, "fail")
        self.assertEqual(scenarios.within("G9", "x", 5.0, 10.0).status, "ok")

    def test_fail_line_is_read_for_the_verdict(self):
        line = str(scenarios.within("G5", "search tem/x.csv: 600 cells", 123.4, 100.0, "  (median of 3)"))
        m = BENCH_LINE.match(line)
        self.assertIsNotNone(m, line)
        self.assertEqual(m.groups(), ("G5", "search tem/x.csv: 600 cells", "123.4", "100"))

    def test_loaded_baseline_makes_a_miss_not_valid(self):
        quiet = {"p95_ms": 6.0, "max_ms": 9.0, "n": 50.0}
        loaded = {"p95_ms": IDLE_P95_LOADED_MS + 5.0, "max_ms": 60.0, "n": 40.0}
        lines = [scenarios.within("G9", "a", 20.0, 10.0), scenarios.within("G9", "b", 5.0, 10.0)]
        self.assertEqual([l.status for l in scenarios.judge(lines, [quiet, None])], ["fail", "ok"])
        judged = scenarios.judge(lines, [quiet, loaded])
        self.assertEqual([l.status for l in judged], ["invalid", "ok"])
        self.assertIn("not valid", str(judged[0]))

    def test_idle_baseline(self):
        S.need("semlab.runtime", "StallMonitor")
        rep = scenarios.idle_baseline(0.3)
        print("\n  idle Tk baseline: p95 %.1f ms, max %.1f ms over %d ticks" % (rep["p95_ms"], rep["max_ms"],
                                                                             int(rep["n"])), end="")
        self.assertGreater(rep["n"], 5)

    def test_g5_g7_on_real(self):
        """G5 (alignment search per real TEM file, the 30,000-row table) and G7 (the widgets at the owner's
        scale) on `real`. Every line is printed; a line over budget fails unless the bench judged it
        not valid, in which case the test is skipped with the reason."""
        S.need("semlab.data", "search_alignment", "build_model_table")
        S.need("semlab.plot", "DieMap", "LineChart", "ScatterChart")
        png = tempfile.mkdtemp(prefix="semlab-bench-png-")
        try:
            before = S.quiet_baseline()
            r, lines = bench("--only", "G5,G7", "--png-dir", png)
            baselines = [before, S.quiet_baseline()]
            print("\n    " + "\n    ".join(lines), end="")
            g5 = [l for l in lines if re.match(r"^(OK|FAIL|N/V)\s+G5 ", l)]
            g7 = [l for l in lines if re.match(r"^(OK|FAIL|N/V)\s+G7 ", l)]
            self.assertEqual(len(g5), 12, r.stdout)          # 11 TEM files of real and the modelling table
            self.assertEqual(len(g7), 3, r.stdout)
            self.assertEqual(sorted(os.listdir(png)),
                             ["g7_across_50x600.png", "g7_diemap_600.png", "g7_parity_30k.png"])
            invalid = [l for l in lines if l.startswith("N/V")]
            failed = [l for l in lines if l.startswith("FAIL")]
            # D-54: a line over budget on a quiet machine is judged by tests/_timing.judge_reading: noted inside
            # the median + 5 sd of that line's own quiet readings, a failure only beyond (an outlier)
            loaded_after = []
            for l in failed:
                m = BENCH_LINE.match(l)
                self.assertIsNotNone(m, "a FAIL line the test cannot read: %s" % l)
                scen, what, value, budget = m.group(1), m.group(2), float(m.group(3)), float(m.group(4))
                verdict = judge_reading(self, "bench.%s.%s" % (scen, what), value, budget, l, baselines)
                if verdict == "not shown":
                    loaded_after.append(l)
            if invalid or loaded_after:
                self.skipTest("%d bench line(s) over budget while the machine was loaded; not valid, proves "
                              "nothing: %s" % (len(invalid) + len(loaded_after), (invalid + loaded_after)[0]))
            if not failed:
                self.assertEqual(r.returncode, 0, r.stdout)
        finally:
            shutil.rmtree(png, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
