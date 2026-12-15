"""Every combination of the pool's features (decision D-14; contracts 2.3, 2.5; acceptance E15)."""
import multiprocessing
import os
import shutil
import tempfile
import time
import unittest
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from semlab.ml import (Cancelled, CombinationConfig, ExperimentStore, MlError, SelectionConfig, ValidationConfig,
                       count_combinations, evaluate_combinations, make_combination_batches, prepare_xy,
                       rank_combinations, run_combination_batch, run_validation)
from tests.ml.frames import (FEATURES, LEVEL_FEATURES, TRUE_FEATURES, group_a_frame, levels_frames,
                             scale_features, scale_frame)
from tests._timing import check_budget, timed

SLOW = os.environ.get("SEMLAB_SLOW") == "1"
POOL6 = FEATURES[:6]
NONE = SelectionConfig("none")


def _pool(workers=3):
    for k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[k] = "1"           # the BLAS thread rule: set before the spawned pool starts
    return ProcessPoolExecutor(max_workers=workers, mp_context=multiprocessing.get_context("spawn"))


def _check_rows(test, df, table, cfg, rows, level_name):
    worst = 0.0
    for i in rows:
        row = table.iloc[int(i)]
        r = run_validation(df, row["features"].split(";"), cfg)
        for k in ("r2", "rmse", "mae", "bias"):
            d = abs(r.metrics[k] - row[k])
            worst = max(worst, d)
            test.assertLess(d, 1e-8, (level_name, row["features"], k, r.metrics[k], row[k]))
        test.assertAlmostEqual(float(np.nanmedian(r.folds["alpha"])), row["alpha"], places=12)   # folds with an alpha
    return worst


class CountTest(unittest.TestCase):
    def test_counts(self):
        self.assertEqual(count_combinations(6, CombinationConfig(sizes=(1, 2, 3))), 41)
        self.assertEqual(count_combinations(12, CombinationConfig(sizes=(1, 2, 3, 4))), 793)
        self.assertEqual(count_combinations(40, CombinationConfig(sizes=(1, 2, 3))), 10700)
        self.assertEqual(count_combinations(6, CombinationConfig(sizes=(1, 2, 3), must_include=("a",))), 1 + 5 + 10)
        self.assertEqual(count_combinations(6, CombinationConfig(sizes=(2,), must_include=("a", "b", "c"))), 0)


class CombinationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.df = group_a_frame()            # 2 % missing values in four distractors
        cls.clean = group_a_frame(nan_share=0.0)

    def test_e15_six_features(self):
        for name, df in (("missing values", self.df), ("no missing value", self.clean)):
            for scheme in ("LODO", "LOWO", "LOFO"):
                cfg = ValidationConfig(scheme=scheme, selection=NONE)
                data = prepare_xy(df, POOL6, cfg)
                seen = []
                t = time.perf_counter()
                table = evaluate_combinations(data, cfg, CombinationConfig(sizes=(1, 2, 3)),
                                              progress=lambda f, m: seen.append(f))
                dt = time.perf_counter() - t
                self.assertEqual(len(table), 41)
                self.assertEqual(list(table.columns), ["features", "k", "r2", "rmse", "mae", "bias", "alpha", "rank"])
                self.assertEqual(list(table["rank"]), list(range(1, 42)))
                self.assertTrue((np.diff(table["rmse"].to_numpy()) >= 0).all())
                self.assertIn("optimistic", table.attrs["note"])
                self.assertEqual(seen[-1], 1.0)
                rows = list(np.random.RandomState(0).choice(41, 5, replace=False)) + [0]
                worst = _check_rows(self, df, table, cfg, rows, name)
                pairs = table[table["k"] == 2]
                self.assertEqual(pairs.iloc[0]["features"], ";".join(TRUE_FEATURES))
                print("\n[E15] %s, %s: 41 subsets in %.3f s, best %s (R2 %.4f), 6 rows checked against "
                      "run_validation: max |difference| %.2g" % (scheme, name, dt, table.iloc[0]["features"],
                                                                 table.iloc[0]["r2"], worst))

    def test_missing_values_drop_rows_per_subset(self):
        # a feature missing on a third of the rows: its one-feature subset keeps only its rows, as
        # prepare_xy does on that subset; pairs keep the rows where either is present
        df = self.df.copy()
        rng = np.random.RandomState(4)
        df.loc[rng.uniform(size=len(df)) < 0.3, "GLR_HGT_L0"] = np.nan
        df.loc[rng.uniform(size=len(df)) < 0.3, "GLR_TCD_L0"] = np.nan
        df.loc[:30, "GLR_FSW_L0"] = 10.0          # constant in the first die: still fine
        pool = ["GLR_FSW_L0", "GLR_HGT_L0", "GLR_TCD_L0", "GLR_SWA_L0"]
        cfg = ValidationConfig(scheme="LODO", selection=NONE, max_missing=0.5)
        data = prepare_xy(df, pool, cfg)
        table = evaluate_combinations(data, cfg, CombinationConfig(sizes=(1, 2, 3, 4)))
        _check_rows(self, df, table, cfg, range(len(table)), "dropped rows")

    def test_constant_column_in_a_fold(self):
        # a feature constant over every die but one: in the fold that holds that die out it is
        # constant over the training rows and run_validation drops it
        df = self.clean.copy()
        keys = df["LOTID"] + df["WAFERID"] + df["XINDEX"].astype(str) + df["YINDEX"].astype(str)
        first = keys == keys.iloc[0]
        df["STEP"] = np.where(first, 1.0 + np.arange(len(df)) % 3, 0.0)
        pool = ["GLR_FSW_L0", "STEP", "GLR_SWA_L0"]
        cfg = ValidationConfig(scheme="LODO", selection=NONE)
        data = prepare_xy(df, pool, cfg)
        table = evaluate_combinations(data, cfg, CombinationConfig(sizes=(1, 2, 3)))
        _check_rows(self, df, table, cfg, range(len(table)), "constant in a fold")

    def test_die_level_24_and_50_rows(self):
        _, d24 = levels_frames(n_dies=24, structures=20)
        s50 = scale_frame(12)
        from tests.ml.frames import die_frame_of
        d50 = die_frame_of(s50, scale_features(s50))
        for name, d, pool in (("24", d24, LEVEL_FEATURES[:6]), ("50", d50, scale_features(s50)[:6])):
            for scheme in ("LODO", "LOWO"):
                cfg = ValidationConfig(scheme=scheme, level="DIE", selection=NONE)
                data = prepare_xy(d, pool, cfg)
                t = time.perf_counter()
                table = evaluate_combinations(data, cfg, CombinationConfig(sizes=(1, 2, 3)))
                dt = time.perf_counter() - t
                _check_rows(self, d, table, cfg, list(np.random.RandomState(1).choice(41, 5, replace=False)) + [0],
                            "DIE " + name)
                print("\n[E15 DIE] %s dies %s: 41 subsets %.3f s, best %s R2 %.3f"
                      % (name, scheme, dt, table.iloc[0]["features"], table.iloc[0]["r2"]))

    def test_cap_must_include_cancel(self):
        cfg = ValidationConfig(scheme="LODO", selection=NONE)
        data = prepare_xy(self.df, POOL6, cfg)
        calls = []
        with self.assertRaises(MlError) as cm:
            evaluate_combinations(data, cfg, CombinationConfig(sizes=(1, 2, 3), max_combinations=40),
                                  progress=lambda f, m: calls.append(f))
        self.assertIn("41 subsets", str(cm.exception))
        self.assertEqual(calls, [])                                        # refused before any work
        with self.assertRaises(MlError):
            make_combination_batches(data, cfg, CombinationConfig(sizes=(1, 2, 3), max_combinations=40), 2)
        t = evaluate_combinations(data, cfg, CombinationConfig(sizes=(2, 3), must_include=("GLR_BSW_L0",)))
        self.assertEqual(len(t), 5 + 10)
        self.assertTrue(all("GLR_BSW_L0" in f.split(";") for f in t["features"]))
        with self.assertRaises(MlError):
            evaluate_combinations(data, cfg, CombinationConfig(sizes=(1,), must_include=("NOPE",)))
        with self.assertRaises(Cancelled):
            evaluate_combinations(data, cfg, CombinationConfig(), cancel=lambda: True)

    def test_batches_over_a_pool_equal_the_thread(self):
        cfg = ValidationConfig(scheme="LODO", selection=NONE)
        data = prepare_xy(self.df, POOL6, cfg)
        ref = evaluate_combinations(data, cfg, CombinationConfig(sizes=(1, 2, 3)))
        batches = make_combination_batches(data, cfg, CombinationConfig(sizes=(1, 2, 3)), 3)
        self.assertEqual(len(batches), 3)
        with _pool() as pool:
            parts = list(pool.map(run_combination_batch, batches))
        got = rank_combinations(parts)
        pd.testing.assert_frame_equal(got, ref, check_exact=False, rtol=1e-12)
        self.assertEqual(got.attrs["note"], ref.attrs["note"])

    def test_store(self):
        tmp = tempfile.mkdtemp(prefix="semlab_combo_")
        try:
            s = ExperimentStore(os.path.join(tmp, "ws.sqlite"), tmp)
            cfg = ValidationConfig(scheme="LOWO", selection=NONE)
            data = prepare_xy(self.df, POOL6, cfg)
            combos = CombinationConfig(sizes=(1, 2, 3))
            table = evaluate_combinations(data, cfg, combos)
            i = s.save_combinations("all of 6", table, {"features_in": POOL6}, cfg, combos)
            self.assertTrue(os.path.isfile(os.path.join(tmp, "combinations", "%d.csv" % i)))
            runs = s.combination_runs()
            self.assertEqual(list(runs.columns), ["id", "name", "created_at", "scheme", "level", "n_combinations",
                                                  "sizes", "best_rmse"])
            self.assertEqual((runs.iloc[0]["scheme"], runs.iloc[0]["level"], runs.iloc[0]["n_combinations"],
                              runs.iloc[0]["sizes"]), ("LOWO", "STR", 41, "1,2,3"))
            self.assertAlmostEqual(runs.iloc[0]["best_rmse"], table["rmse"].min(), places=12)
            back = s.load_combinations(i)
            pd.testing.assert_frame_equal(back, table, check_exact=False, rtol=1e-12)
            self.assertIn("optimistic", back.attrs["note"])
            self.assertEqual(len(s.list()), 0)                  # never among the experiments
            s.delete_combinations(i)
            self.assertEqual(len(s.combination_runs()), 0)
            self.assertFalse(os.path.exists(os.path.join(tmp, "combinations", "%d.csv" % i)))
            for call in (lambda: s.load_combinations(i), lambda: s.delete_combinations(i)):
                with self.assertRaises(MlError):
                    call()
            s.close()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_480_rows_twelve_features_sizes_1_to_4(self):
        # E15 on the size of `real` (480 rows): 793 subsets
        df = scale_frame(12, dies_per_wafer=12, structures=20)
        cfg = ValidationConfig(scheme="LODO", selection=NONE)
        data = prepare_xy(df, scale_features(df), cfg)
        table, dt, baselines = timed(evaluate_combinations, data, cfg, CombinationConfig(sizes=(1, 2, 3, 4)))
        print("\n[E15 budget] 480 rows x 12 features, sizes 1-4, LODO (24 folds): %d subsets in %.2f s"
              % (len(table), dt))
        self.assertEqual(len(table), 793)
        _check_rows(self, df, table, cfg, [0, 400, 792], "480 rows")
        check_budget(self, dt, 10.0, "[E15 budget] 793 subsets of 480 rows x 12", baselines)   # last: a skip hides nothing


