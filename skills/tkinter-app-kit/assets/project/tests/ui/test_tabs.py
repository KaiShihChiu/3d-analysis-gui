# tkkit-example: file
"""How the tabs behave: what the context bar drives, what a hidden tab does not do, what Cancel
stops, which answer of two loads is kept, and what is built where.

Every window here is the real application on an unseen root (tests/ui/support.py); each test
ends with the check that nothing was raised inside a Tk callback or left in the error log.
"""
import ast
import os
import shutil

from app.ui import app as window_module
from app.ui import tabs as tabs_package
from app.ui import words
from app.ui.jobs import drawing
from tests.data import fixtures
from tests.ui import support
from tkkit.blocks.panels import Panel
from tkkit.blocks.tab import TabBase
from tkkit.testing import harness, layout, scans
from tkkit.widgets.card import Card
from tkkit.widgets.tooltip import ELLIPSIS

TABS = ["data", "explore", "fit", "batch"]
GROUP = "group_02"


class BuiltFromBlocksTest(support.AppCase):

    def test_every_tab_is_a_tabbase_whose_regions_are_probes(self):
        shell = self.open_app()
        self.assertEqual(shell.names(), TABS)
        for name in TABS:
            shell.select(name)
            self.settle(shell)
            tab = shell.tab(name)
            self.assertIsInstance(tab, TabBase)
            probes = tab.probe_widgets()
            named = set(str(w) for w in probes.values())
            regions = tab.frame.winfo_children()
            self.assertTrue(regions, "the tab %r has nothing in it" % name)
            for region in regions:
                self.assertIn(str(region), named, "a region of the tab %r is not in probe_widgets()" % name)
            blocks = [w for w in probes.values() if isinstance(w, (Panel, Card))]
            self.assertTrue(blocks, "the tab %r holds no panel of the kit" % name)
            for widget in probes.values():
                self.assertTrue(widget.winfo_exists())

    def test_the_tabs_states_are_plain_values(self):
        shell = self.open_app()
        for name in TABS:
            shell.select(name)
        self.settle(shell)
        state = shell.test_state()
        self.assertEqual(sorted(state["tab"]), sorted(TABS))
        for name in TABS:
            for key, value in state["tab"][name].items():
                self.assertIsInstance(value, (str, int, float, bool, list, tuple, type(None)),
                                      "%s.%s is not a plain value" % (name, key))


