"""The per-fold record, baselines and the bootstrap interval (decision D-14; contracts 2.3, 2.5; E14, E16)."""
import multiprocessing
import os
import random
import shutil
import sqlite3
import tempfile
import unittest
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from semlab.ml import (ExperimentStore, SelectionConfig, ValidationConfig, combine, fit_final_model,
                       make_fold_batches, prepare_xy, run_fold_batch, run_validation)
from semlab.ml.validate import _group_folds
from tests.ml.frames import FEATURES, TRUE_FEATURES, group_a_frame, levels_frames


def _pool():
    for k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[k] = "1"           # the BLAS thread rule: set before the spawned pool starts
    return ProcessPoolExecutor(max_workers=3, mp_context=multiprocessing.get_context("spawn"))


class FoldRecordTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.df = group_a_frame(nan_share=0.0)
        cls.cfg = ValidationConfig(scheme="LOWO", selection=SelectionConfig("forward"))
        cls.r = run_validation(cls.df, FEATURES, cls.cfg)

    def test_fold_features_shape_and_ranks(self):
        r = self.r
        ff = r.fold_features
        self.assertEqual(len(ff), len(r.folds) * len(FEATURES))
        for _, row in r.folds.iterrows():
            mine = ff[ff["group"] == row["group"]]
            sel = mine[mine["selected"]].sort_values("rank")
            self.assertEqual(";".join(sel["feature"]), row["selected"])
            self.assertEqual(int(row["n_selected"]), len(sel))
            self.assertEqual(list(sel["rank"]), list(range(1, len(sel) + 1)))
            self.assertTrue(mine.loc[~mine["selected"], ["rank", "coef", "coef_std"]].isna().all().all())
            self.assertTrue(sel[["coef", "coef_std"]].notna().all().all())
        # the stability columns of selection, from fold_features by hand
        for _, s in r.selection.iterrows():
            rows = ff[(ff["feature"] == s["feature"]) & ff["selected"]]
            self.assertAlmostEqual(s["frequency"], len(rows) / float(len(r.folds)), places=12)
            if len(rows):
                self.assertAlmostEqual(s["rank_mean"], rows["rank"].mean(), places=12)
                self.assertAlmostEqual(s["coef_mean"], rows["coef"].mean(), places=12)
                self.assertAlmostEqual(s["coef_sd"], rows["coef"].std(ddof=0), places=12)
            if s["in_final"] and len(rows):
                agree = float(np.mean(np.sign(rows["coef"]) == np.sign(s["coef"])))
                self.assertAlmostEqual(s["sign_agreement"], agree, places=12)
            else:
                self.assertTrue(np.isnan(s["sign_agreement"]))
        for f in TRUE_FEATURES:
            self.assertEqual(float(r.selection.set_index("feature").loc[f, "sign_agreement"]), 1.0)

    def test_fold_coefficients_reproduce_the_fold_predictions(self):
        data = prepare_xy(self.df, FEATURES, self.cfg)
        folds = [fr for b in make_fold_batches(data, self.cfg, 1) for fr in run_fold_batch(b)]
        for f in folds:
            cols = [data.feature_names.index(s) for s in f.selected]
            pred = f.intercept + data.X[f.test_index][:, cols] @ f.coef
            np.testing.assert_allclose(pred, f.y_pred, rtol=0, atol=1e-9)
            train = np.setdiff1d(np.arange(len(data.y)), f.test_index)
            sd = data.X[train][:, cols].std(axis=0)
            np.testing.assert_allclose(f.coef_std, f.coef * sd, rtol=1e-12)
        self.assertEqual(list(self.r.folds["bias"]),
                         [float(np.mean(f.y_pred - f.y_true)) for f in sorted(
                             folds, key=lambda f: [g for g, _ in _group_folds(data.groups)].index(f.group))])

    def test_batched_path_gives_the_same_frames(self):
        for level, (df, feats) in (("STR", (self.df, FEATURES)),
                                   ("DIE", (levels_frames(n_dies=24)[1], ["GLR_FSW_L0", "GLR_BSW_L0", "GLR_HGT_L0",
                                                                           "GLR_TCD_L0"]))):
            cfg = ValidationConfig(scheme="LODO", level=level, selection=SelectionConfig("auto"))
            ref = run_validation(df, feats, cfg)
            data = prepare_xy(df, feats, cfg)
            batches = make_fold_batches(data, cfg, 3)
            with _pool() as pool:
                futs = [pool.submit(run_fold_batch, b) for b in batches]
                fin = pool.submit(fit_final_model, data, cfg)
                folds = [fr for f in futs for fr in f.result()]
                final = fin.result()
            random.Random(1).shuffle(folds)
            res = combine(data, cfg, folds, final)
            pd.testing.assert_frame_equal(res.fold_features, ref.fold_features, check_exact=False, rtol=1e-12)
            pd.testing.assert_frame_equal(res.selection, ref.selection, check_exact=False, rtol=1e-12)
            pd.testing.assert_frame_equal(res.folds, ref.folds, check_exact=False, rtol=1e-12)
            pd.testing.assert_frame_equal(res.baselines, ref.baselines, check_exact=False, rtol=1e-12)
            self.assertEqual(res.ci, ref.ci)


