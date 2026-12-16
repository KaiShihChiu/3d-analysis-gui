"""Project > Names... and Treat as SEM csv... (ui.md 3, contracts 1.2 and 1.8, D-15, D-39; acceptance
B9 and B10), driven through the test hook on one application.

The fixture project plus `renamed/LOT04_other.csv`: the rows of LOT01_grid as lot LOT04, its key
columns under other headers (X_REL, DIE_X, LOT, WAFER_NO, FOV, LANDING, ...) and its features as
`M1_<name>` but OVL_X / OVL_Y as OverlayX / OverlayY. A model is trained on LOT01_grid (STR, LODO,
GLR_FSW_L0 and OVL_X). The tests run in their order (test_1 .. test_6): each leaves the project as the
next one needs it.
"""
import gc
import os
import shutil
import sys
import tempfile
import unittest

from tests.ui.fixtures import make_project

KEYS = {"WAFERXREL": "X_REL", "WAFERYREL": "Y_REL", "XINDEX": "DIE_X", "YINDEX": "DIE_Y", "LOTID": "LOT",
        "WAFERID": "WAFER_NO", "SITE": "FOV", "CAREAREA": "LANDING", "WAFERRADIUS": "R_WAFER", "RELATIVEID": "POS_ID"}
WORDS = {"OVL_X": "OverlayX", "OVL_Y": "OverlayY"}
MAIN = "GLR_FSW_L0"
POOL = ["GLR_FSW_L0", "OVL_X"]
_DATA = {}


def _renamed(src, dst):
    import pandas as pd
    df = pd.read_csv(src)
    df["LOTID"] = "LOT04"
    feats = [c for c in df.columns if c not in KEYS]
    df = df.rename(columns=dict([(k, v) for k, v in KEYS.items() if k in df.columns] +
                                [(f, WORDS.get(f, "M1_" + f)) for f in feats]))
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    df.to_csv(dst, index=False)


def setUpModule():
    tmp = _DATA["tmp"] = tempfile.mkdtemp(prefix="semlab-names-data-")
    data = _DATA["data"] = make_project(os.path.join(tmp, "data"), line=False)
    _renamed(os.path.join(data, "sem", "LOT01_grid.csv"), os.path.join(data, "renamed", "LOT04_other.csv"))
    _DATA["copy"] = os.path.join(tmp, "copy")
    shutil.copy(os.path.join(data, "renamed", "LOT04_other.csv"), os.path.join(tmp, "LOT04_other.csv"))
    os.makedirs(_DATA["copy"])
    shutil.move(os.path.join(tmp, "LOT04_other.csv"), os.path.join(_DATA["copy"], "LOT04_other.csv"))


def tearDownModule():
    shutil.rmtree(_DATA.get("tmp", ""), ignore_errors=True)