class ContextTest(support.AppCase):

    def open_loaded(self):
        shell = self.open_app(data=fixtures.dataset("small"))
        self.settle(shell)
        for name in TABS:               # every tab built and drawn once
            shell.select(name)
            self.settle(shell)
        return shell

    def test_the_group_of_the_context_bar_drives_every_tab(self):
        truth = fixtures.truth("small")["groups"][GROUP]
        shell = self.open_loaded()
        shell.select("data")
        self.settle(shell)
        shell.context_bar.pick("group", GROUP)          # as the user does, in the bar
        self.settle(shell)
        self.assertEqual(shell.context["group"], GROUP)
        data = self.state(shell, "data")
        self.assertEqual((data["scope"], data["rows"]), (GROUP, truth["n_rows"]))
        self.assertEqual(data["title"], words.rows_title(GROUP))
        shell.select("explore")
        self.settle(shell)
        explore = self.state(shell, "explore")
        self.assertEqual((explore["scope"], explore["scatter"], explore["series"]), (GROUP, "loaded", 1))
        self.assertLessEqual(explore["pairs"], truth["n_labelled"])
        self.assertGreater(explore["pairs"], 0)
        shell.select("fit")
        self.settle(shell)
        fit = self.state(shell, "fit")
        self.assertEqual(fit["scope"], GROUP)
        self.assertIn(words.fit_data_line("loaded", shell.session.store, GROUP, "target")[1],
                      fit["readiness_text"][0])
        self.assertIn("{:,}".format(truth["n_labelled"]), fit["readiness_text"][0])

    def test_a_hidden_tab_does_nothing_until_it_is_shown_and_then_draws_once(self):
        shell = self.open_loaded()
        shell.select("data")
        self.settle(shell)
        hidden = dict((name, shell.tab(name)) for name in ("explore", "fit"))
        before = dict((name, (tab.draw_count, tab.context_count)) for name, tab in hidden.items())
        chart = shell.tab("explore").scatter.chart
        chart_draws = chart.test_state()["draws"]
        shell.set_context("group", GROUP)
        self.settle(shell)
        shell.set_context("group", "group_03")          # two changes missed: heard as one
        self.settle(shell)
        for name, tab in hidden.items():
            self.assertFalse(tab.visible)
            self.assertEqual((tab.draw_count, tab.context_count), before[name],
                             "the hidden tab %r drew or acted on the context" % name)
        self.assertEqual(chart.test_state()["draws"], chart_draws, "a chart of a hidden tab drew")
        self.assertTrue(shell.jobs.idle(), "a hidden tab started a job")
        shell.select("explore")
        self.settle(shell)
        tab = hidden["explore"]
        self.assertFalse(tab.stale)
        self.assertEqual(tab.context_count, before["explore"][1] + 1)
        self.assertGreater(tab.draw_count, before["explore"][0])
        self.assertEqual(self.state(shell, "explore")["scope"], "group_03")
        self.assertGreater(chart.test_state()["draws"], chart_draws)
        self.assertEqual(hidden["fit"].draw_count, before["fit"][0])

    def test_new_data_reaches_a_hidden_tab_only_when_it_is_shown(self):
        shell = self.open_loaded()
        shell.select("data")
        self.settle(shell)
        fit = shell.tab("fit")
        draws = fit.draw_count
        shell.tab("data").test_action("hostile", rows=3000)
        self.settle(shell)
        self.assertEqual(self.state(shell, "data")["rows"], 3000)
        self.assertEqual(fit.draw_count, draws)
        self.assertTrue(fit.stale)
        shell.select("fit")
        self.settle(shell)
        self.assertEqual(self.state(shell, "fit")["features"], 30)

    def test_a_group_that_is_gone_after_a_load_falls_back_to_all_groups(self):
        shell = self.open_loaded()
        shell.set_context("group", GROUP)
        self.settle(shell)
        shell.tab("fit").test_action("hostile", rows=3000)
        self.settle(shell)
        self.assertEqual(shell.context["group"], "*")
        self.assertEqual(self.state(shell, "fit")["scope"], "*")


class LoadingTest(support.AppCase):

    def test_the_button_of_the_data_tab_loads_the_folder_chosen(self):
        truth = fixtures.truth("small")
        shell = self.open_app()
        shell.tab("data").test_action("choose", folder=fixtures.dataset("small"))
        self.settle(shell)
        session = shell.session.test_state()
        self.assertEqual(session["state"], "loaded")
        self.assertEqual(session["refused"], sum(1 for a in truth["awkward"].values() if not a["valid"]))
        data = self.state(shell, "data")
        self.assertEqual(data["panel"], "loaded")
        self.assertEqual(data["rows"], session["rows"])
        self.assertTrue(data["notice"].startswith("3 files not read"), data["notice"])
        self.assertEqual(shell.test_state()["status"]["kind"], "warn")

    def test_a_folder_that_is_not_there_is_said_not_raised(self):
        shell = self.open_app()
        shell.tab("data").test_action("choose", folder=os.path.join(fixtures.dataset("small"), "not here"))
        self.settle(shell)
        data = self.state(shell, "data")
        self.assertEqual((data["panel"], data["data"], data["rows"]), ("error", "error", 0))
        self.assertTrue(shell.session.test_state()["error"])
        self.assertEqual(shell.errors, [], "a wrong folder is the user's news, not a defect in the log")

    def test_a_cancelled_dialog_changes_nothing(self):
        shell = self.open_app()
        shell.dialogs.answer_next("ask_directory", "")
        shell.tab("data").choose_button.invoke()
        self.settle(shell)
        self.assertEqual(shell.session.test_state()["state"], "empty")

    def test_a_superseded_load_never_overwrites_the_newer_one(self):
        small = fixtures.dataset("small")
        one = fixtures.scratch("one-group")
        shutil.copy(fixtures.path("small", "groups/group_03.csv"), os.path.join(one, "only.csv"))
        shell = self.open_app()
        session = shell.session
        session.load(small, hold=True)                  # the older request: kept waiting in its job
        self.wait(shell, lambda: session.test_state()["held"], what="the held load")
        self.assertEqual(self.state(shell, "data")["data"], "loading")
        session.load(one)                               # the newer one; the older goes on and ends later
        self.settle(shell)
        self.assertTrue(shell.jobs.idle())
        state = session.test_state()
        self.assertEqual((state["state"], state["groups"], state["loads"]), ("loaded", 1, 1))
        self.assertEqual(state["rows"], fixtures.truth("small")["groups"]["group_03"]["n_rows"])
        self.assertEqual(self.state(shell, "data")["rows"], state["rows"])
        self.assertEqual(shell.session.store.groups(), ["only"])

    def test_loading_is_shown_and_held_until_released(self):
        shell = self.open_app()
        tab = shell.tab("data")
        tab.test_action("load", folder=fixtures.dataset("small"), hold=True)
        self.wait(shell, lambda: self.state(shell, "data")["busy"], what="the busy words")
        self.pump_some(shell)
        self.assertEqual(self.state(shell, "data")["data"], "loading")
        self.assertFalse(shell.is_idle())
        tab.test_action("release")
        self.settle(shell)
        self.assertEqual(self.state(shell, "data")["panel"], "loaded")
        self.assertFalse(self.state(shell, "data")["busy"])

    def pump_some(self, shell):
        harness.pump(shell.root, 150)


