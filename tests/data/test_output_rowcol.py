"""W3-data-output-rowcol (E-155): a member csv's inference output file holds ROW and COL of its own grid.

The saved files are one per original csv (D-28), so the rows of a file describe that file: the same ROW
and COL per row whatever other csv were selected with it. The structure a row is paired with (ORD,
STRUCTURE), the predictions and TEM do not change. Cases: a collection of two csv whose extents differ
(each member's file against the file of that member alone, cell for cell), and sample_data (LOT01_W01 in
All SEM csv: Row 7 and its own columns for T1..T3 of grid_row, not the collection's Row 8)."""
import json
import os
import shutil
import tempfile
import time
import unittest

import numpy as np
import pandas as pd

from semlab.data import (ALL_SEM, AlignmentSpec, Workspace, add_local_coords, build_predict_table,
                         expand_careareas, feature_points, inference_output, load_tem_csv, location_groups,
                         position_grid, search_alignment, sniff_csv, sniff_tem_csv, write_inference_csv)
from semlab.data.schema import DIE_KEYS
from tests.data import synth

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SAMPLE = os.path.join(ROOT, "sample_data")
MAIN = "GLR_FSW_L0"
DIE = AlignmentSpec(kind="die")


def _groups(df):
    """{group key: spec placeholder}: group A gets the series spec, the others one value per die."""
    return location_groups(add_local_coords(df)[0], synth.FEATURES)


def _alignments(df, spec, others=True):
    """Group A: `spec`; the other groups one value per die (others=False: not aligned)."""
    return {g.key: (spec if MAIN in g.features else DIE) for g in _groups(df) if others or MAIN in g.features}


def _search(df, tem):
    pts, grid = position_grid(feature_points(add_local_coords(df)[0], MAIN))
    p = pts[DIE_KEYS + ["ROW", "COL"]].copy()
    p["value"] = pts["value"].to_numpy()
    return AlignmentSpec.from_json(search_alignment(p, tem, grid, MAIN).best.spec.to_json())


def _prediction(pt):
    """A prediction that is a function of the measured values and the die, not of the frame's numbers:
    what any model gives for the same row on any selection."""
    d = pt.df.copy()
    v = pd.to_numeric(d[MAIN], errors="coerce").to_numpy(dtype=np.float64) if MAIN in d.columns else 0.0
    d["TEM_PRED"] = 20.0 + v + 0.001 * d["XINDEX"].astype(float) + 0.0001 * d["YINDEX"].astype(float)
    d["SEEN"] = "train"
    return d


def _output(table, df, tem, spec, carearea=None, others=True):
    al = _alignments(df, spec, others)
    pt = build_predict_table(df, list(table.features), al, positions="all", tem=tem)
    return inference_output(table, _prediction(pt), tem=tem, alignments=al, carearea=carearea)


def _files(out, folder):
    paths = write_inference_csv(out, folder)
    return {os.path.basename(p): pd.read_csv(p, encoding="utf-8-sig", low_memory=False) for p in paths}


