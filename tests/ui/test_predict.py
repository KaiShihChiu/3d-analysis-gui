"""Predict (ui.md 8, D-12, D-25, D-28): a model trained on two wafers applied to the five wafers of the
project's three csv, the inference output, its filters, Save output and Cancel; the 1280 fixes of
W3-ui-tabs-c (the Result page's charts take turns, the status bar's notes open).

One application serves the module: the fixture project (LOT01_grid with 2 wafers, LOT02_grid with 2,
LOT03_fewer_rows with 1), TEM tem_row7 (24 dies of LOT01), Row 7 aligned for the project, one STR LOWO
run. Everything is driven through the test hook and waits for the application to be idle.
"""
import gc
import os
import shutil
import sys
import tempfile
import time
import unittest
from unittest import mock

from tests.ui.fixtures import make_project
from tests.ui.helpers import background_root, check_budget, idle_lateness

_DATA = {}
MAIN = "GLR_FSW_L0"
APPENDED = ["TEM_PRED", "TEM_PRED_DIE", "TEM", "TEM_DIE", "RESIDUAL", "RESIDUAL_DIE", "STRUCTURE", "ORD", "ROW",
            "COL", "HAS_TEM", "SEEN", "SOURCE"]


def setUpModule():
    _DATA["tmp"] = tempfile.mkdtemp(prefix="semlab-predict-data-")
    _DATA["data"] = make_project(os.path.join(_DATA["tmp"], "data"), line=False)


def tearDownModule():
    shutil.rmtree(_DATA.get("tmp", ""), ignore_errors=True)


class PredictApp(unittest.TestCase):
    app = None

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="semlab-predict-")
        cls._old_home = os.environ.get("SEMLAB_HOME")
        os.environ["SEMLAB_HOME"] = os.path.join(cls.tmp, "home")
        from semlab.ui.app import App
        cls.app = App(workspace=os.path.join(cls.tmp, "ws"), test_mode=True)
        app = cls.app
        from semlab.ui import background
        sys.stderr.write("[background] %s root: %s\n" % (cls.__name__, background.mode_of(app.root)))
        assert app.wait_idle(60), "the project did not open"
        reg = app.tab("registry")
        reg.test_action("add_folder", path=_DATA["data"])
        assert app.wait_idle(120), "the scan did not finish"
        assert reg.test_action("create_tem_dataset", name="tem_row7.csv", dataset_name="tem_row7")
        assert app.wait_idle(60)
        app.set_context(sem_dataset="LOT01_grid", carearea="LE500", tem_dataset="tem_row7")
        assert app.wait_idle(60)
        app.ws.set_main_feature(app.state.tem_dataset, MAIN, carearea="LE500")
        a = app.tab("alignment")
        app.select_tab("alignment")
        assert app.wait_idle(60)
        assert a.test_state()["best"] == "Row 7, forward, offset +2", a.test_state()["best"]
        assert a.test_action("use_alignment", scope="Project", confirm=True)
        assert app.wait_idle(60)
        app.select_tab("model")
        assert app.wait_idle(60)
        m = cls.m = app.tab("model")
        m.test_action("set_level", level="STR")
        m.test_action("set_selection", method="auto")
        m.test_action("set_alphas", kind="Default")
        m.test_action("pool_all")
        m.test_action("set_schemes", names=["LOWO"])
        assert app.wait_idle(60)
        assert m.test_action("run")
        assert app.wait_idle(300), "the run did not finish"
        assert m.test_state()["runs"], m.test_state()["message"]
        app.select_tab("experiments")
        assert app.wait_idle(60)
        cls.e = app.tab("experiments")
        cls.all_label = next(lab for v, lab in app.context_bar.options("sem_dataset") if str(lab).startswith("All SEM"))

    @classmethod
    def tearDownClass(cls):
        if cls.app is not None:
            cls.app.close()
            cls.app.jobs.shutdown(wait=True)
            cls.app = cls.m = cls.e = None      # W6-ui-after-scope: a closed App held by its class stayed whole
        gc.collect()
        if cls._old_home is None:
            os.environ.pop("SEMLAB_HOME", None)
        else:
            os.environ["SEMLAB_HOME"] = cls._old_home
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def idle(self, timeout=180):
        self.assertTrue(self.app.wait_idle(timeout), "the application did not become idle")

    def on_all(self):
        """The model applied to "All SEM csv" (5 wafers of 3 csv); returns the page's state."""
        e = self.e
        self.app.select_tab("experiments")
        if e.test_state()["predict"].get("model") is None:
            self.assertTrue(e.test_action("predict"))
            self.idle()
        if e.test_state()["predict"]["target_label"] != self.all_label:
            e.test_action("set_target", value=self.all_label)
            self.idle()
        p = e.test_state()["predict"]
        self.assertEqual(p["message"].split(":")[0] if p["fix"] else "", "", p["message"])
        self.assertEqual(self.app.errors, [])
        return p


