"""semlab.ml at the owner's scale (contracts 2.2 Scale, decision D-8): 600 structures by 50 dies =
30,000 rows, one SITE per die (D-7: LOFO and LODO then form the same groups).

The runs within the 30 s and 90 s budgets are in the default suite. `forward` on 30,000 by 40 (budget
5 minutes) runs only with SEMLAB_SLOW=1.
"""
import multiprocessing
import os
import pickle
import random
import time
import tracemalloc
import unittest
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from semlab.ml import (SCHEMES, SelectionConfig, ValidationConfig, combine, fit_final_model, make_fold_batches,
                       prepare_xy, run_fold_batch, run_validation)
from tests._timing import timed
from tests.ml._budgets import check_budget, check_budgets, quiet_baseline
from tests.ml.frames import TRUE_FEATURES, scale_features, scale_frame

SLOW = os.environ.get("SEMLAB_SLOW", "") == "1"


def _three(df, feats, method, check=None):
    """Run the three schemes, print one line each, return (seconds, {scheme: result})."""
    out = {}
    t0 = time.perf_counter()
    for scheme in SCHEMES:
        t = time.perf_counter()
        r = run_validation(df, feats, ValidationConfig(scheme=scheme, selection=SelectionConfig(method)))
        freq = r.selection.set_index("feature")["frequency"]
        print("  %s: %d folds, R2 %.4f, %.2f s, FSW %.2f, BSW %.2f, final %s"
              % (scheme, r.n_groups, r.metrics["r2"], time.perf_counter() - t, freq["GLR_FSW_L0"],
                 freq["GLR_BSW_L0"], r.final_model.features))
        out[scheme] = r
    return time.perf_counter() - t0, out


class ScaleFrameTest(unittest.TestCase):
    def test_frame_shape(self):
        df = scale_frame(40)
        self.assertEqual(len(df), 30000)
        die = df["LOTID"] + "|" + df["WAFERID"] + "|" + df["XINDEX"].astype(str) + "|" + df["YINDEX"].astype(str)
        self.assertEqual(die.nunique(), 50)
        self.assertEqual(df["WAFERID"].nunique(), 2)
        self.assertTrue((df.groupby(die)["SITE"].nunique() == 1).all())          # one SITE per die
        self.assertTrue((df.groupby(die).size() == 600).all())
        feats = scale_features(df)
        self.assertEqual(len(feats), 40)
        extra = [f for f in feats if f.startswith("DIE_IMG_")]
        self.assertEqual(len(extra), 28)
        self.assertTrue((df.groupby(die)[extra].nunique() == 1).all().all())    # constant within a die
        self.assertEqual(len(scale_features(scale_frame(12))), 12)


