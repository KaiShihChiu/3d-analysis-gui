"""Categorical keys of a stacked collection (W3-data-observed, E-119).

`load_sem_collection` makes SOURCE, LOTID, WAFERID and CAREAREA categorical. On pandas 2.0.3 (the target
.venv) a groupby over categorical keys without observed=True returns every lot x wafer x die product: a
wafer "LOT03 / W01" that does not exist and empty dies on every real wafer. Every function that aggregates
per die, wafer or site must give only what is present, and the same numbers as on plain text keys.
Run this under .venv\\Scripts\\python.exe: pandas 3 (py -3.12) observes by default and hides the fault."""
import copy
import os
import shutil
import tempfile
import unittest

import numpy as np
import pandas as pd

from semlab.data import (ALL_SEM, AlignmentSpec, Workspace, add_local_coords, build_die_table, build_model_table,
                         build_predict_table, die_aggregate, inference_output, location_groups, position_grid,
                         series_table, suggest_main_feature)
from semlab.data.features import AGG_HOWS, die_codes
from tests.data import synth
from tests.data.test_inference import fake_prediction

DIE_KEYS = ["LOTID", "WAFERID", "XINDEX", "YINDEX"]
TEXT_KEYS = ["SOURCE", "LOTID", "WAFERID", "CAREAREA"]
ROW0 = AlignmentSpec("series", "row", 0, False, 0)
DIE = AlignmentSpec(kind="die")
OLD_PANDAS = int(pd.__version__.split(".")[0]) < 3


def plain(df):
    out = df.copy()
    for c in TEXT_KEYS:
        if c in out.columns:
            out[c] = out[c].astype(str)
    return out


def text_keys(df):
    """A frame with LOTID/WAFERID as text and a fresh index, to compare the two runs."""
    out = df.copy().reset_index(drop=True)
    for c in ("LOTID", "WAFERID", "SOURCE", "CAREAREA"):
        if c in out.columns:
            out[c] = out[c].astype(str)
    return out


def die_set(df):
    return set(df[DIE_KEYS].astype({"LOTID": str, "WAFERID": str}).itertuples(index=False, name=None))


class _Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="semlab_observed_")
        self.data = os.path.join(self.dir, "data")
        self.ws = None

    def tearDown(self):
        if self.ws is not None:
            self.ws.close()
        shutil.rmtree(self.dir, ignore_errors=True)

    def csv(self, name, lot, waf, radius, seed, frame=None):
        sem, tem = synth.make_data(wafers=((lot, waf),), radius=radius, seed=seed, careareas=("LE500",))
        if frame is not None:
            sem = frame(sem)
        synth.write_csv(sem, os.path.join(self.data, "sem", name + ".csv"))
        return sem, tem

    def open(self):
        self.ws = Workspace(os.path.join(self.dir, "ws"))
        self.ws.scan_source(self.ws.add_source(self.data))
        synth.by_ids(self.ws)    # the wafer names and the wafer rule of lot + wafer ids, as written (W5)
        ds = self.ws.sem_datasets()
        self.ids = dict(zip(ds["name"], ds["id"].astype(int)))
        return self.ws


