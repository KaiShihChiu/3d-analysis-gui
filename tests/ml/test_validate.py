import json
import multiprocessing
import os
import pickle
import random
import unittest
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

import semlab.ml as ml
from semlab.ml import (MlError, SCHEMES, SelectionConfig, ValidationConfig, combine, fit_final_model,
                       group_labels, make_fold_batches, predict, prepare_xy, run_fold_batch,
                       run_validation)
from tests._timing import check_budget, timed
from tests.ml.frames import FEATURES, TRUE_FEATURES, group_a_frame, wide_frame


def _small_frame(n_groups=6, per_group=5, seed=0):
    rng = np.random.RandomState(seed)
    n = n_groups * per_group
    df = pd.DataFrame({
        "LOTID": "L1", "WAFERID": ["W%d" % (i // per_group) for i in range(n)],
        "XINDEX": np.zeros(n, dtype=np.int64), "YINDEX": np.zeros(n, dtype=np.int64),
        "SITE": np.arange(n, dtype=np.int64) // per_group,
        "A": rng.normal(size=n), "B": rng.normal(size=n), "C": rng.normal(size=n),
    })
    df["TEM"] = 1.0 + 2.0 * df["A"] - df["B"] + rng.normal(0, 0.1, size=n)
    return df


class GroupLabelTest(unittest.TestCase):
    def setUp(self):
        self.df = pd.DataFrame({"LOTID": ["L1", "L1", "L1", "L2"], "WAFERID": ["W1", "W1", "W2", "W1"],
                                "XINDEX": [0, 1, 0, 0], "YINDEX": [2, 2, -1, 2],
                                "SITE": np.array([5, -1, 5, 7], dtype=np.int64)})

    def test_schemes(self):
        self.assertEqual(list(group_labels(self.df, "LOWO")), ["L1|W1", "L1|W1", "L1|W2", "L2|W1"])
        self.assertEqual(list(group_labels(self.df, "LODO")),
                         ["L1|W1|0|2", "L1|W1|1|2", "L1|W2|0|-1", "L2|W1|0|2"])
        self.assertEqual(list(group_labels(self.df, "LOFO")), ["L1|W1|5", "?1", "L1|W2|5", "L2|W1|7"])
        self.assertEqual(list(group_labels(self.df, "LOFO", site_scope="number")), ["5", "?1", "5", "7"])

    def test_float_site_written_as_integer(self):
        df = self.df.copy()
        df["SITE"] = df["SITE"].astype(float)
        self.assertEqual(group_labels(df, "LOFO")[0], "L1|W1|5")

    def test_unknown_scheme_and_missing_column(self):
        with self.assertRaises(MlError):
            group_labels(self.df, "LOXO")
        with self.assertRaises(MlError):
            group_labels(self.df.drop(columns="SITE"), "LOFO")


class PrepareTest(unittest.TestCase):
    def test_drops_with_reasons(self):
        df = _small_frame()
        n = len(df)
        df["MOSTLY_NAN"] = np.where(np.arange(n) < n // 2, np.nan, 1.0 + np.arange(n))
        df["CONST"] = 3.0
        df["TEXT"] = ["x%d" % i for i in range(n)]
        df.loc[0, "TEM"] = np.nan
        df.loc[1, ["A", "B", "C"]] = np.nan
        d = prepare_xy(df, ["A", "B", "C", "MOSTLY_NAN", "CONST", "TEXT", "NOPE"], ValidationConfig())
        self.assertEqual(d.feature_names, ["A", "B", "C"])
        self.assertTrue(d.dropped_features["MOSTLY_NAN"].startswith("missing "))
        self.assertTrue(d.dropped_features["MOSTLY_NAN"].endswith(" %"))
        self.assertEqual(d.dropped_features["CONST"], "constant")
        self.assertEqual(d.dropped_features["TEXT"], "not numeric")
        self.assertIn("NOPE", d.dropped_features)
        self.assertEqual(d.n_dropped_rows, 2)
        self.assertEqual(list(d.row_index[:2]), [2, 3])
        self.assertEqual(d.X.dtype, np.float64)
        self.assertFalse(np.isnan(d.y).any())

    def test_fewer_than_two_groups_raises(self):
        df = _small_frame()
        df["WAFERID"] = "W1"
        with self.assertRaises(MlError) as cm:
            prepare_xy(df, ["A", "B"], ValidationConfig(scheme="LOWO"))
        self.assertIn("at least 2", str(cm.exception))
        with self.assertRaises(MlError):
            run_validation(df, ["A", "B"], ValidationConfig(scheme="LOWO"))

    def test_no_feature_or_row_raises(self):
        df = _small_frame()
        with self.assertRaises(MlError):
            prepare_xy(df, [], ValidationConfig())
        df["TEM"] = np.nan
        with self.assertRaises(MlError):
            prepare_xy(df, ["A"], ValidationConfig())


class LeakageTest(unittest.TestCase):
    """Written first: with the target permuted, nothing may be learnt from the held-out group."""

    def test_permuted_target_scores_near_zero(self):
        df = group_a_frame(seed=11)
        rng = np.random.RandomState(1234)
        df["TEM"] = rng.permutation(df["TEM"].to_numpy())
        for scheme in SCHEMES:
            r = run_validation(df, FEATURES, ValidationConfig(scheme=scheme, selection=SelectionConfig("auto")))
            print("\n[leakage] %s permuted target: out-of-fold R2 = %.4f over %d groups"
                  % (scheme, r.metrics["r2"], r.n_groups))
            self.assertLess(r.metrics["r2"], 0.2)

    def test_selection_never_sees_test_rows(self):
        # LEAK equals the target on wafer W0 only and is noise elsewhere: the fold holding W0 out would
        # select it, and predict W0 perfectly, only if selection looked at the held-out rows.
        df = _small_frame(n_groups=8, per_group=6, seed=5)
        rng = np.random.RandomState(9)
        df["LEAK"] = rng.normal(size=len(df))
        held = (df["WAFERID"] == "W0").to_numpy()
        df.loc[held, "LEAK"] = df.loc[held, "TEM"]
        # alpha by rows: the refit by hand below is RidgeCV's own rule
        cfg = ValidationConfig(scheme="LOWO", selection=SelectionConfig("forward"), alpha_by="rows")
        data = prepare_xy(df, ["C", "LEAK"], cfg)
        folds = {f.group: f for b in make_fold_batches(data, cfg, 1) for f in run_fold_batch(b)}
        self.assertNotIn("LEAK", folds["L1|W0"].selected)
        # and the fold's imputation and scaling used train rows only: refit by hand on the train rows
        tr = ~held
        from sklearn.linear_model import RidgeCV
        Xtr = df.loc[tr, folds["L1|W0"].selected].to_numpy(dtype=float)
        mu, sd = Xtr.mean(axis=0), Xtr.std(axis=0)
        sk = RidgeCV(alphas=cfg.alphas).fit((Xtr - mu) / sd, df.loc[tr, "TEM"].to_numpy())
        Xte = df.loc[held, folds["L1|W0"].selected].to_numpy(dtype=float)
        np.testing.assert_allclose(folds["L1|W0"].y_pred, sk.predict((Xte - mu) / sd), atol=1e-10)


class RecoveryTest(unittest.TestCase):
    def test_group_a_relation_under_three_schemes(self):
        df = group_a_frame()
        for scheme in SCHEMES:
            r = run_validation(df, FEATURES, ValidationConfig(scheme=scheme))
            freq = r.selection.set_index("feature")["frequency"]
            print("\n[group A] %s: R2 = %.4f, groups = %d, rows = %d, frequency FSW = %.3f, BSW = %.3f, "
                  "final = %s" % (scheme, r.metrics["r2"], r.n_groups, r.n_rows, freq["GLR_FSW_L0"],
                                  freq["GLR_BSW_L0"], r.final_model.features))
            self.assertGreater(r.metrics["r2"], 0.8)
            for f in TRUE_FEATURES:
                self.assertGreater(freq[f], 0.9)
            for sel in r.folds["n_selected"]:
                self.assertGreaterEqual(sel, 2)
            self.assertEqual(set(r.metrics), {"r2", "rmse", "mae", "bias", "pearson_r", "train_rmse",
                                              "rmse_fold_mean", "rmse_fold_std", "rmse_fold_max"})
            self.assertEqual(list(r.predictions.columns), ["row", "group", "y", "y_pred", "residual"])
            self.assertEqual(list(r.folds.columns),
                             ["group", "n_train", "n_test", "n_test_dies", "alpha", "alpha_end", "alpha_trend",
                              "n_selected", "rmse", "train_rmse", "bias", "selected", "k_ranked", "pruned",
                              "inner_before", "inner_after"])
            self.assertEqual(list(r.selection.columns), ["feature", "frequency", "in_final", "coef", "coef_std",
                                                         "rank_mean", "coef_mean", "coef_sd", "sign_agreement"])
            self.assertEqual(list(r.fold_features.columns),
                             ["group", "feature", "selected", "rank", "coef", "coef_std"])
            self.assertEqual(len(r.fold_features), r.n_groups * r.n_features_in)
            self.assertEqual(list(r.baselines.columns), ["name", "r2", "rmse", "mae"])
            self.assertEqual(set(r.ci), {"r2_lo", "r2_hi", "rmse_lo", "rmse_hi", "level", "n_boot"})

    def test_forward_and_none(self):
        df = group_a_frame()
        for method in ("forward", "none"):
            r = run_validation(df, FEATURES, ValidationConfig(scheme="LOWO", selection=SelectionConfig(method)))
            print("\n[group A] LOWO %s: R2 = %.4f" % (method, r.metrics["r2"]))
            self.assertGreater(r.metrics["r2"], 0.8)


class BatchedPathTest(unittest.TestCase):
    def test_batches_in_process_pool_equal_reference(self):
        df = group_a_frame(seed=3)
        cfg = ValidationConfig(scheme="LODO")
        ref = run_validation(df, FEATURES, cfg)
        data = prepare_xy(df, FEATURES, cfg)
        batches = make_fold_batches(data, cfg, 3)
        self.assertEqual(len(batches), 3)
        self.assertTrue(all(b.folds for b in batches))
        for k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
            os.environ[k] = "1"           # the BLAS thread rule (contracts 2.3): before the pool starts
        ctx = multiprocessing.get_context("spawn")
        with ProcessPoolExecutor(max_workers=2, mp_context=ctx) as pool:
            futures = [pool.submit(run_fold_batch, b) for b in batches]
            final_f = pool.submit(fit_final_model, data, cfg)
            folds = [fr for f in futures for fr in f.result()]
            final = final_f.result()
        random.Random(0).shuffle(folds)
        res = combine(data, cfg, folds, final)
        diff = np.max(np.abs(res.predictions["y_pred"].to_numpy() - ref.predictions["y_pred"].to_numpy()))
        print("\n[batched] max |y_pred difference| over %d rows = %.3g" % (len(ref.predictions), diff))
        self.assertLess(diff, 1e-9)
        self.assertTrue((res.predictions["row"].to_numpy() == ref.predictions["row"].to_numpy()).all())
        for k, v in ref.metrics.items():
            self.assertAlmostEqual(v, res.metrics[k], delta=1e-9)
        np.testing.assert_allclose(final.coef, ref.final_model.coef, atol=1e-12)

    def test_batch_count(self):
        df = _small_frame(n_groups=5)
        cfg = ValidationConfig(scheme="LOWO")
        data = prepare_xy(df, ["A", "B", "C"], cfg)
        self.assertEqual(len(make_fold_batches(data, cfg, 16)), 5)
        sizes = [len(b.folds) for b in make_fold_batches(data, cfg, 2)]
        self.assertEqual(sorted(sizes), [2, 3])
        self.assertEqual(len(make_fold_batches(data, cfg, 0)), 1)
        pickle.loads(pickle.dumps(make_fold_batches(data, cfg, 2)))

    def test_missing_folds_raise(self):
        df = _small_frame()
        cfg = ValidationConfig(scheme="LOWO")
        data = prepare_xy(df, ["A", "B"], cfg)
        batches = make_fold_batches(data, cfg, 2)
        with self.assertRaises(MlError):
            combine(data, cfg, run_fold_batch(batches[0]), fit_final_model(data, cfg))


class EdgeCaseTest(unittest.TestCase):
    def test_fold_with_one_test_row(self):
        df = _small_frame(n_groups=5, per_group=6)
        df.loc[0, "WAFERID"] = "SOLO"
        r = run_validation(df, ["A", "B", "C"], ValidationConfig(scheme="LOWO"))
        solo = r.folds.set_index("group").loc["L1|SOLO"]
        self.assertEqual(solo["n_test"], 1)
        p = r.predictions[r.predictions["group"] == "L1|SOLO"].iloc[0]
        self.assertAlmostEqual(solo["rmse"], abs(p["y_pred"] - p["y"]), places=12)
        self.assertEqual(len(r.folds), 6)

    def test_feature_constant_in_one_fold(self):
        df = _small_frame(n_groups=6, per_group=5)
        held = df["WAFERID"] == "W2"
        df["ODD"] = 7.0
        df.loc[held, "ODD"] = np.linspace(0, 1, int(held.sum()))
        r = run_validation(df, ["A", "B", "ODD"], ValidationConfig(scheme="LOWO",
                                                                  selection=SelectionConfig("none")))
        data = prepare_xy(df, ["A", "B", "ODD"], ValidationConfig(scheme="LOWO",
                                                                  selection=SelectionConfig("none")))
        res = []
        for b in make_fold_batches(data, r.config, 6):
            res += run_fold_batch(b)
        by_group = {f.group: f for f in res}
        self.assertNotIn("ODD", by_group["L1|W2"].selected)
        self.assertIn("ODD", by_group["L1|W0"].selected)
        self.assertTrue(np.isfinite(r.predictions["y_pred"]).all())

    def test_more_features_than_rows(self):
        rng = np.random.RandomState(4)
        n, p = 12, 30
        df = pd.DataFrame(rng.normal(size=(n, p)), columns=["F%d" % i for i in range(p)])
        df["LOTID"], df["WAFERID"] = "L", ["W%d" % (i % 4) for i in range(n)]
        df["TEM"] = df["F0"] * 2 + rng.normal(0, 0.1, size=n)
        names = ["F%d" % i for i in range(p)]
        for method in ("auto", "forward", "none"):
            r = run_validation(df, names, ValidationConfig(scheme="LOWO", selection=SelectionConfig(method)))
            self.assertTrue(np.isfinite(r.predictions["y_pred"]).all())
            self.assertTrue(any("More features" in w for w in r.warnings))
            self.assertTrue(any("Only 4 groups" in w for w in r.warnings))

    def test_all_nan_in_train_fold_imputes_zero(self):
        df = _small_frame(n_groups=4, per_group=5)
        df["SPARSE"] = np.nan
        df.loc[df["WAFERID"] == "W0", "SPARSE"] = np.arange(5.0)
        cfg = ValidationConfig(scheme="LOWO", max_missing=1.0)
        r = run_validation(df, ["A", "B", "SPARSE"], cfg)
        self.assertTrue(np.isfinite(r.predictions["y_pred"]).all())

    def test_cancel(self):
        df = _small_frame()
        with self.assertRaises(ml.Cancelled):
            run_validation(df, ["A", "B"], ValidationConfig(scheme="LOWO"), cancel=lambda: True)
        seen = []
        run_validation(df, ["A", "B"], ValidationConfig(scheme="LOWO"), progress=lambda f, m: seen.append(f))
        self.assertEqual(seen[-1], 1.0)


class FinalModelTest(unittest.TestCase):
    def test_predict_reproduces_sklearn(self):
        from sklearn.linear_model import RidgeCV
        df = group_a_frame(seed=21)
        cfg = ValidationConfig(scheme="LODO", selection=SelectionConfig("none"))
        r = run_validation(df, FEATURES, cfg)
        model = r.final_model
        X = df[model.features].to_numpy(dtype=float)
        med = np.nanmedian(X, axis=0)
        Xi = np.where(np.isnan(X), med, X)
        mu, sd = Xi.mean(axis=0), Xi.std(axis=0)
        sk = RidgeCV(alphas=cfg.alphas).fit((Xi - mu) / sd, df["TEM"].to_numpy())
        expect = sk.predict((Xi - mu) / sd)
        got = predict(model, df)
        print("\n[final] max |predict - sklearn| = %.3g, alpha = %g" % (np.max(np.abs(got - expect)), model.alpha))
        np.testing.assert_allclose(got, expect, rtol=0, atol=1e-9)
        self.assertAlmostEqual(model.alpha, float(sk.alpha_))
        np.testing.assert_allclose(model.coef_std, sk.coef_, atol=1e-12)

    def test_round_trips(self):
        df = group_a_frame()
        cfg = ValidationConfig(scheme="LOFO", site_scope="number",
                               selection=SelectionConfig("forward", max_features=5, corr_prune=0.9))
        back = ValidationConfig.from_dict(json.loads(json.dumps(cfg.to_dict())))
        self.assertEqual(back, cfg)
        model = run_validation(df, FEATURES, cfg).final_model
        m2 = ml.FinalModel.from_dict(json.loads(json.dumps(model.to_dict())))
        np.testing.assert_allclose(predict(m2, df), predict(model, df), atol=1e-12)
        with self.assertRaises(MlError):
            predict(model, df.drop(columns=model.features[0]))
        # a record stored before D-30 chose alpha by rows, and reads back so
        # and before D-34 auto did not prune
        self.assertEqual(ValidationConfig.from_dict({}),
                         ValidationConfig(alpha_by="rows", selection=SelectionConfig(prune=False,
                                                                                     nested_rank=False)))
        self.assertEqual(ValidationConfig().alpha_by, "scheme")


class TimingTest(unittest.TestCase):
    def test_three_schemes_400_by_30_auto(self):
        df = wide_frame()
        names = [c for c in df.columns if c.startswith("F")]

        def run():
            out = []
            for scheme in SCHEMES:
                r = run_validation(df, names, ValidationConfig(scheme=scheme))
                out.append("%s %d folds R2 %.3f" % (scheme, r.n_groups, r.metrics["r2"]))
            return out
        out, dt, baselines = timed(run)
        print("\n[timing] three schemes, 400 rows x 30 features, auto: %.2f s (%s)" % (dt, "; ".join(out)))
        check_budget(self, dt, 20.0, "[timing] three schemes, 400 x 30, auto", baselines)


if __name__ == "__main__":
    unittest.main()
