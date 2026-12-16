"""Acceptance D14 and E27 (and the package half of E28) on the `by_dataset` fixture, at the level of the
packages (contracts 1.4, 1.5 point 10, 1.8; decisions D-41 to D-46). The window halves (the dialog's csv
pick, Assign to csv..., "A wafer is:", the top bar's Rows, D-48) are in tests/e2e/test_w_by_dataset.py (W5-qa-d45,
W6-qa-scope-rows).

The fixture (tools/synth/by_dataset.py): 6 csv W01_LE ... W06_LE that all say LOT01/W01 on the same 16 dies,
TEM on 6, 5, 4, 4, 3 and 3 dies written three ways (a Dataset column with one unknown name; one die-and-T
file per csv; lot and wafer only), RECIPE A/B per die and TOOL per csv.

A call builder-data has not built yet skips the test with its name (`S.need_call`); once the call is there,
a wrong answer fails.
"""
import os
import unittest

import numpy as np
import pandas as pd

from tests.e2e import _support as S

DATA = "semlab.data"
ML = "semlab.ml"
DATA_NAMES = ("Workspace", "ALL_SEM", "sniff_tem_csv", "load_tem_csv", "add_local_coords", "location_groups",
              "feature_points", "position_grid", "search_alignment", "AlignmentSpec", "build_model_table",
              "features_in_carearea", "resolve_alignments", "TemMapping", "DataError")
ML_NAMES = ("ValidationConfig", "SelectionConfig", "run_validation", "group_labels")
CA, CA2 = "500", "1000"
_ST = {}


def _data():
    data = S.need(DATA, *DATA_NAMES)
    for name, params in (("create_sem_collection", ("wafer_by",)), ("tem_for", ()), ("assign_tem", ()),
                         ("tem_coverage", ())):
        S.need_call(data.Workspace, name, *params)
    if not hasattr(data.TemMapping(), "default_dataset"):
        S._skip("needs semlab.data.TemMapping.default_dataset: not there yet")
    return data


class Project(object):
    """One workspace with the 6 csv of `sem/` registered and a collection of them made with no choice
    touched; TEM datasets are made by the tests and deleted after."""

    def __init__(self, data, preset="by_dataset"):
        self.data = data
        self.root, self.truth = S.fixture(preset)
        self.path = os.path.join(S.tmpdir(), "ws")
        ws = self.ws = data.Workspace(self.path)
        ws.scan_source(ws.add_source(os.path.join(self.root, "sem")))
        sem = ws.sem_datasets()
        for i in sem["id"]:
            ws.summarise_sem(int(i))
        self.ids = {str(n): int(i) for n, i in zip(sem["name"], sem["id"])}
        self.names = sorted(self.ids)
        self.cid = ws.create_sem_collection(preset, [self.ids[n] for n in self.names])
        self._frames = {}

    def frame(self, ca=CA, cid=None):
        key = (ca, cid)
        if key not in self._frames:
            tbl = self.ws.load_sem_collection(self.cid if cid is None else cid, carearea=ca)
            df, _ = self.data.add_local_coords(tbl.df)
            self._frames[key] = (tbl, df, self.data.features_in_carearea(df, list(tbl.features)))
        return self._frames[key]

    def values(self, rel, default_dataset=None, no_lot_wafer=False):
        path = os.path.join(self.root, rel)
        sniff = self.data.sniff_tem_csv(path)
        if sniff.mapping is None:
            raise AssertionError("%s: no mapping guessed (%s)" % (rel, sniff.reason))
        m = sniff.mapping
        if no_lot_wafer:
            m.lot, m.wafer = None, None
        if default_dataset is not None:
            m.default_dataset = default_dataset
        return self.data.load_tem_csv(path, m), sniff

    def tem(self, name, frames, structures):
        tid = self.ws.create_tem_dataset(name, frames[0], structures, origin="file")
        for v in frames[1:]:
            self.ws.append_tem_values(tid, v)
        return tid

    def struct_group(self, ca=CA, cid=None):
        _, df, features = self.frame(ca, cid)
        return [g for g in self.data.location_groups(df, features) if "GLR_FSW_L0" in g.features][0]


def project():
    data = _data()
    if "p" not in _ST:
        _ST["p"] = Project(data)
    return _ST["p"]


def per_wafer_project():
    data = _data()
    if "pw" not in _ST:
        _ST["pw"] = Project(data, "per_wafer")
    return _ST["pw"]


def coverage_by_csv(cov):
    """name of the csv -> (n_tem_dies, n_matched), from the rows matched to a csv (SOURCE)."""
    out = {}
    for r in cov.itertuples():
        if str(r.SOURCE):
            out[str(r.SOURCE)] = (int(r.n_tem_dies), int(r.n_matched))
    return out