@unittest.skipUnless(SLOW, "30,000-row combination timings run with SEMLAB_SLOW=1")
class CombinationScaleTest(unittest.TestCase):
    """The contract's budgets at 30,000 rows (LODO, 50 folds of 29,400 training rows): measured and
    printed, one process and over a pool. See the handoff: exact RidgeCV alphas per subset and fold
    need one pass over the training rows per alpha, and the budgets are not met."""

    def _run(self, n_features, sizes, workers):
        df = scale_frame(n_features)
        cfg = ValidationConfig(scheme="LODO", selection=NONE)
        data = prepare_xy(df, scale_features(df), cfg)
        combos = CombinationConfig(sizes=sizes)
        t = time.perf_counter()
        if workers:
            with _pool(workers) as pool:
                table = rank_combinations(list(pool.map(run_combination_batch,
                                                        make_combination_batches(data, cfg, combos, 4 * workers))))
        else:
            table = evaluate_combinations(data, cfg, combos)
        return table, time.perf_counter() - t

    def test_twelve_features_sizes_1_to_4(self):
        for workers in (0, 8):
            table, dt = self._run(12, (1, 2, 3, 4), workers)
            print("\n[combos 30k] 12 features, sizes 1-4 (%d subsets), LODO, %s: %.1f s (contract: under 10 s)"
                  % (len(table), "one process" if not workers else "%d workers" % workers, dt))
            self.assertEqual(len(table), 793)

    def test_forty_features_sizes_1_to_3(self):
        table, dt = self._run(40, (1, 2, 3), 8)
        print("\n[combos 30k] 40 features, sizes 1-3 (%d subsets), LODO, 8 workers: %.1f s (contract: under 60 s)"
              % (len(table), dt))
        self.assertEqual(len(table), 10700)


if __name__ == "__main__":
    unittest.main()
