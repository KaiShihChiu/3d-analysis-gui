import unittest

import numpy as np

from semlab.ml import DEFAULT_ALPHAS, MlError, SelectionConfig, select_features
from semlab.ml.select import (_GroupLoo, _RowLoo, _chol_solve_batched, _prune, _rank, _ridgecv_loo_mse,
                              loo_mse_fast)


def _data(n=80, seed=0):
    rng = np.random.RandomState(seed)
    X = rng.normal(size=(n, 8))
    X[:, 5] = 0.995 * X[:, 0] + np.sqrt(1 - 0.995 ** 2) * rng.normal(size=n)   # near duplicate of 0
    y = 3.0 * X[:, 0] - 2.0 * X[:, 2] + rng.normal(0, 0.3, size=n)
    X = (X - X.mean(axis=0)) / X.std(axis=0)
    return X, y


class LooTest(unittest.TestCase):
    def test_fast_loo_equals_ridgecv_best_score(self):
        rng = np.random.RandomState(2)
        for n, p in ((40, 3), (25, 10), (12, 30), (5, 1)):
            X = rng.normal(size=(n, p))
            y = X[:, 0] + rng.normal(size=n)
            a = loo_mse_fast(X, y, DEFAULT_ALPHAS)
            b = _ridgecv_loo_mse(X, y, DEFAULT_ALPHAS)
            self.assertAlmostEqual(a, b, delta=1e-8 * max(1.0, abs(b)), msg="n=%d p=%d" % (n, p))


class ScorerTest(unittest.TestCase):
    def test_row_scorer_equals_ridgecv(self):
        rng = np.random.RandomState(5)
        for n, p in ((300, 12), (40, 6), (15, 20)):
            X = rng.normal(size=(n, p))
            X[:, 1] = 0.98 * X[:, 0] + 0.2 * X[:, 1]
            y = X[:, 0] - X[:, 2] + rng.normal(size=n)
            sc = _RowLoo(X, y, DEFAULT_ALPHAS)
            for cols in ([0], [0, 2], list(range(p)), [3, 1]):
                b = _ridgecv_loo_mse(X[:, cols], y, DEFAULT_ALPHAS)
                self.assertAlmostEqual(sc.score(cols), b, delta=1e-8 * max(1.0, b), msg="%d %d %r" % (n, p, cols))

    def test_group_scorer_equals_brute_force(self):
        from sklearn.linear_model import Ridge
        rng = np.random.RandomState(6)
        n_groups, per = 12, 9
        n = n_groups * per
        groups = np.repeat(np.arange(n_groups), per)
        rng.shuffle(groups)
        X = rng.normal(size=(n, 5))
        X[:, 4] = rng.normal(size=n_groups)[groups]          # constant within a group
        y = 2 * X[:, 0] + rng.normal(size=n_groups)[groups] + rng.normal(size=n)
        alphas = (0.01, 1.0, 30.0)
        sc = _GroupLoo(X, y, groups, alphas)
        for cols in ([], [0], [0, 4], [1, 2, 3, 4]):
            best = np.inf
            for a in alphas:
                sse = 0.0
                for g in range(n_groups):
                    te = groups == g
                    if cols:
                        m = Ridge(alpha=a).fit(X[~te][:, cols], y[~te])
                        pred = m.predict(X[te][:, cols])
                    else:
                        pred = np.full(te.sum(), y[~te].mean())
                    sse += float(np.sum((y[te] - pred) ** 2))
                best = min(best, sse / n)
            self.assertAlmostEqual(sc.score(cols), best, delta=1e-9 * max(1.0, best), msg=repr(cols))

    def test_kernel_forward_equals_row_score(self):
        rng = np.random.RandomState(9)
        for n, p in ((49, 40), (24, 8), (300, 12)):
            X = rng.normal(size=(n, p))
            X[:, 1] = 0.9 * X[:, 0] + 0.3 * X[:, 1]
            y = X[:, 0] - 0.5 * X[:, 3] + rng.normal(size=n)
            sc = _RowLoo(X, y, DEFAULT_ALPHAS)
            kf = sc.start_forward()
            chosen = []
            for step in (0, 3, 1, 5):
                cands = [c for c in range(p) if c not in chosen]
                got = kf.scores(cands)
                want = np.array([sc.score(chosen + [c]) for c in cands])
                np.testing.assert_allclose(got, want, rtol=1e-8, err_msg="n=%d step %d" % (n, step))
                chosen.append(step)
                kf.add(step)
            b = _ridgecv_loo_mse(X[:, chosen], y, DEFAULT_ALPHAS)
            self.assertAlmostEqual(kf.scores([7])[0], _ridgecv_loo_mse(X[:, chosen + [7]], y, DEFAULT_ALPHAS),
                                   delta=1e-8 * max(1.0, b))
        self.assertIsNone(_RowLoo(rng.normal(size=(2000, 3)), rng.normal(size=2000), DEFAULT_ALPHAS).start_forward())

    def test_batched_cholesky(self):
        rng = np.random.RandomState(7)
        A = rng.normal(size=(3, 4, 6, 6))
        M = np.einsum("...ij,...kj->...ik", A, A) + 0.1 * np.eye(6)
        b = rng.normal(size=(3, 4, 6))
        np.testing.assert_allclose(_chol_solve_batched(M, b), np.linalg.solve(M, b[..., None])[..., 0],
                                   rtol=1e-9, atol=1e-10)
        bad = np.zeros((1, 2, 2))
        self.assertTrue(np.isnan(_chol_solve_batched(bad, np.ones((1, 2)))).all())

    def test_group_score_refuses_die_level_noise(self):
        # 40 dies of 30 rows; y = x0 + a die offset no feature explains; six die-level noise features.
        rng = np.random.RandomState(8)
        n_dies, per = 40, 30
        die = np.repeat(np.arange(n_dies), per)
        X = np.column_stack([rng.normal(size=n_dies * per)] + [rng.normal(size=n_dies)[die] for _ in range(6)])
        y = X[:, 0] + rng.normal(0, 1.0, size=n_dies)[die] + rng.normal(0, 0.3, size=n_dies * per)
        X = (X - X.mean(axis=0)) / X.std(axis=0)
        cfg = SelectionConfig("forward")
        rows = select_features(X, y, cfg, DEFAULT_ALPHAS)
        dies = select_features(X, y, cfg, DEFAULT_ALPHAS, groups=die)
        print("\n[die-level noise] selected with row score %s, with die score %s" % (rows, dies))
        self.assertEqual(dies[0], 0)
        self.assertGreater(len(rows), len(dies))
        with self.assertRaises(MlError):
            select_features(X, y, cfg, DEFAULT_ALPHAS, groups=die[:-1])


