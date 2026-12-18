"""W5-ui-meta-filter (D-44, D-47; contracts 1.6 "Rows kept by metadata") on qa's `by_dataset` fixture: six csv
W01_LE ... W06_LE, RECIPE A / B (A on dies of index 2, 5, 8, ...), TOOL one value per csv; care area 500 holds
10,592 rows a csv, RECIPE A 3,310 (tools/synth/by_dataset.py, truth.json).

Checked here: the Model tab's Rows line (the values and their counts from `meta_values`, no table read; RECIPE = A
trains on those rows only and the record and its details say it; no condition gives the metrics of before to the
last digit; conditions that keep nothing are a readiness line with what to do; Predict reads its target under the
rows asked and says when they are not the model's, D-48), the Registry at 2048x1152 (wide: Details beside Files) and at 1280x775, the collection role list from
`Workspace.sem_roles` with "as scanned" lines, a note in the status bar (never over a control), Assign to csv by
what a group says, and the Alignment tab's Assign to csv under Each csv. One App(test_mode=True) serves the
module, cloaked (D-18).
"""
import gc
import os
import shutil
import sys
import tempfile
import time
import unittest

CA = "500"
MAIN = "GLR_FSW_L0"


class _Ctx(object):
    """A job's context outside the job manager."""

    def check(self):
        pass

    def cancelled(self):
        return False

    def progress(self, *a, **k):
        pass


class WordsTest(unittest.TestCase):
    def test_rows_line_record_and_predict_words(self):
        from semlab.ui import rows as rw
        self.assertEqual(rw.rows_line({}), "Rows: all")
        self.assertEqual(rw.rows_line({"RECIPE": ["A"]}, {"kept": 19860, "total": 63552, "exact": True}),
                         "Rows: RECIPE = A (19,860 of 63,552 rows)")
        self.assertEqual(rw.rows_line({"TOOL": ["T2", "T1"], "RECIPE": ["A"]},
                                      {"kept": 61200, "total": 81625, "exact": False}),
                         "Rows: RECIPE = A; TOOL = T1, T2 (at most 61,200 of 81,625 rows)")
        self.assertEqual(rw.clean_where({"A": [], "B": ["x", "x"]}), {"B": ["x"]})
        self.assertEqual(rw.record_lines({}), ["Rows kept: all (no condition on metadata)"])
        self.assertEqual(rw.record_lines({"where": {"RECIPE": ["A"]},
                                          "where_rows": {"kept": 19860, "total": 63552, "exact": True}}),
                         ["Rows kept: RECIPE = A (19,860 of 63,552 rows in the care area)"])
        self.assertEqual(rw.predict_note({"where": None}), "")
        # D-48: Predict applies the scope's Rows to its target; said only when they are not the model's
        self.assertEqual(rw.predict_note({"where": {"RECIPE": ["A"]}}, {"RECIPE": ["A"]}), "")
        self.assertEqual(rw.predict_note({"where": {"RECIPE": ["A"]}}),
                         "The model was trained on the rows where RECIPE = A; the rows predicted here are every row "
                         "(Rows in the top bar).")
        self.assertEqual(rw.predict_note({"where": None}, {"TOOL": ["T1"]}),
                         "The model was trained on every row; the rows predicted here are those where TOOL = T1 "
                         "(Rows in the top bar).")


