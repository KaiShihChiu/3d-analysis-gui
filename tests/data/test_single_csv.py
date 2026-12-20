"""W5-data-single-csv (contracts 1.8, D-41, D-45): one csv picked alone is a collection of one under ALL_SEM's wafer
rule. `load_sem_dataset`, `tem_for(dataset_id=)`, `tem_coverage(dataset_id=)` and the stored alignments of one csv
spell its wafer as ALL_SEM does; `load_sem` keeps the file's cells.

qa's `by_dataset` preset (tools.synth, shared tree): 6 csv that all say LOT01/W01 on the same 16 dies. Expected
counts are written in the asserts before the first run (truth.json: 10,592 rows of care area 500 a csv; TEM dies
6, 5, 4, 4, 3, 3; 2 dies name W07_LE, which no csv is)."""
import os
import shutil
import tempfile
import types
import unittest

import numpy as np
import pandas as pd

from semlab.data import (ALL_SEM, AlignmentSpec, Workspace, WorkspaceError, add_local_coords, build_model_table,
                         feature_points, load_tem_csv, location_groups, position_grid, search_alignment, sniff_tem_csv)
from semlab.data.schema import WAFERID_CSV
from tests.data import synth

load_tests = synth.prefetching("by_dataset")       # the trees below are written by child processes at once

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.join(os.path.dirname(os.path.dirname(HERE)), "sample_data")
KEYS = ["LOTID", "WAFERID", "XINDEX", "YINDEX"]
NAMES = ["W%02d_LE" % i for i in range(1, 7)]
TEM_DIES = dict(zip(NAMES, (6, 5, 4, 4, 3, 3)))
CA = "500"
MAIN = "GLR_FSW_L0"


def _plain(df):
    out = df.copy()
    for c in ("SOURCE", "LOTID", "WAFERID", "CAREAREA"):
        if c in out.columns:
            out[c] = out[c].astype(str)
    out.attrs.clear()
    return out.reset_index(drop=True)


class _Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="semlab_single_csv_")
        self.ws = None

    def tearDown(self):
        if self.ws is not None:
            self.ws.close()
        shutil.rmtree(self.dir, ignore_errors=True)

    def open(self, source):
        self.ws = Workspace(os.path.join(self.dir, "ws"))
        self.ws.scan_source(self.ws.add_source(source))
        ds = self.ws.sem_datasets()
        self.ids = dict(zip(ds["name"], ds["id"].astype(int)))
        return self.ws


