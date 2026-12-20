"""W9-data-tem-by-row (answers E-535): the TEM value of each csv row (SRCROW) under the alignment in use, NaN where the row
is not paired (`Workspace.tem_by_row`), and the rows where a list of columns (csv features and kept IMG_ features) and TEM
all have a value (`Workspace.tem_common_rows`, `TemRows`).

Fixture: qa's `fsw` preset (tools.synth through `synth.fixture_tree`), truth key `fsw.tem`: three csv, one TEM file
(`fsw/tem/with_dataset.csv`, wide layout with a Dataset column), the alignment searched per csv by the product (column 10,
forward, offset 0); n 60, 60, 56 of the csv's 1200 rows each, the correlation of GLR_FSW_L0 with TEM planted."""
import os
import shutil
import tempfile
import time
import unittest

import numpy as np
import pandas as pd

from semlab.data import (AlignmentSpec, DataError, TemRows, Workspace, WorkspaceError, add_local_coords, feature_points, load_tem_csv,
                         position_grid, search_alignment, sniff_tem_csv)
from tests.data import synth
from tests.data import test_lines_points as LP

load_tests = synth.prefetching("fsw")       # the trees below are written by child processes at once

CA = "LE500"
CHECK = "GLR_FSW_L0"
NAMES = ["LOT10_W01", "LOT10_W02", "LOT10_W03"]


def _tree():
    root, truth = synth.fixture_tree("fsw")
    return root, truth["fsw"]


def _open(root, p, work, prefix):
    ws = Workspace(os.path.join(work, prefix))
    ws.scan_source(ws.add_source(os.path.join(root, "fsw")))
    ds = ws.sem_datasets()
    ids = dict(zip(ds["name"], (int(i) for i in ds["id"])))
    for did in ids.values():
        ws.summarise_sem(did)
    path = os.path.join(root, *p["tem"]["file"].split("/"))
    sniff = sniff_tem_csv(path)
    assert sniff.mapping.layout == "wide" and sniff.mapping.dataset == "Dataset", sniff.mapping    # R-21
    values = load_tem_csv(path, sniff.mapping)
    return ws, ids, values, sniff.mapping


def _align(ws, tid, did):
    """The product's own search on this csv, stored for the csv's check group (qa: one csv at a time)."""
    tbl = ws.load_sem_dataset(did, carearea=CA)
    df, _ = add_local_coords(tbl.df)
    pts, grid = position_grid(feature_points(df, CHECK))
    tem = ws.tem_for(tid, dataset_id=did)
    res = search_alignment(pts, tem, grid, feature=CHECK)
    assert res.best is not None, res.messages
    facts = ws.collection_facts(ws.one_csv_collection(did), carearea=CA)
    key = [g.key for g in facts.groups if CHECK in g.features][0]
    ws.save_alignment(tid, did, key, res.best.spec, carearea=CA, feature=CHECK)
    return key, res.best.spec


class TemByRowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root, cls.p = _tree()
        cls.dir = tempfile.mkdtemp(prefix="semlab_tembyrow_")
        cls.ws, cls.ids, cls.values, cls.mapping = _open(cls.root, cls.p, cls.dir, "ws")
        cls.tid = cls.ws.create_tem_dataset("fsw tem", cls.values, cls.mapping.structures, origin="file")
        cls.truth = cls.p["tem"]
        cls.keys = {}

    @classmethod
    def tearDownClass(cls):
        cls.ws.close()
        shutil.rmtree(cls.dir, ignore_errors=True)

    def align_all(self):
        for name in NAMES:
            if name not in self.keys:
                self.keys[name] = _align(self.ws, self.tid, self.ids[name])

    def test_1_no_alignment_in_use_says_so_and_gives_no_value(self):
        for name in NAMES:
            s = self.ws.tem_by_row(self.tid, self.ids[name], CA)
            self.assertEqual(len(s), 1200)
            self.assertFalse(s.notna().any())
            self.assertEqual(s.attrs["n"], 0)
            self.assertIn("No alignment is in use", s.attrs["reason"])
            got = self.ws.tem_common_rows(self.tid, self.ids[name], [CHECK], CA)
            self.assertIsInstance(got, TemRows)
            self.assertEqual((got.n, len(got.rows), bool(got)), (0, 0, False))
            self.assertIn("No alignment is in use", got.reason)
        print("\n[W9 tem by row] no alignment: %r" % s.attrs["reason"], end="")

    def test_2_no_tem_chosen(self):
        s = self.ws.tem_by_row(None, self.ids[NAMES[0]], CA)
        self.assertEqual((s.attrs["n"], s.attrs["reason"]), (0, "No TEM is chosen."))
        got = self.ws.tem_common_rows(None, self.ids[NAMES[0]], [CHECK], CA)
        self.assertEqual((got.n, got.reason), (0, "No TEM is chosen."))
        self.assertEqual(list(got.rows.columns), [CHECK, "TEM"])

    def test_3_tem_at_the_truths_rows(self):
        self.align_all()
        exp = self.truth["expected"]
        lines = []
        for name in NAMES:
            did = self.ids[name]
            spec = self.keys[name][1]
            self.assertEqual((spec.kind, spec.axis, spec.index, spec.reverse, spec.offset),
                             (exp["kind"], exp["axis"], exp["index"], exp["reverse"], exp["offset"]), name)
            q = self.truth["by_csv"][name]["positions"]
            num = self.truth["by_csv"][name]["numbers"]
            s = self.ws.tem_by_row(self.tid, did, CA)
            self.assertEqual((s.index.name, s.name, len(s), s.attrs["reason"]), ("SRCROW", "TEM", 1200, ""), name)
            self.assertTrue(s.index.is_monotonic_increasing and s.index.is_unique)
            want = {sr: t for sr, t in zip(q["srcrow"], q["tem"]) if t is not None}
            self.assertEqual(len(want), num["n"])
            have = s.dropna()
            self.assertEqual(sorted(have.index.tolist()), sorted(want), name)       # exactly the truth's rows, NaN elsewhere
            for sr, t in want.items():
                self.assertAlmostEqual(have.loc[sr], t, places=6, msg=(name, sr))
            self.assertEqual(s.attrs["n"], num["n"])
            self.assertEqual(s.attrs["alignment"][0][0], self.keys[name][0])
            lines.append("%s n %d" % (name, s.attrs["n"]))
        self.assertEqual([self.ws.tem_by_row(self.tid, self.ids[n], CA).attrs["n"] for n in NAMES], [60, 60, 56])
        print("\n[W9 tem by row] under the product's own alignment of each csv: %s" % ", ".join(lines), end="")

    def test_4_common_rows_gl_and_tem(self):
        self.align_all()
        lines = []
        for name in NAMES:
            did = self.ids[name]
            num = self.truth["by_csv"][name]["numbers"]
            only_tem = self.ws.tem_common_rows(self.tid, did, [CHECK], CA)
            self.assertEqual(only_tem.reason, "")
            self.assertEqual(only_tem.n, num["n"], name)
            self.assertEqual(sorted(only_tem.rows.index.tolist()), sorted(num["srcrow"]))
            self.assertEqual(list(only_tem.rows.columns), [CHECK, "TEM"])
            r = float(np.corrcoef(only_tem.rows[CHECK], only_tem.rows["TEM"])[0, 1])
            self.assertAlmostEqual(r, num["r_gl"], delta=0.02, msg=name)
            two = self.ws.tem_common_rows(self.tid, did, [CHECK, "GLR_BSW_L0"], CA)
            self.assertEqual(two.n, only_tem.n, name)
            self.assertEqual(two.counts["TEM"], num["n"])
            self.assertEqual(two.counts[CHECK], 1200)
            self.assertEqual(two.with_tem[CHECK], num["n"])
            lines.append("%s n %d r(GL, TEM) %.3f (truth %.3f)" % (name, two.n, r, num["r_gl"]))
        print("\n[W9 tem by row] common rows: %s" % "; ".join(lines), end="")

    def test_5_tem_of_another_csv(self):
        self.align_all()
        other = self.values.copy()
        other["DATASET"] = "somewhere_else"
        tid = self.ws.create_tem_dataset("elsewhere", other, self.mapping.structures, origin="manual")
        s = self.ws.tem_by_row(tid, self.ids[NAMES[0]], CA)
        # an alignment is stored for another tem dataset only: none in use for this pair
        self.assertEqual(s.attrs["n"], 0)
        self.assertIn("No alignment is in use", s.attrs["reason"])
        key, spec = self.keys[NAMES[0]]
        self.ws.save_alignment(tid, self.ids[NAMES[0]], key, spec, carearea=CA, feature=CHECK)
        s = self.ws.tem_by_row(tid, self.ids[NAMES[0]], CA)
        self.assertEqual(s.attrs["n"], 0)
        self.assertIn("has no value for the wafers of csv LOT10_W01", s.attrs["reason"])
        got = self.ws.tem_common_rows(tid, self.ids[NAMES[0]], [CHECK], CA)
        self.assertEqual((got.n, got.reason), (0, s.attrs["reason"]))
        print("\n[W9 tem by row] TEM of another csv: %r" % s.attrs["reason"], end="")

    def test_6_other_alignment_other_rows_and_unknown_column(self):
        """An offset of +1 pairs every structure with the next line: the rows move, the count follows the series."""
        self.align_all()
        did = self.ids[NAMES[0]]
        key, spec = self.keys[NAMES[0]]
        base = self.ws.tem_by_row(self.tid, did, CA)
        try:
            moved = AlignmentSpec(spec.kind, spec.axis, spec.index, spec.reverse, spec.offset + 1, spec.anchor)
            self.ws.save_alignment(self.tid, did, key, moved, carearea=CA, feature=CHECK)
            s = self.ws.tem_by_row(self.tid, did, CA)
            self.assertNotEqual(sorted(s.dropna().index.tolist()), sorted(base.dropna().index.tolist()))
            self.assertEqual(s.attrs["alignment"][0][1], moved.label())
        finally:
            self.ws.save_alignment(self.tid, did, key, spec, carearea=CA, feature=CHECK)
        pd.testing.assert_series_equal(self.ws.tem_by_row(self.tid, did, CA), base)
        with self.assertRaises(WorkspaceError):
            self.ws.tem_common_rows(self.tid, did, ["NO_SUCH_FEATURE"], CA)
        with self.assertRaises(WorkspaceError):
            self.ws.tem_common_rows(self.tid, did, ["TEM"], CA)

    def test_6b_where_halves_the_rows_the_same_r_as_by_hand(self):
        """W14-data-rows-level2 (D-48): `where=` on tem_by_row / tem_common_rows. SITE 1 holds 600 of the csv's 1200 rows
        and 30 of its 60 TEM rows: dropped rows are in no count; n and r are those of the 30 rows computed by hand."""
        self.align_all()
        did = self.ids[NAMES[0]]
        where = {"SITE": [1]}
        full = self.ws.tem_common_rows(self.tid, did, [CHECK, "GLR_BSW_L0"], CA)
        self.assertEqual((full.n, full.where, full.where_words), (60, [], "every row"))
        df = self.ws.load_sem_dataset(did, carearea=CA).df.set_index("SRCROW")
        tem_all = self.ws.tem_by_row(self.tid, did, CA)
        # by hand: the rows of SITE 1 that have both columns and TEM
        hand = pd.DataFrame({CHECK: df[CHECK], "GLR_BSW_L0": df["GLR_BSW_L0"], "TEM": tem_all})
        hand = hand[(df["SITE"] == 1).reindex(hand.index)].dropna()
        got = self.ws.tem_common_rows(self.tid, did, [CHECK, "GLR_BSW_L0"], CA, where=where)
        self.assertEqual(got.n, len(hand))
        self.assertEqual(got.n, 30)
        self.assertLess(got.n, full.n)
        self.assertEqual(sorted(got.rows.index.tolist()), sorted(hand.index.tolist()))
        self.assertEqual(list(got.rows.columns), [CHECK, "GLR_BSW_L0", "TEM"])
        r_hand = float(np.corrcoef(hand[CHECK].to_numpy(), hand["TEM"].to_numpy())[0, 1])
        r_got = float(np.corrcoef(got.rows[CHECK].to_numpy(), got.rows["TEM"].to_numpy())[0, 1])
        self.assertEqual(r_got, r_hand)                                  # the same numbers, so the same r to the last bit
        # dropped rows are in no count
        self.assertEqual((got.counts[CHECK], got.counts["TEM"], got.with_tem[CHECK]), (600, 30, 30))
        self.assertEqual(got.where, [["SITE", ["1"]]])
        self.assertEqual(got.where_words, "SITE = 1")
        s = self.ws.tem_by_row(self.tid, did, CA, where=where)
        self.assertEqual((len(s), s.attrs["n"], s.attrs["n_rows"], s.attrs["where"]), (600, 30, 600, [["SITE", ["1"]]]))
        self.assertTrue((df.loc[s.index, "SITE"] == 1).all())
        pd.testing.assert_series_equal(s.dropna(), tem_all[tem_all.index.isin(s.index)].dropna(), check_names=True)
        # no condition (None, {}) is every row, as before
        for none in (None, {}):
            pd.testing.assert_series_equal(self.ws.tem_by_row(self.tid, did, CA, where=none), tem_all)
            again = self.ws.tem_common_rows(self.tid, did, [CHECK, "GLR_BSW_L0"], CA, where=none)
            self.assertEqual((again.n, again.where, again.counts), (60, [], full.counts))
        # a value on one side (text) and a condition naming the two sites keep what they keep
        both = self.ws.tem_common_rows(self.tid, did, [CHECK], CA, where={"SITE": "1, 2".split(", ")})
        self.assertEqual(both.n, 60)
        other = self.ws.tem_common_rows(self.tid, did, [CHECK], CA, where={"SITE": ["2"]})
        self.assertEqual(other.n + self.ws.tem_common_rows(self.tid, did, [CHECK], CA, where=where).n, 60)
        print("\n[W14 rows where] SITE 1 keeps %d of %d rows: n %d of %d, r %.4f (by hand %.4f), counts %s"
              % (s.attrs["n_rows"], len(tem_all), got.n, full.n, r_got, r_hand, got.counts), end="")

    def test_6c_where_fails_as_the_other_reads(self):
        """A column the csv lacks: DataError; a condition that keeps no row: WorkspaceError (what load_sem_dataset(where=)
        raises); a condition that is no mapping: DataError. The no-alignment reason is still said under a condition."""
        self.align_all()
        did = self.ids[NAMES[0]]
        for call in (lambda w: self.ws.tem_by_row(self.tid, did, CA, where=w),
                     lambda w: self.ws.tem_common_rows(self.tid, did, [CHECK], CA, where=w)):
            with self.assertRaises(DataError) as c:
                call({"NO_SUCH_COLUMN": ["x"]})
            self.assertIn("NO_SUCH_COLUMN", str(c.exception))
            with self.assertRaises(WorkspaceError) as c:
                call({"SITE": [99]})
            self.assertIn("SITE", str(c.exception))
            with self.assertRaises(DataError):
                call(["SITE", 1])
        with self.assertRaises(WorkspaceError):
            self.ws.load_sem_dataset(did, carearea=CA, where={"SITE": [99]})          # the other read's own failure
        s = self.ws.tem_by_row(None, did, CA, where={"SITE": [1]})
        self.assertEqual((len(s), s.attrs["n"], s.attrs["reason"]), (600, 0, "No TEM is chosen."))
        got = self.ws.tem_common_rows(None, did, [CHECK], CA, where={"SITE": [1]})
        self.assertEqual((got.n, got.reason, got.where), (0, "No TEM is chosen.", [["SITE", ["1"]]]))
        self.assertEqual(got.counts[CHECK], 600)

    def test_7_cost_cold_and_warm(self):
        """The job's cost on a fresh workspace over the same files: cold = site book built from the caches (the csv is
        read, the facts built), warm = the book in memory."""
        d = tempfile.mkdtemp(prefix="semlab_tembyrow_cold_")
        try:
            ws, ids, values, mapping = _open(self.root, self.p, d, "cold")
            tid = ws.create_tem_dataset("t", values, mapping.structures, origin="file")
            did = ids[NAMES[0]]
            t0 = time.time()
            _align(ws, tid, did)
            t_align = time.time() - t0
            ws.close()
            ws = Workspace(os.path.join(d, "cold"))        # a new process in effect: no book in memory, caches on disk
            t0 = time.time()
            s = ws.tem_by_row(tid, did, CA)
            cold_disk = time.time() - t0
            t0 = time.time()
            s2 = ws.tem_by_row(tid, did, CA)
            warm = time.time() - t0
            t0 = time.time()
            ws.tem_common_rows(tid, did, [CHECK], CA)
            warm_common = time.time() - t0
            pd.testing.assert_series_equal(s, s2)
            self.assertEqual(s.attrs["n"], 60)
            print("\n[W9 tem by row cost] 1200 rows of one csv: first call after a new Workspace (caches on disk, book "
                  "built) %.3f s, warm tem_by_row %.3f s, tem_common_rows %.3f s (the alignment and its caches %.2f s)"
                  % (cold_disk, warm, warm_common, t_align), end="")
            self.assertLess(warm, 1.0)
            ws.close()
        finally:
            shutil.rmtree(d, ignore_errors=True)


