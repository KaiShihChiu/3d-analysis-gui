"""W6-ui-scope-rows (decision D-48; ui.md 2 "Rows"; contracts 1.6 "Changed by decision D-48") on qa's `by_dataset`
fixture: six csv W01_LE ... W06_LE, RECIPE A / B (A on dies of index 2, 5, 8, ...), TOOL one value per csv; care
area 500 holds 10,592 rows a csv, RECIPE A 3,310 (tools/synth/by_dataset.py, truth.json).

Checked here: the Rows control in the top bar after Care area ("all", the condition cut to fit, "no row: ..." in the
error colour; the tooltip with the rows kept); its list ("in n csv" beside each value; a column constant inside every
csv says that a value picks whole csv); every tab reads the kept rows (Features, Alignment, Model) and says a
condition that keeps no row in its empty state with "Change rows..."; an alignment found under another condition is
marked with both conditions and searched again only on a click; a change of the condition repaints the open tab
within the budgets of a care-area change (ui.md 9); the five controls of the bar at 1280x775, 96 and 120 dpi. One
App(test_mode=True) serves the module, cloaked (D-18).
"""
import gc
import os
import shutil
import sys
import tempfile
import time
import unittest

from tests.ui.helpers import check_budget, idle_lateness

CA = "500"
MAIN = "GLR_FSW_L0"
A = {"RECIPE": ["A"]}


