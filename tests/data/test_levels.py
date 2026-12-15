"""W2d: the two levels (D-12), the owner's present TEM (D-13), the die-column guess (contracts 1.4).

build_die_table (DIE level), build_predict_table (the STR rows of every die), the report's TEM counts,
and sniff_tem_csv on a price column."""
import os
import shutil
import tempfile
import time
import unittest

import numpy as np
import pandas as pd

from semlab.data import (LEVELS, AlignmentSpec, ModelTable, add_local_coords, build_die_table, build_model_table,
                         build_predict_table, die_aggregate, load_tem_csv, location_groups, sniff_csv,
                         sniff_tem_csv)
from tests._timing import check_budget, quiet_baseline
from tests.data import synth

KEYS = ["LOTID", "WAFERID", "XINDEX", "YINDEX"]
PREDICT_BUDGET = 3.0


def _print(text):
    print("\n[levels] " + text, end="")


class _Real(object):
    """The `real` grid (30 x 20, 50 dies, care area LE500), built once."""
    _c = None

    @classmethod
    def get(cls):
        if cls._c is None:
            R = synth.Real("grid")
            df, _ = add_local_coords(R.loaded("LE500"))
            groups = location_groups(df, synth.FEATURES)
            cls._c = (R, df, groups)
        return cls._c


def _spec(t):
    return AlignmentSpec(*t)


class DieTableTest(unittest.TestCase):
    def test_level_and_shape(self):
        R, df, groups = _Real.get()
        tem, _ = R.case("grid_row_full")
        dt = build_die_table(df, synth.FEATURES, tem)
        self.assertIsInstance(dt, ModelTable)
        self.assertEqual(LEVELS, ("STR", "DIE"))
        self.assertEqual(dt.level, "DIE")
        self.assertEqual(list(dt.df.columns[:9]), ["LOTID", "WAFERID", "XINDEX", "YINDEX", "STRUCTURE", "ORD",
                                                   "SITE", "TEM", "N_TEM"])
        self.assertEqual(len(dt.df), 50)
        self.assertEqual(int((dt.df["N_TEM"] > 0).sum()), 24)
        self.assertEqual(set(dt.df.loc[dt.df["N_TEM"] > 0, "N_TEM"]), {20})
        self.assertTrue(dt.df.loc[dt.df["N_TEM"] == 0, "TEM"].isna().all())
        self.assertTrue((dt.df["STRUCTURE"] == "").all() and (dt.df["ORD"] == -1).all())
        # TEM is the die mean of its structures
        means = tem.groupby(KEYS)["TEM"].mean().rename("m").reset_index()
        m = dt.df.merge(means, on=KEYS)
        self.assertTrue(np.allclose(m["TEM"], m["m"]))
        # one site per die
        sites = df.groupby(KEYS)["SITE"].min().rename("s").reset_index()
        m = dt.df.merge(sites, on=KEYS)
        self.assertTrue((m["SITE"] == m["s"]).all())
        self.assertEqual((dt.report["n_dies_with_tem"], dt.report["n_wafers_with_tem"]), (24, 2))
        self.assertEqual(dt.report["n_rows"], 50)

    def test_no_tem(self):
        R, df, groups = _Real.get()
        dt = build_die_table(df, synth.FEATURES, None)
        self.assertEqual(len(dt.df), 50)
        self.assertTrue(dt.df["TEM"].isna().all())
        self.assertEqual(int(dt.df["N_TEM"].sum()), 0)
        self.assertEqual(dt.report["n_dies_with_tem"], 0)
        self.assertFalse(any("with TEM" in w for w in dt.report["warnings"]))  # no TEM given: nothing to warn

    def test_one_value_per_die(self):
        R, df, groups = _Real.get()
        tem, _ = R.case("per_die")
        dt = build_die_table(df, synth.FEATURES, tem)  # no alignment given
        self.assertEqual(set(dt.df["N_TEM"]), {1})
        m = dt.df.merge(tem[KEYS + ["TEM"]].rename(columns={"TEM": "v"}), on=KEYS)
        self.assertTrue(np.allclose(m["TEM"], m["v"]))

    def test_all_equals_die_aggregate(self):
        R, df, groups = _Real.get()
        tem, _ = R.case("grid_row")
        for how in ("mean", "median"):
            dt = build_die_table(df, synth.FEATURES, tem, how=how)
            agg = die_aggregate(df, synth.FEATURES, how).sort_values(KEYS).reset_index(drop=True)
            self.assertEqual(dt.features, synth.FEATURES)
            self.assertTrue(np.allclose(dt.df[dt.features].to_numpy(), agg[dt.features].to_numpy(), equal_nan=True))

    def test_aligned_equals_the_str_rows_mean(self):
        R, df, groups = _Real.get()
        A, B, C = groups
        tem, exp = R.case("grid_row")
        al = {A.key: _spec(exp)}
        dt = build_die_table(df, synth.FEATURES, tem, "aligned", al)
        mt = build_model_table(df, synth.FEATURES, tem, al)
        str_mean = mt.df.groupby(KEYS)[A.features].mean().reset_index()
        m = dt.df.merge(str_mean, on=KEYS, suffixes=("", "_str"))
        self.assertEqual(len(m), 24)
        for f in A.features:
            self.assertTrue(np.allclose(m[f], m[f + "_str"]), f)
        # B and C have no spec: every position (die_aggregate), and named
        agg = die_aggregate(df, B.features + C.features).sort_values(KEYS).reset_index(drop=True)
        self.assertTrue(np.allclose(dt.df[B.features + C.features].to_numpy(), agg[B.features + C.features].to_numpy()))
        self.assertEqual(sorted(dt.report["unaligned_groups"]), sorted([B.name, C.name]))
        # the dies without TEM use the same series positions: row 7, columns 2..17
        no_tem = dt.df.loc[dt.df["N_TEM"] == 0].iloc[0]
        cells = df.loc[(df["WAFERID"] == no_tem["WAFERID"]) & (df["XINDEX"] == no_tem["XINDEX"])
                       & (df["YINDEX"] == no_tem["YINDEX"]) & df["GLR_FSW_L0"].notna()]
        rid = cells["RELATIVEID"].to_numpy() - 1
        on = (R.rc[rid, 0] == 7) & (R.rc[rid, 1] >= 2) & (R.rc[rid, 1] <= 17)
        self.assertEqual(int(on.sum()), 16)
        self.assertAlmostEqual(no_tem["GLR_FSW_L0"], cells.loc[on, "GLR_FSW_L0"].mean())
        # a die kind spec falls back to every position
        dk = build_die_table(df, synth.FEATURES, tem, "aligned", {A.key: AlignmentSpec(kind="die")})
        agg = die_aggregate(df, A.features).sort_values(KEYS).reset_index(drop=True)
        self.assertTrue(np.allclose(dk.df[A.features].to_numpy(), agg[A.features].to_numpy()))

    def test_bad_arguments(self):
        R, df, groups = _Real.get()
        from semlab.data import DataError
        with self.assertRaises(DataError):
            build_die_table(df, synth.FEATURES, None, die_features="some")
        with self.assertRaises(DataError):
            build_die_table(df, synth.FEATURES, None, how="mode")
        with self.assertRaises(DataError):
            build_predict_table(df, synth.FEATURES, {}, positions="cells")


