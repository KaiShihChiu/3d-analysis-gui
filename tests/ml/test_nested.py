"""Decision D-36: auto selection's inner error is honest. The |r| ranking is redone for every held-out
unit of the inner score, so the units that score a size k never helped choose those k; pruning tests
each feature once against that error; the result says when the model is not better than one feature
alone (ValidationResult.reference_check); the store reads one image feature set (E-192, test_experiments)."""
import json
import os
import tempfile
import time
import unittest

import numpy as np
from sklearn.linear_model import Ridge

import semlab.ml.select as sel
from semlab.ml import ExperimentStore, ReferenceCheck, SelectionConfig, ValidationConfig, run_validation
from semlab.ml.select import _GroupLoo, _NestedGroups, _NestedRows, _RowLoo, _pool, _unit_pools, _x_dup
from tests.ml.frames import image_noise_frame

ALPHAS = tuple(float(a) for a in np.logspace(-3, 3, 13))
NOISE_SEEDS = 20
NOISE_MAX = 3          # of NOISE_SEEDS: seeds whose final model may hold a noise column (2 seen; 9 before D-36)


def _frame(n_groups=8, per_group=10, seed=0):
    """Row features 0..2 true, 3..6 noise, 7 a near-copy of 0 (|r| > 0.98), 8 constant within a group;
    groups of unequal size."""
    rng = np.random.RandomState(seed)
    sizes = per_group + rng.randint(-3, 4, size=n_groups)
    g = np.repeat(np.arange(n_groups), sizes)
    n = g.size
    X = rng.normal(size=(n, 9))
    X[:, 7] = X[:, 0] + 0.05 * rng.normal(size=n)
    X[:, 8] = rng.normal(size=n_groups)[g]
    y = X[:, :3] @ np.array([1.5, -1.0, 0.5]) + rng.normal(0, 1.0, size=n) + 0.5 * rng.normal(size=n_groups)[g]
    X = (X - X.mean(axis=0)) / X.std(axis=0)
    return X, y, g


def _by_hand(X, y, units, cfg, keep, k):
    """Leave one unit out: rank on the other units with _pool, ridge on its first k, predict the unit;
    (MSE at the best alpha, per-unit MSE there) over the unit labels in sorted order."""
    labels = np.unique(units)
    sse = np.zeros((len(ALPHAS), labels.size))
    for j, u in enumerate(labels):
        tr, te = units != u, units == u
        cols = _pool(X[tr], y[tr], cfg, keep)[:k]
        for i, a in enumerate(ALPHAS):
            r = Ridge(alpha=a).fit(X[tr][:, cols], y[tr])
            sse[i, j] = float(((r.predict(X[te][:, cols]) - y[te]) ** 2).sum())
    mse = sse.sum(axis=1) / len(y)
    i = int(np.argmin(mse))
    size = np.array([(units == u).sum() for u in labels], dtype=float)
    return float(mse[i]), sse[i] / size


class EngineTest(unittest.TestCase):
    def test_unit_pools_are_the_pool_of_the_other_units(self):
        X, y, g = _frame(seed=1)
        cfg = SelectionConfig("auto")
        eng = _NestedGroups(_GroupLoo(X, y, g, ALPHAS))
        for keep in ([], [5]):
            pools = _unit_pools(eng.r, _x_dup(X, cfg.corr_prune), keep, 9)
            for j, u in enumerate(np.unique(g)):
                tr = g != u
                want = _pool(X[tr], y[tr], cfg, keep)
                got = [int(c) for c in pools[j] if c >= 0]
                self.assertEqual(got, want[:9], "unit %d keep %s" % (u, keep))
                self.assertFalse(0 in got and 7 in got)          # the near-copy never joins its twin

    def test_group_errors_equal_refits(self):
        X, y, g = _frame(seed=2)
        cfg = SelectionConfig("auto")
        eng = _NestedGroups(_GroupLoo(X, y, g, ALPHAS))
        for keep in ([], [8]):
            pools = _unit_pools(eng.r, _x_dup(X, cfg.corr_prune), keep, 6)
            for k in (1, 2, 4, 6):
                mse, units = eng.errors(pools[:, :k])
                m2, u2 = _by_hand(X, y, g, cfg, keep, k)
                self.assertAlmostEqual(mse, m2, places=9)
                np.testing.assert_allclose(units, u2, rtol=1e-7, atol=1e-10)
                self.assertAlmostEqual(float(units @ eng.w), mse, places=10)

    def test_row_errors_equal_refits_and_the_group_engine(self):
        X, y, _ = _frame(n_groups=4, per_group=9, seed=3)
        cfg = SelectionConfig("auto")
        rows = np.arange(len(y))
        eng = _NestedRows(_RowLoo(X, y, ALPHAS))
        single = _NestedGroups(_GroupLoo(X, y, rows, ALPHAS))      # one row per group: the same score
        pools = _unit_pools(eng.r, _x_dup(X, cfg.corr_prune), [], 5)
        np.testing.assert_array_equal(pools, _unit_pools(single.r, _x_dup(X, cfg.corr_prune), [], 5))
        old = sel._BATCH_MAX_BYTES
        for k in (1, 3, 5):
            mse, units = eng.errors(pools[:, :k])
            m2, u2 = _by_hand(X, y, rows, cfg, [], k)
            self.assertAlmostEqual(mse, m2, places=9)
            np.testing.assert_allclose(units, u2, rtol=1e-7, atol=1e-10)
            m3, u3 = single.errors(pools[:, :k])
            self.assertAlmostEqual(mse, m3, places=9)
            try:
                sel._BATCH_MAX_BYTES = 4000                       # many small row chunks, the same numbers
                m4, u4 = eng.errors(pools[:, :k])
            finally:
                sel._BATCH_MAX_BYTES = old
            self.assertAlmostEqual(mse, m4, places=12)
            np.testing.assert_allclose(units, u4, rtol=1e-10)

    def test_one_ranking_for_every_unit_gives_the_old_score(self):
        """Where no unit changes the ranking (one strong feature, many rows), the nested score of the
        first k is the old score of the global prefix."""
        rng = np.random.RandomState(4)
        g = np.repeat(np.arange(12), 50)
        X = rng.normal(size=(600, 3))
        y = 3.0 * X[:, 0] + 1.0 * X[:, 1] + rng.normal(size=600)
        base = _GroupLoo(X, y, g, ALPHAS)
        eng = _NestedGroups(base)
        pools = _unit_pools(eng.r, None, [], 3)
        self.assertTrue((pools == pools[0]).all())
        for k in (1, 2, 3):
            self.assertAlmostEqual(eng.errors(pools[:, :k])[0], base.score(list(pools[0, :k])), places=10)


