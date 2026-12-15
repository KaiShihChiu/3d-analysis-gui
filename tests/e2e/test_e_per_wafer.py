"""Acceptance E18 to E21 (docs/spec/acceptance.md) on the `per_wafer` fixture, at the level of the
packages: `semlab.data` and `semlab.ml` driven directly, no window. The parts of these lines that live in
the application (the Care area box, the status card, the clipboard, the Output table, Cancel) wait for
W4-acceptance and the App test hook.

The fixture (tools/synth/per_wafer.py): 8 SEM csv of one wafer each over 3 lots, care areas 500 and 1000
spelled differently per file, TEM for 6 wafers (1, 2, 2, 3, 5, 8 dies) in one file per wafer, one wafer
cut further along the row, two wafers without TEM whose truth is in truth.json.
"""
import gc
import os
import re
import unittest

import numpy as np
import pandas as pd

from tests.e2e import _support as S

DATA = "semlab.data"
ML = "semlab.ml"
DATA_NAMES = ("Workspace", "ALL_SEM", "DataError", "sniff_tem_csv", "load_tem_csv", "add_local_coords",
              "location_groups", "feature_points", "position_grid", "search_alignment", "AlignmentSpec",
              "build_model_table", "build_die_table", "build_predict_table", "features_in_carearea")
ML_NAMES = ("ValidationConfig", "SelectionConfig", "run_validation", "predict", "predict_report")
CA, CA2 = "500", "1000"
_ST = {}


def _wkey(lot, wafer):
    return "%s|%s" % (lot, wafer)


class PerWafer(object):
    """The project every test of this file shares: the sem folder registered, the TEM dataset made from
    the six per-wafer files (appended; the two without wafer columns take the proposed wafer), the frames
    of both care areas from "All SEM csv". Built once per process."""

    def __init__(self, data, preset="per_wafer"):
        self.data = data
        self.root, self.truth = S.fixture(preset)
        self.path = os.path.join(S.tmpdir(), "ws")
        ws = self.ws = data.Workspace(self.path)
        self.source = ws.add_source(os.path.join(self.root, "sem"))
        ws.scan_source(self.source)
        sem = ws.sem_datasets()
        for i in sem["id"]:
            ws.summarise_sem(int(i))
        self.sem_ids = {n: int(i) for n, i in zip(sem["name"], sem["id"])}
        t = self.truth
        self.guesses = {}
        self.tem_id = None
        for key in t["wafer_order"]:
            e = t["wafers"][key]
            if not e["tem_file"]:
                continue
            info = t["tem_files"][os.path.basename(e["tem_file"])[:-4]]
            path = os.path.join(self.root, info["path"])
            sniff = data.sniff_tem_csv(path)
            mapping = sniff.mapping
            if not info["has_lot_wafer"]:
                guess, reason = ws.guess_tem_wafer(path)
                self.guesses[key] = (guess, reason)
                if guess:
                    mapping.default_lot, mapping.default_wafer = guess
            values = data.load_tem_csv(path, mapping)
            if self.tem_id is None:
                self.tem_id = ws.create_tem_dataset("per_wafer TEM", values, info["structures"], origin="file")
            else:
                ws.append_tem_values(self.tem_id, values)
        # D-45: the stored rows say W01 (the file's own cells); the collection names a wafer by its csv
        # (LOT01_W01), so TEM is read the product's way, through tem_for on "All SEM csv".
        self.stored = ws.tem_values(self.tem_id)
        self.tem = ws.tem_for(self.tem_id, collection_id=data.ALL_SEM)
        self.unmatched = list(self.tem.attrs.get("unmatched") or [])
        self.tables, self.frames = {}, {}
        for ca in (CA, CA2):
            tbl = ws.load_sem_collection(data.ALL_SEM, carearea=ca)
            df, _ = data.add_local_coords(tbl.df)
            self.tables[ca] = tbl
            self.frames[ca] = (df, data.features_in_carearea(df, list(tbl.features)))
        # truth.json's "LOT|W0n" -> the wafer as the collection names it, read off the frame by the csv
        df = self.frames[CA][0]
        by_src = {}
        for lot, waf, src in df[["LOTID", "WAFERID", "SOURCE"]].astype(str).drop_duplicates().itertuples(
                index=False, name=None):
            by_src.setdefault(src, set()).add((lot, waf))
        self.wafer_of_source = {s: sorted(w)[0] for s, w in by_src.items()}
        self.n_wafers_by_source = {s: len(w) for s, w in by_src.items()}
        self.ckeys = {k: "%s|%s" % self.wafer_of_source[os.path.splitext(os.path.basename(e["sem"]))[0]]
                      for k, e in t["wafers"].items()}

    def ckey(self, key):
        """truth.json's wafer key ("LOT01|W03") as the collection names it ("LOT01|LOT01_W03", D-45)."""
        return self.ckeys[key]

    def cwafer(self, key):
        return tuple(self.ckeys[key].split("|"))

    def spec(self, d):
        return S.spec_of(self.data, d)

    def struct_group(self, ca=CA):
        df, features = self.frames[ca]
        return [g for g in self.data.location_groups(df, features) if "GLR_FSW_L0" in g.features][0]

    def alignments(self, per_wafer=True, ca=CA):
        """(alignments, wafer_alignments) of the structure group: the series of truth.json for all
        wafers, and the shifted wafer's own series as its override (per_wafer)."""
        t = self.truth
        g = self.struct_group(ca)
        normal = [e for e in t["wafers"].values() if not e["shifted"]][0]["series"][ca]
        al = {g.key: self.spec(normal)}
        wal = {}
        if per_wafer:
            wal[self.cwafer(t["shifted_wafer"])] = {g.key: self.spec(t["wafers"][t["shifted_wafer"]]["series"][ca])}
        return al, wal

    def table(self, per_wafer=True):
        key = ("table", per_wafer)
        if key not in _ST:
            df, features = self.frames[CA]
            al, wal = self.alignments(per_wafer)
            _ST[key] = self.data.build_model_table(df, features, self.tem, al, wal)
        return _ST[key]