class TemNamesItsCsvTest(unittest.TestCase):
    """D14: TEM names its csv (D-42), or is assigned to one (D-46); after that, one flow."""

    def test_D14_a_dataset_column_is_matched_csv_by_csv(self):
        p = project()
        t = p.truth
        info = t["tem_files"]["with_dataset"]
        values, sniff = p.values(info["path"])
        self.assertEqual(sniff.mapping.dataset, info["dataset_column"], sniff.reason)
        self.assertIn("DATASET", values.columns)
        tid = p.tem("with_dataset", [values], info["structures"])
        try:
            cov = p.ws.tem_coverage(tid, p.cid, carearea=CA)
            got = coverage_by_csv(cov)
            want = {n: (k, k) for n, k in info["matched_dies_by_csv"].items()}
            print("\n  coverage by csv %s" % got, end="")
            self.assertEqual(got, want, cov.to_string())
            # each csv's row is its own wafer, named by the csv
            for r in cov.itertuples():
                if str(r.SOURCE):
                    self.assertEqual(str(r.WAFERID), str(r.SOURCE))
            bad = cov[cov["note"].astype(str).str.contains(info["unknown_csv"], regex=False)]
            self.assertEqual(len(bad), 1, cov.to_string())
            self.assertEqual(int(bad["n_matched"].iloc[0]), 0)
            self.assertEqual(int(bad["n_tem_dies"].iloc[0]), len(info["unknown_dies"]))
            print("\n  the unknown name: %s" % bad["note"].iloc[0], end="")
            tf = p.ws.tem_for(tid, collection_id=p.cid)
            self.assertEqual({str(k): int(v) for k, v in tf.groupby("WAFERID").size().items()},
                             info["matched_values_by_csv"])
            self.assertEqual(set(tf["LOTID"].astype(str)), {t["lot"]})
            um = tf.attrs.get("unmatched", [])
            self.assertEqual(sorted((int(u[3]), int(u[4])) for u in um),
                             sorted(tuple(d) for d in info["unknown_dies"]), um)
            self.assertTrue(all(info["unknown_csv"] in str(u[0]) for u in um), um)
        finally:
            p.ws.delete_tem_dataset(tid)

    def test_D14_an_assigned_file_is_matched_to_its_csv_only_and_assign_moves_it(self):
        p = project()
        t = p.truth
        a, b, c = p.names[0], p.names[1], p.names[2]
        fa, fb = t["tem_files"]["per_csv/%s_tem" % a], t["tem_files"]["per_csv/%s_tem" % b]
        va, _ = p.values(fa["path"], default_dataset=a)
        self.assertEqual(set(va["DATASET"].astype(str)), {a})
        tid = p.tem("assigned", [va], fa["structures"])
        try:
            got = coverage_by_csv(p.ws.tem_coverage(tid, p.cid, carearea=CA))
            self.assertEqual(got[a], (fa["n_dies"], fa["n_dies"]))
            self.assertEqual({n: v for n, v in got.items() if n != a}, {n: (0, 0) for n in p.names if n != a})
            vb, _ = p.values(fb["path"], default_dataset=b)
            p.ws.append_tem_values(tid, vb)
            got = coverage_by_csv(p.ws.tem_coverage(tid, p.cid, carearea=CA))
            self.assertEqual((got[a], got[b]), ((fa["n_dies"],) * 2, (fb["n_dies"],) * 2))
            self.assertEqual(sum(v[0] for v in got.values()), fa["n_dies"] + fb["n_dies"])
            n = p.ws.assign_tem(tid, p.ids[c], rows=pd.DataFrame({"DATASET": [a]}))
            self.assertEqual(n, fa["n_values"])
            got = coverage_by_csv(p.ws.tem_coverage(tid, p.cid, carearea=CA))
            print("\n  %s's file assigned to %s, %s's to %s; %s's moved to %s (%d rows): coverage %s" % (
                a, a, b, b, a, c, n, got), end="")
            self.assertEqual((got[a], got[b], got[c]), ((0, 0), (fb["n_dies"],) * 2, (fa["n_dies"],) * 2))
            one = p.ws.tem_for(tid, dataset_id=p.ids[c])
            self.assertEqual(len(one), fa["n_values"])
            self.assertEqual(sorted(set(zip(one["XINDEX"], one["YINDEX"]))), sorted(tuple(d) for d in fa["dies"]))
            self.assertEqual(len(p.ws.tem_for(tid, dataset_id=p.ids[a])), 0)
        finally:
            p.ws.delete_tem_dataset(tid)

    def test_D14_lot_and_wafer_alone_match_nothing_when_every_csv_says_them(self):
        p = project()
        t = p.truth
        info = t["tem_files"]["lot_wafer"]
        values, _ = p.values(info["path"])
        tid = p.tem("lot_wafer", [values], t["tem_files"]["with_dataset"]["structures"])
        try:
            cov = p.ws.tem_coverage(tid, p.cid, carearea=CA)
            self.assertEqual(int(cov["n_matched"].sum()), info["matched_by_dataset"], cov.to_string())
            notes = " | ".join(cov["note"].astype(str))
            # E-364 ruling: the note names the csv ("lot LOT01 wafer W01 is in 2 csv: LOT01_grid, LOT01_line")
            self.assertIn("is in %d csv: %s" % (info["n_csv_saying_lot_wafer"], ", ".join(sorted(t["csv_names"]))),
                          notes)
            tf = p.ws.tem_for(tid, collection_id=p.cid)
            self.assertEqual(len(tf), 0)
            self.assertEqual(len(tf.attrs["unmatched"]), info["n_distinct_dies"])
            print("\n  lot and wafer only, one csv per wafer: %d matched; note: %s" % (
                int(cov["n_matched"].sum()), notes[:120]), end="")
        finally:
            p.ws.delete_tem_dataset(tid)

    def test_D14_after_assignment_the_alignment_is_the_same_flow(self):
        p = project()
        data = p.data
        t = p.truth
        frames = []
        for n in p.names:
            e = t["tem_files"]["per_csv/%s_tem" % n]
            frames.append(p.values(e["path"], default_dataset=n)[0])
        structs = t["tem_files"]["with_dataset"]["structures"]
        tid = p.tem("assigned, all", frames, structs)
        wd, _ = p.values(t["tem_files"]["with_dataset"]["path"])
        tid2 = p.tem("with_dataset", [wd], structs)
        try:
            tem = p.ws.tem_for(tid, collection_id=p.cid)
            tem2 = p.ws.tem_for(tid2, collection_id=p.cid)
            cols = ["LOTID", "WAFERID", "XINDEX", "YINDEX", "STRUCTURE", "ORD", "TEM"]
            pd.testing.assert_frame_equal(tem[cols].reset_index(drop=True), tem2[cols].reset_index(drop=True),
                                          check_dtype=False)
            self.assertEqual(len(tem), t["n_tem_values"])
            lines = []
            for ca in (CA, CA2):
                _, df, _ = p.frame(ca)
                res = S.search(data, df, tem)
                chk = t["checks"]["pooled@%s" % ca]
                with self.subTest(carearea=ca):
                    self.assertTrue(S.same_spec(res.best.spec, t["alignment"][ca]), "%s" % res.best.spec)
                    self.assertAlmostEqual(res.best.r2, chk["best_r2"], delta=0.02)
                lines.append("%s %s R2 %.3f (numpy %.3f)" % (ca, res.best.spec.label(), res.best.r2, chk["best_r2"]))
            # the project's alignment is inherited by each csv, and the check per csv gives each its own R2
            g = p.struct_group(CA)
            spec = S.spec_of(data, t["alignment"][CA])
            p.ws.save_project_alignment(g.key, spec, g.features, score={"r2": 0.0}, source="user", carearea=CA)
            try:
                _, df, features = p.frame(CA)
                per = []
                for n in p.names:
                    pair, _ = p.ws.alignments(tid, p.ids[n], carearea=CA)
                    mine = df[df["WAFERID"].astype(str) == n]
                    res_n = data.resolve_alignments(data.location_groups(mine, features),
                                                    p.ws.project_alignments(carearea=CA), pair)
                    tw = tem[tem["WAFERID"].astype(str) == n]
                    own = S.search(data, df, tw, only=(t["alignment"][CA]["axis"], t["alignment"][CA]["index"]))
                    at = [c for c in own.candidates if c.spec == spec]
                    with self.subTest(csv=n):
                        self.assertEqual(res_n[g.key].origin, "project")
                        self.assertEqual(res_n[g.key].spec, spec)
                        self.assertTrue(at)
                        self.assertAlmostEqual(at[0].r2, t["checks"]["%s@%s" % (n, CA)]["expected_r2"], delta=0.02)
                    per.append("%s %.3f" % (n, at[0].r2 if at else float("nan")))
                pa, over = p.ws.collection_alignments(tid, p.cid, carearea=CA)
                self.assertEqual(over, {})
            finally:
                p.ws.delete_project_alignment(g.key, carearea=CA)
            print("\n  assigned TEM = Dataset-column TEM (%d rows); pooled %s; inherited, R2 per csv %s" % (
                len(tem), "; ".join(lines), ", ".join(per)), end="")
        finally:
            p.ws.delete_tem_dataset(tid)
            p.ws.delete_tem_dataset(tid2)

    def test_D14_assigned_equals_lot_and_wafer_on_per_wafer(self):
        """contracts 1.8: "the same TEM values given once with lot and wafer and once with only an assigned
        csv give the same candidates, scores and tables" (per_wafer: one csv per wafer, lot and wafer
        told apart)."""
        p = per_wafer_project()
        data = p.data
        t = p.truth
        info = t["tem_files"]["all_wafers"]
        by_ids, _ = p.values(info["path"])
        frames = []
        for key in t["wafer_order"]:
            e = t["wafers"][key]
            if not e["tem_file"]:
                continue
            name = os.path.basename(e["sem"])[:-4]
            frames.append(p.values(e["tem_file"], default_dataset=name, no_lot_wafer=True)[0])
        tid_a = p.tem("by lot and wafer", [by_ids], info["structures"])
        tid_b = p.tem("assigned", frames, info["structures"])
        try:
            ta = p.ws.tem_for(tid_a, collection_id=p.cid)
            tb = p.ws.tem_for(tid_b, collection_id=p.cid)
            cols = ["LOTID", "WAFERID", "XINDEX", "YINDEX", "STRUCTURE", "ORD", "TEM"]
            self.assertEqual(len(ta), t["n_tem_dies"] * 16)
            pd.testing.assert_frame_equal(ta[cols].reset_index(drop=True), tb[cols].reset_index(drop=True),
                                          check_dtype=False)
            _, df, features = p.frame(CA)
            ra, rb = S.search(data, df, ta), S.search(data, df, tb)
            self.assertEqual(ra.n_candidates, rb.n_candidates)
            self.assertEqual([c.spec for c in ra.candidates[:50]], [c.spec for c in rb.candidates[:50]])
            np.testing.assert_allclose([c.r2 for c in ra.candidates], [c.r2 for c in rb.candidates], rtol=0, atol=1e-12)
            g = p.struct_group(CA)
            al = {g.key: S.spec_of(data, t["checks"]["pooled@500"]["best_spec"])}
            ma = data.build_model_table(df, features, ta, al)
            mb = data.build_model_table(df, features, tb, al)
            pd.testing.assert_frame_equal(ma.df.reset_index(drop=True), mb.df.reset_index(drop=True))
            print("\n  per_wafer: TEM by lot and wafer and TEM assigned per csv give %d equal rows, %d equal "
                  "candidates (best %s R2 %.4f), equal tables (%d rows)" % (
                      len(ta), ra.n_candidates, ra.best.spec.label(), ra.best.r2, len(ma.df)), end="")
        finally:
            p.ws.delete_tem_dataset(tid_a)
            p.ws.delete_tem_dataset(tid_b)