class _PredictPageCases(object):
    def test_two_training_wafers_applied_to_five(self):
        st = self.e.test_state()
        self.assertTrue(st["experiments"], st)
        p = self.on_all()
        kinds = sorted(w["kind"] for w in p["wafers"])
        self.assertEqual(kinds, ["trained", "trained", "unseen", "unseen", "unseen"], p["wafers"])
        for w in p["wafers"]:
            if w["kind"] == "trained":
                self.assertTrue(w["seen"].startswith("trained (12 of "), w)
                self.assertEqual(w["wafer"][0], "LOT01")
                self.assertTrue(w["rmse"] == w["rmse"], w)          # the training wafers have TEM
            else:
                self.assertEqual(w["seen"], "unseen")
                self.assertFalse(w["rmse"] == w["rmse"], w)         # no TEM on the unseen wafers
        self.assertIn("training dies: RMSE", p["score_line"])
        self.assertIn("(not validation)", p["score_line"])
        self.assertEqual(p["counts"]["csv"], 3)
        self.assertEqual(p["counts"]["unseen_wafers"], 3)
        self.assertEqual(p["counts"]["tem_dies"], 24)
        # the map: an unseen wafer is selected first, nothing ringed; a trained one rings its 12
        self.assertNotEqual(p["picked_wafer"][0], "LOT01")
        self.assertGreater(p["map_n"], 0)
        self.assertEqual(p["map_marked"], 0)
        self.e.test_action("select_wafer", wafer=("LOT01", "LOT01_grid:W01"))    # D-45: named by its csv
        p = self.e.test_state()["predict"]
        self.assertEqual(p["map_marked"], 12)
        self.assertIn("Care area LE500 (the model's)", p["area_text"])

    def test_the_selected_rows_whole_note_shows_under_the_table(self):
        """W3-ui-train-facts: a Note cell is cut ("No prediction: no SEM position of this csv is w..."); the
        selected row's whole note stands under the Files and Wafers tables, and takes no room without one."""
        self.on_all()
        page = self.e.page
        p = self.e.test_state()["predict"]
        self.addCleanup(self.e.test_action, "select_wafer", wafer=p["picked_wafer"])   # the other cases' state
        self.assertEqual((p["wafer_note"], p["files_note"]), ("", ""))     # this fixture's rows have no note
        long = "No prediction: no SEM position of this csv is where the TEM was measured for G1 " * 3
        rows = [list(r) for r in (page.files_table.rows[i] for i in range(len(page.files_table.rows)))]
        noted = rows[:1] + [rows[1][:-1] + [long.strip()]] + rows[2:]
        page.files_table.set_rows(noted)
        page.files_table.select([1])
        page._file_clicked()
        self.assertEqual(self.e.test_state()["predict"]["files_note"], long.strip())
        page.files_table.select([0])
        page._file_clicked()
        self.assertEqual(self.e.test_state()["predict"]["files_note"], "")
        last = len(page.result["wafers"]) - 1
        w = page.result["wafers"][last]
        w["note"] = long.strip()
        try:
            self.e.test_action("select_wafer", wafer=w["wafer"])
            self.assertEqual(self.e.test_state()["predict"]["wafer_note"], long.strip())
            self.app.root.update()      # the lines' keep-in-view callbacks run once (they looped when they re-selected)
            self.idle()
            self.assertEqual(self.e.test_state()["predict"]["files_note"], "")
            t = page.wafer_table      # the note's line took the table's last lines: the selected row stays in view
            self.assertTrue(t._top <= last < t._top + max(1, t._full_rows()), (t._top, t._full_rows(), last))
        finally:
            w["note"] = ""
        self.e.test_action("select_wafer", wafer=page.result["wafers"][1]["wafer"])
        self.assertEqual(self.e.test_state()["predict"]["wafer_note"], "")
        page.files_table.set_rows(rows)

    def test_output_columns_are_the_files_own_then_the_added(self):
        self.on_all()
        page = self.e.page
        out = page.output_frame()
        p = self.e.test_state()["predict"]
        self.assertEqual(p["columns"], [str(c) for c in out.columns])
        self.assertEqual(p["tinted"], APPENDED + ["MODEL", "LEVEL"])
        model_feats = set(page.info["features"])
        by_source = out.attrs["columns_by_source"]
        import pandas as pd
        for name in ("LOT01_grid", "LOT02_grid", "LOT03_fewer_rows"):
            path = os.path.join(_DATA["data"], "sem", name + ".csv")
            header = list(pd.read_csv(path, nrows=0).columns)
            sid = int(self.app.ws.sem_datasets().query("name == @name")["id"].iloc[0])
            feats = set(self.app.ws.load_sem(sid).roles.features)
            own = by_source[name][:-len(APPENDED) - 2]
            self.assertEqual(by_source[name][-len(APPENDED) - 2:], APPENDED + ["MODEL", "LEVEL"])
            # every column that is not a feature is there, under its header, in the file's order
            non_feature = [c for c in header if c not in feats]
            self.assertEqual([c for c in own if c in non_feature], non_feature, name)
            self.assertEqual(own, [c for c in header if c in own], name)     # the file's order
            self.assertFalse(model_feats & set(own), name)                    # no model feature
            # one row per row of the file in the care area
            raw = pd.read_csv(path, dtype=str, keep_default_na=False)
            n_area = int((raw["CAREAREA"].str.replace(" ", "").str.upper().str.contains("500")).sum()) \
                if "CAREAREA" in raw.columns else len(raw)
            self.assertEqual(int((out["SOURCE"] == name).sum()), n_area, name)

    def test_tem_only_on_dies_with_tem(self):
        self.on_all()
        out = self.e.page.output_frame()
        import numpy as np
        has = out["HAS_TEM"].fillna(0).to_numpy(dtype=int) == 1
        self.assertTrue(np.array_equal(np.isfinite(out["TEM_DIE"].to_numpy(dtype=float)), has))
        tem = np.isfinite(out["TEM"].to_numpy(dtype=float))
        self.assertTrue(tem.any())
        self.assertFalse((tem & ~has).any())                  # no structure TEM on a die without TEM
        self.assertFalse((has & (out["SEEN"].astype(str).to_numpy() == "new")).any())
        self.assertTrue(np.isfinite(out["TEM_PRED_DIE"].to_numpy(dtype=float)).all())

    def test_filters_and_sort_do_not_recompute(self):
        self.on_all()
        page = self.e.page
        r0 = page.result
        out = page.output_frame()
        self.e.test_action("set_page", page="output")
        self.idle()
        # the filters work on the csv shown (W3-ui-predict-per-csv: the page holds one csv's rows)
        st = self.e.test_state()["predict"]
        out = out.loc[out["SOURCE"].astype(str) == st["shown_csv"]]
        self.assertEqual(st["shown_rows"], len(out))
        n_new = int((out["SEEN"].astype(str) == "new").sum())
        n_tem = int((out["HAS_TEM"].fillna(0).astype(int) == 1).sum())
        self.e.test_action("set_filters", only_tem=False, only_unseen=True)
        self.idle()
        self.assertEqual(self.e.test_state()["predict"]["n_shown"], n_new)
        self.e.test_action("set_filters", only_tem=True, only_unseen=False)
        self.idle()
        self.assertEqual(self.e.test_state()["predict"]["n_shown"], n_tem)
        self.e.test_action("set_filters", only_tem=True, only_unseen=True)
        self.idle()
        self.assertEqual(self.e.test_state()["predict"]["n_shown"],
                         int(((out["SEEN"].astype(str) == "new") & (out["HAS_TEM"].fillna(0).astype(int) == 1)).sum()))
        self.e.test_action("set_filters", only_tem=False, only_unseen=False)
        self.e.test_action("sort_output", key="TEM_PRED", ascending=False)
        self.idle()
        st = self.e.test_state()["predict"]
        self.assertEqual(st["sort"], ("TEM_PRED", False))
        t = page.out_table
        j = [c.key for c in t.columns].index("TEM_PRED")
        first = [t.rows[t.view_row(i)][j] for i in range(3)]
        self.assertEqual(first, sorted(first, reverse=True))
        self.assertGreaterEqual(first[0], float(out["TEM_PRED"].max()) - 1e-12)
        self.assertIs(page.result, r0)                         # nothing was computed again
        self.e.test_action("sort_output", key=None)

    def test_save_output_reads_back_equal(self):
        self.on_all()
        page = self.e.page
        out = page.output_frame()
        folder = os.path.join(self.tmp, "saved")
        self.assertTrue(self.e.test_action("save_output", folder=folder, split="source"))
        self.idle()
        st = self.e.test_state()["predict"]
        self.assertFalse(st["saving"])
        from semlab.ui import predict_jobs as pj
        self.assertEqual(sorted(os.path.basename(p) for p in st["save_paths"]),
                         ["LOT01_grid_pred.csv", "LOT02_grid_pred.csv", "LOT03_fewer_rows_pred.csv", pj.SUMMARY_NAME])
        self.assertTrue(st["save_summary"].startswith("3 files written: 3 csv, "), st["save_summary"])
        self.assertIn("24 dies with TEM (ground truth filled); 3 unseen wafers", st["save_summary"])
        self.assertIn("(and %s)" % pj.SUMMARY_NAME, st["save_summary"])
        # the summary beside the files: one line per csv in the owner's words (W3-ui-tabs-g)
        with open(os.path.join(folder, pj.SUMMARY_NAME), encoding="utf-8") as fh:
            text = fh.read()
        for f in self.e.page.result["files"]:
            self.assertIn("- %s: %s rows, %d dies, %d with TEM" % (f["name"], "{:,}".format(f["rows"]), f["dies"],
                                                                   f["tem_dies"]), text)
        import numpy as np
        import pandas as pd
        for path in st["save_paths"]:
            if os.path.basename(path) == pj.SUMMARY_NAME:
                continue
            name = os.path.basename(path)[:-len("_pred.csv")]
            back = pd.read_csv(path, encoding="utf-8-sig", dtype=str, keep_default_na=False)
            part = out.loc[out["SOURCE"] == name, out.attrs["columns_by_source"][name]].reset_index(drop=True)
            self.assertEqual(list(back.columns), list(part.columns))
            self.assertEqual(len(back), len(part))
            for c in part.columns:
                if pd.api.types.is_numeric_dtype(part[c].dtype):
                    a = pd.to_numeric(back[c].replace("", np.nan)).to_numpy(dtype=float)
                    b = pd.to_numeric(part[c], errors="coerce").to_numpy(dtype=float, na_value=np.nan)
                    self.assertTrue(np.allclose(a, b, equal_nan=True, rtol=1e-12, atol=0), (name, c))
                else:
                    self.assertEqual(back[c].tolist(), part[c].astype(object).where(part[c].notna(), "")
                                     .astype(str).tolist(), (name, c))
        # the toast's action opens the folder; in a test it is only recorded (D-18)
        self.e.test_action("open_folder", folder=folder)
        self.assertEqual(self.e.test_state()["predict"]["opened"], folder)
        # a new prediction drops the former save's words (walk7: "1 file written ... LOT03_W02" stayed
        # under All SEM csv)
        self.e.page.act_predict()
        self.idle()
        st = self.e.test_state()["predict"]
        self.assertEqual((st["save_summary"], st["save_paths"]), ("", []))

    def test_cancel_between_files_leaves_whole_files(self):
        self.on_all()
        out = self.e.page.output_frame()
        files = self.e.page.result["files"]
        from semlab.ui import predict_jobs as pj

        class Ctx(object):
            def __init__(self):
                self.files = 0

            def cancelled(self):
                return self.files >= 1          # cancel once the first file has begun

            def progress(self, f, m=""):
                if m.startswith("Writing"):
                    self.files += 1

            def check(self):
                pass
        folder = os.path.join(self.tmp, "cancelled")
        from semlab.data import Cancelled
        written = []
        with self.assertRaises(Cancelled):
            pj.save_output_job(Ctx(), files, folder, "source", written)
        names = sorted(os.listdir(folder))
        self.assertEqual(names, ["LOT01_grid_pred.csv"])      # one whole file, no part of another
        self.assertEqual([os.path.basename(p) for p in written], names)   # the page names what was written
        with self.assertRaises(Cancelled):                     # one file: nothing, not a part of it
            pj.save_output_job(Ctx(), files, os.path.join(self.tmp, "cancelled_one"), "one")
        self.assertEqual(os.listdir(os.path.join(self.tmp, "cancelled_one")), [])
        import pandas as pd
        back = pd.read_csv(os.path.join(folder, names[0]), encoding="utf-8-sig", dtype=str)
        self.assertEqual(len(back), int((out["SOURCE"] == "LOT01_grid").sum()))
        # through the page: Cancel right after Save; every file there is whole
        folder2 = os.path.join(self.tmp, "cancelled2")
        self.assertTrue(self.e.test_action("save_output", folder=folder2, split="source"))
        self.e.test_action("cancel_save")
        self.idle()
        st = self.e.test_state()["predict"]
        self.assertFalse(st["saving"])
        # the words are said at the click; the thread may still be in a file: what is on disk once it has
        # stopped (no staging folder left) must still be what they name (walk4 P07)
        import time
        t0 = time.time()
        while time.time() - t0 < 20 and os.path.isdir(folder2) and \
                any(n.startswith(".semlab-saving-") or n.endswith(".tmp") for n in os.listdir(folder2)):
            time.sleep(0.05)
        time.sleep(0.3)
        if st["save_summary"].startswith("Cancelled"):
            # the words name the whole files written
            on_disk = sorted(os.listdir(folder2)) if os.path.isdir(folder2) else []
            self.assertEqual(sorted(os.path.basename(p) for p in st["save_written"]), on_disk)
            if on_disk:
                self.assertIn("%d of 3 files written whole (" % len(on_disk), st["save_summary"])
                self.assertIn(on_disk[0], st["save_summary"])
            else:
                self.assertEqual(st["save_summary"], "Cancelled: no file was written.")
        for n in (os.listdir(folder2) if os.path.isdir(folder2) else []):
            if n == pj.SUMMARY_NAME:        # written after every file: the save was not cancelled in time
                continue
            self.assertTrue(n.endswith("_pred.csv"), n)
            src = n[:-len("_pred.csv")]
            back = pd.read_csv(os.path.join(folder2, n), encoding="utf-8-sig", dtype=str)
            self.assertEqual(len(back), int((out["SOURCE"] == src).sum()))

    def test_cancel_inside_a_file_puts_nothing_more(self):
        """Cancel at the click closes the ledger while the job is inside a file: that file is not put in
        place, so the words said at the click stay true (walk4 P07: "no file was written" and then
        LOT01_W01_pred.csv appeared)."""
        self.on_all()
        files = self.e.page.result["files"]
        from semlab.ui import predict_jobs as pj
        from semlab.data import Cancelled

        class Ctx(object):
            def __init__(self, ledger, at):
                self.ledger, self.at, self.n = ledger, at, 0

            def cancelled(self):
                return False                     # the job manager's flag is not seen by the thread in time

            def progress(self, f, m=""):
                if m.startswith("Writing"):
                    self.n += 1
                    if self.n == self.at:
                        self.said = self.ledger.close()      # the click, while this file is being written

            def check(self):
                pass
        for at, split, expect in ((1, "source", []), (2, "source", ["LOT01_grid_pred.csv"]), (1, "one", [])):
            folder = os.path.join(self.tmp, "inside-%s-%d" % (split, at))
            ledger = pj.SaveLedger()
            ctx = Ctx(ledger, at)
            with self.assertRaises(Cancelled):
                pj.save_output_job(ctx, files, folder, split, ledger, summary="s\n")
            on_disk = sorted(os.listdir(folder))
            self.assertEqual(on_disk, expect, (split, at))                       # no staging folder, no .tmp
            self.assertEqual(sorted(os.path.basename(p) for p in ctx.said), expect)
            self.assertEqual(sorted(os.path.basename(p) for p in ledger), expect)

    def test_one_file(self):
        self.on_all()
        out = self.e.page.output_frame()
        folder = os.path.join(self.tmp, "one")
        self.assertTrue(self.e.test_action("save_output", folder=folder, split="one"))
        self.idle()
        st = self.e.test_state()["predict"]
        self.assertEqual([os.path.basename(p) for p in st["save_paths"]], ["predictions.csv", "prediction_summary.txt"])
        import pandas as pd
        back = pd.read_csv(st["save_paths"][0], encoding="utf-8-sig", dtype=str)
        self.assertEqual(len(back), len(out))
        self.e.test_action("save_output", folder=os.path.join(self.tmp, "again"), split="source")
        self.idle()

    def test_one_csv_at_a_time_equals_the_stack(self):
        """W3-ui-predict-per-csv: the collection is predicted one csv at a time; each csv's file is the
        one the stacked collection gave (built here as Predict built it before: one prediction table and
        one inference output over every csv), byte for byte, and so are the wafers' numbers."""
        self.on_all()
        page = self.e.page
        r = page.result
        self.assertFalse(r["whole"])
        ref, rep = _stacked_output(self.app, page.info, page.target)
        import filecmp
        from semlab.data import write_inference_csv
        from semlab.ui import predict_jobs as pj
        a = os.path.join(self.tmp, "stack_ref")
        b = os.path.join(self.tmp, "per_csv")
        write_inference_csv(ref, a, split="source")
        write_inference_csv(ref, a + "_one", split="one")

        class Ctx(object):
            def progress(self, f=None, m=""):
                pass

            def cancelled(self):
                return False
        pj.save_output_job(Ctx(), r["files"], b, "source")
        pj.save_output_job(Ctx(), r["files"], b + "_one", "one")
        names = sorted(os.listdir(a))
        self.assertEqual(names, sorted(os.listdir(b)))
        self.assertEqual(len(names), 3)
        for n in names:
            self.assertTrue(filecmp.cmp(os.path.join(a, n), os.path.join(b, n), shallow=False), n)
        self.assertTrue(filecmp.cmp(os.path.join(a + "_one", "predictions.csv"),
                                    os.path.join(b + "_one", "predictions.csv"), shallow=False))
        where = rep["where"]
        got = {tuple(w["wafer"]): w for w in r["wafers"]}
        self.assertEqual([tuple(x) for x in where[["LOTID", "WAFERID"]].astype(str).itertuples(index=False)],
                         [tuple(w["wafer"]) for w in r["wafers"]])
        for row in where.itertuples(index=False):
            w = got[(str(row.LOTID), str(row.WAFERID))]
            self.assertEqual((w["kind"], w["n_dies"], w["n_dies_trained"]),
                             (str(row.kind), int(row.n_dies), int(row.n_dies_trained)))
            self.assertAlmostEqual(w["outside"], float(row.outside), places=12)
        # n_imputed (a field of the result, not shown) differs on purpose: the stack also counted the rows
        # positions="all" made at its grid's cells that a csv lacks (LOT03_fewer_rows), which no output keeps
        self.assertLessEqual(r["n_imputed"], int(rep["n_imputed"]))
        self.assertEqual(r["counts"]["rows"], len(ref))

    def test_each_member_hands_its_groups_and_table_on(self):
        """E-334 (W4-ui-budgets): a member's prediction table is built from the groups `_member_keys` already
        made of it, and the inference output reads what that table read of the frame (predict_table=), so
        location_groups runs once a member, not three times; the files are those of the stack (test above)."""
        self.on_all()
        page = self.e.page
        import semlab.data as data
        from semlab.data import features as feats
        from semlab.ui import predict_jobs as pj
        from semlab.ui.project import TableCache
        seen = {"bpt": [], "io": [], "lg": 0}
        bpt, io, lg = data.build_predict_table, data.inference_output, feats.location_groups

        def bpt_w(*a, **k):
            out = bpt(*a, **k)
            seen["bpt"].append((k.get("groups"), out))
            return out

        def io_w(sem, *a, **k):
            seen["io"].append((sem.df, k.get("predict_table")))
            return io(sem, *a, **k)

        def lg_w(*a, **k):
            seen["lg"] += 1
            return lg(*a, **k)

        class Ctx(object):
            def progress(self, f=None, m=""):
                pass

            def check(self):
                pass

            def cancelled(self):
                return False
        keep = os.path.join(self.tmp, "keep_e334")
        # every module of semlab.data that holds location_groups under its own name counts its calls
        holders = [m for name, m in list(sys.modules.items())
                   if name.startswith("semlab.data") and m is not None and getattr(m, "location_groups", None) is lg]
        self.assertIn(feats, holders)
        with mock.patch.object(data, "build_predict_table", bpt_w), mock.patch.object(data, "inference_output", io_w):
            for m in holders:
                setattr(m, "location_groups", lg_w)
            try:
                r = pj.predict_job(Ctx(), self.app.ws, TableCache(), self.app.tem_cache, page.info, page.target,
                                   keep=keep)
            finally:
                for m in holders:
                    setattr(m, "location_groups", lg)
        shutil.rmtree(keep, ignore_errors=True)
        n = len(r["files"])
        self.assertEqual(n, 3)
        self.assertEqual(len(seen["bpt"]), n)
        self.assertTrue(all(g is not None and len(g) > 0 for g, _t in seen["bpt"]), [g for g, _t in seen["bpt"]])
        self.assertEqual([id(t) for _df, t in seen["io"]], [id(t) for _g, t in seen["bpt"]])
        self.assertEqual(seen["lg"], n)          # _member_keys' call; neither builder makes them again
        """What the page shows for a large result is bounded: one line per csv in Files, and one csv's rows
        in Output, read on demand; the toolbar of Output fits the window."""
        p = self.on_all()
        page = self.e.page
        files = p["files"]
        self.assertEqual([f["name"] for f in files], ["LOT01_grid", "LOT02_grid", "LOT03_fewer_rows"])
        self.assertEqual(sum(f["rows"] for f in files), p["counts"]["rows"])
        self.assertEqual(sum(f["dies"] for f in files), p["counts"]["dies"])
        self.assertEqual(sum(f["tem_dies"] for f in files), p["counts"]["tem_dies"])
        lot01 = files[0]
        self.assertEqual(lot01["tem_dies"], 24)
        self.assertTrue(lot01["rmse"] == lot01["rmse"] and lot01["rmse_dies"] == 24, lot01)
        self.assertFalse(files[1]["rmse"] == files[1]["rmse"])          # no TEM on LOT02
        self.assertLessEqual(lot01["lo"], lot01["hi"])
        self.e.test_action("set_page", page="files")
        self.idle()
        self.assertEqual(page.files_table.view_len(), 3)
        self.e.test_action("set_page", page="output")
        self.idle()
        st = self.e.test_state()["predict"]
        self.assertEqual(st["shown_csv"], "LOT01_grid")
        self.assertEqual(st["held_rows"], lot01["rows"])
        self.assertLess(st["held_rows"], p["counts"]["rows"])
        page.act_show_csv("LOT02_grid")
        self.idle()
        st = self.e.test_state()["predict"]
        self.assertEqual((st["shown_csv"], st["shown_rows"], st["n_shown"]),
                         ("LOT02_grid", files[1]["rows"], files[1]["rows"]))
        out = page.output_frame()
        self.assertEqual(st["columns"], out.attrs["columns_by_source"]["LOT02_grid"])
        page.update_idletasks()
        self.assertLessEqual(page.output_bar.winfo_reqwidth(), page.winfo_width(),
                             "the Output toolbar is wider than the page")
        page.act_show_csv("LOT01_grid")
        self.idle()

    def test_a_missing_feature_is_named(self):
        self.on_all()
        page = self.e.page
        info = dict(page.info)
        info["model"] = dict(info["model"])
        info["model"]["features"] = list(info["model"]["features"]) + ["NO_SUCH_FEATURE"]
        info["model"]["coef"] = list(info["model"]["coef"]) + [0.0]
        try:
            page.set_model(info, page.targets, page.target)
            self.idle()
            st = self.e.test_state()["predict"]
            self.assertIn("NO_SUCH_FEATURE", st["message"])
            self.assertIn("cannot be applied", st["message"])
            self.assertEqual(st["wafers"], [])
        finally:
            self.e.test_action("predict")
            self.idle()