class PredictTableTest(unittest.TestCase):
    def test_series_and_all(self):
        R, df, groups = _Real.get()
        A, B, C = groups
        tem, exp = R.case("grid_row")
        al = {A.key: _spec(exp)}
        ps = build_predict_table(df, synth.FEATURES, al, positions="series", tem=tem)
        self.assertEqual(ps.level, "STR")
        self.assertEqual(list(ps.df.columns[:12]), ["LOTID", "WAFERID", "XINDEX", "YINDEX", "STRUCTURE", "ORD",
                                                    "SITE", "TEM", "ROW", "COL", "XLOCAL", "YLOCAL"])
        self.assertEqual(len(ps.df), 50 * 20)
        one = ps.df.loc[(ps.df["WAFERID"] == "W01") & (ps.df["XINDEX"] == 0) & (ps.df["YINDEX"] == 0)]
        self.assertEqual(one["COL"].tolist(), list(range(20)))
        self.assertEqual(one["ORD"].tolist(), list(range(-2, 18)))  # offset +2: two cells before T1
        self.assertEqual(set(one["ROW"]), {7})
        on = (one["ORD"] >= 0) & (one["ORD"] < 16)
        self.assertEqual(one.loc[on, "STRUCTURE"].tolist(), ["T%d" % (k + 1) for k in range(16)])
        self.assertTrue((one.loc[~on, "STRUCTURE"] == "").all())
        self.assertFalse(ps.df["GLR_FSW_L0"].isna().any())
        self.assertEqual(int(ps.df["TEM"].notna().sum()), len(tem))
        self.assertEqual(ps.report["n_dies_with_tem"], 24)

        base = [quiet_baseline()]
        t0 = time.perf_counter()
        pa = build_predict_table(df, synth.FEATURES, al, positions="all", tem=tem)
        dt = time.perf_counter() - t0
        base.append(quiet_baseline())
        _print("build_predict_table positions='all' on 50 dies: %d rows in %.3f s (budget %.0f s)"
               % (len(pa.df), dt, PREDICT_BUDGET))
        self.assertEqual(len(pa.df), 50 * 600)
        self.assertFalse(pa.df["GLR_FSW_L0"].isna().any())
        off = pa.df["ROW"] != 7
        self.assertTrue((pa.df.loc[off, "ORD"] == -1).all())
        self.assertTrue(pa.df.loc[off, "TEM"].isna().all())
        self.assertEqual(int(pa.df["TEM"].notna().sum()), len(tem))
        # the cell value is the SEM value at that position
        r = pa.df.iloc[4321]
        pos = df.loc[(df["WAFERID"] == r["WAFERID"]) & (df["XINDEX"] == r["XINDEX"]) & (df["YINDEX"] == r["YINDEX"])
                     & (df["RELATIVEID"] == int(r["ROW"]) * synth.GRID_COLS + int(r["COL"]) + 1)]
        self.assertAlmostEqual(pos["GLR_FSW_L0"].iloc[0], r["GLR_FSW_L0"])
        # last: a miss on a loaded machine skips the test, after every check above has run
        check_budget(self, dt, PREDICT_BUDGET, "[levels] build_predict_table positions='all'", base)

    def test_model_table_rows_are_series_rows_with_tem(self):
        R, df, groups = _Real.get()
        A, B, C = groups
        for case in ("grid_row", "grid_row_reversed", "grid_long", "grid_col"):
            tem, exp = R.case(case)
            al = {A.key: _spec(exp), C.key: AlignmentSpec(kind="die")}
            mt = build_model_table(df, synth.FEATURES, tem, al)
            ps = build_predict_table(df, synth.FEATURES, al, positions="series", tem=tem)
            s = ps.df.loc[ps.df["TEM"].notna()].sort_values(KEYS + ["ORD"]).reset_index(drop=True)
            # the TEM values that found no SEM partner (grid_long's invented ends) are only in the model table
            m = mt.df.dropna(subset=["GLR_FSW_L0"]).sort_values(KEYS + ["ORD"]).reset_index(drop=True)
            self.assertEqual(len(s), len(m), case)
            self.assertEqual(list(s.columns[:8]), list(m.columns[:8]))
            for c in ["LOTID", "WAFERID", "STRUCTURE"]:
                self.assertEqual(s[c].tolist(), m[c].tolist(), case)
            for c in ["XINDEX", "YINDEX", "ORD", "SITE", "TEM"] + mt.features:
                self.assertTrue(np.allclose(s[c].to_numpy(dtype=float), m[c].to_numpy(dtype=float), equal_nan=True),
                                "%s %s" % (case, c))
            self.assertEqual(mt.features, ps.features)

    def test_second_group_on_its_own_spec(self):
        R, df, groups = _Real.get()
        A, B, C = groups
        tem, exp = R.case("grid_row")
        # B is a 6 x 10 grid: aligned on its row 2 forward from position 0, ordinals 0..9 have a partner
        al = {A.key: _spec(exp), B.key: AlignmentSpec("series", "row", 2, False, 0)}
        ps = build_predict_table(df, synth.FEATURES, al, positions="series", tem=tem)
        f = B.features[0]
        has = (ps.df["ORD"] >= 0) & (ps.df["ORD"] < 10)
        self.assertFalse(ps.df.loc[has, f].isna().any())
        self.assertTrue(ps.df.loc[~has, f].isna().all())
        mt = build_model_table(df, synth.FEATURES, tem, al)
        s = ps.df.loc[ps.df["TEM"].notna()].sort_values(KEYS + ["ORD"]).reset_index(drop=True)
        m = mt.df.sort_values(KEYS + ["ORD"]).reset_index(drop=True)
        self.assertTrue(np.allclose(s[f].to_numpy(), m[f].to_numpy(), equal_nan=True))
        pa = build_predict_table(df, synth.FEATURES, al, positions="all", tem=tem)
        self.assertTrue(pa.df.loc[pa.df["ROW"] != 7, f].isna().all())

    def test_csv_lacking_the_series(self):
        sem, tem = synth.make_data()
        df, _ = add_local_coords(synth.as_loaded(sem))
        A = location_groups(df, synth.FEATURES)[0]
        ps = build_predict_table(df, synth.FEATURES, {A.key: AlignmentSpec("series", "row", 7, False, 0)}, tem=tem)
        self.assertEqual(len(ps.df), 0)
        hits = [w for w in ps.report["warnings"] if "row 7 does not exist" in w]
        self.assertEqual(len(hits), 1)
        self.assertIn("rows 0..1", hits[0])
        dt = build_die_table(df, synth.FEATURES, tem, "aligned", {A.key: AlignmentSpec("series", "row", 7)})
        self.assertTrue(dt.df["GLR_FSW_L0"].isna().all())
        self.assertTrue(any("row 7 does not exist" in w for w in dt.report["warnings"]))

    def test_without_tem(self):
        R, df, groups = _Real.get()
        A = groups[0]
        ps = build_predict_table(df, synth.FEATURES, {A.key: AlignmentSpec("series", "row", 7, False, 2)})
        self.assertEqual(len(ps.df), 1000)
        self.assertTrue(ps.df["TEM"].isna().all())
        self.assertTrue((ps.df["STRUCTURE"] == "").all())
        self.assertEqual(ps.df["ORD"].iloc[:20].tolist(), list(range(-2, 18)))


