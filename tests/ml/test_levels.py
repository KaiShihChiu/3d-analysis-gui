"""Two modelling levels, STR and DIE (decision D-12; contracts 2.2 "Two levels", 2.5 "Levels")."""
import json
import multiprocessing
import os
import random
import shutil
import sqlite3
import tempfile
import time
import unittest
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from semlab.ml import (SCHEMES, ExperimentStore, FinalModel, MlError, SelectionConfig, ValidationConfig,
                       combine, compare_levels, die_keys, fit_final_model, make_fold_batches, predict,
                       predict_report, prepare_xy, run_fold_batch, run_validation)
from tests.ml._budgets import check_budgets, quiet_baseline
from tests.ml.frames import LEVEL_FEATURES, die_frame_of, levels_frames, scale_features, scale_frame

FEATS = LEVEL_FEATURES


def _pair(s, d, scheme, method="auto"):
    rs = run_validation(s, FEATS, ValidationConfig(scheme=scheme, level="STR", selection=SelectionConfig(method)),
                        other=d)
    rd = run_validation(d, FEATS, ValidationConfig(scheme=scheme, level="DIE", selection=SelectionConfig(method)),
                        other=s)
    return rs, rd


def _cells(c):
    t = c.table.set_index(["trained", "evaluated"])["r2"]
    return {"str_str": t[("STR", "STR")], "str_die": t[("STR", "DIE")],
            "die_die": t[("DIE", "DIE")], "die_str": t[("DIE", "STR")]}


def _pool():
    for k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[k] = "1"           # the BLAS thread rule: set before the spawned pool starts
    return ProcessPoolExecutor(max_workers=3, mp_context=multiprocessing.get_context("spawn"))


class FourCellsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s, cls.d = levels_frames(n_dies=24, structures=20)

    def test_four_cells_lodo_lowo(self):
        for scheme in ("LODO", "LOWO"):
            rs, rd = _pair(self.s, self.d, scheme)
            c = compare_levels(rs, rd)
            cells = _cells(c)
            print("\n[levels] %s, 24 dies x 20 structures: str_str %.4f, str_die %.4f, die_die %.4f, die_str %.4f"
                  % (scheme, cells["str_str"], cells["str_die"], cells["die_die"], cells["die_str"]))
            print(c.table.to_string(index=False))
            for m in c.messages:
                print("  " + m)
            self.assertEqual(list(c.table.columns),
                             ["trained", "evaluated", "r2", "rmse", "mae", "bias", "n_rows", "n_groups"])
            self.assertEqual(len(c.table), 4)
            self.assertGreater(cells["str_str"], cells["die_str"])
            self.assertGreater(cells["die_die"], 0.6)
            self.assertGreater(cells["str_die"], 0.8)
            self.assertIn("Structure-level RMSE goes from", c.messages[0])
            self.assertEqual((rs.level, rd.level), ("STR", "DIE"))
            self.assertEqual((rs.cross.level, rs.cross.how, rd.cross.level, rd.cross.how),
                             ("DIE", "aggregate", "STR", "apply"))
            self.assertEqual(rs.cross.metrics["n_rows"], 24)
            self.assertEqual(rd.cross.metrics["n_rows"], 480)
            self.assertEqual(rs.final_model.level, "STR")
            self.assertEqual(rd.final_model.level, "DIE")
            self.assertEqual(list(rd.cross.predictions.columns), ["row", "group", "y", "y_pred", "residual"])
            # trained STR, scored DIE is the mean of the die's out-of-fold STR predictions
            keys = die_keys(self.s)[rs.predictions["row"].to_numpy()]
            mean_pred = rs.predictions.groupby(keys)["y_pred"].mean()
            dk = die_keys(self.d)
            got = rs.cross.predictions.set_index("row")["y_pred"]
            for r, v in got.items():
                self.assertAlmostEqual(v, mean_pred[dk[r]], places=12)
            self.assertFalse(any("one value per die" in w for w in rd.warnings))

    def test_without_other_cross_is_none(self):
        r = run_validation(self.s, FEATS, ValidationConfig(scheme="LODO"))
        self.assertIsNone(r.cross)
        self.assertEqual(r.level, "STR")

    def test_leakage_both_levels(self):
        rng = np.random.RandomState(2024)
        for scheme in ("LODO", "LOWO"):
            d = self.d.copy()
            d["TEM"] = rng.permutation(d["TEM"].to_numpy())
            rd = run_validation(d, FEATS, ValidationConfig(scheme=scheme, level="DIE"), other=self.s)
            s = self.s.copy()
            s["TEM"] = rng.permutation(s["TEM"].to_numpy())
            rs = run_validation(s, FEATS, ValidationConfig(scheme=scheme, level="STR"), other=self.d)
            print("\n[levels leakage] %s: DIE targets permuted: die_die %.4f, die_str %.4f; STR targets "
                  "permuted: str_str %.4f, str_die %.4f" % (scheme, rd.metrics["r2"], rd.cross.metrics["r2"],
                                                            rs.metrics["r2"], rs.cross.metrics["r2"]))
            self.assertLess(rd.metrics["r2"], 0.2)
            self.assertLess(rd.cross.metrics["r2"], 0.2)
            self.assertLess(rs.metrics["r2"], 0.2)
            self.assertLess(rs.cross.metrics["r2"], 0.2)

    def test_batched_pool_equals_reference_both_levels(self):
        for level, df, other in (("DIE", self.d, self.s), ("STR", self.s, self.d)):
            cfg = ValidationConfig(scheme="LODO", level=level)
            ref = run_validation(df, FEATS, cfg, other=other)
            data = prepare_xy(df, FEATS, cfg)
            batches = make_fold_batches(data, cfg, 3, other=other)
            with _pool() as pool:
                futs = [pool.submit(run_fold_batch, b) for b in batches]
                final_f = pool.submit(fit_final_model, data, cfg)
                folds = [fr for f in futs for fr in f.result()]
                final = final_f.result()
            random.Random(3).shuffle(folds)
            res = combine(data, cfg, folds, final, other=other)
            a = res.cross.predictions
            b = ref.cross.predictions
            self.assertEqual(list(a["row"]), list(b["row"]))
            diff = float(np.max(np.abs(a["y_pred"].to_numpy() - b["y_pred"].to_numpy())))
            print("\n[levels batched] trained %s: %d cross rows, max |difference| %.3g" % (level, len(a), diff))
            self.assertLess(diff, 1e-9)
            self.assertAlmostEqual(res.cross.metrics["r2"], ref.cross.metrics["r2"], delta=1e-9)
        # folds run without other= cannot give the DIE-trained cross score
        cfg = ValidationConfig(scheme="LODO", level="DIE")
        data = prepare_xy(self.d, FEATS, cfg)
        plain = [fr for b in make_fold_batches(data, cfg, 2) for fr in run_fold_batch(b)]
        with self.assertRaises(MlError):
            combine(data, cfg, plain, fit_final_model(data, cfg), other=self.s)

    def test_predict_both_ways(self):
        rs, rd = _pair(self.s, self.d, "LODO")
        on_die = predict(rs.final_model, self.d)          # STR model on DIE rows
        on_str = predict(rd.final_model, self.s)          # DIE model on STR rows
        self.assertEqual(on_die.shape, (24,))
        self.assertEqual(on_str.shape, (480,))
        m = rs.final_model
        np.testing.assert_allclose(on_die, m.intercept + self.d[m.features].to_numpy() @ m.coef, atol=1e-9)
        m = rd.final_model
        np.testing.assert_allclose(on_str, m.intercept + self.s[m.features].to_numpy() @ m.coef, atol=1e-9)
        back = FinalModel.from_dict(json.loads(json.dumps(rd.final_model.to_dict())))
        self.assertEqual(back.level, "DIE")
        self.assertEqual(FinalModel.from_dict({"features": []}).level, "STR")
        cfg = ValidationConfig(level="DIE", scheme="LOWO")
        self.assertEqual(ValidationConfig.from_dict(json.loads(json.dumps(cfg.to_dict()))), cfg)
        self.assertEqual(ValidationConfig.from_dict({"scheme": "LODO"}).level, "STR")
        with self.assertRaises(MlError):
            run_validation(self.d, FEATS, ValidationConfig(level="DIEX"))

    def test_compare_levels_refuses(self):
        rs, rd = _pair(self.s, self.d, "LODO")
        rd_w = run_validation(self.d, FEATS, ValidationConfig(scheme="LOWO", level="DIE"), other=self.s)
        with self.assertRaises(MlError):
            compare_levels(rs, rd_w)                     # not the same scheme
        fewer = self.d.iloc[:20].reset_index(drop=True)
        rd_f = run_validation(fewer, FEATS, ValidationConfig(scheme="LODO", level="DIE"), other=self.s)
        with self.assertRaises(MlError):
            compare_levels(rs, rd_f)                     # not the same dies with TEM
        with self.assertRaises(MlError):
            compare_levels(rd, rs)                       # wrong order
        with self.assertRaises(MlError):
            compare_levels(run_validation(self.s, FEATS, ValidationConfig(scheme="LODO")), rd)   # no cross

    def test_lofo_needs_whole_dies(self):
        r_lofo = run_validation(self.d, FEATS, ValidationConfig(scheme="LOFO", level="DIE"), other=self.s)
        r_lodo = run_validation(self.d, FEATS, ValidationConfig(scheme="LODO", level="DIE"), other=self.s)
        np.testing.assert_allclose(r_lofo.predictions["y_pred"], r_lodo.predictions["y_pred"], atol=1e-12)
        two = self.s.copy()
        two["SITE"] = two["SITE"] * 10 + (two["ORD"] >= 10).astype(np.int64)    # two sites per die
        with self.assertRaises(MlError) as cm:
            run_validation(die_frame_of(two, FEATS), FEATS, ValidationConfig(scheme="LOFO", level="DIE"), other=two)
        self.assertIn("one site per die", str(cm.exception))
        r = run_validation(two, FEATS, ValidationConfig(scheme="LOFO", level="STR"), other=die_frame_of(two, FEATS))
        self.assertIsNone(r.cross)
        self.assertTrue(any("needs folds of whole dies" in w for w in r.warnings))


