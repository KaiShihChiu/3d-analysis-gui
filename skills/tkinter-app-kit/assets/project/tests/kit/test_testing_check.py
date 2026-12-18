"""checks/check.py and tkkit.testing.runner: the one command runs a project's tests, scans and walk
unseen, prints what a person must act on (the interpreter first, every FAIL and ERROR block whole,
every skip, every BUDGET line, the windows seen, callback exceptions, processes left), writes the
report and exits 0 only when all of it passed. The per-part commands run their own suites only and
pass with "no tests yet" where a folder does not exist.

Every run here is on a project made in a temporary folder; the children are watched by the check
itself.
"""
import contextlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from unittest import mock

from tkkit.testing import runner, timing, watch

WIN = sys.platform == "win32"
KIT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def load_check():
    spec = importlib.util.spec_from_file_location("tkkit_check_under_test", os.path.join(KIT, "checks", "check.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


check = load_check()

PASSING = """
    import unittest
    from tkkit.testing import timing

    class T(unittest.TestCase):
        def test_sum(self):
            self.assertEqual(1 + 1, 2)

        def test_not_here(self):
            self.skipTest("needs the sample data")

        def test_budget(self):
            timing.check_budget(self, 0.01, 5.0, "a fast thing", [{"cpu_pct": 1.0, "late_p95_ms": 1.0}], key="t.fast")

        def test_stub(self):
            timing.not_measured(self, "first paint of the map", "the tab is a stub")
    """

FAILING = """
    import unittest

    class T(unittest.TestCase):
        def test_a_first(self):
            self.assertEqual(3, 4, "the first failure, far above the end of the output")

        def test_b_error(self):
            raise RuntimeError("an error with its own traceback")

        def test_c_noise(self):
            print("\\n".join("line %d of a long output" % i for i in range(60)))
    """

CALLBACK = """
    import sys
    import unittest
    from tkkit.testing import harness

    class T(unittest.TestCase):
        def test_the_body_passes(self):
            root = harness.make_root((200, 100))
            try:
                root.after(1, lambda: {}["no such key"])
                harness.pump(root, 40)
            finally:
                harness.close(root)
    """


class ProjectCase(unittest.TestCase):
    def setUp(self):
        self.proj = tempfile.mkdtemp(prefix="tkkit-check-")
        self.addCleanup(shutil.rmtree, self.proj, True)
        self.write("checks/config.json", json.dumps({"prove_watcher": False, "test_seconds": 60}))
        env = mock.patch.dict(os.environ, {"PYTHONPATH": KIT,
                                           "TKKIT_BUDGET_HISTORY": os.path.join(self.proj, ".history.json")})
        env.start()
        self.addCleanup(env.stop)
        # these tests may themselves run inside a check: the checks they start are runs of their own
        for name in ("TKKIT_BUDGET_LOG", "TKKIT_STRICT", "TKKIT_QUICK", runner.CHECK_PID_ENV):
            os.environ.pop(name, None)

    def write(self, rel, text):
        path = os.path.join(self.proj, *rel.split("/"))
        if not os.path.isdir(os.path.dirname(path)):
            os.makedirs(os.path.dirname(path))
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(textwrap.dedent(text).lstrip("\n"))
        return path

    def add_test(self, rel, text):
        folder = os.path.dirname(rel)
        while folder:
            init = os.path.join(self.proj, *(folder.split("/") + ["__init__.py"]))
            if not os.path.isfile(init):
                self.write(folder + "/__init__.py", "")
            folder = os.path.dirname(folder)
        self.write(rel, text)

    def run_check(self, *args, **kw):
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            if kw.get("part"):
                code = check.part_main(kw["part"], ["--root", self.proj] + list(args))
            else:
                code = check.main(["--root", self.proj] + list(args))
        return code, said.getvalue()


class TestsPartTest(ProjectCase):
    def test_a_passing_suite_is_ok_and_leaves_its_numbers(self):
        self.add_test("tests/test_ok.py", PASSING)
        code, said = self.run_check("--only", "tests")
        lines = said.splitlines()
        self.assertEqual(code, 0, said)
        self.assertRegex(lines[0], r"^python: .+ \(Python %s, Tk \d+\.\d+" % sys.version.split()[0].replace(".", r"\."))
        self.assertIn("watcher: NOT PROVED (turned off in checks/config.json)", lines)
        self.assertIn("== tests ==", lines)
        self.assertIn("Ran 4 tests in", said)
        self.assertIn("SKIPPED tests.test_ok.T.test_not_here: 'needs the sample data'", lines)
        self.assertTrue(any(ln.startswith("SKIPPED tests.test_ok.T.test_stub: ") and "not measured" in ln for ln in lines))
        self.assertTrue(any(ln.startswith("BUDGET tests.test_ok.T.test_budget [met] a fast thing: 10.0 ms (budget 5.00 s)")
                            for ln in lines), said)
        self.assertTrue(any(ln.startswith("BUDGET tests.test_ok.T.test_stub [not measured] ") for ln in lines))
        self.assertRegex(said, r"\[background\] \d+ window poll\(s\), 0 violation\(s\); \d+\.\d s of 60 s allowed")
        self.assertIn("timing: 1 met, 0 noted, 0 outlier(s), 0 not shown, 1 not measured", lines)
        self.assertRegex(lines[-1], r"^OK \(tests, \d+\.\d s\): 4 test\(s\), 0 step\(s\), no window seen; "
                                    r"1 timing\(s\) not measured$")
        page = os.path.join(self.proj, "report", "index.html")
        self.assertIn("report: " + page, lines)
        with open(page, encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn('data-verdict="PASS"', text)
        self.assertIn("Python %s" % sys.version.split()[0], text)
        self.assertFalse(os.path.exists(os.path.join(self.proj, ".check.lock")), "the run's lock is given back")

    def test_failing_tests_print_every_block_whole_and_exit_1(self):
        self.add_test("tests/test_bad.py", FAILING)
        code, said = self.run_check("--only", "tests")
        lines = said.splitlines()
        self.assertEqual(code, 1, said)
        self.assertIn("NOT PASSED FAIL: test_a_first (tests.test_bad.T)", lines)
        self.assertIn("NOT PASSED ERROR: test_b_error (tests.test_bad.T)", lines)
        self.assertIn("AssertionError: 3 != 4 : the first failure, far above the end of the output", said)
        self.assertEqual(said.count("RuntimeError: an error with its own traceback"), 1, "each block once")
        self.assertIn("RuntimeError: an error with its own traceback", said)
        self.assertGreaterEqual(said.count("Traceback (most recent call last):"), 2)
        tail = lines[lines.index("== result =="):]
        self.assertRegex(tail[-2], r"^FAIL \(tests, \d+\.\d s\):$")
        self.assertEqual(tail[-1], "  - the tests under tests failed (2 not passed)")
        with open(os.path.join(self.proj, "report", "index.html"), encoding="utf-8") as fh:
            page = fh.read()
        self.assertIn('data-verdict="FAIL"', page)
        self.assertIn("an error with its own traceback", page)

    def test_an_exception_inside_a_tk_callback_fails_the_run_although_its_test_passed(self):
        self.add_test("tests/test_callback.py", CALLBACK)
        code, said = self.run_check("--only", "tests")
        self.assertEqual(code, 1, said)
        self.assertIn("Ran 1 test in", said)
        self.assertIn("\nOK\n", said, "unittest itself saw nothing wrong")
        self.assertRegex(said, r"CALLBACK \[callback\] an exception inside a Tk callback: KeyError: 'no such key' "
                               r"\(test_callback\.py:\d+ in <lambda>\)")
        self.assertIn("  - the tests under tests raised 1 exception(s) inside Tk callbacks", said)
        if WIN:
            self.assertRegex(said, r"\[background\] [1-9]\d* window poll\(s\), 0 violation\(s\)")

    def test_a_suite_that_does_not_end_is_ended_and_said(self):
        self.add_test("tests/test_slow.py", """
            import time
            import unittest

            class T(unittest.TestCase):
                def test_for_ever(self):
                    time.sleep(120)
            """)
        t0 = time.perf_counter()
        code, said = self.run_check("--only", "tests", "--timeout", "2")
        self.assertLess(time.perf_counter() - t0, 30)
        self.assertEqual(code, 1)
        self.assertIn("TIMED OUT after 2 s", said)
        self.assertIn("  - the tests under tests did not finish in 2 s", said)

    def test_nothing_to_run_says_so_and_passes(self):
        code, said = self.run_check()
        self.assertEqual(code, 0, said)
        self.assertIn("tests: no test file under tests (nothing to run)", said)
        self.assertIn("walk: no tools/walk/steps.py (nothing to walk)", said)
        self.assertIn("scanned 0 file(s)", said)
        self.assertRegex(said.splitlines()[-1], r"^OK \(tests, scans, walk, \d+\.\d s\): 0 test\(s\), 0 step\(s\), "
                                                r"no window watched$", "nothing ran, so nothing was watched")

    def test_a_suite_with_no_test_in_it_fails(self):
        self.add_test("tests/test_empty.py", "import unittest\n")
        code, said = self.run_check("--only", "tests")
        self.assertEqual(code, 1)
        self.assertIn("  - the tests under tests ran 0 tests", said)

    def test_another_python_than_the_configured_one_fails(self):
        self.add_test("tests/test_ok.py", "import unittest\nclass T(unittest.TestCase):\n    def test_x(self):\n        pass\n")
        self.write("checks/config.json", json.dumps({"prove_watcher": False, "python": "2.7"}))
        code, said = self.run_check("--only", "tests")
        self.assertEqual(code, 1)
        self.assertIn("  - the tests ran with Python %s; checks/config.json asks for 2.7" % sys.version.split()[0], said)
        self.write("checks/config.json", json.dumps({"prove_watcher": False,
                                                     "python": "%d.%d" % sys.version_info[:2]}))
        self.assertEqual(self.run_check("--only", "tests")[0], 0)

    @unittest.skipUnless(WIN, "the watcher works on Windows only")
    @unittest.skipIf(os.environ.get("TKKIT_CHECK_PID"), "inside a check: the outer run proved the watcher")
    def test_the_watcher_is_proved_before_its_count_is_believed(self):
        self.write("checks/config.json", "{}")
        code, said = self.run_check("--only", "layout")
        self.assertEqual(code, 0, said)
        self.assertRegex(said, r"watcher: OK, it reported the probe window on the screen and no other \(\d+ polls\)")
        with open(os.path.join(self.proj, "report", "index.html"), encoding="utf-8") as fh:
            self.assertIn("watcher proved", fh.read())


class ScansPartTest(ProjectCase):
    def test_findings_are_printed_and_fail_the_check(self):
        self.write("app/__init__.py", "")
        self.write("app/ui/__init__.py", "")
        self.write("app/ui/tab.py", """
            import tkinter as tk
            def on_rows(self, rows):
                self.notice.grid_remove()
            """)
        self.write("app/data/__init__.py", "")
        self.write("app/data/loader.py", "import tkinter\n")
        self.write("tools/make.py", "import json\n")
        code, said = self.run_check("--only", "scans")
        lines = said.splitlines()
        self.assertEqual(code, 1)
        self.assertEqual([ln.split(": ", 1)[0] + ": " + ln.split("] ")[0].split("[")[1] for ln in lines
                          if ln.startswith("SCAN ")],
                         ["SCAN app/data/loader.py:1: no-tk", "SCAN app/ui/tab.py:3: layout-insert"])
        self.assertRegex(said, r"scanned 6 file\(s\) with Python [\d.]+: 2 finding\(s\)")
        self.assertEqual(lines[-1], "  - 2 scan finding(s)")
        self.write("app/ui/tab.py", """
            import tkinter as tk
            def on_rows(self, rows):
                self.notice.grid_remove()  # tkkit: allow layout-insert - the panel is rebuilt as a whole
            """)
        self.write("app/data/loader.py", "import csv\n")
        code, said = self.run_check("--only", "scans")
        self.assertEqual(code, 0, said)
        self.assertIn("0 finding(s)", said)
        self.assertRegex(said.splitlines()[-1], r"^OK \(scans, \d+\.\d s\): 0 test\(s\), 0 step\(s\), no window watched$")


STEPS_FILE = """
    from tools.walk.demo_app import DemoApp
    TITLE = "The walk of a project"
    SIZES = [(800, 500)]
    DPIS = [96]

    def make_app(root):
        return DemoApp(root)

    STEPS = [{"tab": "Table", "state": "empty", "expect": {"table.rows": 0}},
             {"call": "load", "state": "loaded", "expect": {"table.rows": %d}}]
    """


class WalkPartTest(ProjectCase):
    def test_the_walk_runs_unseen_and_its_steps_reach_the_report(self):
        self.write("tools/walk/steps.py", STEPS_FILE % 4)
        code, said = self.run_check("--only", "walk")
        self.assertEqual(code, 0, said)
        self.assertIn("OK   800x500@96 01 Table/empty", said)
        self.assertIn("layout: 2 step(s), 0 widget(s) moved, 0 outside their parent, 0 text(s) cut, "
                      "0 chart rule violation(s)", said.splitlines())
        self.assertRegex(said.splitlines()[-1], r"^OK \(walk, \d+\.\d s\): 0 test\(s\), 2 step\(s\), no window seen$")
        with open(os.path.join(self.proj, "report", "index.html"), encoding="utf-8") as fh:
            page = fh.read()
        self.assertIn("The walk of a project", page)
        self.assertIn('id="w1-s02"', page)
        if WIN:
            self.assertRegex(said, r"\[background\] [1-9]\d* window poll\(s\), 0 violation\(s\)")
            runs = os.listdir(os.path.join(self.proj, "report", "captures"))
            self.assertEqual(len(runs), 1)
            self.assertEqual(len(os.listdir(os.path.join(self.proj, "report", "captures", runs[0]))), 2)
            self.assertIn('src="captures/%s/800x500-96-01-table-empty.png"' % runs[0], page)

    def test_the_layout_part_takes_no_picture_and_a_failed_step_fails_the_check(self):
        self.write("tools/walk/steps.py", STEPS_FILE % 9)
        code, said = self.run_check("--only", "layout")
        self.assertEqual(code, 1)
        self.assertIn("FAIL 800x500@96 02 Table/loaded: no capture", said)
        self.assertIn("expected table.rows = 9 before the capture, the app has 4", said)
        self.assertIn("  - the walk failed (see its lines above and the report)", said)
        self.assertFalse(os.path.exists(os.path.join(self.proj, "report", "captures")))


TEST_NAMED = """
    import unittest
    class T(unittest.TestCase):
        def test_it(self):
            print("ran %s")
    """


class PartsTest(ProjectCase):
    def setUp(self):
        ProjectCase.setUp(self)
        for rel in ("tests/data/test_loader.py", "tests/kit/test_plot_axes.py", "tests/kit/test_widgets_card.py",
                    "tests/kit/test_testing_probe.py", "tests/ui/test_charts.py", "tests/ui/test_tabs.py",
                    "tests/ui/deep/test_dialog.py"):
            self.add_test(rel, TEST_NAMED % rel)

    def ran(self, said):
        return sorted(ln[4:] for ln in said.splitlines() if ln.startswith("ran tests/"))

    def test_the_charts_part_runs_the_plot_tests_and_the_chart_tab_only(self):
        code, said = self.run_check(part="charts")
        self.assertEqual(code, 0, said)
        self.assertRegex(said.splitlines()[0], r"^python: ")
        self.assertRegex(said.splitlines()[-1], r"^OK \(charts, \d+\.\d s\): 2 test\(s\), 0 step\(s\), no window seen$")
        self.assertIn("Ran 1 test in", said)
        self.assertIn("report: " + os.path.join(self.proj, "report", "parts", "charts", "index.html"), said)

    def test_the_interface_part_leaves_out_plot_testing_and_the_chart_tab(self):
        self.add_test("tests/kit/test_plot_axes.py", "raise RuntimeError('not the interface part')\n")
        self.add_test("tests/ui/test_charts.py", "raise RuntimeError('not the interface part')\n")
        code, said = self.run_check(part="interface")
        self.assertEqual(code, 0, said)
        self.assertRegex(said.splitlines()[-1], r"^OK \(interface, \d+\.\d s\): 3 test\(s\)")
        for name in ("test_widgets_card", "test_tabs", "test_dialog"):
            self.assertIn(name, said)
        self.assertNotIn("not the interface part", said)

    def test_a_folder_that_does_not_exist_yet_passes_and_says_so(self):
        code, said = self.run_check(part="compute")
        self.assertEqual(code, 0, said)
        self.assertIn("no tests yet in tests/core", said.splitlines())
        self.assertRegex(said.splitlines()[-1], r"^OK \(compute, \d+\.\d s\): no tests yet$")

    def test_a_failing_part_exits_1_and_names_its_suite(self):
        self.add_test("tests/data/test_loader.py", "import unittest\nclass T(unittest.TestCase):\n"
                                                "    def test_x(self):\n        self.fail('the loader is wrong')\n")
        code, said = self.run_check(part="data")
        self.assertEqual(code, 1)
        self.assertIn("AssertionError: the loader is wrong", said)
        self.assertRegex(said, r"FAIL \(data, \d+\.\d s\):\n  - the tests of tests/data failed \(1 not passed\)")

    def test_the_test_part_runs_its_suites_the_scans_and_the_walk(self):
        self.write("tools/walk/steps.py", STEPS_FILE % 4)
        code, said = self.run_check("--quick", part="test")
        self.assertEqual(code, 0, said)
        for head in ("== test: tests ==", "== test: scans ==", "== test: walk =="):
            self.assertIn(head, said.splitlines())
        self.assertIn("no tests yet in tests/e2e", said.splitlines())
        self.assertRegex(said, r"scanned \d+ file\(s\) with Python [\d.]+: 0 finding\(s\)")
        self.assertRegex(said.splitlines()[-1], r"^OK \(test, \d+\.\d s\): 1 test\(s\), 2 step\(s\), no window seen$")

    def test_each_part_is_a_command_of_its_own(self):
        for name in ("data", "compute", "charts", "interface", "test"):
            self.assertTrue(os.path.isfile(os.path.join(KIT, "checks", name + ".py")), name)
            self.assertIn(name, check.PART_SUITES)
        done = subprocess.run([sys.executable, "-B", os.path.join(KIT, "checks", "data.py"), "--root", self.proj],
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace",
                              creationflags=watch.CREATE_NO_WINDOW, timeout=120)
        lines = done.stdout.splitlines()
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertRegex(lines[0], r"^python: ")
        self.assertRegex(lines[-1], r"^OK \(data, \d+\.\d s\): 1 test\(s\), 0 step\(s\), no window seen$")

    def test_the_config_can_name_a_part_s_suites(self):
        self.write("checks/config.json", json.dumps({
            "prove_watcher": False, "parts": {"data": {"suites": [["tests/ui", ["test_tabs.py"], []]]}}}))
        code, said = self.run_check(part="data")
        self.assertEqual(code, 0, said)
        self.assertIn("ran tests/ui/test_tabs.py", said)
        self.assertNotIn("ran tests/data/test_loader.py", said)

    def test_a_part_counts_the_budgets_its_kit_tests_hold(self):
        """The kit's own tests hold their budgets through the helpers of tests/kit: those verdicts
        are BUDGET lines of the part and are counted in its `timing:` line."""
        for name in ("_a_helper.py", "_b_helper.py"):
            self.add_test("tests/kit/" + name, "")
            shutil.copy(os.path.join(KIT, "tests", "kit", name), os.path.join(self.proj, "tests", "kit", name))
        self.add_test("tests/kit/test_plot_draw.py", '''
            import unittest
            from tests.kit import _a_helper as h
            from tests.kit import _b_helper as H

            class T(unittest.TestCase):
                def test_a(self):
                    h.budget(self, 1.0, 50.0, "a redraw")

                def test_b(self):
                    H.check_budget(self, "a plan", 2.0, 50.0)

                def test_c(self):
                    H.measure_budget(self, "a draw", lambda: (3.0, "40 points"), 50.0)
            ''')
        code, said = self.run_check(part="charts")
        self.assertEqual(code, 0, said)
        lines = said.splitlines()
        self.assertIn("BUDGET tests.kit.test_plot_draw.T.test_a [met] a redraw: 1.00 ms (limit 50)", lines)
        self.assertIn("BUDGET tests.kit.test_plot_draw.T.test_b [met] a plan: 2.0 ms (budget 50 ms)", lines)
        self.assertIn("BUDGET tests.kit.test_plot_draw.T.test_c [met] a draw (40 points): 3.0 ms (budget 50 ms)",
                      lines)
        self.assertIn("timing: 3 met, 0 noted, 0 outlier(s), 0 not shown, 0 not measured", lines)


class KitBudgetLinesTest(unittest.TestCase):
    """Every verdict of the kit tests' own budget helpers goes to the BUDGET log as well as to the
    screen: a check counts the log, and a verdict it does not hold is a budget nobody counted."""

    def setUp(self):
        fd, self.log = tempfile.mkstemp(prefix="tkkit-budgets-", suffix=".log")
        os.close(fd)
        self.addCleanup(os.remove, self.log)
        env = mock.patch.dict(os.environ, {"TKKIT_BUDGET_LOG": self.log})
        env.start()
        self.addCleanup(env.stop)
        err = mock.patch("sys.stderr", io.StringIO())
        err.start()
        self.addCleanup(err.stop)

    def logged(self):
        with open(self.log, encoding="utf-8") as fh:
            got = [timing.parse_budget_line(line) for line in fh if line.strip()]
        self.assertTrue(all(p and p["test"] == self.id() for p in got), got)
        return [(p["verdict"], p["text"]) for p in got]

    def test_the_widget_tests_helper(self):
        from tests.kit import _a_helper as h
        h.budget(self, 4.0, 16.0, "a repaint")
        with mock.patch.object(h, "machine_load", lambda: (90.0, 3.0)):
            with self.assertRaises(unittest.SkipTest):
                h.budget(self, 40.0, 16.0, "a repaint")
        with mock.patch.object(h, "machine_load", lambda: (1.0, 0.5)):
            with self.assertRaises(AssertionError):
                h.budget(self, 40.0, 16.0, "a repaint")
        self.assertEqual(self.logged(), [
            ("met", "a repaint: 4.00 ms (limit 16)"),
            ("not shown", "a repaint: 40.00 ms (limit 16); machine CPU 90 %, sleep lateness p95 3.0 ms"),
            ("missed", "a repaint: 40.00 ms (limit 16); machine CPU 1 %, sleep lateness p95 0.5 ms")])

    def test_the_plot_tests_helper(self):
        from tests.kit import _b_helper as H
        # tkkit: allow budget-last - the call under test: met, it returns
        H.check_budget(self, "a draw", 4.0, 16.0)
        with mock.patch.object(H, "cpu_load", lambda seconds=0.25: 90.0):
            with self.assertRaises(unittest.SkipTest):
                # tkkit: allow budget-last - the call under test: its skip is caught right here
                H.check_budget(self, "a draw", 40.0, 16.0)
        with mock.patch.object(H, "cpu_load", lambda seconds=0.25: 1.0):
            # tkkit: allow budget-last - the call under test: noted, it returns
            H.check_budget(self, "a draw", 20.0, 16.0)
            with self.assertRaises(AssertionError):
                # tkkit: allow budget-last - the call under test: its failure is caught right here
                H.check_budget(self, "a draw", 40.0, 16.0)
        self.assertEqual(self.logged(), [
            ("met", "a draw: 4.0 ms (budget 16 ms)"),
            ("not shown", "a draw: 40.0 ms (budget 16 ms); CPU 90 %"),
            ("noted", "a draw: 20.0 ms (budget 16 ms); CPU 1 %, within 2x"),
            ("missed", "a draw: 40.0 ms (budget 16 ms); CPU 1 %")])


class NoCacheTest(unittest.TestCase):
    """The commands a person types (without -B) leave no __pycache__ in the project: a folder of
    compiled files beside the sources is a thing to clean, to ignore and to scan past."""

    def setUp(self):
        self.proj = tempfile.mkdtemp(prefix="tkkit-nocache-")
        self.addCleanup(shutil.rmtree, self.proj, True)
        skip = shutil.ignore_patterns("__pycache__", "*.pyc")
        for folder in ("checks", "tkkit"):
            shutil.copytree(os.path.join(KIT, folder), os.path.join(self.proj, folder), ignore=skip)
        os.makedirs(os.path.join(self.proj, "tools", "walk"))
        for rel in ("tools/__init__.py", "tools/walk/__init__.py", "tools/walk/walk.py", "tools/walk/demo_app.py"):
            shutil.copyfile(os.path.join(KIT, *rel.split("/")), os.path.join(self.proj, *rel.split("/")))
        with open(os.path.join(self.proj, "checks", "config.json"), "w") as fh:
            json.dump({"prove_watcher": False}, fh)

    def run_plain(self, *args):
        """As a person types it: no -B, nothing in the environment that turns the caches off."""
        env = dict(os.environ)
        for name in ("PYTHONDONTWRITEBYTECODE", "PYTHONPATH", "PYTHONPYCACHEPREFIX", "TKKIT_BUDGET_LOG",
                     "TKKIT_STRICT", "TKKIT_QUICK", runner.CHECK_PID_ENV):
            env.pop(name, None)
        env["TKKIT_BACKGROUND"] = "1"
        env["TKKIT_BUDGET_HISTORY"] = os.path.join(self.proj, ".history.json")
        return subprocess.run([sys.executable] + list(args), cwd=self.proj, env=env, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, encoding="utf-8", errors="replace",
                              creationflags=watch.CREATE_NO_WINDOW, timeout=300)

    def caches(self):
        found = []
        for folder, names, _files in os.walk(self.proj):
            found += [os.path.relpath(os.path.join(folder, n), self.proj).replace(os.sep, "/")
                      for n in names if n == "__pycache__"]
        return sorted(found)

    def test_the_whole_check_and_a_part_leave_no_compiled_files(self):
        done = self.run_plain(os.path.join("checks", "check.py"), "--only", "scans")
        self.assertIn("== scans ==", done.stdout)
        self.assertEqual(self.caches(), [], done.stdout)
        done = self.run_plain(os.path.join("checks", "data.py"))
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertIn("no tests yet in tests/data", done.stdout)
        self.assertEqual(self.caches(), [])

    def test_the_walk_leaves_no_compiled_files(self):
        done = self.run_plain(os.path.join("tools", "walk", "walk.py"), "--steps",
                              os.path.join("tools", "walk", "demo_app.py"), "--out", os.path.join("report", "demo"),
                              "--quick", "--no-capture")
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertEqual(done.stdout.splitlines()[-1], "OK (walk)")
        self.assertEqual(self.caches(), [])


class LockTest(ProjectCase):
    def other_run(self):
        """A live process that says it is checking this project."""
        proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"],
                                creationflags=watch.CREATE_NO_WINDOW)
        self.addCleanup(proc.wait)
        self.addCleanup(proc.kill)
        folder = os.path.join(self.proj, runner.LOCK_DIR)
        os.makedirs(folder)
        with open(os.path.join(folder, "%d.json" % proc.pid), "w") as fh:
            json.dump({"pid": proc.pid, "created": watch.created(proc.pid), "what": "check.py tests, scans, walk",
                       "started": "09:15:00"}, fh)
        return proc

    def test_a_second_whole_check_is_refused_while_one_runs(self):
        proc = self.other_run()
        code, said = self.run_check("--only", "scans")
        self.assertEqual(code, 2)
        self.assertIn("REFUSED: another check runs on this project: pid %d (check.py tests, scans, walk, "
                      "started 09:15:00)" % proc.pid, said)
        self.assertNotIn("== scans ==", said)
        code, said = self.run_check("--only", "scans", "--beside")
        self.assertEqual(code, 0, said)
        self.assertIn("BESIDE pid %d" % proc.pid, said)

    def test_a_part_only_warns(self):
        proc = self.other_run()
        code, said = self.run_check(part="compute")
        self.assertEqual(code, 0)
        self.assertIn("BESIDE pid %d (check.py tests, scans, walk, started 09:15:00): timings of this run are "
                      "taken on a machine that is not quiet" % proc.pid, said)

    def test_a_lock_left_by_a_run_that_died_is_no_lock(self):
        dead = subprocess.Popen([sys.executable, "-c", "pass"], creationflags=watch.CREATE_NO_WINDOW)
        dead.wait()
        folder = os.path.join(self.proj, runner.LOCK_DIR)
        os.makedirs(folder)
        with open(os.path.join(folder, "%d.json" % dead.pid), "w") as fh:
            json.dump({"pid": dead.pid, "created": 1, "what": "check.py", "started": "01:00:00"}, fh)
        with open(os.path.join(folder, "junk.json"), "w") as fh:
            fh.write("not json")
        lock = runner.RunLock(self.proj, "a test")
        self.assertEqual(lock.acquire(), [])
        self.assertFalse(os.path.exists(os.path.join(folder, "%d.json" % dead.pid)), "the stale file is removed")
        self.assertTrue(os.path.isfile(os.path.join(folder, "%d.json" % os.getpid())))
        self.assertEqual(runner.RunLock(self.proj, "the same process").others(), [])
        lock.release()
        self.assertFalse(os.path.exists(os.path.join(folder, "%d.json" % os.getpid())))

    def test_the_run_that_started_this_one_is_not_another_run(self):
        proc = self.other_run()
        lock = runner.RunLock(self.proj, "a child of that run")
        self.assertEqual([r["pid"] for r in lock.others()], [proc.pid])
        with mock.patch.dict(os.environ, {runner.CHECK_PID_ENV: str(proc.pid)}):
            self.assertEqual(lock.others(), [])


OUTPUT = """test_a (tests.test_x.T) ... ok
test_b (tests.test_x.T) ... FAIL
test_c (tests.test_x.T) ... skipped 'no display'
test_d (tests.test_x.T) ...
  a line the test printed
skipped "budget not shown: draw missed on a loaded machine"
test_e (tests.test_x.T) ... ERROR

======================================================================
ERROR: test_e (tests.test_x.T)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "x.py", line 9, in test_e
    boom()
RuntimeError: boom

======================================================================
FAIL: test_b (tests.test_x.T)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "x.py", line 5, in test_b
    self.assertEqual(1, 2)
AssertionError: 1 != 2

----------------------------------------------------------------------
Ran 5 tests in 0.012s

FAILED (failures=1, errors=1, skipped=2)
"""


class RunnerTest(unittest.TestCase):
    def test_every_failure_block_is_whole(self):
        blocks = runner.failure_blocks(OUTPUT)
        self.assertEqual(len(blocks), 2)
        self.assertEqual(blocks[0][1], "ERROR: test_e (tests.test_x.T)")
        self.assertEqual(blocks[0][-2], "RuntimeError: boom")
        self.assertEqual(blocks[1][1], "FAIL: test_b (tests.test_x.T)")
        self.assertIn("AssertionError: 1 != 2", blocks[1])
        self.assertNotIn("Ran 5 tests in 0.012s", "\n".join(blocks[1]))
        long_block = OUTPUT.replace("    boom()\n", "    boom()\n" * 200)
        cut = runner.failure_blocks(long_block, most=20)[0]
        self.assertEqual(len(cut), 21)
        self.assertRegex(cut[-1], r"^\.\.\. \(\d+ more line\(s\)\)$")

    def test_every_skip_has_its_test_and_its_reason(self):
        self.assertEqual(runner.skipped_tests(OUTPUT), [
            ("tests.test_x.T.test_c", "'no display'"),
            ("tests.test_x.T.test_d", '"budget not shown: draw missed on a loaded machine"')])

    def test_test_modules_are_found_by_folder_and_pattern(self):
        root = tempfile.mkdtemp(prefix="tkkit-find-")
        self.addCleanup(shutil.rmtree, root, True)
        for rel in ("tests/kit/test_plot_a.py", "tests/kit/test_widgets_b.py", "tests/kit/helper.py",
                    "tests/kit/sub/test_c.py", "tests/kit/__pycache__/test_old.py", "tests/kit/test_notes.txt"):
            path = os.path.join(root, *rel.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            open(path, "w").close()
        self.assertEqual(runner.find_test_modules(root, "tests/kit"),
                         ["tests.kit.sub.test_c", "tests.kit.test_plot_a", "tests.kit.test_widgets_b"])
        self.assertEqual(runner.find_test_modules(root, "tests/kit", ("test_plot_*.py",)), ["tests.kit.test_plot_a"])
        self.assertEqual(runner.find_test_modules(root, "tests/kit", exclude=("test_plot_*.py", "test_c.py")),
                         ["tests.kit.test_widgets_b"])
        self.assertEqual(runner.find_test_modules(root, "tests/nowhere"), [])

    def test_the_interpreter_says_what_it_is(self):
        info = runner.interpreter_info()
        self.assertEqual(info["version"], sys.version.split()[0])
        self.assertTrue(os.path.isfile(info["path"]))
        self.assertRegex(info["tk"], r"^\d+\.\d+")
        nothing = runner.interpreter_info(os.path.join(tempfile.gettempdir(), "no-such-python.exe"))
        self.assertEqual(nothing["version"], "?")

    def child(self, code, seconds=30):
        return runner.run_child([sys.executable, "-B", "-c", textwrap.dedent(code)], tempfile.gettempdir(), seconds)

    def test_a_child_s_output_is_read_as_utf8_and_bad_bytes_do_not_end_the_run(self):
        res = self.child("""
            import sys
            print("r\\u00e9sum\\u00e9 \\u8cc7\\u6599 \\u2713")
            sys.stdout.flush()
            sys.stdout.buffer.write(b"bad \\xff\\xfe bytes\\n")
            """)
        self.assertEqual(res["returncode"], 0, res["output"])
        self.assertIn(u"résumé 資料 ✓", res["output"])
        self.assertIn(u"bad �� bytes", res["output"])
        self.assertEqual((res["timed_out"], res["windows"], res["callbacks"], res["leftover"]), (False, [], [], []))
        self.assertEqual(res["limit"], 30)

    def test_lines_the_child_wrote_about_itself_are_counted(self):
        fd, outer = tempfile.mkstemp(prefix="tkkit-outer-", suffix=".log")
        os.close(fd)
        self.addCleanup(os.remove, outer)
        with mock.patch.dict(os.environ, {"TKKIT_BUDGET_LOG": outer}):     # as inside another run's tests
            res = self.child("""
                import os, sys
                sys.stderr.write("[callback] an exception inside a Tk callback: KeyError: 'x' (tab.py:3 in fill)\\n")
                sys.stderr.write("[background] Tk's first frame window took the foreground from window 0x1; given back: yes\\n")
                with open(os.environ["TKKIT_BUDGET_LOG"], "a") as fh:
                    fh.write("t.T.test_x [met] fill: 0.1 s (budget 1.0 s)\\n")
                print(os.environ["TKKIT_BACKGROUND"], os.environ["PYTHONIOENCODING"])
                """)
        self.assertEqual(len(res["callbacks"]), 1)
        self.assertEqual(len(res["foreground"]), 1)
        self.assertEqual(res["budgets"], ["t.T.test_x [met] fill: 0.1 s (budget 1.0 s)"])
        self.assertEqual(os.path.getsize(outer), 0, "the outer run's timings hold none of this run's lines")
        self.assertIn("1 utf-8", res["output"])
        problems = runner.window_problems(res, "the walk")
        self.assertEqual(problems, ["the walk took the foreground 1 time(s), given back or not",
                                    "the walk raised 1 exception(s) inside Tk callbacks (tkinter prints them and goes on)"])
        said = []
        runner.print_child(res, said.append)
        self.assertTrue(said[0].startswith("FOREGROUND [background]"))
        self.assertTrue(said[1].startswith("CALLBACK [callback]"))
        self.assertRegex(said[-1], r"^\[background\] \d+ window poll\(s\), 1 violation\(s\); \d+\.\d s of 30 s allowed$")

    @unittest.skipUnless(WIN, "processes are followed on Windows only")
    def test_a_process_the_child_left_running_is_named_and_ended(self):
        res = self.child("""
            import subprocess, sys, time
            p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], creationflags=%d)
            print("left", p.pid)
            time.sleep(0.5)
            """ % watch.CREATE_NO_WINDOW)
        self.assertEqual(res["returncode"], 0, res["output"])
        left_pid = int(res["output"].split("left")[1].split()[0])
        self.assertTrue(res["leftover"], "the sleeper outlived its parent")
        self.assertTrue(any(ln.startswith("pid %d (" % left_pid) for ln in res["leftover"]), res["leftover"])
        self.assertIn("still ran after the run ended; ended now", res["leftover"][0])
        self.assertEqual(runner.window_problems(res, "the tests"),
                         ["the tests left %d process(es) running" % len(res["leftover"])])
        deadline = time.perf_counter() + 5
        while watch.alive(left_pid) and time.perf_counter() < deadline:
            time.sleep(0.05)
        self.assertFalse(watch.alive(left_pid), "it was ended by its pid")

    def test_a_child_that_does_not_end_is_ended_with_what_it_started(self):
        t0 = time.perf_counter()
        res = self.child("import time\nprint('started', flush=True)\ntime.sleep(120)\n", seconds=1.5)
        self.assertTrue(res["timed_out"])
        self.assertLess(time.perf_counter() - t0, 20)
        self.assertIn("started", res["output"])


if __name__ == "__main__":
    unittest.main()