class ThinTemTest(unittest.TestCase):
    """Brief item 5 and D-13: two dies with TEM, one on each wafer."""

    def test_two_dies(self):
        R, df, groups = _Real.get()
        A = groups[0]
        tem, exp = R.case("grid_row_2dies")
        self.assertEqual(len(tem), 40)
        al = {A.key: _spec(exp)}
        for mt in (build_model_table(df, synth.FEATURES, tem, al), build_die_table(df, synth.FEATURES, tem),
                   build_predict_table(df, synth.FEATURES, al, tem=tem)):
            self.assertEqual((mt.report["n_dies_with_tem"], mt.report["n_wafers_with_tem"]), (2, 2), mt.level)
            hits = [w for w in mt.report["warnings"] if w.startswith("2 dies with TEM")]
            self.assertEqual(len(hits), 1, mt.report["warnings"])
        mt = build_model_table(df, synth.FEATURES, tem, al)
        self.assertEqual(len(mt.df), 40)
        self.assertFalse(mt.df["GLR_FSW_L0"].isna().any())

    def test_many_dies_no_warning(self):
        R, df, groups = _Real.get()
        tem, exp = R.case("grid_row")
        mt = build_model_table(df, synth.FEATURES, tem, {groups[0].key: _spec(exp)})
        self.assertEqual(mt.report["n_dies_with_tem"], 24)
        self.assertFalse(any("with TEM" in w for w in mt.report["warnings"]))