def project():
    data = S.need(DATA, *DATA_NAMES)
    if "project" not in _ST:
        _ST["project"] = PerWafer(data)
    return _ST["project"]


def config(ml, scheme="LOWO", method="none", level="STR"):
    return ml.ValidationConfig(scheme=scheme, selection=ml.SelectionConfig(method=method), level=level)


def ols(X, y):
    """Plain least squares with an intercept: (coef, se, intercept, se_intercept)."""
    A = np.column_stack([np.ones(len(X)), X])
    beta, *_ = np.linalg.lstsq(A, y, rcond=None)
    resid = y - A @ beta
    s2 = float(resid @ resid) / (len(y) - A.shape[1])
    cov = s2 * np.linalg.inv(A.T @ A)
    se = np.sqrt(np.diag(cov))
    return beta[1:], se[1:], beta[0], se[0]


def _num(a):
    return pd.to_numeric(pd.Series(a), errors="coerce").astype("float64").to_numpy()


class CareAreaTest(unittest.TestCase):
    """E20: care areas are never mixed (decision D-27), with the numeric spelling of D-29."""

    def test_E20_careareas_have_one_spelling_and_natural_order(self):
        p = project()
        self.assertEqual(p.ws.collection_careareas(p.data.ALL_SEM), [CA, CA2])
        for rel, e in sorted(p.truth["sem_files"].items()):
            tbl = p.data.load_sem_csv(os.path.join(p.root, rel))
            self.assertEqual(list(tbl.careareas), [CA, CA2], "%s written as %s" % (rel, e["carearea_spelling"]))
        for ca in (CA, CA2):
            df, _ = p.frames[ca]
            self.assertEqual(sorted(set(df["CAREAREA"].astype(str))), [ca])
            n = sum(e["n_rows_by_carearea"][ca] for e in p.truth["sem_files"].values())
            self.assertEqual(len(df), n)
        print("\n  care areas %s over 8 csv written as %s" % (
            p.ws.collection_careareas(p.data.ALL_SEM), sorted({tuple(e["carearea_spelling"].values())
                                                                for e in p.truth["sem_files"].values()})), end="")

    def test_E20_a_frame_of_both_careareas_is_refused_naming_them(self):
        p = project()
        data = p.data
        both = p.ws.load_sem_collection(data.ALL_SEM)
        df, _ = data.add_local_coords(both.df)
        features = list(both.features)
        al, wal = p.alignments()
        calls = {
            "search": lambda: S.search(data, df, p.tem),
            "build_model_table": lambda: data.build_model_table(df, features, p.tem, al, wal),
            "build_die_table": lambda: data.build_die_table(df, features, p.tem),
            "build_predict_table": lambda: data.build_predict_table(df, features, al, wal, tem=p.tem),
        }
        if hasattr(data, "suggest_main_feature"):
            calls["suggest_main_feature"] = lambda: data.suggest_main_feature(df, features, p.tem)
        calls["tem_coverage"] = lambda: p.ws.tem_coverage(p.tem_id, data.ALL_SEM)
        for what, call in sorted(calls.items()):
            with self.subTest(call=what):
                with self.assertRaises(data.DataError) as cm:
                    call()
                msg = str(cm.exception)
                self.assertIn(CA, msg)
                self.assertIn(CA2, msg)
        print("\n  %d calls refuse a frame of both care areas, e.g. %s" % (len(calls), msg[:110]), end="")

    def test_E20_an_alignment_belongs_to_its_carearea(self):
        p = project()
        data = p.data
        g5, g1 = p.struct_group(CA), p.struct_group(CA2)
        print("\n  structure group key %s under 500, %s under 1000" % (g5.key, g1.key), end="")
        res = S.search(data, p.frames[CA][0], p.tem)
        self.assertTrue(S.same_spec(res.best.spec, p.truth["checks"]["pooled@500"]["best_spec"]))
        p.ws.save_project_alignment(g5.key, res.best.spec, g5.features, score={"r2": float(res.best.r2)},
                                    source="user", carearea=CA, feature="GLR_FSW_L0")
        try:
            self.assertIn(g5.key, p.ws.project_alignments(carearea=CA))
            self.assertEqual(p.ws.project_alignments(carearea=CA2), {})
            pair, over = p.ws.collection_alignments(p.tem_id, data.ALL_SEM, carearea=CA2)
            self.assertEqual((pair, over), ({}, {}))
            groups = data.location_groups(*p.frames[CA2])
            self.assertEqual(data.resolve_alignments(groups, p.ws.project_alignments(carearea=CA2), pair), {})
            # aligning 1000 finds its own series (another row, reversed)
            res1 = S.search(data, p.frames[CA2][0], p.tem)
            want = p.truth["checks"]["pooled@1000"]["best_spec"]
            self.assertTrue(S.same_spec(res1.best.spec, want), "%s, truth %s" % (res1.best.spec, want))
            print("\n  500: %s R2 %.3f stored; 1000: nothing inherited, own search %s R2 %.3f" % (
                res.best.spec.label(), res.best.r2, res1.best.spec.label(), res1.best.r2), end="")
        finally:
            p.ws.delete_project_alignment(g5.key, carearea=CA)

    def test_E20_a_training_table_holds_nothing_of_the_other_carearea(self):
        p = project()
        mt = p.table()
        df5, _ = p.frames[CA]
        df1, _ = p.frames[CA2]
        for f in ("GLR_FSW_L0", "GLR_BSW_L0", "SITE_AVG_CD"):
            got = set(np.round(mt.df[f].dropna().to_numpy(), 6))
            own = set(np.round(df5[f].dropna().to_numpy(), 6))
            self.assertTrue(got <= own, "%s: %d values of the table are not values of care area 500"
                            % (f, len(got - own)))
        if "CAREAREA" in mt.df.columns:
            self.assertEqual(set(mt.df["CAREAREA"].astype(str)), {CA})
        self.assertEqual(len(mt.df), p.truth["n_tem_dies"] * 16)