class ScopeRowsApp(unittest.TestCase):
    app = None

    @classmethod
    def setUpClass(cls):
        from tools.synth.generate import make_fixtures
        cls.tmp = tempfile.mkdtemp(prefix="semlab-scope-rows-")
        cls._old_home = os.environ.get("SEMLAB_HOME")
        os.environ["SEMLAB_HOME"] = os.path.join(cls.tmp, "home")
        cls.data = os.path.join(cls.tmp, "data")
        make_fixtures(cls.data, preset="by_dataset", seed=7)
        from semlab.ui.app import App
        cls.app = app = App(workspace=os.path.join(cls.tmp, "ws"), test_mode=True)
        assert app.wait_idle(60), "the project did not open"
        reg = app.tab("registry")
        reg.test_action("add_folder", path=os.path.join(cls.data, "sem"))
        assert app.wait_idle(180), "the scan did not finish"
        reg.test_action("add_folder", path=os.path.join(cls.data, "tem"))
        assert app.wait_idle(180), "the scan did not finish"
        assert reg.test_action("create_tem_dataset", name="with_dataset.csv", dataset_name="tem_ds")
        assert app.wait_idle(120)
        app.set_context(sem_dataset="All SEM csv", tem_dataset="tem_ds", carearea=CA)
        assert app.wait_idle(240)
        app.ws.set_main_feature(app.state.tem_dataset, MAIN, carearea=CA)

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

    def idle(self, timeout=240):
        self.assertTrue(self.app.wait_idle(timeout), "the application did not become idle")

    def rows(self, where):
        self.app.scope.test_action("apply", where=where)
        self.idle()
        return self.app.scope.page_state()

    def tearDown(self):
        if self.app is not None and self.app.scope.where():
            self.rows({})

    # ------------------------------------------------------------------ the control and its list
    def test_1_the_control_sits_after_care_area_and_says_the_condition(self):
        app = self.app
        self.assertEqual(app.context_bar.item_keys(), ["sem_dataset", "wafer", "carearea", "where", "tem_dataset"])
        sc = app.scope.page_state()
        self.assertEqual((sc["text"], sc["style"], sc["where"]), ("all", "Rows.TButton", {}))
        self.assertIn("every row of the SEM data is kept", sc["tip"])
        sc = self.rows(A)
        self.assertEqual((sc["text"], sc["style"], sc["where"]), ("RECIPE = A", "RowsOn.TButton", A))
        self.assertEqual(sc["counts"], {"kept": 19860, "total": 63552, "exact": True, "where": A})
        self.assertIn("Rows kept in every tab (Features, Alignment, Model, Predict): RECIPE = A", sc["tip"])
        self.assertIn("19,860 of 63,552 rows", sc["tip"])
        self.assertEqual(app.state.get("where"), A)
        self.assertEqual(app.settings.get("context.where"), {str(app.state.sem_dataset): A})
        # the condition belongs to the SEM data: another csv keeps every row until it is given one
        app.set_context(sem_dataset="W01_LE")
        self.idle()
        self.assertEqual(app.scope.page_state()["text"], "all")
        app.set_context(sem_dataset="All SEM csv", tem_dataset="tem_ds", carearea=CA)
        self.idle()
        self.assertEqual(app.scope.page_state()["where"], A)

    def test_2_the_list_says_in_n_csv_and_what_a_constant_column_picks(self):
        sc = self.app.scope
        sc.test_action("open", show=True)
        self.idle(60)
        st = sc.page_state()
        self.assertTrue(st["open"])
        self.assertEqual(st["columns"], ["RECIPE", "NOTE", "TOOL"])
        self.assertEqual(st["values"], [("B", 43692), ("A", 19860)])
        self.assertEqual(st["csv"], {"B": 6, "A": 6})
        self.assertEqual(st["note"], "")
        sc.test_action("column", column="TOOL")
        self.idle(60)
        st = sc.page_state()
        self.assertEqual(sorted(st["csv"].values()), [1] * 6)
        self.assertTrue(st["note"].startswith("TOOL holds one value in each csv: picking a value picks whole csv"),
                        st["note"])
        sc.test_action("check", values=[st["values"][0][0]])
        self.assertTrue(sc.page_state()["draft"].startswith("Keeps the rows where TOOL = "))
        sc.test_action("open", show=False)
        self.assertEqual(sc.page_state()["where"], {})          # closing applies nothing

    # ------------------------------------------------------------------ every tab reads the kept rows
    def test_3_every_tab_reads_the_rows_kept(self):
        app = self.app
        self.rows(A)
        app.select_tab("features")
        self.idle()
        f = app.tab("features").test_state()
        self.assertEqual((f["table_where"], f["table_rows"], f["no_rows"]), (A, 19860, ""))
        app.select_tab("alignment")
        self.idle()
        a = app.tab("alignment").test_state()
        self.assertEqual((a["table_where"], a["no_rows"]), (A, ""))
        app.select_tab("model")
        self.idle()
        m = app.tab("model")
        st = m.test_state()
        self.assertEqual(st["where"], A)
        self.assertEqual(st["rows_line"], "Rows: RECIPE = A (19,860 of 63,552 rows)")
        self.assertEqual(sorted(set(m.prep.df["RECIPE"].astype(str))), ["A"])
        # every row again: each tab reads every row when it is shown
        self.rows({})
        app.select_tab("features")
        self.idle()
        f = app.tab("features").test_state()
        self.assertEqual((f["table_where"], f["table_rows"]), ({}, 63552))

    def test_4_a_condition_that_keeps_no_row_is_said_in_the_bar_and_every_tab(self):
        app = self.app
        sc = self.rows({"TOOL": ["NOPE"]})
        self.assertTrue(sc["text"].startswith("no row: "), sc["text"])
        self.assertEqual((sc["style"], sc["none"]), ("RowsNone.TButton", True))
        self.assertIn("keeps no row", sc["tip"])
        for name in ("features", "alignment"):
            app.select_tab(name)
            self.idle()
            words = app.tab(name).test_state()["no_rows"]
            self.assertIn("No row of All SEM csv is kept by TOOL = NOPE", words, name)
            self.assertIn("Change the rows in the top bar (Rows), or keep every row", words, name)
            note = app.tab(name)._no_rows
            self.assertTrue(note.winfo_ismapped(), name)
            self.assertEqual([str(b.cget("text")) for b in note.grid_slaves(row=1)][::-1],
                             ["Change rows...", "Every row"])
        app.select_tab("model")
        self.idle()
        m = app.tab("model")
        bad = [x for x in m.test_state()["readiness"] if x["fix"] == "rows"]
        self.assertEqual(len(bad), 1)
        # E31 (W6-ui-after-scope): the readiness line offers "Every row" too, and it keeps every row
        buttons = dict((str(w.cget("text")), w) for row in m.ready_rows for w in row.winfo_children()
                       if str(w.winfo_class()) == "TButton")
        self.assertEqual(sorted(buttons), ["Change rows...", "Every row"])
        buttons["Every row"].invoke()
        self.idle()
        self.assertEqual(app.scope.page_state()["where"], {})
        self.assertFalse([x for x in m.test_state()["readiness"] if x["fix"] == "rows"])
        self.rows({"TOOL": ["NOPE"]})
        app.select_tab("features")
        self.idle()
        self.rows({})
        self.assertEqual(app.tab("features").test_state()["no_rows"], "")

    # ------------------------------------------------------------------ an alignment found on other rows
    def test_5_an_alignment_found_on_other_rows_is_marked_and_searched_again_on_a_click(self):
        app = self.app
        a = app.tab("alignment")
        app.select_tab("alignment")
        self.idle()
        a.test_action("set_feature", name=MAIN)
        self.idle()
        self.assertTrue(a.test_action("use_alignment", scope="Project", confirm=True))
        self.idle()
        self.assertIsNone(a.test_state()["in_use"]["found_where"])
        stored = app.ws.project_alignment_rows(carearea=CA)
        self.assertEqual(list(stored["where"]), [{}])
        self.rows(A)
        st = a.test_state()
        self.assertEqual(st["where"], A)
        self.assertEqual(st["in_use"]["found_where"], {})
        self.assertEqual(st["notice"]["kind"], "amber")
        self.assertEqual(st["notice"]["choices"], ["Search again", "Keep it"])
        self.assertTrue(st["notice"]["text"].startswith(
            "The alignment in use (project) was found on every row; the rows now are the rows where RECIPE = A "
            "(top bar)."), st["notice"]["text"])
        self.assertTrue(st["notice"]["text"].endswith("Search again stores the best of these rows for the project."),
                        st["notice"]["text"])
        # nothing was searched again or dropped by the change itself
        self.assertEqual(len(app.ws.project_alignment_rows(carearea=CA)), 1)
        a.test_action("keep_found")
        self.assertNotEqual((a.test_state()["notice"] or {}).get("choices"), ["Search again", "Keep it"])
        self.assertTrue(a.test_action("search_again", confirm=True))
        self.idle()
        rows = app.ws.project_alignment_rows(carearea=CA, where=A)
        self.assertEqual((len(rows), rows["where"].iloc[0], bool(rows["where_differs"].iloc[0])), (1, A, False))
        self.assertIsNone(a.test_state()["in_use"]["found_where"])
        # every row again: the alignment found on RECIPE = A is marked the other way round
        self.rows({})
        self.assertEqual(a.test_state()["in_use"]["found_where"], A)
        self.assertTrue(a.test_action("search_again", confirm=True))
        self.idle()

    # ------------------------------------------------------------------ latency (ui.md 9)
    def test_6_a_condition_change_repaints_within_a_care_area_change(self):
        from semlab.runtime import StallMonitor
        app, root = self.app, self.app.root
        out, ticks = {}, {"care area": [], "rows": []}
        base = [idle_lateness(root, 0.5)]
        for round_ in range(2):
            for name in ("features", "alignment", "model"):
                app.select_tab(name)
                self.idle()
                for what, change, back in (("care area", lambda: app.set_context(carearea="1000"),
                                            lambda: app.set_context(carearea=CA)),
                                           ("rows", lambda: app.scope.act_apply(A), lambda: app.scope.act_apply({}))):
                    for k, fn in ((what, change), (what + " back", back)):
                        mon = StallMonitor(root.after, interval_ms=10, cancel=root.after_cancel)
                        mon.start()
                        t0 = time.perf_counter()
                        fn()
                        root.update_idletasks()
                        first = (time.perf_counter() - t0) * 1000
                        self.idle()
                        total = (time.perf_counter() - t0) * 1000
                        mon.stop()
                        rep = mon.report()
                        ticks[what].extend(late for _due, late in mon.timed_samples())
                        out[(name, k, round_)] = (first, rep["max_ms"], total)
        base.append(idle_lateness(root, 0.5))

        lines = ["%-9s %-15s round %d: first paint %5.1f ms, worst stall %5.1f ms, idle after %6.0f ms" % (
            n, k, r, v[0], v[1], v[2]) for (n, k, r), v in sorted(out.items())]
        whole = StallMonitor(root.after)
        summary = {}
        for w, t in ticks.items():
            rep = whole.report_of(t)
            summary[w] = (len(t), rep["p99_ms"], rep["max_ms"])
        lines += ["%s, every change: %d ticks, stalls p99 %.1f ms, max %.1f ms" % (w, n, p, m)
                  for w, (n, p, m) in sorted(summary.items())]
        sys.stderr.write("\n[scope rows latency]\n  " + "\n  ".join(lines) + "\n")
        first = max(v[0] for (n, k, r), v in out.items() if k.startswith("rows"))
        _n, rp99, rmax = summary["rows"]
        _n, cp99, cmax = summary["care area"]
        # ui.md 9: first paint under 50 ms, stalls p99 under 50 ms and never over 100 ms; and no worse than a
        # care-area change measured beside it
        # the per-change numbers go in the verdict too: the check's log keeps only the failure, not stderr
        # (W6-ui-after-scope); one line per tab and round: first paint / worst stall of each change
        per = []
        for name in ("features", "alignment", "model"):
            for r in range(2):
                per.append("%s r%d: %s" % (name, r, ", ".join(
                    "%s %.0f/%.0f" % (k, out[(name, k, r)][0], out[(name, k, r)][1])
                    for k in ("care area", "care area back", "rows", "rows back"))))
        check_budget(self, first < 50 and rp99 < 50 and rmax <= max(100.0, cmax),
                     "a Rows change: first paint %.0f ms (< 50), stalls p99 %.0f ms (< 50), max %.0f ms (<= 100; a "
                     "care-area change: p99 %.0f, max %.0f); first paint/worst stall in ms per change:\n  %s"
                     % (first, rp99, rmax, cp99, cmax, "\n  ".join(per)), base,
                     readings=[("ui.scope_rows_change.first_paint", first, 50.0),
                               ("ui.scope_rows_change.stall_p99", rp99, 50.0),
                               ("ui.scope_rows_change.stall_max", rmax, max(100.0, cmax))])