class MetaFilterApp(unittest.TestCase):
    app = None

    @classmethod
    def setUpClass(cls):
        from tests.ui.fixtures import by_dataset
        cls.tmp = tempfile.mkdtemp(prefix="semlab-meta-filter-")
        cls._old_home = os.environ.get("SEMLAB_HOME")
        os.environ["SEMLAB_HOME"] = os.path.join(cls.tmp, "home")
        cls.data = os.path.join(cls.tmp, "data")
        by_dataset(cls.data)          # generated once per process (E-503)
        from semlab.ui.app import App
        cls.app = app = App(workspace=os.path.join(cls.tmp, "ws"), test_mode=True)
        assert app.wait_idle(60), "the project did not open"
        reg = app.tab("registry")
        reg.test_action("add_folder", path=os.path.join(cls.data, "sem"))
        assert app.wait_idle(180), "the scan did not finish"
        reg.test_action("add_folder", path=os.path.join(cls.data, "tem"))
        assert app.wait_idle(180), "the scan did not finish"
        cls.ids = {str(r.name): int(r.id) for r in app.ws.sem_datasets().itertuples()}
        assert reg.test_action("group_collection", name="four", ids=[cls.ids["W0%d_LE" % i] for i in range(1, 5)])
        assert app.wait_idle(120)
        assert reg.test_action("create_tem_dataset", name="with_dataset.csv", dataset_name="tem_ds")
        assert app.wait_idle(120)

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

    def idle(self, timeout=180):
        self.assertTrue(self.app.wait_idle(timeout), "the application did not become idle")

    def model_on_all(self):
        app = self.app
        app.set_context(sem_dataset="All SEM csv", tem_dataset="tem_ds", carearea=CA)
        m = app.tab("model")
        app.select_tab("model")
        self.idle(240)
        return m

    # ------------------------------------------------------------------ the Rows line
    def test_1_the_list_shows_the_counts_without_a_load(self):
        app = self.app
        m = self.model_on_all()
        self.assertEqual(m.test_state()["rows_line"], "Rows: all")
        ws = app.ws
        loads = []
        orig_k, orig_c = ws._load_sem_keyed, ws.load_sem_collection

        def keyed(*a, **k):
            loads.append(("member", a))
            return orig_k(*a, **k)

        def coll(*a, **k):
            loads.append(("collection", a))
            return orig_c(*a, **k)
        ws._load_sem_keyed, ws.load_sem_collection = keyed, coll
        try:
            t0 = time.perf_counter()
            m.test_action("open_rows", show=True)
            self.idle(60)
            took = time.perf_counter() - t0
            st = m.test_state()
            self.assertTrue(st["rows_open"])
            self.assertEqual(st["rows_columns"], ["RECIPE", "NOTE", "TOOL"])
            self.assertEqual(st["rows_column"], "RECIPE")
            self.assertEqual(st["rows_values"], [("B", 43692), ("A", 19860)])      # truth.json, care area 500
            m.test_action("rows_column", column="TOOL")
            self.idle(60)
            self.assertEqual(sorted(n for _v, n in m.test_state()["rows_values"]), [10592] * 6)
        finally:
            ws._load_sem_keyed, ws.load_sem_collection = orig_k, orig_c
        self.assertEqual(loads, [])                     # nothing is loaded to show the list
        sys.stderr.write("[meta_filter] the list of All SEM csv in %.3f s, 0 loads\n" % took)
        m.test_action("rows_column", column="RECIPE")
        self.idle(60)
        m.test_action("rows_check", values=["A"])
        self.assertEqual(m.test_state()["rows_draft"], "Keeps the rows where RECIPE = A")
        m.test_action("open_rows", show=False)
        self.assertEqual(m.test_state()["where"], {})   # nothing applied by closing

    def test_2_recipe_a_trains_on_its_rows_and_no_condition_gives_the_numbers_of_before(self):
        from semlab.data import filter_rows
        from semlab.ui import predict_jobs as pj
        from semlab.ui.experiments_jobs import _data_lines
        app = self.app
        app.set_context(sem_dataset="All SEM csv", tem_dataset="tem_ds", carearea=CA)
        a = app.tab("alignment")
        app.select_tab("alignment")
        self.idle()
        a.test_action("set_main_feature", feature=MAIN)
        self.idle(240)
        self.assertTrue(a.test_action("use_alignment", scope="Project", confirm=True))
        self.idle(240)
        m = self.model_on_all()
        m.test_action("rows_apply", where={})
        self.idle(240)
        m.test_action("set_level", level="STR")
        m.test_action("set_selection", method="none")
        m.test_action("set_schemes", names=["LOWO"])
        self.idle()
        whole = m.prep.df
        self.assertTrue(m.test_action("run"), [x for x in m.test_state()["readiness"] if not x["ok"]])
        self.idle(600)
        before = m.test_state()["runs"][-1]
        # E-376: the result line above the parity plot says R2, RMSE and n; the plot has no caption repeating it.
        # W7-ui-fit-and-radius: the caption gives the fit's slope and intercept only (E-493: the legend names the lines)
        cap = m.charts["parity"]._caption_text()
        self.assertTrue(cap.startswith("fit: slope ") and "intercept" in cap, cap)
        self.assertNotIn("R2", cap)
        self.assertNotIn("RMSE", cap)
        self.assertTrue(m.test_action("rows_apply", where={"RECIPE": ["A"]}) is None)
        self.idle(240)
        st = m.test_state()
        self.assertEqual(st["rows_line"], "Rows: RECIPE = A (19,860 of 63,552 rows)")
        self.assertEqual(st["runs"], [])                # other rows: the results of before are cleared (D11)
        kept = m.prep.df
        self.assertEqual(sorted(set(kept["RECIPE"].astype(str))), ["A"])
        by_hand = filter_rows(whole, {"RECIPE": ["A"]})
        key = ["SOURCEID", "SRCROW"] if "SRCROW" in kept.columns else ["SOURCEID", "XINDEX", "YINDEX", "SITE"]
        self.assertEqual(sorted(map(tuple, kept[key].astype(str).to_numpy().tolist())),
                         sorted(map(tuple, by_hand[key].astype(str).to_numpy().tolist())))
        self.assertTrue(m.test_action("run"), [x for x in st["readiness"] if not x["ok"]])
        self.idle(600)
        self.assertTrue(m.test_state()["runs"], (app.errors, app.status_bar.text, app.status_bar.details))
        run = m.test_state()["runs"][-1]
        rec = app.store.get(int(run["exp_id"]))
        self.assertEqual(rec.data["where"], {"RECIPE": ["A"]})
        self.assertEqual(rec.data["where_rows"], {"kept": 19860, "total": 63552, "exact": True})
        self.assertLess(run["n"], before["n"])
        lines = _data_lines(rec.data, "tem_ds", rec.model)
        self.assertIn("Rows kept: RECIPE = A (19,860 of 63,552 rows in the care area)", lines)
        sys.stderr.write("[meta_filter] LOWO every row: r2 %.12f rmse %.12f n %d; RECIPE = A: r2 %.12f rmse %.12f n %d\n"
                         % (before["r2"], before["rmse"], before["n"], run["r2"], run["rmse"], run["n"]))
        # D-48: Predict reads the target under the rows asked; other rows than the model's are said first
        info = pj.model_info(_Ctx(), app.store, int(run["exp_id"]))
        r = pj.predict_job(_Ctx(), app.ws, app.tables, app.tem_cache, info, self.ids["W02_LE"])
        try:
            self.assertTrue(r["warnings"][0].startswith("The model was trained on the rows where RECIPE = A; the "
                                                        "rows predicted here are every row"), r["warnings"][:2])
            n_all = r["counts"]["rows"]
        finally:
            pj.drop_keep(r.get("keep"))
        r = pj.predict_job(_Ctx(), app.ws, app.tables, app.tem_cache, info, self.ids["W02_LE"],
                           where={"RECIPE": ["A"]})
        try:
            self.assertFalse([w for w in r["warnings"] if w.startswith("The model was trained on ")], r["warnings"])
            self.assertEqual(r["where"], {"RECIPE": ["A"]})
            self.assertEqual((n_all, r["counts"]["rows"]), (10592, 3310))       # truth.json, one csv in care area 500
        finally:
            pj.drop_keep(r.get("keep"))
        # Load settings of that run brings the condition back
        from semlab.ui.experiments_jobs import settings_job
        s = settings_job(_Ctx(), app.store, app.ws, int(run["exp_id"]))
        self.assertEqual(s["where"], {"RECIPE": ["A"]})
        # every row again: the numbers of before, to the last digit
        m.test_action("rows_apply", where={})
        self.idle(240)
        self.assertEqual(m.test_state()["rows_line"], "Rows: all")
        self.assertTrue(m.test_action("run"))
        self.idle(600)
        again = m.test_state()["runs"][-1]
        self.assertEqual((again["r2"], again["rmse"], again["n"]), (before["r2"], before["rmse"], before["n"]))
        rec = app.store.get(int(again["exp_id"]))
        self.assertNotIn("where", rec.data)

    def test_3_conditions_that_keep_nothing_are_a_readiness_line(self):
        m = self.model_on_all()
        # D-48: the facts are read under the condition (collection_facts(where=)), so a value no row has is said
        # as "no row kept" before any die is looked for
        for where, words in (({"TOOL": ["NOPE"]}, "No row of All SEM csv is kept by TOOL = NOPE"),
                             ({"NOSUCH": ["x"]}, "NOSUCH")):
            m.test_action("rows_apply", where=where)
            self.idle(240)
            st = m.test_state()
            bad = [x for x in st["readiness"] if not x["ok"] and x["fix"] == "rows"]
            self.assertEqual(len(bad), 1, st["readiness"])
            self.assertIn(words, bad[0]["text"])
            self.assertIn("Change the rows (Rows in the top bar), or keep every row", bad[0]["text"])
            self.assertFalse(st["ready"])
            self.assertFalse(m.test_action("run"))
            k = [i for i, x in enumerate(st["readiness"]) if x["fix"] == "rows"][0]
            self.assertEqual(m.test_action("fix", index=k), "rows")
            self.idle(60)
            self.assertTrue(m.test_state()["rows_open"])
            m.test_action("open_rows", show=False)
        m.test_action("rows_apply", where={})
        self.idle(240)
        self.assertFalse([x for x in m.test_state()["readiness"] if x["fix"] == "rows"])

    def test_4_two_columns_counted_csv_by_csv(self):
        m = self.model_on_all()
        m.test_action("rows_apply", where={"RECIPE": ["A"], "TOOL": ["ETCH-03", "ETCH-05"]})
        self.idle(240)
        # TOOL keeps a csv whole or not at all: csv by csv the count is exact, 2 x 3,310
        self.assertEqual(m.test_state()["rows_line"], "Rows: RECIPE = A; TOOL = ETCH-03, ETCH-05 (6,620 of 63,552 rows)")
        self.assertEqual(sorted(set(m.prep.df["TOOL"].astype(str))), ["ETCH-03", "ETCH-05"])
        m.test_action("rows_apply", where={})
        self.idle(240)

    # ------------------------------------------------------------------ the Registry at both sizes
    def _registry_at(self, size):
        app, reg = self.app, self.app.tab("registry")
        app.root.geometry(size)
        app.select_tab("registry")
        self.idle()
        for _ in range(10):
            app.root.update()
            time.sleep(0.02)
        self.idle()
        return reg

    def _settle(self):
        for _ in range(10):
            self.app.root.update()
            time.sleep(0.02)
        self.idle()

    def test_5_registry_files_and_role_lines_at_both_sizes(self):
        from semlab.ui import theme
        from semlab.ui.tabs.registry import ROLES_LINES_TALL, FILES_ROWS_TALL, WIDE_MIN
        reg = self._registry_at("2048x1152")
        w, h = reg.frame.winfo_width(), reg.frame.winfo_height()
        self.assertEqual(reg.test_state()["wide"], w >= theme.px(WIDE_MIN))
        seen = {}
        for what in ("nothing", "csv", "collection"):
            if what == "csv":
                reg.test_action("select_file", name="W01_LE.csv")
            elif what == "collection":
                reg.test_action("select_collection", name="All SEM csv")
            self.idle()
            self._settle()
            st = reg.test_state()
            seen[what] = (st["files_seen"], (st["role_list"] or {}).get("seen", 0))
        sys.stderr.write("[meta_filter] Registry 2048x1152: tab %dx%d, wide %s, (files rows, role lines) %s\n"
                         % (w, h, reg.test_state()["wide"], seen))
        if reg.test_state()["wide"]:
            for what in ("csv", "collection"):
                self.assertGreaterEqual(seen[what][0], FILES_ROWS_TALL, seen)
                self.assertGreaterEqual(seen[what][1], ROLES_LINES_TALL, seen)
            self.assertGreaterEqual(seen["nothing"][0], FILES_ROWS_TALL, seen)
        reg = self._registry_at("1280x775")
        reg.test_action("select_file", name="W01_LE.csv")
        self.idle()
        self._settle()
        st = reg.test_state()
        sys.stderr.write("[meta_filter] Registry 1280x775: tab %dx%d, wide %s, files rows %d, role lines %d\n"
                         % (reg.frame.winfo_width(), reg.frame.winfo_height(), st["wide"], st["files_seen"],
                            st["role_list"]["seen"]))
        self.assertFalse(st["wide"])
        self.assertGreaterEqual(st["files_seen"], 3)      # at this machine's scale the 100 % numbers are the walk's

    def test_6_collection_roles_come_from_sem_roles_and_say_as_scanned(self):
        from semlab.ui.tabs import registry as rg
        ws = self.app.ws
        extra = os.path.join(self.tmp, "late")
        os.makedirs(extra)
        shutil.copy(os.path.join(self.data, "sem", "W05_LE.csv"), os.path.join(extra, "LATE_LE.csv"))
        sid = ws.add_source(extra, recursive=False)
        ws.scan_source(sid)              # registered, never read whole (no summary): the scan's roles
        late = int(ws.sem_datasets().set_index("name").loc["LATE_LE", "id"])
        ids = [self.ids["W01_LE"], late]
        loads = []
        orig = ws.load_sem
        ws.load_sem = lambda *a, **k: (loads.append(a), orig(*a, **k))[1]
        try:
            t0 = time.perf_counter()
            d = rg._collection_roles(_Ctx(), ws, ids, {})
            took = time.perf_counter() - t0
        finally:
            ws.load_sem = orig
        self.assertEqual(loads, [])
        self.assertEqual(d["proposed"], ["LATE_LE"])
        note = next(x for x in d["lines"] if x["column"] == "NOTE")
        sys.stderr.write("[meta_filter] two csv listed in %.3f s; NOTE before the load: %s, %s\n"
                         % (took, note["role"], note["members"]))
        self.assertTrue(note["proposed"])
        ws.summarise_sem(late)           # what the Registry's summary job does in the background
        d2 = rg._collection_roles(_Ctx(), ws, ids, {})
        self.assertEqual(d2["proposed"], [])
        note2 = next(x for x in d2["lines"] if x["column"] == "NOTE")
        self.assertFalse(note2["proposed"])
        self.assertEqual(note2["role"], "Metadata")     # D-33: the load settles NOTE as metadata

    # ------------------------------------------------------------------ the small things
    def test_7_a_note_stands_in_the_status_bar(self):
        app = self.app
        app.root.geometry("1280x775")
        app.select_tab("registry")
        self.idle()
        # the note lives 12 s (toast.ACTION_MS); `_settle` waits for the machine and could outlast it on a
        # loaded one: this test reads where the note stands, not how long it stays, so it stays for the test
        from semlab.ui.widgets import toast as toast_mod
        self.addCleanup(setattr, toast_mod, "ACTION_MS", toast_mod.ACTION_MS)
        self.addCleanup(setattr, toast_mod, "INLINE_MS", toast_mod.INLINE_MS)
        toast_mod.ACTION_MS = toast_mod.INLINE_MS = 10 * 60 * 1000
        app.toast("2 experiments #1 to #2 saved", "Register model...", lambda: None, kind="ok")
        self._settle()
        live = app.toasts.live
        self.assertEqual(len(live), 1)
        f = live[0]
        self.assertEqual(f.winfo_manager(), "grid")
        self.assertEqual(str(f.master), str(app.status_bar.notes))
        top = app.status_bar.winfo_rooty()
        self.assertGreaterEqual(f.winfo_rooty(), top)            # inside the bar, under the notebook
        nb = app.notebook
        self.assertLessEqual(nb.winfo_rooty() + nb.winfo_height(), top + 1)
        app.toast("another", kind="info")
        self.assertEqual(len(app.toasts.live), 1)                # one at a time
        for t in app.toasts.live:
            app.toasts.dismiss(t)

    def test_8_assign_to_csv_takes_only_the_rows_of_the_group(self):
        import pandas as pd
        from semlab.ui.widgets.temassign import assign_job, tem_groups
        ws = self.app.ws
        rows = []
        for ds, lot, waf, x, y, v in (("", "LOT01", "W01", 0, 0, 1.0), ("", "LOT01", "W01", 1, 0, 2.0),
                                      ("W02_LE", "LOT01", "W01", 0, 0, 3.0), ("", "LOT01", "W09", 0, 0, 4.0)):
            rows.append({"LOTID": lot, "WAFERID": waf, "XINDEX": x, "YINDEX": y, "STRUCTURE": "T1", "TEM": v,
                         "DATASET": ds})
        tid = ws.create_tem_dataset("two_on_one_die", pd.DataFrame(rows), ["T1"])
        groups = tem_groups(_Ctx(), ws, tid)
        says = [(g["dataset"], g["lot"], g["wafer"]) for g in groups]
        k = says.index(("", "LOT01", "W01"))
        n = assign_job(_Ctx(), ws, tid, groups, [(k, self.ids["W03_LE"])])
        self.assertEqual(n, 2)
        t = ws.tem_values(tid)
        got = sorted((str(r.DATASET), str(r.WAFERID), int(r.XINDEX), float(r.TEM)) for r in t.itertuples())
        self.assertEqual(got, [("", "W09", 0, 4.0), ("W02_LE", "W01", 0, 3.0), ("W03_LE", "W01", 0, 1.0),
                               ("W03_LE", "W01", 1, 2.0)])

    def test_9_alignment_assigns_a_csv_under_each_csv(self):
        app = self.app
        reg = app.tab("registry")
        app.set_context(sem_dataset="four")
        self.idle()
        self.assertTrue(reg.test_action("create_tem_dataset", name="W03_LE_tem.csv", dataset_name="tem_w03"))
        self.idle(120)
        tid = int(app.ws.tem_datasets().set_index("name").loc["tem_w03", "id"])
        self.assertEqual(set(app.ws.tem_values(tid)["DATASET"].astype(str)), {""})
        app.set_context(sem_dataset="four", tem_dataset="tem_w03", carearea=CA)
        a = app.tab("alignment")
        app.select_tab("alignment")
        self.idle(240)
        self.assertTrue(a.test_action("assign_tem_wafer"))
        self.idle()
        d = a.test_state()["assign_dialog"]
        self.assertIsNotNone(d)
        self.assertEqual([g["says"] for g in d["groups"]], ["no lot or wafer"])
        a.assign_dialog.act_select([0])
        self.assertEqual(a.assign_dialog.act_pick("W03_LE"), 1)
        self.assertTrue(a.assign_dialog.act_ok())
        self.idle(120)
        self.assertEqual(set(app.ws.tem_values(tid)["DATASET"].astype(str)), {"W03_LE"})

    def test_10_a_busy_chart_is_said_in_its_cards_title_line(self):
        """E-375: a chart's busy mark is an amber line at its frame; its words stand in the card's title line,
        which every chart has whether or not its own title row has room."""
        from semlab.ui.widgets.card import BUSY_TEXT, chart_busy
        app = self.app
        app.set_context(sem_dataset="All SEM csv", tem_dataset="tem_ds", carearea=CA)
        a = app.tab("alignment")
        app.select_tab("alignment")
        self.idle(240)
        card = a.cards["fit"]
        self.assertEqual(card.busy_text(), "")
        chart_busy(a.fit, True)
        self.assertEqual(card.busy_text(), BUSY_TEXT)
        chart_busy(a.diagram, True)          # a second chart of another card
        chart_busy(a.fit, False)
        self.assertEqual(card.busy_text(), "")
        self.assertEqual(a.cards["positions"].busy_text(), BUSY_TEXT)
        chart_busy(a.diagram, False)
        self.assertEqual(a.cards["positions"].busy_text(), "")
        f = app.tab("features")
        app.select_tab("features")
        self.idle(240)
        # W6-ui-small walk3: the views not shown kept their mark from the table's load, "Updating..." with no job
        self.assertEqual(f.cards["chart"].busy_text(), "", "a view not shown is still marked busy")
        f._busy(True)
        self.assertEqual(f.cards["chart"].busy_text(), BUSY_TEXT)       # a card whose title line is the view switch
        f._busy(False)
        self.assertEqual(f.cards["chart"].busy_text(), "")

    def test_11_training_dies_shows_the_wafer_whole(self):
        """W4-ui-budgets part 3 (main's capture s2048_05: "LOT01 / W01." cut beside the csv "W01_LE"): under Each
        csv every wafer is the csv of its name, so the csv column goes and the Wafer column takes its width; a
        cell of the column measures inside it."""
        import tkinter.font as tkfont
        from semlab.ui import theme
        from semlab.ui.tabs.model import TRAIN_CSV_W, TRAIN_WAFER_W
        m = self.model_on_all()
        m.act_show_training_wafers(True)
        self.idle()
        st = m.test_state()
        self.assertEqual(len(st["training_dies"]), 6)
        # D-55 (W7-ui-layout-stable): the same columns whatever the names (the csv column came and went with them);
        # the Wafer column is wide enough for the wafer whole
        self.assertEqual(st["training_columns"], ["csv", "tem", "aligned", "rows", "use"])
        t = m.train_tree
        w0 = int(t.column("#0", "width"))
        self.assertGreaterEqual(w0, theme.px(TRAIN_WAFER_W))      # and free room (it stretches)
        self.assertGreaterEqual(int(t.column("csv", "width")), theme.px(TRAIN_CSV_W) - 1)
        font = tkfont.nametofont("TkDefaultFont")
        for row in st["training_dies"]:
            self.assertEqual(row["wafer"].split(" / ")[-1], row["values"][0])     # the wafer is its csv
            self.assertLessEqual(font.measure(row["wafer"]) + theme.px(24), w0, row["wafer"])
        # the count shares the Rows line: a long condition wraps there and never widens the setup column
        # (walk8: 543 -> 718 px at 1280x775)
        self.app.root.update()
        width = m.setup_canvas.winfo_width()
        try:
            m.act_rows_apply({"RECIPE": ["A"]})
            self.idle(240)
            self.app.root.update()
            self.assertTrue(m.test_state()["rows_line"].startswith("Rows: RECIPE = A ("))
            self.assertLessEqual(m.setup_canvas.winfo_width(), width + 2)
        finally:
            m.act_rows_apply({})
            self.idle(240)
            m.act_show_training_wafers(False)


if __name__ == "__main__":
    unittest.main()
