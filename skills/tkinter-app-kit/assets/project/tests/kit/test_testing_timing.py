"""tkkit.testing.timing: one rule judges every measured number. Within the budget is met; a miss on
a loaded machine is not shown (a skip); a miss on a quiet machine inside the median + 5 sd of its
own history is noted and recorded; beyond it the test fails and the reading is not recorded. A
number that does not exist is not measured, never met. The history file is the only state.

No window is made. Every test uses its own history and log file.
"""
import contextlib
import io
import json
import os
import shutil
import tempfile
import time
import unittest
from unittest import mock

from tkkit.testing import timing

QUIET = [{"cpu_pct": 3.0, "late_p95_ms": 2.0}, {"cpu_pct": 4.0, "late_p95_ms": 2.5}]
LOADED = [{"cpu_pct": 3.0, "late_p95_ms": 2.0}, {"cpu_pct": 96.0, "late_p95_ms": 2.0}]


class Case(unittest.TestCase):
    """Something with an id() and fail() for the judge: a real TestCase that is not run."""

    def runTest(self):
        pass


class TimingTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="tkkit-timing-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.history = os.path.join(self.tmp, "history.json")
        self.log = os.path.join(self.tmp, "budget.log")
        patch = mock.patch.dict(os.environ, {"TKKIT_BUDGET_HISTORY": self.history,
                                             "TKKIT_BUDGET_LOG": self.log})
        patch.start()
        self.addCleanup(patch.stop)
        strict = mock.patch.object(timing, "STRICT", False)
        strict.start()
        self.addCleanup(strict.stop)
        self.case = Case()
        self.out = io.StringIO()

    def judge(self, key, value, budget, baselines=QUIET):
        with contextlib.redirect_stdout(self.out):
            return timing.judge_reading(self.case, key, value, budget, "%s = %s" % (key, value), baselines)

    def seed(self, key, values):
        with open(self.history, "w", encoding="utf-8") as fh:
            json.dump({key: list(values)}, fh)

    def verdicts(self):
        with open(self.log, encoding="utf-8") as fh:
            return [timing.parse_budget_line(ln)["verdict"] for ln in fh if ln.strip()]


class JudgeTest(TimingTest):
    def test_within_the_budget_is_met_and_recorded_when_quiet(self):
        self.assertEqual(self.judge("k", 0.8, 1.0), "met")
        self.assertEqual(timing.history()["k"], [0.8])
        self.assertEqual(self.verdicts(), ["met"])

    def test_met_on_a_loaded_machine_is_met_but_not_recorded(self):
        self.assertEqual(self.judge("k", 0.8, 1.0, LOADED), "met")
        self.assertEqual(timing.history(), {})

    def test_a_miss_on_a_loaded_machine_is_not_shown_and_not_recorded(self):
        self.seed("k", [1.0] * 8)
        self.assertEqual(self.judge("k", 50.0, 1.0, LOADED), "not shown")
        self.assertEqual(timing.history()["k"], [1.0] * 8)
        self.assertEqual(self.verdicts(), ["not shown"])

    def test_a_miss_with_a_short_history_is_noted_and_recorded(self):
        self.seed("k", [0.9, 1.0, 1.1])
        self.assertEqual(self.judge("k", 9.0, 1.0), "noted")
        self.assertEqual(timing.history()["k"], [0.9, 1.0, 1.1, 9.0])
        self.assertIn("noted, not failed", self.out.getvalue())
        self.assertIn("3 quiet readings so far, 5 needed", self.out.getvalue())

    def test_a_miss_inside_median_plus_five_sd_is_noted(self):
        past = [1.00, 1.05, 0.95, 1.10, 0.90, 1.02, 0.98]
        self.seed("k", past)
        limit = timing.outlier_limit(past)
        self.assertGreater(limit, 1.2)
        self.assertEqual(self.judge("k", limit - 0.01, 0.5), "noted")
        self.assertEqual(len(timing.history()["k"]), len(past) + 1)

    def test_a_miss_beyond_it_fails_and_is_not_recorded(self):
        past = [1.00, 1.05, 0.95, 1.10, 0.90, 1.02, 0.98]
        self.seed("k", past)
        with self.assertRaises(AssertionError) as caught:
            self.judge("k", timing.outlier_limit(past) + 0.5, 0.5)
        self.assertIn("outlier", str(caught.exception))
        self.assertEqual(timing.history()["k"], past, "a regression must keep failing")
        self.assertEqual(self.verdicts(), ["outlier"])
        with self.assertRaises(AssertionError):
            self.judge("k", timing.outlier_limit(past) + 0.5, 0.5)

    def test_readings_that_agree_to_the_digit_still_leave_room(self):
        self.assertAlmostEqual(timing.outlier_limit([2.0] * 6), 2.0 + 5 * 0.05 * 2.0)
        self.assertIsNone(timing.outlier_limit([2.0] * 4))

    def test_the_history_keeps_the_last_thirty(self):
        for i in range(timing.HISTORY_KEEP + 5):
            self.judge("k", 0.1 + i * 0.001, 1.0)
        kept = timing.history()["k"]
        self.assertEqual(len(kept), timing.HISTORY_KEEP)
        self.assertAlmostEqual(kept[-1], 0.1 + (timing.HISTORY_KEEP + 4) * 0.001)

    def test_an_unreadable_history_is_empty_and_never_an_error(self):
        with open(self.history, "w") as fh:
            fh.write("{ not json")
        self.assertEqual(timing.history(), {})
        self.assertEqual(self.judge("k", 0.5, 1.0), "met")


