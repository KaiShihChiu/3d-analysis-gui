import unittest

import numpy as np
import pandas as pd

from semlab.data import (AlignmentError, DataError, DiePitch, add_local_coords, die_aggregate, expand_careareas,
                         feature_points, location_groups, position_grid, series_table)
from semlab.data.features import group_key
from tests.data import synth

WAFERS = (("LOT01", "W01"), ("LOT01", "W02"))


class CareAreaTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sem, _ = synth.make_data(wafers=WAFERS, careareas=("LE500", "LE1000"))
        cls.df = synth.as_loaded(sem)

    def test_filter(self):
        out, names = expand_careareas(self.df, synth.FEATURES, "filter", "LE1000")
        self.assertEqual(set(out["CAREAREA"]), {"LE1000"})
        self.assertEqual(names, synth.FEATURES)
        with self.assertRaises(DataError):
            expand_careareas(self.df, synth.FEATURES, "filter")
        one = self.df.loc[self.df["CAREAREA"] == "LE500"]
        out, _ = expand_careareas(one, synth.FEATURES, "filter")
        self.assertEqual(len(out), len(one))

    def test_pivot(self):
        out, names = expand_careareas(self.df, synth.FEATURES, "pivot")
        self.assertIn("GLR_FSW_L0@LE500", names)
        self.assertIn("GLR_FSW_L0@LE1000", names)
        self.assertEqual(len(names), 2 * len(synth.FEATURES))
        self.assertNotIn("GLR_FSW_L0", out.columns)
        le = out["CAREAREA"] == "LE1000"
        self.assertTrue(out.loc[le, "GLR_FSW_L0@LE500"].isna().all())
        self.assertEqual(len(out), len(self.df))
        single = self.df.loc[self.df["CAREAREA"] == "LE500"]
        out, names = expand_careareas(single, synth.FEATURES, "pivot")
        self.assertEqual(names, synth.FEATURES)

    def test_ignore_and_bad_mode(self):
        out, names = expand_careareas(self.df, synth.FEATURES, "ignore")
        self.assertIs(out, self.df)
        with self.assertRaises(DataError):
            expand_careareas(self.df, synth.FEATURES, "explode")


class LocalCoordsTest(unittest.TestCase):
    def test_pitch_recovered(self):
        sem, _ = synth.make_data(wafers=WAFERS)
        out, pitch = add_local_coords(synth.as_loaded(sem))
        self.assertAlmostEqual(pitch.pitch_x, 10.0, places=2)
        self.assertAlmostEqual(pitch.pitch_y, 12.0, places=2)
        self.assertFalse(pitch.die_relative)
        self.assertAlmostEqual(out["XLOCAL"].min(), 0.0)
        self.assertAlmostEqual(out["YLOCAL"].min(), 0.0)
        # the same structure has the same local position in every die
        a = out.loc[out["GLR_FSW_L0"].notna()]
        self.assertLess(a.groupby("RELATIVEID")["XLOCAL"].std().max(), 0.02)

    def test_missing_points_do_not_bias(self):
        # remove the right half of group A in every die with xi > 0: the first slope is biased, the refit is not
        dies = synth.dies_within(25.0)
        drop = {("LOT01", "W01", xi, yi, "A", r, c) for xi, yi in dies if xi > 0 for r in range(2) for c in range(3, 6)}
        sem, _ = synth.make_data(drop=drop)
        out, pitch = add_local_coords(synth.as_loaded(sem))
        self.assertAlmostEqual(pitch.pitch_x, 10.0, delta=0.01)
        a = out.loc[out["GLR_FSW_L0"].notna()]
        self.assertLess(a.groupby("RELATIVEID")["XLOCAL"].std().max(), 0.02)

    def test_die_relative(self):
        sem, _ = synth.make_data(die_relative=True)
        out, pitch = add_local_coords(synth.as_loaded(sem))
        self.assertTrue(pitch.die_relative)
        self.assertEqual((pitch.pitch_x, pitch.pitch_y), (0.0, 0.0))

    def test_reuse_and_empty(self):
        sem, _ = synth.make_data()
        df = synth.as_loaded(sem)
        out, pitch = add_local_coords(df, DiePitch(10.0, 12.0, False))
        self.assertEqual(pitch, DiePitch(10.0, 12.0, False))
        out, pitch = add_local_coords(df.iloc[0:0])
        self.assertEqual(pitch, DiePitch(0.0, 0.0, True))
        self.assertIn("XLOCAL", out.columns)
        self.assertEqual(len(out), 0)

    def test_one_xindex(self):
        df = pd.DataFrame({"WAFERXREL": [1.0, 2.0, 3.0], "WAFERYREL": [0.0, 12.0, 24.0], "XINDEX": [4, 4, 4],
                           "YINDEX": [0, 1, 2]})
        out, pitch = add_local_coords(df)
        self.assertEqual(pitch.pitch_x, 0.0)
        self.assertAlmostEqual(pitch.pitch_y, 12.0)
        self.assertFalse(pitch.die_relative)


class GridTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sem, _ = synth.make_data(wafers=WAFERS)
        cls.df, _ = add_local_coords(synth.as_loaded(sem))

    def test_group_a(self):
        pts, grid = position_grid(feature_points(self.df, "GLR_FSW_L0"))
        self.assertEqual((grid.n_rows, grid.n_cols), (2, 6))
        self.assertEqual(len(grid.cells), 12)
        self.assertTrue(np.all(np.diff(grid.row_centers) > 0))
        self.assertEqual(grid.series_cells("row", 1), [(1, c) for c in range(6)])
        self.assertEqual(grid.series_cells("col", 3), [(0, 3), (1, 3)])
        self.assertEqual(list(grid.cells.columns), ["ROW", "COL", "XLOCAL", "YLOCAL", "n_points"])
        self.assertTrue((grid.cells["n_points"] == pts.groupby(["ROW", "COL"]).size().to_numpy()).all())
        for bad in (("row", 2), ("col", -1), ("diag", 0)):
            with self.assertRaises(AlignmentError):
                grid.series_cells(*bad)

    def test_explicit_tolerance_and_zero_span(self):
        pts, grid = position_grid(feature_points(self.df, "GLR_FSW_L0"), tol_x=10.0, tol_y=10.0)
        self.assertEqual((grid.n_rows, grid.n_cols), (1, 1))
        flat = pd.DataFrame({"XLOCAL": [1.0, 1.0], "YLOCAL": [2.0, 2.0]})
        _, g = position_grid(flat)
        self.assertEqual((g.n_rows, g.n_cols), (1, 1))
        _, g = position_grid(flat.iloc[0:0])
        self.assertEqual((g.n_rows, g.n_cols, len(g.cells)), (0, 0, 0))
        with self.assertRaises(AlignmentError):
            position_grid(pd.DataFrame({"XLOCAL": [1.0]}))

    def test_feature_points_and_filters(self):
        pts = feature_points(self.df, "EDGE_RGH_L1", lot="LOT01", wafer="W02", die=(0, 0))
        self.assertEqual(len(pts), 4)
        self.assertEqual(list(pts.columns)[:8], ["LOTID", "WAFERID", "XINDEX", "YINDEX", "SITE", "CAREAREA",
                                                 "WAFERXREL", "WAFERYREL"])
        self.assertIn("XLOCAL", pts.columns)
        self.assertEqual(pts.columns[-1], "value")
        with self.assertRaises(DataError):
            feature_points(self.df, "NOPE")

    def test_die_aggregate(self):
        agg = die_aggregate(self.df, ["GLR_FSW_L0", "OVL_X"], "mean")
        n_dies = len(self.df[["LOTID", "WAFERID", "XINDEX", "YINDEX"]].drop_duplicates())
        self.assertEqual(len(agg), n_dies)
        self.assertEqual(list(agg.columns), ["LOTID", "WAFERID", "XINDEX", "YINDEX", "GLR_FSW_L0", "OVL_X"])
        cnt = die_aggregate(self.df, ["GLR_FSW_L0"], "count")
        self.assertTrue((cnt["GLR_FSW_L0"] == 12).all())
        self.assertEqual(len(die_aggregate(self.df.iloc[0:0], ["GLR_FSW_L0"])), 0)
        with self.assertRaises(DataError):
            die_aggregate(self.df, ["GLR_FSW_L0"], "mode")

    def test_series_table_keeps_gaps(self):
        df = self.df
        drop = (df["XINDEX"] == 0) & (df["YINDEX"] == 0) & (df["WAFERID"] == "W01") & (df["RELATIVEID"] == 3)
        pts, grid = position_grid(feature_points(df.loc[~drop], "GLR_FSW_L0"))
        tab = series_table(pts, grid, "row", 0)
        self.assertEqual(list(tab.columns), ["LOTID", "WAFERID", "XINDEX", "YINDEX", "P0", "P1", "P2", "P3", "P4", "P5"])
        row = tab.loc[(tab["XINDEX"] == 0) & (tab["YINDEX"] == 0) & (tab["WAFERID"] == "W01")].iloc[0]
        self.assertTrue(np.isnan(row["P2"]))
        self.assertFalse(np.isnan(row["P3"]))
        self.assertEqual(int(tab[["P0", "P1", "P2", "P3", "P4", "P5"]].isna().sum().sum()), 1)


class GroupsTest(unittest.TestCase):
    def test_three_groups(self):
        sem, _ = synth.make_data(wafers=WAFERS, careareas=("LE500", "LE1000"))
        df = synth.as_loaded(sem)
        df["DEAD"] = np.nan
        groups = location_groups(df, synth.FEATURES + ["DEAD"])
        self.assertEqual([g.name for g in groups], ["G1", "G2", "G3"])
        self.assertEqual(groups[0].features, synth.A_FEATURES)
        self.assertEqual(groups[1].features, synth.B_FEATURES)
        self.assertEqual(groups[2].features, synth.C_FEATURES)
        self.assertEqual([g.kind for g in groups], ["series", "series", "single"])
        self.assertEqual([g.positions_per_die for g in groups], [12, 4, 1])
        # D-31: the layout says what a group is; C is one point per site (a site-level average)
        self.assertEqual([g.layout for g in groups], ["grid", "line", "site"])
        self.assertEqual([g.label for g in groups], ["other positions", "other positions", "site average"])
        self.assertEqual(groups[0].key, group_key(list(reversed(synth.A_FEATURES))))
        self.assertTrue(groups[0].key.startswith("G") and len(groups[0].key) == 11)
        self.assertEqual(location_groups(df.iloc[0:0], synth.FEATURES), [])


if __name__ == "__main__":
    unittest.main()