class ScaleTimingTest(unittest.TestCase):
    def _check_recovery(self, res):
        for scheme in ("LODO", "LOWO"):
            r = res[scheme]
            freq = r.selection.set_index("feature")["frequency"]
            self.assertGreater(r.metrics["r2"], 0.8, scheme)
            for f in TRUE_FEATURES:
                self.assertGreater(freq[f], 0.9, "%s %s" % (scheme, f))

    def test_auto_30000_by_12_under_30_s(self):
        df = scale_frame(12)
        print("\n[scale] auto, 30,000 x 12, three schemes:")
        (dt, res), _, baselines = timed(_three, df, scale_features(df), "auto")
        print("[scale] auto, 30,000 x 12: %.2f s (budget 30 s)" % dt)
        self._check_recovery(res)
        check_budget(self, dt, 30.0, "[scale] auto, 30,000 x 12, three schemes", baselines)

    def test_auto_30000_by_40_under_90_s_with_memory_and_batch_size(self):
        df = scale_frame(40)
        feats = scale_features(df)
        print("\n[scale] auto, 30,000 x 40, three schemes:")
        baselines = [quiet_baseline()]
        tracemalloc.start()
        try:
            dt, res = _three(df, feats, "auto")
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        baselines.append(quiet_baseline())
        print("[scale] auto, 30,000 x 40: %.2f s (budget 90 s), peak traced memory %.0f MB"
              % (dt, peak / 1e6))
        self._check_recovery(res)
        cfg = ValidationConfig(scheme="LODO")
        data = prepare_xy(df, feats, cfg)
        batches = make_fold_batches(data, cfg, 4)
        sizes = [len(pickle.dumps(b, protocol=4)) for b in batches]
        x_bytes = data.X.nbytes
        print("[scale] one LODO fold batch of %d folds pickles to %.1f MB (X itself %.1f MB); 4 batches %.1f MB"
              % (len(batches[0].folds), sizes[0] / 1e6, x_bytes / 1e6, sum(sizes) / 1e6))
        self.assertLess(sizes[0], 1.3 * x_bytes)       # X carried once per batch, not once per fold
        self.assertLess(peak, 600e6)
        check_budget(self, dt, 90.0, "[scale] auto, 30,000 x 40, three schemes", baselines)   # last

    def test_budgets_hold_with_other_given(self):
        from tests.ml.frames import die_frame_of
        budgets = []
        baselines = [quiet_baseline()]          # one pair for the test, around the four timed runs
        for nf, budget in ((12, 30.0), (40, 90.0)):
            df = scale_frame(nf)
            feats = scale_features(df)
            die = die_frame_of(df, feats)
            times = {}
            for label, other in (("without other", None), ("with other", die)):
                t0 = time.perf_counter()
                for scheme in SCHEMES:
                    r = run_validation(df, feats, ValidationConfig(scheme=scheme), other=other)
                    if other is not None:
                        self.assertEqual(r.cross.how, "aggregate")
                        self.assertGreater(r.cross.metrics["r2"], 0.8)
                times[label] = time.perf_counter() - t0
            print("\n[scale levels] auto, 30,000 x %d, three schemes: %.2f s without other, %.2f s with other "
                  "(%+.1f %%; budget %.0f s, kept under half of it)"
                  % (nf, times["without other"], times["with other"],
                     100.0 * (times["with other"] / times["without other"] - 1.0), budget))
            for label in ("with other", "without other"):
                budgets.append((times[label], budget / 2.0,
                                "[scale levels] auto, 30,000 x %d, three schemes, %s" % (nf, label)))
        baselines.append(quiet_baseline())
        check_budgets(self, budgets, baselines)

    @unittest.skipUnless(SLOW, "set SEMLAB_SLOW=1 for forward on 30,000 x 40 (budget 5 minutes)")
    def test_forward_30000_by_40_under_5_minutes(self):
        df = scale_frame(40)
        print("\n[scale] forward, 30,000 x 40, three schemes:")
        (dt, res), _, baselines = timed(_three, df, scale_features(df), "forward")
        print("[scale] forward, 30,000 x 40: %.2f s (budget 300 s)" % dt)
        self._check_recovery(res)
        check_budget(self, dt, 300.0, "[scale] forward, 30,000 x 40, three schemes", baselines)


class ScaleCorrectnessTest(unittest.TestCase):
    def test_leakage_permuted_target_30000(self):
        df = scale_frame(40, seed=11)
        df["TEM"] = np.random.RandomState(4321).permutation(df["TEM"].to_numpy())
        feats = scale_features(df)
        for scheme in SCHEMES:
            r = run_validation(df, feats, ValidationConfig(scheme=scheme))
            print("\n[scale leakage] %s permuted target, 30,000 x 40, auto: R2 = %.4f over %d groups, final %s"
                  % (scheme, r.metrics["r2"], r.n_groups, r.final_model.features))
            self.assertLess(r.metrics["r2"], 0.2)

    def test_batched_process_pool_equals_reference_30000(self):
        df = scale_frame(40, seed=5)
        feats = scale_features(df)
        cfg = ValidationConfig(scheme="LODO")
        ref = run_validation(df, feats, cfg)
        data = prepare_xy(df, feats, cfg)
        batches = make_fold_batches(data, cfg, 3)
        for k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
            os.environ[k] = "1"           # the BLAS thread rule (contracts 2.3): before the pool starts
        ctx = multiprocessing.get_context("spawn")
        t0 = time.perf_counter()
        with ProcessPoolExecutor(max_workers=3, mp_context=ctx) as pool:
            futures = [pool.submit(run_fold_batch, b) for b in batches]
            final_f = pool.submit(fit_final_model, data, cfg)
            folds = [fr for f in futures for fr in f.result()]
            final = final_f.result()
        random.Random(1).shuffle(folds)
        res = combine(data, cfg, folds, final)
        diff = float(np.max(np.abs(res.predictions["y_pred"].to_numpy() - ref.predictions["y_pred"].to_numpy())))
        print("\n[scale batched] LODO 30,000 x 40 through a spawned pool of 3 (%.1f s): max |difference| = %.3g"
              % (time.perf_counter() - t0, diff))
        self.assertLess(diff, 1e-9)
        for k, v in ref.metrics.items():
            self.assertAlmostEqual(v, res.metrics[k], delta=1e-9)


