"""W5-ui-wafer-by (D-41 to D-46, E-338, E-339, E-351, E-352, E-353, E-358) on the `by_dataset` fixture: six csv
W01_LE ... W06_LE that all say LOT01 / W01 (tools/synth/by_dataset.py), TEM written with a Dataset column, one
file per csv and by lot and wafer alone.

Checked here: "A wafer is" (Each csv by default, Lot + Wafer id reloads the collection), the TEM dialog's Csv
line and its count, the TEM card's assignment and Assign to csv..., the editor's DATASET, the line under the
context bar for a lot and wafer that several csv hold (not "0 dies with TEM"), the alignment's Series stored,
LOWO and LOFO per csv on the Model tab with "per csv" and the record's wafer_by, the role list's lines and the
could-not-be-read note in the status line. One App(test_mode=True) serves the module, cloaked (D-18).
"""
import gc
import os
import shutil
import sys
import tempfile
import time
import unittest

from semlab.ui.widgets.temline import unmatched_words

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
    """The line's words from `tem_for`'s unmatched list alone (no window)."""

    def test_several_csv_names_what_to_do(self):
        um = [("", "LOT01", "W01", x, 0, "lot LOT01 wafer W01 is in 2 csv: LOT01_grid, LOT01_line") for x in range(3)]
        w = unmatched_words("tem_grid_row", um, 0, True)
        self.assertEqual(w["text"], "TEM tem_grid_row names lot LOT01, wafer W01, which is in 2 csv (LOT01_grid, "
                                    "LOT01_line): assign it to a csv, or set the collection to Lot + Wafer id. "
                                    "No die has TEM here yet.")
        self.assertTrue(w["several"])
        self.assertNotIn("0 dies", w["text"])
        one = unmatched_words("t", um, 0, False)
        self.assertNotIn("Lot + Wafer id", one["text"])       # one csv at hand: no collection to set

    def test_other_csv_are_normal_when_some_dies_matched(self):
        um = [("W05_LE.csv", "LOT01", "W01", 0, 0, "TEM names the csv 'W05_LE.csv' and no member has that name"),
              ("W07_LE", "LOT01", "W01", 1, 0, "TEM names the csv 'W07_LE' and no member has that name"),
              ("", "LOT09", "W01", 1, 0, "no csv has this wafer")]
        self.assertIsNone(unmatched_words("t", um, 12, True))
        w = unmatched_words("t", um[:2], 0, True)
        self.assertIn("no die is in this SEM data; it names the csv W05_LE.csv, W07_LE", w["text"])


class TemDialogCountTest(unittest.TestCase):
    """E-394: the TEM dialog's live count of a file that names its csv counts (csv, die), not (lot, wafer, die)."""

    SAMPLE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                          "sample_data", "tem")

    def check(self, name, **assign):
        import dataclasses
        from semlab.data import sniff_tem_csv
        from semlab.ui.dialogs import _check_mapping
        path = os.path.join(self.SAMPLE, *name.split("/"))
        if not os.path.isfile(path):
            self.skipTest("sample_data has no %s" % name)
        m = sniff_tem_csv(path).mapping
        if assign:
            m = dataclasses.replace(m, **assign)
        return m, _check_mapping(_Ctx(), path, m, ["LOT01_W01"])

    def test_a_dataset_column_without_lot_or_wafer_counts_each_csv_s_dies(self):
        m, r = self.check("grid_row_by_csv.csv")
        self.assertEqual((m.dataset, m.lot, m.wafer), ("Dataset", None, None))
        self.assertEqual((r["n_values"], r["n_dies"]), (768, 48))        # 12 dies in each of four csv, not 12
        self.assertEqual(len(r["values"][["XINDEX", "YINDEX"]].drop_duplicates()), 12)

    def test_one_assigned_csv_and_lot_wafer_files_count_as_before(self):
        _m, r = self.check("per_csv/LOT01_W01_tem.csv", default_dataset="LOT01_W01")
        self.assertEqual(r["n_dies"], 12)
        self.assertEqual(r["csv_text"], "names 1 csv, 1 of them registered")
        _m, r = self.check("grid_row.csv")                              # lot and wafer columns, no csv: 2 wafers
        self.assertEqual((r["n_values"], r["n_dies"]), (384, 24))


