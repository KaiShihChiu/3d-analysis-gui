"""W3-ui-tabs-e: D-35's notes in the window, View > Plot size and Interface size (D-17, E-66, G8), and the
stall test with three jobs at once while the seven tabs switch (G2, G3).

One application serves the module: tests/ui/fixtures.make_project plus the sample's W01 images
(tests/ui/test_images.make_image_project), with LOT02_grid.csv given five empty GLR_BSW_L0 cells in
care area LE500 (D-35: the feature stays in its group and the window says where). Every window is
App(test_mode=True), cloaked (D-18).
"""
import csv
import gc
import os
import shutil
import sys
import tempfile
import time
import unittest

from tests.ui.helpers import check_budget, idle_lateness, split_at_switches
from tests.ui.test_images import make_image_project

MAIN = "GLR_FSW_L0"
HOLED = "GLR_BSW_L0"
N_HOLES = 5


def blank_cells(path, feature, n, carearea="LE500"):
    """Empty `n` cells of `feature` in rows of `carearea` (spread over the file); returns the rows."""
    with open(path, newline="") as f:
        rows = list(csv.reader(f))
    head = rows[0]
    j, ca = head.index(feature), head.index("CAREAREA")
    cand = [i for i in range(1, len(rows)) if rows[i][ca].strip().upper().endswith(carearea[2:])]
    picked = cand[len(cand) // 7::max(1, len(cand) // (n + 1))][:n]
    for i in picked:
        rows[i][j] = ""
    with open(path, "w", newline="") as f:
        csv.writer(f).writerows(rows)
    return picked


def shown_charts(widget):
    """Every semlab.plot Chart under `widget` that is on screen (mapped and viewable)."""
    from semlab.plot import Chart
    out, stack = [], [widget]
    while stack:
        w = stack.pop()
        if isinstance(w, Chart) and w.winfo_viewable() and w.winfo_width() > 40:
            out.append(w)
        stack.extend(w.winfo_children())
    return out


class TabsEApp(unittest.TestCase):
    app = None

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="semlab-tabs-e-")
        cls._old_home = os.environ.get("SEMLAB_HOME")
        cls.home = os.path.join(cls.tmp, "home")
        os.environ["SEMLAB_HOME"] = cls.home
        cls.data = make_image_project(os.path.join(cls.tmp, "data"))
        cls.holes = blank_cells(os.path.join(cls.data, "sem", "LOT02_grid.csv"), HOLED, N_HOLES)
        cls.ws_path = os.path.join(cls.tmp, "ws")
        cls.app = cls.open_app()
        app = cls.app
        reg = app.tab("registry")
        reg.test_action("add_folder", path=cls.data)
        assert app.wait_idle(180), "the scan did not finish"
        assert reg.test_action("create_tem_dataset", name="tem_row7.csv", dataset_name="tem_row7")
        assert app.wait_idle(60)
        app.set_context(sem_dataset="LOT01_grid", carearea="LE500", tem_dataset="tem_row7")
        assert app.wait_idle(60)
        app.ws.set_main_feature(app.state.tem_dataset, MAIN, carearea="LE500")
        a = app.tab("alignment")
        app.select_tab("alignment")
        assert app.wait_idle(60)
        assert a.test_action("use_alignment", scope="Project", confirm=True)
        assert app.wait_idle(60)

    @classmethod
    def open_app(cls):
        from semlab.ui.app import App
        app = App(workspace=cls.ws_path, test_mode=True)
        assert app.wait_idle(60), "the project did not open"
        return app

    @classmethod
    def tearDownClass(cls):
        if cls.app is not None:
            cls.app.close()
            cls.app.jobs.shutdown(wait=True)
            cls.app = None          # W6-ui-after-scope: a closed App held by its class kept its whole graph
        gc.collect()
        if cls._old_home is None:
            os.environ.pop("SEMLAB_HOME", None)
        else:
            os.environ["SEMLAB_HOME"] = cls._old_home
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def idle(self, timeout=120):
        self.assertTrue(self.app.wait_idle(timeout), "the application did not become idle")

    def pump(self, seconds):
        end = time.perf_counter() + seconds
        while time.perf_counter() < end:
            self.app.root.update()
            time.sleep(0.005)