class TwoExtentsTest(unittest.TestCase):
    """big: group A on rows 0..29 and columns 0..19; small: rows 2..29 and columns 1..19. On their
    collection small's rows carry big's numbering (row r + 2, column c + 1) unless written on its own grid."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="semlab-out-rowcol-")
        big = synth.Real("grid", seed=7, careareas=("LE500",))
        small = synth.Real("grid", seed=8, profile_seed=7, wafers=synth.LOT02_WAFERS, careareas=("LE500",))
        s = small.sem
        rid = s["RELATIVEID"].to_numpy()
        rc = small.rc[np.clip(rid - 1, 0, 599)]
        drop = (rid <= 600) & (np.isin(rc[:, 0], [0, 1]) | (rc[:, 1] == 0))
        cls.paths = {}
        for name, sem in (("big", big.sem), ("small", s.loc[~drop].reset_index(drop=True))):
            p = os.path.join(cls.tmp, "data", "sem", name + ".csv")
            synth.write_csv(sem, p)
            cls.paths[name] = p
        cls.tem = pd.concat([big.case("grid_row")[0], small._long(small.tem_dies(),
                                                                  [small.position(7, c) for c in range(2, 18)])],
                            ignore_index=True)
        ws = cls.ws = Workspace(os.path.join(cls.tmp, "ws"))
        ws.scan_source(ws.add_source(os.path.join(cls.tmp, "data")))
        synth.by_ids(ws)   # E-155's numbers with the TEM of the files' lot and wafer (W5: test_wafer_by by dataset)
        ds = ws.sem_datasets()
        ids = {n: int(i) for n, i in zip(ds["name"], ds["id"])}
        cls.tables = {"both": ws.load_sem_collection(ALL_SEM)}
        for n in ("big", "small"):
            cls.tables[n] = ws.load_sem(ids[n])
        # the spec the user stores from the collection view (anchored)
        cls.spec = _search(cls.tables["both"].df, cls.tem)
        cls.outs = {}
        t0 = time.perf_counter()
        for k, t in cls.tables.items():
            cls.outs[k] = _output(t, t.df, cls.tem, cls.spec)
        cls.t_out = time.perf_counter() - t0

    @classmethod
    def tearDownClass(cls):
        cls.ws.close()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_fixture(self):
        for name, p in self.paths.items():
            self.assertEqual(sniff_csv(p).kind, "sem_csv", name)
        self.assertEqual((self.spec.axis, self.spec.index, self.spec.offset), ("row", 7, 2))  # collection numbers

    def test_each_member_file_equals_the_file_of_that_member_alone(self):
        both = _files(self.outs["both"], os.path.join(self.tmp, "out_both"))
        lines = []
        for name in ("big", "small"):
            alone = _files(self.outs[name], os.path.join(self.tmp, "out_" + name))
            fname = name + "_pred.csv"
            self.assertEqual(list(alone), [fname])
            got, want = both[fname], alone[fname]
            self.assertEqual(list(got.columns), list(want.columns), name)
            self.assertEqual(len(got), len(want), name)
            for c in ("ROW", "COL", "ORD", "STRUCTURE"):   # cell for cell, missing in the same rows
                pd.testing.assert_series_equal(got[c], want[c], check_exact=True, obj="%s %s" % (name, c))
            pd.testing.assert_frame_equal(got, want, check_exact=False, rtol=1e-9, obj=name)
            t1 = want.loc[want["STRUCTURE"] == "T1", ["ROW", "COL"]].drop_duplicates()
            lines.append("%s T1 at Row %s Col %s" % (name, t1["ROW"].tolist(), t1["COL"].tolist()))
        # small's own numbers: its row 5 and column 1 are big's (and the collection's) row 7 and column 2
        small = both["small_pred.csv"]
        t1 = small.loc[small["STRUCTURE"] == "T1", ["ROW", "COL"]].drop_duplicates()
        self.assertEqual(t1.values.tolist(), [[5, 1]])
        self.assertEqual(int(small["ROW"].max()), 27)   # 28 rows of its own, not the collection's 30
        print("\n[rowcol a] %s; 3 outputs in %.2f s" % ("; ".join(lines), self.t_out))

    def test_the_other_columns_do_not_move(self):
        """ORD, STRUCTURE, the predictions and TEM of a member's rows are those of the collection's frame."""
        both = self.outs["both"]
        small = both.loc[both["SOURCE"] == "small"].reset_index(drop=True)
        alone = self.outs["small"]
        for c in ("ORD", "STRUCTURE", "TEM_PRED", "TEM", "TEM_DIE", "TEM_PRED_DIE", "HAS_TEM"):
            pd.testing.assert_series_equal(small[c], alone[c], check_exact=False, rtol=1e-9, obj=c)
        self.assertGreater(int(small["TEM"].notna().sum()), 0)


class SampleDataTest(unittest.TestCase):
    """E-155 on sample_data (sem/ and awkward/): LOT01_W01 in the All SEM csv collection gives Row 7 and its own
    columns for T1..T3 of grid_row (the collection's grid calls that row 8)."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="semlab-out-rowcol-sample-")
        with open(os.path.join(SAMPLE, "truth.json")) as fh:
            cls.truth = json.load(fh)
        ws = cls.ws = Workspace(os.path.join(cls.tmp, "ws"))
        for sub in ("sem", "awkward"):          # W6: line/ (another layout) is not registered
            ws.scan_source(ws.add_source(os.path.join(SAMPLE, sub)))
        synth.by_ids(ws)   # E-155's 32 x 25 grid is of the stack by lot + wafer ids (W5)
        ds = ws.sem_datasets()
        cls.ids = {n: int(i) for n, i in zip(ds["name"], ds["id"])}
        p = os.path.join(SAMPLE, "tem", "grid_row.csv")
        cls.tem = load_tem_csv(p, sniff_tem_csv(p).mapping)

    @classmethod
    def tearDownClass(cls):
        cls.ws.close()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_lot01_grid_in_all_csv_is_written_on_its_own_grid(self):
        coll = self.ws.load_sem_collection(ALL_SEM, carearea="LE500")
        spec = _search(coll.df, self.tem)
        self.assertEqual(spec.index, 8)   # E-155: the collection's 32 x 25 grid calls the row 8
        t0 = time.perf_counter()
        # the collection holds only the features every member has (group A's FSW, BSW, TCD), so groups B and
        # C exist on LOT01_W01 alone only: both sides align group A alone, as a project alignment does
        out_all = _output(coll, coll.df, self.tem, spec, carearea="LE500", others=False)
        t_all = time.perf_counter() - t0
        t = self.ws.load_sem(self.ids["LOT01_W01"])
        df = expand_careareas(t.df, t.features, mode="filter", carearea="LE500")[0]
        out_one = _output(t, df, self.tem, spec, carearea="LE500", others=False)
        exp = self.truth["tem_files"]["grid_row"]["expected"]
        got = out_all.loc[out_all["SOURCE"] == "LOT01_W01"].reset_index(drop=True)
        want = out_one.reset_index(drop=True)
        cells = {}
        for s in ("T1", "T2", "T3"):
            rc = got.loc[got["STRUCTURE"] == s, ["ROW", "COL"]].drop_duplicates()
            own = want.loc[want["STRUCTURE"] == s, ["ROW", "COL"]].drop_duplicates()
            self.assertEqual(rc.values.tolist(), own.values.tolist(), s)
            self.assertEqual(rc["ROW"].tolist(), [exp["index"]], s)   # Row 7
            cells[s] = (int(rc["ROW"].iloc[0]), int(rc["COL"].iloc[0]))
        self.assertEqual([c for _r, c in cells.values()], [exp["offset"], exp["offset"] + 1, exp["offset"] + 2])
        for c in ("ROW", "COL", "ORD", "STRUCTURE"):
            pd.testing.assert_series_equal(got[c], want[c], check_exact=True, obj=c)
        for c in ("TEM_PRED", "TEM", "TEM_PRED_DIE", "TEM_DIE"):
            pd.testing.assert_series_equal(got[c], want[c], check_exact=False, rtol=1e-9, obj=c)
        print("\n[rowcol d] LOT01_W01 in All SEM csv: %s (spec %s on the collection); all csv output %.2f s"
              % (cells, spec.label(), t_all))


if __name__ == "__main__":
    unittest.main()