class LoadTest(unittest.TestCase):
    def test_what_counts_as_a_loaded_machine(self):
        self.assertFalse(timing.is_loaded({"cpu_pct": 5.0, "late_p95_ms": 15.0}))
        self.assertTrue(timing.is_loaded({"cpu_pct": timing.CPU_LOADED_PCT + 1, "late_p95_ms": 1.0}))
        self.assertTrue(timing.is_loaded({"cpu_pct": 5.0, "late_p95_ms": 33.0}))
        self.assertTrue(timing.is_loaded({"cpu_pct": 5.0, "late_p95_ms": 1.0, "tk_p95_ms": 16.0}))
        self.assertFalse(timing.is_loaded({"cpu_pct": 5.0, "late_p95_ms": 1.0, "tk_p95_ms": 9.0}))
        self.assertTrue(timing.is_loaded({"cpu_pct": float("nan"), "late_p95_ms": 1.0}),
                        "a CPU figure that could not be read never fails a budget")

    def test_the_quiet_line_follows_the_number_of_cpus(self):
        self.assertEqual(timing._cpu_loaded_pct(4), 30.0)
        self.assertEqual(timing._cpu_loaded_pct(8), 30.0)
        self.assertAlmostEqual(timing._cpu_loaded_pct(16), 20.5)
        self.assertAlmostEqual(timing._cpu_loaded_pct(64), 11.125)

    def test_a_baseline_is_measured_without_a_window(self):
        base = timing.quiet_baseline(0.1)
        self.assertIn("cpu_pct", base)
        self.assertGreaterEqual(base["late_p95_ms"], -1.0)
        text = timing.baseline_text([base, base])
        self.assertIn("baseline CPU", text)
        self.assertIn("sleep lateness p95", text)
        self.assertIn("idle Tk loop", timing.baseline_text([{"cpu_pct": 1.0, "tk_p95_ms": 7.0}]))


def machine(readings):
    """A machine of 16 CPUs read every quarter second: `readings` is [(busy % of the whole machine,
    of which this process and its children %), ...]; returns the `read` a LoadSampler asks."""
    state = {"idle": 0.0, "total": 0.0, "own": 0.0}
    left = list(readings)

    def read():
        out = (state["idle"], state["total"], state["own"])
        busy, own = left.pop(0) if left else (0.0, 0.0)
        state["total"] += 400.0
        state["idle"] += 400.0 * (1.0 - busy / 100.0)
        state["own"] += 400.0 * own / 100.0
        return out
    return read


