"""Decision D-34: auto selection prunes its top k backwards within one standard error of the lowest inner
error (a relative floor below that), warns on a final feature most folds did not pick, and records
what pruning did per fold and for the final model."""
import json
import types
import unittest

import numpy as np
from sklearn.linear_model import Ridge

from semlab.ml import FinalModel, SelectionConfig, ValidationConfig, run_validation
from semlab.ml.select import PRUNE_FLOOR, _GroupLoo, _RowLoo, select_features
from semlab.ml.validate import _unstable_warnings
from tests.ml.frames import wafers_features, wafers_frame

ALPHAS = tuple(float(a) for a in np.logspace(-3, 3, 13))


def _frame(n_groups=40, per_group=20, b=(2.0, -1.5, 1.0), n_noise=7, seed=0, noise=1.0):
    """Row-level features: len(b) true ones (columns 0..), n_noise noise ones; groups of equal size."""
    rng = np.random.RandomState(seed)
    n = n_groups * per_group
    X = rng.normal(size=(n, len(b) + n_noise))
    y = X[:, :len(b)] @ np.asarray(b, dtype=float) + rng.normal(0, noise, size=n)
    groups = np.repeat(np.arange(n_groups), per_group)
    return X, y, groups


class PruneSelectTest(unittest.TestCase):
    def test_forced_top_8_prunes_to_the_true_three(self):
        X, y, g = _frame(seed=1)
        info = {}
        cfg = SelectionConfig("auto", k_grid=(8,))
        out = select_features(X, y, cfg, ALPHAS, groups=g, info=info)
        self.assertEqual(sorted(out), [0, 1, 2])
        self.assertEqual(info["k_ranked"], 8)
        self.assertEqual(len(info["pruned"]), 5)
        self.assertIn(info["rule"], ("se", "floor"))
        self.assertEqual(info["n_units"], 40)
        old = select_features(X, y, SelectionConfig("auto", k_grid=(8,), prune=False), ALPHAS, groups=g, info={})
        self.assertEqual(len(old), 8)
        self.assertEqual(sorted(out), sorted(set(out) & set(old)))

    def test_keep_is_never_dropped(self):
        X, y, g = _frame(seed=2)
        out = select_features(X, y, SelectionConfig("auto", k_grid=(8,)), ALPHAS, groups=g, keep=[9])
        self.assertIn(9, out)
        self.assertEqual(sorted(out), [0, 1, 2, 9])

    def test_n_features_is_not_pruned(self):
        X, y, g = _frame(seed=3)
        out = select_features(X, y, SelectionConfig("auto", n_features=6), ALPHAS, groups=g)
        self.assertEqual(len(out), 6)

    def test_weak_true_feature_stays(self):
        """A true feature of coefficient b (sd 1, noise sd 1) beside two strong ones and seven noise
        columns, top 8 forced. Prints the smallest b pruning keeps, at 800 and 30,000 rows."""
        lines = []
        for n_groups, per in ((40, 20), (50, 600)):
            kept_at = []
            for b in (0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5):
                hits = 0
                for seed in range(5):
                    X, y, g = _frame(n_groups, per, b=(2.0, -1.5, b), seed=seed)
                    info = {}
                    out = select_features(X, y, SelectionConfig("auto", k_grid=(8,)), ALPHAS, groups=g, info=info)
                    hits += int(2 in out)
                kept_at.append((b, hits))
            lines.append("%d rows (%d groups): kept in 5 seeds at b=%s" % (
                n_groups * per, n_groups, ", ".join("%.2f:%d" % kv for kv in kept_at)))
            # b^2 = 0.16 of the noise variance is kept in every seed at both sizes
            self.assertEqual(dict(kept_at)[0.4], 5, lines[-1])
            self.assertEqual(dict(kept_at)[0.5], 5, lines[-1])
        print("\n[prune weak] " + "; ".join(lines))

    def test_unit_errors_per_group_by_hand(self):
        X, y, g = _frame(n_groups=6, per_group=15, seed=4, n_noise=2)
        g = np.where(np.arange(len(g)) < 5, 0, g)          # unequal groups: 20, 10, 15, ...
        cols = [0, 1, 2, 3]
        scorer = _GroupLoo(X, y, g, ALPHAS)
        mse, m_u, w = scorer.unit_errors(cols)
        self.assertAlmostEqual(mse, scorer.score(cols), places=12)
        self.assertAlmostEqual(float(m_u @ w), mse, places=12)
        a = ALPHAS[int(np.argmin(scorer.mse_alphas(cols)))]
        for k in range(6):
            tr, te = g != k, g == k
            r = Ridge(alpha=a).fit(X[tr][:, cols], y[tr])
            self.assertAlmostEqual(m_u[k], float(np.mean((r.predict(X[te][:, cols]) - y[te]) ** 2)), places=9)
            self.assertAlmostEqual(w[k], te.sum() / float(len(y)), places=15)
        combos = np.array([[1, 2, 3], [0, 2, 3], [0, 1, 3], [0, 1, 2]])     # cols without each one
        sc, units = scorer.score_many_units(combos)
        d_sc, d_units = scorer.drop_one_units(cols)
        np.testing.assert_allclose(d_sc, sc, rtol=1e-9)
        np.testing.assert_allclose(d_units, units, rtol=1e-7, atol=1e-10)
        np.testing.assert_allclose(sc, scorer.score_many(combos), rtol=1e-12)
        for c, row in enumerate(combos):
            m1, u1, _ = scorer.unit_errors(list(row))
            self.assertAlmostEqual(sc[c], m1, places=10)
            np.testing.assert_allclose(units[c], u1, rtol=1e-9, atol=1e-12)

    def test_unit_errors_rows(self):
        X, y, _ = _frame(n_groups=1, per_group=40, seed=5, n_noise=2)
        cols = [0, 1, 2]
        scorer = _RowLoo(X, y, ALPHAS)
        mse, r_u, w = scorer.unit_errors(cols)
        self.assertEqual(r_u.size, 40)
        self.assertAlmostEqual(mse, scorer.score(cols), places=12)
        self.assertAlmostEqual(float(r_u @ w), mse, places=12)
        combos = np.array([[1, 2], [0, 2], [0, 1]])                          # cols without each one
        sc, units = scorer.score_many_units(combos)
        np.testing.assert_allclose(sc, scorer.score_many(combos), rtol=1e-10)
        d_sc, d_units = scorer.drop_one_units(cols)
        np.testing.assert_allclose(d_sc, sc, rtol=1e-9)
        np.testing.assert_allclose(d_units, units, rtol=1e-7, atol=1e-10)
        for c, row in enumerate(combos):
            np.testing.assert_allclose(units[c], scorer.unit_errors(list(row))[1], rtol=1e-8, atol=1e-12)

    def test_few_units_use_the_floor(self):
        X, y, g = _frame(n_groups=4, per_group=50, seed=6)
        info = {}
        select_features(X, y, SelectionConfig("auto", k_grid=(8,)), ALPHAS, groups=g, info=info)
        self.assertEqual(info["n_units"], 4)
        self.assertEqual(info["rule"], "floor")


class PruneValidationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.df = wafers_frame((8, 1, 3, 2, 5, 1, 4, 2), structures=10, seed=2, n_wafer_noise=2, n_die_noise=3)
        cls.feats = wafers_features(cls.df)

    def test_record_per_fold_and_final(self):
        cfg = ValidationConfig(scheme="LOWO", selection=SelectionConfig("auto", k_grid=(8,)))
        r = run_validation(self.df, self.feats, cfg)
        for _, row in r.folds.iterrows():
            kept = [s for s in row["selected"].split(";") if s]
            pruned = [s for s in row["pruned"].split(";") if s]
            self.assertEqual(row["k_ranked"], len(kept) + len(pruned))
            self.assertTrue(np.isfinite(row["inner_before"]) and np.isfinite(row["inner_after"]))
        fm = r.final_model
        self.assertEqual(fm.k_ranked, len(fm.features) + len(fm.pruned))
        self.assertTrue(fm.prune_note.startswith("Auto chose the top %d by correlation" % fm.k_ranked))
        self.assertIn("GLR_FSW_L0", fm.features)
        self.assertIn("GLR_BSW_L0", fm.features)
        back = FinalModel.from_dict(json.loads(json.dumps(fm.to_dict())))
        self.assertEqual((back.k_ranked, back.pruned, back.prune_note), (fm.k_ranked, fm.pruned, fm.prune_note))
        self.assertAlmostEqual(back.inner_after, fm.inner_after, places=15)
        empty = json.loads(json.dumps(FinalModel.from_dict({}).to_dict()))
        self.assertIsNone(empty["inner_before"])      # NaN is written as null
        self.assertIsNone(empty["inner_after"])
        cfg2 = ValidationConfig.from_dict(json.loads(json.dumps(cfg.to_dict())))
        self.assertEqual(cfg2.selection, cfg.selection)
        print("\n[prune record] LOWO 8 wafers, top 8 forced: per fold kept/k %s; final %s, %s"
              % (["%d/%d" % (a, b) for a, b in zip(r.folds["n_selected"], r.folds["k_ranked"])], fm.features,
                 fm.prune_note))

    def test_wafer_offsets_do_not_throw_out_a_true_feature(self):
        """A TEM offset per wafer that no feature explains makes the held-out wafers differ a lot; an
        unpaired standard error then swallowed GLR_BSW_L0 (0.21 of an inner MSE of 0.69 at 30,000 rows).
        The paired one keeps both true features wherever the top k held them."""
        df = wafers_frame((6,) * 8, structures=40, seed=2, wafer_effect=0.6, n_wafer_noise=6, n_die_noise=4)
        feats = wafers_features(df)
        r = run_validation(df, feats, ValidationConfig(scheme="LOWO"))
        old = run_validation(df, feats, ValidationConfig(scheme="LOWO", selection=SelectionConfig(prune=False)))
        lost = 0
        for (_, a), (_, b) in zip(r.folds.iterrows(), old.folds.iterrows()):
            for f in ("GLR_FSW_L0", "GLR_BSW_L0"):
                lost += int(f in b["selected"].split(";") and f not in a["selected"].split(";"))
        print("\n[prune wafer offsets] 8 wafers x 6 dies x 40, LOWO auto: final %s (unpruned %s); per fold kept %s "
              "(unpruned %s); true features lost by pruning %d; R2 %.4f (unpruned %.4f)"
              % (r.final_model.features, old.final_model.features, list(r.folds["n_selected"]),
                 list(old.folds["n_selected"]), lost, r.metrics["r2"], old.metrics["r2"]))
        self.assertEqual(lost, 0)
        for f in ("GLR_FSW_L0", "GLR_BSW_L0"):
            if f in old.final_model.features:
                self.assertIn(f, r.final_model.features)

    def test_without_auto_nothing_is_recorded(self):
        r = run_validation(self.df, self.feats, ValidationConfig(scheme="LOWO", selection=SelectionConfig("none")))
        self.assertEqual(list(r.folds["k_ranked"]), [0] * len(r.folds))
        self.assertEqual(r.final_model.prune_note, "")
        self.assertTrue(np.isnan(r.final_model.inner_before))

    def test_old_records_read_back_unpruned(self):
        fm = FinalModel.from_dict({"features": ["a"], "coef": [1.0], "coef_std": [1.0], "intercept": 0.0,
                                   "alpha": 1.0, "impute": [0.0], "x_mean": [0.0], "x_scale": [1.0]})
        self.assertEqual((fm.k_ranked, fm.pruned, fm.prune_note), (0, [], ""))
        self.assertTrue(np.isnan(fm.inner_before))
        self.assertFalse(ValidationConfig.from_dict({"selection": {"method": "auto"}}).selection.prune)
        self.assertTrue(SelectionConfig().prune)
        self.assertEqual(SelectionConfig().prune_floor, PRUNE_FLOOR)

    def test_unstable_feature_warning(self):
        folds = [types.SimpleNamespace(selected=s) for s in
                 (["A", "B"], ["A"], ["A", "C"], ["A", "B"], ["A"], ["A", "B"])]
        fm = types.SimpleNamespace(features=["A", "B", "C"])
        w = _unstable_warnings(folds, fm, ValidationConfig())
        self.assertEqual(len(w), 1)
        self.assertTrue(w[0].startswith("C is in the final model but was selected in 1 of 6 folds"))
        self.assertEqual(_unstable_warnings(folds, fm, ValidationConfig(selection=SelectionConfig("none"))), [])


if __name__ == "__main__":
    unittest.main()