class DieLevelFeatureTest(unittest.TestCase):
    """The 28 features constant within a die (contracts 2.2 Scale, brief W2b item 5)."""

    def test_die_level_noise_with_unexplained_die_offset(self):
        import semlab.ml.select as sel
        df = scale_frame(40, die_effect=1.0)
        feats = scale_features(df)
        die_noise = ["DIE_IMG_%02d" % k for k in range(4, 28)]
        for scheme in ("LODO", "LOWO"):
            cfg = ValidationConfig(scheme=scheme)
            true_only = run_validation(df, TRUE_FEATURES, ValidationConfig(scheme=scheme,
                                                                           selection=SelectionConfig("none")))
            r = run_validation(df, feats, cfg)
            orig = sel._scorer
            sel._scorer = lambda X, y, alphas, groups: sel._RowLoo(X, y, alphas)    # the row score alone
            # as before decisions D-34 and D-36 (no pruning, one ranking): the contrast is the score's
            # held-out unit; pruning on the row score at 29,400 rows costs about 0.16 s per step at a top
            # k of 24, and a ranking per held-out row there is not what this test is about
            cfg_rows = ValidationConfig(scheme=scheme, selection=SelectionConfig("auto", prune=False,
                                                                                 nested_rank=False))
            try:
                rows = run_validation(df, feats, cfg_rows)
            finally:
                sel._scorer = orig
            freq = r.selection.set_index("feature")["frequency"]
            freq_rows = rows.selection.set_index("feature")["frequency"]
            print("\n[die-level] %s, TEM with a die offset no feature explains: R2 true features only %.4f; "
                  "auto with die score %.4f (die-noise features in the final model %d of 24, mean fold "
                  "frequency %.2f); auto with the row score alone %.4f (%d of 24, %.2f)"
                  % (scheme, true_only.metrics["r2"], r.metrics["r2"],
                     sum(f in r.final_model.features for f in die_noise), freq[die_noise].mean(),
                     rows.metrics["r2"], sum(f in rows.final_model.features for f in die_noise),
                     freq_rows[die_noise].mean()))
            for w in r.warnings:
                print("    warning: " + w)
            self.assertTrue(np.isfinite(r.predictions["y_pred"]).all())
            self.assertGreater(r.metrics["r2"], true_only.metrics["r2"] - 0.06)
            self.assertGreater(r.metrics["r2"], rows.metrics["r2"])
            self.assertLess(freq[die_noise].mean(), freq_rows[die_noise].mean())
            for f in TRUE_FEATURES:
                self.assertGreater(freq[f], 0.9)
            if any(f.startswith("DIE_IMG_") for f in r.final_model.features):
                self.assertTrue(any("one value per die" in w for w in r.warnings))

    def test_die_level_features_without_die_offset_are_left_out(self):
        df = scale_frame(40)
        r = run_validation(df, scale_features(df), ValidationConfig(scheme="LODO"))
        freq = r.selection.set_index("feature")["frequency"]
        die_cols = [f for f in freq.index if f.startswith("DIE_IMG_")]
        print("\n[die-level] LODO, no die offset: die-level features' highest fold frequency %.2f, final %s"
              % (freq[die_cols].max(), r.final_model.features))
        self.assertEqual(r.final_model.features, TRUE_FEATURES)
        self.assertFalse(any("one value per die" in w for w in r.warnings))


