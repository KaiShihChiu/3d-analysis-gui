"""W3-data-predict-time (E-315): Predict on many large csv, the data calls of one csv.

- `inference_output(predict_table=)` reads build_predict_table's local coordinates, groups and grids of the same
  frame instead of computing them again: the same output, frame for frame; a table of another frame is not read.
- `build_predict_table(groups=)` takes the member's own groups the caller has: the same table.
- the text read again (`_read_kept`) reads only the written columns, a block of rows at a time: the same cells
  as the whole read then the selection, with a repeated header name, without a care area column, and with
  ragged rows (the whole read, as before).
- the joins on die numbers (`_die_ids`, `_wafer_mask`) read the dies as the text keys did.
Cases: a collection of two csv of two care areas (D-39, one member at a time and the whole stack) and each csv
alone, with the project alignment stored from the collection (anchored)."""
import dataclasses
import os
import shutil
import tempfile
import unittest

import numpy as np
import pandas as pd

from semlab.data import (ALL_SEM, AlignmentSpec, Workspace, add_local_coords, build_predict_table,
                         feature_points, inference_output, location_groups, position_grid, search_alignment)
from semlab.data import inference as I
from semlab.data.dataset import _wafer_mask
from semlab.data.schema import CAREAREA, DIE_KEYS, normalize_carearea
from tests.data import synth

MAIN = "GLR_FSW_L0"
DIE = AlignmentSpec(kind="die")


def _prediction(pt):
    d = pt.df.copy()
    v = pd.to_numeric(d[MAIN], errors="coerce").to_numpy(dtype=np.float64)
    d["TEM_PRED"] = 20.0 + v + 0.001 * d["XINDEX"].astype(float) + 0.0001 * d["YINDEX"].astype(float)
    d["SEEN"] = np.where(d["XINDEX"].to_numpy() % 2 == 0, "train", "new")
    return d


