"""tools/walk: the walk drives an application through its steps unseen and its report says what a
person would have seen. A tab that moves on purpose is named with the pixels it moved; a view that
did not switch, a state that was not reached, a wait that never ends and an exception inside a
callback are errors of their step and take no picture; pictures that are byte-identical are said;
pictures of an earlier run are never overwritten. The application here is plain tkinter.
"""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import time
import tkinter as tk
import types
import unittest
from html.parser import HTMLParser
from unittest import mock

from tkkit.testing import capture, layout, report, watch
from tools.walk import demo_app, walk

WIN = sys.platform == "win32"
WATCH = None
SIZE = (640, 400)
DEMO = os.path.abspath(demo_app.__file__)


def setUpModule():
    global WATCH
    WATCH = watch.begin()


def tearDownModule():
    watch.end(WATCH, __name__)


class App(object):
    """Two tabs in one cell. "Steady" keeps a fixed room for its notice; in "Moving" the notice is
    put into the grid when the rows arrive, and the body below it moves down."""

    TABS = ("Steady", "Moving")

    def __init__(self, root, broken=None):
        self.root, self.broken, self.tab, self.rows, self.closed = root, broken, None, 0, False
        self.stack = tk.Frame(root)
        self.stack.pack(fill="both", expand=True)
        self.stack.rowconfigure(0, weight=1)
        self.stack.columnconfigure(0, weight=1)
        self.frames, self.titles, self.notices, self.bodies = {}, {}, {}, {}
        for name in self.TABS:
            frame = tk.Frame(self.stack)
            frame.grid(row=0, column=0, sticky="nsew")
            frame.columnconfigure(0, weight=1)
            frame.rowconfigure(2, weight=1)
            title = tk.Label(frame, text=name, anchor="w")
            title.grid(row=0, column=0, sticky="ew")
            notice = tk.Label(frame, text="", anchor="w")
            if name == "Steady":
                notice.grid(row=1, column=0, sticky="ew")
            body = tk.Label(frame, text="no rows", width=30, height=6, background="#dde")
            body.grid(row=2, column=0, sticky="nsew")
            self.frames[name], self.titles[name], self.notices[name], self.bodies[name] = frame, title, notice, body
        self.select("Steady")

    def select(self, name):
        if name == self.broken:
            return                          # a tab whose switch does nothing
        # tkkit: allow test-focus - a frame raised among its siblings inside the window, not a window
        self.frames[name].tkraise()
        self.tab = name

    def current_tab(self):
        return self.tab

    def is_idle(self):
        return True

    def load(self, rows=4):
        self.rows = rows
        for name in self.TABS:
            self.bodies[name].configure(text="%d rows" % rows)
            self.notices[name].configure(text="2 rows were left out")
        self.notices["Moving"].grid(row=1, column=0, sticky="ew")

    def clear(self):
        self.rows = 0
        for name in self.TABS:
            self.bodies[name].configure(text="no rows")
            self.notices[name].configure(text="")
        self.notices["Moving"].grid_remove()

    def fail_later(self):
        self.root.after(1, lambda: {}["no such key"])

    def probe_widgets(self):
        key = self.tab.lower()
        return {"stack": self.stack, key + ".title": self.titles[self.tab], key + ".body": self.bodies[self.tab]}

    def test_state(self):
        return {"tab": self.tab, "rows": self.rows, "body": {"text": str(self.bodies[self.tab].cget("text"))}}

    def close(self):
        self.closed = True


class Layout(object):
    def __init__(self, legend):
        self.plot, self.legend, self.too_small, self.left_out = (40, 10, 300, 200), legend, False, ["1 tick label"]
        self.tick_labels = [("0", (40, 204, 50, 216)), ("10", (120, 204, 136, 216))]
        self.colorbar = self.title = self.caption = None