class LoadDuringTest(TimingTest):
    """Other programs load a shared machine in bursts of a few seconds: quiet before a measurement
    and quiet after it says nothing about the seconds between."""

    def sampled(self, readings):
        sampler = timing.LoadSampler(read=machine(readings), thread=False)
        sampler.start()
        for _ in readings:
            sampler.sample()
        return sampler.stop()

    def test_a_burst_between_two_quiet_baselines_is_load(self):
        during = self.sampled([(4, 2), (5, 2), (92, 6), (94, 6), (90, 6), (6, 2), (4, 2)])
        self.assertTrue(during["during"])
        self.assertEqual(during["samples"], 7)
        self.assertAlmostEqual(during["cpu_pct"], 87.0, delta=0.01)        # (92 - 6 + 94 - 6) / 2
        self.assertAlmostEqual(during["cpu_mean_pct"], (2 + 3 + 86 + 88 + 84 + 4 + 2) / 7.0, delta=0.01)
        self.assertFalse(any(timing.is_loaded(b) for b in QUIET))
        self.assertTrue(timing.is_loaded(during))
        self.assertEqual(self.judge("k", 9.0, 1.0, QUIET + [during]), "not shown")
        self.assertEqual(timing.history(), {}, "a reading under load is not recorded")
        self.assertEqual(self.judge("k", 0.5, 1.0, QUIET + [during]), "met")
        self.assertEqual(timing.history(), {})

    def test_the_measurement_s_own_work_is_not_load(self):
        # this process and the four workers it started hold five of 16 CPUs: 31 % of the machine
        during = self.sampled([(33, 31), (34, 31), (33, 30), (35, 31)])
        self.assertLess(during["cpu_pct"], 5.0)
        self.assertAlmostEqual(during["own_pct"], 30.75, delta=0.01)
        self.assertFalse(timing.is_loaded(during))
        self.assertEqual(self.judge("k", 9.0, 1.0, QUIET + [during]), "noted")

    def test_one_late_sample_is_not_a_burst(self):
        during = self.sampled([(3, 1), (70, 1), (3, 1), (3, 1)])
        self.assertAlmostEqual(during["cpu_pct"], 35.5, delta=0.01, msg="the worst half second, not the worst sample")
        one = self.sampled([(15, 1)])
        self.assertAlmostEqual(one["cpu_pct"], 14.0, delta=0.01, msg="one sample is all there is to judge")

    def test_a_measurement_too_short_to_sample_says_so_and_is_not_load(self):
        during = self.sampled([])
        self.assertEqual((during["samples"], during["during"]), (0, True))
        self.assertFalse(timing.is_loaded(during))
        self.assertIn("no sample", timing.baseline_text(QUIET + [during]))

    def test_the_line_says_the_load_during_beside_the_baselines(self):
        during = self.sampled([(4, 2), (93, 6), (95, 6), (4, 2)])
        text = timing.baseline_text(QUIET + [during])
        self.assertIn("baseline CPU 3/4 %% (quiet under %.1f)" % timing.CPU_LOADED_PCT, text)
        self.assertIn("sleep lateness p95 2.0/2.5 ms", text)
        self.assertIn("other programs during the measurement up to 88 % of the CPU (mean 45 %, 4 sample(s) in ", text)
        with contextlib.redirect_stdout(self.out):
            with self.assertRaises(unittest.SkipTest) as caught:
                # tkkit: allow budget-last - the call under test: its skip is caught right here
                timing.check_budget(self.case, 0.4, 0.1, "the draw", QUIET + [during], key="k")
        self.assertIn("up to 88 %", str(caught.exception))
        self.assertEqual(self.verdicts(), ["not shown"])

    def test_a_real_sampler_reads_this_machine_from_its_own_thread(self):
        with timing.LoadSampler(every_s=0.05) as load:
            end = time.perf_counter() + 0.4
            while time.perf_counter() < end:
                sum(range(2000))
        during = load.reading()
        self.assertTrue(during["during"])
        self.assertIs(load.reading(), during, "stopped once: the same reading every time it is asked")
        if during["samples"]:               # where the machine's CPU time can be read (Windows)
            self.assertGreaterEqual(during["samples"], 3)
            self.assertTrue(0.0 <= during["cpu_pct"] <= 100.0, during)
            self.assertGreater(during["own_pct"], 0.0, "this loop is the measurement's own work")
        self.assertFalse(load.thread.is_alive())


