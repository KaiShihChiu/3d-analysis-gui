# tkkit-example: file
"""The window answers while it works: the lateness of the Tk thread, measured.

Budgets (each a number of this file, never loosened to pass):

    the Tk thread while the large preset loads, a fit runs and the tabs are switched
                                                    p99 under 50 ms, never over 100 ms
    a tab switch                                    under 50 ms
    the first show of a tab (mapped then)           under 150 ms (measured 41-97 ms; FirstShowTest)
    Run pressed until the form shows it             under 50 ms
    a page of a table of 100,000 rows               under 16 ms
    the scatter of 200,000 points drawn             under 150 ms

Every window is the user's display size at 125 %, the most pixels the application paints. Every
verdict goes through `tkkit.testing.timing` under a key that never changes and is the last
statement of its test: a miss on a loaded machine is "not shown" (the test skips and says so),
never a pass. Loaded is judged before, after and during: a `timing.LoadSampler` reads what other
programs take of the CPU while the measurement runs. The correctness of what was measured is
asserted before the verdict.
"""
import time

from tests.data import fixtures
from tests.ui import support
from tkkit.testing import harness, timing

SIZE, DPI = support.SIZES[-1], support.DPIS[-1]
TABS = ["data", "explore", "fit", "batch"]
TABLE_ROWS = 100000
SCATTER_POINTS = 200000

STALL_P99_MS, STALL_MAX_MS = 50.0, 100.0
SWITCH_S = 0.050
FIRST_SHOW_S = 0.150        # the first show of a tab, mapped and laid out then: measured 41-97 ms (FirstShowTest)
PRESS_S = 0.050
PAGE_S = 0.016
SCATTER_S = 0.150