class NamesTest(unittest.TestCase):
    app = None

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="semlab-names-")
        cls._old_home = os.environ.get("SEMLAB_HOME")
        os.environ["SEMLAB_HOME"] = os.path.join(cls.tmp, "home")
        from semlab.ui.app import App
        cls.app = app = App(workspace=os.path.join(cls.tmp, "ws"), test_mode=True)
        from semlab.ui import background
        sys.stderr.write("[background] %s root: %s\n" % (cls.__name__, background.mode_of(app.root)))
        app.root.geometry("1280x775")
        assert app.wait_idle(60), "the project did not open"
        reg = cls.reg = app.tab("registry")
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
        m = app.tab("model")
        m.test_action("set_level", level="STR")
        m.test_action("set_selection", method="none")
        m.test_action("set_alphas", kind="Default")
        m.test_action("set_pool", names=POOL)
        m.test_action("set_schemes", names=["LODO"])
        assert app.wait_idle(60)
        assert m.test_action("run")
        assert app.wait_idle(300), "the run did not finish"
        assert m.test_state()["runs"], m.test_state()["message"]
        cls.e = app.tab("experiments")

    @classmethod
    def tearDownClass(cls):
        if cls.app is not None:
            cls.app.close()
            cls.app.jobs.shutdown(wait=True)
            cls.app = cls.reg = cls.e = None    # W6-ui-after-scope: a closed App held by its class stayed whole
        gc.collect()
        if cls._old_home is None:
            os.environ.pop("SEMLAB_HOME", None)
        else:
            os.environ["SEMLAB_HOME"] = cls._old_home
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def idle(self, timeout=180):
        self.assertTrue(self.app.wait_idle(timeout), "the application did not become idle")
        self.assertEqual(self.app.errors, [])

    def kinds(self):
        files = self.app.ws.files()
        return {os.path.relpath(str(p), os.path.dirname(_DATA["data"])): str(k) for p, k in zip(files["path"], files["kind"])}

    def predict_on(self, label):
        """The trained model applied to `label` (a csv of the context bar); the page's state."""
        e = self.e
        self.app.select_tab("experiments")
        self.idle()
        if e.test_state()["predict"].get("model") is None:
            self.assertTrue(e.test_action("predict"))
            self.idle()
        e.page.act_set_target(label)
        self.idle()
        if e.test_state()["predict"]["target_label"] != label:
            self.fail("target %r not offered: %s" % (label, e.test_state()["predict"]["target_label"]))
        e.page.act_predict()
        self.idle()
        return e.test_state()["predict"]

    def pool_of(self, sem):
        self.app.set_context(sem_dataset=sem, carearea="LE500", tem_dataset="tem_row7")
        self.app.select_tab("model")
        self.idle()
        return [f for f, _g in self.app.tab("model").test_state()["candidates"]]

    # ------------------------------------------------------------------ B9: Treat as SEM csv
    def test_1_other_headers_treated_as_sem_and_remembered(self):
        reg, app = self.reg, self.app
        self.assertEqual(self.kinds()[os.path.join("data", "renamed", "LOT04_other.csv")], "other_csv")
        app.select_tab("registry")
        reg.test_action("select_file", name="LOT04_other.csv")
        self.idle()
        self.assertEqual(reg.test_state()["details"], "other")
        d = reg.test_action("treat_as_sem", name="LOT04_other.csv")
        self.idle()
        st = d.page_state()
        roles = dict(st["rows"])
        self.assertEqual((roles["X_REL"], roles["Y_REL"], roles["DIE_X"], roles["DIE_Y"]),
                         ("X position", "Y position", "Die X", "Die Y"))
        self.assertEqual((roles["LOT"], roles["WAFER_NO"], roles["FOV"], roles["LANDING"]),
                         ("Lot", "Wafer", "Site", "Care area"))
        self.assertEqual(roles["M1_GLR_FSW_L0"], "Feature")
        self.assertTrue(st["apply_enabled"])
        self.assertTrue(st["remember"])                       # ticked by default
        # Apply waits for the four required roles and names the missing one
        d.act_set_role("DIE_X", "Feature")
        st = d.page_state()
        self.assertFalse(st["apply_enabled"])
        self.assertEqual(st["missing"], ["Die X"])
        self.assertIn("Die X", st["message"])
        # W4-ui-budgets: the roles stand in the Registry's RoleList, the line changed from the guess marked
        line = [x for x in st["list"]["lines"] if x["column"] == "DIE_X"][0]
        self.assertEqual((line["role"], line["was"], line["changed"]), ("Feature", "Die X", True))
        self.assertEqual(st["list"]["missing"], ["Die X"])
        self.assertFalse(d.act_apply())
        d.act_set_role("DIE_X", "Die X")
        self.assertTrue(d.page_state()["apply_enabled"])
        geo = st["geometry"].split("+")[0].split("x")
        self.assertLessEqual(int(geo[0]), app.root.winfo_width())
        self.assertLessEqual(int(geo[1]), app.root.winfo_height())
        self.assertTrue(d.act_apply())
        self.idle()
        self.assertFalse(d.alive())
        self.assertEqual(self.kinds()[os.path.join("data", "renamed", "LOT04_other.csv")], "sem_csv")
        ka = app.ws.name_map().key_aliases
        self.assertEqual(ka.get("xindex"), ["DIE_X"])
        self.assertEqual(ka.get("wafer"), ["WAFER_NO"])
        # the same file in another folder is recognised by the scan alone (B9)
        reg.test_action("add_folder", path=_DATA["copy"])
        self.idle(120)
        self.assertEqual(self.kinds()[os.path.join("copy", "LOT04_other.csv")], "sem_csv")

    # ------------------------------------------------------------------ before the feature names
    def test_2_without_the_feature_names_predict_is_refused_with_the_closest(self):
        p = self.predict_on("LOT04_other")
        self.assertEqual(p["fix"], "names", p["message"])
        self.assertIn("lacks the model's features GLR_FSW_L0, OVL_X", p["message"])
        self.assertIn("M1_GLR_FSW_L0 for GLR_FSW_L0", p["message"])
        self.assertIn("Names...", p["message"])
        self.assertEqual(p["map_title"], "")          # no other target's wafer over the empty map (walk1 N09)
        page = self.e.page
        self.assertTrue(page.names_btn.winfo_manager())
        d = page.act_open_names()
        self.idle()
        self.assertEqual(d.page_state()["preview_on"], "LOT04_other.csv  (renamed)")   # the dataset refused
        d.close()
        # the training table of All SEM csv holds the file's own names (the dies= load reads every member)
        pool = self.pool_of(self.all_label())
        self.assertIn("M1_GLR_FSW_L0", pool)
        self.assertIn("OverlayX", pool)

    def all_label(self):
        return next(lab for v, lab in self.app.context_bar.options("sem_dataset") if str(lab).startswith("All SEM"))

    # ------------------------------------------------------------------ the dialog
    def test_3_names_dialog_rules_aliases_preview_and_collision(self):
        app = self.app
        d = self.reg.test_action("names", csv=os.path.join(_DATA["data"], "renamed", "LOT04_other.csv"))
        self.idle()
        st = d.page_state()
        self.assertEqual(st["preview_on"], "LOT04_other.csv  (renamed)")
        self.assertEqual(st["names"]["key_aliases"]["x"], ["X_REL"])
        rows = dict((r[0], r) for r in st["preview"])
        self.assertTrue(rows["DIE_X"][1].startswith("Die X"))
        self.assertEqual(rows["M1_GLR_FSW_L0"][2], "M1_GLR_FSW_L0")
        self.assertFalse(d.act_add_rule("^M1_(", ""))                  # a bad pattern is said, not stored
        self.assertIn("cannot be used", d.page_state()["message"])
        self.assertTrue(d.act_add_rule("^M1_", ""))
        self.idle()
        rows = dict((r[0], r) for r in d.page_state()["preview"])
        self.assertEqual(rows["M1_GLR_FSW_L0"][2], "GLR_FSW_L0")
        self.assertEqual(rows["M1_GLR_FSW_L0"][3], "rule 1")
        # Add from two files: the rules pair ten, the two others are paired by hand
        pd_ = d.act_pair()
        self.idle()
        ps = pd_.page_state()
        self.assertTrue(ps["a"].startswith("LOT01_grid"), ps["a"])
        self.assertEqual(ps["b"], "LOT04_other.csv  (renamed)")
        how = [r["how"] for r in ps["rows"]]
        self.assertEqual(how.count("by the rules"), 10, ps["rows"])
        self.assertEqual(sorted(r["a"] for r in ps["rows"] if r["how"] == "only in A"), ["OVL_X", "OVL_Y"])
        self.assertEqual(sorted(r["b"] for r in ps["rows"] if r["how"] == "only in B"), ["OverlayX", "OverlayY"])
        self.assertTrue(pd_.act_pair("OVL_X", "OverlayX"))
        self.assertTrue(pd_.act_pair("OVL_Y", "OverlayY"))
        self.assertEqual(pd_.act_add(), 2)
        self.idle()
        st = d.page_state()
        self.assertEqual(st["names"]["feature_aliases"], {"OverlayX": "OVL_X", "OverlayY": "OVL_Y"})
        rows = dict((r[0], r) for r in st["preview"])
        self.assertEqual(rows["OverlayY"][2], "OVL_Y")
        self.assertIn("exact alias", rows["OverlayY"][3])
        self.assertEqual(st["collisions"], [])
        self.assertTrue(st["save_enabled"])
        # two columns ending on one name: red, both named, Save blocked
        d.act_add_alias("OverlayY", "OVL_X")
        self.idle()
        st = d.page_state()
        self.assertEqual(st["collisions"], [("OVL_X", ["OverlayY", "OverlayX"])] if st["collisions"][0][1][0] ==
                         "OverlayY" else [("OVL_X", ["OverlayX", "OverlayY"])])
        self.assertIn("OverlayX", st["preview_text"])
        self.assertIn("OverlayY", st["preview_text"])
        self.assertIn("blocked", st["preview_text"])
        self.assertFalse(st["save_enabled"])
        self.assertFalse(d.act_save())
        d.act_add_alias("OverlayY", "OVL_Y")
        self.idle()
        self.assertTrue(d.page_state()["save_enabled"])
        for page in ("columns", "features", "preview"):
            d.act_set_page(page)
            app.root.update_idletasks()
            top = d.top
            self.assertLessEqual(top.winfo_width(), app.root.winfo_width(), page)
            self.assertLessEqual(top.winfo_height(), app.root.winfo_height(), page)
        self.assertEqual(app.ws.name_map().feature_rules, [])           # nothing stored before Save

    def test_4_save_reaches_training_and_prediction_without_a_restart(self):
        app = self.app
        d = app.names_dialog
        self.assertIsNotNone(d)
        self.assertTrue(d.act_save())
        self.idle()
        st = d.page_state()
        self.assertEqual(st["saved"]["blocked"], [])
        self.assertIn("LOT04_other", st["message"])
        nm = app.ws.name_map()
        self.assertEqual(nm.feature_rules, [("^M1_", "")])
        self.assertEqual(nm.feature_aliases, {"OverlayX": "OVL_X", "OverlayY": "OVL_Y"})
        d.close()
        # training: the dies-with-TEM table of All SEM csv now has the project's names only
        pool = self.pool_of(self.all_label())
        self.assertNotIn("M1_GLR_FSW_L0", pool)
        self.assertNotIn("OverlayX", pool)
        self.assertIn("OVL_X", pool)
        # prediction: the renamed csv predicts as the standard one, to 1e-9 (B10)
        import numpy as np
        p = self.predict_on("LOT01_grid")
        self.assertEqual(p["message"].split(":")[0] if p["fix"] else "", "", p["message"])
        std = self.e.page.output_frame()
        p = self.predict_on("LOT04_other")
        self.assertEqual(p["fix"], "", p["message"])
        ren = self.e.page.output_frame()
        self.assertEqual(len(std), len(ren))
        a = std["TEM_PRED"].to_numpy(dtype=float)
        b = ren["TEM_PRED"].to_numpy(dtype=float)
        self.assertTrue(np.array_equal(np.isnan(a), np.isnan(b)))
        self.assertGreater(int((~np.isnan(a)).sum()), 0)
        self.assertLess(float(np.nanmax(np.abs(a - b))), 1e-9)
        self.assertIn("X_REL", ren.columns)            # the file's own columns stay as the file names them
        self.assertEqual(sorted(set(ren["LOT"].astype(str))), ["LOT04"])
        # the project's alignment, stored from the standard csv, is the renamed csv's (origin project)
        app.set_context(sem_dataset="LOT04_other", carearea="LE500", tem_dataset="tem_row7")
        app.state.set(feature=MAIN)
        app.select_tab("alignment")
        self.idle()
        iu = app.tab("alignment").test_state()["in_use"]
        self.assertIsNotNone(iu)
        self.assertEqual(iu["origin"], "project", iu)
        self.assertEqual(iu["here"], "Row 7, forward, offset +2", iu)
        self.assertTrue(iu["exists"], iu)

    def test_5_the_menu_opens_the_names(self):
        menu = self.app.menu
        labels = [menu.entrycget(i, "label") for i in range(menu.index("end") + 1)]
        self.assertIn("Project", labels)
        d = self.app.open_names()
        self.idle()
        self.assertEqual(d.page_state()["stored"]["feature_rules"], [["^M1_", ""]])
        d.close()