def _stacked_output(app, info, sem_key):
    """The inference output of `sem_key` as Predict made it before W3-ui-predict-per-csv: the collection
    stacked (prepare_table), one prediction table at every position, one inference output."""
    from semlab.data import build_predict_table, inference_output
    from semlab.ml import FinalModel, predict, predict_report
    from semlab.ui.project import TableCache, prepare_table, resolved_alignments

    class Ctx(object):
        def progress(self, f=None, m=""):
            pass

        def check(self):
            pass

        def cancelled(self):
            return False
    model = FinalModel.from_dict(info["model"])
    prep = prepare_table(Ctx(), app.ws, TableCache(), sem_key, info["carearea"])
    resolved, _pair, overrides = resolved_alignments(app.ws, prep, int(info["tem_id"]))
    aligns = {k: r.spec for k, r in resolved.items()}
    tem = app.tem_cache.get(app.ws, int(info["tem_id"]), sem_key)      # tem_for of the collection (W5)
    pdf = build_predict_table(prep.df, list(prep.features), aligns, overrides, positions="all", tem=tem).df
    pdf = pdf.assign(TEM_PRED=predict(model, pdf))
    rep = predict_report(model, pdf, level="STR")
    pdf["SEEN"] = rep["seen"]
    out = inference_output(prep.table, pdf, tem=tem, alignments=aligns, wafer_alignments=overrides,
                           extra={"MODEL": info.get("model_label") or "%s (#%d)" % (info["name"], int(info["exp_id"])),
                                  "LEVEL": "STR"}, carearea=prep.area)
    return out, rep


