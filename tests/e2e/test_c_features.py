"""Acceptance C: features (docs/spec/acceptance.md)."""
import os
import unittest

import numpy as np

from tests.e2e import _support as S

DATA = "semlab.data"
PLOT = "semlab.plot"
# W6: real is one csv per wafer; the line csv LOT04_W02 alone read group A as 1 x 1 (its 600 columns,
# 0.015 apart with a jitter of +-0.005, merged into one) until builder-data's automatic tolerance (E-406).
# Now in the preset loop as every csv is, and per care area in its own test below.
LINE_ONE_WAFER = ("real", "line/LOT04_W02.csv")


def grid_shape(data, df, feature):
    points = data.feature_points(df, feature)
    _, grid = data.position_grid(points)
    return grid.n_rows, grid.n_cols


class FeaturesTest(unittest.TestCase):

    def test_C1_location_groups_of_small(self):
        data = S.need(DATA, "load_sem_csv", "location_groups")
        root, truth = S.fixture("small")
        t = data.load_sem_csv(os.path.join(root, "sem/LOT01.csv"))
        groups = data.location_groups(t.df, t.features)
        got = sorted(sorted(g.features) for g in groups)
        want = sorted(sorted(g["features"]) for g in truth["geometry"]["groups"].values())
        self.assertEqual(got, want)
        self.assertEqual([g.name for g in groups], ["G1", "G2", "G3"])
        self.assertEqual([len(g.features) for g in groups], [6, 4, 2])
        self.assertEqual([g.kind for g in groups], ["series", "series", "single"])
        again = data.location_groups(t.df, t.features)
        self.assertEqual([g.key for g in groups], [g.key for g in again])

    def test_C2_position_grids_in_every_preset(self):
        data = S.need(DATA, "load_sem_csv", "add_local_coords", "feature_points", "position_grid")
        cases = []
        for preset in ("small", "medium", "real", "large"):
            root, truth = S.fixture(preset)
            for rel, info in sorted(truth["sem_files"].items()):
                cases.append(("%s %s" % (preset, rel), os.path.join(root, rel), info["grids"]))
        root, truth = S.fixture("small")
        cases.append(("die_relative.csv", os.path.join(root, truth["awkward"]["die_relative"]["path"]),
                      {"A": [2, 6], "B": [4, 1]}))
        for label, path, grids in cases:
            with self.subTest(case=label):
                t = data.load_sem_csv(path)
                df, pitch = data.add_local_coords(t.df)
                a = grid_shape(data, df, "GLR_FSW_L0")
                b = grid_shape(data, df, "EDGE_RGH_L1")
                print("\n  %-30s group A %s, group B %s" % (label, a, b), end="")
                self.assertEqual(a, tuple(grids["A"]))
                self.assertEqual(b, tuple(grids["B"]))
                if label == "die_relative.csv":
                    self.assertTrue(pitch.die_relative)
                else:
                    self.assertAlmostEqual(pitch.pitch_x, 10.0, delta=0.01)
                    self.assertAlmostEqual(pitch.pitch_y, 12.0, delta=0.01)

    def test_C2_a_line_csv_of_one_wafer_reads_its_600_columns(self):
        """real's line csv one at a time (one wafer of the line geometry, 25 dies, 600 positions 0.015 apart,
        jitter +-0.005): group A reads 1 x 600 (truth.json grids) for the csv whole and for each care area
        alone. One csv is one wafer (D-45), so a csv alone is the owner's case. LOT04_W02 read 1 x 1 until
        builder-data's automatic tolerance split an axis at any ratio (contracts.md 1.3 step 2, E-406)."""
        data = S.need(DATA, "load_sem_csv", "add_local_coords", "feature_points", "position_grid")
        root, truth = S.fixture(LINE_ONE_WAFER[0])
        for rel in ("line/LOT04_W01.csv", LINE_ONE_WAFER[1]):
            want = tuple(truth["sem_files"][rel]["grids"]["A"])
            t = data.load_sem_csv(os.path.join(root, rel))
            df, _ = data.add_local_coords(t.df)
            cas = sorted(df["CAREAREA"].astype(str).unique())
            self.assertEqual(len(cas), 2, cas)                  # the case that read 1 x 1: both care areas
            for ca, part in [("both", df)] + [(ca, df[df["CAREAREA"].astype(str) == ca]) for ca in cas]:
                with self.subTest(csv=rel, carearea=ca):
                    got = grid_shape(data, part, "GLR_FSW_L0")
                    print("\n  %s alone, care area %s: group A %s, truth %s" % (rel, ca, got, want), end="")
                    self.assertEqual(got, want)

    def test_C3_four_views_draw_for_die_wafer_all(self):
        """Contract level: the data each view of the Features tab draws, through the plot widgets the tab
        uses (WaferMap, LineChart, BoxChart, ScatterChart), for one die, one wafer and all wafers. The
        tab-driven version needs a test hook on the App that contracts.md does not define yet."""
        data = S.need(DATA, "load_sem_csv", "die_aggregate", "series_table", "position_grid")
        plot = S.need(PLOT, "WaferMap", "LineChart", "LineSeries", "BoxChart", "ScatterChart")
        root, truth = S.fixture("small")
        df, _ = S.sem_frame(data, root, truth)
        lot, wafer = truth["wafers"][0]
        die = truth["geometry"]["tem_dies"][0]
        scopes = {
            "die": df[(df.LOTID == lot) & (df.WAFERID == wafer) & (df.XINDEX == die[0]) & (df.YINDEX == die[1])],
            "wafer": df[(df.LOTID == lot) & (df.WAFERID == wafer)],
            "all": df,
        }
        tk = S.tk_root("900x640")       # mapped in the background (cloaked): a chart does not draw while unmapped
        try:
            for scope, part in scopes.items():
                with self.subTest(scope=scope):
                    agg = data.die_aggregate(part, ["GLR_FSW_L0", "GLR_BSW_L0"])
                    points, grid = data.position_grid(data.feature_points(part, "GLR_FSW_L0"))
                    table = data.series_table(points, grid, "row", 0)
                    cols = [c for c in table.columns if c.startswith("P")]
                    wm = plot.WaferMap(tk, width=400, height=300)
                    wm.set_dies(agg["XINDEX"].values, agg["YINDEX"].values, agg["GLR_FSW_L0"].values)
                    lc = plot.LineChart(tk, width=400, height=300)
                    lc.set_series([plot.LineSeries(name="%d,%d" % (r.XINDEX, r.YINDEX),
                                                   y=[getattr(r, c) for c in cols])
                                   for r in table.itertuples()], categories=cols)
                    bc = plot.BoxChart(tk, width=400, height=300)
                    by_col = [points.loc[points["COL"] == c, "value"].values for c in range(grid.n_cols)]
                    bc.set_data(["P%d" % c for c in range(grid.n_cols)], by_col)
                    sc = plot.ScatterChart(tk, width=400, height=300)
                    both = part[["GLR_FSW_L0", "GLR_BSW_L0"]].dropna()
                    sc.set_data(both["GLR_FSW_L0"].values, both["GLR_BSW_L0"].values, fit=True)
                    for w in (wm, lc, bc, sc):
                        w.pack()
                    tk.update()
                    for w in (wm, lc, bc, sc):
                        self.assertGreater(len(w.find_all()), 0, "%s drew nothing" % type(w).__name__)
                        w.destroy()
                    self.assertTrue(np.isfinite(agg["GLR_FSW_L0"].values).all())
            self.assertEqual(tk.e2e_errors, [])
        finally:
            tk.destroy()


if __name__ == "__main__":
    unittest.main()