def median(samples):
    ordered = sorted(samples)
    n = len(ordered)
    return ordered[n // 2] if n % 2 else 0.5 * (ordered[n // 2 - 1] + ordered[n // 2])


class LatencyCase(support.AppCase):

    def open_hostile(self, rows=TABLE_ROWS):
        """The application with the longest names and `rows` rows, every tab built and drawn."""
        shell = self.open_app(SIZE, DPI)
        shell.tab("data").test_action("hostile", rows=rows)
        self.settle(shell, 120)
        for name in TABS + ["data"]:
            shell.select(name)
            self.settle(shell, 120)
        return shell

    def painted(self, shell, fn):
        """Seconds from the call of `fn` until what it changed is laid out and painted."""
        t0 = time.perf_counter()
        fn()
        shell.root.update_idletasks()
        return time.perf_counter() - t0

    def load(self):
        """The load of other programs from here until `.stop()`, which gives the third baseline:
        the machine is shared, and quiet before and after says nothing of the seconds between."""
        sampler = timing.LoadSampler().start()
        self.addCleanup(sampler.stop)       # a test that fails before its verdict ends the thread too
        return sampler


class StallTest(LatencyCase):

    def test_the_tk_thread_while_the_large_preset_loads_a_fit_runs_and_tabs_are_switched(self):
        if harness.quick():
            self.skipTest("left out by --quick: the large preset takes a quarter of a minute to make")
        folder, truth = fixtures.dataset("large"), fixtures.truth("large")
        shell = self.open_app(SIZE, DPI)
        root, session = shell.root, shell.session
        for name in TABS:
            shell.select(name)
            self.settle(shell)
        before = harness.idle_lateness(root)
        load = self.load()
        shell.monitor.start()
        session.load(folder)
        switches = 0
        end = time.monotonic() + 180.0
        while session.state == "loading" and time.monotonic() < end:
            shell.select(TABS[switches % len(TABS)])
            switches += 1
            harness.pump(root, 150)
        loading_switches = switches
        self.settle(shell, 120)
        shell.select("fit")
        shell.set_context("group", "group_01")
        self.settle(shell, 120)
        tab = shell.tab("fit")
        tab.test_action("run")
        while tab.test_state()["run"] == "running" and time.monotonic() < end:
            shell.select(TABS[switches % len(TABS)])
            switches += 1
            harness.pump(root, 100)
        shell.select("fit")
        self.settle(shell, 120)
        report = shell.monitor.stop()
        during = load.stop()
        after = harness.idle_lateness(root)
        state = session.test_state()
        self.assertEqual(state["state"], "loaded")
        self.assertGreaterEqual(state["rows"], truth["totals"]["rows"])
        self.assertGreater(loading_switches, 2, "the load ended before a tab was switched")
        fit = tab.test_state()
        self.assertEqual(fit["run"], "done")
        self.assertEqual(sorted(fit["informative"]), sorted(truth["relation"]["informative"]))
        self.assertGreater(report["n"], 200)
        ok = report["p99"] < STALL_P99_MS and report["max"] < STALL_MAX_MS
        timing.check_readings(
            self, ok, "Tk thread while %s rows load, a fit runs and %d tab switches are made: p99 %.1f ms, "
            "max %.1f ms over %d ticks" % ("{:,}".format(state["rows"]), switches, report["p99"], report["max"],
                                           report["n"]), [before, after, during],
            readings=[("ui.stall_large.p99_ms", report["p99"], STALL_P99_MS),
                      ("ui.stall_large.max_ms", report["max"], STALL_MAX_MS)])


class SwitchTest(LatencyCase):

    def test_a_tab_switch(self):
        shell = self.open_hostile()
        before = harness.idle_lateness(shell.root)
        load = self.load()
        samples = dict((name, []) for name in TABS)
        for _ in range(5):
            for name in ("explore", "fit", "batch", "data"):
                samples[name].append(self.painted(shell, lambda: shell.select(name)))
                self.assertEqual(shell.current, name)
                harness.pump(shell.root, 30)
        during = load.stop()
        after = harness.idle_lateness(shell.root)
        medians = dict((name, median(values)) for name, values in samples.items())
        print("\n  tab switch, median of 5 (ms): %s; worst single %.1f" % (
            ", ".join("%s %.1f" % (n, medians[n] * 1e3) for n in TABS),
            max(max(v) for v in samples.values()) * 1e3), end="")
        self.assertEqual(self.state(shell, "data")["rows"], TABLE_ROWS)
        timing.check_budget(self, max(medians.values()), SWITCH_S,
                            "the slowest tab to switch to, %s rows loaded" % "{:,}".format(TABLE_ROWS),
                            [before, after, during], key="ui.tab_switch")

    def test_a_switch_to_a_tab_that_has_to_draw_again(self):
        shell = self.open_hostile()
        groups = shell.session.store.groups()
        before = harness.idle_lateness(shell.root)
        load = self.load()
        samples = dict((name, []) for name in TABS)
        for i in range(12):                             # three switches to each tab
            name = ("explore", "fit", "batch", "data")[i % 4]
            group = groups[(i + i // 4) % len(groups)]
            shell.set_context("group", group)           # every hidden tab has to draw again
            harness.pump(shell.root, 30)
            samples[name].append(self.painted(shell, lambda: shell.select(name)))
            self.settle(shell, 120)
            self.assertEqual(self.state(shell, name)["scope"], group)
        during = load.stop()
        after = harness.idle_lateness(shell.root)
        medians = dict((name, median(values)) for name, values in samples.items())
        print("\n  switch to a tab that draws again, 3 each (ms): %s" % "; ".join(
            "%s %s" % (n, ", ".join("%.1f" % (s * 1e3) for s in samples[n])) for n in TABS), end="")
        timing.check_budget(self, max(medians.values()), SWITCH_S,
                            "the slowest tab to switch to when it has to draw again (median of 3)",
                            [before, after, during], key="ui.tab_switch_redraw")


class FirstShowTest(LatencyCase):
    """The first time a tab is shown it is mapped and laid out for the first time, as well as drawn
    (a hidden tab is built in idle time but not mapped: rule 6, hidden tabs cost nothing). That is
    more than a later switch, whatever the rows: measured on a quiet machine at 2048 x 1152, 125 %,
    Tk 8.6 on Python 3.8, with 100,000 rows and with 2,000 the same, explore 57-68 ms, fit 83-97 ms,
    batch 41-49 ms (the Data tab, shown at the start, 6-10 ms; every later visit 6-11 ms). So the 50 ms
    of the switch tests above holds for every switch but the first to a tab; this test holds the first
    to its own budget, FIRST_SHOW_S, and prints the numbers. A product with a tab that costs more
    than this on its first show gives that tab a lighter first draw; it does not raise this number."""

    def test_the_first_show_of_a_tab_that_was_never_shown(self):
        shell = self.open_app(SIZE, DPI)
        shell.tab("data").test_action("hostile", rows=TABLE_ROWS)
        self.settle(shell, 120)
        self.assertEqual(self.state(shell, "data")["rows"], TABLE_ROWS)
        before = harness.idle_lateness(shell.root)
        load = self.load()
        first = {}
        for name in ("explore", "fit", "batch"):
            first[name] = self.painted(shell, lambda: shell.select(name))
            self.assertEqual(shell.current, name)
            self.settle(shell, 120)
        during = load.stop()
        after = harness.idle_lateness(shell.root)
        print("\n  first show of a tab, %s rows loaded (ms): %s" % (
            "{:,}".format(TABLE_ROWS), ", ".join("%s %.1f" % (n, first[n] * 1e3) for n in first)), end="")
        timing.check_budget(self, max(first.values()), FIRST_SHOW_S,
                            "the slowest first show of a tab, %s rows loaded" % "{:,}".format(TABLE_ROWS),
                            [before, after, during], key="ui.tab_first_show")


class PressTest(LatencyCase):

    def test_run_pressed_until_the_form_shows_it(self):
        shell = self.open_hostile()
        shell.select("fit")
        self.settle(shell)
        tab = shell.tab("fit")
        before = harness.idle_lateness(shell.root)
        load = self.load()
        samples = []
        for _ in range(5):
            samples.append(self.painted(shell, lambda: tab.test_action("run", hold=True)))
            state = tab.test_state()
            self.assertEqual((state["run"], state["run_enabled"], state["cancel_enabled"]),
                             ("running", False, True))
            self.assertTrue(state["progress"], "no word of the run under the buttons")
            tab.test_action("cancel")
            self.settle(shell, 60)
            self.assertEqual(tab.test_state()["run"], "cancelled")
        during = load.stop()
        after = harness.idle_lateness(shell.root)
        print("\n  Run pressed (ms): %s" % ", ".join("%.1f" % (s * 1e3) for s in samples), end="")
        timing.check_budget(self, median(samples), PRESS_S, "Run pressed until the form shows the run",
                            [before, after, during], key="ui.run_press")


class TableTest(LatencyCase):

    def test_a_page_of_a_table_of_100000_rows(self):
        shell = self.open_hostile()
        table = shell.tab("data").panel.table
        shown, total = table.counts()
        self.assertEqual((shown, total), (TABLE_ROWS, TABLE_ROWS))
        before = harness.idle_lateness(shell.root)
        load = self.load()
        samples, painted, tops = [], [], []
        for i in range(9):
            table.scroll_rows(2260)                     # far enough that no row painted stays
            t0 = time.perf_counter()
            table.repaint()                             # every visible cell is given its new text
            samples.append(time.perf_counter() - t0)
            shell.root.update_idletasks()               # ... and Tk paints them
            painted.append(time.perf_counter() - t0)
            tops.append(table.top)
            harness.pump(shell.root, 20)
        during = load.stop()
        after = harness.idle_lateness(shell.root)
        self.assertEqual(len(set(tops)), len(tops), "the table did not scroll")
        self.assertEqual(len(table.columns), 34)
        print("\n  a page of %d columns: repaint (ms) %s; with Tk's painting (ms) %s, median %.1f" % (
            len(table.columns), ", ".join("%.1f" % (s * 1e3) for s in samples),
            ", ".join("%.1f" % (s * 1e3) for s in painted), median(painted) * 1e3), end="")
        timing.check_budget(self, median(samples), PAGE_S, "the repaint of a page of the table of %s rows, "
                            "34 columns" % "{:,}".format(TABLE_ROWS), [before, after, during],
                            key="ui.table_repaint_100k")


class ScatterTest(LatencyCase):

    def test_the_scatter_of_the_largest_data(self):
        if harness.quick():
            self.skipTest("left out by --quick: the large preset takes a quarter of a minute to make")
        shell = self.open_app(SIZE, DPI, data=fixtures.dataset("large"))
        self.settle(shell, 180)
        shell.select("explore")
        self.settle(shell, 180)
        tab = shell.tab("explore")
        state = tab.test_state()
        self.assertEqual((state["scatter"], state["drawn"]), ("loaded", SCATTER_POINTS))
        self.assertGreater(state["pairs"], SCATTER_POINTS)
        before = harness.idle_lateness(shell.root)
        load = self.load()
        samples = []
        for _ in range(5):
            harness.pump(shell.root, 60)
            t0 = time.perf_counter()
            drawn = tab.test_action("redraw")
            samples.append(time.perf_counter() - t0)
            self.assertEqual(drawn, SCATTER_POINTS)
        during = load.stop()
        after = harness.idle_lateness(shell.root)
        chart = tab.scatter.chart.test_state()
        self.assertGreaterEqual(chart["mark_draws"], 5)
        self.assertTrue(tab.scatter.chart.rastered and tab.scatter.chart.layout().shaded,
                        "what was timed is the kit's picture of many points: one image, shaded by density")
        self.assertGreater(tab.scatter.chart.mixed_series, 1, "... its groups drawn in one mixed order")
        print("\n  scatter of %s points (ms): %s" % ("{:,}".format(SCATTER_POINTS),
                                                    ", ".join("%.1f" % (s * 1e3) for s in samples)), end="")
        timing.check_budget(self, median(samples), SCATTER_S, "the scatter of %s points handed over and drawn"
                            % "{:,}".format(SCATTER_POINTS), [before, after, during], key="ui.scatter_200k")
