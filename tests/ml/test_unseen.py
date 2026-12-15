"""Trained on some wafers, applied to others (decision D-25; contracts 2.2): the model's training
wafers and dies, predict_report's where / seen, per-wafer scores under LOWO, the wafer curve, and what
very unequal wafers do to selection and to the bootstrap interval."""
import json
import multiprocessing
import os
import shutil
import sqlite3
import tempfile
import time
import unittest
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from semlab.ml import (Cancelled, ExperimentStore, FinalModel, MlError, SelectionConfig, ValidationConfig,
                       combine, fit_final_model, make_fold_batches, make_wafer_curve_batches, predict_report,
                       prepare_xy, run_fold_batch, run_validation, run_wafer_curve_batch, wafer_curve,
                       wafer_curve_result)
from tests.ml.frames import LEVEL_FEATURES, die_frame_of, wafers_features, wafers_frame

TRUE = ["GLR_FSW_L0", "GLR_BSW_L0"]


def _pool(workers):
    for k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[k] = "1"
    return ProcessPoolExecutor(max_workers=workers, mp_context=multiprocessing.get_context("spawn"))


class TrainedOnTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.df = wafers_frame((3, 1, 2), structures=10, seed=3, lot_per_wafer=True)
        cls.res = run_validation(cls.df, LEVEL_FEATURES, ValidationConfig(scheme="LOWO"))

    def test_model_knows_wafers_and_dies(self):
        m = self.res.final_model
        self.assertEqual(m.train_wafers, [("L001", "W01"), ("L002", "W02"), ("L003", "W03")])
        self.assertEqual(len(m.train_dies), 6)
        self.assertIn(("L001", "W01", -2, -2), m.train_dies)
        self.assertTrue(all(isinstance(t[2], int) and isinstance(t[3], int) for t in m.train_dies))
        back = FinalModel.from_dict(json.loads(json.dumps(m.to_dict())))
        self.assertEqual((back.train_wafers, back.train_dies), (m.train_wafers, m.train_dies))

    def test_only_rows_with_tem_count(self):
        df = self.df.copy()
        df.loc[(df["WAFERID"] == "W02"), "TEM"] = np.nan
        m = run_validation(df, LEVEL_FEATURES, ValidationConfig(scheme="LODO")).final_model
        self.assertEqual([w for _, w in m.train_wafers], ["W01", "W03"])
        self.assertEqual(len(m.train_dies), 5)

    def test_store_round_trip_and_old_record(self):
        root = tempfile.mkdtemp()
        try:
            store = ExperimentStore(os.path.join(root, "p.sqlite"), root)
            exp = store.save("run", self.res, {})
            rec = store.get(exp)
            back = FinalModel.from_dict(rec.model)
            self.assertEqual(back.train_dies, self.res.final_model.train_dies)
            self.assertEqual(store.extras(exp)["worst_group"], self.res.worst_group)
            self.assertAlmostEqual(rec.metrics["rmse_fold_max"], self.res.metrics["rmse_fold_max"], places=12)
            # a record written before the fields existed
            con = sqlite3.connect(os.path.join(root, "p.sqlite"))
            d = json.loads(con.execute("SELECT model_json FROM experiment WHERE id=?", (exp,)).fetchone()[0])
            for k in ("train_wafers", "train_dies", "worst_group"):
                d.pop(k, None)
            con.execute("UPDATE experiment SET model_json=? WHERE id=?", (json.dumps(d), exp))
            con.commit()
            con.close()
            old = FinalModel.from_dict(store.get(exp).model)
            self.assertEqual((old.train_wafers, old.train_dies), ([], []))
            self.assertIsNone(store.extras(exp)["worst_group"])
            rep = predict_report(old, self.df)
            self.assertTrue(any("does not know its training dies" in w for w in rep["warnings"]))
            self.assertEqual(set(rep["seen"]), {"unknown"})
            self.assertEqual(set(rep["where"]["kind"]), {"unknown"})
            store.close()
        finally:
            shutil.rmtree(root, ignore_errors=True)


class WhereTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        full = wafers_frame((4, 2, 3), structures=10, seed=8)
        # train on W01 (3 of its 4 dies) and W02; W03 is never seen
        held = (full["WAFERID"] == "W01") & (full["XINDEX"] == 1) & (full["YINDEX"] == -2)
        cls.train = full[(full["WAFERID"] != "W03") & ~held].reset_index(drop=True)
        cls.apply = full.copy()
        cls.held = held.to_numpy()
        cls.model = run_validation(cls.train, LEVEL_FEATURES, ValidationConfig(scheme="LODO")).final_model

    def test_where_and_seen(self):
        rep = predict_report(self.model, self.apply)
        where = rep["where"]
        self.assertEqual(list(where.columns), ["LOTID", "WAFERID", "kind", "n_dies", "n_rows", "n_dies_trained",
                                               "outside"])
        w = where.set_index("WAFERID")
        self.assertEqual(list(where["WAFERID"]), ["W01", "W02", "W03"])
        self.assertEqual((w.loc["W01", "kind"], w.loc["W02", "kind"], w.loc["W03", "kind"]),
                         ("trained", "trained", "unseen"))
        self.assertEqual(list(w["n_dies"]), [4, 2, 3])
        self.assertEqual(list(w["n_dies_trained"]), [3, 2, 0])
        self.assertEqual(list(w["n_rows"]), [40, 20, 30])
        seen = rep["seen"]
        self.assertEqual(len(seen), len(self.apply))
        self.assertTrue((seen[self.held] == "wafer").all())
        self.assertTrue((seen[(self.apply["WAFERID"] == "W03").to_numpy()] == "new").all())
        self.assertEqual(int((seen == "train").sum()), len(self.train))

    def test_key_forms_match(self):
        df = self.apply.copy()
        df["XINDEX"] = df["XINDEX"].astype(float)
        df["YINDEX"] = df["YINDEX"].astype(str)
        rep = predict_report(self.model, df)
        self.assertEqual(int((rep["seen"] == "train").sum()), len(self.train))

    def test_a_wafer_outside_the_range_is_named(self):
        df = self.apply.copy()
        on3 = df["WAFERID"] == "W03"
        for f in self.model.features:
            df.loc[on3, f] = df.loc[on3, f] + 50.0
        rep = predict_report(self.model, df)
        w = rep["where"].set_index("WAFERID")
        self.assertGreater(w.loc["W03", "outside"], 0.9)
        self.assertLess(w.loc["W01", "outside"], 0.05)
        self.assertTrue(any("W03" in s and "outside the training range" in s for s in rep["warnings"]))
        # at the other level no range warning, but where is still given
        rep2 = predict_report(self.model, df, level="DIE")
        self.assertFalse(any("outside" in s for s in rep2["warnings"]))
        self.assertEqual(len(rep2["where"]), 3)

    def test_without_key_columns(self):
        rep = predict_report(self.model, self.apply.drop(columns=["LOTID", "WAFERID"]))
        self.assertEqual(len(rep["where"]), 0)
        self.assertEqual(set(rep["seen"]), {"unknown"})


class PerWaferScoresTest(unittest.TestCase):
    def test_fold_max_worst_group_and_dies(self):
        df = wafers_frame((8, 1, 3, 2), structures=20, seed=4)
        res = run_validation(df, LEVEL_FEATURES, ValidationConfig(scheme="LOWO"))
        f = res.folds
        self.assertEqual(list(f["n_test_dies"]), [8, 1, 3, 2])
        k = int(np.argmax(f["rmse"].to_numpy()))
        self.assertEqual(res.metrics["rmse_fold_max"], float(f["rmse"].iloc[k]))
        self.assertEqual(res.worst_group, f["group"].iloc[k])
        self.assertAlmostEqual(res.metrics["rmse_fold_mean"], float(f["rmse"].mean()), places=12)
        self.assertNotIn("r2", f.columns)          # a per-fold R2 of one die is not a number to show
        self.assertTrue(any("1 to 8 dies" in w for w in res.warnings))
        print("\n[D-25 LOWO] wafers of 8, 1, 3, 2 dies: pooled RMSE %.4f, per wafer mean %.4f, worst %.4f (%s); "
              "fold RMSE %s" % (res.metrics["rmse"], res.metrics["rmse_fold_mean"], res.metrics["rmse_fold_max"],
                                res.worst_group, [round(v, 4) for v in f["rmse"]]))

    def test_one_die_wafer_as_the_worst_is_said(self):
        df = wafers_frame((6, 1, 4, 5), structures=6, seed=4)
        one = df["WAFERID"] == "W02"
        df.loc[one, "TEM"] = df.loc[one, "TEM"] + 3.0          # the one-die wafer sits off
        res = run_validation(df, TRUE, ValidationConfig(scheme="LOWO", selection=SelectionConfig("none")))
        self.assertEqual(res.worst_group, "L001|W02")
        self.assertTrue(any("one die with TEM (6 rows)" in w for w in res.warnings))

    def test_lodo_has_one_die_per_fold_and_die_level(self):
        df = wafers_frame((3, 2), structures=8, seed=2)
        res = run_validation(df, LEVEL_FEATURES, ValidationConfig(scheme="LODO"))
        self.assertTrue((res.folds["n_test_dies"] == 1).all())
        d = die_frame_of(df, LEVEL_FEATURES)
        res_d = run_validation(d, LEVEL_FEATURES, ValidationConfig(scheme="LOWO", level="DIE"))
        self.assertEqual(list(res_d.folds["n_test_dies"]), [3, 2])