class SelectTest(unittest.TestCase):
    def test_rank_and_prune(self):
        X, y = _data()
        order = _rank(X, y)
        self.assertEqual(set(order[:3]), {0, 2, 5})    # 5 is a near copy of 0, so ranks with it
        pruned = _prune(X, order, 0.98)
        self.assertEqual(len(pruned), 7)
        self.assertFalse(0 in pruned and 5 in pruned)
        self.assertEqual(_prune(X, order, 1.0), order)

    def test_none(self):
        X, y = _data()
        self.assertEqual(select_features(X, y, SelectionConfig("none"), DEFAULT_ALPHAS), list(range(8)))
        top = select_features(X, y, SelectionConfig("none", max_features=3), DEFAULT_ALPHAS)
        self.assertEqual(set(top), {0, 2, 5})          # 'none' ranks but does not prune

    def test_auto_finds_true_columns(self):
        X, y = _data()
        sel = select_features(X, y, SelectionConfig("auto"), DEFAULT_ALPHAS)
        self.assertEqual(sel[:2], [0, 2])
        self.assertNotIn(5, sel)
        self.assertLessEqual(len(sel), 3)
        capped = select_features(X, y, SelectionConfig("auto", max_features=1), DEFAULT_ALPHAS)
        self.assertEqual(capped, [0])

    def test_forward_finds_true_columns(self):
        X, y = _data()
        sel = select_features(X, y, SelectionConfig("forward"), DEFAULT_ALPHAS)
        self.assertEqual(sel[:2], [0, 2])
        self.assertNotIn(5, sel)
        self.assertEqual(select_features(X, y, SelectionConfig("forward", max_features=1), DEFAULT_ALPHAS), [0])

    def test_never_empty_and_errors(self):
        rng = np.random.RandomState(1)
        X = rng.normal(size=(30, 4))
        y = rng.normal(size=30)
        for m in ("none", "auto", "forward"):
            self.assertGreaterEqual(len(select_features(X, y, SelectionConfig(m), DEFAULT_ALPHAS)), 1)
        self.assertEqual(len(select_features(X[:2], y[:2], SelectionConfig("auto"), DEFAULT_ALPHAS)), 1)
        with self.assertRaises(MlError):
            select_features(X, y, SelectionConfig("magic"), DEFAULT_ALPHAS)
        with self.assertRaises(MlError):
            select_features(X[:, :0], y, SelectionConfig("auto"), DEFAULT_ALPHAS)


if __name__ == "__main__":
    unittest.main()