class SelectionRecordScaleTest(unittest.TestCase):
    """Decision D-14 at the owner's scale: n_features under the three methods, and what the per-fold
    record, the baselines and the bootstrap interval add to a 30,000-row run."""

    def test_n_features_three_methods_30000_by_12(self):
        df = scale_frame(12)
        feats = scale_features(df)
        budgets = []
        baselines = [quiet_baseline()]          # one pair for the test, around the three timed runs
        for method in ("auto", "forward", "best"):
            t = time.perf_counter()
            r = run_validation(df, feats, ValidationConfig(scheme="LODO",
                                                           selection=SelectionConfig(method, n_features=3)))
            dt = time.perf_counter() - t
            hits = np.mean([all(f in s.split(";") for f in TRUE_FEATURES) for s in r.folds["selected"]])
            print("\n[scale k] %s n_features=3, LODO 30,000 x 12: %.2f s, R2 %.4f, true pair in %.0f %% of folds, "
                  "final %s" % (method, dt, r.metrics["r2"], 100 * hits, r.final_model.features))
            self.assertTrue((r.folds["n_selected"] == 3).all())
            self.assertEqual(len(r.final_model.features), 3)
            self.assertGreater(hits, 0.9)
            budgets.append((dt, 30.0, "[scale k] %s n_features=3, LODO 30,000 x 12" % method))
        baselines.append(quiet_baseline())
        check_budgets(self, budgets, baselines)

    def test_record_baselines_and_ci_add_under_5_percent(self):
        import semlab.ml.validate as v
        spent = {}
        names = ("_best_single_col", "_ridge1", "_apply_single", "_fold_features", "_selection_table",
                 "_baselines", "_bootstrap_ci")
        saved = {n: getattr(v, n) for n in names}

        def timed(name, fn):
            def wrapper(*a, **k):
                t = time.perf_counter()
                try:
                    return fn(*a, **k)
                finally:
                    spent[name] = spent.get(name, 0.0) + time.perf_counter() - t
            return wrapper
        df = scale_frame(12)
        try:
            for n in names:
                setattr(v, n, timed(n, saved[n]))
            r = run_validation(df, scale_features(df), ValidationConfig(scheme="LODO"))
        finally:
            for n in names:
                setattr(v, n, saved[n])
        added = sum(spent.values())
        share = added / r.duration_s
        print("\n[scale record] LODO auto 30,000 x 12: run %.2f s, of which per-fold record + baselines + "
              "interval %.3f s = %.2f %% (%s)" % (r.duration_s, added, 100 * share,
                                                  ", ".join("%s %.3f" % kv for kv in sorted(spent.items()))))
        self.assertLess(share, 0.05)
        self.assertEqual(len(r.fold_features), 50 * 12)
        self.assertTrue(np.isfinite(r.ci["r2_lo"]))


