"""Acceptance E: model and experiments (docs/spec/acceptance.md). E1 and E4 to E7 on `small` (shape and
plumbing); E2, E2b, E3 and E8 to E12 on `real` (the owner's scale), at the level of the contract calls.
The Model and Experiments tabs themselves wait for the App test hook (contracts.md 4, wave 4)."""
import os
import time
import unittest

import numpy as np

from tests.e2e import _support as S

DATA = "semlab.data"
ML = "semlab.ml"
DATA_NAMES = ("load_sem_csv", "expand_careareas", "add_local_coords", "sniff_tem_csv", "load_tem_csv",
              "location_groups", "build_model_table", "AlignmentSpec")
ML_NAMES = ("SCHEMES", "ValidationConfig", "SelectionConfig", "run_validation")
LEVEL_DATA = DATA_NAMES + ("build_die_table",)
LEVEL_ML = ML_NAMES + ("compare_levels", "die_keys", "MlError")

_TABLES = {}


def table(data, preset, tem_name="tem_forward", other="die"):
    key = (preset, tem_name, other)
    if key not in _TABLES:
        root, truth = S.fixture(preset)
        _TABLES[key] = S.model_table(data, root, truth, tem_name, other=other)
    return _TABLES[key]


def die_table(data, preset, tem_name):
    key = (preset, tem_name, "DIE")
    if key not in _TABLES:
        root, truth = S.fixture(preset)
        df, features = S.sem_frame(data, root, truth, files=S.sem_files_of(truth, tem_name))
        _TABLES[key] = data.build_die_table(df, features, S.tem_values(data, root, truth, tem_name))
    return _TABLES[key]


def config(ml, scheme, method="auto", level="STR"):
    return ml.ValidationConfig(scheme=scheme, selection=ml.SelectionConfig(method=method), level=level)


def partition(labels):
    """A partition of row positions, independent of the label strings."""
    out = {}
    for i, lab in enumerate(labels):
        out.setdefault(lab, []).append(i)
    return sorted(tuple(v) for v in out.values())


def four(ml, str_df, die_df, features, scheme="LODO", method="none"):
    """The STR and the DIE run of one scheme, each scored at the other level, and their comparison."""
    s = ml.run_validation(str_df, features, config(ml, scheme, method, "STR"), other=die_df)
    d = ml.run_validation(die_df, features, config(ml, scheme, method, "DIE"), other=str_df)
    cmp_ = ml.compare_levels(s, d)
    cells = {}
    for r in cmp_.table.itertuples():
        cells["%s_%s" % (r.trained.lower(), r.evaluated.lower())] = float(r.r2)
    return s, d, cells