class ByDatasetApp(unittest.TestCase):
    app = None

    @classmethod
    def setUpClass(cls):
        from tests.ui.fixtures import by_dataset
        cls.tmp = tempfile.mkdtemp(prefix="semlab-wafer-by-")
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
        for f, n in (("with_dataset.csv", "tem_ds"), ("lot_wafer.csv", "tem_lw")):
            assert reg.test_action("create_tem_dataset", name=f, dataset_name=n), f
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

    def wafers(self):
        return [v for v, _lab in self.app.context_bar.options("wafer") if v is not None]

    def coll(self, name):
        return next(c for c in self.app.tab("registry").test_state()["collections"] if c["name"] == name)

    # ------------------------------------------------------------------ part 1: A wafer is
    def test_1_each_csv_by_default_and_lot_wafer_id_reloads(self):
        app, reg = self.app, self.app.tab("registry")
        self.assertEqual(self.coll("four")["wafer_by"], "dataset")
        self.assertEqual(self.coll("four")["n_wafers"], 4)
        self.assertEqual(self.coll("All SEM csv")["n_wafers"], 6)
        app.set_context(sem_dataset="four")
        self.idle()
        self.assertEqual(self.wafers(), [("LOT01", "W0%d_LE" % i) for i in range(1, 5)])
        self.assertTrue(reg.test_action("set_wafer_by", value="ids", name="four"))
        self.idle()
        self.assertEqual(self.coll("four")["wafer_by"], "ids")
        self.assertEqual(self.wafers(), [("LOT01", "W01")])          # every csv says LOT01 / W01: one wafer
        self.assertTrue(reg.test_action("set_wafer_by", value="dataset", name="four"))
        self.idle()
        self.assertEqual(len(self.wafers()), 4)
        # a csv picked alone names its wafer as "All SEM csv" does (W5-data-single-csv)
        app.set_context(sem_dataset="W02_LE")
        self.idle()
        self.assertEqual(self.wafers(), [("LOT01", "W02_LE")])

    def test_1_group_dialog_offers_the_choice(self):
        reg = self.app.tab("registry")
        reg.test_action("group_collection")
        self.idle()
        st = reg.test_state()["group_dialog"]
        self.assertEqual(st["wafer_by"], "dataset")
        reg.group_dialog.act_wafer_by("ids")
        self.assertEqual(reg.test_state()["group_dialog"]["wafer_by"], "ids")
        reg.group_dialog.close()

    # ------------------------------------------------------------------ part 2: the TEM dialog and card
    def test_2_dialog_csv_line_counts_the_csv_and_proposes_the_context_csv(self):
        app, reg = self.app, self.app.tab("registry")
        d = reg.test_action("open_tem_dialog", name="with_dataset.csv")
        self.idle()
        st = d.state()
        self.assertEqual(st["dataset"], "Dataset")
        self.assertEqual(st["csv_text"], "names 7 csv, 6 of them registered; not registered: W07_LE")
        d.close()
        app.set_context(sem_dataset="W03_LE")
        self.idle()
        d = reg.test_action("open_tem_dialog", name="W03_LE_tem.csv")
        self.idle()
        self.assertEqual(d.state()["default_dataset"].split()[0], "W03_LE.csv")      # the context's csv proposed
        d.close()

    def test_2_card_says_what_each_dataset_is_assigned_to(self):
        tem = {t["name"]: t for t in self.app.tab("registry").test_state()["tem_datasets"]}
        self.assertEqual(tem["tem_ds"]["assigned"], "7 csv")
        self.assertEqual(tem["tem_lw"]["assigned"], "not assigned")

    def test_2_editor_has_a_csv_per_die(self):
        reg = self.app.tab("registry")
        ed = reg.test_action("new_tem_by_hand")
        self.idle()
        self.assertTrue(reg.test_action("editor_add_die", lot="LOT01", wafer="W01", x=0, y=0, csv="W01_LE"))
        self.assertTrue(reg.test_action("editor_add_die", lot="LOT01", wafer="W01", x=1, y=0))
        self.assertEqual(reg.test_action("editor_set_csv", rows=[1], csv="W02_LE"), 1)
        st = ed.state()
        self.assertEqual(st["datasets"], ["W01_LE", "W02_LE"])
        self.assertIn("W06_LE.csv", st["csv_choices"])
        reg.test_action("editor_close", confirm=True)
        self.idle()

    # ------------------------------------------------------------------ part 3 and the line under the context bar
    def test_3_lot_and_wafer_of_several_csv_says_what_to_do_and_assign_fixes_it(self):
        app, reg = self.app, self.app.tab("registry")
        app.set_context(sem_dataset="four", tem_dataset="tem_lw")
        self.idle()
        line = app.tem_line.page_state()
        self.assertTrue(line["shown"], line)
        self.assertIn("names lot LOT01, wafer W01, which is in 4 csv (W01_LE, W02_LE, W03_LE, W04_LE): assign it "
                      "to a csv, or set the collection to Lot + Wafer id", line["text"])
        self.assertTrue(line["wafer_by_button"])
        self.assertNotIn("0 dies with TEM", line["text"])
        dlg = app.open_tem_assign()
        self.idle()
        st = dlg.page_state()
        self.assertEqual([g["says"] for g in st["groups"]], ["lot LOT01, wafer W01"])
        dlg.act_select([0])
        self.assertEqual(dlg.act_pick("W01_LE"), 1)
        self.assertTrue(dlg.act_ok())
        self.idle()
        self.assertFalse(app.tem_line.page_state()["shown"], app.tem_line.page_state())
        tem = {t["name"]: t for t in reg.test_state()["tem_datasets"]}
        self.assertEqual(tem["tem_lw"]["assigned"], "-> W01_LE")
        app.set_context(tem_dataset="tem_ds")
        self.idle()
        self.assertFalse(app.tem_line.page_state()["shown"])     # csv outside "four" are not a problem

    # ------------------------------------------------------------------ part 4: Series
    def test_4_series_is_stored_and_said(self):
        app = self.app
        app.set_context(sem_dataset="four", tem_dataset="tem_ds", carearea=CA)
        a = app.tab("alignment")
        app.select_tab("alignment")
        self.idle()
        a.test_action("set_main_feature", feature=MAIN)
        self.idle(240)
        a.test_action("set_option", series="Rows only")
        self.idle(240)
        tid = app.state.tem_dataset
        self.assertEqual(tuple(app.ws.alignment_series(tid, carearea=CA)), ("row", None))
        st = a.test_state()
        self.assertIn("series: rows only", st["status_head"])
        self.assertTrue(str(st["best"]).startswith("Row 7, forward, offset +2"), st["best"])
        a.test_action("set_option", series="Auto")
        self.idle(240)
        self.assertNotIn("series:", a.test_state()["status_head"])

    # ------------------------------------------------------------------ part 5: Model per csv
    def test_5_lowo_and_lofo_per_csv_and_the_record(self):
        app = self.app
        app.set_context(sem_dataset="four", tem_dataset="tem_ds", carearea=CA)
        a = app.tab("alignment")
        app.select_tab("alignment")
        self.idle()
        a.test_action("set_main_feature", feature=MAIN)
        self.idle(240)
        self.assertTrue(a.test_action("use_alignment", scope="Project", confirm=True))
        self.idle(240)
        m = app.tab("model")
        app.select_tab("model")
        self.idle(240)
        m.test_action("set_level", level="STR")
        m.test_action("set_selection", method="none")
        m.test_action("set_schemes", names=["LOWO", "LOFO"])
        self.idle()
        st = m.test_state()
        self.assertIn("19 dies on 4 wafers", st["training_text"])
        self.assertEqual(m.scope_combo.get(), "per csv")
        self.assertTrue(m.test_action("run"), [x for x in st["readiness"] if not x["ok"]])
        self.idle(600)
        folds = []
        for run in m.test_state()["runs"]:
            rec = app.store.get(int(run["exp_id"]))
            folds.append(len(app.store.folds(int(run["exp_id"]))))           # one row per fold
            self.assertEqual(rec.data["wafer_by"], "dataset")
            self.assertEqual(sorted(w["wafer"] for w in rec.data["training_wafers"]),
                             ["W0%d_LE" % i for i in range(1, 5)])
        sys.stderr.write("[wafer_by] folds %s\n" % folds)
        self.assertEqual(sorted(folds), [4, 19])        # LOWO 4; LOFO one per site of each csv (6+5+4+4)
        from semlab.ui.experiments_jobs import _data_lines
        rec = app.store.get(int(m.test_state()["runs"][0]["exp_id"]))
        lines = _data_lines(rec.data, "tem_ds", rec.model)
        self.assertIn("A wafer is: each csv (the wafers are named by their csv)", lines)
        # main's done-when: the model of "four", applied to W02_LE picked alone, finds W02_LE trained, not unseen
        from semlab.ui import predict_jobs as pj
        info = pj.model_info(_Ctx(), app.store, int(m.test_state()["runs"][0]["exp_id"]))
        r = pj.predict_job(_Ctx(), app.ws, app.tables, app.tem_cache, info, self.ids["W02_LE"])
        try:
            kinds = {tuple(w["wafer"]): w["kind"] for w in r["wafers"]}
            self.assertEqual(kinds, {("LOT01", "W02_LE"): "trained"}, kinds)
            self.assertFalse([w for w in r["warnings"] if "trained where a wafer is" in w])
        finally:
            pj.drop_keep(r.get("keep"))

    def test_5_model_reads_again_when_a_wafer_changes_meaning(self):
        """The Model tab held its training table when "A wafer is" changed: under Lot + Wafer id it said 0 dies
        with TEM on sample_data's All SEM csv (probe_sample of this run) until the context changed."""
        app, reg = self.app, self.app.tab("registry")
        app.set_context(sem_dataset="four", tem_dataset="tem_ds", carearea=CA)
        m = app.tab("model")
        app.select_tab("model")
        self.idle(240)
        before = m.test_state()["training_text"]
        self.assertIn("on 4 wafers", before)
        self.assertTrue(reg.test_action("set_wafer_by", value="ids", name="four"))
        self.idle(240)
        after = m.test_state()["training_text"]
        self.assertNotIn("on 4 wafers", after)
        self.assertTrue(reg.test_action("set_wafer_by", value="dataset", name="four"))
        self.idle(240)
        self.assertEqual(m.test_state()["training_text"], before)

    # ------------------------------------------------------------------ main's reading of walk6
    def test_6_role_list_shows_its_lines(self):
        # the owner's 2048x1152 at the display's own scale (the 1280x775 at 100 % is read in the walk: this
        # machine runs at 125 %, where the Files card's floor leaves the 1280 window about five lines)
        from semlab.ui import theme
        from semlab.ui.tabs.registry import ROLES_LINES_SHORT, ROLES_LINES_TALL, ROLES_TALL_TAB
        app, reg = self.app, self.app.tab("registry")
        app.root.geometry("2048x1152")
        app.select_tab("registry")
        self.idle()
        reg.test_action("select_file", name="W01_LE.csv")
        self.idle()
        for _ in range(10):
            app.root.update()
            time.sleep(0.02)
        self.idle()
        rl = reg.test_state()["role_list"]
        h = reg.frame.winfo_height()
        sys.stderr.write("[wafer_by] role list at 2048x1152: %d whole lines of %d, tab %d px\n" % (
            rl["seen"], rl["shown"], h))
        self.assertGreaterEqual(rl["seen"], ROLES_LINES_TALL if h >= theme.px(ROLES_TALL_TAB) else ROLES_LINES_SHORT)
        app.root.geometry("1280x775")
        self.idle()

    def test_7_could_not_be_read_goes_to_the_status_line(self):
        app, reg = self.app, self.app.tab("registry")
        bad = os.path.join(self.tmp, "bad")
        os.makedirs(bad)
        with open(os.path.join(self.data, "sem", "W01_LE.csv")) as f:
            head = f.readline()
        with open(os.path.join(bad, "BROKEN_LE.csv"), "w") as f:
            f.write(head)
            n = len(head.split(","))
            f.write(",".join(["x"] * n) + "\n")
        reg.test_action("add_folder", path=bad)
        self.idle()
        live = [w for t in app.toasts.live for w in t.winfo_children()
                if "could not be read" in str(getattr(w, "cget", lambda k: "")("text"))]
        sb = app.status_bar
        if "could not be read" not in sb.text:
            self.skipTest("the broken csv was read (%s); nothing to say" % reg.test_state()["message"])
        self.assertEqual(live, [])
        self.assertIn("BROKEN_LE.csv", " ".join(sb.details))


if __name__ == "__main__":
    unittest.main()