class ByDatasetPresetTest(_Base):
    """The owner's data: one csv, one wafer, whether one csv or six are on screen."""

    def setUp(self):
        super().setUp()
        self.root, self.truth = synth.fixture_tree("by_dataset")       # shared, read only
        ws = self.open(os.path.join(self.root, "sem"))
        self.assertEqual(sorted(self.ids), NAMES)
        p = os.path.join(self.root, "tem", "with_dataset.csv")
        m = sniff_tem_csv(p).mapping
        self.assertEqual(m.dataset, "Dataset")                         # R-21: the layout is what it says
        self.values = load_tem_csv(p, m)
        self.tid = ws.create_tem_dataset("with_dataset", self.values, m.structures)

    def test_six_csv_read_one_by_one_give_six_names(self):
        ws = self.ws
        stack = ws.load_sem_collection(ALL_SEM, features="union", carearea=CA)
        got = []
        for name in NAMES:
            did = self.ids[name]
            one = ws.load_sem_dataset(did, features="union", carearea=CA)
            got.append(sorted(set(one.df["WAFERID"].astype(str))))
            self.assertEqual(len(one.df), 10592)
            self.assertEqual(set(one.df["LOTID"].astype(str)), {"LOT01"})
            self.assertEqual(set(one.df[WAFERID_CSV]), {"W01"})          # the csv's own cell
            self.assertEqual(one.sources, [(did, name)])
            self.assertTrue(one.path.endswith(name + ".csv"), one.path)
            # the member alone is the member inside ALL_SEM, cell for cell
            ref = stack.df.loc[stack.df["SOURCEID"] == did]
            pd.testing.assert_frame_equal(_plain(one.df), _plain(ref), check_exact=True, obj=name)
            # load_sem and its table cache keep the file's cells
            raw = ws.load_sem(did)
            self.assertEqual(set(raw.df["WAFERID"].astype(str)), {"W01"})
            self.assertNotIn(WAFERID_CSV, raw.df.columns)
            part = raw.df.loc[raw.df["CAREAREA"].astype(str) == CA].reset_index(drop=True)
            a = _plain(one.df).drop(columns=["WAFERID", WAFERID_CSV, "SOURCE", "SOURCEID"])
            pd.testing.assert_frame_equal(a, _plain(part[list(a.columns)]), check_exact=True, check_dtype=False)
        self.assertEqual(got, [[n] for n in NAMES])                     # 6 different wafer names
        print("\n[single csv] by_dataset: 6 csv saying LOT01/W01 read one by one: %s" % ", ".join(
            g[0] for g in got), end="")

    def test_tem_for_coverage_and_the_alignments_of_one_csv(self):
        ws = self.ws
        coll = ws.tem_for(self.tid)
        for name in NAMES:
            did = self.ids[name]
            one = ws.tem_for(self.tid, dataset_id=did)
            self.assertEqual(set(one["WAFERID"]), {name})
            self.assertEqual(len(one[KEYS].drop_duplicates()), TEM_DIES[name])
            ref = coll.loc[coll["WAFERID"] == name].reset_index(drop=True)
            pd.testing.assert_frame_equal(one, ref, check_exact=True)
            # the same through the one-csv id
            pd.testing.assert_frame_equal(ws.tem_for(self.tid, collection_id=ws.one_csv_collection(did)), one,
                                          check_exact=True)
            # the other csv' rows and W07_LE's are not this csv's: 25 - own + 2 dies
            self.assertEqual(len({u[:5] for u in one.attrs["unmatched"]}), 25 - TEM_DIES[name] + 2)
            cov = ws.tem_coverage(self.tid, dataset_id=did, carearea=CA)
            mine = cov.loc[cov["WAFERID"] == name]
            self.assertEqual((len(mine), int(mine["n_matched"].iloc[0]), int(mine["n_sem_dies"].iloc[0])),
                             (1, TEM_DIES[name], 16))
            self.assertEqual(str(mine["SOURCE"].iloc[0]), name)
        # alignments stored for one csv, in either spelling, are read as load_sem_dataset spells the wafer
        a, b = self.ids["W01_LE"], self.ids["W02_LE"]
        s1, s2 = AlignmentSpec(kind="die"), AlignmentSpec(kind="series", axis="row", index=7, offset=2)
        ws.save_alignment(self.tid, a, "Gk", s1, wafer=("LOT01", "W01"), carearea=CA)       # the csv's cells
        ws.save_alignment(self.tid, b, "Gk", s2, wafer=("LOT01", "W02_LE"), carearea=CA)    # a collection's
        self.assertEqual(ws.alignments(self.tid, a, carearea=CA)[1], {("LOT01", "W01_LE"): {"Gk": s1}})
        self.assertEqual(ws.alignments(self.tid, b, carearea=CA)[1], {("LOT01", "W02_LE"): {"Gk": s2}})
        self.assertEqual(ws.collection_alignments(self.tid, ALL_SEM, carearea=CA)[1],
                         {("LOT01", "W01_LE"): {"Gk": s1}, ("LOT01", "W02_LE"): {"Gk": s2}})
        self.assertEqual(ws.collection_alignments(self.tid, ws.one_csv_collection(b), carearea=CA)[1],
                         {("LOT01", "W02_LE"): {"Gk": s2}})
        # stored as they were given (alignment_rows is the stored rows)
        self.assertEqual(ws.alignment_rows(self.tid, b, carearea=CA)["wafer_key"].tolist(), ["LOT01|W02_LE"])
        # under ids: the file's cells, both ways
        synth.by_ids(ws)
        self.assertEqual(ws.alignments(self.tid, a, carearea=CA)[1], {("LOT01", "W01"): {"Gk": s1}})
        self.assertEqual(ws.alignments(self.tid, b, carearea=CA)[1], {("LOT01", "W01"): {"Gk": s2}})
        one = ws.load_sem_dataset(a, carearea=CA)
        self.assertEqual(set(one.df["WAFERID"].astype(str)), {"W01"})
        self.assertNotIn(WAFERID_CSV, one.df.columns)
        t = ws.tem_for(self.tid, dataset_id=a)
        self.assertEqual((set(t["WAFERID"]), len(t[KEYS].drop_duplicates())), ({"W01"}, TEM_DIES["W01_LE"]))
        with self.assertRaises(WorkspaceError):
            ws.set_sem_collection(ws.one_csv_collection(a), wafer_by="dataset")
        with self.assertRaises(WorkspaceError):
            ws.one_csv_collection(999)

    def test_training_wafers_the_member_alone_and_in_all_sem_carry_one_name(self):
        """A model trained on ALL_SEM; each csv picked alone is a wafer it was trained on (predict_report), as the
        same csv inside ALL_SEM is. Through load_sem (the file's cells) it would be 'unseen'."""
        from semlab.ml.validate import ValidationConfig, fit_final_model, predict_report, prepare_xy
        ws = self.ws
        t = ws.load_sem_collection(ALL_SEM, carearea=CA)
        tem = ws.tem_for(self.tid)
        local = add_local_coords(t.df)[0]
        pts, grid = position_grid(feature_points(local, MAIN))
        p = pts[KEYS + ["ROW", "COL"]].copy()
        p["value"] = pts["value"].to_numpy()
        spec = search_alignment(p, tem, grid, MAIN).best.spec
        feats = list(t.features)
        aligns = {g.key: (spec if MAIN in g.features else AlignmentSpec(kind="die"))
                  for g in location_groups(local, feats)}
        mt = build_model_table(t.df, feats, tem, aligns)
        model = fit_final_model(prepare_xy(mt.df, mt.features, ValidationConfig(scheme="LOWO")),
                                ValidationConfig(scheme="LOWO"))
        self.assertEqual(sorted(model.train_wafers), [("LOT01", n) for n in NAMES])
        lines = []
        for name in NAMES:
            did = self.ids[name]
            one = ws.load_sem_dataset(did, carearea=CA)
            rep = predict_report(model, one.df)
            w = rep["where"]
            self.assertEqual(list(zip(w["WAFERID"].astype(str), w["kind"])), [(name, "trained")])
            self.assertEqual(int(w["n_dies_trained"].iloc[0]), TEM_DIES[name])
            inside = predict_report(model, t.df.loc[t.df["SOURCEID"] == did])["where"]
            self.assertEqual(list(zip(inside["WAFERID"].astype(str), inside["kind"])), [(name, "trained")])
            raw = ws.load_sem(did).df
            old = predict_report(model, raw.loc[raw["CAREAREA"].astype(str) == CA])["where"]
            self.assertEqual(list(old["kind"]), ["unseen"])          # what W5-data-wafer-by left
            lines.append("%s trained (%d dies)" % (name, TEM_DIES[name]))
        print("\n[single csv] model on ALL_SEM (LOWO %d wafers): alone %s; by load_sem 'unseen'"
              % (len(model.train_wafers), ", ".join(lines)), end="")