class CsvIsAWaferTest(unittest.TestCase):
    """E27: a csv is a wafer (D-41, D-45)."""

    def test_E27_the_default_collection_keeps_every_row_one_wafer_per_csv(self):
        p = project()
        t = p.truth
        cols = p.ws.sem_collections().set_index("id")
        self.assertIn("wafer_by", cols.columns)
        self.assertEqual(str(cols.loc[p.data.ALL_SEM, "wafer_by"]), "dataset")
        row = cols.loc[p.cid]
        self.assertEqual(str(row["wafer_by"]), "dataset")
        self.assertEqual(int(row["n_wafers"]), t["n_csv"])
        for ca in (CA, CA2):
            tbl, df, _ = p.frame(ca)
            with self.subTest(carearea=ca):
                self.assertEqual(len(df), t["n_rows_by_carearea"][ca])
                self.assertEqual(sorted(set(df["WAFERID"].astype(str))), t["csv_names"])
                self.assertEqual(set(df["LOTID"].astype(str)), {t["lot"]})
                self.assertIn("WAFERID_CSV", df.columns)
                self.assertEqual(set(df["WAFERID_CSV"].astype(str)), {t["wafer"]})
                self.assertTrue((df["WAFERID"].astype(str) == df["SOURCE"].astype(str)).all())
        print("\n  default collection: wafer_by %s, %d wafers %s, %d rows in 500" % (
            row["wafer_by"], int(row["n_wafers"]), t["csv_names"], len(p.frame(CA)[1])), end="")

    def _table(self, p, tid):
        data = p.data
        t = p.truth
        _, df, features = p.frame(CA)
        tem = p.ws.tem_for(tid, collection_id=p.cid)
        g = p.struct_group(CA)
        return data.build_model_table(df, features, tem, {g.key: S.spec_of(data, t["alignment"][CA])})

    def test_E27_lowo_per_csv_lofo_per_csv_and_the_relation_recovered(self):
        p = project()
        ml = S.need(ML, *ML_NAMES)
        t = p.truth
        info = t["tem_files"]["with_dataset"]
        tid = p.tem("with_dataset", [p.values(info["path"])[0]], info["structures"])
        try:
            mt = self._table(p, tid)
        finally:
            p.ws.delete_tem_dataset(tid)
        self.assertEqual(len(mt.df), t["n_tem_values"])
        cfg = ml.ValidationConfig(scheme="LOWO", selection=ml.SelectionConfig(method="none"))
        res = ml.run_validation(mt.df, mt.features, cfg)
        self.assertEqual(res.n_groups, t["n_csv"])
        self.assertEqual(sorted(res.folds["group"].astype(str).str.split("|").str[-1]), t["csv_names"])
        self.assertGreater(res.metrics["r2"], 0.9)
        lab = ml.group_labels(mt.df, "LOFO")
        per = pd.DataFrame({"label": lab, "csv": mt.df["WAFERID"].astype(str).to_numpy(),
                            "site": mt.df["SITE"].to_numpy()})
        self.assertEqual(per["label"].nunique(), t["lofo"]["groups_per_csv"])
        self.assertEqual(int(per.groupby("label")["csv"].nunique().max()), 1, "a LOFO group holds two csv")
        for s in t["shared_sites"]:
            n = per.loc[per["site"] == s, "label"].nunique()
            self.assertEqual(n, len(t["tem_sites"][str(s)]), "site %d" % s)
        res_f = ml.run_validation(mt.df, mt.features, ml.ValidationConfig(
            scheme="LOFO", selection=ml.SelectionConfig(method="none")))
        self.assertEqual(res_f.n_groups, t["lofo"]["groups_per_csv"])
        self.assertGreater(res_f.metrics["r2"], 0.9)
        folds = res.folds.set_index("group")["rmse"].to_dict()
        print("\n  LOWO %d folds R2 %.3f RMSE %.3f (qa's OLS one csv out: R2 %.3f RMSE %.3f); per csv RMSE %s; "
              "LOFO %d groups R2 %.3f (site 6 in %d groups)" % (
                  res.n_groups, res.metrics["r2"], res.metrics["rmse"], t["model_check"]["r2"],
                  t["model_check"]["rmse"], ", ".join("%s %.2f" % kv for kv in sorted(folds.items())),
                  res_f.n_groups, res_f.metrics["r2"], per.loc[per["site"] == 6, "label"].nunique()), end="")

    def test_E27_lot_and_wafer_id_keeps_one_csv_and_says_so(self):
        p = project()
        t = p.truth
        cid = p.ws.create_sem_collection("by ids", [p.ids[n] for n in p.names], wafer_by="ids")
        try:
            row = p.ws.sem_collections().set_index("id").loc[cid]
            self.assertEqual(str(row["wafer_by"]), "ids")
            self.assertEqual(int(row["n_wafers"]), t["collection"]["ids"]["n_wafers"])
            tbl = p.ws.load_sem_collection(cid, carearea=CA)
            self.assertEqual(len(tbl.df), t["collection"]["ids"]["n_rows_by_carearea"][CA])
            self.assertEqual(set(tbl.df["SOURCE"].astype(str)), {t["collection"]["ids"]["kept"]})
            text = " ".join(tbl.warnings)
            self.assertIn("one per csv", text)
            for n in t["collection"]["ids"]["left_out"]:
                self.assertIn(n, text)
            print("\n  by Lot + Wafer id: %d rows of %s; warning: %s" % (len(tbl.df), t["collection"]["ids"]["kept"],
                                                                       text[:160]), end="")
            # lot and wafer alone match TEM under 'ids'
            info = t["tem_files"]["lot_wafer"]
            tid = p.tem("lot_wafer", [p.values(info["path"])[0]], t["tem_files"]["with_dataset"]["structures"])
            try:
                cov = p.ws.tem_coverage(tid, cid, carearea=CA)
                self.assertEqual(int(cov["n_matched"].sum()), info["matched_dies_by_ids"], cov.to_string())
            finally:
                p.ws.delete_tem_dataset(tid)
            p.ws.set_sem_collection(cid, wafer_by="dataset")
            row = p.ws.sem_collections().set_index("id").loc[cid]
            self.assertEqual(int(row["n_wafers"]), t["n_csv"])
        finally:
            p.ws.delete_sem_collection(cid)

    def test_E27_per_wafer_metrics_are_the_same_under_both(self):
        p = per_wafer_project()
        data, t = p.data, p.truth
        ml = S.need(ML, *ML_NAMES)
        cid_ids = p.ws.create_sem_collection("by ids", [p.ids[n] for n in p.names], wafer_by="ids")
        info = t["tem_files"]["all_wafers"]
        tid = p.tem("all", [p.values(info["path"])[0]], info["structures"])
        try:
            out = {}
            for what, cid in (("dataset", p.cid), ("ids", cid_ids)):
                _, df, features = p.frame(CA, cid)
                tem = p.ws.tem_for(tid, collection_id=cid)
                g = p.struct_group(CA, cid)
                mt = data.build_model_table(df, features, tem, {g.key: S.spec_of(data, t["checks"]["pooled@500"]["best_spec"])})
                res = ml.run_validation(mt.df, mt.features, ml.ValidationConfig(
                    scheme="LOWO", selection=ml.SelectionConfig(method="none")))
                out[what] = (res, sorted(set(mt.df["WAFERID"].astype(str))), len(mt.df))
            (a, wa, na), (b, wb, nb) = out["dataset"], out["ids"]
            self.assertEqual(na, nb)
            self.assertEqual(a.n_groups, b.n_groups)
            for k in ("r2", "rmse"):
                self.assertAlmostEqual(a.metrics[k], b.metrics[k], delta=1e-9, msg=k)
            self.assertEqual(wa, sorted(os.path.basename(r)[:-4] for r in t["sem_files"]
                                        if t["wafers"]["|".join(t["sem_files"][r]["wafers"][0])]["tem_file"]))
            print("\n  per_wafer LOWO: R2 %.4f under 'dataset' (wafers %s...), %.4f under 'ids' (wafers %s...)" % (
                a.metrics["r2"], wa[:2], b.metrics["r2"], wb[:2]), end="")
        finally:
            p.ws.delete_tem_dataset(tid)
            p.ws.delete_sem_collection(cid_ids)

    def test_E27_a_csv_of_several_wafers_gives_name_id_wafers(self):
        """The shape of before W6 is `awkward/two_wafers.csv` of every preset (one csv, LOT08 W01 and W02):
        under the default it gives two wafers named name:id, never one, and its TEM (lot and wafer, held by
        this csv alone) is matched to both."""
        import shutil
        data = _data()
        root, truth = S.fixture("real")
        tw = truth["awkward"]["two_wafers"]
        name = os.path.basename(tw["path"])[:-4]
        folder = os.path.join(S.tmpdir(), "two")
        os.makedirs(folder)
        shutil.copy(os.path.join(root, tw["path"]), os.path.join(folder, name + ".csv"))
        ws = data.Workspace(os.path.join(S.tmpdir(), "ws"))
        try:
            ws.scan_source(ws.add_source(folder))
            sem = ws.sem_datasets()
            ids = {str(n): int(i) for n, i in zip(sem["name"], sem["id"])}
            cid = ws.create_sem_collection("one", [ids[name]])
            tbl = ws.load_sem_collection(cid, carearea="LE500")
            got = sorted(set(tbl.df["WAFERID"].astype(str)))
            want = sorted(tw["wafer_names"])
            print("\n  %s holds %d wafers: %s; warnings %s" % (name, len(want), got, tbl.warnings), end="")
            self.assertEqual(got, want)
            raw = pd.read_csv(os.path.join(folder, name + ".csv"))
            self.assertEqual(len(raw), tw["n_rows"])
            self.assertEqual(len(tbl.df), int((raw["CAREAREA"] == "LE500").sum()))    # every row kept
            self.assertTrue(any(str(len(want)) in w for w in tbl.warnings), tbl.warnings)
            e = tw["tem"]
            v = S.tem_values(data, root, truth, None, info=e)
            tid = ws.create_tem_dataset("two_wafers_tem", v, e["structures"], origin="file")
            tf = ws.tem_for(tid, collection_id=cid)
            by = {str(k): int(n) for k, n in tf.groupby("WAFERID")[["XINDEX", "YINDEX"]].apply(
                lambda g: len(g.drop_duplicates())).items()}
            print("\n  its TEM (lot and wafer): dies by wafer %s; unmatched %d" % (by, len(tf.attrs.get("unmatched", []))),
                  end="")
            self.assertEqual(by, tw["tem_dies_by_wafer"])
            self.assertEqual(list(tf.attrs.get("unmatched", [])), [])
        finally:
            ws.close()


