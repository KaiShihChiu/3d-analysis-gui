"""The model registry, its history and the formula (contracts 2.6, decision D-26, acceptance E19)."""
import json
import os
import shutil
import tempfile
import time
import unittest

import numpy as np
import pandas as pd

from semlab.ml import (STAGES, STYLES, ExperimentStore, MlError, ModelRegistry, ModelVersion, SelectionConfig,
                       ValidationConfig, coefficient_table, evaluate_formula, formula, predict, run_validation)
from tests.ml.frames import wafers_features, wafers_frame

# Names that break a naive formula: spaces, @, -, brackets, a leading digit, non-ASCII, quotes,
# backslash, backtick, #, apostrophe, a name that looks like a number or an operator chain.
AWKWARD = ["GLR FSW@L0", "GLR-BSW[nm]", "3D_height", "Höhe µm", "it's \"x\"", "a\\b`c", "#sharp]]",
           "1e5", "x*y-(z)", "[@[x]]", "plain_name", "line\nbreak"]


def awkward_frame(seed=5):
    df = wafers_frame((4, 2, 3, 3), structures=20, seed=seed, wafer_effect=0.5, n_die_noise=4)
    feats = wafers_features(df)
    ren = dict(zip(feats, AWKWARD[:len(feats)]))
    df = df.rename(columns=ren)
    # spread some values far from 1, so a rounded coefficient would show
    df[AWKWARD[2]] = df[AWKWARD[2]] * 1000.0 + 12345.678
    return df, [ren[f] for f in feats]


def full_model_result(df, feats, scheme="LOWO", nan_share=0.0):
    cfg = ValidationConfig(scheme=scheme, selection=SelectionConfig(method="none"))
    return run_validation(df, feats, cfg)


class FormulaTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.df, cls.feats = awkward_frame()
        cls.result = full_model_result(cls.df, cls.feats)
        cls.model = cls.result.final_model
        cls.ref = predict(cls.model, cls.df)

    def test_every_style_is_the_model_E19(self):
        self.assertEqual(len(self.model.features), len(self.feats))     # every awkward name is in it
        self.assertTrue((np.asarray(self.model.coef) < 0).any())         # and some coefficient is negative
        worst = {}
        for style in STYLES:
            text = formula(self.model, style)
            got = evaluate_formula(text, self.df)
            diff = float(np.max(np.abs(got - self.ref)))
            worst[style] = diff
            self.assertLessEqual(diff, 1e-9, style)
            self.assertNotIn("+ -", text, style)
        print("\n[E19] %d features with awkward names, %d rows: max |formula - predict| %s"
              % (len(self.feats), len(self.df), ", ".join("%s %.2e" % kv for kv in worst.items())))
        print("[E19 text]\n" + formula(self.model, "text", digits=6).split("\n# Names")[0][-400:])

    def test_rounded_is_for_reading(self):
        got = evaluate_formula(formula(self.model, "text", digits=6), self.df)
        d6 = float(np.max(np.abs(got - self.ref)))
        self.assertGreater(d6, 1e-9)            # six digits are not the model
        self.assertLess(d6, 1.0)
        print("[E19 digits=6] max |formula - predict| %.3g" % d6)

    def test_names_map_and_missing_values(self):
        names = {f: "src_%d %s" % (i, f) for i, f in enumerate(self.model.features)}
        other = self.df.rename(columns=names)
        for style in STYLES:
            got = evaluate_formula(formula(self.model, style, names=names), other)
            self.assertLessEqual(float(np.max(np.abs(got - self.ref))), 1e-9, style)
        holed = self.df.copy()
        holed.loc[holed.index[:7], self.model.features[0]] = np.nan
        got = evaluate_formula(formula(self.model, "python"), holed)
        self.assertTrue(np.isnan(got[:7]).all())
        ok = ~np.isnan(got)
        self.assertLessEqual(float(np.max(np.abs(got[ok] - predict(self.model, holed)[ok]))), 1e-9)

    def test_shapes_of_the_styles(self):
        text = formula(self.model, "text")
        self.assertTrue(text.split("\n")[-len(self.feats) - 1].startswith("TEM = "))   # one term per line
        self.assertIn("`GLR FSW@L0`", text)
        self.assertIn("plain_name", text)
        self.assertIn("`a\\\\b\\`c`", text)
        ex = formula(self.model, "excel")
        self.assertTrue(ex.startswith("="))
        # one line, except inside a header that holds a line break: Excel has no escape for it
        self.assertEqual(ex.count("\n"), 1)
        self.assertIn("[@[line\nbreak]]", ex)
        self.assertNotIn("#", ex.replace("'#", ""))
        self.assertIn("[@[GLR-BSW'[nm']]]", ex)
        self.assertIn("[@[it''s \"x\"]]", ex)
        py = formula(self.model, "python", target="TEM")
        self.assertIn('tem = (', py)
        self.assertIn('df["it\'s \\"x\\""]', py)
        self.assertIn('df["Höhe µm"]', py)
        for style in ("text", "python", "standardised"):
            notes = [ln for ln in formula(self.model, style).split("\n") if ln.startswith("#")]
            joined = "\n".join(notes)
            self.assertIn("alpha = %r" % float(self.model.alpha), joined)
            self.assertIn("Trained on 4 wafers and 12 dies", joined)
            self.assertIn("missing ->", joined)
        self.assertNotIn("\n#", ex)

    def test_short_formula_and_intercept_only(self):
        m = self.model
        two = type(m)(features=m.features[:2], coef=np.array([0.5, -1.25]), coef_std=np.array([1.0, -1.0]),
                      intercept=-3.5, alpha=1.0, impute=m.impute[:2], x_mean=m.x_mean[:2], x_scale=m.x_scale[:2])
        t = formula(two, "text").split("\n")[-1]
        self.assertEqual(t, "TEM = -3.5 + 0.5 * `GLR FSW@L0` - 1.25 * `GLR-BSW[nm]`")
        self.assertEqual(formula(two, "excel"), "=-3.5 + 0.5*[@[GLR FSW@L0]] - 1.25*[@[GLR-BSW'[nm']]]")
        none = type(m)(features=[], coef=np.zeros(0), coef_std=np.zeros(0), intercept=7.25, alpha=1.0,
                       impute=np.zeros(0), x_mean=np.zeros(0), x_scale=np.zeros(0))
        np.testing.assert_array_equal(evaluate_formula(formula(none), self.df), np.full(len(self.df), 7.25))

    def test_coefficient_table(self):
        tab = coefficient_table(self.model)
        self.assertEqual(list(tab.columns), ["feature", "coefficient", "coefficient_standardised", "impute",
                                             "train_min", "train_max"])
        self.assertEqual(list(tab["feature"]), list(self.model.features))
        np.testing.assert_array_equal(tab["coefficient"].to_numpy(), np.asarray(self.model.coef))
        np.testing.assert_array_equal(tab["train_min"].to_numpy(), np.asarray(self.model.x_min))

    def test_errors(self):
        with self.assertRaises(MlError):
            formula(self.model, "latex")
        bad = type(self.model)(**{**self.model.__dict__, "coef": np.array([np.nan] * len(self.feats))})
        with self.assertRaises(MlError):
            formula(bad)
        for text in ("TEM = 1 + ", "TEM = 1 + `x", "=1+[@[x]", "TEM = (1 + 2", "TEM = 1 = 2", "# only a note"):
            with self.assertRaises(MlError):
                evaluate_formula(text, self.df)
        with self.assertRaises(MlError):
            evaluate_formula("TEM = 1 + 2 * no_such_column", self.df)
        # the reader never runs code
        with self.assertRaises(MlError):
            evaluate_formula("TEM = __import__('os').getcwd()", self.df)


class RegistryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.df, cls.feats = awkward_frame()
        cls.r_full = full_model_result(cls.df, cls.feats)
        cls.r_auto = run_validation(cls.df, cls.feats, ValidationConfig(scheme="LOWO"))
        few = cls.df[cls.df["WAFERID"] != "W04"]
        cls.r_few = full_model_result(few, cls.feats[:5], scheme="LODO")

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="semlab_ml_reg_")
        self.db = os.path.join(self.root, "semlab.sqlite")
        self.store = ExperimentStore(self.db, self.root)
        self.reg = ModelRegistry(self.db, self.root)
        data = {"carearea": 500.0, "features_in": self.feats}
        self.e1 = self.store.save("full", self.r_full, data)
        self.e2 = self.store.save("auto", self.r_auto, data)
        self.e3 = self.store.save("few", self.r_few, dict(data, carearea="LE300"))

    def tearDown(self):
        self.store.close()
        self.reg.close()
        shutil.rmtree(self.root, ignore_errors=True)

    def test_register_versions_stages_history(self):
        v1 = self.reg.register(self.e1, "CD model", note="first")
        self.assertIsInstance(v1, ModelVersion)
        self.assertEqual((v1.version, v1.stage, v1.experiment_id, v1.level, v1.scheme), (1, "candidate", self.e1,
                                                                                         "STR", "LOWO"))
        self.assertEqual(v1.carearea, "500")
        self.assertEqual(v1.model, self.r_full.final_model.to_dict())
        self.assertAlmostEqual(v1.metrics["rmse_fold_max"], self.r_full.metrics["rmse_fold_max"], places=12)
        self.assertEqual(v1.worst_group, self.r_full.worst_group)
        v2 = self.reg.register(self.e2, "CD model", stage="in_use")
        self.assertEqual(v2.version, 2)
        with self.assertRaises(MlError):
            self.reg.register(self.e2, "CD model")             # already registered under that name
        self.reg.register(self.e2, "other")                     # under another name it may
        self.reg.set_stage("CD model", 1, "in_use")             # moves v2 to archived
        vs = self.reg.versions("CD model")
        self.assertEqual(list(vs["stage"]), ["in_use", "archived"])
        self.assertTrue(set(["version", "stage", "created_at", "experiment_id", "level", "scheme", "n_features",
                             "n_wafers", "n_dies", "r2", "rmse", "note", "carearea"]) <= set(vs.columns))
        self.assertEqual(list(vs["n_wafers"]), [4, 4])
        self.assertEqual(list(vs["n_dies"]), [12, 12])
        self.assertEqual(self.reg.get("CD model").version, 1)    # None: in use
        self.reg.set_stage("CD model", 1, "archived")
        self.assertEqual(self.reg.get("CD model").version, 2)    # none in use: the latest
        with self.assertRaises(MlError):
            self.reg.set_stage("CD model", 1, "live")
        with self.assertRaises(MlError):
            self.reg.set_stage("CD model", 9, "in_use")
        self.reg.update("CD model", 2, note="kept")
        self.assertEqual(self.reg.get("CD model", 2).note, "kept")
        models = self.reg.models()
        self.assertEqual(list(models.columns), ["name", "n_versions", "in_use", "latest", "level", "updated_at",
                                                "rmse", "carearea"])
        row = models[models["name"] == "CD model"].iloc[0]
        self.assertEqual((row["n_versions"], row["in_use"], row["latest"], row["carearea"]), (2, None, 2, "500"))
        h = self.reg.history("CD model")
        self.assertEqual(list(h.columns)[:6], ["at", "name", "version", "event", "detail", "experiment_id"])
        events = list(h["event"])[::-1]                         # oldest first
        # v1 registered; v2 registered in use; v1 in use (v2 archived, then v1); v1 archived; the note
        self.assertEqual(events, ["registered", "registered", "stage", "stage", "stage", "note"])
        self.assertIn("candidate -> in_use", list(h["detail"]))
        print("\n[registry history]\n" + h[["name", "version", "event", "detail"]].to_string(index=False))

    def test_in_use_at(self):
        self.reg.register(self.e1, "m", stage="in_use")
        t1 = time.strftime("%Y-%m-%dT%H:%M:%S")
        self.assertEqual(self.reg.in_use_at("m", t1), 1)
        self.reg.register(self.e2, "m")
        self.reg.set_stage("m", 2, "in_use")
        later = "9999-01-01T00:00:00"
        self.assertEqual(self.reg.in_use_at("m", later), 2)
        self.assertIsNone(self.reg.in_use_at("m", "2000-01-01T00:00:00"))

    def test_version_outlives_its_experiment(self):
        v = self.reg.register(self.e1, "keep")
        self.store.delete(self.e1)
        back = self.reg.get("keep", 1)
        self.assertIsNone(back.experiment_id)
        model = self.reg.final_model("keep")
        np.testing.assert_allclose(predict(model, self.df), predict(self.r_full.final_model, self.df), rtol=0,
                                   atol=0)
        self.assertEqual(back.model, v.model)
        h = self.reg.history("keep")
        self.assertEqual(h.iloc[0]["event"], "experiment_deleted")
        self.assertEqual(h.iloc[0]["experiment_id"], self.e1)
        self.assertIsNone(self.reg.versions("keep")["experiment_id"].iloc[0])

    def test_rename_delete_history_stays(self):
        self.reg.register(self.e1, "a", stage="in_use")
        self.reg.register(self.e2, "a")
        self.reg.rename("a", "b")
        with self.assertRaises(MlError):
            self.reg.get("a")
        self.assertEqual(self.reg.get("b").version, 1)
        self.reg.register(self.e3, "c")
        with self.assertRaises(MlError):
            self.reg.rename("b", "c")
        self.reg.delete("b", 2)
        self.reg.register(self.e2, "b")                         # numbers are not reused
        self.assertEqual(list(self.reg.versions("b")["version"]), [1, 3])
        self.reg.delete("b")
        self.assertEqual(list(self.reg.models()["name"]), ["c"])
        h = self.reg.history("b")                               # a deleted model keeps its history
        self.assertEqual(h.iloc[0]["detail"], "model deleted")
        self.assertIn("renamed", list(h["event"]))
        self.assertIn("a -> b", list(h["detail"]))
        self.assertGreaterEqual(len(self.reg.history()), len(h) + 1)
        self.reg.register(self.e1, "b")                         # the name is free again: a new model
        self.assertEqual(self.reg.get("b").version, 1)
        with self.assertRaises(MlError):
            self.reg.register(999, "x")
        with self.assertRaises(MlError):
            self.reg.register(self.e1, "  ")

    def test_register_needs_a_final_model(self):
        import sqlite3
        con = sqlite3.connect(self.db)
        con.execute("UPDATE experiment SET model_json = '{}' WHERE id = ?", (self.e1,))
        con.commit()
        con.close()
        with self.assertRaises(MlError) as cm:
            self.reg.register(self.e1, "m")
        self.assertIn("no final model", str(cm.exception))

    def test_diff(self):
        self.reg.register(self.e1, "d")
        self.reg.register(self.e3, "d")
        d = self.reg.diff("d", 2)
        self.assertEqual(d["against"], 1)
        self.assertEqual(d["features_added"], [])
        self.assertEqual(sorted(d["features_removed"]), sorted(self.feats[5:]))
        self.assertEqual(d["wafers_removed"], [("L001", "W04")])
        self.assertEqual(d["n_dies"], (12, 9))
        self.assertEqual(d["scheme"], ("LOWO", "LODO"))
        self.assertEqual(d["carearea"], ("500", "LE300"))
        self.assertNotIn("level", d)
        c = d["coefficients"]
        self.assertEqual(list(c.columns), ["feature", "before", "after", "change"])
        self.assertEqual(len(c), len(self.feats))
        self.assertTrue(c.loc[c["feature"].isin(self.feats[5:]), "after"].isna().all())
        self.assertIn("rmse", list(d["metrics"]["metric"]))
        with self.assertRaises(MlError):
            self.reg.diff("d", 1)

    def test_export_applies_without_semlab(self):
        self.reg.register(self.e1, "CD/model: one")
        paths = self.reg.export("CD/model: one", 1)
        folder = os.path.join(self.root, "models", "CD_model_ one", "v1")
        self.assertEqual(sorted(os.path.basename(p) for p in paths),
                         ["coefficients.csv", "formula.txt", "formula_excel.txt", "formula_python.py", "model.json"])
        self.assertTrue(all(os.path.dirname(p) == folder for p in paths))
        ref = predict(self.r_full.final_model, self.df)
        for fname in ("formula.txt", "formula_excel.txt", "formula_python.py"):
            with open(os.path.join(folder, fname), encoding="utf-8") as fh:
                text = fh.read()
            self.assertLessEqual(float(np.max(np.abs(evaluate_formula(text, self.df) - ref))), 1e-9, fname)
        with open(os.path.join(folder, "formula.txt"), encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("Valid for CAREAREA = 500 only", text)
        self.assertIn("model CD/model: one v1", text)
        tab = pd.read_csv(os.path.join(folder, "coefficients.csv"), encoding="utf-8")
        self.assertEqual(tab["feature"].iloc[0], "(intercept)")
        y = tab["coefficient"].iloc[0] + sum(c * self.df[f].to_numpy() for f, c in
                                             zip(tab["feature"].iloc[1:], tab["coefficient"].iloc[1:]))
        self.assertLessEqual(float(np.max(np.abs(y - ref))), 1e-9)
        with open(os.path.join(folder, "model.json"), encoding="utf-8") as fh:
            mj = json.load(fh)
        self.assertEqual(mj["model"], self.r_full.final_model.to_dict())
        self.assertEqual(self.reg.history("CD/model: one").iloc[0]["event"], "exported")
        other = os.path.join(self.root, "elsewhere")
        self.assertEqual(len(self.reg.export("CD/model: one", 1, other)), 5)
        self.assertTrue(os.path.isfile(os.path.join(other, "formula.txt")))

    def test_registry_formula_and_stages(self):
        self.assertEqual(STAGES, ("candidate", "in_use", "archived"))
        self.reg.register(self.e1, "f")
        text = self.reg.formula("f", style="python")
        self.assertIn("# model f v1, level STR, validated by LOWO", text)
        self.assertIn("Valid for CAREAREA = 500 only", text)
        ref = predict(self.r_full.final_model, self.df)
        self.assertLessEqual(float(np.max(np.abs(evaluate_formula(text, self.df) - ref))), 1e-9)


if __name__ == "__main__":
    unittest.main()