class PerWaferTest(unittest.TestCase):
    """E18: one csv per wafer, trained on some wafers, applied to others (decision D-25)."""

    def test_E18_all_sem_csv_is_one_collection_of_eight_wafers(self):
        p = project()
        cols = p.ws.sem_collections()
        first = cols.iloc[0]
        self.assertEqual(int(first["id"]), p.data.ALL_SEM)
        self.assertEqual(int(first["n_members"]), 8)
        self.assertEqual(int(first["n_wafers"]), 8)
        df, features = p.frames[CA]
        wafers = sorted(set(zip(df["LOTID"].astype(str), df["WAFERID"].astype(str))))
        # D-45: the 8 wafers of truth.json, each named by its csv; the file's own wafer cell is WAFERID_CSV
        self.assertEqual(["%s|%s" % w for w in wafers], sorted(p.ckey(k) for k in p.truth["wafer_order"]))
        self.assertEqual(set(p.n_wafers_by_source.values()), {1})
        if "WAFERID_CSV" in df.columns:
            own = sorted(set(zip(df["LOTID"].astype(str), df["WAFERID_CSV"].astype(str))))
            self.assertEqual(["%s|%s" % w for w in own], sorted(p.truth["wafer_order"]))
        self.assertEqual(p.unmatched, [], "TEM dies tem_for matched to no wafer")
        self.assertEqual(sorted(features), sorted(p.truth["features"]))
        self.assertEqual(sorted(set(df["SOURCE"].astype(str))),
                         sorted(os.path.basename(r)[:-4] for r in p.truth["sem_files"]))
        print("\n  %s: %d members, %d wafers, %d rows in 500" % (
            first["name"], int(first["n_members"]), int(first["n_wafers"]), len(df)), end="")

    def test_E18_tem_from_six_files_covers_21_of_21_dies(self):
        p = project()
        t = p.truth
        for key, (guess, reason) in sorted(p.guesses.items()):
            self.assertEqual(guess, tuple(key.split("|")), reason)
        cov = p.ws.tem_coverage(p.tem_id, p.data.ALL_SEM, carearea=CA)
        n_tem = int(cov["n_tem_dies"].fillna(0).sum())
        n_matched = int(cov["n_matched"].fillna(0).sum())
        print("\n  proposed wafers %s; coverage in 500: %d of %d dies" % (
            {k: v[0] for k, v in p.guesses.items()}, n_matched, n_tem), end="")
        self.assertEqual((n_matched, n_tem), (t["n_tem_dies"], t["n_tem_dies"]))
        # the proposal declined: those dies have no wafer and none is matched by its die index alone
        data = p.data
        frames = []
        for key in sorted(p.guesses):
            info = t["tem_files"][key.replace("|", "_")]
            path = os.path.join(p.root, info["path"])
            frames.append(data.load_tem_csv(path, data.sniff_tem_csv(path).mapping))
        values = pd.concat(frames, ignore_index=True)
        tid = p.ws.create_tem_dataset("declined", values, t["tem_files"]["all_wafers"]["structures"], origin="file")
        try:
            cov2 = p.ws.tem_coverage(tid, data.ALL_SEM, carearea=CA)
            blank = cov2[(cov2["LOTID"].astype(str) == "") & (cov2["WAFERID"].astype(str) == "")]
            self.assertEqual(len(blank), 1, cov2.to_string())
            self.assertEqual(int(blank["n_matched"].iloc[0]), 0)
            self.assertIn("TEM has no lot or wafer", str(blank["note"].iloc[0]))
        finally:
            p.ws.delete_tem_dataset(tid)

    def test_E18_the_main_feature_is_suggested_and_stored_per_carearea(self):
        p = project()
        data = S.need(DATA, "suggest_main_feature")
        df, features = p.frames[CA]
        sug = data.suggest_main_feature(df, features, p.tem, top=None)
        print("\n  suggested: %s" % ", ".join("%s %.3f (margin %.3f)" % (r.feature, r.r2, r.margin)
                                             for r in sug.head(4).itertuples()), end="")
        self.assertEqual(str(sug["feature"].iloc[0]), p.truth["main_feature"])
        p.ws.set_main_feature(p.tem_id, p.truth["main_feature"], carearea=CA)
        try:
            self.assertEqual(p.ws.main_feature(p.tem_id, carearea=CA), p.truth["main_feature"])
            self.assertIsNone(p.ws.main_feature(p.tem_id, carearea=CA2))
        finally:
            p.ws.set_main_feature(p.tem_id, None, carearea=CA)

    def test_E18_alignment_per_wafer_and_pooled_finds_the_truth(self):
        p = project()
        data = p.data
        for ca in (CA, CA2):
            df, _ = p.frames[ca]
            points, grid = data.position_grid(data.feature_points(df, "GLR_FSW_L0"))
            pooled = data.search_alignment(points, p.tem, grid, feature="GLR_FSW_L0")
            with self.subTest(carearea=ca, wafer="pooled"):
                self.assertTrue(S.same_spec(pooled.best.spec, p.truth["checks"]["pooled@%s" % ca]["best_spec"]))
                self.assertAlmostEqual(pooled.best.r2, p.truth["checks"]["pooled@%s" % ca]["best_r2"], delta=0.02)
            line = ["pooled %s R2 %.3f" % (pooled.best.spec.label(), pooled.best.r2)]
            for key, e in sorted(p.truth["wafers"].items()):
                if not e["tem_file"]:
                    continue
                lot, wafer = p.cwafer(key)
                tw = p.tem[(p.tem["LOTID"].astype(str) == lot) & (p.tem["WAFERID"].astype(str) == wafer)]
                res = data.search_alignment(points, tw, grid, feature="GLR_FSW_L0")
                with self.subTest(carearea=ca, wafer=key):
                    self.assertIsNotNone(res.best, res.messages)
                    self.assertTrue(S.same_spec(res.best.spec, e["series"][ca]),
                                    "%s in %s: %s, truth %s" % (key, ca, res.best.spec, e["series"][ca]))
                    self.assertAlmostEqual(res.best.r2, p.truth["checks"]["%s@%s" % (key, ca)]["best_r2"],
                                           delta=0.02)
                line.append("%s %s %.3f" % (key, res.best.spec.label(), res.best.r2))
            print("\n  %s: %s" % (ca, "; ".join(line)), end="")

    def test_E18_training_table_and_lowo_recover_the_true_model(self):
        p = project()
        ml = S.need(ML, *ML_NAMES)
        t = p.truth
        mt = p.table()
        dies = set(zip(mt.df["LOTID"].astype(str), mt.df["WAFERID"].astype(str), mt.df["XINDEX"], mt.df["YINDEX"]))
        want = {p.cwafer(k) + (d[0], d[1]) for k, e in t["wafers"].items() for d in e.get("tem_dies", [])}
        self.assertEqual(dies, want)
        self.assertEqual(len(mt.df), t["n_tem_dies"] * 16)
        self.assertEqual(sorted(mt.features), sorted(t["features"]))
        enters = {f: g["enters"] for g in t["groups"].values() for f in g["features"]}
        self.assertEqual(mt.report["enters"], enters)
        res = ml.run_validation(mt.df, mt.features, config(ml))
        self.assertEqual(res.n_groups, 6)
        fm = res.final_model
        names = list(fm.features)
        self.assertEqual(sorted(names), sorted(t["features"]))
        rows = mt.df[names].notna().all(axis=1).to_numpy()
        X = mt.df.loc[rows, names].to_numpy(dtype=float)
        y = mt.df.loc[rows, "TEM"].to_numpy(dtype=float)
        b, se, b0, se0 = ols(X, y)
        lines = []
        for i, f in enumerate(names):
            true = t["model"]["coefficients"].get(f, 0.0)
            got = float(fm.coef[i])
            lines.append("%s %.3f (true %.3f, se %.3f)" % (f, got, true, se[i]))
            with self.subTest(feature=f):
                self.assertLess(abs(got - true), 4 * se[i] + 1e-6, "ridge %.4f, true %.4f, OLS %.4f +- %.4f"
                                % (got, true, b[i], se[i]))
        print("\n  LOWO 6 folds: R2 %.3f, RMSE %.3f (noise %.2f), per-wafer RMSE mean %.3f worst %.3f (%s); alpha %g"
              % (res.metrics["r2"], res.metrics["rmse"], t["model"]["noise"], res.metrics.get("rmse_fold_mean", np.nan),
                 res.metrics.get("rmse_fold_max", np.nan), getattr(res, "worst_group", None), fm.alpha), end="")
        print("\n  coefficients: " + "; ".join(lines), end="")
        self.assertLess(abs(fm.intercept - t["model"]["intercept"]), 4 * se0 + 1e-6)
        self.assertLess(res.metrics["rmse"], 1.5 * t["model"]["noise"])

    def test_E18_the_shifted_wafer_is_the_worst_without_its_own_alignment(self):
        p = project()
        ml = S.need(ML, *ML_NAMES)
        mt = p.table(per_wafer=False)
        res = ml.run_validation(mt.df, mt.features, config(ml))
        folds = res.folds.set_index("group")["rmse"].to_dict()
        print("\n  project alignment only: per-wafer RMSE %s; worst %s" % (
            ", ".join("%s %.2f" % kv for kv in sorted(folds.items())), getattr(res, "worst_group", None)), end="")
        self.assertEqual(getattr(res, "worst_group", None), p.ckey(p.truth["shifted_wafer"]))

    def test_E18_die_level_has_the_21_dies(self):
        p = project()
        df, features = p.frames[CA]
        dt = p.data.build_die_table(df, features, p.tem)
        self.assertEqual(int(dt.df["TEM"].notna().sum()), p.truth["n_tem_dies"])
        self.assertEqual(len(dt.df), 8 * p.truth["geometry"]["n_dies_per_wafer"])

    def test_E18_no_leakage_with_tem_permuted(self):
        p = project()
        ml = S.need(ML, *ML_NAMES)
        mt = p.table()
        df = mt.df.copy()
        ok = df["TEM"].notna().to_numpy()
        df.loc[ok, "TEM"] = np.random.RandomState(18).permutation(df.loc[ok, "TEM"].to_numpy())
        res = ml.run_validation(df, mt.features, config(ml, method="auto"))
        print("\n  TEM permuted over the rows of the 6 wafers: LOWO R2 %.3f" % res.metrics["r2"], end="")
        self.assertLess(res.metrics["r2"], 0.2)

    def _predict(self, p, ml, model):
        df, features = p.frames[CA]
        al, wal = p.alignments()
        pt = p.data.build_predict_table(df, features, al, wal, positions="series", tem=p.tem)
        out = pt.df.copy()
        out["TEM_PRED"] = ml.predict(model, out)
        rep = ml.predict_report(model, out)
        out["SEEN"] = np.asarray(rep["seen"])
        return out, rep

    def test_E18_prediction_on_unseen_wafers_is_scored_against_the_truth(self):
        p = project()
        ml = S.need(ML, *ML_NAMES)
        t = p.truth
        mt = p.table()
        res = ml.run_validation(mt.df, mt.features, config(ml))
        out, rep = self._predict(p, ml, res.final_model)
        where = rep["where"]
        kinds = {_wkey(r.LOTID, r.WAFERID): r.kind for r in where.itertuples()}
        self.assertEqual(sorted(k for k, v in kinds.items() if v == "unseen"),
                         sorted(p.ckey(k) for k in t["unseen_wafers"]))
        self.assertEqual(sum(v == "trained" for v in kinds.values()), 6)
        wk = (out["LOTID"].astype(str) + "|" + out["WAFERID"].astype(str)).to_numpy()
        for key in t["unseen_wafers"]:
            mine = out[wk == p.ckey(key)]
            self.assertEqual(set(mine["SEEN"]), {"new"})
            e = t["wafers"][key]
            first = e["series"][CA]["offset"]
            err = []
            for r in mine.itertuples():
                col = int(r.ORD) + first
                if 0 <= col < 20:
                    err.append(r.TEM_PRED - e["truth_by_col"]["%d,%d" % (r.XINDEX, r.YINDEX)][col])
            err = np.asarray(err)
            rmse = float(np.sqrt(np.mean(err ** 2)))
            outside = float(where[(where.LOTID.astype(str) + "|" + where.WAFERID.astype(str)) == p.ckey(key)]
                            ["outside"].iloc[0])
            print("\n  unseen %s (feature shift %s): %d cells scored, RMSE %.3f against the noiseless truth, "
                  "outside the training range %.1f %%" % (key, e["feature_shift"] or "none", len(err), rmse,
                                                          100 * outside), end="")
            self.assertEqual(len(err), 50 * 20)
            self.assertLess(rmse, t["model"]["noise"])
        # the batch-shifted wafer is the one flagged outside the training range
        share = {k: float(o) for k, o in zip(where.LOTID.astype(str) + "|" + where.WAFERID.astype(str), where["outside"])}
        shifted = [k for k in t["unseen_wafers"] if t["wafers"][k]["feature_shift"]][0]
        self.assertEqual(max(share, key=share.get), p.ckey(shifted))
        seen = set(out.loc[out["TEM"].notna(), "SEEN"])
        self.assertEqual(seen, {"train"})

    def test_E18_a_wafer_left_out_of_training_is_scored_as_unseen(self):
        p = project()
        ml = S.need(ML, *ML_NAMES)
        t = p.truth
        mt = p.table()
        left_t = "LOT01|W03"
        left = p.ckey(left_t)
        wk = (mt.df["LOTID"].astype(str) + "|" + mt.df["WAFERID"].astype(str)).to_numpy()
        sub = mt.df[wk != left].reset_index(drop=True)
        res = ml.run_validation(sub, mt.features, config(ml))
        self.assertEqual(res.n_groups, 5)
        out, rep = self._predict(p, ml, res.final_model)
        kinds = {_wkey(r.LOTID, r.WAFERID): r.kind for r in rep["where"].itertuples()}
        self.assertEqual(sum(v == "trained" for v in kinds.values()), 5)
        self.assertEqual(sorted(k for k, v in kinds.items() if v == "unseen"),
                         sorted([p.ckey(k) for k in t["unseen_wafers"]] + [left]))
        okw = (out["LOTID"].astype(str) + "|" + out["WAFERID"].astype(str)).to_numpy() == left
        scored = out[okw & out["TEM"].notna().to_numpy()]
        self.assertEqual(set(scored["SEEN"]), {"new"})
        rmse = float(np.sqrt(np.mean((scored["TEM_PRED"] - scored["TEM"]) ** 2)))
        print("\n  %s left out: %d TEM values scored as unseen, RMSE %.3f (noise %.2f)" % (
            left, len(scored), rmse, t["model"]["noise"]), end="")
        self.assertEqual(len(scored), 16 * t["wafers"][left_t]["n_tem_dies"])
        self.assertLess(rmse, 2 * t["model"]["noise"])

    def test_E18_budgets_collection_and_training_table(self):
        p = project()
        data = p.data
        p.ws.load_sem_collection(data.ALL_SEM, carearea=CA)                # warm
        tbl, dt, base = S.timed(p.ws.load_sem_collection, data.ALL_SEM, carearea=CA)
        df, features = p.frames[CA]
        al, wal = p.alignments()
        # E-153: 0.81 to 0.92 s measured (median 0.83 s of 5 on a quiet baseline, CPU 6-20 %, lateness 15 ms);
        # the 1 s budget stands. The median of 3 (gc before each) keeps one slow sample from deciding.
        samples, base2 = [], []
        for _ in range(3):
            gc.collect()
            _, s, b = S.timed(data.build_model_table, df, features, p.tem, al, wal)
            samples.append(s)
            base2 += b
        dt2 = float(np.median(samples))
        print("\n  STR training table samples: %s s" % ", ".join("%.3f" % s for s in samples), end="")
        with self.subTest(budget="collection"):
            S.check_budget(self, dt, 1.0, "collection of 8 csv from warm caches", base)
        with self.subTest(budget="training table"):
            S.check_budget(self, dt2, 1.0, "STR training table of 21 dies (median of 3)", base2)