class ChartApp(object):
    """One tab with one chart whose legend lies where the test puts it."""

    def __init__(self, root, legend):
        self.chart = tk.Canvas(root, highlightthickness=0, background="white")
        self.chart.pack(fill="both", expand=True)
        self.chart.create_rectangle(40, 10, 300, 200)
        self.chart.layout = lambda: Layout(legend)

    def select(self, name):
        pass

    def current_tab(self):
        return "Chart"

    def probe_widgets(self):
        return {"chart": self.chart}

    def charts(self):
        return {"scatter": self.chart}


class WalkCase(unittest.TestCase):
    def setUp(self):
        self.out = tempfile.mkdtemp(prefix="tkkit-walk-")
        self.addCleanup(shutil.rmtree, self.out, True)
        self.said = []
        self.apps = []

    def make(self, **kw):
        def make_app(root):
            self.apps.append(App(root, **kw))
            return self.apps[-1]
        return make_app

    def once(self, steps, make_app=None, **kw):
        kw.setdefault("settle_ms", 20)
        return walk.walk_once(make_app or self.make(), steps, SIZE, 96, self.out, say=self.said.append, **kw)

    def step(self, got, tab, state):
        (found,) = [s for s in got["steps"] if (s["tab"], s["state"]) == (tab, state)]
        return found


STEPS = [
    {"tab": "Steady", "state": "empty", "expect": {"rows": 0}},
    {"call": "load", "state": "loaded", "expect": {"rows": 4, "body.text": "4 rows"}},
    {"call": "clear", "wait": 30},                      # a step without a state is done, not recorded
    {"tab": "Moving", "state": "empty", "expect": {"tab": "Moving", "rows": 0}},
    {"call": "load", "state": "loaded", "expect": {"rows": 4}},
]


class MovingTabTest(WalkCase):
    def test_the_report_names_the_widget_that_moved_and_by_how_much(self):
        got = self.once(STEPS)
        self.assertEqual([(s["tab"], s["state"]) for s in got["steps"]],
                         [("Steady", "empty"), ("Steady", "loaded"), ("Moving", "empty"), ("Moving", "loaded")])
        self.assertEqual(got["errors"], [])
        steady = self.step(got, "Steady", "loaded")
        self.assertEqual(set(r["status"] for r in steady["layout"]), {"same"})
        moving = self.step(got, "Moving", "loaded")
        rows = dict((r["name"], r) for r in moving["layout"])
        self.assertEqual(rows["moving.body"]["status"], "moved")
        self.assertRegex(rows["moving.body"]["delta"], r"moved \+0 px across, \+\d+ px down")
        self.assertEqual(rows["moving.title"]["status"], "same")
        self.assertEqual(rows["stack"]["status"], "same")
        self.assertEqual(report.step_problems(moving), 1)
        self.assertEqual([report.step_problems(s) for s in got["steps"]], [0, 0, 0, 1])
        self.assertTrue(any(line.startswith("FAIL 640x400@96 04 Moving/loaded") and "1 moved" in line
                            for line in self.said), self.said)
        self.assertTrue(self.apps[0].closed, "the walk closes the application")

    def test_the_page_marks_the_moved_row(self):
        results = walk.run_walk(self.make(), STEPS, sizes=[SIZE], dpis=[96], out_dir=self.out, settle_ms=20)
        self.assertFalse(report.summarize(results)["ok"])
        self.assertEqual(report.summarize(results)["moved"], 1)

        class Rows(HTMLParser):
            moved, row = [], None

            def handle_starttag(self, tag, attrs):
                if tag == "tr":
                    self.row = [dict(attrs).get("class") or "", ""]

            def handle_data(self, data):
                if self.row is not None:
                    self.row[1] += data

            def handle_endtag(self, tag):
                if tag == "tr" and self.row is not None:
                    if self.row[0] == "moved":
                        self.moved.append(self.row[1])
                    self.row = None
        with open(os.path.join(self.out, "index.html"), encoding="utf-8") as fh:
            page = fh.read()
        rows = Rows()
        rows.feed(page)
        self.assertEqual(len(rows.moved), 1)
        self.assertIn("moving.body", rows.moved[0])
        self.assertIn("px down", rows.moved[0])
        self.assertIn('data-verdict="FAIL"', page)

    def test_a_name_that_may_change_is_allowed_per_step_or_for_the_walk(self):
        steps = [dict(s) for s in STEPS]
        steps[-1]["allow"] = ["moving.body"]
        got = self.once(steps)
        row = [r for r in self.step(got, "Moving", "loaded")["layout"] if r["name"] == "moving.body"][0]
        self.assertEqual(row["status"], "allowed")
        self.assertEqual(sum(report.step_problems(s) for s in got["steps"]), 0)
        again = self.once(STEPS, allow=("moving.*",))
        self.assertEqual(sum(report.step_problems(s) for s in again["steps"]), 0)


