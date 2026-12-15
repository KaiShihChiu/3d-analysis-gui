"""A fixed number of features and the method 'best' (decision D-14; contracts 2.3; acceptance E13)."""
import itertools
import time
import unittest

import numpy as np

from semlab.ml import SelectionConfig, ValidationConfig, die_keys, run_validation, select_features
from semlab.ml.select import BEST_MAX_SUBSETS, _prune, _rank, _scorer
from semlab.ml.validate import DEFAULT_ALPHAS
from tests.ml.frames import (FEATURES, LEVEL_FEATURES, TRUE_FEATURES, die_frame_of, group_a_frame,
                             levels_frames, scale_features, scale_frame, wide_frame)

POOL9 = FEATURES[:9]     # the two true features and seven distractors (two of them 0.99 correlated)


def _true_share(r):
    hits = [all(t in s.split(";") for t in TRUE_FEATURES) for s in r.folds["selected"]]
    return float(np.mean(hits))


class FixedKTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.df = group_a_frame()

    def test_e13_exactly_three_under_auto_forward_best(self):
        for method in ("auto", "forward", "best"):
            for scheme in ("LODO", "LOWO"):
                cfg = ValidationConfig(scheme=scheme, selection=SelectionConfig(method, n_features=3))
                r = run_validation(self.df, POOL9, cfg)
                share = _true_share(r)
                print("\n[E13] %s %s n_features=3: R2 %.4f, true pair among the 3 in %.0f %% of %d folds, final %s"
                      % (method, scheme, r.metrics["r2"], 100 * share, len(r.folds), r.final_model.features))
                self.assertTrue((r.folds["n_selected"] == 3).all(), r.folds["n_selected"].tolist())
                self.assertEqual(len(r.final_model.features), 3)
                for s in r.folds["selected"]:
                    self.assertTrue(set(s.split(";")) <= set(POOL9))
                self.assertGreater(share, 0.9)
                self.assertFalse(any("Asked for" in w for w in r.warnings), r.warnings)

    def test_pool_smaller_than_k_keeps_fewer_and_says_so(self):
        for method in ("auto", "forward", "best"):
            cfg = ValidationConfig(scheme="LODO", selection=SelectionConfig(method, n_features=3))
            r = run_validation(self.df, TRUE_FEATURES, cfg)
            self.assertTrue((r.folds["n_selected"] == 2).all())
            self.assertEqual(len(r.final_model.features), 2)
            msg = [w for w in r.warnings if "Asked for 3 features" in w]
            self.assertTrue(msg, r.warnings)
            print("\n[E13] pool of 2, %s: %s" % (method, msg))
        # pruning counts: the 0.99 pair leaves one, so a pool of the pair asks 2 and keeps 1
        pair = ["GLR_TCD_L0", "GLR_BCD_L0"]
        r = run_validation(self.df, pair, ValidationConfig(selection=SelectionConfig("auto", n_features=2)))
        self.assertTrue((r.folds["n_selected"] == 1).all())
        self.assertTrue(any("pool holds 1 after pruning" in w for w in r.warnings), r.warnings)

    def test_config_round_trip(self):
        cfg = ValidationConfig(selection=SelectionConfig("best", n_features=4, max_features=6))
        self.assertEqual(ValidationConfig.from_dict(cfg.to_dict()), cfg)
        self.assertIsNone(ValidationConfig.from_dict({"selection": {"method": "auto"}}).selection.n_features)

    def test_forward_does_not_stop_early_with_k(self):
        df = wide_frame()
        feats = [c for c in df.columns if c.startswith("F")]
        X = df[feats].to_numpy()
        X = (X - X.mean(0)) / X.std(0)
        y = df["TEM"].to_numpy()
        free = select_features(X, y, SelectionConfig("forward"), DEFAULT_ALPHAS)
        fixed = select_features(X, y, SelectionConfig("forward", n_features=10), DEFAULT_ALPHAS)
        self.assertLess(len(free), 10)
        self.assertEqual(len(fixed), 10)
        self.assertEqual(fixed[:len(free)], free)
        auto = select_features(X, y, SelectionConfig("auto", n_features=5), DEFAULT_ALPHAS)
        self.assertEqual(auto, _prune(X, _rank(X, y), 0.98)[:5])