class SmallDataTest(unittest.TestCase):
    def test_two_dies(self):
        s, d = levels_frames(n_dies=2, n_wafers=2, structures=20)
        for scheme in SCHEMES:
            r = run_validation(s, FEATS, ValidationConfig(scheme=scheme, level="STR"), other=d)
            self.assertEqual(r.n_groups, 2)
            self.assertTrue(any(w.startswith("Each fold trains on one die") for w in r.warnings), r.warnings)
            self.assertTrue(any("LOFO, LODO and LOWO form the same folds" in w for w in r.warnings))
        print("\n[levels small] 2 dies, STR LODO warnings: %s" % r.warnings)
        with self.assertRaises(MlError) as cm:
            run_validation(d, FEATS, ValidationConfig(scheme="LODO", level="DIE"), other=s)
        self.assertEqual(str(cm.exception), "A DIE-level model needs at least 3 dies with TEM; this data has 2.")
        print("[levels small] 2 dies, DIE: MlError %r" % str(cm.exception))

    def test_three_to_seven_dies_warn(self):
        for n in (3, 5, 7):
            s, d = levels_frames(n_dies=n, n_wafers=1, structures=20, seed=n)
            r = run_validation(d, FEATS, ValidationConfig(scheme="LODO", level="DIE"), other=s)
            self.assertIn("%d dies: %d points; this score means little." % (n, n), r.warnings)
        s, d = levels_frames(n_dies=8, n_wafers=1, structures=20)
        r = run_validation(d, FEATS, ValidationConfig(scheme="LODO", level="DIE"))
        self.assertFalse(any("this score means little" in w for w in r.warnings))

    def test_one_die(self):
        s, d = levels_frames(n_dies=1, n_wafers=1, structures=20)
        for df, level in ((s, "STR"), (d, "DIE")):
            with self.assertRaises(MlError) as cm:
                run_validation(df, FEATS, ValidationConfig(scheme="LODO", level=level))
            self.assertIn("at least 2", str(cm.exception))

    def test_apply_spread_and_outside_are_facts_not_warnings(self):
        s, d = levels_frames(n_dies=24, structures=20)
        r = run_validation(d, FEATS, ValidationConfig(scheme="LODO", level="DIE"), other=s)
        print("\n[levels small] apply: spread %.2f, outside %.0f %%" % (r.cross.spread, 100 * r.cross.outside))
        self.assertFalse(any("outside the range" in w for w in r.warnings + r.cross.warnings), r.warnings)
        self.assertGreater(r.cross.outside, 0.05)
        self.assertGreater(r.cross.spread, 1.0)
        # spread by hand: median over the final model's features of sd(STR) / sd(DIE)
        ratios = [np.std(s[f].to_numpy()) / np.std(d[f].to_numpy()) for f in r.final_model.features]
        self.assertAlmostEqual(r.cross.spread, float(np.median(ratios)), places=9)
        rs = run_validation(s, FEATS, ValidationConfig(scheme="LODO", level="STR"), other=d)
        self.assertTrue(np.isnan(rs.cross.spread) and np.isnan(rs.cross.outside))
        # STR rows clipped inside the middle fifth of the die range: (almost) nothing outside the range
        # of a fold's training dies (one held-out extreme die can narrow it)
        inside = pd.concat([d.assign(STRUCTURE="T1", ORD=0), d.assign(STRUCTURE="T2", ORD=1)], ignore_index=True)
        for f in FEATS:
            lo, hi = d[f].min(), d[f].max()
            inside[f] = np.clip(inside[f], lo + 0.4 * (hi - lo), hi - 0.4 * (hi - lo))
        r2 = run_validation(d, FEATS, ValidationConfig(scheme="LODO", level="DIE"), other=inside)
        self.assertLess(r2.cross.outside, 0.01)
        self.assertLess(r2.cross.spread, 1.0)

    def test_predict_report(self):
        s, d = levels_frames(n_dies=24, structures=20)
        r = run_validation(s, FEATS, ValidationConfig(scheme="LODO", level="STR"))
        m = r.final_model
        self.assertEqual(len(m.x_min), len(m.features))
        np.testing.assert_allclose(m.x_min, s[m.features].min().to_numpy())
        np.testing.assert_allclose(m.x_max, s[m.features].max().to_numpy())
        back = FinalModel.from_dict(json.loads(json.dumps(m.to_dict())))
        np.testing.assert_allclose(back.x_max, m.x_max)
        rep = predict_report(m, s)                       # its own rows: nothing outside, no warning
        self.assertEqual((rep["n_rows"], rep["n_imputed"], rep["missing_features"]), (480, 0, []))
        self.assertEqual(rep["outside"]["overall"], 0.0)
        self.assertEqual(rep["warnings"], [])
        other = s.copy()
        f0 = m.features[0]
        other[f0] = other[f0] + 10 * (m.x_max[0] - m.x_min[0])     # every value of one feature outside
        other.loc[:9, m.features[-1]] = np.nan
        rep = predict_report(m, other)
        print("\n[levels small] predict_report: %s" % rep["warnings"])
        self.assertEqual(rep["outside"]["per_feature"][f0], 1.0)
        self.assertAlmostEqual(rep["outside"]["overall"], 480.0 / (480 * len(m.features) - 10) if len(m.features) > 1
                               else 1.0, places=12)
        self.assertEqual(rep["n_imputed"], 10)
        self.assertEqual(len(rep["warnings"]), 1)
        self.assertIn("outside the range the model was trained on", rep["warnings"][0])
        # at the other level (a STR model on DIE rows) values outside are expected: no warning
        self.assertEqual(predict_report(m, other, level="DIE")["warnings"], [])
        # a model stored before x_min existed: no range, no failure
        old = FinalModel.from_dict({k: v for k, v in m.to_dict().items() if k not in ("x_min", "x_max")})
        self.assertTrue(np.isnan(predict_report(old, s)["outside"]["overall"]))
        rep = predict_report(m, s.drop(columns=[f0]))
        self.assertEqual(rep["missing_features"], [f0])


