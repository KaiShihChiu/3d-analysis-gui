"""The permutation test (decision D-14; contracts 2.3; acceptance E17)."""
import multiprocessing
import os
import shutil
import tempfile
import time
import unittest
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from semlab.ml import (Cancelled, ExperimentStore, MlError, PermutationResult, SelectionConfig, ValidationConfig,
                       make_permutation_batches, observed_r2, permutation_result, permutation_test, prepare_xy,
                       run_permutation_batch, run_validation)
from tests._timing import check_budget, timed
from tests.ml.frames import LEVEL_FEATURES, levels_frames, scale_features, scale_frame


def _pool(workers):
    for k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[k] = "1"           # the BLAS thread rule: set before the spawned pool starts
    return ProcessPoolExecutor(max_workers=workers, mp_context=multiprocessing.get_context("spawn"))


class PermutationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s, cls.d = levels_frames(n_dies=24, structures=20)
        cls.cfg = ValidationConfig(scheme="LODO", level="DIE", selection=SelectionConfig("auto"))

    def test_e17_true_and_permuted_target(self):
        data = prepare_xy(self.d, LEVEL_FEATURES, self.cfg)
        seen = []
        t = time.perf_counter()
        res = permutation_test(data, self.cfg, n=200, seed=0, progress=lambda f, m: seen.append(f))
        dt = time.perf_counter() - t
        self.assertIsInstance(res, PermutationResult)
        self.assertEqual((res.n, res.null_r2.shape), (200, (200,)))
        ref = run_validation(self.d, LEVEL_FEATURES, self.cfg)
        self.assertAlmostEqual(res.observed_r2, ref.metrics["r2"], places=12)
        self.assertEqual(res.p_value, (1.0 + np.sum(res.null_r2 >= res.observed_r2)) / 201.0)
        self.assertLessEqual(res.p_value, 0.01)
        self.assertEqual(seen[-1], 1.0)
        print("\n[E17] DIE 24 dies, auto LODO, true target: observed R2 %.3f, null R2 max %.3f, p %.4f "
              "(200 shuffles, %.1f s)" % (res.observed_r2, res.null_r2.max(), res.p_value, dt))
        shuffled = self.d.copy()
        shuffled["TEM"] = np.random.RandomState(11).permutation(shuffled["TEM"].to_numpy())
        data2 = prepare_xy(shuffled, LEVEL_FEATURES, self.cfg)
        res2 = permutation_test(data2, self.cfg, n=200, seed=0)
        print("[E17] target already permuted (seed 11): observed R2 %.3f, p %.4f" % (res2.observed_r2, res2.p_value))
        self.assertGreater(res2.p_value, 0.05)

    def test_str_level_true_data(self):
        cfg = ValidationConfig(scheme="LOWO", level="STR", selection=SelectionConfig("auto"))
        data = prepare_xy(self.s, LEVEL_FEATURES, cfg)
        res = permutation_test(data, cfg, n=20, seed=0)
        self.assertEqual(res.p_value, 1.0 / 21.0)
        self.assertGreater(res.observed_r2, 0.8)
        self.assertLess(float(np.max(res.null_r2)), 0.2)

    def test_cancel_stops_and_stores_nothing(self):
        tmp = tempfile.mkdtemp(prefix="semlab_perm_")
        try:
            data = prepare_xy(self.d, LEVEL_FEATURES, self.cfg)
            s = ExperimentStore(os.path.join(tmp, "ws.sqlite"), tmp)
            exp = s.save("die", run_validation(self.d, LEVEL_FEATURES, self.cfg), {})
            calls = [0]

            def cancel():
                calls[0] += 1
                return calls[0] > 4
            with self.assertRaises(Cancelled):
                permutation_test(data, self.cfg, n=200, cancel=cancel)
            self.assertEqual(calls[0], 5)                     # stopped at the fourth shuffle
            self.assertIsNone(s.permutation(exp))
            res = permutation_test(data, self.cfg, n=10, seed=3)
            s.save_permutation(exp, res)
            back = s.permutation(exp)
            self.assertAlmostEqual(back.observed_r2, res.observed_r2, places=12)
            np.testing.assert_allclose(back.null_r2, res.null_r2, rtol=1e-12)
            self.assertEqual((back.n, back.p_value), (res.n, res.p_value))
            s.delete(exp)
            self.assertFalse(os.path.isdir(os.path.join(tmp, "experiments", str(exp))))
            s.close()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_batches_equal_the_thread_and_bad_n(self):
        data = prepare_xy(self.d, LEVEL_FEATURES, self.cfg)
        ref = permutation_test(data, self.cfg, n=12, seed=5)
        batches = make_permutation_batches(data, self.cfg, n=12, seed=5, n_batches=3)
        with _pool(3) as pool:
            parts = list(pool.map(run_permutation_batch, batches))
        got = permutation_result(observed_r2(data, self.cfg), np.concatenate(parts))
        np.testing.assert_allclose(got.null_r2, ref.null_r2, rtol=0, atol=1e-12)
        self.assertEqual(got.p_value, ref.p_value)
        with self.assertRaises(MlError):
            permutation_test(data, self.cfg, n=0)

    def test_budget_1500_rows_200_permutations_over_the_pool(self):
        df = scale_frame(12, structures=30)
        cfg = ValidationConfig(scheme="LODO", selection=SelectionConfig("auto"))
        data = prepare_xy(df, scale_features(df), cfg)
        workers = 4

        def run():
            with _pool(workers) as pool:
                parts = list(pool.map(run_permutation_batch,
                                      make_permutation_batches(data, cfg, 200, 0, 4 * workers)))
            return permutation_result(observed_r2(data, cfg), np.concatenate(parts))
        res, dt, baselines = timed(run)
        print("\n[E17 budget] 1,500 rows x 12 features, auto LODO, 200 permutations over %d workers: %.1f s "
              "(contract 60 s, asserted 30 s), p %.4f" % (workers, dt, res.p_value))
        self.assertEqual(res.n, 200)
        check_budget(self, dt, 30.0, "[E17 budget] 200 permutations over %d workers" % workers, baselines)


if __name__ == "__main__":
    unittest.main()