class SampleShapeTest(unittest.TestCase):
    """E27 on the sample's shape (W6; `real`, which sample_data is): one csv per wafer, named by it. With no
    choice touched each csv is a wafer, and the TEM finds its csv with no question: by lot and wafer (each
    pair in one csv), by a Dataset column, or by the csv a file is assigned to. Under Lot + Wafer id the
    wafers and every metric are the same."""

    @classmethod
    def setUpClass(cls):
        cls.data = _data()
        cls.root, cls.truth = S.fixture("real")
        ws = cls.ws = cls.data.Workspace(os.path.join(S.tmpdir(), "ws"))
        ws.scan_source(ws.add_source(os.path.join(cls.root, "sem")))
        sem = ws.sem_datasets()
        cls.ids = {str(n): int(i) for n, i in zip(sem["name"], sem["id"])}
        cls.cid = ws.create_sem_collection("sample", [cls.ids[n] for n in sorted(cls.ids)])
        cls.cid_ids = ws.create_sem_collection("sample ids", [cls.ids[n] for n in sorted(cls.ids)], wafer_by="ids")

    @classmethod
    def tearDownClass(cls):
        cls.ws.close()

    def values(self, name, default_dataset=None):
        info = self.truth["tem_files"][name]
        path = os.path.join(self.root, info["path"])
        sniff = self.data.sniff_tem_csv(path)
        self.assertIsNotNone(sniff.mapping, "%s: %s" % (name, sniff.reason))
        m = sniff.mapping
        if default_dataset is not None:
            m.default_dataset = default_dataset
        return self.data.load_tem_csv(path, m), sniff

    def coverage(self, tid, cid=None):
        cov = self.ws.tem_coverage(tid, self.cid if cid is None else cid, carearea="LE500")
        return coverage_by_csv(cov), " | ".join(str(n) for n in cov["note"] if str(n) and str(n) != "nan")

    def test_E27_sample_each_csv_is_a_wafer_named_by_it(self):
        t = self.truth
        tbl = self.ws.load_sem_collection(self.cid, carearea="LE500")
        got = sorted(set(tbl.df["WAFERID"].astype(str)))
        self.assertEqual(got, t["collection"]["csv"])
        self.assertEqual(got, t["collection"]["dataset"]["wafers"])
        pairs = {(str(s), str(lw)) for s, lw in zip(tbl.df["WAFERID"], tbl.df["WAFERID_CSV"])}
        self.assertEqual(pairs, {(n, t["csv"][n]["wafer"]) for n in t["collection"]["csv"]})
        self.assertFalse([w for w in tbl.warnings if "holds" in w or "left out" in w], tbl.warnings)
        ids = self.ws.load_sem_collection(self.cid_ids, carearea="LE500")
        self.assertEqual(len(ids.df), len(tbl.df))
        self.assertEqual(len(ids.df[["LOTID", "WAFERID"]].drop_duplicates()), len(t["collection"]["csv"]))
        print("\n  sample: %d wafers by csv %s; %d rows, the same under Lot + Wafer id; warnings %s" % (
            len(got), got, len(tbl.df), tbl.warnings), end="")

    def test_E27_sample_tem_finds_its_csv_with_no_question(self):
        t = self.truth
        rows = []
        for name, dd in (("grid_row", None), ("grid_row_by_csv", None)):
            info = t["tem_files"][name]
            v, sniff = self.values(name)
            if name == "grid_row_by_csv":
                self.assertEqual(sniff.mapping.dataset, info["dataset_column"], sniff.reason)
            tid = self.ws.create_tem_dataset(name, v, info["structures"], origin="file")
            try:
                got, notes = self.coverage(tid)
                want = {n: (k, k) for n, k in info["matched_dies_by_csv"].items()}
                self.assertEqual({n: c for n, c in got.items() if c[0]}, want, notes)
                tf = self.ws.tem_for(tid, collection_id=self.cid)
                self.assertEqual(list(tf.attrs.get("unmatched", [])), [], name)
                self.assertEqual(len(tf), info["n_values"])
                self.assertNotIn("csv:", notes)                  # no "is in N csv: ..." note, nothing to assign
                rows.append("%s %s (notes: %s)" % (name, want, notes or "none"))
            finally:
                self.ws.delete_tem_dataset(tid)
        # one file per csv, each assigned to its csv (D-46)
        names = sorted(n for n in t["tem_files"] if n.startswith("per_csv/"))
        frames = [self.values(n, default_dataset=t["tem_files"][n]["csv"])[0] for n in names]
        tid = self.ws.create_tem_dataset("per csv", frames[0], t["tem_files"][names[0]]["structures"], origin="file")
        try:
            for f in frames[1:]:
                self.ws.append_tem_values(tid, f)
            got, notes = self.coverage(tid)
            want = {t["tem_files"][n]["csv"]: (t["tem_files"][n]["n_dies"],) * 2 for n in names}
            self.assertEqual({n: c for n, c in got.items() if c[0]}, want, notes)
            rows.append("per_csv %s" % want)
        finally:
            self.ws.delete_tem_dataset(tid)
        print("\n  " + "\n  ".join(rows), end="")

    def test_E27_sample_lowo_is_one_csv_out_and_equal_under_both(self):
        ml = S.need(ML, *ML_NAMES)
        data, t = self.data, self.truth
        info = t["tem_files"]["grid_row_by_csv"]
        v, _ = self.values("grid_row_by_csv")
        tid = self.ws.create_tem_dataset("by csv", v, info["structures"], origin="file")
        # the four csv of the file (the 30 x 20 grid alone: with the line csv in the frame, S.group_a's
        # first group holding GLR_FSW_L0 is not the grid's)
        four = [self.ids[n] for n in sorted(info["matched_dies_by_csv"])]
        c4 = self.ws.create_sem_collection("four", four)
        c4_ids = self.ws.create_sem_collection("four ids", four, wafer_by="ids")
        try:
            out = {}
            for what, cid in (("dataset", c4), ("ids", c4_ids)):
                tbl = self.ws.load_sem_collection(cid, carearea="LE500")
                df, _ = data.add_local_coords(tbl.df)
                feats = data.features_in_carearea(df, list(tbl.features))
                tem = self.ws.tem_for(tid, collection_id=cid)
                al = S.group_alignments(data, df, feats, S.spec_of(data, info["expected"]), other=None)
                mt = data.build_model_table(df, feats, tem, al)
                res = ml.run_validation(mt.df, mt.features, ml.ValidationConfig(
                    scheme="LOWO", selection=ml.SelectionConfig(method="none")))
                out[what] = (res, sorted(set(mt.df["WAFERID"].astype(str))), len(mt.df))
            (a, wa, na), (b, wb, nb) = out["dataset"], out["ids"]
            self.assertEqual(wa, sorted(info["matched_dies_by_csv"]))
            self.assertEqual((a.n_groups, na), (4, info["n_values"]))
            self.assertEqual((b.n_groups, nb), (a.n_groups, na))
            for k in ("r2", "rmse"):
                self.assertAlmostEqual(a.metrics[k], b.metrics[k], delta=1e-9, msg=k)
            self.assertGreater(a.metrics["r2"], 0.8)
            print("\n  sample LOWO on grid_row_by_csv: %d folds (%s), %d rows, R2 %.4f RMSE %.4f; under ids R2 %.4f" % (
                a.n_groups, wa, na, a.metrics["r2"], a.metrics["rmse"], b.metrics["r2"]), end="")
        finally:
            self.ws.delete_tem_dataset(tid)