class PreconditionTest(WalkCase):
    def test_a_view_that_did_not_switch_is_an_error_and_takes_no_picture(self):
        got = self.once([{"tab": "Steady", "state": "empty"}, {"tab": "Moving", "state": "empty"}],
                        self.make(broken="Moving"))
        wrong = got["steps"][1]
        self.assertEqual(wrong["errors"], ["the view is not the one asked for: asked 'Moving', the app shows 'Steady'"])
        self.assertIsNone(wrong["capture"])
        self.assertIn("not taken", wrong["capture_note"])
        if WIN:
            self.assertIsNotNone(got["steps"][0]["capture"])

    def test_expected_values_are_read_back_before_the_capture(self):
        got = self.once([{"tab": "Steady", "state": "empty", "expect": {"rows": 0, "tab": "Steady"}},
                         {"call": "load", "args": [3], "state": "loaded",
                          "expect": {"rows": 4, "body.text": "3 rows", "nothing.here": 1}}])
        self.assertEqual(got["steps"][0]["expected"], [
            {"key": "rows", "expected": "0", "got": "0", "ok": True},
            {"key": "tab", "expected": "'Steady'", "got": "'Steady'", "ok": True}])
        self.assertEqual(got["steps"][0]["errors"], [])
        bad = got["steps"][1]
        self.assertEqual([(r["key"], r["ok"]) for r in bad["expected"]],
                         [("body.text", True), ("nothing.here", False), ("rows", False)])
        self.assertIn("expected rows = 4 before the capture, the app has 3", bad["errors"])
        self.assertEqual(len(bad["errors"]), 2)
        self.assertIsNone(bad["capture"], "a picture filed as 'loaded' of another state is worse than none")

    def test_expected_values_without_test_state_and_as_a_condition(self):
        class Bare(object):
            count = 7

            def select(self, name):
                pass

            def rows(self):
                return [1, 2]
        rows = walk.check_expected(Bare(), {"count": 7, "rows": [1, 2], "missing": None,
                                            "count ": lambda v: v > 5})
        self.assertEqual([(r["key"], r["ok"]) for r in rows],
                         [("count", True), ("count ", False), ("missing", False), ("rows", True)])
        self.assertEqual(walk.check_expected(Bare(), {"count": lambda v: v > 5})[0]["ok"], True)

    def test_a_state_given_as_a_function_that_says_no(self):
        got = self.once([{"tab": "Steady", "state": "loaded", "expect": lambda app: "no rows yet"},
                         {"state": "fine", "expect": lambda app: True, "may_repeat": True}])
        self.assertEqual(got["steps"][0]["errors"], ["the state 'loaded' was not reached: no rows yet"])
        self.assertIsNone(got["steps"][0]["capture"])
        self.assertEqual(got["steps"][1]["errors"], [])

    def test_a_wait_that_never_ends_is_an_error_after_its_timeout(self):
        got = self.once([{"tab": "Steady", "wait": lambda app: False, "timeout": 0.2, "state": "never"},
                         {"state": "after", "wait": 10, "may_repeat": True}])
        self.assertEqual(got["steps"][0]["errors"], ["the condition waited for did not come within 0 s"])
        self.assertEqual(len(got["steps"]), 2, "the walk goes on after a failed step")

    def test_an_action_that_raises_and_an_unknown_action_are_errors_of_their_step(self):
        got = self.once([{"tab": "Steady", "call": "no_such_action", "state": "a"},
                         {"set": {"group": "x"}, "state": "b", "may_repeat": True},
                         {"call": lambda app: 1 // 0, "state": "c", "may_repeat": True},
                         {"call": "load", "bogus": 1, "state": "d"}])
        self.assertIn("the app has no action 'no_such_action'", got["steps"][0]["errors"][0])
        self.assertIn("set_context", got["steps"][1]["errors"][0])
        self.assertIn("ZeroDivisionError", got["steps"][2]["errors"][0])
        self.assertEqual(got["steps"][3]["errors"], ["unknown step key 'bogus' (ignored)"])
        with self.assertRaises(KeyError):
            walk.Step(tab="Steady", bogus=1)
        self.assertEqual(walk.Step(tab="Steady", state="x"), {"tab": "Steady", "state": "x"})

    def test_an_exception_inside_a_callback_is_an_error_of_the_step_it_happened_in(self):
        err = io.StringIO()
        with mock.patch.object(sys, "stderr", err):        # the recorder's [callback] line: kept out
            got = self.once([{"tab": "Steady", "state": "empty"},
                             {"call": "fail_later", "wait": 40, "state": "after the click", "may_repeat": True},
                             {"state": "later", "may_repeat": True}])
        self.assertEqual(got["steps"][0]["errors"], [])
        self.assertEqual(len(got["steps"][1]["errors"]), 1)
        self.assertIn("an exception inside a Tk callback: KeyError", got["steps"][1]["errors"][0])
        self.assertEqual(got["steps"][2]["errors"], [], "it is reported once")
        self.assertEqual(len(watch.callback_lines(err.getvalue())), 1)

    def test_an_application_that_cannot_be_made_is_said(self):
        def make_app(root):
            raise RuntimeError("no data folder")
        got = self.once([{"tab": "Steady", "state": "empty"}], make_app)
        self.assertEqual(got["steps"], [])
        self.assertEqual(got["errors"], ["make_app failed: RuntimeError: no data folder"])
        self.assertFalse(report.summarize({"walks": [got]})["ok"])

    def test_a_step_says_what_read_its_stall_and_how_many_samples(self):
        got = self.once([{"tab": "Steady", "wait": 80, "state": "empty"}])
        stall = got["steps"][0]["stall"]
        self.assertIn("TickSampler", stall["source"])
        self.assertGreater(stall["n"], 2)

        class Monitor(object):
            def start(self):
                pass

            def stop(self):
                return {"p50": 1.0, "p95": 2.0, "p99": 3.0, "max": 4.0, "n": 9, "over_50": 0, "over_100": 0}

        def make_app(root):
            app = App(root)
            app.monitor = Monitor()
            return app
        got = self.once([{"tab": "Steady", "state": "empty"}], make_app)
        self.assertEqual(got["steps"][0]["stall"]["source"], "app.monitor (Monitor)")
        self.assertEqual(got["steps"][0]["stall"]["p99"], 3.0)


class StallTest(WalkCase):
    """A step's stall reading is what its own action cost the Tk thread."""

    BLOCK_S = 0.30

    def capture_that_leaves_a_repaint(self, left):
        def fake(root, path):
            # as a real capture does: the picture is taken now, and painting is left for the loop
            def repaint():
                end = time.perf_counter() + self.BLOCK_S
                while time.perf_counter() < end:
                    pass
                left.append(os.path.basename(path))
            root.after_idle(repaint)
            with open(path, "wb") as fh:
                fh.write(b"picture %d" % len(os.listdir(os.path.dirname(path))))
            return {"path": path, "size": SIZE, "sha256": capture.sha256(path), "colors": 9,
                    "uniform": False, "clipped": False}
        return fake

    def test_the_repaint_a_capture_left_is_not_in_the_next_step_s_reading(self):
        left = []
        steps = [{"tab": "Steady", "wait": 60, "state": "empty"},
                 {"call": "load", "wait": 60, "state": "loaded"},
                 {"call": "clear", "wait": 60, "state": "empty again"}]
        with mock.patch.object(walk.capture_mod, "capture", self.capture_that_leaves_a_repaint(left)):
            got = self.once(steps)
        self.assertEqual([s["errors"] for s in got["steps"]], [[], [], []])
        self.assertEqual(len(left), 3, "what each capture left was painted")
        for step in got["steps"]:
            self.assertGreater(step["stall"]["n"], 2, step["state"])
            self.assertLess(step["stall"]["max"], 1000.0 * self.BLOCK_S / 2.0,
                            "%s: the reading holds the capture's repaint (%s)" % (step["state"], step["stall"]))
            self.assertGreaterEqual(step["settled_ms"], 1000.0 * self.BLOCK_S * 0.9, step["state"])

    def test_a_step_that_holds_the_tk_thread_itself_is_read_as_that(self):
        def hold(app):
            def work():
                end = time.perf_counter() + self.BLOCK_S
                while time.perf_counter() < end:
                    pass
            app.root.after(20, work)
        got = self.once([{"tab": "Steady", "wait": 40, "state": "empty"},
                         {"call": hold, "wait": 120, "state": "held", "may_repeat": True}])
        self.assertLess(got["steps"][0]["stall"]["max"], 1000.0 * self.BLOCK_S / 2.0)
        self.assertGreaterEqual(got["steps"][1]["stall"]["max"], 1000.0 * self.BLOCK_S * 0.8)

    def test_a_probe_that_cannot_read_a_table_is_an_error_of_its_step(self):
        class Broken(tk.Frame):
            def column_widths(self):
                raise KeyError("no such column")

        def make_app(root):
            app = App(root)
            widgets, table = app.probe_widgets, Broken(root)
            app.probe_widgets = lambda: dict(widgets(), table=table)
            return app
        got = self.once([{"tab": "Steady", "state": "empty"}], make_app, captures=False)
        (error,) = got["steps"][0]["errors"]
        self.assertIn("the layout probe could not read", error)
        self.assertIn("KeyError", error)
        self.assertEqual(report.step_problems(got["steps"][0]), 1)
        self.assertTrue(issubclass(layout.ProbeError, Exception))


@unittest.skipUnless(WIN, "pictures of an unseen window are taken on Windows only")
class CaptureTest(WalkCase):
    def test_each_state_has_a_picture_of_the_window_s_size(self):
        got = self.once(STEPS, run_id="run-a")
        files = [s["capture"]["file"] for s in got["steps"]]
        self.assertEqual(files, ["captures/run-a/640x400-96-01-steady-empty.png",
                                 "captures/run-a/640x400-96-02-steady-loaded.png",
                                 "captures/run-a/640x400-96-03-moving-empty.png",
                                 "captures/run-a/640x400-96-04-moving-loaded.png"])
        for s in got["steps"]:
            path = os.path.join(self.out, *s["capture"]["file"].split("/"))
            self.assertEqual(capture.png_size(path), SIZE)
            self.assertEqual(capture.sha256(path), s["capture"]["sha256"])
            self.assertFalse(s["capture"]["uniform"])
        self.assertEqual(len(set(s["capture"]["sha256"] for s in got["steps"])), 4)
        self.assertEqual(got["identical"], [])

    def test_pictures_that_are_byte_identical_are_said(self):
        got = self.once([{"tab": "Steady", "state": "empty"}, {"state": "empty again"},
                         {"call": "load", "state": "loaded"}])
        self.assertEqual(got["identical"], [["w1-s01", "w1-s02"]])
        self.assertTrue(any("identical captures: w1-s01, w1-s02" in line for line in self.said))
        self.assertEqual(report.summarize({"walks": [got]})["identical"], 2)
        allowed = self.once([{"tab": "Steady", "state": "empty"}, {"state": "empty again", "may_repeat": True}])
        self.assertEqual(allowed["identical"], [])

    def test_a_later_run_never_writes_over_the_pictures_of_an_earlier_one(self):
        first = walk.run_walk(self.make(), STEPS[:2], sizes=[SIZE], dpis=[96], out_dir=self.out, settle_ms=20)
        folder = os.path.join(self.out, "captures")
        kept = dict((f, capture.sha256(os.path.join(folder, first["run"], f)))
                    for f in os.listdir(os.path.join(folder, first["run"])))
        self.assertEqual(len(kept), 2)
        second = walk.run_walk(self.make(), STEPS[:2], sizes=[SIZE], dpis=[96], out_dir=self.out, settle_ms=20)
        self.assertNotEqual(first["run"], second["run"])
        self.assertEqual(sorted(os.listdir(folder)), sorted([first["run"], second["run"]]))
        for f, digest in kept.items():
            self.assertEqual(capture.sha256(os.path.join(folder, first["run"], f)), digest)
        with open(os.path.join(self.out, "walk.json"), encoding="utf-8") as fh:
            latest = json.load(fh)
        self.assertEqual(latest["run"], second["run"])
        self.assertTrue(latest["walks"][0]["steps"][0]["capture"]["file"].startswith("captures/%s/" % second["run"]))
        again = walk.walk_once(self.make(), STEPS[:1], SIZE, 96, self.out, run_id=first["run"], settle_ms=20)
        self.assertTrue(again["steps"][0]["capture"]["file"].endswith("-01-steady-empty-2.png"),
                        "even in the same folder a name is not used twice")

    def test_without_captures_the_layout_is_still_walked(self):
        got = self.once(STEPS, captures=False)
        self.assertTrue(all(s["capture"] is None for s in got["steps"]))
        self.assertIn("--no-capture", got["steps"][0]["capture_note"])
        self.assertEqual([report.step_problems(s) for s in got["steps"]], [0, 0, 0, 1])
        self.assertFalse(os.path.exists(os.path.join(self.out, "captures")))


class ChartTest(WalkCase):
    def chart_rows(self, legend):
        got = self.once([{"tab": "Chart", "state": "drawn"}], lambda root: ChartApp(root, legend))
        return got["steps"][0]["charts"]

    def test_without_the_plot_package_the_basic_check_is_used_and_says_so(self):
        with mock.patch.dict(sys.modules, {"tkkit.plot.rules": None, "tkkit.plot.core": None}):
            rows = self.chart_rows((250, 20, 330, 60))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["name"], "scatter")
        self.assertEqual(len(rows[0]["violations"]), 1)
        self.assertIn("legend lies over the plot area", rows[0]["violations"][0])
        self.assertEqual(rows[0]["note"], "basic check (tkkit.plot.rules is not importable)")
        self.assertEqual(rows[0]["left_out"], ["1 tick label"])
        with mock.patch.dict(sys.modules, {"tkkit.plot.rules": None, "tkkit.plot.core": None}):
            self.assertEqual(self.chart_rows((310, 20, 390, 60))[0]["violations"], [])

    def test_a_chart_of_the_kit_is_checked_by_the_kit_s_rules(self):
        core, rules = types.ModuleType("tkkit.plot.core"), types.ModuleType("tkkit.plot.rules")
        core.ChartLayout = Layout
        rules.check_chart = lambda chart: ["a violation only the kit's rules know"]
        with mock.patch.dict(sys.modules, {"tkkit.plot.core": core, "tkkit.plot.rules": rules}):
            rows = self.chart_rows((310, 20, 390, 60))
        self.assertEqual(rows[0]["violations"], ["a violation only the kit's rules know"])
        self.assertEqual(rows[0]["note"], "")

    def test_a_chart_with_a_layout_of_its_own_gets_the_basic_check(self):
        core, rules = types.ModuleType("tkkit.plot.core"), types.ModuleType("tkkit.plot.rules")
        core.ChartLayout = type("ChartLayout", (object,), {})
        rules.check_chart = lambda chart: ["must not be asked"]
        with mock.patch.dict(sys.modules, {"tkkit.plot.core": core, "tkkit.plot.rules": rules}):
            rows = self.chart_rows((250, 20, 330, 60))
        self.assertIn("legend lies over the plot area", rows[0]["violations"][0])
        self.assertIn("not the kit's ChartLayout", rows[0]["note"])

    def test_tick_labels_that_overlap_and_a_band_outside_the_canvas(self):
        class Fake(object):
            def winfo_width(self):
                return 400

            def winfo_height(self):
                return 300

            def layout(self):
                lay = Layout(None)
                lay.tick_labels = [{"text": "Jan", "bbox": (40, 204, 70, 216), "axis": "x"},
                                   {"text": "Feb", "bbox": (60, 204, 90, 216), "axis": "x"},
                                   {"text": "0", "bbox": (60, 204, 90, 216), "axis": "y"}]
                lay.caption = (0, 280, 400, 320)
                return lay
        got = walk.basic_chart_check(Fake())
        self.assertEqual(got, ["caption reaches outside the canvas: (0, 280, 400, 320) of (400, 300)",
                               "tick labels 'Jan' and 'Feb' overlap"])