class ModelTest(unittest.TestCase):

    def test_E1_model_table_rows(self):
        data = S.need(DATA, *DATA_NAMES)
        root, truth = S.fixture("small")
        info = truth["tem_files"]["tem_forward"]
        mt = table(data, "small", other=None)
        self.assertEqual(len(mt.df), info["model_rows"])
        self.assertEqual(int(mt.df["GLR_FSW_L0"].notna().sum()), info["model_rows_with_sem"])
        # decision D-31: inside one care area every feature enters; group A at its aligned structure, the
        # unaligned group B (other positions) as its site's mean, group C (one point per site) as the site's value
        groups = truth["geometry"]["groups"]
        self.assertEqual(len(mt.report["unaligned_groups"]), 2)
        self.assertEqual(sorted(mt.features), sorted(truth["features"]))
        enters = mt.report["enters"]
        expect = dict([(f, "structure") for f in groups["A"]["features"]]
                      + [(f, "site_mean") for f in groups["B"]["features"]]
                      + [(f, "site") for f in groups["C"]["features"]])
        self.assertEqual(enters, expect)
        for f in groups["B"]["features"] + groups["C"]["features"]:
            self.assertEqual(int(mt.df[f].notna().sum()), info["model_rows_with_sem"], f)
        for preset, name in (("real", "grid_row"), ("real", "line_full")):
            _, truth = S.fixture(preset)
            mt = table(data, preset, name)
            self.assertEqual(len(mt.df), truth["tem_files"][name]["model_rows"])
            self.assertEqual(int(mt.df["GLR_FSW_L0"].notna().sum()), truth["tem_files"][name]["model_rows_with_sem"])

    def test_E2_three_schemes_at_the_owners_scale(self):
        """line_full (30,000 rows) and grid_row (384 rows; acceptance.md says 576, which is grid_col):
        each scheme runs, timed against ui.md 9 (the budget is held only under SEMLAB_E2E_STRICT)."""
        data = S.need(DATA, *DATA_NAMES)
        ml = S.need(ML, *(ML_NAMES + ("group_labels",)))
        for name, schemes, budget in (("line_full", ml.SCHEMES, 30.0), ("grid_row", ml.SCHEMES, 30.0)):
            mt = table(data, "real", name)
            self.assertEqual(len(mt.features), 12)
            if "LOFO" not in schemes:
                self.assertEqual(partition(ml.group_labels(mt.df, "LOFO")), partition(ml.group_labels(mt.df, "LODO")))
            for scheme in schemes:
                with self.subTest(file=name, scheme=scheme):
                    res, dt, base = S.timed(ml.run_validation, mt.df, mt.features, config(ml, scheme))
                    freq = dict(zip(res.selection["feature"], res.selection["frequency"]))
                    print("\n  %s %s: %d rows, R2 %.3f over %d groups in %.1f s (budget %.0f s); FSW %.2f BSW %.2f"
                          % (name, scheme, res.n_rows, res.metrics["r2"], res.n_groups, dt, budget,
                             freq.get("GLR_FSW_L0", 0), freq.get("GLR_BSW_L0", 0)), end="")
                    self.assertGreater(res.metrics["r2"], 0.8)
                    self.assertGreater(freq.get("GLR_FSW_L0", 0.0), 0.9)
                    self.assertGreater(freq.get("GLR_BSW_L0", 0.0), 0.9)
                    # E-38: a miss fails on a quiet machine, is "budget not shown" on a loaded one
                    S.check_budget(self, dt, budget, "%s %s run" % (name, scheme), base)

    def test_E2b_lofo_and_lodo_coincide_on_one_site_per_die(self):
        data = S.need(DATA, *DATA_NAMES)
        ml = S.need(ML, "group_labels")
        mt = table(data, "real", "grid_row")
        self.assertEqual(partition(ml.group_labels(mt.df, "LOFO")), partition(ml.group_labels(mt.df, "LODO")))
        root, truth = S.fixture("real")
        ms = truth["awkward"]["multi_site"]
        df, features = S.sem_frame(data, root, truth, files=[ms["path"]])
        tem = S.tem_values(data, root, truth, "tem_multi_site", info=ms["tem"])
        mt = data.build_model_table(df, features, tem,
                                    S.group_alignments(data, df, features, S.spec_of(data, ms["tem"]["expected"])))
        self.assertEqual(len(mt.df), ms["tem"]["model_rows"])
        n_lofo = len(set(ml.group_labels(mt.df, "LOFO")))
        n_lodo = len(set(ml.group_labels(mt.df, "LODO")))
        print("\n  multi_site: %d LOFO groups, %d LODO groups" % (n_lofo, n_lodo), end="")
        self.assertEqual((n_lofo, n_lodo), (ms["n_lofo_groups"], ms["n_lodo_groups"]))

    def test_E3_no_leakage_with_permuted_target(self):
        data = S.need(DATA, *DATA_NAMES)
        ml = S.need(ML, *ML_NAMES)
        mt = table(data, "real", "grid_row")
        df = mt.df.copy()
        ok = df["TEM"].notna().values
        rng = np.random.RandomState(11)
        df.loc[ok, "TEM"] = rng.permutation(df.loc[ok, "TEM"].values)
        for scheme in ml.SCHEMES:
            with self.subTest(scheme=scheme):
                res = ml.run_validation(df, mt.features, config(ml, scheme))
                print("\n  permuted %s: R2 %.3f" % (scheme, res.metrics["r2"]), end="")
                self.assertLess(res.metrics["r2"], 0.2)

    def test_E4_batched_path_equals_reference(self):
        data = S.need(DATA, *DATA_NAMES)
        ml = S.need(ML, *(ML_NAMES + ("prepare_xy", "make_fold_batches", "run_fold_batch", "fit_final_model",
                                       "combine")))
        mt = table(data, "small")
        for scheme in ml.SCHEMES:
            with self.subTest(scheme=scheme):
                cfg = config(ml, scheme)
                ref = ml.run_validation(mt.df, mt.features, cfg)
                prepared = ml.prepare_xy(mt.df, mt.features, cfg)
                folds = []
                for batch in reversed(ml.make_fold_batches(prepared, cfg, 3)):
                    folds.extend(ml.run_fold_batch(batch))
                res = ml.combine(prepared, cfg, folds, ml.fit_final_model(prepared, cfg))
                a = ref.predictions.sort_values("row")
                b = res.predictions.sort_values("row")
                self.assertEqual(list(a["row"]), list(b["row"]))
                np.testing.assert_allclose(a["y_pred"].values, b["y_pred"].values, rtol=0, atol=1e-9)

    def _store(self, ml, path):
        return ml.ExperimentStore(os.path.join(path, "semlab.sqlite"), os.path.join(path, "experiments"))

    def test_E5_experiment_kept_across_reopen(self):
        """Contract level: ExperimentStore across a reopen, and the parity plot drawn from the stored
        predictions. The Experiments tab itself waits for the App test hook (wave 4)."""
        data = S.need(DATA, *DATA_NAMES)
        ml = S.need(ML, *(ML_NAMES + ("ExperimentStore",)))
        plot = S.need("semlab.plot", "ScatterChart")
        mt = table(data, "small")
        res = ml.run_validation(mt.df, mt.features, config(ml, "LODO"))
        path = S.tmpdir()
        store = self._store(ml, path)
        exp_id = store.save("e5", res, {"n_rows": len(mt.df)}, notes="first", tags=["base"])
        store.update(exp_id, notes="edited before closing", tags=["base", "e5"])
        del store
        store = self._store(ml, path)
        listed = store.list()
        self.assertIn(exp_id, list(listed["id"]))
        rec = store.get(exp_id)
        self.assertEqual(rec.notes, "edited before closing")
        self.assertEqual(sorted(rec.tags), ["base", "e5"])
        self.assertAlmostEqual(rec.metrics["r2"], res.metrics["r2"], places=9)
        pred = store.predictions(exp_id)
        self.assertEqual(len(pred), len(res.predictions))
        tk = S.tk_root("500x500")       # mapped in the background, cloaked (decision D-18)
        try:
            chart = plot.ScatterChart(tk, width=400, height=400)
            chart.pack()
            chart.set_data(pred["y"].values, pred["y_pred"].values, identity=True)
            tk.update()
            self.assertGreater(len(chart.find_all()), 0)
            self.assertEqual(tk.e2e_errors, [])
        finally:
            tk.destroy()

    def test_E6_settings_restore_from_record(self):
        """Contract level: the stored configuration gives back the scheme, the selection method and the
        features offered ("Load settings into Model" itself is a UI action)."""
        data = S.need(DATA, *DATA_NAMES)
        ml = S.need(ML, *(ML_NAMES + ("ExperimentStore",)))
        mt = table(data, "small")
        cfg = ml.ValidationConfig(scheme="LOWO", selection=ml.SelectionConfig(method="forward", max_features=4))
        res = ml.run_validation(mt.df, mt.features, cfg)
        store = self._store(ml, S.tmpdir())
        exp_id = store.save("e6", res, {"features_in": list(mt.features)})
        rec = store.get(exp_id)
        back = ml.ValidationConfig.from_dict(rec.config)
        self.assertEqual(back.scheme, "LOWO")
        self.assertEqual(back.selection.method, "forward")
        self.assertEqual(back.selection.max_features, 4)
        self.assertEqual(rec.data["features_in"], list(mt.features))

    def test_E7_cancel_leaves_no_record_and_no_job(self):
        data = S.need(DATA, *DATA_NAMES)
        ml = S.need(ML, *(ML_NAMES + ("ExperimentStore", "Cancelled")))
        mt = table(data, "small")
        store = self._store(ml, S.tmpdir())
        calls = []

        def cancel():
            calls.append(1)
            return len(calls) > 2
        with self.assertRaises(ml.Cancelled):
            ml.run_validation(mt.df, mt.features, config(ml, "LODO"), cancel=cancel)
        self.assertEqual(len(store.list()), 0)
        runtime = S.need("semlab.runtime", "JobManager")
        jm = runtime.JobManager(io_threads=1, cpu_processes=1)
        try:
            done = []
            handle = jm.submit(lambda ctx: ml.run_validation(mt.df, mt.features, config(ml, "LODO"),
                                                             cancel=ctx.cancelled),
                               name="validation", on_done=done.append)
            handle.cancel()
            t0 = time.time()
            while handle.active and time.time() - t0 < 30:
                jm.poll()
                time.sleep(0.01)
            jm.poll()
            self.assertEqual(handle.state, "cancelled")
            self.assertEqual(done, [])
            self.assertFalse(any(j.active for j in jm.jobs()))
        finally:
            jm.shutdown(wait=False)


