"""Decision D-31 (contracts 1.6): inside one care area every feature enters the tables.

The csv has the owner's shape (D-32 answer): an aligned grid group (A1, A2), a second group at other
positions (B1, a column of 4 per site), and a site-level average (S1, S2): one row per site at the site's
average position carrying only S1, S2, every other feature -999. Die (1, 1) has two sites. A second care
area holds other values and a feature (Z1) of its own."""
import os
import shutil
import tempfile
import unittest

import numpy as np
import pandas as pd

from semlab.data import (AlignmentSpec, DataError, DiePitch, add_local_coords, build_die_table, build_model_table,
                         build_predict_table, expand_careareas, features_in_carearea, load_sem_csv,
                         location_groups, sniff_csv)

DIES = [(0, 0), (1, 0), (0, 1), (1, 1)]
TWO_SITES = (1, 1)
TEM_DIES = [(0, 0), (1, 0), (1, 1)]
PITCH = 0.0  # die-relative positions: with 2 die indices per axis and one die holding a second site,
#              the pitch fit is biased; the joins, not the pitch, are under test here
N_STRUCT = 5
HEADER = ["LOTID", "WAFERID", "XINDEX", "YINDEX", "SITE", "CAREAREA", "WAFERXREL", "WAFERYREL",
          "A1", "A2", "B1", "S1", "S2", "Z1"]


def a_value(d, site, r, c):
    return 10.0 + d + 0.1 * r + 0.01 * c + 0.3 * site


def b_value(d, site, k):
    return 3.0 + d + 0.2 * k + 0.05 * site


def s_value(d, site):
    return 7.0 + d + 0.5 * site


def write_csv(path, coincide=True):
    """Care area 1 and 2; returns nothing. Site 2 of die (1, 1) sits 50 to the right in the die."""
    rows = []
    for ca, shift in (("1", 0.0), ("2", 1000.0)):
        for d, (xi, yi) in enumerate(DIES):
            sites = (1, 2) if (xi, yi) == TWO_SITES else (1,)
            for site in sites:
                y0 = 10.0
                bx, by = xi * PITCH + (50.0 if site == 2 else 0.0), yi * PITCH
                for r in range(3):
                    for c in range(5):
                        v = a_value(d, site, r, c) + shift
                        rows.append(["L1", "3", xi, yi, site, ca, bx + 10 + 5 * c, by + y0 + 5 * r,
                                     v, 2 * v, -999, -999, -999, -999 if ca == "1" else 1.0])
                for k in range(4):
                    v = b_value(d, site, k) + shift
                    rows.append(["L1", "3", xi, yi, site, ca, bx + 40, by + y0 + 3 * k,
                                 -999, -999, v, -999, -999, -999 if ca == "1" else 1.0])
                # the site-level average: one row at the site's average position (that of A's middle cell,
                # or off every structure position)
                sx, sy = (20.0, y0 + 5.0) if coincide else (21.3, y0 + 6.1)
                v = s_value(d, site) + shift
                rows.append(["L1", "3", xi, yi, site, ca, bx + sx, by + sy,
                             -999, -999, -999, v, -v, -999 if ca == "1" else 1.0])
    frame = pd.DataFrame(rows, columns=HEADER)
    # positions carry a small jitter, as measured ones do (an exact grid of two blocks would let the gap
    # rule take the 5-unit spacing for jitter)
    rs = np.random.RandomState(7)
    frame["WAFERXREL"] = frame["WAFERXREL"] + rs.uniform(-0.05, 0.05, len(frame))
    frame["WAFERYREL"] = frame["WAFERYREL"] + rs.uniform(-0.05, 0.05, len(frame))
    frame.to_csv(path, index=False)


def tem_frame():
    rows = []
    for d, (xi, yi) in enumerate(DIES):
        if (xi, yi) not in TEM_DIES:
            continue
        for o in range(N_STRUCT):  # row 1 of site 1, forward
            rows.append(["L1", "3", xi, yi, "T%d" % (o + 1), o, 2.0 * a_value(d, 1, 1, o) + 0.01 * o])
    return pd.DataFrame(rows, columns=["LOTID", "WAFERID", "XINDEX", "YINDEX", "STRUCTURE", "ORD", "TEM"])


class EntersTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="semlab_enters_")
        cls.tables = {}
        for coincide in (True, False):
            path = os.path.join(cls.tmp, "sites_%s.csv" % ("on" if coincide else "off"))
            write_csv(path, coincide)
            cls.tables[coincide] = path
        cls.tem = tem_frame()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def frame(self, coincide=True):
        st = load_sem_csv(self.tables[coincide])
        df, feats = expand_careareas(st.df, st.features, "filter", "1")
        feats = features_in_carearea(df, feats)
        df, _ = add_local_coords(df, DiePitch(0.0, 0.0, True))
        groups = location_groups(df, feats)
        by = {g.features[0]: g for g in groups}
        return st, df, feats, by

    def test_sniff_and_groups(self):
        for coincide in (True, False):
            self.assertEqual(sniff_csv(self.tables[coincide]).kind, "sem_csv")
            st, df, feats, by = self.frame(coincide)
            # Z1 has values only in care area 2: no candidate in care area 1
            self.assertIn("Z1", st.features)
            self.assertEqual(feats, ["A1", "A2", "B1", "S1", "S2"])
            self.assertEqual(features_in_carearea(st.df, st.features, "2"), ["A1", "A2", "B1", "S1", "S2", "Z1"])
            self.assertEqual(sorted(by), ["A1", "B1", "S1"])
            self.assertEqual(by["A1"].features, ["A1", "A2"])
            self.assertEqual(by["S1"].features, ["S1", "S2"])
            self.assertEqual((by["A1"].layout, by["B1"].layout, by["S1"].layout), ("grid", "line", "site"))
            self.assertEqual(by["S1"].label, "site average")
            # the site average keeps its row and position (one point per site, 5 sites in care area 1)
            s = df.loc[df["S1"].notna()]
            self.assertEqual(len(s), 5)
            self.assertTrue(np.isfinite(s[["WAFERXREL", "WAFERYREL", "XLOCAL", "YLOCAL"]].to_numpy()).all())
            self.assertEqual(by["S1"].n_rows, 5)

    def tables_for(self, coincide=True):
        st, df, feats, by = self.frame(coincide)
        al = {by["A1"].key: AlignmentSpec("series", "row", 1)}
        mt = build_model_table(df, feats, self.tem, al)
        return df, feats, by, al, mt

    def test_all_three_kinds_enter(self):
        for coincide in (True, False):
            df, feats, by, al, mt = self.tables_for(coincide)
            self.assertEqual(mt.features, ["A1", "A2", "B1", "S1", "S2"])
            self.assertEqual(mt.report["enters"], {"A1": "structure", "A2": "structure", "B1": "site_mean",
                                                   "S1": "site", "S2": "site"})
            self.assertEqual(sorted(mt.report["unaligned_groups"]), sorted([by["B1"].name, by["S1"].name]))
            labels = {g["features"][0]: g["label"] for g in mt.report["groups"]}
            self.assertEqual(labels, {"A1": "TEM positions", "B1": "other positions", "S1": "site average"})
            self.assertTrue(any("B1" in w and "not measured at the TEM positions" in w for w in mt.report["warnings"]))
            self.assertEqual(len(mt.df), len(self.tem))
            self.assertEqual(float(mt.df[mt.features].isna().to_numpy().mean()), 0.0)
            # by hand, die (1, 0) (index 1, one site) and die (1, 1) (index 3, two sites: the rows are site 1's)
            for d in (1, 3):
                xi, yi = DIES[d]
                sub = mt.df.loc[(mt.df["XINDEX"] == xi) & (mt.df["YINDEX"] == yi)].sort_values("ORD")
                self.assertEqual(len(sub), N_STRUCT)
                self.assertTrue((sub["SITE"] == 1).all())
                self.assertTrue(np.allclose(sub["A1"], [a_value(d, 1, 1, o) for o in range(N_STRUCT)]))
                self.assertTrue(np.allclose(sub["S1"], s_value(d, 1)))
                self.assertTrue(np.allclose(sub["S2"], -s_value(d, 1)))
                self.assertTrue(np.allclose(sub["B1"], np.mean([b_value(d, 1, k) for k in range(4)])))
                # nothing of care area 2 (its values are 1000 higher)
                self.assertTrue((sub[mt.features].abs() < 500).all().all())

    def test_die_with_two_sites_in_predict_all(self):
        df, feats, by, al, mt = self.tables_for(True)
        pa = build_predict_table(df, feats, al, positions="all", tem=self.tem)
        self.assertEqual(pa.report["enters"], mt.report["enters"])
        xi, yi = TWO_SITES
        d = DIES.index(TWO_SITES)
        die = pa.df.loc[(pa.df["XINDEX"] == xi) & (pa.df["YINDEX"] == yi)]
        self.assertEqual(sorted(die["SITE"].unique().tolist()), [1, 2])
        for site in (1, 2):
            part = die.loc[die["SITE"] == site]
            self.assertEqual(len(part), 15)
            self.assertTrue(np.allclose(part["S1"], s_value(d, site)))
            self.assertTrue(np.allclose(part["B1"], np.mean([b_value(d, site, k) for k in range(4)])))
        # a die with one site: every row takes the die's (= its site's) value
        one = pa.df.loc[(pa.df["XINDEX"] == 0) & (pa.df["YINDEX"] == 1)]
        self.assertTrue(np.allclose(one["S1"], s_value(2, 1)))

    def test_predict_equals_model_on_dies_with_tem(self):
        for coincide in (True, False):
            df, feats, by, al, mt = self.tables_for(coincide)
            ps = build_predict_table(df, feats, al, positions="series", tem=self.tem)
            self.assertEqual(ps.features, mt.features)
            got = ps.df.loc[ps.df["TEM"].notna()].sort_values(["XINDEX", "YINDEX", "ORD"]).reset_index(drop=True)
            want = mt.df.sort_values(["XINDEX", "YINDEX", "ORD"]).reset_index(drop=True)
            cols = ["LOTID", "WAFERID", "XINDEX", "YINDEX", "ORD", "SITE", "TEM"] + mt.features
            pd.testing.assert_frame_equal(got[cols], want[cols], check_dtype=False)
            # the die without TEM has rows with every feature too
            no = ps.df.loc[(ps.df["XINDEX"] == 0) & (ps.df["YINDEX"] == 1)]
            # (the whole series: row 1 holds site 2's cells of die (1, 1) too, 10 cells)
            self.assertEqual(len(no), 10)
            on = no.loc[(no["ORD"] >= 0) & (no["ORD"] < N_STRUCT)]
            self.assertEqual(len(on), N_STRUCT)
            self.assertFalse(on[mt.features].isna().any().any())
            self.assertFalse(no[["B1", "S1", "S2"]].isna().any().any())

    def test_die_table_says_how(self):
        df, feats, by, al, mt = self.tables_for(True)
        dt = build_die_table(df, feats, self.tem)
        self.assertEqual(dt.report["enters"], {"A1": "site_mean", "A2": "site_mean", "B1": "site_mean",
                                               "S1": "site", "S2": "site"})

    def test_no_anchor_raises(self):
        df, feats, by, al, mt = self.tables_for(True)
        with self.assertRaises(DataError):
            build_model_table(df, feats, self.tem, {})
        with self.assertRaises(DataError):
            build_predict_table(df, feats, {}, tem=self.tem)
        # a stored alignment of the other group makes it 'structure' too
        al2 = dict(al)
        al2[by["B1"].key] = AlignmentSpec("series", "col", 0)
        mt2 = build_model_table(df, feats, self.tem, al2)
        self.assertEqual(mt2.report["enters"]["B1"], "structure")


if __name__ == "__main__":
    unittest.main()