class CommandLineTest(unittest.TestCase):
    def setUp(self):
        self.out = tempfile.mkdtemp(prefix="tkkit-walk-")
        self.addCleanup(shutil.rmtree, self.out, True)
        here = os.getcwd()
        os.chdir(self.out)                  # the run lock is written where the walk is started
        self.addCleanup(os.chdir, here)

    def run_main(self, *args):
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            code = walk.main(list(args))
        return code, said.getvalue()

    def test_the_demo_steps_walk_clean(self):
        # the kit's own demo window and its own six steps: what a project writes into
        # tools/walk/steps.py (the default of --steps) is the project's, and is not walked here
        self.assertEqual(len(demo_app.STEPS), 6)
        code, said = self.run_main("--steps", DEMO, "--out", os.path.join(self.out, "report"), "--quick")
        self.assertEqual(code, 0, said)
        lines = said.splitlines()
        self.assertTrue(lines[0].startswith("python: "), "the interpreter is said first")
        self.assertIn(sys.version.split()[0], lines[0])
        self.assertEqual(len([ln for ln in lines if ln.startswith("OK   1280x775@96")]), 6)
        self.assertIn("layout: 6 step(s), 0 widget(s) moved", said)
        self.assertEqual(lines[-1], "OK (walk)")
        self.assertTrue(os.path.isfile(os.path.join(self.out, "report", "index.html")))
        self.assertFalse(os.path.exists(os.path.join(self.out, ".check.lock")), "the lock is given back")
        with open(os.path.join(self.out, "report", "walk.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertEqual(len(data["walks"]), 1)
        self.assertTrue(all(r["ok"] for s in data["walks"][0]["steps"] for r in s["expected"]))
        self.assertTrue(all(s["expected"] for s in data["walks"][0]["steps"]), "every demo step states its values")

    def test_a_steps_file_of_a_project_and_a_failing_walk(self):
        path = os.path.join(self.out, "my_steps.py")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("from tools.walk.demo_app import DemoApp\n"
                     "TITLE = 'A walk of mine'\nSIZES = [(800, 500)]\nDPIS = [96]\n"
                     "def make_app(root):\n    return DemoApp(root)\n"
                     "STEPS = [{'tab': 'Table', 'state': 'empty', 'expect': {'table.rows': 9}}]\n")
        code, said = self.run_main("--steps", path, "--out", os.path.join(self.out, "r"), "--no-capture")
        self.assertEqual(code, 1)
        self.assertIn("FAIL 800x500@96 01 Table/empty", said)
        self.assertIn("expected table.rows = 9 before the capture, the app has 0", said)
        self.assertEqual(said.splitlines()[-1], "FAIL (walk)")
        with open(os.path.join(self.out, "r", "index.html"), encoding="utf-8") as fh:
            self.assertIn("A walk of mine", fh.read())

    def test_a_steps_file_without_steps_is_refused(self):
        path = os.path.join(self.out, "empty_steps.py")
        with open(path, "w") as fh:
            fh.write("def make_app(root):\n    return None\n")
        with self.assertRaises(AttributeError) as caught:
            walk.load_steps(path)
        self.assertIn("defines no STEPS", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