class RowsByMetadataTest(unittest.TestCase):
    """E28 at the level of the contract calls (contracts 1.6, D-44: `filter_rows`, `meta_values`,
    `load_sem_collection(where=)`); the top bar's Rows, every tab and the experiment's details are in
    test_w_by_dataset (E28 to E31, D-48)."""

    def test_E28_metadata_values_counted_and_rows_kept_by_them(self):
        p = project()
        data = p.data
        t = p.truth
        S.need_call(data, "filter_rows")
        S.need_call(p.ws, "meta_values")
        S.need_call(p.ws, "load_sem_collection", "where")
        mv = p.ws.meta_values("RECIPE", collection_id=p.cid, carearea=CA)
        got = {str(v): int(n) for v, n in zip(mv["value"], mv["n_rows"])}
        self.assertEqual(got, {r: t["n_rows_by_recipe_carearea"][r][CA] for r in ("A", "B")})
        tools = p.ws.meta_values("TOOL", collection_id=p.cid, carearea=CA)
        self.assertEqual(sorted(tools["value"].astype(str)), sorted(t["columns"]["TOOL"]["values"]))
        tbl = p.ws.load_sem_collection(p.cid, carearea=CA, where={"RECIPE": ["A"]})
        self.assertEqual(len(tbl.df), t["n_rows_by_recipe_carearea"]["A"][CA])
        self.assertEqual(set(tbl.df["RECIPE"].astype(str)), {"A"})
        _, df, _ = p.frame(CA)
        kept = data.filter_rows(df, {"RECIPE": ["B"]})
        self.assertEqual(len(kept), t["n_rows_by_recipe_carearea"]["B"][CA])
        with self.assertRaises(data.DataError):
            data.filter_rows(df, {"NO_SUCH_COLUMN": ["A"]})
        # training on one value: the TEM rows of that value's dies only
        info = t["tem_files"]["with_dataset"]
        tid = p.tem("with_dataset", [p.values(info["path"])[0]], info["structures"])
        try:
            tem = p.ws.tem_for(tid, collection_id=p.cid)
            _, df, features = p.frame(CA)
            g = p.struct_group(CA)
            mt = data.build_model_table(data.filter_rows(df, {"RECIPE": ["A"]}), features, tem,
                                        {g.key: S.spec_of(data, t["alignment"][CA])})
            with_sem = int(mt.df["GLR_FSW_L0"].notna().sum())
            self.assertEqual(with_sem, t["n_tem_values_by_recipe"]["A"])
        finally:
            p.ws.delete_tem_dataset(tid)
        print("\n  RECIPE %s in 500; kept A: %d rows; training rows of A with SEM: %d" % (got, len(tbl.df), with_sem),
              end="")


if __name__ == "__main__":
    unittest.main()