class _FoldCases(object):
    def test_run_list_and_notes_fold(self):
        self.on_all()
        e = self.e
        e.test_action("show_runs", show=False)
        self.assertFalse(e.test_state()["runs_shown"])
        e.test_action("show_runs", show=True)
        self.assertTrue(e.test_state()["runs_shown"])
        page = e.page
        notes = page.page_state()["warnings"]
        if len(notes) > 1:
            self.assertTrue(page.page_state()["message"].startswith("%d notes. " % len(notes)))
            page.act_show_notes(True)
            self.assertEqual(page.page_state()["message"], "\n".join(notes))
            page.act_show_notes(False)


class _SmallFixCases(object):
    def test_result_charts_take_turns_when_narrow(self):
        m = self.m
        self.app.select_tab("model")
        self.idle()
        m._fit_result(400)
        self.assertEqual(m.test_state()["result_charts"], "parity")
        m.test_action("set_result_chart", which="features")
        self.assertEqual(m.test_state()["result_charts"], "features")
        m._fit_result(3000)
        self.assertEqual(m.test_state()["result_charts"], "both")

    def test_status_notes_open_all(self):
        from semlab.ui import background
        app = self.app
        app.set_status("x.csv: 3 notes: first (and 2 more)", "warn", details=["first", "second", "third"],
                       title="Notes of x.csv")
        self.assertIn("click for all", app.status_bar.text)
        # W3-ui-train-facts: one hint, not "click here to read them   (click for all)"
        app.set_status("All SEM csv: 7 notes, click here to read them", "warn", details=list("abcdefg"),
                       title="Notes")
        self.assertEqual(app.status_bar.text, "All SEM csv: 7 notes, click here to read them")
        app.set_status("x.csv: 3 notes: first (and 2 more)", "warn", details=["first", "second", "third"],
                       title="Notes of x.csv")
        top = app.status_bar.open_details()
        try:
            self.assertIsNotNone(top)
            self.assertTrue(background.is_background(top))
            app.root.update_idletasks()
            text = top.winfo_children()[0].get("1.0", "end-1c")
            self.assertEqual(text, "- first\n- second\n- third")
        finally:
            top.destroy()