def _noise_counts(result):
    fm = result.final_model
    noise = [f for f in fm.features if f.startswith("IMG_internal_") and f != "IMG_internal_real"]
    return noise


class NoiseImageColumnsTest(unittest.TestCase):
    def test_noise_image_columns_stay_out_over_20_seeds(self):
        """builder-ui's Images walk in miniature: 24 dies, 16 STR rows each, two true STR features, 31
        image columns of noise with one value per die, a TEM offset per die. Before D-36, 9 of 20 seeds
        kept noise columns in the final model and 9 validated above the main feature alone."""
        t0 = time.perf_counter()
        lines, with_noise, worse = [], [], []
        for seed in range(NOISE_SEEDS):
            df, feats = image_noise_frame(seed=seed)
            r = run_validation(df, feats, ValidationConfig(scheme="LODO", main_feature="GLR_FSW_L0"))
            noise = _noise_counts(r)
            rc = r.reference_check
            if noise:
                with_noise.append(seed)
            if rc.diff_mse > rc.se_diff_mse:
                worse.append(seed)
            lines.append("seed %d: %d noise, inner RMSE %.3f, RMSE %.3f, main alone %.3f, diff %.4f (se %.4f)"
                         % (seed, len(noise), np.sqrt(r.final_model.inner_after), rc.model_rmse,
                            rc.reference_rmse, rc.diff_mse, rc.se_diff_mse))
        print("\n[D-36 noise] LODO auto, %d seeds, %.1f s: final model with a noise column in %d (%s); validated "
              "MSE above the main feature alone by more than one paired SE in %d (%s)\n  %s"
              % (NOISE_SEEDS, time.perf_counter() - t0, len(with_noise), with_noise, len(worse), worse,
                 "\n  ".join(lines)))
        self.assertLessEqual(len(with_noise), NOISE_MAX)
        self.assertEqual(worse, [])

    def test_a_real_die_level_column_is_still_found(self):
        """IMG_internal_real is the die's TEM offset plus noise (like SITE_AVG_CD): it is found beside the
        two STR features, and the model beats the main feature alone."""
        found, lines = 0, []
        for seed in range(5):
            df, feats = image_noise_frame(seed=seed, img_real=0.2)
            r = run_validation(df, feats, ValidationConfig(scheme="LODO", main_feature="GLR_FSW_L0"))
            fm = r.final_model
            hit = {"GLR_FSW_L0", "GLR_BSW_L0", "IMG_internal_real"} <= set(fm.features)
            found += int(hit)
            freq = r.selection.set_index("feature")["frequency"]["IMG_internal_real"]
            lines.append("seed %d: final %s, real column in %.2f of folds, RMSE %.3f, main alone %.3f"
                         % (seed, fm.features, freq, r.metrics["rmse"], r.metrics["main_feature_rmse"]))
            self.assertFalse(r.reference_check.not_better)
            self.assertGreater(freq, 0.9)
        print("\n[D-36 real die column] found in %d of 5 seeds\n  %s" % (found, "\n  ".join(lines)))
        self.assertEqual(found, 5)