class InferenceOutputTest(unittest.TestCase):
    """E21: the inference output (decision D-28), on "All SEM csv" with the E18 model."""

    def output(self):
        if "inference" not in _ST:
            p = project()
            ml = S.need(ML, *ML_NAMES)
            data = S.need(DATA, "inference_output", "write_inference_csv")
            mt = p.table()
            res = ml.run_validation(mt.df, mt.features, config(ml))
            out, _ = PerWaferTest._predict(None, p, ml, res.final_model)
            al, wal = p.alignments()
            frame, dt, base = S.timed(data.inference_output, p.tables[CA], out, tem=p.tem, alignments=al,
                                      wafer_alignments=wal, extra={"MODEL": "per_wafer v1", "LEVEL": "STR"},
                                      carearea=CA)
            folder = os.path.join(S.tmpdir(), "pred")
            paths, dt2, base2 = S.timed(data.write_inference_csv, frame, folder, split="source")
            _ST["inference"] = (frame, paths, folder, dt + dt2, base + base2)
        return _ST["inference"]

    def test_E21_one_row_per_csv_row_with_the_files_own_columns(self):
        p = project()
        frame, _, _, _, _ = self.output()
        feats = set(p.truth["features"])
        self.assertFalse(feats & set(frame.columns), "feature columns in the output")
        src = frame["SOURCE"].astype(str)
        for rel, e in sorted(p.truth["sem_files"].items()):
            name = os.path.basename(rel)[:-4]
            block = frame[(src == name).to_numpy()].reset_index(drop=True)
            with self.subTest(csv=name):
                self.assertEqual(len(block), e["n_rows_by_carearea"][CA])
        # cell by cell for three files, each with another spelling of the care area
        for rel in sorted(p.truth["sem_files"])[:3]:
            name = os.path.basename(rel)[:-4]
            raw = pd.read_csv(os.path.join(p.root, rel), dtype=str, keep_default_na=False)
            raw = raw[raw["CAREAREA"] == p.truth["sem_files"][rel]["carearea_spelling"][CA]].reset_index(drop=True)
            block = frame[(src == name).to_numpy()].reset_index(drop=True)
            # NOTE (text on a few rows, none in the first 50) is held by test_E21_a_text_column_empty_at_first_is_kept
            cols = [c for c in raw.columns if c not in feats and c != "NOTE"]
            for c in cols:
                with self.subTest(csv=name, column=c):
                    self.assertIn(c, block.columns, "builder-data: the file's column %s is not in the output" % c)
                    got = block[c].astype(str).to_numpy()
                    bad = np.flatnonzero(got != raw[c].to_numpy())
                    self.assertEqual(len(bad), 0, "%d cells differ, first row %s: %r against the file's %r"
                                     % (len(bad), bad[:1], got[bad[0]] if len(bad) else None,
                                        raw[c].iloc[bad[0]] if len(bad) else None))
        print("\n  %d rows, %d columns; the file's columns kept: %s" % (
            len(frame), frame.shape[1], ", ".join(cols)), end="")

    def test_E21_a_text_column_empty_at_first_is_kept(self):
        """`NOTE` is text ("re-measured, tilt 2°") on a few rows and empty on the first 50. The load decides
        a column's role over the whole file (D-33, contracts 1.2), so NOTE is a column of the file, and
        the inference output carries its text (E21 / D-28). Was an expected failure until builder-data's
        fix (inbox E-136, E-146)."""
        p = project()
        frame, _, _, _, _ = self.output()
        self.assertNotIn("NOTE", p.tables[CA].features, "builder-data: NOTE (text) was taken as a feature")
        rel = sorted(p.truth["sem_files"])[0]
        raw = pd.read_csv(os.path.join(p.root, rel), dtype=str, keep_default_na=False)
        raw = raw[raw["CAREAREA"] == p.truth["sem_files"][rel]["carearea_spelling"][CA]].reset_index(drop=True)
        block = frame[(frame["SOURCE"].astype(str) == os.path.basename(rel)[:-4]).to_numpy()]
        self.assertIn("NOTE", block.columns, "builder-data: the file's text column NOTE is not in the output")
        self.assertEqual(list(block["NOTE"].astype(str)), list(raw["NOTE"]))

    def test_E21_predictions_for_every_die_and_tem_only_where_the_die_has_it(self):
        p = project()
        t = p.truth
        frame, _, _, _, _ = self.output()
        # the output keeps the file's own LOTID and WAFERID (contracts 1.8, "A _pred.csv keeps the csv's own
        # cells"); the TEM keys name the wafer as the collection does: one csv is one wafer, so by SOURCE
        src = frame["SOURCE"].astype(str)
        wafer = src.map(lambda s: "%s|%s" % p.wafer_of_source[s])
        die = (wafer + "|" + frame["XINDEX"].astype(str) + "|" + frame["YINDEX"].astype(str)).to_numpy()
        own = (frame["LOTID"].astype(str) + "|" + frame["WAFERID"].astype(str)).to_numpy()
        truth_of = {os.path.splitext(os.path.basename(e["sem"]))[0]: k for k, e in t["wafers"].items()}
        self.assertTrue((own == src.map(truth_of).to_numpy()).all(), "a _pred row's LOTID|WAFERID is not its file's")
        self.assertEqual(len(set(die)), 8 * 50)
        self.assertTrue(frame["TEM_PRED_DIE"].notna().all(), "TEM_PRED_DIE empty on some rows")
        with_pred = set(die[frame["TEM_PRED"].notna().to_numpy()])
        self.assertEqual(len(with_pred), 8 * 50, "dies without any TEM_PRED: %d" % (400 - len(with_pred)))
        tem = p.tem
        tdie = tem.groupby(["LOTID", "WAFERID", "XINDEX", "YINDEX"], observed=True)["TEM"].mean()
        want = {"%s|%s|%d|%d" % k: v for k, v in tdie.items()}
        has = frame["TEM_DIE"].notna().to_numpy()
        self.assertEqual(set(die[has]), set(want))
        self.assertEqual(len(set(die) - set(want)), t["n_dies_without_tem"])
        got = frame.loc[has, "TEM_DIE"].to_numpy(dtype=float)
        exp = np.array([want[d] for d in die[has]])
        self.assertLess(float(np.max(np.abs(got - exp))), 1e-9)
        has_t = frame["TEM"].notna().to_numpy()
        self.assertTrue(set(die[has_t]) <= set(want))
        tv = {("%s|%s|%d|%d" % (a, b, c, d), s): v for a, b, c, d, s, v in
              tem[["LOTID", "WAFERID", "XINDEX", "YINDEX", "STRUCTURE", "TEM"]].itertuples(index=False, name=None)}
        diffs = [abs(v - tv[(d, s)]) for d, s, v in zip(die[has_t], frame.loc[has_t, "STRUCTURE"].astype(str),
                                                         frame.loc[has_t, "TEM"].to_numpy(dtype=float))]
        self.assertEqual(len(diffs), len(tem), "TEM rows in the output %d, TEM values %d" % (len(diffs), len(tem)))
        self.assertLess(max(diffs), 1e-9)
        for c in ("SEEN", "SOURCE", "MODEL"):
            with self.subTest(column=c):
                self.assertTrue((frame[c].astype(str) != "").all(), "%s empty on some rows" % c)
        print("\n  TEM_PRED on %d dies, TEM_DIE on %d dies, TEM on %d rows; SEEN %s" % (
            len(with_pred), len(set(die[has])), int(has_t.sum()),
            dict(pd.Series(frame["SEEN"]).value_counts())), end="")

    def test_E21_the_written_files_read_back_the_same(self):
        p = project()
        frame, paths, folder, dt, base = self.output()
        names = sorted(os.path.basename(r)[:-4] for r in p.truth["sem_files"])
        self.assertEqual(sorted(os.path.basename(x) for x in paths), ["%s_pred.csv" % n for n in names])
        src = frame["SOURCE"].astype(str)
        for path in paths:
            name = os.path.basename(path)[:-len("_pred.csv")]
            block = frame[(src == name).to_numpy()].reset_index(drop=True)
            back = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
            with self.subTest(file=name):
                self.assertEqual(list(back.columns), list(block.columns))
                self.assertEqual(len(back), len(block))
                for c in block.columns:
                    col = block[c]
                    if pd.api.types.is_numeric_dtype(col) and not pd.api.types.is_bool_dtype(col):
                        a, b = _num(col), _num(back[c].replace("", np.nan))
                        same = (np.isnan(a) == np.isnan(b)).all() and np.allclose(a[~np.isnan(a)], b[~np.isnan(b)],
                                                                                    rtol=0, atol=1e-9)
                        self.assertTrue(same, "column %s differs after reading back" % c)
                    else:
                        self.assertTrue((col.fillna("").astype(str).to_numpy() == back[c].to_numpy()).all(),
                                        "column %s differs after reading back" % c)
                    self.assertFalse((back[c] == "-999").any(), "-999 written in %s" % c)
        S.check_budget(self, dt, 15.0, "inference output of 8 csv built and written", base)