class FitRunTest(support.AppCase):

    def open_fit(self, rows=30000):
        shell = self.open_app()
        shell.select("fit")
        tab = shell.tab("fit")
        tab.test_action("hostile", rows=rows)
        self.settle(shell)
        return shell, tab

    def test_cancel_stops_the_fit_and_says_so(self):
        shell, tab = self.open_fit()
        tab.test_action("run", hold=True)
        self.wait(shell, lambda: self.state(shell, "fit")["run"] == "running", what="the running fit")
        state = self.state(shell, "fit")
        self.assertEqual((state["run_enabled"], state["cancel_enabled"]), (False, True))
        self.assertEqual(state["message"], words.FIT_RUNNING)
        self.assertFalse(shell.is_idle())
        tab.test_action("cancel")
        self.settle(shell)
        state = self.state(shell, "fit")
        self.assertEqual(state["run"], "cancelled")
        self.assertEqual(state["result_line"], words.CANCELLED)
        self.assertEqual((state["pages"], state["message"]), ("empty", words.CANCELLED))
        self.assertEqual((state["informative"], state["table_rows"], state["r2_held"]), ([], 0, None))
        self.assertEqual((state["run_enabled"], state["cancel_enabled"]), (True, False))
        self.assertTrue(shell.jobs.idle(), "a job of the cancelled fit is still running")
        tab.test_action("run")                          # and the next fit runs to its end
        self.settle(shell, 180)
        state = self.state(shell, "fit")
        self.assertEqual((state["run"], state["informative"]), ("done", ["f01", "f02", "f03"]))

    def test_another_group_while_a_fit_runs_cancels_it(self):
        shell, tab = self.open_fit()
        group = shell.session.store.groups()[1]
        tab.test_action("run", hold=True)
        self.wait(shell, lambda: self.state(shell, "fit")["run"] == "running", what="the running fit")
        shell.set_context("group", group)
        self.settle(shell)
        state = self.state(shell, "fit")
        self.assertEqual((state["run"], state["scope"]), ("idle", group))
        self.assertEqual((state["informative"], state["pages"]), ([], "empty"))
        self.assertTrue(shell.jobs.idle())

    def test_a_fit_runs_in_other_processes_and_its_result_is_shown(self):
        shell, tab = self.open_fit()
        names = []
        submit, jmap = shell.jobs.submit, shell.jobs.map

        def seen_submit(fn, *args, **kw):
            names.append((kw.get("kind", "thread"), getattr(fn, "__name__", "")))
            return submit(fn, *args, **kw)

        def seen_map(fn, items, **kw):
            names.append(("process map", getattr(fn, "__name__", "")))
            return jmap(fn, items, **kw)
        shell.jobs.submit, shell.jobs.map = seen_submit, seen_map
        tab.test_action("run")
        self.settle(shell, 180)
        self.assertEqual(names, [("thread", "plan"), ("process map", "fit_block"), ("process", "fit_solve")])
        state = self.state(shell, "fit")
        self.assertEqual((state["run"], state["pages"], state["result_kind"]), ("done", "loaded", "ok"))
        self.assertGreater(state["r2_held"], 0.9)
        self.assertEqual(state["table_rows"], 30)
        result = tab._result                            # rows without a fitted feature's value sit out,
        self.assertLess(result["n_used"], result["n_labelled"])         # and the summary says how many
        self.assertTrue(state["summary"][0].startswith("{:,} of {:,} rows with target used".format(
            result["n_used"], result["n_labelled"])), state["summary"][0])
        for key in ("weights", "residuals", "table", "predicted"):
            tab.test_action("page", key=key)
            self.settle(shell)
            self.assertEqual(self.state(shell, "fit")["page"], key)
            if key == "table":
                drawn = tab.table.test_state()["visible"]
                self.assertGreater(len(drawn), 3)
                self.assertEqual([text for row in drawn for text in row[1:4] if ELLIPSIS in text], [],
                                 "a number of the weights table is cut")

    def test_a_fit_that_cannot_be_made_says_why(self):
        shell = self.open_app(data=fixtures.dataset("small"))
        shell.select("fit")
        self.settle(shell)
        shell.set_context("group", "deep")              # six rows for eight features
        self.settle(shell)
        tab = shell.tab("fit")
        tab.test_action("run")
        self.settle(shell, 120)
        state = self.state(shell, "fit")
        self.assertEqual((state["run"], state["pages"], state["result_kind"]), ("error", "error", "error"))
        self.assertIn("Too few rows", state["message"])
        self.assertEqual(shell.errors, [])
        tab.test_action("set", features=[])
        self.settle(shell)
        state = self.state(shell, "fit")
        self.assertEqual((state["ready"], state["run_enabled"], state["readiness"][-1]), (False, False, "error"))