class UnseenWaferScaleTest(unittest.TestCase):
    """Decision D-25 at 30,000 rows: 8 wafers of 3,750 rows (6 dies of 625 structures)."""

    def test_lowo_selection_leaves_wafers_out_30000(self):
        from tests.ml.frames import wafers_features, wafers_frame
        df = wafers_frame((6,) * 8, structures=625, seed=2, wafer_effect=0.6, n_wafer_noise=6, n_die_noise=4)
        feats = wafers_features(df)
        cfg = ValidationConfig(scheme="LOWO")
        t = time.perf_counter()
        res = run_validation(df, feats, cfg)
        dt = time.perf_counter() - t
        data = prepare_xy(df, feats, cfg)
        data.selection_outer = None              # selection by dies, as before D-25 (and D-34: no pruning)
        cfg_old = ValidationConfig(scheme="LOWO", selection=SelectionConfig("auto", prune=False))
        old = combine(data, cfg_old, [f for b in make_fold_batches(data, cfg_old, 1) for f in run_fold_batch(b)],
                      fit_final_model(data, cfg_old))

        def noise(r):
            return float(np.mean([sum(s.startswith("WAF_NOISE") for s in sel.split(";")) for sel in r.folds["selected"]]))
        print("\n[scale D-25] LOWO auto 30,000 x %d, 8 wafers with a TEM offset each, 6 wafer-constant noise "
              "features: wafers left out: noise per fold %.2f, R2 %.3f, RMSE per wafer mean %.3f worst %.3f (%.2f s); "
              "dies left out: noise per fold %.2f, R2 %.3f, RMSE per wafer mean %.3f"
              % (len(feats), noise(res), res.metrics["r2"], res.metrics["rmse_fold_mean"], res.metrics["rmse_fold_max"],
                 dt, noise(old), old.metrics["r2"], old.metrics["rmse_fold_mean"]))
        self.assertLess(noise(res), noise(old))
        self.assertLess(res.metrics["rmse_fold_mean"], old.metrics["rmse_fold_mean"])
        self.assertEqual(list(res.folds["n_test_dies"]), [6] * 8)

    def test_alpha_by_scheme_against_rows_30000(self):
        """Decision D-30: alpha chosen by leaving wafers out against RidgeCV's leave-one-row-out."""
        from tests.ml.frames import wafers_features, wafers_frame
        df = wafers_frame((10, 2, 6, 4, 8, 1, 12, 5), structures=625, seed=3, wafer_effect=0.6, n_wafer_noise=6,
                          n_die_noise=4)
        feats = wafers_features(df)
        self.assertEqual(len(df), 30000)
        out = {}
        for method in ("none", "auto"):
            for by in ("rows", "scheme"):
                t = time.perf_counter()
                r = run_validation(df, feats, ValidationConfig(scheme="LOWO", alpha_by=by,
                                                               selection=SelectionConfig(method)))
                dt = time.perf_counter() - t
                noise = float(np.mean([sum(s.startswith(("WAF_NOISE", "DIE_NOISE")) for s in sel.split(";"))
                                       for sel in r.folds["selected"]]))
                out[method, by] = r
                print("\n[scale D-30] LOWO %s 30,000 x %d, 8 wafers of 1-12 dies with a TEM offset each, alpha_by=%s: "
                      "alpha median %.3g, noise features per fold %.2f, R2 %.3f, RMSE per wafer mean %.3f worst %.3f "
                      "(%.2f s)" % (method, len(feats), by, float(np.median(r.folds["alpha"])), noise, r.metrics["r2"],
                                    r.metrics["rmse_fold_mean"], r.metrics["rmse_fold_max"], dt))
        # main's recomputation: 0.001 in 5 folds with a flat inner error, 1000 in 3 with it still falling
        f = out["none", "scheme"].folds
        self.assertEqual(sorted(zip(f["alpha_end"], f["alpha_trend"])),
                         [("lower", "flat")] * 5 + [("upper", "falling")] * 3)
        w = [s for s in out["none", "scheme"].warnings if "of the grid" in s]
        print("\n[scale alpha end] LOWO none, scheme: %s" % " | ".join(w))
        self.assertTrue(any(s.startswith("The chosen alpha is the highest of the grid (1000) in 3 of 8 folds; the "
                                         "inner error was still falling toward it in all 3") for s in w), w)
        self.assertTrue(any(s.startswith("The chosen alpha is the lowest of the grid (0.001) in 5 of 8 folds; the "
                                         "inner error is flat there in all 5") for s in w), w)
        self.assertLess(out["none", "scheme"].metrics["rmse_fold_mean"], out["none", "rows"].metrics["rmse_fold_mean"])
        self.assertLess(out["auto", "scheme"].metrics["rmse_fold_mean"],
                        out["auto", "rows"].metrics["rmse_fold_mean"] * 1.01)

    def test_wafer_curve_30000(self):
        from semlab.ml import make_wafer_curve_batches, run_wafer_curve_batch, wafer_curve, wafer_curve_result
        from tests.ml.frames import wafers_features, wafers_frame
        df = wafers_frame((6,) * 8, structures=625, seed=2, n_die_noise=4)
        cfg = ValidationConfig(scheme="LOWO")
        data = prepare_xy(df, wafers_features(df), cfg)
        table, dt, baselines = timed(wafer_curve, data, cfg, n_draws=20, seed=0)
        for k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
            os.environ[k] = "1"
        t = time.perf_counter()
        with ProcessPoolExecutor(max_workers=8, mp_context=multiprocessing.get_context("spawn")) as ex:
            parts = list(ex.map(run_wafer_curve_batch, make_wafer_curve_batches(data, cfg, n_batches=8)))
        pooled = wafer_curve_result(parts)
        dt8 = time.perf_counter() - t
        print("\n[scale curve] 8 wafers of 3,750 rows x %d features, %d draws: one thread %.2f s, 8 workers %.2f s "
              "(with spawn); RMSE by k: %s" % (data.X.shape[1], int(table["n"].sum()), dt, dt8,
                                              ", ".join("%d: %.3f" % kv for kv in zip(table["k"], table["rmse_mean"]))))
        self.assertTrue(np.allclose(pooled["rmse_mean"], table["rmse_mean"], rtol=0, atol=1e-12))
        # measured 1.5 s; "a few seconds" kept under half on a loaded machine
        check_budget(self, dt, 15.0, "[scale curve] 8 wafers of 3,750 rows, 128 draws, one thread", baselines)


if __name__ == "__main__":
    unittest.main()