class TwoLotCollectionTest(_Base):
    """Two lots, different wafer names, different die sets: LOT01/W01 (radius 25), LOT01/W02 (18), LOT03/W05
    (12). The product LOT x WAFER x die holds LOT03/W01, LOT03/W02, LOT01/W05 and many dies of none."""

    def setUp(self):
        super().setUp()
        _, t1 = self.csv("A", "LOT01", "W01", 25.0, 1)
        self.csv("B", "LOT01", "W02", 18.0, 2)
        _, t3 = self.csv("C", "LOT03", "W05", 12.0, 3)
        _, t9 = synth.make_data(wafers=(("LOT03", "W01"),), radius=12.0, seed=9)  # a TEM wafer no csv has
        d3 = t3[["XINDEX", "YINDEX"]].drop_duplicates().iloc[:5]
        t3 = t3.merge(d3, on=["XINDEX", "YINDEX"])
        ws = self.open()
        self.tid = ws.create_tem_dataset("TEM", pd.concat([t1, t3, t9], ignore_index=True),
                                         ["T%d" % i for i in range(1, 7)])
        self.tem = ws.tem_values(self.tid)
        self.coll = ws.load_sem_collection(ALL_SEM)
        self.cat = self.coll.df
        self.txt = plain(self.cat)
        self.present = die_set(self.txt)
        self.wafers = set(self.txt[["LOTID", "WAFERID"]].itertuples(index=False, name=None))
        self.feats = list(self.coll.features)
        self.cat_l = add_local_coords(self.cat)[0]
        self.txt_l = add_local_coords(self.txt)[0]
        groups = location_groups(self.txt_l, self.feats)
        self.al = {g.key: (ROW0 if "GLR_FSW_L0" in g.features else DIE) for g in groups}

    def test_fixture_has_the_fault(self):
        self.assertEqual([str(self.cat[c].dtype) for c in TEXT_KEYS], ["category"] * 4)
        self.assertEqual(self.wafers, {("LOT01", "W01"), ("LOT01", "W02"), ("LOT03", "W05")})
        n_sizes = len(self.cat.groupby(DIE_KEYS).size()) if OLD_PANDAS else None
        if OLD_PANDAS:  # pandas 2.x: the plain groupby materialises the product (what this file guards)
            self.assertGreater(n_sizes, len(self.present))

    def test_die_aggregate_every_how(self):
        for how in AGG_HOWS:
            got = die_aggregate(self.cat, self.feats, how)
            want = die_aggregate(self.txt, self.feats, how)
            self.assertEqual(die_set(got), self.present, how)
            self.assertEqual(len(got), len(self.present), how)
            self.assertEqual(str(got["LOTID"].dtype), "object", how)
            pd.testing.assert_frame_equal(text_keys(got), text_keys(want), check_dtype=False)
            if how == "count":  # a phantom die would count 0 rows
                self.assertTrue((got[self.feats].max(axis=1) > 0).all())

    def test_die_codes_groups_and_series_table(self):
        n_cat = die_codes(self.cat)[1]
        self.assertEqual(n_cat, len(self.present))
        np.testing.assert_array_equal(die_codes(self.cat)[0], die_codes(self.txt)[0])
        gc = location_groups(self.cat_l, self.feats)
        gt = location_groups(self.txt_l, self.feats)
        self.assertEqual([(g.key, g.kind, g.layout, list(g.features)) for g in gc],
                         [(g.key, g.kind, g.layout, list(g.features)) for g in gt])
        f = "GLR_FSW_L0"
        tabs = []
        for df in (self.cat_l, self.txt_l):
            pts = df.loc[df[f].notna(), DIE_KEYS + ["SITE", "XLOCAL", "YLOCAL"]].copy()
            pts["value"] = df.loc[df[f].notna(), f].to_numpy()
            pts, grid = position_grid(pts)
            tabs.append(series_table(pts, grid, "row", 0))
        self.assertEqual(die_set(tabs[0]), die_set(tabs[1]))
        self.assertTrue(die_set(tabs[0]) <= self.present)
        pd.testing.assert_frame_equal(text_keys(tabs[0]), text_keys(tabs[1]), check_dtype=False)

    def test_builders(self):
        for die_features in ("all", "aligned"):
            got = build_die_table(self.cat, self.feats, self.tem, die_features=die_features, alignments=self.al)
            want = build_die_table(self.txt, self.feats, self.tem, die_features=die_features, alignments=self.al)
            self.assertEqual(die_set(got.df), self.present, die_features)
            pd.testing.assert_frame_equal(got.df, want.df, check_dtype=False)
            self.assertEqual((got.report["n_dies"], got.report["n_wafers"]),
                             (want.report["n_dies"], want.report["n_wafers"]))
            self.assertEqual(got.report["n_dies"], len(self.present))
        got = build_model_table(self.cat, self.feats, self.tem, self.al)
        want = build_model_table(self.txt, self.feats, self.tem, self.al)
        pd.testing.assert_frame_equal(got.df, want.df, check_dtype=False)
        self.assertEqual({k: got.report[k] for k in ("n_rows", "n_dies", "n_wafers", "warnings")},
                         {k: want.report[k] for k in ("n_rows", "n_dies", "n_wafers", "warnings")})
        for positions in ("series", "all"):
            got = build_predict_table(self.cat, self.feats, self.al, positions=positions, tem=self.tem)
            want = build_predict_table(self.txt, self.feats, self.al, positions=positions, tem=self.tem)
            self.assertTrue(die_set(got.df) <= self.present, positions)
            pd.testing.assert_frame_equal(got.df, want.df, check_dtype=False)

    def test_inference_output_and_main_feature(self):
        pt = build_predict_table(self.cat, self.feats, self.al, positions="all", tem=self.tem)
        pred = fake_prediction(pt)
        other = copy.copy(self.coll)
        other.df = self.txt
        got = inference_output(self.coll, pred, tem=self.tem, alignments=self.al)
        want = inference_output(other, pred, tem=self.tem, alignments=self.al)
        self.assertEqual(len(got), len(self.cat))
        pd.testing.assert_frame_equal(got, want)
        sc = suggest_main_feature(self.cat_l, self.feats, self.tem, top=None)
        st = suggest_main_feature(self.txt_l, self.feats, self.tem, top=None)
        pd.testing.assert_frame_equal(sc, st)
        self.assertEqual(int(sc["n_dies"].max()), len(die_set(self.tem) & self.present))  # 16 + 4, no phantom

    def test_tem_coverage_counts(self):
        cov = self.ws.tem_coverage(self.tid)
        by = {(r.LOTID, r.WAFERID): r for r in cov.itertuples(index=False)}
        self.assertEqual(set(by), self.wafers | {("LOT03", "W01")})
        for w in self.wafers:  # n_sem_dies: the wafer's own dies, no phantom
            self.assertEqual(by[w].n_sem_dies, len([d for d in self.present if d[:2] == w]), w)
        n5 = len([d for d in die_set(self.tem) if d[:2] == ("LOT03", "W05")])  # radius 12: 4 dies
        self.assertEqual((by[("LOT03", "W05")].n_tem_dies, by[("LOT03", "W05")].n_matched,
                          by[("LOT03", "W05")].note), (n5, n5, ""))
        self.assertEqual(by[("LOT03", "W01")].note, "no csv has this wafer")  # not a phantom csv wafer
        self.assertEqual(by[("LOT01", "W02")].note, "no TEM die on this wafer")
        for did in self.ids.values():
            self.ws.summarise_sem(did)
        w = self.ws.wafers()
        n = {(a, b): int(c) for a, b, c in zip(w["LOTID"], w["WAFERID"], w["n_dies"]) if pd.notna(c)}
        self.assertEqual(n, {k: len([d for d in self.present if d[:2] == k]) for k in self.wafers})


class SameWaferTwiceTest(_Base):
    def test_dies_in_common(self):
        sem, _ = self.csv("C", "LOT03", "W05", 12.0, 3)
        keep = sem[["XINDEX", "YINDEX"]].drop_duplicates().iloc[:3]
        self.csv("C2", "LOT03", "W05", 12.0, 3, frame=lambda s: s.merge(keep, on=["XINDEX", "YINDEX"]))
        self.csv("A", "LOT01", "W01", 25.0, 1)
        ws = self.open()
        t = ws.load_sem_collection(ALL_SEM)
        self.assertTrue(any("in both C and C2 with 3 die(s) in common" in m for m in t.warnings), t.warnings)
        self.assertEqual(sorted(plain(t.df)["SOURCE"].unique()), ["A", "C"])
        self.assertEqual(len(die_aggregate(t.df, t.features)), len(die_set(plain(t.df))))


if __name__ == "__main__":
    unittest.main()