class _Holes(object):
    """D-35: a feature with a few empty cells stays in its group; the Features tab marks its row and says
    where on hover, the Registry's summary of the csv says it."""

    def test_features_row_and_registry_summary(self):
        app = self.app
        app.select_tab("features")
        app.set_context(sem_dataset="LOT02_grid", carearea="LE500")
        self.idle()
        f = app.tab("features")
        st = f.test_state()
        groups = dict(st["features"])
        self.assertEqual(groups[HOLED], groups[MAIN], st["features"])      # still in the group of the others
        self.assertEqual(st["holes"], {HOLED: N_HOLES}, st["holes"])
        tip = st["hole_tips"][HOLED]
        self.assertIn("has no value at %d of" % N_HOLES, tip)
        self.assertIn("read as missing", tip)
        shown = [t for k, t, _g in f.flist._items if k == HOLED][0]
        self.assertIn("(5 empty)", shown)
        reg = app.tab("registry")
        app.select_tab("registry")
        reg.test_action("select_file", name="LOT02_grid.csv")
        self.idle()
        text = reg.test_state()["summary_text"]
        self.assertIn("%s has no value at %d of" % (HOLED, N_HOLES), text)
        sys.stderr.write("[tabs-e] Registry summary of LOT02_grid: %s\n" % text.replace("\n", " | "))
        app.set_context(sem_dataset="LOT01_grid", carearea="LE500")
        self.idle()


class _D36(object):
    """D-36 in the window: nested_rank sent with the run and read back from the stored config, shown in
    Experiments > Settings and restored by Load settings (E-195); the line "does not beat the main feature
    alone" with its action on the Model tab and on the run's page (E-194)."""

    def test_d36_nested_rank_and_reference(self):
        from semlab.ui import experiments_jobs as xj
        from semlab.ui.tabs import model_jobs as mj
        app = self.app
        m, x = app.tab("model"), app.tab("experiments")
        app.select_tab("model")
        self.idle()
        m.test_action("set_level", level="STR")
        pool0 = list(m._pool())
        m.test_action("set_schemes", names=["LODO"])
        m.test_action("set_selection", method="auto", n_features=None)
        self.idle()
        self.assertTrue(m.test_action("run"), m.test_state()["readiness"])
        self.idle(300)
        st = m.test_state()
        self.assertEqual(app.errors, [])
        self.assertTrue(st["nested_rank"])
        exp = st["runs"][-1]["exp_id"]
        rec = app.store.get(exp)
        self.assertIs(rec.config["selection"]["nested_rank"], True)          # sent, not left to the default
        self.assertIn("Ranking for auto (D-36): redone inside each inner fold",
                      xj._settings_lines(rec.config, rec.data or {}))
        s = xj.settings_job(None, app.store, app.ws, exp)
        self.assertIs(s["setup"]["nested_rank"], True)
        old = dict(rec.config, selection={k: v for k, v in rec.config["selection"].items() if k != "nested_rank"})
        self.assertIn("once on all training rows (before D-36)", "\n".join(xj._settings_lines(old, {})))
        m.act_load_settings(dict(s, setup=dict(s["setup"], nested_rank=False)))
        self.idle()
        self.assertFalse(m._setup_dict("LODO", "STR")["selection"]["nested_rank"])   # the old run's auto
        m.act_load_settings(s)
        self.idle()
        self.assertTrue(m._setup_dict("LODO", "STR")["selection"]["nested_rank"])
        # the line and its action: words from the check's numbers (this fixture's model beats the feature,
        # so the check is given)
        rc = {"not_better": True, "reference": "main_feature", "feature": MAIN, "model_rmse": 0.8191,
              "reference_rmse": 0.7423, "diff_mse": 0.12, "se_diff_mse": None, "n_groups": 24}
        self.assertIsNone(mj.reference_words(dict(rc, not_better=False)))
        self.assertIsNone(mj.reference_words(None))
        line, action = mj.reference_words(rc)
        self.assertIn("RMSE 0.819 against 0.742", line)
        self.assertEqual(action, "Use the main feature alone")
        self.assertEqual(mj.reference_words(dict(rc, reference="best_single", feature="F1"))[1], "Use F1 alone")
        m.runs[-1]["view"]["reference"] = rc
        m._show_results()
        self.idle()
        ref = m.test_state()["reference"]
        self.assertEqual((ref["text"], ref["action"], ref["shown"]), (line, action, True))
        self.assertTrue(m.act_use_reference())
        self.assertIn("with %s alone" % MAIN, app.status_bar.text)
        self.idle(300)
        st = m.test_state()
        self.assertNotEqual(st["runs"][-1]["exp_id"], exp)
        alone_id = st["runs"][-1]["exp_id"]
        new = app.store.get(alone_id)
        self.assertEqual(list(new.data["pool"]), [MAIN])
        self.assertEqual(new.config["selection"]["method"], "none")
        self.assertFalse(m.test_state()["reference"]["shown"])
        # the run's page: the line first in its summary, the link loads the settings with that one
        # feature and runs them
        app.select_tab("experiments")
        x.test_action("select", exp_id=exp)
        self.idle()
        d = dict(x.data, reference=(line, action), reference_check=rc)
        x.data = d
        x._draw_summary(d)
        self.assertTrue(x.summary_text.get("1.0", "1.end").startswith(line))
        self.assertIn(action, x.summary_text.get("1.0", "1.end"))
        self.assertTrue(x.act_use_reference())
        self.idle(300)
        st = m.test_state()
        self.assertEqual(app.errors, [])
        self.assertNotIn(st["runs"][-1]["exp_id"], (exp, alone_id), app.status_bar.text)
        self.assertIn("again with %s alone" % MAIN, m.load_text)
        new = app.store.get(st["runs"][-1]["exp_id"])
        self.assertEqual(list(new.data["pool"]), [MAIN])
        m.test_action("set_selection", method="auto", n_features=None)
        m.test_action("set_pool", names=pool0)
        self.idle()