class FilesWordsTest(unittest.TestCase):
    """W3-ui-align-large look faults 4 and 5: a csv without predictions shows no Dies count and says why."""

    def test_a_csv_without_prediction_says_why(self):
        from semlab.ui import predict_jobs as pj
        off = ("LOT03_W02: G1 (GLR_FSW_L0, GLR_BSW_L0): the alignment Row at y 2.95, forward, first TEM structure "
               "at x 1.4 (Row 9, forward, offset +2 on the grid it was found on) is not on this csv's grid: No row.")
        none = {"name": "LOT03_W02", "rows": 32100, "dies": 0, "lo": float("nan"), "notes": [off, "x LOT03_W02"]}
        done = {"name": "LOT01_W01", "rows": 100, "dies": 5, "lo": 9.1, "notes": []}
        self.assertFalse(pj.has_prediction(none))
        self.assertTrue(pj.has_prediction(done))
        note = pj.file_note(none)
        self.assertTrue(note.startswith("No prediction: no SEM position of this csv is where the TEM was measured "
                                        "for G1"), note)
        self.assertTrue(note.endswith("(+1 more in Notes)"), note)
        self.assertEqual(pj.file_note(done), "")
        self.assertEqual(pj.file_note({"name": "a", "rows": 5, "lo": None}), "No row of this csv was predicted.")