class LevelTest(unittest.TestCase):
    """E8 to E12 (decision D-12) on `real`, grid_row_full.csv. The cells of truth.json's `levels` were
    measured by tools/synth/levels.py with every feature and no selection, so these runs use
    SelectionConfig(method="none")."""

    @classmethod
    def setUpClass(cls):
        cls.root, cls.truth = S.fixture("real")
        cls.info = cls.truth["tem_files"]["grid_row_full"]

    def tables(self, data):
        return table(data, "real", "grid_row_full"), die_table(data, "real", "grid_row_full")

    def test_E8_die_level(self):
        data = S.need(DATA, *LEVEL_DATA)
        ml = S.need(ML, *LEVEL_ML)
        mt, dt = self.tables(data)
        self.assertEqual(dt.level, "DIE")
        self.assertEqual(len(dt.df), 50)
        with_tem = dt.df[dt.df["TEM"].notna()]
        self.assertEqual(len(with_tem), 24)
        self.assertEqual(set(with_tem["N_TEM"]), {20})
        self.assertEqual(sorted(dt.features), sorted(mt.features))
        t0 = time.perf_counter()
        res = ml.run_validation(dt.df, dt.features, config(ml, "LODO", "none", "DIE"))
        dur = time.perf_counter() - t0
        lo, hi = self.info["levels"]["die_die"]
        print("\n  DIE LODO on grid_row_full: R2 %.3f over %d folds in %.2f s (range %.3f..%.3f)" % (
            res.metrics["r2"], res.n_groups, dur, lo, hi), end="")
        self.assertEqual(res.n_groups, 24)
        self.assertTrue(lo < res.metrics["r2"] < hi)
        # per_die.csv: one value per die, every die has TEM, no alignment needed
        pd_ = die_table(data, "real", "per_die")
        self.assertEqual(len(pd_.df), 50)
        self.assertEqual(int(pd_.df["TEM"].notna().sum()), 50)
        self.assertEqual(set(pd_.df["N_TEM"]), {1})
        res = ml.run_validation(pd_.df, pd_.features, config(ml, "LODO", "auto", "DIE"))
        print("\n  DIE LODO on per_die: R2 %.3f over %d dies" % (res.metrics["r2"], res.n_groups), end="")
        self.assertEqual(res.n_groups, 50)

    def test_E9_four_way_comparison(self):
        data = S.need(DATA, *LEVEL_DATA)
        ml = S.need(ML, *(LEVEL_ML + ("prepare_xy", "make_fold_batches", "run_fold_batch", "fit_final_model",
                                       "combine")))
        mt, dt = self.tables(data)
        s, d, cells = four(ml, mt.df, dt.df, mt.features)
        print("\n  four cells, LODO: %s" % ", ".join("%s %.3f" % (k, cells[k]) for k in sorted(cells)), end="")
        for k, (lo, hi) in self.info["levels"].items():
            with self.subTest(cell=k):
                self.assertTrue(lo < cells[k] < hi, "%s %.4f outside %.4f..%.4f" % (k, cells[k], lo, hi))
        self.assertGreater(cells["str_str"], cells["die_str"])
        self.assertGreater(cells["die_die"], 0.6)
        self.assertEqual((s.cross.how, d.cross.how), ("aggregate", "apply"))
        for res, df, other in ((s, mt.df, dt.df), (d, dt.df, mt.df)):
            cfg = res.config
            prepared = ml.prepare_xy(df, mt.features, cfg)
            folds = []
            for batch in reversed(ml.make_fold_batches(prepared, cfg, 3, other=other)):
                folds.extend(ml.run_fold_batch(batch))
            b = ml.combine(prepared, cfg, folds, ml.fit_final_model(prepared, cfg), other=other)
            x = res.cross.predictions.sort_values("row")
            y = b.cross.predictions.sort_values("row")
            self.assertEqual(list(x["row"]), list(y["row"]))
            np.testing.assert_allclose(x["y_pred"].values, y["y_pred"].values, rtol=0, atol=1e-9)

    def test_E10_no_leakage_across_levels(self):
        data = S.need(DATA, *LEVEL_DATA)
        ml = S.need(ML, *LEVEL_ML)
        mt, dt = self.tables(data)
        rng = np.random.RandomState(12)
        die_p = dt.df.copy()
        ok = die_p["TEM"].notna().values
        die_p.loc[ok, "TEM"] = rng.permutation(die_p.loc[ok, "TEM"].values)
        _, _, c1 = four(ml, mt.df, die_p, mt.features, method="auto")
        str_p = mt.df.copy()
        ok = str_p["TEM"].notna().values
        str_p.loc[ok, "TEM"] = rng.permutation(str_p.loc[ok, "TEM"].values)
        _, _, c2 = four(ml, str_p, dt.df, mt.features, method="auto")
        print("\n  DIE targets permuted: die_die %.3f die_str %.3f; STR targets permuted: str_str %.3f str_die %.3f"
              % (c1["die_die"], c1["die_str"], c2["str_str"], c2["str_die"]), end="")
        self.assertLess(c1["die_die"], 0.2)
        self.assertLess(c1["die_str"], 0.2)
        self.assertLess(c2["str_str"], 0.2)
        self.assertLess(c2["str_die"], 0.2)

    def test_E11_two_dies(self):
        data = S.need(DATA, *(LEVEL_DATA + ("feature_points", "position_grid", "search_alignment")))
        ml = S.need(ML, *(LEVEL_ML + ("group_labels",)))
        df, _ = S.sem_frame(data, self.root, self.truth, files=S.former_files(self.truth, "LOT01_grid"))
        tem = S.tem_values(data, self.root, self.truth, "grid_row_2dies")
        res = S.search(data, df, tem)
        self.assertTrue(S.same_spec(res.best.spec, self.truth["tem_files"]["grid_row_2dies"]["expected"]))
        print("\n  grid_row_2dies: best %s R2 %.3f, chance %.3f" % (res.best.spec.label(), res.best.r2,
                                                                 res.best.r2_chance), end="")
        self.assertGreater(res.best.r2, res.best.r2_chance)
        mt = table(data, "real", "grid_row_2dies")
        parts = [partition(ml.group_labels(mt.df, s)) for s in ml.SCHEMES]
        self.assertTrue(parts[0] == parts[1] == parts[2], "LOFO, LODO and LOWO differ on two dies")
        self.assertTrue(any("2 dies with TEM" in w for w in mt.report["warnings"]), mt.report["warnings"])
        r = ml.run_validation(mt.df, mt.features, config(ml, "LODO"))
        self.assertEqual(r.n_groups, 2)
        dt = die_table(data, "real", "grid_row_2dies")
        for cfg, df_, other in ((config(ml, "LODO", "none", "DIE"), dt.df, None),
                                (config(ml, "LODO", "none", "DIE"), dt.df, mt.df)):
            with self.assertRaises(ml.MlError) as cm:
                ml.run_validation(df_, mt.features, cfg, other=other)
            self.assertIn("at least 3 dies with TEM", str(cm.exception))
            self.assertIn("has 2", str(cm.exception))
        print("\n  STR run on 2 dies: R2 %.3f; DIE refused: %s" % (r.metrics["r2"], cm.exception), end="")

    def test_E12_prediction(self):
        data = S.need(DATA, *(LEVEL_DATA + ("build_predict_table",)))
        ml = S.need(ML, *(LEVEL_ML + ("predict",)))
        mt, dt = self.tables(data)
        s, d, _ = four(ml, mt.df, dt.df, mt.features)
        df2, f2 = S.sem_frame(data, self.root, self.truth, files=S.former_files(self.truth, "LOT02_grid"))
        tem2 = S.tem_values(data, self.root, self.truth, "grid_row_lot02")
        spec2 = S.spec_of(data, self.truth["tem_files"]["grid_row_lot02"]["expected"])
        al = S.group_alignments(data, df2, f2, spec2)
        t0 = time.perf_counter()
        per_die = data.build_die_table(df2, f2, None)
        t1 = time.perf_counter()
        series = data.build_predict_table(df2, f2, al, positions="series", tem=tem2)
        t2 = time.perf_counter()
        whole, dt_whole, base = S.timed(data.build_predict_table, df2, f2, al, positions="all", tem=tem2)
        t3 = t2 + dt_whole
        print("\n  LOT02 prediction tables: per die %d rows (%.2f s), series %d (%.2f s), whole die %d (%.2f s)"
              % (len(per_die.df), t1 - t0, len(series.df), t2 - t1, len(whole.df), t3 - t2), end="")
        self.assertEqual(len(per_die.df), 50)
        self.assertEqual(len(series.df), 50 * 20)
        self.assertEqual(len(whole.df), 50 * 600)
        y_str = ml.predict(s.final_model, series.df)
        scored = series.df["TEM"].notna().values
        y = series.df["TEM"].values[scored]
        r2 = 1 - np.sum((y - y_str[scored]) ** 2) / np.sum((y - y.mean()) ** 2)
        n_dies = len(set(ml.die_keys(series.df[scored])))
        print("\n  STR model on LOT02 series: %d scored rows on %d dies, R2 %.3f" % (scored.sum(), n_dies, r2), end="")
        self.assertEqual(n_dies, 24)
        self.assertGreater(r2, 0.8)
        self.assertEqual(len(ml.predict(s.final_model, whole.df)), 30000)
        self.assertEqual(len(ml.predict(d.final_model, per_die.df)), 50)
        y_die = ml.predict(d.final_model, series.df)
        self.assertEqual(len(y_die), 1000)
        self.assertTrue(np.isfinite(y_die).all())
        # last, so a budget not shown on a loaded machine skips nothing else (E-38)
        S.check_budget(self, dt_whole, 3.0, "whole-die prediction table of 50 dies", base)


if __name__ == "__main__":
    unittest.main()
