"""The latency bench runs and reports every scenario of acceptance.md G. The budgets are checked by the
bench's own lines; here a line over budget fails the test only when the idle baseline taken around it
was quiet (decision D-11). A run on a loaded machine is skipped with the reason: it proves nothing."""
import os
import re
import shutil
import subprocess
import tempfile
import unittest

from tests.e2e import _support as S
from tools.bench import IDLE_P95_LOADED_MS, scenarios


def bench(*args, timeout=300):
    r = subprocess.run([S.PY, "-B", "-m", "tools.bench"] + list(args), cwd=S.ROOT, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, universal_newlines=True, timeout=timeout, **S.background_kwargs())
    return r, [l for l in r.stdout.splitlines() if l.strip()]


class BenchTest(unittest.TestCase):

    def test_bench_lists_g1_to_g7(self):
        self.assertEqual([s for s, _ in scenarios.SCENARIOS], ["G1", "G2", "G3", "G4", "G5", "G6", "G7"])

    def test_bench_stub_lines_and_exit_code(self):
        r, lines = bench("--only", "G2,G3", timeout=120)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertTrue(any(l.split()[1] == "G2" and "not measured yet: needs semlab.ui" in l for l in lines),
                        r.stdout)
        self.assertTrue(any(l.split()[0] == "G2" and "baseline before" in l for l in lines), r.stdout)
        self.assertTrue(lines[-1].startswith("bench: 0 ok, 0 over budget, 2 not measured yet, 0 not valid"),
                        r.stdout)

    def test_over_budget_is_a_failure(self):
        self.assertEqual(scenarios.within("G9", "x", 20.0, 10.0).status, "fail")
        self.assertEqual(scenarios.within("G9", "x", 5.0, 10.0).status, "ok")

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
            r, lines = bench("--only", "G5,G7", "--png-dir", png)
            print("\n    " + "\n    ".join(lines), end="")
            g5 = [l for l in lines if re.match(r"^(OK|FAIL|N/V)\s+G5 ", l)]
            g7 = [l for l in lines if re.match(r"^(OK|FAIL|N/V)\s+G7 ", l)]
            self.assertEqual(len(g5), 12, r.stdout)          # 11 TEM files of real and the modelling table
            self.assertEqual(len(g7), 3, r.stdout)
            self.assertEqual(sorted(os.listdir(png)),
                             ["g7_across_50x600.png", "g7_diemap_600.png", "g7_parity_30k.png"])
            invalid = [l for l in lines if l.startswith("N/V")]
            failed = [l for l in lines if l.startswith("FAIL")]
            if failed:
                self.fail("over budget on a quiet machine:\n" + "\n".join(failed))
            if invalid:
                self.skipTest("%d bench line(s) over budget while the machine was loaded; not valid, proves "
                              "nothing: %s" % (len(invalid), invalid[0]))
            self.assertEqual(r.returncode, 0, r.stdout)
        finally:
            shutil.rmtree(png, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