class UnequalWafersTest(unittest.TestCase):
    """Selection under LOWO leaves whole wafers out (when the training rows hold 3 or more)."""

    def _waf_noise_per_fold(self, res):
        return float(np.mean([sum(s.startswith("WAF_NOISE") for s in sel.split(";") if sel)
                              for sel in res.folds["selected"]]))

    def test_wafer_constant_noise_is_held_back(self):
        df = wafers_frame((8, 1, 3, 2, 5, 1, 4, 2), structures=20, seed=2, wafer_effect=0.6, n_wafer_noise=6,
                          n_die_noise=4)
        feats = wafers_features(df)
        cfg = ValidationConfig(scheme="LOWO")
        data = prepare_xy(df, feats, cfg)
        self.assertIsNotNone(data.selection_outer)
        res = combine(data, cfg, [f for b in make_fold_batches(data, cfg, 3) for f in run_fold_batch(b)],
                      fit_final_model(data, cfg))
        ref = run_validation(df, feats, cfg)
        self.assertAlmostEqual(res.metrics["rmse"], ref.metrics["rmse"], places=12)
        data.selection_outer = None              # as before: selection leaves dies out
        # and, as before decision D-34, without pruning: the contrast is the held-out unit alone
        cfg_old = ValidationConfig(scheme="LOWO", selection=SelectionConfig("auto", prune=False))
        old = combine(data, cfg_old, [f for b in make_fold_batches(data, cfg_old, 1) for f in run_fold_batch(b)],
                      fit_final_model(data, cfg_old))
        n_new, n_old = self._waf_noise_per_fold(ref), self._waf_noise_per_fold(old)
        print("\n[D-25 selection] 8 wafers of 1-8 dies, wafer TEM offset, 6 wafer-constant noise features, LOWO "
              "auto: noise features per fold %.2f leaving wafers out, %.2f leaving dies out; RMSE %.3f vs %.3f"
              % (n_new, n_old, ref.metrics["rmse"], old.metrics["rmse"]))
        self.assertLess(n_new, 3.0)
        self.assertGreater(n_old, 4.0)
        self.assertLess(ref.metrics["rmse"], old.metrics["rmse"])

    def test_few_training_wafers_fall_back_and_say_so(self):
        df = wafers_frame((8, 1, 3), structures=10, seed=1, n_wafer_noise=2)
        res = run_validation(df, wafers_features(df), ValidationConfig(scheme="LOWO"))
        self.assertTrue(any("left out dies, not wafers" in w and "(3 of 3 folds)" in w for w in res.warnings))
        df2 = wafers_frame((8, 1), structures=10, seed=1)
        res2 = run_validation(df2, LEVEL_FEATURES, ValidationConfig(scheme="LOWO"))
        self.assertTrue(any("left out single rows, not dies" in w for w in res2.warnings))
        # nothing is scored with a fixed k: no note
        res3 = run_validation(df2, LEVEL_FEATURES, ValidationConfig(scheme="LOWO",
                                                                    selection=SelectionConfig("auto", n_features=2)))
        self.assertFalse(any("Selection" in w and "left out" in w for w in res3.warnings))
        # the choice of alpha is still scored (decision D-30), and falls back the same way
        self.assertTrue(any(w.startswith("The choice of alpha left out single rows") for w in res3.warnings))
        res4 = run_validation(df2, LEVEL_FEATURES, ValidationConfig(scheme="LOWO", alpha_by="rows",
                                                                    selection=SelectionConfig("auto", n_features=2)))
        self.assertFalse(any("left out" in w for w in res4.warnings))

    def test_bootstrap_with_a_one_die_wafer_at_die_level(self):
        d = die_frame_of(wafers_frame((8, 1, 3), structures=20, seed=4), LEVEL_FEATURES)
        res = run_validation(d, LEVEL_FEATURES, ValidationConfig(scheme="LOWO", level="DIE"))
        self.assertGreater(res.ci["r2_lo"], -10.0)        # was -7e11: rounding noise taken for a variance
        self.assertTrue(any("3 groups: 11 %" in w for w in res.warnings))
        self.assertTrue(any("have no R2" in w for w in res.warnings))
        print("\n[D-25 bootstrap] DIE, wafers of 8, 1, 3 dies: R2 %.3f [%.3f, %.3f], RMSE %.3f [%.3f, %.3f]"
              % (res.metrics["r2"], res.ci["r2_lo"], res.ci["r2_hi"], res.metrics["rmse"], res.ci["rmse_lo"],
                 res.ci["rmse_hi"]))
        many = run_validation(wafers_frame((2, 1, 3, 2, 1), structures=6, seed=4), LEVEL_FEATURES,
                              ValidationConfig(scheme="LOWO"))
        self.assertFalse(any("groups:" in w and "resamples hold one group" in w for w in many.warnings))


class WaferCurveTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.df = wafers_frame((1,) * 8, structures=20, seed=2, n_die_noise=4)
        cls.cfg = ValidationConfig(scheme="LOWO")
        cls.data = prepare_xy(cls.df, wafers_features(cls.df), cls.cfg)

    def test_shape_and_last_point_is_lowo(self):
        t = time.perf_counter()
        seen = []
        table = wafer_curve(self.data, self.cfg, n_draws=20, seed=0, progress=lambda f, m: seen.append(f))
        dt = time.perf_counter() - t
        self.assertEqual(list(table.columns), ["k", "rmse_mean", "rmse_lo", "rmse_hi", "n", "dies_mean"])
        self.assertEqual(list(table["k"]), list(range(1, 8)))
        self.assertEqual(list(table["n"]), [20, 20, 20, 20, 20, 20, 8])
        self.assertEqual(seen[-1], 1.0)
        self.assertTrue((table["rmse_lo"] <= table["rmse_mean"]).all() and
                        (table["rmse_mean"] <= table["rmse_hi"]).all())
        draws = table.attrs["draws"]
        last = draws[draws["k"] == 7].set_index("held_out")["rmse"]
        lowo = run_validation(self.df, wafers_features(self.df), self.cfg).folds.set_index("group")["rmse"]
        self.assertLess(float(np.max(np.abs(last.sort_index().to_numpy() - lowo.sort_index().to_numpy()))), 1e-10)
        # each wafer is held out about evenly where the draws are a sample
        k3 = draws[draws["k"] == 3]["held_out"].value_counts()
        self.assertLessEqual(int(k3.max()) - int(k3.min()), 1)
        print("\n[wafer curve] 8 wafers of 20 rows, 128 draws in one thread: %.2f s; RMSE by k: %s"
              % (dt, ", ".join("%d: %.3f" % (k, r) for k, r in zip(table["k"], table["rmse_mean"]))))

    def test_seeded_and_batches_equal_thread(self):
        a = wafer_curve(self.data, self.cfg, n_draws=6, seed=3)
        b = wafer_curve(self.data, self.cfg, n_draws=6, seed=3)
        c = wafer_curve(self.data, self.cfg, n_draws=6, seed=4)
        pd.testing.assert_frame_equal(a, b)
        self.assertFalse(a.attrs["draws"]["train_wafers"].equals(c.attrs["draws"]["train_wafers"]))
        batches = make_wafer_curve_batches(self.data, self.cfg, n_draws=6, seed=3, n_batches=3)
        self.assertEqual(len(batches), 3)
        with _pool(2) as ex:
            parts = list(ex.map(run_wafer_curve_batch, batches))
        pooled = wafer_curve_result(parts[::-1])
        pd.testing.assert_frame_equal(pooled, a)

    def test_cancel_and_too_few_wafers(self):
        calls = []

        def cancel():
            calls.append(1)
            return len(calls) > 3
        with self.assertRaises(Cancelled):
            wafer_curve(self.data, self.cfg, cancel=cancel)
        one = self.df[self.df["WAFERID"] == "W01"].copy()
        one2 = one.copy()
        one2["XINDEX"] = one2["XINDEX"] + 1
        df = pd.concat([one, one2], ignore_index=True)
        data = prepare_xy(df, LEVEL_FEATURES, ValidationConfig(scheme="LODO"))
        with self.assertRaises(MlError):
            wafer_curve(data, ValidationConfig(scheme="LODO"))
        two = prepare_xy(self.df[self.df["WAFERID"].isin(["W01", "W02"])], LEVEL_FEATURES, self.cfg)
        t2 = wafer_curve(two, self.cfg)
        self.assertEqual((list(t2["k"]), list(t2["n"])), ([1], [2]))

    def test_die_level(self):
        d = die_frame_of(wafers_frame((2, 3, 2, 4), structures=10, seed=6), LEVEL_FEATURES)
        cfg = ValidationConfig(scheme="LOWO", level="DIE")
        table = wafer_curve(prepare_xy(d, LEVEL_FEATURES, cfg), cfg, n_draws=5)
        self.assertEqual(list(table["k"]), [1, 2, 3])
        self.assertTrue(np.isfinite(table["rmse_mean"]).all())


if __name__ == "__main__":
    unittest.main()