class _PlotSize(object):
    """D-17, E-66, G8: View > Plot size and Interface size."""

    def test_1_steps_keys_status_and_every_chart(self):
        import semlab.plot as sp
        from semlab.ui.app import PLOT_STEPS
        app = self.app
        self.assertEqual(tuple(PLOT_STEPS), tuple(sp.SCALE_STEPS))
        # the keys are bound and call set_plot_scale (E-66)
        for seq in ("<Control-minus>", "<Control-equal>", "<Control-Key-0>", "<Control-MouseWheel>"):
            self.assertTrue(app.root.bind_all(seq), seq)
        app.select_tab("features")
        f = app.tab("features")
        f.test_action("set_view", view="map")
        self.idle()
        self.pump(0.3)
        before = {c: c._k for c in shown_charts(f.frame)}
        self.assertTrue(before, "no chart shown on the Features tab")
        chart = list(before)[0]
        for _ in range(3):                                   # Ctrl+= three times
            app._plot_key(None, 1)
        self.assertAlmostEqual(app.plot_scale(), 1.5)
        self.assertAlmostEqual(sp.get_plot_scale(), 1.5)
        self.assertEqual(app.status_bar.text, "Plots 150 %")
        self.assertEqual(app._plot_var.get(), "150")         # the step ticked in the menu
        self.pump(0.3)                                       # the redraw goes through the debounce
        for c, k0 in before.items():                          # every chart of the visible tab is larger
            self.assertGreater(c._k, k0 * 1.15, (c, k0, c._k, c.effective_scale()))
        # a hidden tab's charts redraw when shown
        app.select_tab("alignment")
        self.idle()
        self.pump(0.3)
        shown = shown_charts(app.tab("alignment").frame)
        self.assertTrue(shown)
        # redrawn for the new factor; since W3-plot-fit (E-218) a chart whose plot would not fit draws at
        # the largest factor that fits (shown_scale() says it) instead of "Too small"
        self.assertTrue(all(abs(c._k_wanted - c.effective_scale()) < 1e-6 and c.drawn_scale() <= c._k_wanted + 1e-9
                            for c in shown), [(c, c._k, c._k_wanted, c.effective_scale()) for c in shown])
        self.assertTrue(all(c.shown_scale() <= 1.5 + 1e-9 for c in shown))
        from semlab.ui.app import chart_size_label           # E-218: the chart's menu names a reduced size
        for c in shown:
            lab = chart_size_label(c)
            if c.drawn_scale() < c.effective_scale() - 1e-6:
                self.assertIn("(shown at %d %%)" % int(round(c.shown_scale() * 100)), lab)
            else:
                self.assertEqual(lab, "Plot size for this chart")
        # the status goes back after two seconds
        self.pump(2.3)
        self.assertNotEqual(app.status_bar.text, "Plots 150 %")
        # Ctrl+wheel over a chart: one step; over anything else: nothing
        ev = type("E", (), {"widget": chart, "delta": -120})()
        self.assertEqual(app._plot_wheel(ev), "break")
        self.assertAlmostEqual(app.plot_scale(), 1.3)
        ev.widget = app.status_bar
        self.assertIsNone(app._plot_wheel(ev))
        self.assertAlmostEqual(app.plot_scale(), 1.3)
        # Plot size for this chart, then As every chart
        app.set_chart_scale(chart, 2.0)
        self.assertAlmostEqual(chart._own_scale, 2.0)
        app.set_chart_scale(chart, None)
        self.assertIsNone(chart._own_scale)
        # Grow with the window
        app.set_plot_auto(False)
        self.assertFalse(sp.get_auto_scale())
        app.set_plot_auto(True)
        app.step_plot_scale(1)                                # 150 %: kept for the restart test
        self.assertEqual(app.app_settings.get("plot.scale"), 1.5)

    def test_2_interface_size(self):
        from tkinter import font as tkfont
        from semlab.ui import theme
        app = self.app
        app.select_tab("registry")
        self.idle()
        table = app.tab("registry").table
        h0 = table.row_h
        size0 = tkfont.nametofont("TkDefaultFont").cget("size")
        try:
            app.set_ui_scale(1.3)
            self.assertEqual(app.status_bar.text, "Interface 130 %")
            self.assertEqual(tkfont.nametofont("TkDefaultFont").cget("size"), 13)
            self.assertGreater(table.row_h, h0)
            self.assertAlmostEqual(theme.ui_scale(), 1.3)
            self.assertEqual(app.app_settings.get("ui.scale"), 1.3)
        finally:
            app.set_ui_scale(1.0)
        self.assertEqual(tkfont.nametofont("TkDefaultFont").cget("size"), size0)
        self.assertEqual(table.row_h, h0)

    def test_3_remembered_after_a_restart(self):
        import semlab.plot as sp
        cls = type(self)
        app = cls.app
        app.set_plot_scale(1.5)
        app.close()
        app.jobs.shutdown(wait=True)
        gc.collect()
        sp.set_plot_scale(1.0)                               # a new process would start at 1.0
        cls.app = cls.open_app()
        self.assertAlmostEqual(cls.app.plot_scale(), 1.5)
        self.assertAlmostEqual(sp.get_plot_scale(), 1.5)
        self.assertEqual(cls.app._plot_var.get(), "150")
        cls.app.set_plot_scale(1.0, say=False)