class PredictTest(_PredictPageCases, _FoldCases, _SmallFixCases, PredictApp):
    """One application for every case (its setup trains the model once)."""


class LargeOutputScrollTest(unittest.TestCase):
    """240,000 rows of 30 columns from the frame's arrays: scrolling repaints under 50 ms."""

    def test_scroll_240000_rows(self):
        import numpy as np
        from semlab.ui.widgets.predict import FrameRows
        from semlab.ui.widgets.virtualtable import Column, VirtualTable
        n, k = 240000, 30
        rng = np.random.default_rng(0)
        cols = []
        for j in range(k):
            if j % 3 == 0:
                cols.append(np.array(["LOT%02d" % (i % 7) for i in range(n)], dtype=object))
            else:
                cols.append(rng.normal(size=n))
        root = background_root("1280x775")
        try:
            t = VirtualTable(root, [Column("c%d" % j, tint="#1d4ed8" if j > 20 else None) for j in range(k)])
            t.pack(fill="both", expand=True)
            t.set_rows(FrameRows(cols))
            root.update()
            before = idle_lateness(root)
            worst = 0.0
            t0 = time.perf_counter()
            for step in range(200):
                t.set_top((step * 1201) % (n - 40))
                worst = max(worst, t.repaint())
            took = time.perf_counter() - t0
            after = idle_lateness(root)
            print("[predict output 240,000 rows x 30] repaint worst %.1f ms, 200 scrolls in %.2f s" % (worst, took))
            check_budget(self, worst < 50.0, "repaint of 240,000 rows under 50 ms", [before, after],
                         readings=[("ui.predict_output_240k.repaint_worst", worst, 50.0)])
            t.set_rows(FrameRows(cols, np.flatnonzero(cols[1] > 0)))
            root.update()
            self.assertLess(len(t.rows), n)
        finally:
            root.destroy()
            gc.collect()


if __name__ == "__main__":
    unittest.main()