def _box(w, root):
    x, y = w.winfo_rootx() - root.winfo_rootx(), w.winfo_rooty() - root.winfo_rooty()
    return (x, y, x + w.winfo_width(), y + w.winfo_height())


def _inside(a, b):
    return a[0] >= b[0] and a[1] >= b[1] and a[2] <= b[2] and a[3] <= b[3]


def _cross(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


class SmallWindow(unittest.TestCase):
    """W6-ui-after-scope points 1 and 2 at 1280x775 (96 and 120 dpi; qa's E-430): under RECIPE = A with the amber
    "found on every row" notice in the Candidates card, the Alignment tab's "3 Positions" chart draws data (it read
    "Too small" at 120 dpi); the "no row" note of Alignment and Features stands inside one card and covers no other
    card (at 1280 it covered the Candidates card's left 82 px and its empty text)."""
    DPI = 96
    HEIGHT = 775
    app = None

    @classmethod
    def setUpClass(cls):
        import tkinter as tk
        from tools.synth.generate import make_fixtures
        cls._orig = tk.Misc.winfo_fpixels
        dpi, orig = float(cls.DPI), cls._orig
        tk.Misc.winfo_fpixels = lambda w, n: dpi if str(n) == "1i" else orig(w, n)
        cls.tmp = tempfile.mkdtemp(prefix="semlab-small-")
        cls._old_home = os.environ.get("SEMLAB_HOME")
        os.environ["SEMLAB_HOME"] = os.path.join(cls.tmp, "home")
        data = os.path.join(cls.tmp, "data")
        make_fixtures(data, preset="by_dataset", seed=7)
        from semlab.ui.app import App
        cls.app = app = App(workspace=os.path.join(cls.tmp, "ws"), test_mode=True)
        assert app.wait_idle(60), "the project did not open"
        app.root.geometry("1280x%d" % cls.HEIGHT)          # the window without its menu bar, as every test sizes it
        app.root.update()
        reg = app.tab("registry")
        reg.test_action("add_folder", path=os.path.join(data, "sem"))
        assert app.wait_idle(180), "the scan did not finish"
        reg.test_action("add_folder", path=os.path.join(data, "tem"))
        assert app.wait_idle(180), "the scan did not finish"
        assert reg.test_action("create_tem_dataset", name="with_dataset.csv", dataset_name="tem_ds")
        assert app.wait_idle(120)
        app.set_context(sem_dataset="All SEM csv", tem_dataset="tem_ds", carearea=CA)
        assert app.wait_idle(240)
        app.ws.set_main_feature(app.state.tem_dataset, MAIN, carearea=CA)

    @classmethod
    def tearDownClass(cls):
        import tkinter as tk
        if cls.app is not None:
            cls.app.close()
            cls.app.jobs.shutdown(wait=True)
            cls.app = None
        tk.Misc.winfo_fpixels = cls._orig
        gc.collect()
        if cls._old_home is None:
            os.environ.pop("SEMLAB_HOME", None)
        else:
            os.environ["SEMLAB_HOME"] = cls._old_home
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def idle(self, timeout=240):
        self.assertTrue(self.app.wait_idle(timeout), "the application did not become idle")
        self.app.root.update()
        self.assertTrue(self.app.wait_idle(timeout), "the application did not become idle")

    def tearDown(self):
        if self.app is not None and self.app.scope.where():
            self.app.scope.test_action("apply", where={})
            self.idle()

    def test_1_positions_draws_data_beside_the_notice(self):
        app = self.app
        a = app.tab("alignment")
        app.select_tab("alignment")
        self.idle()
        a.test_action("set_feature", name=MAIN)
        self.idle()
        self.assertTrue(a.test_action("use_alignment", scope="Project", confirm=True))
        self.idle()
        # point 6: the six csv are counted; the TEM file's W07_LE, which no csv is, is named apart
        head = a.test_state()["status_head"]
        self.assertIn("6 of 6 wafers with TEM ready at DIE level   1 TEM wafer in no csv here: W07_LE", head)
        # W7: its row in the table names it as the TEM file does too, not LOT01 / W01 (another wafer's name there)
        alone = [a._status_row_text(r) for r in a.status_rows if r["n_matched"] is None and r["n_tem"]]
        self.assertEqual([(c[0], c[1]) for c in alone], [("W07_LE", "(no csv)")], alone)
        app.scope.test_action("apply", where=A)
        self.idle()
        st = a.test_state()
        self.assertEqual((st["notice"] or {}).get("choices"), ["Search again", "Keep it"], st["notice"])
        self.assertTrue(a.notice_frame.winfo_ismapped())
        shown = dict((k, getattr(a, k).shown) for k in ("wmap", "diagram", "fit"))
        root = app.root
        sys.stderr.write("\n[small window] %d dpi, window %dx%d, RECIPE = A with the notice: %s\n" % (
            self.DPI, root.winfo_width(), root.winfo_height(), ", ".join(
                "%s %s %dx%d k %.2f title %s out %s" % (k, s.what, s.size[0], s.size[1], s.k, s.title,
                                                         "/".join(s.left_out) or "-") for k, s in shown.items())))
        self.assertEqual((root.winfo_width(), root.winfo_height()), (1280, self.HEIGHT))
        for k, s in shown.items():
            self.assertEqual(s.what, "data", "%s at 1280x775, %d dpi: %s at %s" % (k, self.DPI, s.what, s.size))

    def test_2_the_no_row_note_stays_in_one_card(self):
        app, root = self.app, self.app.root
        app.scope.test_action("apply", where={"TOOL": ["NOPE"]})
        for name, host in (("alignment", "positions"), ("features", "chart")):
            app.select_tab(name)
            self.idle()
            t = app.tab(name)
            note = t._no_rows
            self.assertTrue(note.winfo_ismapped(), name)
            nb = _box(note, root)
            cards = dict((k, _box(c, root)) for k, c in t.cards.items() if c.winfo_ismapped())
            sys.stderr.write("[small window] %d dpi, %s: note %s in %s %s\n" % (self.DPI, name, nb, host, cards[host]))
            self.assertTrue(_inside(nb, _box(t.cards[host].body, root)), "%s: note %s outside %s %s" % (
                name, nb, host, cards[host]))
            for k, b in cards.items():
                if k != host:
                    self.assertFalse(_cross(nb, b), "%s: the note %s covers the %s card %s" % (name, nb, k, b))


class SmallWindow120(SmallWindow):
    DPI = 120


class BarFit(unittest.TestCase):
    """The five controls of the top bar at 1280x775: every one whole inside the bar (one row or two)."""
    DPI = 96

    def test_five_controls_fit_at_1280x775(self):
        import tkinter as tk
        from tests.ui.helpers import TempHome
        orig = tk.Misc.winfo_fpixels
        dpi = float(self.DPI)
        tk.Misc.winfo_fpixels = lambda w, n: dpi if str(n) == "1i" else orig(w, n)
        try:
            with TempHome() as home:
                from semlab.ui.app import App
                app = App(workspace=os.path.join(home, "ws"), test_mode=True)
                try:
                    self.assertTrue(app.wait_idle(60))
                    app.root.geometry("1280x775")
                    app.root.update()
                    self.assertTrue(app.wait_idle(30))
                    bar = app.context_bar
                    bar.event_generate("<Configure>", width=bar.winfo_width(), height=bar.winfo_height())
                    app.root.update()
                    right = bar.winfo_width()
                    edges = {}
                    for key, lab, ctl in bar._items:
                        edges[key] = (ctl.winfo_x() + ctl.winfo_width(), ctl.winfo_width(), ctl.winfo_reqwidth())
                        self.assertLessEqual(edges[key][0], right, "%s runs past the bar at %d dpi" % (key, self.DPI))
                        self.assertGreaterEqual(edges[key][1], edges[key][2] - 1, "%s is cut at %d dpi" % (key, self.DPI))
                    sys.stderr.write("\n[scope rows] bar at 1280x775, %d dpi: %s, bar %d px, asks %d px; %s\n" % (
                        self.DPI, "two rows" if bar.two_rows() else "one row", right, bar._fields_width(),
                        ", ".join("%s ends %d" % (k, v[0]) for k, v in edges.items())))
                    self.assertTrue(app.scope.button.winfo_ismapped())
                    # one row at 100 % and 125 % (two rows took 36 px from the tabs at 1280x775/120 and the
                    # Alignment tab's die and positions charts read "Too small"); 150 % still flows (D-40)
                    self.assertFalse(bar.two_rows(), "%d dpi: the bar asks %d px of %d" % (
                        self.DPI, bar._fields_width(), right))
                finally:
                    app.close()
                    app.jobs.shutdown(wait=True)
        finally:
            tk.Misc.winfo_fpixels = orig


class BarFit120(BarFit):
    DPI = 120


if __name__ == "__main__":
    unittest.main()