class WordsTest(unittest.TestCase):
    """The words of the refusal and of a csv left without predictions (no window)."""

    def test_closest_names_prefer_the_name_inside(self):
        from semlab.ui.predict_jobs import closest_names, missing_words
        near = dict(closest_names(["GLR_FSW_L0", "OVL_X"], ["M1_GLR_FSW_L0", "M1_GLR_BSW_L0", "OverlayX"]))
        self.assertEqual(near["GLR_FSW_L0"], ["M1_GLR_FSW_L0"])
        self.assertEqual(near["OVL_X"], ["OverlayX"])
        self.assertIn("Names...", missing_words("x", ["OVL_X"], ["OverlayX"]))

    def test_a_csv_off_the_tem_grid_is_said_in_words(self):
        from semlab.ui.predict_jobs import file_note, notes_of, owner_note
        note = ("LOT03_W02: G1 (GLR_FSW_L0, GLR_BSW_L0): the alignment Row at y 2.95, first TEM structure at x 1.4 "
                "(Row 9, forward, offset +2 on the grid it was found on) is not on this csv's grid: it has rows 0..8. "
                "The group's features are left empty for the wafers it belongs to.")
        self.assertEqual(notes_of("LOT03_W02", [note, "LOT03_W021: other"]), [note])
        self.assertEqual(notes_of("LOT03_W0", [note]), [])
        words = owner_note(note, "LOT03_W02")
        self.assertTrue(words.startswith("no SEM position of this csv is where the TEM was measured for G1 "
                                         "(Row at y 2.95, first TEM structure at x 1.4)"), words)
        cell = file_note({"name": "LOT03_W02", "notes": [note], "lo": float("nan"), "rows": 10})
        self.assertTrue(cell.startswith("No prediction: no SEM position of this csv"), cell)

    def test_a_csv_without_predictions_comes_first_on_files(self):
        from semlab.ui.predict_jobs import files_order
        nan = float("nan")
        files = [{"lo": 1.0}, {"lo": 2.0}, {"lo": nan}, {"lo": 3.0}, {"lo": None}]
        self.assertEqual(files_order(files), [2, 4, 0, 1, 3])


if __name__ == "__main__":
    unittest.main()