class _NeverCancelled(object):
    """What a job is handed, for a call of the job's function in a test."""

    def check(self):
        pass


class SamplingTest(support.AppCase):

    def test_the_points_drawn_are_shared_between_the_series(self):
        """With more points than the scatter should draw the job hands it a sample (the kit's
        `sample_series`): exactly as many as may be drawn, every series its share by its size, a
        group of a few rows whole, and the chart says "showing N of M" itself."""
        shell = self.open_app(data=fixtures.dataset("real"))
        shell.select("explore")
        self.settle(shell, 120)
        tab = shell.tab("explore")
        chart, want, whole = tab.scatter.chart, tab._request(), tab._data
        had = dict((s.name, len(s.x)) for s in whole["series"])
        self.assertEqual((whole["drawn"], whole["pairs"]), (sum(had.values()), sum(had.values())))
        self.assertIsNone(chart.sampled(), "every point is drawn and the chart says a sample is")
        self.assertEqual([t.text for t in chart.layout().texts if "showing" in t.text], [])

        most = whole["pairs"] // 3
        kept, drawing.SCATTER_MAX = drawing.SCATTER_MAX, most
        self.addCleanup(setattr, drawing, "SCATTER_MAX", kept)
        data = drawing.explore(_NeverCancelled(), *want)
        got = dict((s.name, len(s.x)) for s in data["series"])
        self.assertEqual((data["drawn"], data["pairs"], sum(got.values())), (most, whole["pairs"], most))
        self.assertEqual(sorted(got), sorted(had), "a series with a point is always drawn")
        small = [name for name in had if had[name] * 64 <= max(had.values())]
        self.assertTrue(small, "the case needs a group of a few rows")
        self.assertEqual([(n, got[n]) for n in small], [(n, had[n]) for n in small], "a small series lost points")
        first, second = sorted(had, key=lambda name: -had[name])[:2]
        self.assertLess(got[first], had[first])
        self.assertAlmostEqual(got[first] / float(got[second]), had[first] / float(had[second]), delta=0.05)

        tab._drawn(want, data)                  # the answer arrives as a job's does
        self.settle(shell)
        self.assertEqual(chart.sampled(), (most, whole["pairs"]))
        said = "showing {:,} of {:,}".format(most, whole["pairs"])
        self.assertEqual([t.text for t in chart.layout().texts if "showing" in t.text], [said])
        self.assertEqual(self.state(shell, "explore")["drawn"], most)
        self.assertEqual(shell.errors, [])

    def test_groups_of_a_few_rows_are_drawn_beside_groups_of_thousands(self):
        """More than a thousand points make the chart paint an image, its dense groups shaded by
        their density (the kit's own shading, no longer switched off here); a group of three rows
        among them is drawn too, and over them: its points are seen in its own colour."""
        truth = fixtures.truth("real")
        shell = self.open_app(data=fixtures.dataset("real"))
        shell.select("explore")
        self.settle(shell, 120)
        state = self.state(shell, "explore")
        self.assertEqual((state["scope"], state["scatter"]), ("*", "loaded"))
        self.assertGreater(state["series"], len(truth["groups"]), "no small group is among the series")
        self.assertGreater(state["drawn"], 1000)
        tab = shell.tab("explore")
        chart = tab.scatter.chart
        self.assertTrue(chart.rastered, "the case this test is for needs the chart's image path")
        self.assertTrue(chart.test_state()["mark_draws"])
        self.assertEqual(shell.errors, [])
        self.assertTrue(chart.style.density_shade and chart.layout().shaded, "the shading is on")
        series = tab._data["series"]
        largest = max(len(s.x) for s in series)
        small = [i for i, s in enumerate(series) if len(s.x) * 64 <= largest]
        self.assertTrue(small and len(small) < len(series), "groups of a few rows beside groups of thousands")
        own = set(tuple(int(chart.style.series_color(i)[k:k + 2], 16) for k in (1, 3, 5)) for i in small)
        image = chart.find_withtag("marks")[0]
        left, top = chart.coords(image)
        buried = []
        for i in small:                 # the awkward files hold some rows twice: one of the small groups shows
            name, xs, ys = series[i].name, series[i].x, series[i].y
            for x, y in zip(xs, ys):
                px, py = chart.to_pixel(x, y)
                got = chart.tk.call(chart.itemcget(image, "image"), "get", int(round(px - left)), int(round(py - top)))
                if tuple(int(v) for v in (got.split() if isinstance(got, str) else got))[:3] not in own:
                    buried.append((name, x, y, got))
        self.assertEqual(buried, [], "a point of a small group lies under a large group")


