"""Experiments as the record (ui.md 8, W3-ui-experiments): the detail pages, notes and tags saved as you
type (never losing a keystroke when the selection changes, there after reopening the workspace), the
filter, Load settings into Model (Run again gives the same numbers), Compare, Export, Delete (a
registered model keeps working) and the list at 2,000 runs.

One application serves the module: the fixture project, TEM tem_row7 (24 dies of LOT01), Row 7 aligned
for the project, three runs: LOWO auto, LOWO with every feature (selection none), LODO auto.
"""
import gc
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import time
import unittest

from semlab.ui import experiments_jobs as xj
from tests.ui.fixtures import make_project

_DATA = {}
MAIN = "GLR_FSW_L0"


def setUpModule():
    _DATA["tmp"] = tempfile.mkdtemp(prefix="semlab-exps-data-")
    _DATA["data"] = make_project(os.path.join(_DATA["tmp"], "data"), line=False)


def tearDownModule():
    shutil.rmtree(_DATA.get("tmp", ""), ignore_errors=True)


def _open_app(ws):
    from semlab.ui.app import App
    app = App(workspace=ws, test_mode=True)
    from semlab.ui import background
    sys.stderr.write("[background] ExperimentsTest root: %s\n" % background.mode_of(app.root))
    assert app.wait_idle(60), "the project did not open"
    return app


def _close(app):
    app.close()
    app.jobs.shutdown(wait=True)
    gc.collect()