class ImageFeaturesTest(LP._Fsw):
    """Kept IMG_ features (`position_features`) beside the csv's own: the common rows hold the positions where all
    have a value; a table that does not hold refuses, saying so."""

    def setUp(self):
        super().setUp()
        p = os.path.join(self.root, *self.p["tem"]["file"].split("/"))
        sniff = sniff_tem_csv(p)
        self.tid = self.ws.create_tem_dataset("t%d" % time.time_ns(), load_tem_csv(p, sniff.mapping),
                                              sniff.mapping.structures, origin="file")
        _align(self.ws, self.tid, self.did)

    def keep(self, nan_at=()):
        rs = LP._roiset()
        self.ws.set_roi_set(CA, rs)
        self.ws.set_refined(self.did, CA, self.result())
        keys = np.concatenate([np.array(self.e["sites"][str(s)]["srcrow"], dtype=np.int64) for s in LP.SITES])
        sites = np.concatenate([np.full(len(self.e["sites"][str(s)]["srcrow"]), s) for s in LP.SITES])
        val = np.linspace(0.0, 1.0, len(keys))
        val[np.isin(keys, list(nan_at))] = np.nan
        table = pd.DataFrame({"SRCROW": keys, "SITE": sites, "IMG_internal_core_mean": val})
        sig = {"roiset_digest": rs.digest(), "channels": [LP.CHANNEL], "norm": "raw"}
        return self.ws.set_position_features(self.did, CA, table, signature=sig, refined=True, made_by="test")

    def test_common_rows_with_image_features_under_a_condition(self):
        """W14-data-rows-level2: an image feature column is cut by the same condition (the rows of SITE 1 only)."""
        truth = self.p["tem"]["by_csv"][LP.CSV]["numbers"]
        self.assertTrue(self.keep())
        img = "IMG_internal_core_mean"
        site1 = set(int(x) for x in self.e["sites"]["1"]["srcrow"])
        want = sorted(set(truth["srcrow"]) & site1)
        got = self.ws.tem_common_rows(self.tid, self.did, [CHECK, img], CA, where={"SITE": [1]})
        self.assertEqual(sorted(got.rows.index.tolist()), want)
        self.assertEqual(got.n, len(want))
        self.assertLess(got.n, truth["n"])
        self.assertEqual(got.counts[img], len(site1))             # the dropped rows are in no count
        self.assertEqual(got.where, [["SITE", ["1"]]])

    def test_common_rows_with_image_features(self):
        truth = self.p["tem"]["by_csv"][LP.CSV]["numbers"]
        self.assertTrue(self.keep())
        img = "IMG_internal_core_mean"
        got = self.ws.tem_common_rows(self.tid, self.did, [CHECK, img], CA)
        self.assertEqual((got.n, got.reason), (truth["n"], ""))
        self.assertEqual(sorted(got.rows.index.tolist()), sorted(truth["srcrow"]))
        gl_only = self.ws.tem_common_rows(self.tid, self.did, [CHECK], CA)
        self.assertEqual(got.n, gl_only.n)                         # the same rows for GL and the image feature
        holes = truth["srcrow"][:7]
        self.assertTrue(self.keep(nan_at=holes))
        fewer = self.ws.tem_common_rows(self.tid, self.did, [CHECK, img], CA)
        self.assertEqual(fewer.n, truth["n"] - 7)
        self.assertEqual(fewer.counts[img], 1200 - 7)
        self.assertEqual(fewer.with_tem[img], truth["n"] - 7)
        self.assertEqual(fewer.with_tem[CHECK], truth["n"])
        # a table that does not hold (the point in use changed) refuses and says why; so does an unknown IMG_ name
        with self.assertRaises(WorkspaceError) as c:
            self.ws.tem_common_rows(self.tid, self.did, [CHECK, "IMG_nothing"], CA)
        self.assertIn("IMG_nothing", str(c.exception))
        self.ws.set_refined_point(self.did, CA, "centre")
        with self.assertRaises(WorkspaceError) as c:
            self.ws.tem_common_rows(self.tid, self.did, [CHECK, img], CA)
        self.assertIn("do not hold", str(c.exception))
        self.ws.set_refined_point(self.did, CA, "peak")
        self.ws.clear_position_features(self.did, CA)
        with self.assertRaises(WorkspaceError):
            self.ws.tem_common_rows(self.tid, self.did, [img], CA)
        print("\n[W9 tem by row] GL + IMG feature: n %d, with 7 positions of the image feature empty n %d"
              % (got.n, fewer.n), end="")


if __name__ == "__main__":
    unittest.main()