class RecordTest(unittest.TestCase):
    def test_config_field_and_old_records(self):
        self.assertTrue(SelectionConfig().nested_rank)
        cfg = ValidationConfig(selection=SelectionConfig("auto", nested_rank=False))
        back = ValidationConfig.from_dict(json.loads(json.dumps(cfg.to_dict())))
        self.assertFalse(back.selection.nested_rank)
        self.assertTrue(ValidationConfig.from_dict(ValidationConfig().to_dict()).selection.nested_rank)
        # stored before D-36: one ranking on all training rows
        self.assertFalse(ValidationConfig.from_dict({"selection": {"method": "auto"}}).selection.nested_rank)

    def test_nested_off_is_the_old_auto(self):
        df, feats = image_noise_frame(seed=1, n_img=8)
        old = run_validation(df, feats, ValidationConfig(scheme="LODO", selection=SelectionConfig(nested_rank=False)))
        new = run_validation(df, feats, ValidationConfig(scheme="LODO"))
        self.assertTrue(new.final_model.prune_note.startswith(
            "Auto chose the top %d by correlation (scored with the ranking redone" % new.final_model.k_ranked)
            or new.final_model.prune_note == "")
        self.assertNotIn("ranking redone", old.final_model.prune_note)

    def test_reference_check_on_the_result_and_in_the_store(self):
        df, feats = image_noise_frame(seed=0, n_img=12)
        noise = [f for f in feats if f.startswith("IMG_")]
        # selection none on the main feature and twelve noise columns: worse than the main feature alone
        bad = run_validation(df, ["GLR_FSW_L0"] + noise,
                             ValidationConfig(scheme="LODO", main_feature="GLR_FSW_L0",
                                              selection=SelectionConfig("none")))
        rc = bad.reference_check
        self.assertIsInstance(rc, ReferenceCheck)
        self.assertTrue(rc.not_better)
        self.assertEqual((rc.reference, rc.feature, rc.n_groups), ("main_feature", "GLR_FSW_L0", 24))
        self.assertAlmostEqual(rc.model_rmse, bad.metrics["rmse"], places=12)
        self.assertAlmostEqual(rc.reference_rmse, bad.metrics["main_feature_rmse"], places=12)
        self.assertAlmostEqual(rc.diff_mse, rc.model_rmse ** 2 - rc.reference_rmse ** 2, places=10)
        self.assertTrue(np.isfinite(rc.se_diff_mse) and rc.se_diff_mse > 0)
        self.assertTrue(any("not below that of the main feature alone" in w for w in bad.warnings))
        good = run_validation(df, ["GLR_FSW_L0", "GLR_BSW_L0"], ValidationConfig(scheme="LODO",
                                                                               selection=SelectionConfig("none")))
        self.assertEqual(good.reference_check.reference, "best_single")      # no main feature: best single
        self.assertFalse(good.reference_check.not_better)
        alone = run_validation(df, ["GLR_FSW_L0"], ValidationConfig(scheme="LODO", main_feature="GLR_FSW_L0",
                                                                    selection=SelectionConfig("none")))
        self.assertFalse(alone.reference_check.not_better)                  # the model is that feature alone
        few = run_validation(df[df["XINDEX"] < -1], ["GLR_FSW_L0", "GLR_BSW_L0"],
                             ValidationConfig(scheme="LODO", main_feature="GLR_FSW_L0"))
        self.assertLess(few.reference_check.n_groups, 10)
        self.assertTrue(np.isnan(few.reference_check.se_diff_mse))
        with tempfile.TemporaryDirectory() as d:
            store = ExperimentStore(os.path.join(d, "e.sqlite"), d)
            try:
                exp = store.save("bad", bad, {})
                got = store.extras(exp)["reference_check"]
                self.assertEqual(ReferenceCheck.from_dict(json.loads(json.dumps(got))), rc)
                self.assertEqual(json.loads(json.dumps(rc.to_dict())), got)
            finally:
                store.close()
        self.assertIsNone(ReferenceCheck.from_dict(None))


class PerWaferTest(unittest.TestCase):
    """qa's per_wafer table (E25): LOWO auto keeps the true three with and without LOT03-W01."""

    def test_true_three_with_and_without_the_one_die_wafer(self):
        try:
            from tests.e2e.test_e_per_wafer import project
            p = project()
        except (ImportError, unittest.SkipTest) as e:
            self.skipTest("the per_wafer fixture is not available: %s" % e)
        mt = p.table()
        df = mt.df
        lw = (df["LOTID"].astype(str) + "|" + df["WAFERID"].astype(str)).to_numpy()
        true3 = {"GLR_FSW_L0", "GLR_BSW_L0", "SITE_AVG_CD"}
        lines = []
        for label, d in (("6 wafers", df), ("without LOT03-W01", df[lw != "LOT03|W01"])):
            r = run_validation(d, mt.features, ValidationConfig(scheme="LOWO", selection=SelectionConfig("auto")))
            fm = r.final_model
            lines.append("%s: final %s, R2 %.4f, RMSE %.4f, kept per fold %s"
                         % (label, fm.features, r.metrics["r2"], r.metrics["rmse"], list(r.folds["n_selected"])))
            self.assertEqual(set(fm.features), true3, lines[-1])
            for s in r.folds["selected"]:
                self.assertTrue(true3 <= set(s.split(";")), lines[-1])
        print("\n[D-36 per_wafer] LOWO auto\n  " + "\n  ".join(lines))


if __name__ == "__main__":
    unittest.main()