class ExperimentsTest(unittest.TestCase):
    app = None

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="semlab-exps-")
        cls._old_home = os.environ.get("SEMLAB_HOME")
        os.environ["SEMLAB_HOME"] = os.path.join(cls.tmp, "home")
        cls.ws = os.path.join(cls.tmp, "ws")
        app = cls.app = _open_app(cls.ws)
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
        assert a.test_action("use_alignment", scope="Project", confirm=True)
        assert app.wait_idle(60)
        app.select_tab("model")
        assert app.wait_idle(60)
        m = cls.m = app.tab("model")
        m.test_action("set_level", level="STR")
        m.test_action("set_alphas", kind="Default")
        m.test_action("pool_all")
        cls.exp_ids = []
        for method, scheme in (("auto", "LOWO"), ("none", "LOWO"), ("auto", "LODO")):
            m.test_action("set_selection", method=method)
            m.test_action("set_schemes", names=[scheme])
            assert app.wait_idle(60)
            assert m.test_action("run")
            assert app.wait_idle(300), "the run did not finish"
            cls.exp_ids.append(int(m.test_state()["runs"][0]["exp_id"]))
        app.select_tab("experiments")
        assert app.wait_idle(60)
        cls.e = app.tab("experiments")

    @classmethod
    def tearDownClass(cls):
        if cls.app is not None:
            _close(cls.app)
            cls.app = cls.m = cls.e = None      # W6-ui-after-scope: a closed App held by its class stayed whole
        if cls._old_home is None:
            os.environ.pop("SEMLAB_HOME", None)
        else:
            os.environ["SEMLAB_HOME"] = cls._old_home
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def idle(self, timeout=180):
        self.assertTrue(self.app.wait_idle(timeout), "the application did not become idle")

    def show(self):
        self.app.select_tab("experiments")
        self.idle()
        if self.e.test_state()["filter"]:
            self.e.test_action("set_filter", text="")

    # ------------------------------------------------------------------ 0 D-34 on screen
    def test_0_pruning_shown_on_the_model_tab_and_in_the_record(self):
        """E-177: the prune tick (on), the run's config carries it, prune_note under the selected
        features, the four fold columns on both Folds pages."""
        m = self.m
        auto, none, lodo = self.exp_ids
        st = m.test_state()
        self.assertTrue(st["prune"])
        for col in ("k_ranked", "pruned", "inner_before", "inner_after"):
            self.assertIn(col, st["fold_columns"])
        self.assertEqual(st["fold_columns"][-1], "selected")        # the long list last, the four in view
        from semlab.ml import ExperimentStore
        store = ExperimentStore(self.app.ws.db_path, self.app.ws.root)
        rec = store.get(lodo)
        self.assertIs(rec.config["selection"]["prune"], True)       # sent, not left to from_dict's "off"
        note = str((rec.model or {}).get("prune_note") or "")
        self.assertEqual(st["prune_note"], note)
        self.assertEqual(m.prune_note, note)
        shown = str(m.prune_label.cget("text"))             # one line: whole, or cut in its middle
        self.assertTrue(shown == note or "…" in shown, shown)
        sys.stderr.write("\n[D-34] #%d prune_note: %r; prune tick beside the keep tick: %s\n" % (
            lodo, note, st["prune_beside"]))
        m.test_action("set_prune", on=False)
        self.assertIs(m._setup_dict("LOWO", "STR")["selection"]["prune"], False)
        self.assertIs(self.app.settings.get("model.setup")["prune"], False)
        m.test_action("set_prune", on=True)
        self.assertIs(m._setup_dict("LOWO", "STR")["selection"]["prune"], True)
        # the Experiments detail of the auto run, by its job (the tab's own drawing is test 1's to count)
        from semlab.ui import experiments_jobs as xj

        class Ctx(object):
            def check(self):
                pass

            def progress(self, *a):
                pass
        d = xj.detail_job(Ctx(), store, self.app.ws, auto)
        for col in ("k_ranked", "pruned", "inner_before", "inner_after"):
            self.assertIn(col, d["fold_columns"])
        self.assertIn("Pruning after auto (D-34): on", "\n".join(d["settings"]))
        self.assertIn(str((store.get(auto).model or {}).get("prune_note") or ""), d["selection_line"])
        self.assertEqual(self.app.errors, [])

    # ------------------------------------------------------------------ 1 detail pages
    def test_1_detail_pages_drawn_only_when_shown(self):
        e = self.e
        self.show()
        auto, none, lodo = self.exp_ids
        self.assertEqual([i for i, _ in e.test_state()["experiments"]][:3], [lodo, none, auto])   # newest first
        self.assertEqual(set(e.test_state()["drawn"]), {"summary"})      # the selected run, its first page only
        n0 = e.test_state()["drawn"]["summary"]
        e.test_action("select", exp_id=auto)
        e.test_action("set_page", page="summary")
        self.idle()
        st = e.test_state()
        d = st["detail_data"]
        self.assertEqual(d["id"], auto)
        text = "\n".join(d["summary"])
        self.assertIn("STR  LOWO   R2 ", text)
        self.assertIn("Selection auto: ", text)
        self.assertIn("Ridge alpha ", text)
        self.assertIn("Duration ", text)
        self.assertIn("Versions: ", text)
        self.assertGreater(d["parity"]["n"], 0)
        self.assertTrue(d["selection"])
        self.assertTrue(d["fold_rows"])
        self.assertTrue(any(ln.startswith("Alphas: ") for ln in d["settings"]))
        data = "\n".join(d["data"])
        self.assertIn("SEM data: LOT01_grid", data)
        self.assertIn("TEM dataset: tem_row7", data)
        self.assertIn("Row at y ", data)                     # the alignment by its place (place_label)
        self.assertIn("Features offered (", data)
        self.assertIn("Wafers trained on (", data)
        drawn = st["drawn"]
        self.assertEqual(drawn.get("summary"), n0 + 1)      # the run read again: drawn once more
        for page in ("parity", "features", "folds", "settings", "data"):
            self.assertNotIn(page, drawn)                    # R-48: drawn when shown, not before
        e.test_action("set_page", page="parity")
        self.idle()
        self.assertEqual(e.test_state()["drawn"].get("parity"), 1)
        e.test_action("set_page", page="summary")
        e.test_action("set_page", page="parity")             # the same run: not drawn again
        self.assertEqual(e.test_state()["drawn"].get("parity"), 1)
        e.test_action("select", exp_id=none)
        self.idle()
        st = e.test_state()
        self.assertEqual(st["drawn"].get("parity"), 2)
        self.assertNotIn("features", st["drawn"])
        self.assertIn("Selection none", st["detail_data"]["selection_line"])
        for page in ("features", "folds", "settings", "data"):
            e.test_action("set_page", page=page)
            self.idle()
            self.assertEqual(e.test_state()["drawn"].get(page), 1, page)
        e.test_action("set_page", page="summary")
        self.assertEqual(self.app.errors, [])

    # ------------------------------------------------------------------ 2 notes, tags, filter
    def test_2_notes_and_tags_saved_as_you_type_and_filtered(self):
        e = self.e
        self.show()
        auto, none, lodo = self.exp_ids
        e.test_action("select", exp_id=none)
        self.idle()
        # no event is pumped between these calls: the 500 ms save is still pending when the selection changes
        e.test_action("set_notes", text="every feature forced in")
        e.test_action("set_tags", text="baseline, all-features")
        self.assertNotIn(none, e.test_state()["saved"])
        e.test_action("select", exp_id=auto)
        self.idle()
        st = e.test_state()
        self.assertEqual(st["saved"][none], ("every feature forced in", "baseline, all-features"))
        self.assertEqual(st["notes"], "")                    # the box shows the run now selected
        from semlab.ml import ExperimentStore
        rec = ExperimentStore(self.app.ws.db_path, self.app.ws.root).get(none)
        self.assertEqual((rec.notes, rec.tags), ("every feature forced in", ["baseline", "all-features"]))
        # the filter: name, tags, notes, dataset names, feature names
        for text, want in (("all-features", [none]), ("forced", [none]), ("LODO", [lodo]),
                           ("LOT01_grid", [lodo, none, auto]), ("tem_row7 " + MAIN, [lodo, none, auto]),
                           ("no-such-word", [])):
            e.test_action("set_filter", text=text)
            self.assertEqual([i for i, _ in e.test_state()["experiments"] if i in self.exp_ids], want, text)
        e.test_action("set_filter", text="")
        self.assertEqual(self.app.errors, [])

    # ------------------------------------------------------------------ 3 load settings
    def test_3_load_settings_into_model_and_run_again(self):
        e, m = self.e, self.m
        self.show()
        auto, none, lodo = self.exp_ids
        e.test_action("select", exp_id=auto)
        self.idle()
        m.test_action("set_selection", method="forward")     # something else, to see it restored
        m.test_action("set_schemes", names=["LODO"])
        self.assertTrue(e.test_action("load_settings", exp_id=none))
        self.idle()
        from semlab.ui.tabs import TAB_SPECS
        self.assertEqual(TAB_SPECS[self.app.notebook.index("current")].name, "model")
        st = m.test_state()
        self.assertEqual((st["method"], st["schemes"], st["level"]), ("none", ["LOWO"], "STR"))
        rec_pool = e.test_state()["detail_data"]["pool"]
        self.assertEqual(sorted(st["pool"]), sorted(rec_pool))
        self.assertEqual(m.load_missing, [])
        self.assertIn("Settings of #%d" % none, m.load_text)
        self.assertTrue(m.test_action("run"))
        self.idle(300)
        again = m.test_state()["runs"][0]
        old = next(r for r in self.e.all_runs if int(r["id"]) == none)
        self.assertNotEqual(again["exp_id"], none)
        self.assertAlmostEqual(again["r2"], old["r2"], places=10)
        self.assertAlmostEqual(again["rmse"], old["rmse"], places=10)
        sys.stderr.write("\n[experiments] #%d R2 %.6f RMSE %.6f; run again #%d R2 %.6f RMSE %.6f\n" % (
            none, old["r2"], old["rmse"], again["exp_id"], again["r2"], again["rmse"]))
        self.extra = again["exp_id"]
        self.assertEqual(self.app.errors, [])

    # ------------------------------------------------------------------ 4 compare
    def test_4_compare_three_runs(self):
        e = self.e
        self.show()
        ids = list(self.exp_ids)
        e.test_action("select_many", ids=ids)
        self.assertEqual(sorted(e.test_state()["selection"]), sorted(ids))
        self.assertTrue(e.test_action("compare"))
        self.idle()
        st = e.test_state()
        c = st["compare"]
        self.assertEqual(st["mode"], "compare")
        self.assertEqual(sorted(c["ids"]), sorted(ids))
        rows = {r[0]: r[1:] for r in c["rows"]}
        from semlab.ui.experiments_jobs import Differs
        self.assertTrue(all(isinstance(v, Differs) for v in rows["Validation"]))       # LOWO, LOWO, LODO
        self.assertTrue(all(isinstance(v, Differs) for v in rows["Selection"]))
        self.assertFalse(any(isinstance(v, Differs) for v in rows["Level"]))
        self.assertEqual(len(c["parity"]["y"]), c["parity"]["n"])
        self.assertEqual(len(set(c["parity"]["groups"])), 3)                            # one colour per run
        self.assertTrue(c["features"])
        for page in ("parity", "features", "table"):
            e.test_action("set_compare_page", page=page)
            self.idle()
            self.assertEqual(e.test_state()["drawn"].get("c_" + page), 1, page)
        e.test_action("close_compare")
        self.assertEqual(e.test_state()["mode"], "detail")
        self.assertEqual(self.app.errors, [])

    # ------------------------------------------------------------------ 5 export, delete
    def test_5_export_and_delete(self):
        e = self.e
        self.show()
        auto, none, lodo = self.exp_ids
        folder = os.path.join(self.tmp, "export")
        self.assertTrue(e.test_action("export", folder=folder, ids=[auto, none]))
        self.idle()
        names = sorted(os.listdir(folder))
        self.assertEqual(len([n for n in names if n.endswith(".json")]), 2, names)
        self.assertEqual(len([n for n in names if n.endswith("_predictions.csv")]), 2, names)
        js = [n for n in names if n.startswith("experiment_%d_" % auto) and n.endswith(".json")][0]

        def refuse(word):
            raise ValueError("not strict JSON: %s" % word)

        for n in names:           # walk5: a strict reader takes every exported file (no bare NaN)
            if n.endswith(".json"):
                with open(os.path.join(folder, n), encoding="utf-8") as fh:
                    json.loads(fh.read(), parse_constant=refuse)
        with open(os.path.join(folder, js), encoding="utf-8") as fh:
            d = json.load(fh)
        # and a NaN anywhere becomes null
        self.assertEqual(xj.finite_json({"cross": {"spread": float("nan"), "x": [1.0, float("inf")]}}),
                         {"cross": {"spread": None, "x": [1.0, None]}})
        self.assertEqual((d["id"], d["scheme"]), (auto, "LOWO"))
        self.assertIn("coef", d["model"])
        self.assertTrue(os.path.exists(os.path.join(folder, d["predictions_csv"])))
        # a registered run: Delete says so, and the model keeps working
        self.assertTrue(e.test_action("register_model", exp_id=auto, answer={"name": "kept", "in_use": True}))
        self.idle()
        self.assertFalse(e.test_action("delete", confirm=False, ids=[auto]))
        q = e.test_state()["question"]
        self.assertIn("#%d" % auto, q)
        self.assertIn("kept v1", q)
        self.assertIn("keeps working", q)
        self.assertIn(auto, [i for i, _ in e.test_state()["experiments"]])
        self.assertTrue(e.test_action("delete", confirm=True, ids=[auto]))
        self.idle()
        self.assertNotIn(auto, [i for i, _ in e.test_state()["experiments"]])
        from semlab.ui.models_jobs import registry_of
        v = registry_of(self.app.ws).get("kept", 1)
        self.assertIsNone(v.experiment_id)
        self.assertTrue(v.model["features"])
        self.assertEqual(self.app.errors, [])

    # ------------------------------------------------------------------ 6 the table at 2,000 runs
    def test_6_two_thousand_runs_scroll_and_sort_without_stall(self):
        from tests.ui.helpers import check_budget, idle_lateness
        e = self.e
        self.show()
        con = sqlite3.connect(self.app.ws.db_path)
        try:
            src = max(i for i in self.exp_ids)
            cols = [r[1] for r in con.execute("PRAGMA table_info(experiment)").fetchall() if r[1] != "id"]
            have = con.execute("SELECT COUNT(*) FROM experiment").fetchone()[0]
            sql = "INSERT INTO experiment (%s) SELECT %s FROM experiment WHERE id = ?" % (", ".join(cols), ", ".join(cols))
            for _ in range(2000 - have):
                con.execute(sql, (src,))
            con.commit()
        finally:
            con.close()
        t0 = time.perf_counter()
        e.test_action("reload")
        self.idle(120)
        took = time.perf_counter() - t0
        n = len(e.test_state()["experiments"])
        self.assertEqual(n, 2000)
        root = self.app.root
        before = idle_lateness(root)
        t = e.table
        worst = 0.0
        for step in range(200):
            t.set_top((step * 37) % (n - 10))
            worst = max(worst, t.repaint())
        s0 = time.perf_counter()
        t.sort_by("r2", ascending=False)
        root.update()
        t.sort_by("name", ascending=True)
        root.update()
        sort_ms = (time.perf_counter() - s0) * 1000.0 / 2
        e.test_action("set_filter", text="LODO")
        f0 = time.perf_counter()
        root.update()
        filt_ms = (time.perf_counter() - f0) * 1000.0
        after = idle_lateness(root)
        sys.stderr.write("\n[experiments 2,000 runs] reload %.2f s, repaint worst %.1f ms, sort %.1f ms, "
                         "filter %.1f ms\n" % (took, worst, sort_ms, filt_ms))
        check_budget(self, worst < 50.0 and sort_ms < 50.0, "2,000 runs: repaint and sort under 50 ms", [before, after],
                     readings=[("ui.experiments_2000.repaint_worst", worst, 50.0),
                               ("ui.experiments_2000.sort", sort_ms, 50.0)])
        e.test_action("set_filter", text="")
        t.sort_by(None)
        self.assertEqual(self.app.errors, [])

    # ------------------------------------------------------------------ 7 notes after reopening
    def test_7_notes_there_after_reopening_the_workspace(self):
        auto, none, lodo = self.exp_ids
        _close(self.app)
        type(self).app = None
        app = type(self).app = _open_app(self.ws)
        app.select_tab("experiments")
        self.assertTrue(app.wait_idle(120))
        e = app.tab("experiments")
        self.assertEqual(len(e.test_state()["experiments"]), 2000)
        e.test_action("select", exp_id=none)
        self.assertTrue(app.wait_idle(60))
        st = e.test_state()
        self.assertEqual((st["notes"], st["tags"]), ("every feature forced in", "baseline, all-features"))
        e.test_action("set_filter", text="baseline")
        self.assertEqual([i for i, _ in e.test_state()["experiments"]], [none])
        self.assertEqual(app.errors, [])


if __name__ == "__main__":
    unittest.main()