class CheckBudgetTest(TimingTest):
    def check(self, seconds, budget, baselines=QUIET, key="k"):
        with contextlib.redirect_stdout(self.out):
            timing.check_budget(self.case, seconds, budget, "the table of 30,000 rows", baselines, key=key)

    def test_met_prints_the_measurement_and_logs_it(self):
        self.check(0.4, 1.0)
        self.assertIn("the table of 30,000 rows: 400 ms (budget 1.00 s)", self.out.getvalue())
        with open(self.log, encoding="utf-8") as fh:
            line = timing.parse_budget_line(fh.read().strip())
        self.assertEqual(line["verdict"], "met")
        self.assertIn("Case", line["test"])
        self.assertIn("400 ms (budget 1.00 s)", line["text"])

    def test_below_one_second_the_line_is_in_milliseconds(self):
        # a 13 ms reading against a 16 ms budget once read "0.01 s (budget 0.02 s)"
        self.check(0.0131, 0.016)
        self.assertIn("the table of 30,000 rows: 13.1 ms (budget 16.0 ms)", self.out.getvalue())
        self.assertNotIn("0.01 s", self.out.getvalue())
        self.assertEqual([timing.duration_text(s) for s in (0.00042, 0.0131, 0.25, 0.9996, 1.0, 2.104, 75.0)],
                         ["0.42 ms", "13.1 ms", "250 ms", "1000 ms", "1.00 s", "2.10 s", "75.00 s"])

    def test_a_miss_on_a_loaded_machine_skips_with_the_load_named(self):
        with self.assertRaises(unittest.SkipTest) as caught:
            self.check(5.0, 1.0, LOADED)
        self.assertIn("budget not shown", str(caught.exception))
        self.assertIn("96", str(caught.exception))

    def test_under_strict_nothing_may_skip(self):
        with mock.patch.object(timing, "STRICT", True):
            with self.assertRaises(AssertionError) as caught:
                self.check(5.0, 1.0, LOADED)
        self.assertIn("TKKIT_STRICT", str(caught.exception))

    def test_a_miss_on_a_quiet_machine_passes_as_noted_until_it_is_an_outlier(self):
        self.check(1.4, 1.0)                              # no history yet: noted
        self.assertEqual(self.verdicts(), ["noted"])
        self.seed("k", [1.0, 1.01, 0.99, 1.02, 0.98, 1.0])
        with self.assertRaises(AssertionError):
            self.check(4.0, 0.5)

    def test_the_key_defaults_to_the_test_and_the_text(self):
        self.check(0.2, 1.0, key=None)
        (key,) = timing.history().keys()
        self.assertIn("the table of 30,000 rows", key)
        self.assertIn("Case", key)


class CheckReadingsTest(TimingTest):
    def check(self, ok, baselines=QUIET, readings=None):
        with contextlib.redirect_stdout(self.out):
            timing.check_readings(self.case, ok, "stall while jobs run", baselines, readings=readings)

    def test_met_records_each_reading_and_prints(self):
        self.check(True, readings=[("ui.p99", 12.0, 50.0), ("ui.max", 40.0, 100.0)])
        self.assertEqual(timing.history(), {"ui.p99": [12.0], "ui.max": [40.0]})
        self.assertIn("[budget met] stall while jobs run", self.out.getvalue())
        self.assertEqual(self.verdicts(), ["met", "met"])

    def test_a_miss_on_a_loaded_machine_is_not_shown(self):
        with self.assertRaises(unittest.SkipTest):
            self.check(False, LOADED, readings=[("ui.p99", 80.0, 50.0)])
        self.assertEqual(timing.history(), {})
        self.assertEqual(self.verdicts(), ["not shown"])

    def test_a_quiet_miss_is_judged_reading_by_reading(self):
        self.check(False, readings=[("ui.p99", 80.0, 50.0), ("ui.max", 40.0, 100.0)])
        self.assertIn("[budget noted]", self.out.getvalue())
        self.assertEqual(sorted(self.verdicts()), ["met", "noted"])
        self.seed("ui.p99", [20.0, 21.0, 19.0, 20.5, 19.5, 20.0])
        with self.assertRaises(AssertionError):
            self.check(False, readings=[("ui.p99", 400.0, 50.0)])

    def test_a_quiet_miss_without_readings_fails(self):
        with self.assertRaises(AssertionError) as caught:
            self.check(False)
        self.assertIn("missed on a quiet machine", str(caught.exception))
        self.assertEqual(self.verdicts(), ["missed"])