class DieSelectionTest(unittest.TestCase):
    def test_die_level_selection_50_dies_by_40(self):
        s = scale_frame(40)
        feats = scale_features(s)
        d = die_frame_of(s, feats)
        run_validation(d, feats, ValidationConfig(scheme="LOWO", level="DIE"))    # warm-up, as the pool is
        out = []
        results = {}
        baselines = [quiet_baseline()]          # one pair for the test, around both timed runs
        for method in ("auto", "forward"):
            t = time.perf_counter()
            for scheme in SCHEMES:
                r = run_validation(d, feats, ValidationConfig(scheme=scheme, level="DIE",
                                                              selection=SelectionConfig(method)))
                results[(method, scheme)] = r
                self.assertFalse(any("one value per die" in w for w in r.warnings), r.warnings)
                self.assertTrue(np.isfinite(r.predictions["y_pred"]).all())
            out.append((method, time.perf_counter() - t))
        baselines.append(quiet_baseline())
        for method in ("auto", "forward"):
            r = results[(method, "LODO")]
            print("\n[levels DIE] %s LODO R2 %.4f, final %s" % (method, r.metrics["r2"], r.final_model.features))
        print("[levels DIE] 50 dies x 40 features, three schemes: %s (budget: auto 2 s, forward 1 s)"
              % ", ".join("%s %.3f s" % m for m in out))
        # Decision D-36: auto ranks again without each held-out die (49 rows, each its own ranking of 40
        # features, 13 alphas): 0.47 s before, about 1.1 s after on this machine. Contracts 2.2 now gives
        # auto 2 s on this run; forward keeps 1 s.
        check_budgets(self, [(dt, 2.0 if method == "auto" else 1.0, "[levels DIE] %s, three schemes" % method)
                             for method, dt in out], baselines)


class LevelRecordTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="semlab_ml_lvl_")
        self.db = os.path.join(self.root, "semlab.sqlite")

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def test_save_both_levels_and_pair(self):
        s, d = levels_frames(n_dies=24, structures=20)
        rs, rd = _pair(s, d, "LODO")
        st = ExperimentStore(self.db, self.root)
        a = st.save("str", rs, {"die_features": "all", "pair": None})
        b = st.save("die", rd, {"die_features": "aligned", "pair": a})
        st.link_pair(a, b)
        ra, rb = st.get(a), st.get(b)
        self.assertEqual((ra.level, rb.level), ("STR", "DIE"))
        self.assertEqual((ra.data["pair"], rb.data["pair"]), (b, a))
        self.assertEqual(rb.data["die_features"], "aligned")
        self.assertEqual(ra.cross["how"], "aggregate")
        self.assertEqual(rb.cross["level"], "STR")
        self.assertAlmostEqual(rb.cross["metrics"]["r2"], rd.cross.metrics["r2"], places=12)
        lst = st.list().set_index("id")
        self.assertEqual(lst.loc[b, "level"], "DIE")
        self.assertAlmostEqual(lst.loc[a, "cross_r2"], rs.cross.metrics["r2"], places=12)
        self.assertAlmostEqual(lst.loc[b, "cross_rmse"], rd.cross.metrics["rmse"], places=12)
        cp = st.cross_predictions(b)
        self.assertTrue(os.path.isfile(os.path.join(self.root, "experiments", str(b), "predictions_cross.csv")))
        self.assertEqual(len(cp), 480)
        np.testing.assert_allclose(cp["y_pred"], rd.cross.predictions["y_pred"], rtol=1e-12)
        plain = st.save("plain", run_validation(s, FEATS, ValidationConfig(scheme="LODO")), {})
        empty = st.cross_predictions(plain)
        self.assertEqual(len(empty), 0)
        self.assertEqual(list(empty.columns), ["row", "group", "y", "y_pred", "residual"])
        self.assertIsNone(st.get(plain).cross)
        self.assertTrue(np.isnan(st.list().set_index("id").loc[plain, "cross_r2"]))

    def test_database_written_before_gains_columns(self):
        old_schema = """CREATE TABLE experiment (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, created_at TEXT NOT NULL,
  scheme TEXT NOT NULL, config_json TEXT NOT NULL, data_json TEXT NOT NULL,
  metrics_json TEXT NOT NULL, features_json TEXT NOT NULL, model_json TEXT NOT NULL,
  versions_json TEXT NOT NULL, notes TEXT NOT NULL DEFAULT '', tags TEXT NOT NULL DEFAULT '',
  duration_s REAL NOT NULL DEFAULT 0)"""
        con = sqlite3.connect(self.db)
        con.execute(old_schema)
        cfg = ValidationConfig().to_dict()
        cfg.pop("level")
        model = {"features": ["A"], "coef": [1.0], "coef_std": [1.0], "intercept": 0.0, "alpha": 1.0,
                 "impute": [0.0], "x_mean": [0.0], "x_scale": [1.0]}
        con.execute("INSERT INTO experiment (name, created_at, scheme, config_json, data_json, metrics_json,"
                    " features_json, model_json, versions_json, notes, tags, duration_s)"
                    " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    ("old run", "2026-12-14T10:00:00", "LODO", json.dumps(cfg), "{}",
                     json.dumps({"r2": 0.5, "rmse": 1.0, "mae": 0.8, "n_rows": 10, "n_groups": 5}), "[]",
                     json.dumps(model), "{}", "kept", "x", 1.5))
        con.commit()
        con.close()
        st = ExperimentStore(self.db, self.root)
        lst = st.list()
        self.assertEqual(len(lst), 1)
        self.assertEqual(lst.iloc[0]["name"], "old run")
        self.assertEqual(lst.iloc[0]["level"], "STR")
        self.assertTrue(np.isnan(lst.iloc[0]["cross_r2"]))
        rec = st.get(int(lst.iloc[0]["id"]))
        self.assertEqual((rec.level, rec.cross, rec.notes), ("STR", None, "kept"))
        self.assertEqual(ValidationConfig.from_dict(rec.config).level, "STR")
        self.assertEqual(FinalModel.from_dict(rec.model).level, "STR")
        cols = {r[1] for r in sqlite3.connect(self.db).execute("PRAGMA table_info(experiment)")}
        self.assertTrue({"level", "cross_json"} <= cols)
        ExperimentStore(self.db, self.root)          # opening again changes nothing
        self.assertEqual(len(st.list()), 1)


if __name__ == "__main__":
    unittest.main()