class BaselineTest(unittest.TestCase):
    def test_baselines_by_hand(self):
        from sklearn.linear_model import RidgeCV
        df = group_a_frame()
        # alpha by rows: the one-feature ridge by hand below is RidgeCV's own rule
        cfg = ValidationConfig(scheme="LOWO", selection=SelectionConfig("auto"), alpha_by="rows")
        r = run_validation(df, FEATURES, cfg)
        data = prepare_xy(df, FEATURES, cfg)
        p_mean = np.empty(len(data.y))
        p_one = np.empty(len(data.y))
        chosen = []
        for g, idx in _group_folds(data.groups):
            tr = np.setdiff1d(np.arange(len(data.y)), idx)
            X, y = data.X[tr], data.y[tr]
            med = np.nanmedian(X, axis=0)
            Xi = np.where(np.isnan(X), med, X)
            mu, sd = Xi.mean(0), Xi.std(0)
            Z = (Xi - mu) / sd
            rr = np.abs([np.corrcoef(Z[:, j], y)[0, 1] for j in range(Z.shape[1])])
            j = int(np.argmax(rr))
            chosen.append(data.feature_names[j])
            m = RidgeCV(alphas=cfg.alphas).fit(Z[:, [j]], y)
            Xt = data.X[idx][:, [j]]
            Xt = np.where(np.isnan(Xt), med[j], Xt)
            p_one[idx] = m.predict((Xt - mu[j]) / sd[j])
            p_mean[idx] = y.mean()
        b = r.baselines.set_index("name")
        top = max(set(chosen), key=chosen.count)
        self.assertEqual(list(r.baselines["name"]), ["mean", "best_single:%s" % top])
        rmse = lambda p: float(np.sqrt(np.mean((p - data.y) ** 2)))
        self.assertAlmostEqual(b.loc["mean", "rmse"], rmse(p_mean), places=10)
        self.assertLessEqual(b.loc["mean", "r2"], 0.0)
        self.assertAlmostEqual(b.loc["best_single:%s" % top, "rmse"], rmse(p_one), places=9)
        print("\n[E16] LOWO baselines:\n%s\nmodel RMSE %.4f, ci %s" % (r.baselines.to_string(index=False),
                                                                     r.metrics["rmse"], r.ci))
        self.assertLess(r.metrics["rmse"], b.loc["best_single:%s" % top, "rmse"])
        self.assertFalse(any("best single feature" in w for w in r.warnings))

    def test_one_feature_ridge_equals_ridgecv(self):
        from sklearn.linear_model import RidgeCV
        from semlab.ml.validate import DEFAULT_ALPHAS, _ridge1
        rng = np.random.RandomState(8)
        for n in (12, 60, 3000, 30000):          # the direct path and the series path (many rows)
            for scale in (1.0, 0.05):
                x = rng.normal(size=n)
                x[0] = 6.0                        # one row of high leverage
                y = 2.0 + scale * x + rng.normal(size=n)
                z = (x - x.mean()) / x.std()
                m = RidgeCV(alphas=DEFAULT_ALPHAS).fit(z[:, None], y)
                coef, icpt = _ridge1(z, y, DEFAULT_ALPHAS)
                self.assertAlmostEqual(coef, float(m.coef_[0]), places=10, msg=(n, scale))
                self.assertAlmostEqual(icpt, float(m.intercept_), places=10, msg=(n, scale))

    def test_warning_when_not_below_best_single(self):
        df = group_a_frame()
        r = run_validation(df, ["GLR_FSW_L0"], ValidationConfig(scheme="LODO", selection=SelectionConfig("none")))
        self.assertAlmostEqual(r.baselines["rmse"].iloc[1], r.metrics["rmse"], places=9)   # the same model
        self.assertTrue(any("not below that of the best single feature" in w for w in r.warnings), r.warnings)

    def test_bootstrap_by_hand_and_under_three_groups(self):
        df = group_a_frame()
        r = run_validation(df, FEATURES, ValidationConfig(scheme="LOWO"))
        p = r.predictions
        groups = list(pd.unique(p["group"]))
        rs = np.random.RandomState(0)
        draws = rs.randint(0, len(groups), size=(2000, len(groups)))
        r2s, rmses = [], []
        for d in draws:
            parts = pd.concat([p[p["group"] == groups[k]] for k in d])
            e = parts["y_pred"] - parts["y"]
            sst = float(np.sum((parts["y"] - parts["y"].mean()) ** 2))
            r2s.append(1 - float(np.sum(e ** 2)) / sst)
            rmses.append(float(np.sqrt(np.mean(e ** 2))))
        self.assertAlmostEqual(r.ci["r2_lo"], np.percentile(r2s, 2.5), places=9)
        self.assertAlmostEqual(r.ci["r2_hi"], np.percentile(r2s, 97.5), places=9)
        self.assertAlmostEqual(r.ci["rmse_lo"], np.percentile(rmses, 2.5), places=9)
        self.assertAlmostEqual(r.ci["rmse_hi"], np.percentile(rmses, 97.5), places=9)
        self.assertEqual((r.ci["level"], r.ci["n_boot"]), (0.95, 2000))
        self.assertLessEqual(r.ci["r2_lo"], r.metrics["r2"])
        # two groups (as grid_row_2dies.csv): no interval, a reason, nothing fails
        two = df[df["WAFERID"].isin(["W01"]) & df["LOTID"].isin(["L001", "L002"])]
        r2 = run_validation(two, FEATURES, ValidationConfig(scheme="LOWO"))
        self.assertEqual(r2.n_groups, 2)
        self.assertTrue(all(np.isnan(r2.ci[k]) for k in ("r2_lo", "r2_hi", "rmse_lo", "rmse_hi")))
        self.assertTrue(any("No bootstrap interval" in w for w in r2.warnings), r2.warnings)
        print("\n[E16] two groups: %s" % [w for w in r2.warnings if "bootstrap" in w])


class StoreRecordTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="semlab_rec_")
        self.db = os.path.join(self.tmp, "ws.sqlite")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_csv_files_of_a_run(self):
        df = group_a_frame()
        r = run_validation(df, FEATURES, ValidationConfig(scheme="LODO", selection=SelectionConfig("auto",
                                                                                                    n_features=3)))
        s = ExperimentStore(self.db, self.tmp)
        i = s.save("k3", r, {})
        folder = os.path.join(self.tmp, "experiments", str(i))
        self.assertTrue(os.path.isfile(os.path.join(folder, "fold_features.csv")))
        self.assertTrue(os.path.isfile(os.path.join(folder, "baselines.csv")))
        folds = s.folds(i)
        self.assertEqual(list(folds.columns)[-6:], ["bias", "selected", "k_ranked", "pruned", "inner_before",
                                                    "inner_after"])
        self.assertEqual(list(folds["pruned"].fillna("")), list(r.folds["pruned"]))
        self.assertEqual(list(folds["selected"]), list(r.folds["selected"]))
        np.testing.assert_allclose(folds["bias"], r.folds["bias"], rtol=1e-12)
        ff = s.fold_features(i)
        self.assertEqual(len(ff), len(r.folds) * r.n_features_in)
        self.assertEqual(ff["selected"].dtype, bool)
        pd.testing.assert_frame_equal(ff, r.fold_features.astype({"group": object}), check_exact=False, rtol=1e-12,
                                      check_dtype=False)
        # E14: frequencies equal the shares computed from the csv
        share = ff.groupby("feature")["selected"].mean()
        for _, row in r.selection.iterrows():
            self.assertAlmostEqual(row["frequency"], share[row["feature"]], places=12)
        pd.testing.assert_frame_equal(s.baselines(i), r.baselines, check_exact=False, rtol=1e-12)
        m = s.get(i).metrics
        for k in ("r2_lo", "r2_hi", "rmse_lo", "rmse_hi"):
            self.assertAlmostEqual(m[k], r.ci[k], places=12)
        self.assertEqual(s.get(i).config["selection"]["n_features"], 3)

    def test_old_database_opens_and_keeps_rows(self):
        # a database (and a run folder) written before this change: no combination_run table, no
        # fold_features.csv / baselines.csv
        con = sqlite3.connect(self.db)
        con.execute("""CREATE TABLE experiment (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, created_at TEXT NOT NULL,
  scheme TEXT NOT NULL, config_json TEXT NOT NULL, data_json TEXT NOT NULL,
  metrics_json TEXT NOT NULL, features_json TEXT NOT NULL, model_json TEXT NOT NULL,
  versions_json TEXT NOT NULL, notes TEXT NOT NULL DEFAULT '', tags TEXT NOT NULL DEFAULT '',
  duration_s REAL NOT NULL DEFAULT 0, level TEXT NOT NULL DEFAULT 'STR', cross_json TEXT)""")
        con.execute("INSERT INTO experiment (name, created_at, scheme, config_json, data_json, metrics_json,"
                    " features_json, model_json, versions_json) VALUES ('old', '2026-12-01T10:00:00', 'LODO',"
                    " '{}', '{}', '{\"r2\": 0.5}', '[]', '{\"features\": []}', '{}')")
        con.commit()
        con.close()
        os.makedirs(os.path.join(self.tmp, "experiments", "1"))
        s = ExperimentStore(self.db, self.tmp)
        self.assertEqual(list(s.list()["name"]), ["old"])
        self.assertEqual(len(s.fold_features(1)), 0)
        self.assertEqual(list(s.fold_features(1).columns), ["group", "feature", "selected", "rank", "coef", "coef_std"])
        self.assertEqual(list(s.baselines(1).columns), ["name", "r2", "rmse", "mae"])
        self.assertIsNone(s.permutation(1))
        self.assertEqual(len(s.combination_runs()), 0)


if __name__ == "__main__":
    unittest.main()