def _brute_best(X, y, sizes, groups=None, corr_prune=0.98):
    pool = _prune(X, _rank(X, y), corr_prune)
    scorer = _scorer(X, y, DEFAULT_ALPHAS, groups)
    best, best_err = None, None
    for s in sizes:
        for c in itertools.combinations(range(len(pool)), s):
            cols = [pool[i] for i in c]
            e = scorer.score(cols)
            if best_err is None or e < best_err:
                best, best_err = cols, e
    return best, best_err


class BestTest(unittest.TestCase):
    def test_best_equals_brute_force(self):
        rng = np.random.RandomState(5)
        for trial in range(6):
            n, m = (40, 7) if trial % 2 else (300, 8)
            X = rng.normal(size=(n, m))
            X[:, 3] = X[:, 0] + 0.3 * rng.normal(size=n)
            y = X[:, 0] - 0.7 * X[:, 2] + 0.4 * X[:, 5] + rng.normal(size=n)
            groups = None if trial < 2 else np.arange(n) % (8 if n == 40 else 30)
            for k in (None, 2, 3):
                got = select_features(X, y, SelectionConfig("best", n_features=k), DEFAULT_ALPHAS, groups)
                want, _ = _brute_best(X, y, [k] if k else [1, 2, 3, 4], groups)
                self.assertEqual(got, want, (trial, k))
                if k:
                    self.assertEqual(len(got), k)
        # max_features caps the sizes tried without n_features
        got = select_features(X, y, SelectionConfig("best", max_features=2), DEFAULT_ALPHAS)
        self.assertEqual(got, _brute_best(X, y, [1, 2])[0])

    def test_best_over_the_cap_is_forward_with_a_note(self):
        df = wide_frame(n_features=40)
        feats = [c for c in df.columns if c.startswith("F")]
        X = df[feats].to_numpy()
        X = (X - X.mean(0)) / X.std(0)
        y = df["TEM"].to_numpy()
        notes = []
        got = select_features(X, y, SelectionConfig("best"), DEFAULT_ALPHAS, notes=notes)   # 1..4 of 40
        self.assertEqual(got, select_features(X, y, SelectionConfig("forward", max_features=4), DEFAULT_ALPHAS))
        self.assertEqual(len(notes), 1)
        self.assertIn("forward selection was used instead", notes[0])
        self.assertIn(str(BEST_MAX_SUBSETS), notes[0])
        notes = []
        got = select_features(X, y, SelectionConfig("best", n_features=4), DEFAULT_ALPHAS, notes=notes)  # 91,390
        self.assertEqual(len(got), 4)
        self.assertTrue(notes)
        r = run_validation(df, feats, ValidationConfig(scheme="LOWO", selection=SelectionConfig("best", n_features=3)))
        self.assertTrue(any("forward selection was used instead" in w and "of 4 folds" in w for w in r.warnings),
                        r.warnings)


class DieLevelKTest(unittest.TestCase):
    def test_die_level_24_and_50_rows(self):
        s24, d24 = levels_frames(n_dies=24, structures=20)
        s50 = scale_frame(40)
        feats50 = scale_features(s50)
        d50 = die_frame_of(s50, feats50)
        for name, d, feats in (("24", d24, LEVEL_FEATURES), ("50", d50, feats50)):
            for method in ("auto", "forward", "best"):
                t = time.perf_counter()
                for scheme in ("LODO", "LOWO"):
                    cfg = ValidationConfig(scheme=scheme, level="DIE", selection=SelectionConfig(method, n_features=2))
                    r = run_validation(d, feats, cfg)
                    self.assertTrue((r.folds["n_selected"] == 2).all())
                    self.assertEqual(len(r.final_model.features), 2)
                    self.assertEqual(len(r.fold_features), r.n_groups * r.n_features_in)
                print("\n[E13 DIE] %s dies, %s n_features=2: %.3f s (LODO, LOWO), final %s, R2 %.3f"
                      % (name, method, time.perf_counter() - t, r.final_model.features, r.metrics["r2"]))
        self.assertEqual(len(set(die_keys(d50))), 50)


if __name__ == "__main__":
    unittest.main()