class WrittenInOnePlaceTest(support.AppCase):

    def sources(self):
        folder = os.path.dirname(os.path.abspath(tabs_package.__file__))
        files = [os.path.join(folder, name) for name in sorted(os.listdir(folder)) if name.endswith(".py")]
        return files + [os.path.abspath(window_module.__file__)]

    def test_no_tab_builds_a_sentence_itself(self):
        """Every text built from data comes from the words module: the tabs and the window format
        nothing (a probe's name, built in `probe_widgets`, is not a text anybody reads)."""
        found = []
        for path in self.sources():
            with open(path, encoding="utf-8") as fh:
                tree = ast.parse(fh.read())
            skip = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.FunctionDef) and node.name == "probe_widgets":
                    skip.update(id(n) for n in ast.walk(node))
            for node in ast.walk(tree):
                if id(node) in skip:
                    continue
                built = (isinstance(node, ast.JoinedStr)
                         or (isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod)
                             and isinstance(node.left, ast.Str))
                         or (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                             and node.func.attr == "format" and isinstance(node.func.value, ast.Str)))
                if built:
                    found.append("%s:%d" % (os.path.basename(path), node.lineno))
        self.assertEqual(found, [], "a text is built outside the words module")

    def test_the_application_holds_no_size_colour_or_font_of_its_own(self):
        package = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(tabs_package.__file__))))
        found = []
        root = os.path.dirname(package)
        local = [n for n in os.listdir(root) if os.path.isdir(os.path.join(root, n)) and not n.startswith((".", "_"))]
        for path in scans.python_files(package):
            for f in scans.scan_file(path, kind="product", local=local):
                found.append(scans.format_finding(f))
        self.assertEqual(found, [])

    def test_the_longest_names_stay_inside_their_rooms(self):
        shell = self.open_app()
        root = shell.root
        size = (root.winfo_width(), root.winfo_height())
        shell.tab("data").test_action("hostile", rows=3000)
        self.settle(shell)
        group = shell.session.store.groups()[0]
        self.assertGreater(len(group), 60)
        shell.set_context("group", group)
        for name in TABS:
            shell.select(name)
            self.settle(shell)
            widgets = shell.probe_widgets()
            self.assertEqual(layout.overflow(widgets), [], "the long name pushed something out in %r" % name)
            self.assertEqual(layout.cut_texts(widgets), [])
            if name == "data":                          # a name is cut by its column, a number never
                drawn = shell.tab("data").panel.table.test_state()["visible"]
                self.assertGreater(len(drawn), 3)
                self.assertEqual([text for row in drawn for text in row[3:] if ELLIPSIS in text], [],
                                 "a number of the data table is cut")
        self.assertEqual((root.winfo_width(), root.winfo_height()), size, "the window grew with a name")
        self.assertLessEqual(root.winfo_reqwidth(), size[0], "the window asks for more room than it has")