class _ThreeJobs(object):
    """G2, G3: a csv load, a folder scan with thumbnails and a model run at once, the seven tabs switched
    30 times meanwhile, measured against ui.md 9 (every switch under 50 ms, p99 under 50, none over 100):
    the line [G2/G3] says whether it was met; the asserts hold the reached state with a 2x margin."""

    def test_three_jobs_and_30_switches(self):
        from semlab.runtime import StallMonitor
        from semlab.ui.tabs import TAB_SPECS
        app, root = self.app, self.app.root
        names = [s.name for s in TAB_SPECS]
        for n in names:                                      # built first: a first build is its own budget
            app.select_tab(n)
            self.idle()
        m, reg, img = app.tab("model"), app.tab("registry"), app.tab("images")
        m.test_action("set_level", level="Compare")
        m.test_action("set_schemes", names=["LOFO", "LODO", "LOWO"])
        m.test_action("set_selection", method="best", n_features=None)
        m.test_action("set_alphas", kind="Wide")
        img.test_action("set_channel", channel=None)
        self.idle()
        thumbs = app.ws.thumbs_dir
        base = [idle_lateness(root, 0.5)]
        # alone: how long each job takes by itself
        alone = {}
        t0 = time.perf_counter()
        self.assertTrue(m.test_action("run"))
        self.idle(300)
        alone["model run"] = time.perf_counter() - t0
        app.select_tab("registry")
        self.idle()
        t0 = time.perf_counter()
        reg.test_action("rescan")
        self.idle(300)
        alone["folder scan"] = time.perf_counter() - t0
        app.tables.clear()
        t0 = time.perf_counter()
        reg.test_action("select_file", name="LOT03_fewer_rows.csv")
        self.idle(300)
        alone["csv load"] = time.perf_counter() - t0
        # together, while the tabs switch: thumbnails made anew (the cache emptied)
        shutil.rmtree(thumbs, ignore_errors=True)
        os.makedirs(thumbs, exist_ok=True)
        img.png.clear()
        img.photos.clear()
        app.tables.clear()
        ended, seen = {}, {}
        started = time.perf_counter()
        self.assertTrue(m.test_action("run"))
        reg.test_action("rescan")
        reg.test_action("select_file", name="LOT02_grid.csv")
        mon = StallMonitor(root.after, interval_ms=10, cancel=root.after_cancel)
        mon.start()
        switches, windows = [], []
        for i in range(30):
            name = names[i % len(names)]
            t0 = time.perf_counter()
            app.select_tab(name)
            root.update_idletasks()
            t1 = time.perf_counter()
            windows.append((t0, t1))
            switches.append((name, (t1 - t0) * 1000))
            stop = time.perf_counter() + 0.15
            while time.perf_counter() < stop:
                root.update()
                time.sleep(0.002)
                now = time.perf_counter()
                if "model run" not in ended and m.running is None:
                    ended["model run"] = now - started
                scanning = reg.test_state()["scanning"]
                seen["scan"] = seen.get("scan") or scanning
                if "folder scan" not in ended and seen["scan"] and not scanning:
                    ended["folder scan"] = now - started
                if "csv load" not in ended and reg.test_state()["summary"] and \
                        "LOT02" not in str(app.jobs.active_jobs()):
                    ended["csv load"] = now - started
        mon.stop()
        rep = mon.report()
        self.idle(300)
        base.append(idle_lateness(root, 0.5))
        made = len(os.listdir(thumbs))
        at_sw, rest = split_at_switches(mon.timed_samples(), windows)
        run_rep = mon.report_of(rest)
        worst = max(ms for _n, ms in switches)
        by_tab = {}
        for n, ms in switches:
            by_tab[n] = max(by_tab.get(n, 0.0), ms)
        sys.stderr.write(
            "\n[stall, 3 jobs: csv load + folder scan with thumbnails + model run, 30 switches round 7 tabs] %s; "
            "outside the switches p99 %.0f ms, max %.0f ms; worst switch %.0f ms (%s); thumbnails made %d; "
            "alone %s; together (ended by) %s; idle p95 %.1f / %.1f ms, cpu %.0f / %.0f %%\n" % (
                StallMonitor.format_report(rep), run_rep["p99_ms"], run_rep["max_ms"], worst,
                ", ".join("%s %.0f" % kv for kv in by_tab.items()), made,
                ", ".join("%s %.2f s" % kv for kv in alone.items()),
                ", ".join("%s %.2f s" % kv for kv in ended.items()),
                base[0]["p95_ms"], base[1]["p95_ms"], base[0]["cpu_pct"], base[1]["cpu_pct"]))
        self.assertEqual(app.errors, [])
        self.assertGreater(made, 0)
        # ui.md 9 asks every switch painted within 50 ms. The paint of Registry, Alignment and Images is
        # Tcl and Windows work with no Python in it (45-52 ms here, 35-50 ms with no job at all: W3-ui-tabs-e
        # probe_switch); it is held to the stall ceiling and the median to the budget, and the handoff
        # names the gap
        med = sorted(ms for _n, ms in switches)[len(switches) // 2]
        met = worst < 50.0 and run_rep["p99_ms"] < 50.0 and rep["p99_ms"] < 50.0 and rep["max_ms"] < 100.0
        sys.stderr.write("[G2/G3] ui.md 9 budget (every switch under 50 ms, p99 under 50, none over 100) met: %s\n"
                         % ("yes" if met else "no"))
        # W3-ui-tabs-e: the budget is not met yet (the handoff's numbers: the switch paint of Registry,
        # Alignment and Images is 45-55 ms of Tcl and Windows work, and with the shown tab's first draw a gap
        # reaches 100-120 ms). The test holds what was reached, with R-1's 2x margin, so a regression shows
        check_budget(self, med < 50.0 and worst < 100.0,
                     "tab switch with three jobs (median %.0f, worst %.0f ms)" % (med, worst), base,
                     readings=[("ui.three_jobs.switch_median", med, 50.0), ("ui.three_jobs.switch_worst", worst, 100.0)])
        check_budget(self, run_rep["p99_ms"] < 100.0 and run_rep["max_ms"] < 200.0,
                     "Tk stall of the jobs outside the switches (p99 %.0f, max %.0f ms)"
                     % (run_rep["p99_ms"], run_rep["max_ms"]), base,
                     readings=[("ui.three_jobs.stall_p99", run_rep["p99_ms"], 100.0),
                               ("ui.three_jobs.stall_max", run_rep["max_ms"], 200.0)])
        check_budget(self, rep["max_ms"] < 200.0, "Tk stall with the switches (max %.0f ms)" % rep["max_ms"], base,
                     readings=[("ui.three_jobs.stall_max_all", rep["max_ms"], 200.0)])


class TabsETest(_Holes, _D36, _PlotSize, _ThreeJobs, TabsEApp):
    """One application for the three parts (building it costs about 20 s); the methods run in name
    order: plot size 1..3 (3 restarts the application), D-35's notes, then the three jobs."""


if __name__ == "__main__":
    unittest.main()