class DieColumnGuessTest(unittest.TestCase):
    """contracts 1.4: a column of decimal numbers is not guessed as the die column."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="semlab_lvl_")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def write(self, name, text):
        p = os.path.join(self.dir, name)
        with open(p, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        return p

    def test_price_column_is_not_a_die(self):
        p = self.write("shop.csv", "name,qty,price\napple,3,2.50\npear,1,3.75\nplum,12,0.40\n")
        self.assertIsNone(sniff_tem_csv(p).mapping)
        self.assertNotEqual(sniff_csv(p).kind, "tem_csv")
        # one value reading as a number is enough to rule a column out
        p = self.write("mixed.csv", 'where,A\n"2,50",1.0\n2.50,2.0\n')
        self.assertIsNone(sniff_tem_csv(p).mapping)

    def test_named_die_column_is_still_read(self):
        p = self.write("t.csv", "die,T1\n2.5,31.0\n3.-1,30.0\n")
        m = sniff_tem_csv(p).mapping
        self.assertEqual(m.die, "die")
        m.default_lot, m.default_wafer = "L", "W"
        long = load_tem_csv(p, m)
        self.assertEqual(sorted(zip(long["XINDEX"], long["YINDEX"])), [(2, 5), (3, -1)])

    def test_labels_still_found_by_content(self):
        p = self.write("t.csv", "where,A\nX2Y-1,1.0\n\"3,-1\",1.5\n")
        self.assertEqual(sniff_tem_csv(p).mapping.die, "where")


if __name__ == "__main__":
    unittest.main()