class PredictTableReuseTest(unittest.TestCase):
    """Two csv (LOT01 and LOT02 of the real grid layout, each with LE500 and LE1000 rows); the alignment of group
    A found on the collection and anchored; the other groups one value per die."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="semlab-predict-time-")
        a = synth.Real("grid", seed=7)
        b = synth.Real("grid", seed=8, profile_seed=7, wafers=synth.LOT02_WAFERS)
        for name, r in (("LOT01_grid", a), ("LOT02_grid", b)):
            synth.write_csv(r.sem, os.path.join(cls.tmp, "data", "sem", name + ".csv"))
        cls.tem = pd.concat([a.case("grid_row")[0], b._long(b.tem_dies(), [b.position(7, c) for c in range(2, 18)])],
                            ignore_index=True)
        ws = cls.ws = Workspace(os.path.join(cls.tmp, "ws"))
        ws.scan_source(ws.add_source(os.path.join(cls.tmp, "data")))
        synth.by_ids(ws)   # the TEM of the files' lot and wafer (W5)
        cls.plan = ws.collection_plan(ALL_SEM, carearea="LE500")
        cls.feats = list(cls.plan.features)
        whole = ws.load_sem_collection(ALL_SEM, carearea="LE500")
        local = add_local_coords(whole.df)[0]
        pts, grid = position_grid(feature_points(local, MAIN))
        p = pts[DIE_KEYS + ["ROW", "COL"]].copy()
        p["value"] = pts["value"].to_numpy()
        spec = AlignmentSpec.from_json(search_alignment(p, cls.tem, grid, MAIN).best.spec.to_json())
        cls.aligns = {g.key: (spec if MAIN in g.features else DIE) for g in location_groups(local, cls.feats)}
        cls.whole = whole

    @classmethod
    def tearDownClass(cls):
        cls.ws.close()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def _both(self, table, frame, **bpt):
        pt = build_predict_table(frame, self.feats, self.aligns, {}, positions="all", tem=self.tem, **bpt)
        pdf = _prediction(pt)
        kw = dict(tem=self.tem, alignments=self.aligns, wafer_alignments={}, extra={"MODEL": "m", "LEVEL": "STR"},
                  carearea="LE500")
        return pt, inference_output(table, pdf, **kw), inference_output(table, pdf, predict_table=pt, **kw)

    def test_fixture(self):
        self.assertEqual(len(self.plan.sources), 2)
        self.assertGreater(len(self.aligns), 1)
        self.assertEqual(sorted(self.ws.collection_careareas(ALL_SEM)), ["LE1000", "LE500"])

    def test_member_output_is_the_same(self):
        for did, name in self.plan.sources:
            table = self.ws.load_sem_member(self.plan, did)
            pt, plain, reused = self._both(table, table.df)
            self.assertIsNotNone(I._placed_of(pt, table.df, table.features), name)
            pd.testing.assert_frame_equal(plain, reused, check_exact=True)
            self.assertEqual(plain.attrs, reused.attrs)
            self.assertTrue(np.isfinite(plain["TEM_PRED"].to_numpy(dtype=float)).any(), name)
            self.assertTrue((plain["HAS_TEM"].fillna(0).to_numpy() == 1).any(), name)

    def test_whole_collection_output_is_the_same(self):
        pt, plain, reused = self._both(self.whole, self.whole.df)
        self.assertIsNotNone(I._placed_of(pt, self.whole.df, self.whole.features))
        pd.testing.assert_frame_equal(plain, reused, check_exact=True)
        self.assertEqual(sorted(plain["SOURCE"].unique()), ["LOT01_grid", "LOT02_grid"])

    def test_csv_alone_two_care_areas(self):
        ds = self.ws.sem_datasets()
        t = self.ws.load_sem(int(ds["id"].iloc[0]))
        keep = (t.df[CAREAREA].map(normalize_carearea) == "LE500").to_numpy()
        alone = dataclasses.replace(t, df=t.df.loc[keep].reset_index(drop=True))
        pt, plain, reused = self._both(alone, alone.df)
        pd.testing.assert_frame_equal(plain, reused, check_exact=True)
        self.assertIn("row(s) of other care areas are not in the output", " ".join(plain.attrs["warnings"]))
        self.assertEqual(len(plain), int(keep.sum()))

    def test_a_table_of_another_frame_is_not_read(self):
        did = self.plan.sources[0][0]
        table = self.ws.load_sem_member(self.plan, did)
        pt = build_predict_table(table.df, self.feats, self.aligns, {}, positions="all", tem=self.tem)
        other = self.ws.load_sem_member(self.plan, did)             # equal rows, another frame object
        self.assertIsNone(I._placed_of(pt, other.df, other.features))
        self.assertIsNone(I._placed_of(pt, table.df.iloc[:10], table.features))
        kw = dict(tem=self.tem, alignments=self.aligns, carearea="LE500")
        pd.testing.assert_frame_equal(inference_output(other, _prediction(pt), **kw),
                                      inference_output(other, _prediction(pt), predict_table=pt, **kw),
                                      check_exact=True)

    def test_groups_given_give_the_same_table(self):
        for did, name in self.plan.sources:
            frame = self.ws.load_sem_member(self.plan, did).df
            own = location_groups(frame, self.feats)          # as builder-ui's _member_keys reads them
            a = build_predict_table(frame, self.feats, self.aligns, {}, positions="all", tem=self.tem)
            b = build_predict_table(frame, self.feats, self.aligns, {}, positions="all", tem=self.tem, groups=own)
            pd.testing.assert_frame_equal(a.df, b.df, check_exact=True)
            self.assertEqual(a.report, b.report)
            self.assertEqual([g.label for g in own], [g.label for g in location_groups(frame, self.feats)])


class TextReadTest(unittest.TestCase):
    """_read_kept against the whole read then the selection (the code before W3-data-predict-time)."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="semlab-read-kept-")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _write(self, text):
        p = os.path.join(self.tmp, "x.csv")
        with open(p, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        return p

    def _old(self, path, skip, keep_of):
        text = I._read_text(path)
        keep = np.asarray(keep_of(text, 0), dtype=bool)
        return text.loc[keep, [c for c in text.columns if c not in skip]].reset_index(drop=True), \
            np.flatnonzero(keep), len(text)

    def _same(self, path, skip, keep_of, chunk):
        old = I.TEXT_CHUNK_ROWS
        I.TEXT_CHUNK_ROWS = chunk
        try:
            got = I._read_kept(path, set(skip), keep_of)
        finally:
            I.TEXT_CHUNK_ROWS = old
        want = self._old(path, skip, keep_of)
        pd.testing.assert_frame_equal(got[0], want[0], check_exact=True)
        np.testing.assert_array_equal(got[1], want[1])
        self.assertEqual(got[2], want[2])
        return got

    def test_columns_and_blocks(self):
        rows = ["A,B,A,CAREAREA,F"]
        for i in range(23):
            rows.append("x%d,%s,%d,%s,%s" % (i, "" if i % 5 == 0 else "0.10", i, "LE500" if i % 3 else "le1000",
                                            "-999" if i % 2 else "1.5"))
        p = self._write("\n".join(rows) + "\n\n")

        def ca(block, first):
            return block["CAREAREA"].map(normalize_carearea).to_numpy() == "LE500"
        for chunk in (4, 7, 100):
            got = self._same(p, {"F"}, ca, chunk)
            self.assertEqual(list(got[0].columns), ["A", "B", "A.1", "CAREAREA"])
            self.assertEqual(got[0]["B"].tolist()[:2], ["0.10", "0.10"])   # the file's own text
        loaded = np.array([0, 4, 22])
        got = self._same(p, set(), lambda b, f: np.isin(np.arange(f, f + len(b)), loaded), 5)
        np.testing.assert_array_equal(got[1], loaded)

    def test_ragged_rows_read_whole(self):
        p = self._write("A,B,C\n1,2,3\n4,5\n6,7,8\n")
        self._same(p, {"C"}, lambda b, f: np.ones(len(b), dtype=bool), 2)

    def test_empty_file(self):
        p = self._write("A,B\n")
        got = I._read_kept(p, {"B"}, lambda b, f: np.ones(len(b), dtype=bool))
        self.assertEqual((len(got[0]), got[2]), (0, 0))


class DieNumbersTest(unittest.TestCase):

    def test_die_ids_and_wafer_mask(self):
        df = pd.DataFrame({"LOTID": pd.Categorical(["L1", "L1", "L2", "L1", "L2", "L1"]),
                           "WAFERID": ["W1", "W1", "W1", "W2", "W1", "W1"],
                           "XINDEX": [1, 1, 1, 1, 1, 2], "YINDEX": [0, 0, 0, 0, 0, 0]})
        ids, dies = I._die_ids(df)
        self.assertEqual(ids.tolist(), [0, 0, 1, 2, 1, 3])
        self.assertEqual(list(dies.itertuples(index=False, name=None)),
                         [("L1", "W1", 1, 0), ("L2", "W1", 1, 0), ("L1", "W2", 1, 0), ("L1", "W1", 2, 0)])
        text = df.assign(LOTID=df["LOTID"].astype(str))     # the same dies spelled as text: one numbering
        self.assertEqual(I._die_ids(text)[0].tolist(), ids.tolist())
        np.testing.assert_array_equal(I._ids_in(text.iloc[::-1], dies), ids[::-1])
        for w in ([("L1", "W1")], [("L2", "W1"), ("L1", "W2")], []):
            lab = (df["LOTID"].astype(str) + "|" + df["WAFERID"].astype(str)).to_numpy()
            np.testing.assert_array_equal(_wafer_mask(df, w), np.isin(lab, ["%s|%s" % x for x in w]))
        # a missing lot reads as its text does (pandas 2: "nan"; pandas 3 keeps it missing): as before
        nan = pd.DataFrame({"LOTID": ["L1", np.nan, np.nan], "WAFERID": ["W1", "W1", "W1"]})
        lab = (nan["LOTID"].astype(str) + "|" + nan["WAFERID"].astype(str)).to_numpy()
        np.testing.assert_array_equal(_wafer_mask(nan, [("nan", "W1")]), np.isin(lab, ["nan|W1"]))


if __name__ == "__main__":
    unittest.main()