class RegistryTest(unittest.TestCase):
    """E19: model registry, history and formula (decision D-26), on the E18 run."""

    def test_E19_registry_history_and_formula(self):
        p = project()
        ml = S.need(ML, *(ML_NAMES + ("ExperimentStore", "ModelRegistry", "evaluate_formula", "MlError")))
        t = p.truth
        mt = p.table()
        store = ml.ExperimentStore(p.ws.db_path, p.ws.root)
        reg = ml.ModelRegistry(p.ws.db_path, p.ws.root)
        try:
            res1 = ml.run_validation(mt.df, mt.features, config(ml))
            exp1 = store.save("per_wafer, 6 wafers", res1, data={"carearea": CA, "tem_dataset_id": p.tem_id})
            v1 = reg.register(exp1, "per_wafer model")
            self.assertEqual((v1.version, v1.stage), (1, "candidate"))
            left = p.ckey("LOT01|W03")
            wk = (mt.df["LOTID"].astype(str) + "|" + mt.df["WAFERID"].astype(str)).to_numpy()
            sub = mt.df[wk != left].reset_index(drop=True)
            feats2 = [f for f in mt.features if f not in ("OVL_X", "OVL_Y")]
            res2 = ml.run_validation(sub, feats2, config(ml))
            exp2 = store.save("per_wafer, 5 wafers", res2, data={"carearea": CA, "tem_dataset_id": p.tem_id})
            v2 = reg.register(exp2, "per_wafer model")
            self.assertEqual(v2.version, 2)
            reg.set_stage("per_wafer model", 1, "in_use")
            reg.set_stage("per_wafer model", 2, "in_use")
            vs = reg.versions("per_wafer model").set_index("version")
            self.assertEqual(vs.loc[2, "stage"], "in_use")
            self.assertEqual(vs.loc[1, "stage"], "archived")
            self.assertEqual(int((vs["stage"] == "in_use").sum()), 1)
            self.assertEqual(set(vs["carearea"].astype(str)), {CA})
            self.assertEqual(reg.get("per_wafer model").carearea, CA)
            hist = reg.history("per_wafer model")
            events = list(hist["event"])[::-1]                         # newest first -> in order
            self.assertEqual(events[:4], ["registered", "registered", "stage", "stage"], hist.to_string())
            d = reg.diff("per_wafer model", 2)
            print("\n  diff v2 against v1: wafers removed %s, features removed %s" % (
                d.get("wafers_removed"), d.get("features_removed")), end="")
            self.assertEqual(sorted(d.get("features_removed", [])), ["OVL_X", "OVL_Y"])
            self.assertIn(tuple(left.split("|")), [tuple(w) for w in d.get("wafers_removed", [])])

            # the formula of the model in use equals predict to 1e-9; 6 digits within 1e-4 of the range
            model = reg.final_model("per_wafer model")
            np.testing.assert_allclose(model.coef, res2.final_model.coef, rtol=0, atol=1e-12)
            rows = mt.df[list(model.features)].notna().all(axis=1).to_numpy()
            df = mt.df.loc[rows].reset_index(drop=True)
            want = np.asarray(ml.predict(model, df), dtype=float)
            span = float(df["TEM"].max() - df["TEM"].min())
            for style in ("text", "python"):
                text = reg.formula("per_wafer model", style=style)
                with self.subTest(style=style):
                    got = np.asarray(ml.evaluate_formula(text, df), dtype=float)
                    self.assertLess(float(np.max(np.abs(got - want))), 1e-9)
                    self.assertNotIn("+ -", text)
                    six = np.asarray(ml.evaluate_formula(reg.formula("per_wafer model", style=style, digits=6), df))
                    self.assertLess(float(np.max(np.abs(six - want))), 1e-4 * span)
                    if style == "text":
                        notes = [ln for ln in text.splitlines() if ln.lstrip().startswith("#")]
                        self.assertTrue(any(CA in ln and "CAREAREA" in ln.upper() for ln in notes),
                                        "no note names care area %s:\n%s" % (CA, "\n".join(notes)))
            excel = reg.formula("per_wafer model", style="excel")
            self.assertNotIn("+ -", excel)
            got = excel_value(excel, df)
            self.assertLess(float(np.max(np.abs(got - want))), 1e-9)
            print("\n  formula (text, python, excel) equal predict to 1e-9 on %d rows; text:\n%s" % (
                len(df), "\n".join("    " + ln for ln in reg.formula("per_wafer model").splitlines()[:14])), end="")

            # the history outlives the experiment: version 1 still predicts
            store.delete(exp1)
            self.assertIsNone(reg.get("per_wafer model", 1).experiment_id)
            m1 = reg.final_model("per_wafer model", 1)
            np.testing.assert_allclose(np.asarray(ml.predict(m1, df)), np.asarray(ml.predict(res1.final_model, df)),
                                       rtol=0, atol=1e-9)
        finally:
            reg.close()
            store.close()
        # reopened: the models, their stages and the history are there
        reg = ml.ModelRegistry(p.ws.db_path, p.ws.root)
        try:
            vs = reg.versions("per_wafer model").set_index("version")
            self.assertEqual((vs.loc[1, "stage"], vs.loc[2, "stage"]), ("archived", "in_use"))
            self.assertGreaterEqual(len(reg.history("per_wafer model")), 4)
        finally:
            reg.close()


_EXCEL_TERM = re.compile(r"([+-])\s*([0-9.eE+-]+)\s*\*\s*\[@\[(.+?)\]\]")


def excel_value(text, df):
    """Read an Excel formula of the form `=b0 + b1*[@[NAME]] - b2*[@[NAME]] ...` back (plain names)."""
    body = text.strip()
    if body.startswith("="):
        body = body[1:]
    m = re.match(r"\s*([+-]?\s*[0-9.eE+-]+?)\s*(?=[+-]\s*[0-9.]|$)", body)
    if not m:
        raise AssertionError("no intercept in %r" % text[:80])
    out = np.full(len(df), float(m.group(1).replace(" ", "")))
    rest = body[m.end():]
    n = 0
    for sign, num, name in _EXCEL_TERM.findall(rest):
        out = out + (-1.0 if sign == "-" else 1.0) * float(num) * df[name].to_numpy(dtype=float)
        n += 1
    if n == 0:
        raise AssertionError("no term read back from %r" % text[:120])
    return out


if __name__ == "__main__":
    unittest.main()