class SeveralWafersTest(_Base):
    """sample_data's awkward/two_wafers.csv (W6: the shape of before, one csv of two wafers) holds LOT08/W01 and W02:
    alone as in ALL_SEM, `name:id`; dies= and facts work on the one-csv id."""

    def test_two_wafers_alone(self):
        folder = os.path.join(self.dir, "two")         # the csv alone in a folder (awkward/ holds other cases)
        os.makedirs(folder)
        shutil.copy(os.path.join(SAMPLE, "awkward", "two_wafers.csv"), folder)
        ws = self.open(folder)
        did = self.ids["two_wafers"]
        one = ws.load_sem_dataset(did, carearea="LE500")
        self.assertEqual(sorted(set(zip(one.df["WAFERID"].astype(str), one.df[WAFERID_CSV]))),
                         [("two_wafers:W01", "W01"), ("two_wafers:W02", "W02")])
        self.assertEqual(len(one.df), 1768)
        self.assertTrue(any("two_wafers holds 2 wafers" in w for w in one.warnings), one.warnings)
        p = os.path.join(SAMPLE, "awkward", "two_wafers_tem.csv")
        tem = load_tem_csv(p, sniff_tem_csv(p).mapping)
        tid = ws.create_tem_dataset("plain", tem, tem.attrs["structures"])
        tf = ws.tem_for(tid, dataset_id=did)          # lot + wafer of this csv: its two wafers, 24 dies
        self.assertEqual((sorted(set(tf["WAFERID"])), len(tf[KEYS].drop_duplicates()), tf.attrs["unmatched"]),
                         (["two_wafers:W01", "two_wafers:W02"], 24, []))
        cid = ws.one_csv_collection(did)
        facts = ws.collection_facts(cid, carearea="LE500")
        self.assertEqual(sorted(set(facts.dies["WAFERID"])), ["two_wafers:W01", "two_wafers:W02"])
        whole = ws.load_sem_dataset(did, features="union", carearea="LE500")
        on = whole.df[KEYS].astype(str).merge(tf[KEYS].drop_duplicates().astype(str).assign(_t=1), on=KEYS,
                                              how="left")["_t"].notna().to_numpy()
        self.assertEqual(len(whole.df.loc[on, KEYS].drop_duplicates()), 24)
        few = ws.load_sem_dataset(did, features="union", carearea="LE500", dies=tf, facts=facts)
        pd.testing.assert_frame_equal(_plain(few.df), _plain(whole.df.loc[on]), check_exact=True)
        self.assertEqual(len(few.df), 408)
        raw_few = ws.load_sem_dataset(did, features="union", carearea="LE500", dies=ws.tem_values(tid), facts=facts)
        pd.testing.assert_frame_equal(_plain(raw_few.df), _plain(few.df), check_exact=True)   # TEM's own spelling
        two = tf[KEYS].drop_duplicates().iloc[:2]
        rows = ws.collection_die_rows(cid, two, carearea="LE500", facts=facts)
        at = whole.df[KEYS].astype(str).merge(two.astype(str).assign(_t=1), on=KEYS, how="left")["_t"].notna()
        self.assertEqual(len(rows), int(at.sum()))
        # inside ALL_SEM the same member rows (features: the member's own; ALL_SEM's union adds others as NaN)
        stack = ws.load_sem_collection(ALL_SEM, features="union", carearea="LE500")
        ref = stack.df.loc[stack.df["SOURCEID"] == did, list(whole.df.columns)]
        pd.testing.assert_frame_equal(_plain(whole.df), _plain(ref), check_exact=True)
        self.assertEqual(sorted(ws.sem_collections()["id"]), [ALL_SEM])     # the one-csv id is not listed
        print("\n[single csv] two_wafers alone: %s; two_wafers_tem 24 dies through tem_for(dataset_id=); dies= with facts "
              "%d rows" % (", ".join(sorted(set(one.df["WAFERID"].astype(str)))), len(few.df)), end="")


if __name__ == "__main__":
    unittest.main()