class MeasureTest(TimingTest):
    def test_timed_gives_the_result_the_seconds_and_three_baselines(self):
        with mock.patch.object(timing, "quiet_baseline", return_value=QUIET[0]):
            out, seconds, baselines = timing.timed(lambda a, b=0: a + b, 2, b=3)
        self.assertEqual(out, 5)
        self.assertGreaterEqual(seconds, 0.0)
        self.assertEqual(len(baselines), 3, "before, after, and the load while the call ran")
        self.assertEqual([bool(b.get("during")) for b in baselines], [False, False, True])

    def test_median_of_measures_three_times_and_prints_every_sample(self):
        waits = iter([0.03, 0.001, 0.002])
        calls = []

        def work(x):
            calls.append(x)
            time.sleep(next(waits))        # the first call is the slow one: a cold cache
            return x * 2
        with mock.patch.object(timing, "quiet_baseline", return_value=QUIET[0]):
            with contextlib.redirect_stdout(self.out):
                out, median, baselines, samples = timing.median_of(work, 21)
        self.assertEqual((out, calls), (42, [21, 21, 21]))
        self.assertEqual(len(samples), 3)
        self.assertEqual(median, sorted(samples)[1])
        self.assertLess(median, samples[0], "one slow first sample does not decide the number")
        self.assertEqual([bool(b.get("during")) for b in baselines], [False, False, True])
        said = self.out.getvalue()
        self.assertIn("3 sample(s):", said)
        for s in samples:
            self.assertIn(timing.duration_text(s), said)
        self.assertIn("median " + timing.duration_text(median), said)
        self.assertNotIn(" s;", said, "samples of a few milliseconds are said in milliseconds")

    def test_median_of_takes_another_count(self):
        with mock.patch.object(timing, "quiet_baseline", return_value=QUIET[0]):
            with contextlib.redirect_stdout(self.out):
                _, _, _, samples = timing.median_of(lambda: None, repeat=5)
        self.assertEqual(len(samples), 5)

    def test_not_measured_is_a_skip_with_its_own_verdict_and_never_met(self):
        with contextlib.redirect_stdout(self.out):
            with self.assertRaises(unittest.SkipTest) as caught:
                # tkkit: allow budget-last - the call under test: its skip is caught right here
                timing.not_measured(self.case, "first paint of the map", "the tab is a stub")
        self.assertIn("not measured", str(caught.exception))
        self.assertEqual(self.verdicts(), ["not measured"])
        self.assertEqual(timing.history(), {})
        with mock.patch.object(timing, "STRICT", True):
            with contextlib.redirect_stdout(self.out):
                with self.assertRaises(AssertionError):
                    timing.not_measured(self.case, "first paint of the map", "the tab is a stub")

    def test_a_budget_line_parses_back(self):
        line = "BUDGET tests.ui.test_x.T.test_y [not shown] draw: 2.10 s (budget 1.00 s); baseline CPU 90 %"
        got = timing.parse_budget_line(line)
        self.assertEqual((got["test"], got["verdict"]), ("tests.ui.test_x.T.test_y", "not shown"))
        self.assertTrue(got["text"].startswith("draw: 2.10 s"))
        self.assertIsNone(timing.parse_budget_line("Ran 3 tests in 0.1s"))

    def test_a_real_measurement_through_the_judge(self):
        # generous on purpose: other suites run on this machine at the same time
        out, seconds, baselines = timing.timed(sorted, list(range(20000, 0, -1)))
        self.assertEqual(out[0], 1)
        with contextlib.redirect_stdout(self.out):
            timing.check_budget(self, seconds, 2.0, "sorting 20,000 numbers", baselines, key="test.sort_20k")


if __name__ == "__main__":
    unittest.main()
