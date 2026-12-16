"""Models (ui.md 8b, D-26): Register model... in Experiments and in the Model tab's toast, the Models
tab's list, the Formula page (Copy, the four styles, full precision, Copy with notes, Check), the
Coefficients, Versions (Put in use, Archive, Compare), History, Predict with a version, Rename, Delete,
Export, and the Experiments table's Model column.

One application serves the module: the fixture project, TEM tem_row7 (24 dies of LOT01), Row 7 aligned
for the project, two STR LOWO runs. Copies go through the tab's `_to_clipboard` hook (R-16).
"""
import gc
import os
import shutil
import sys
import tempfile
import unittest

from tests.ui.fixtures import make_project

_DATA = {}
MAIN = "GLR_FSW_L0"


def setUpModule():
    _DATA["tmp"] = tempfile.mkdtemp(prefix="semlab-models-data-")
    _DATA["data"] = make_project(os.path.join(_DATA["tmp"], "data"), line=False)


def tearDownModule():
    shutil.rmtree(_DATA.get("tmp", ""), ignore_errors=True)


class ModelsTest(unittest.TestCase):
    app = None

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="semlab-models-")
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
        cls.exp_ids = []
        for _ in range(2):
            assert m.test_action("run")
            assert app.wait_idle(300), "the run did not finish"
            cls.exp_ids.append(int(m.test_state()["runs"][0]["exp_id"]))
        app.select_tab("experiments")
        assert app.wait_idle(60)
        cls.e = app.tab("experiments")
        cls.t = app.tab("models")
        cls.copied = []
        cls.t._to_clipboard = cls.copied.append

    @classmethod
    def tearDownClass(cls):
        if cls.app is not None:
            cls.app.close()
            cls.app.jobs.shutdown(wait=True)
            cls.app = cls.m = cls.e = cls.t = None  # W6-ui-after-scope: a closed App held by its class stayed whole
        gc.collect()
        if cls._old_home is None:
            os.environ.pop("SEMLAB_HOME", None)
        else:
            os.environ["SEMLAB_HOME"] = cls._old_home
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def idle(self, timeout=180):
        self.assertTrue(self.app.wait_idle(timeout), "the application did not become idle")

    def registered(self):
        """cd_top v1 (in use) from the first run, through the Experiments dialog."""
        if any(r["name"] == "cd_top" for r in self.t.test_state()["models"]):
            return
        e = self.e
        self.app.select_tab("experiments")
        self.idle()
        self.assertTrue(e.test_action("register_model", exp_id=self.exp_ids[0],
                                      answer={"name": "cd_top", "note": "first", "in_use": True}))
        self.idle()
        self.app.select_tab("models")
        self.idle()

    # ------------------------------------------------------------------ the tests
    def test_1_register_in_experiments_lists_it_in_models(self):
        t = self.t
        self.app.select_tab("models")
        self.idle()
        self.assertEqual(t.test_state()["models"], [])
        self.registered()
        st = t.test_state()
        self.assertEqual([(m["name"], m["shown"], m["stage"]) for m in st["models"]], [("cd_top", 1, "in_use")])
        self.assertEqual(st["selected"], ("cd_top", 1))
        self.assertEqual(st["title"], "cd_top  v1  in use")
        self.assertEqual(self.e.test_state()["model_column"][self.exp_ids[0]], "cd_top v1")
        self.assertEqual(self.e.test_state()["model_column"][self.exp_ids[1]], "")
        # a second "New model" of the same name is refused on the dialog, nothing registered
        self.e.test_action("register_model", exp_id=self.exp_ids[1], answer={"name": "cd_top"})
        self.idle()
        dlg = self.app.register_dialog
        self.assertIn("is registered already", dlg.error)
        dlg.close()
        self.assertEqual(self.app.errors, [])

    def test_2_formula_copy_styles_precision_notes_and_check(self):
        self.registered()
        t = self.t
        t.test_action("set_page", page="formula")
        self.idle()
        st = t.test_state()
        self.assertEqual((st["style"], st["full_precision"], st["formula_error"]), ("text", True, ""))
        self.assertTrue(st["formula"].startswith("TEM = "), st["formula"])
        self.assertNotIn("#", st["formula"])
        del self.copied[:]
        self.assertTrue(t.test_action("copy_formula"))
        self.assertEqual(self.copied, [st["formula"]])               # the box is what Copy puts
        self.assertTrue(t.test_action("check"))
        self.idle()
        st = t.test_state()
        c = st["check_result"]
        self.assertEqual(c["error"], "", c)
        self.assertGreater(c["n"], 0)
        self.assertLessEqual(c["max_diff"], 1e-9, c)
        self.assertIn("largest difference from the model's own prediction", st["check"])
        sys.stderr.write("\n[models] %s\n[models] %s\n" % (st["formula"].replace("\n", " | "), st["check"]))
        # 6 significant digits: another text, Check no longer 0
        t.test_action("set_full_precision", on=False)
        self.idle()
        short = t.test_state()["formula"]
        self.assertNotEqual(short, st["formula"])
        t.test_action("check")
        self.idle()
        self.assertGreater(t.test_state()["check_result"]["max_diff"], 0.0)
        t.test_action("set_full_precision", on=True)
        # every style copies what it shows, and reads back to the model
        for style, head in (("excel", "="), ("python", "tem = "), ("standardised", "TEM = ")):
            t.test_action("set_style", style=style)
            self.idle()
            st = t.test_state()
            self.assertTrue(st["formula"].startswith(head), (style, st["formula"]))
            del self.copied[:]
            t.test_action("copy_formula")
            self.assertEqual(self.copied, [st["formula"]])
            t.test_action("check")
            self.idle()
            self.assertLessEqual(t.test_state()["check_result"]["max_diff"], 1e-9, style)
        t.test_action("set_style", style="text")
        self.idle()
        del self.copied[:]
        self.assertTrue(t.test_action("copy_with_notes"))
        self.assertTrue(self.copied[0].startswith("# model cd_top v1"), self.copied[0][:80])
        self.assertIn("Valid for CAREAREA = LE500 only", self.copied[0])
        self.assertTrue(self.copied[0].rstrip().endswith(t.test_state()["formula"].rstrip()))
        self.assertIn("A missing feature is replaced by its training median", t.test_state()["summary"])
        self.assertEqual(self.app.errors, [])

    def test_3_coefficients_copy_table(self):
        self.registered()
        t = self.t
        t.test_action("set_page", page="coefficients")
        self.idle()
        st = t.test_state()
        self.assertTrue(st["coefficients"])
        del self.copied[:]
        t.test_action("copy_table")
        lines = self.copied[0].splitlines()
        self.assertEqual(lines[0].split("\t"), ["feature", "coefficient", "coefficient_standardised", "impute",
                                                "train_min", "train_max"])
        self.assertEqual(len(lines), 1 + len(st["coefficients"]))
        self.assertEqual(float(lines[1].split("\t")[1]), st["coefficients"][0][1])     # every number in full
        path = os.path.join(self.tmp, "coef.csv")
        self.assertTrue(t.test_action("save_csv", path=path))
        self.idle()
        self.assertTrue(os.path.exists(path))

    def test_4_versions_history_rename_export_delete(self):
        self.registered()
        t, m = self.t, self.m
        # a new version from the Model tab's toast action
        self.assertTrue(m.test_action("register_model", exp_id=self.exp_ids[1],
                                      answer={"version_of": "cd_top", "note": "second"}))
        self.idle()
        self.app.select_tab("models")
        self.idle()
        st = t.test_state()
        self.assertEqual([(v["version"], v["stage"]) for v in st["versions"]], [(2, "candidate"), (1, "in_use")])
        self.assertEqual(self.e.test_state()["model_column"][self.exp_ids[1]], "cd_top v2")
        t.test_action("put_in_use", version=2)
        self.idle()
        st = t.test_state()
        self.assertEqual([(v["version"], v["stage"]) for v in st["versions"]], [(2, "in_use"), (1, "archived")])
        self.assertEqual(st["models"][0]["shown"], 2)
        t.test_action("set_page", page="versions")
        self.assertTrue(t.test_action("compare", version=2))
        self.idle()
        d = t.test_state()["diff"]
        self.assertEqual((d["version"], d["against"]), (2, 1))
        self.assertTrue(d["lines"][0].startswith("v2 against v1"))
        t.test_action("set_page", page="history")
        self.idle()
        events = [h["event"] for h in t.test_state()["history"]]
        self.assertIn("registered", events)
        self.assertIn("stage", events)
        # rename, export, then delete (asked once; no keeps it)
        self.assertTrue(t.test_action("rename", new_name="cd_top_str"))
        self.idle()
        self.assertEqual(t.test_state()["selected"][0], "cd_top_str")
        folder = os.path.join(self.tmp, "export")
        self.assertTrue(t.test_action("export", folder=folder))
        self.idle()
        self.assertTrue(set(["model.json", "formula.txt", "coefficients.csv"]) <= set(os.listdir(folder)))
        t.test_action("show_all_history", on=True)
        self.idle()
        self.assertIn("exported", [h["event"] for h in t.test_state()["history"]])
        self.assertFalse(t.test_action("delete", confirm=False))
        self.assertTrue(t.test_action("delete", confirm=True))
        self.idle()
        st = t.test_state()
        self.assertEqual(st["models"], [])
        self.assertTrue(st["message"].startswith("No model is registered yet"))
        self.assertEqual(self.e.test_state()["model_column"][self.exp_ids[0]], "")
        self.assertEqual(self.app.errors, [])

    def test_5_predict_with_a_version(self):
        self.registered()
        t = self.t
        t.test_action("set_page", page="predict")
        self.idle()
        p = t.test_state()["predict"]
        self.assertEqual(p["model"], "cd_top v%d" % t.test_state()["selected"][1])
        self.assertTrue(p["wafers"], p)
        t.test_action("set_page", page="formula")
        self.assertEqual(self.app.errors, [])

    def test_7_one_term_per_line_names_as_in_csv_and_the_version_note(self):
        """W3-ui-experiments: one line by default, one term per line on the switch (the box and the copy
        change together, Check still exact); Names as in [csv]; a version's note edited and in the history."""
        self.registered()
        t = self.t
        t.test_action("set_page", page="formula")
        t.test_action("set_style", style="text")
        t.test_action("set_per_line", on=False)
        self.idle()
        one = t.test_state()["formula"]
        self.assertNotIn("\n", one)
        t.test_action("set_per_line", on=True)
        self.idle()
        st = t.test_state()
        many = st["formula"]
        self.assertTrue(st["per_line"])
        self.assertEqual(many.count("\n"), len(st["coefficients"]))       # the intercept line, then one per term
        self.assertEqual(" ".join(x.strip() for x in many.splitlines()), one)
        del self.copied[:]
        t.test_action("copy_formula")
        self.assertEqual(self.copied, [many])
        t.test_action("check")
        self.idle()
        self.assertLessEqual(t.test_state()["check_result"]["max_diff"], 1e-9)
        for style in ("python", "excel", "standardised"):
            t.test_action("set_style", style=style)
            self.idle()
            t.test_action("check")
            self.idle()
            self.assertLessEqual(t.test_state()["check_result"]["max_diff"], 1e-9, (style, t.test_state()["formula"]))
        t.test_action("set_style", style="text")
        t.test_action("set_per_line", on=False)
        self.idle()
        # no csv of the fixture is renamed by a name map: the box offers the project's names only
        self.assertEqual(t.test_state()["names_choices"], ["the project"])
        from semlab.data import NameMap
        from semlab.ui.models_jobs import csv_names, layout_formula
        nm = NameMap(feature_aliases={"FSW_TOP": "GLR_FSW_L0"})
        self.assertEqual(csv_names(["LOTID", "FSW_TOP", "GLR_BSW_L0"], nm, ["GLR_FSW_L0", "GLR_BSW_L0"]),
                         {"GLR_FSW_L0": "FSW_TOP"})
        std = "TEM = 1.5\n    + 2 * (A - 3) / 4\n    - 0.5 * (B + 1) / 2"
        self.assertEqual(layout_formula(std, "standardised", False), "TEM = 1.5 + 2 * (A - 3) / 4 - 0.5 * (B + 1) / 2")
        self.assertEqual(layout_formula(std, "standardised", True), std)
        self.assertEqual(layout_formula("tem = 1 + 2 * row['A']", "python", True), "tem = (\n    1\n    + 2 * row['A']\n)")
        # the version's note
        t.test_action("set_page", page="versions")
        self.idle()
        v = t.test_state()["selected"][1]
        self.assertTrue(t.test_action("set_version_note", note="checked against TEM lot 7"))
        self.idle()
        st = t.test_state()
        self.assertEqual(next(x["note"] for x in st["versions"] if x["version"] == v), "checked against TEM lot 7")
        self.assertEqual(st["note"], "checked against TEM lot 7")
        t.test_action("set_page", page="history")
        self.idle()
        self.assertTrue(any("note" in h["event"] for h in t.test_state()["history"]), t.test_state()["history"])
        self.assertEqual(self.app.errors, [])

    def test_6_every_section_is_a_card_with_nothing_grey_inside(self):
        """D-24 for the Models tab: two Cards, every page painted white (each page shown once)."""
        from semlab.ui.widgets.card import CARD_STYLES, Card
        self.registered()
        t = self.t
        self.assertEqual(set(t.cards), {"list", "detail"})
        for page in ("formula", "coefficients", "versions", "history", "predict"):
            t.test_action("set_page", page=page)
            self.idle()
        grey = []
        for card in t.cards.values():
            self.assertIsInstance(card, Card)
            card.paint()
            stack = list(card.winfo_children())
            while stack:
                w = stack.pop()
                if isinstance(w, Card):
                    continue
                try:
                    st = str(w.cget("style"))
                except Exception:  # noqa: BLE001 - tk widgets have no style
                    st = None
                if st in CARD_STYLES or (st == "" and w.winfo_class() in CARD_STYLES):
                    grey.append("%s %s" % (w.winfo_class(), st))
                stack.extend(w.winfo_children())
        self.assertEqual(grey, [])
        t.test_action("set_page", page="formula")


if __name__ == "__main__":
    unittest.main()
