"""Alpha chosen like the scheme (decision D-30) and the main feature (decision D-32)."""
import json
import os
import shutil
import tempfile
import unittest

import numpy as np

from semlab.ml import (CombinationConfig, ExperimentStore, FinalModel, MlError, ModelRegistry, SelectionConfig,
                       ValidationConfig, evaluate_combinations, formula, prepare_xy, run_validation)
from semlab.ml.select import _GroupLoo, row_mse_alphas
from semlab.ml.validate import ALPHA_FLAT, _alpha_edge, _alpha_units, _codes, _first_min, _ridge1_groups
from tests.ml.frames import FEATURES, group_a_frame, wafers_features, wafers_frame


class AlphaByTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.df = wafers_frame((5, 2, 4, 3, 1, 4), structures=20, seed=3, wafer_effect=0.6, n_wafer_noise=3)
        cls.feats = wafers_features(cls.df)

    def test_fold_alpha_is_the_leave_one_wafer_out_choice(self):
        cfg = ValidationConfig(scheme="LOWO", selection=SelectionConfig("none"))
        r = run_validation(self.df, self.feats, cfg)
        data = prepare_xy(self.df, self.feats, cfg)
        # by hand, the first fold: impute, scale, leave each training wafer out for every alpha
        g0 = r.folds["group"].iloc[0]
        tr = data.groups != g0
        X, y = data.X[tr], data.y[tr]
        med = np.nanmedian(X, axis=0)
        Xi = np.where(np.isnan(X), med, X)
        Z = (Xi - Xi.mean(0)) / Xi.std(0)
        wafers = data.groups[tr]
        mse = []
        for a in cfg.alphas:
            sse = 0.0
            for w in np.unique(wafers):
                o = wafers != w
                zc, yc = Z[o] - Z[o].mean(0), y[o] - y[o].mean()
                b = np.linalg.solve(zc.T @ zc + a * np.eye(Z.shape[1]), zc.T @ yc)
                p = y[o].mean() + (Z[~o] - Z[o].mean(0)) @ b
                sse += float(np.sum((p - y[~o]) ** 2))
            mse.append(sse / y.size)
        self.assertEqual(r.folds["alpha"].iloc[0], cfg.alphas[_first_min(np.array(mse))])
        rows = run_validation(self.df, self.feats, ValidationConfig(scheme="LOWO", alpha_by="rows",
                                                                    selection=SelectionConfig("none")))
        print("\n[D-30 small] LOWO none, 6 unequal wafers with an offset: alpha by scheme %s, R2 %.3f, mean RMSE per "
              "wafer %.3f; by rows %s, R2 %.3f, %.3f"
              % (list(r.folds["alpha"]), r.metrics["r2"], r.metrics["rmse_fold_mean"], list(rows.folds["alpha"]),
                 rows.metrics["r2"], rows.metrics["rmse_fold_mean"]))
        # no claim of which is better on 340 rows of one seed: test_scale compares them at 30,000 rows

    def test_units_and_fallbacks(self):
        notes = []
        w = np.array(["a"] * 4 + ["b"] * 4 + ["c"] * 4)
        d = np.array([str(i // 2) for i in range(12)])
        self.assertIs(_alpha_units(ValidationConfig(), d, w, 12, notes), w)
        self.assertIs(_alpha_units(ValidationConfig(), d, w[:8].tolist() + ["a"] * 4, 12, notes), d)
        self.assertIn("The choice of alpha left out dies, not wafers", notes[-1])
        self.assertIsNone(_alpha_units(ValidationConfig(), np.array(["x"] * 6 + ["y"] * 6), None, 12, notes))
        self.assertIn("single rows, not dies", notes[-1])
        n_before = len(notes)
        self.assertIsNone(_alpha_units(ValidationConfig(), d[::2], None, 6, notes))    # one row per die: rows
        self.assertIsNone(_alpha_units(ValidationConfig(alpha_by="rows"), d, w, 12, notes))
        self.assertEqual(len(notes), n_before)
        with self.assertRaises(MlError):
            _alpha_units(ValidationConfig(alpha_by="wafers"), d, w, 12, notes)

    def test_one_feature_group_ridge_equals_group_loo(self):
        rng = np.random.RandomState(0)
        x = rng.normal(size=60)
        codes = np.repeat(np.arange(6), 10)
        y = 2 * x + rng.normal(size=60) + codes * 0.3
        alphas = (0.01, 0.1, 1.0, 10.0, 100.0)
        mse = _GroupLoo(x[:, None], y, codes, alphas).mse_alphas([0])
        a = alphas[_first_min(mse)]
        xc = x - x.mean()
        coef, icpt = _ridge1_groups(x, y, codes, alphas)
        self.assertAlmostEqual(coef, float(xc @ (y - y.mean())) / (float(xc @ xc) + a), places=12)

    def test_combinations_follow_the_run_rule(self):
        df = group_a_frame()
        for by in ("scheme", "rows"):
            cfg = ValidationConfig(scheme="LOWO", alpha_by=by)
            data = prepare_xy(df, FEATURES, cfg)
            tab = evaluate_combinations(data, cfg, CombinationConfig(sizes=(2,)))
            row = tab.iloc[0]
            ref = run_validation(df, row["features"].split(";"),
                                 ValidationConfig(scheme="LOWO", alpha_by=by, selection=SelectionConfig("none")))
            self.assertAlmostEqual(row["rmse"], ref.metrics["rmse"], places=9)
            self.assertAlmostEqual(row["alpha"], float(np.median(ref.folds["alpha"])), places=12)

    def test_config_round_trip(self):
        cfg = ValidationConfig(alpha_by="rows", main_feature="GLR_FSW_L0",
                               selection=SelectionConfig("forward", keep=("GLR_FSW_L0",)))
        self.assertEqual(ValidationConfig.from_dict(cfg.to_dict()), cfg)


class AlphaEdgeTest(unittest.TestCase):
    """An alpha at an end of the grid is said, per fold, per result and in the formula notes."""

    def test_rule(self):
        X, y = np.zeros((5, 0)), np.zeros(5)
        grid = (10.0, 0.1, 100.0, 1.0)       # unsorted on purpose
        # lower end, the next value inwards within 1e-3: flat
        e = _alpha_edge(0.1, grid, np.array([1.0, 1.0, 2.0, 1.0 + 1e-6]), X, y)
        self.assertEqual(e[:2], ("lower", "flat"))
        self.assertTrue(e[2].startswith("The chosen alpha (0.1) is the lowest of the grid"), e[2])
        self.assertIn("alpha does not matter at that end", e[2])
        # upper end, the error still falling toward it
        e = _alpha_edge(100.0, grid, np.array([3.0, 5.0, 2.0, 4.0]), X, y)
        self.assertEqual(e[:2], ("upper", "falling"))
        self.assertIn("highest of the grid and the inner error was still falling", e[2])
        self.assertIn("inner RMSE %.4g at 10, %.4g at 100" % (np.sqrt(3.0), np.sqrt(2.0)), e[2])
        self.assertIsNone(_alpha_edge(1.0, grid, np.ones(4), X, y))                 # inside the grid
        self.assertIsNone(_alpha_edge(1.0, (1.0, 10.0), np.ones(2), X, y))          # two values: no inside
        self.assertEqual(_alpha_edge(0.1, grid, None, X, y)[1], "")                 # nothing to compare
        # exactly at the threshold is flat, just above it is falling
        self.assertEqual(_alpha_edge(0.1, grid, np.array([9, 1, 9, 1 + ALPHA_FLAT]), X, y)[1], "flat")
        self.assertEqual(_alpha_edge(0.1, grid, np.array([9, 1, 9, 1 + 2 * ALPHA_FLAT]), X, y)[1], "falling")

    def test_row_errors_are_ridgecv_leave_one_row_out(self):
        from sklearn.linear_model import RidgeCV
        rng = np.random.RandomState(1)
        X = rng.normal(size=(40, 3))
        y = X @ np.array([1.0, -0.5, 0.0]) + rng.normal(size=40)
        alphas = [0.01, 0.1, 1.0, 10.0, 100.0]
        got = row_mse_alphas(X, y, alphas)
        ref = []
        for a in alphas:
            sse = 0.0
            for i in range(40):
                o = np.arange(40) != i
                xc, yc = X[o] - X[o].mean(0), y[o] - y[o].mean()
                b = np.linalg.solve(xc.T @ xc + a * np.eye(3), xc.T @ yc)
                sse += float((y[o].mean() + (X[i] - X[o].mean(0)) @ b - y[i]) ** 2)
            ref.append(sse / 40)
        self.assertTrue(np.allclose(got, ref, rtol=1e-10, atol=0.0), (got, ref))
        self.assertEqual(alphas[int(np.argmin(got))], RidgeCV(alphas=alphas).fit(X, y).alpha_)

    def test_run_says_it(self):
        rng = np.random.RandomState(4)
        df = group_a_frame(nan_share=0.0)
        # signal on a grid of tiny alphas: the error falls by less than 1e-3 up to 0.01, the upper end, flat
        # (the lower end, flat, is main's 30,000-row case in test_scale)
        cfg = ValidationConfig(scheme="LODO", alphas=(1e-4, 1e-3, 1e-2), selection=SelectionConfig("none"))
        r = run_validation(df, FEATURES, cfg)
        n = len(r.folds)
        self.assertEqual(list(r.folds["alpha_end"]), ["upper"] * n)
        self.assertEqual(list(r.folds["alpha_trend"]), ["flat"] * n)
        w = [s for s in r.warnings if "of the grid" in s]
        self.assertEqual(len(w), 2, r.warnings)
        self.assertEqual("The chosen alpha is the highest of the grid (0.01) in %d of %d folds; the inner error is "
                         "flat there in all %d: more shrinkage would change little." % (n, n, n), w[0])
        self.assertTrue(w[1].startswith("Final model: the chosen alpha (0.01) is the highest of the grid, where the "
                                        "inner error is flat"), w[1])
        self.assertEqual((r.final_model.alpha_end, r.final_model.alpha_trend), ("upper", "flat"))
        # pure noise under the row rule: the upper end, still falling (the row route computes its errors)
        noise = df.copy()
        noise["TEM"] = rng.normal(size=len(noise))
        cfg = ValidationConfig(scheme="LODO", alpha_by="rows", alphas=(0.01, 1.0, 1e5),
                               selection=SelectionConfig("none"))
        r = run_validation(noise, FEATURES, cfg)
        self.assertEqual(list(r.folds["alpha_end"]), ["upper"] * n)
        self.assertEqual(list(r.folds["alpha_trend"]), ["falling"] * n)
        self.assertTrue(any(s.startswith("The chosen alpha is the highest of the grid (1e+05) in %d of %d folds; "
                                         "the inner error was still falling toward it in all %d: more shrinkage "
                                         "is asked for" % (n, n, n)) for s in r.warnings), r.warnings)
        # no per-fold copies of the note among the warnings
        self.assertFalse(any(s.startswith("The chosen alpha (") for s in r.warnings), r.warnings)
        # the final model keeps it, and the formula's notes say it
        m = r.final_model
        self.assertEqual((m.alpha_end, m.alpha_trend), ("upper", "falling"))
        back = FinalModel.from_dict(json.loads(json.dumps(m.to_dict())))
        self.assertEqual(back.alpha_note, m.alpha_note)
        self.assertIn("# " + m.alpha_note, formula(back))
        self.assertEqual(FinalModel.from_dict({"features": []}).alpha_note, "")       # an older model
        # inside the grid: nothing
        r = run_validation(df, FEATURES, ValidationConfig(scheme="LODO", selection=SelectionConfig("none"),
                                                          alphas=(1e-3, 1e-2, 0.1, 1.0, 10.0, 100.0, 1e3)))
        self.assertEqual(set(r.folds["alpha_end"]), {""})
        self.assertFalse(any("of the grid" in s for s in r.warnings), r.warnings)
        print("\n[alpha end] signal, alphas (1e-4, 1e-3, 1e-2) LODO: all upper, flat; noise, (0.01, 1, 1e5) by rows: "
              "all upper, falling; signal, 1e-3..1e3: alpha median %g, no end" % float(r.folds["alpha"].median()))

    def test_through_registry_formula(self):
        df = group_a_frame(nan_share=0.0)
        rng = np.random.RandomState(5)
        df["TEM"] = rng.normal(size=len(df))
        root = tempfile.mkdtemp(prefix="semlab_ml_edge_")
        try:
            db = os.path.join(root, "semlab.sqlite")
            store, reg = ExperimentStore(db, root), ModelRegistry(db, root)
            r = run_validation(df, FEATURES, ValidationConfig(scheme="LODO", alphas=(0.01, 1.0, 1e5),
                                                              selection=SelectionConfig("none")))
            reg.register(store.save("e", r, {"carearea": "7"}), "edge")
            text = reg.formula("edge")
            self.assertEqual(r.final_model.alpha_end, "upper")
            self.assertIn("# The chosen alpha (1e+05) is the highest of the grid", text)
            self.assertIn("# " + r.final_model.alpha_note, text)
            store.close()
            reg.close()
        finally:
            shutil.rmtree(root, ignore_errors=True)


class KeepTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.df = group_a_frame(nan_share=0.0)
        cls.weak = "GLR_TCD_L0" if "GLR_TCD_L0" in FEATURES else FEATURES[-1]

    def test_every_method_keeps_it(self):
        for method in ("auto", "forward", "best", "none"):
            sel = SelectionConfig(method, keep=(self.weak,), max_features=2 if method == "none" else None)
            r = run_validation(self.df, FEATURES, ValidationConfig(scheme="LODO", selection=sel))
            self.assertTrue(all(s.split(";")[0] == self.weak for s in r.folds["selected"]), method)
            self.assertEqual(r.final_model.features[0], self.weak, method)
        r = run_validation(self.df, FEATURES, ValidationConfig(
            scheme="LODO", selection=SelectionConfig("auto", n_features=2, keep=(self.weak,))))
        self.assertTrue(all(len(s.split(";")) == 2 for s in r.folds["selected"]))
        print("\n[D-32 keep] auto n_features=2 keep %s: folds select %s" % (self.weak, r.folds["selected"].iloc[0]))

    def test_more_kept_than_asked(self):
        keep = tuple(FEATURES[:3])
        for method in ("auto", "forward", "best"):
            r = run_validation(self.df, FEATURES, ValidationConfig(
                scheme="LOWO", selection=SelectionConfig(method, n_features=2, keep=keep)))
            self.assertTrue(all(set(s.split(";")) == set(keep) for s in r.folds["selected"]), method)
            self.assertTrue(any("3 features are to be kept, more than the n_features asked (2)" in w
                                for w in r.warnings), (method, r.warnings))

    def test_keep_not_usable_is_said(self):
        r = run_validation(self.df, FEATURES, ValidationConfig(
            scheme="LOWO", selection=SelectionConfig("auto", keep=("NOT_THERE",))))
        self.assertTrue(any("The feature to keep NOT_THERE is not usable" in w for w in r.warnings))


class MainFeatureTest(unittest.TestCase):
    def test_baseline_is_the_one_feature_run(self):
        df = group_a_frame(nan_share=0.0)
        main = FEATURES[0]
        for by in ("scheme", "rows"):
            r = run_validation(df, FEATURES, ValidationConfig(scheme="LOWO", alpha_by=by, main_feature=main))
            b = r.baselines.set_index("name")
            self.assertEqual(list(r.baselines["name"])[:2], ["mean", list(r.baselines["name"])[1]])
            one = run_validation(df, [main], ValidationConfig(scheme="LOWO", alpha_by=by,
                                                              selection=SelectionConfig("none")))
            self.assertAlmostEqual(b.loc["main_feature:%s" % main, "rmse"], one.metrics["rmse"], places=9)
            print("\n[D-32 main] LOWO alpha_by=%s: model RMSE %.4f, main feature %s alone %.4f, mean %.4f"
                  % (by, r.metrics["rmse"], main, one.metrics["rmse"], b.loc["mean", "rmse"]))
        r = run_validation(df, FEATURES, ValidationConfig(scheme="LOWO", main_feature="NOPE"))
        self.assertFalse(any(n.startswith("main_feature") for n in r.baselines["name"]))
        self.assertTrue(any("The main feature NOPE is not among" in w for w in r.warnings))
        # alone, the main feature equals the model: the warning says the others add nothing
        r1 = run_validation(df, [main], ValidationConfig(scheme="LOWO", main_feature=main,
                                                         selection=SelectionConfig("none")))
        self.assertTrue(any("not below that of the main feature alone" in w for w in r1.warnings))

    def test_metrics_on_the_result(self):
        """The UI draws a result before it is saved: the main-feature numbers are in result.metrics."""
        df = group_a_frame(nan_share=0.0)
        main = FEATURES[0]
        r = run_validation(df, FEATURES, ValidationConfig(scheme="LOWO", main_feature=main))
        row = r.baselines.set_index("name").loc["main_feature:%s" % main]
        self.assertEqual(r.metrics["main_feature_rmse"], float(row["rmse"]))
        self.assertEqual(r.metrics["main_feature_r2"], float(row["r2"]))
        self.assertTrue(np.isfinite(r.metrics["main_feature_rmse"]))
        none = run_validation(df, FEATURES, ValidationConfig(scheme="LOWO", main_feature="NOPE"))
        self.assertTrue(np.isnan(none.metrics["main_feature_rmse"]) and np.isnan(none.metrics["main_feature_r2"]))
        plain = run_validation(df, FEATURES, ValidationConfig(scheme="LOWO"))
        self.assertNotIn("main_feature_rmse", plain.metrics)
        root = tempfile.mkdtemp(prefix="semlab_ml_mainm_")
        try:
            store = ExperimentStore(os.path.join(root, "semlab.sqlite"), root)
            rec = store.get(store.save("m", r, {}))
            self.assertEqual(rec.metrics["main_feature_rmse"], r.metrics["main_feature_rmse"])
            self.assertEqual(rec.metrics["main_feature_r2"], r.metrics["main_feature_r2"])
            store.close()
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_through_store_registry_and_formula(self):
        df = group_a_frame(nan_share=0.0)
        root = tempfile.mkdtemp(prefix="semlab_ml_main_")
        try:
            db = os.path.join(root, "semlab.sqlite")
            store, reg = ExperimentStore(db, root), ModelRegistry(db, root)
            a = store.save("a", run_validation(df, FEATURES, ValidationConfig(scheme="LOWO")), {"carearea": "7"})
            b = store.save("b", run_validation(df, FEATURES, ValidationConfig(scheme="LOWO", main_feature=FEATURES[0])),
                           {"carearea": "7", "main_feature": FEATURES[0]})
            self.assertIn("main_feature:%s" % FEATURES[0], list(store.baselines(b)["name"]))
            self.assertIn("main_feature_rmse", store.get(b).metrics)
            reg.register(a, "m")
            reg.register(b, "m")
            d = reg.diff("m", 2)
            self.assertEqual(d["main_feature"], (None, FEATURES[0]))
            self.assertIn("main_feature_rmse", list(d["metrics"]["metric"]))
            text = reg.formula("m", 2)
            self.assertIn("# Main feature: %s (alone it validates at RMSE" % FEATURES[0], text)
            self.assertIn("chosen by leaving out the unit LOWO holds out", text)
            store.close()
            reg.close()
        finally:
            shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
