import unittest

import numpy as np
import pandas as pd

from semlab.data import (AlignmentSpec, DataError, ModelTable, add_local_coords, build_model_table, expand_careareas,
                         join_site_features, location_groups)
from tests.data import synth

WAFERS = (("LOT01", "W01"), ("LOT01", "W02"))


class ModelTableTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sem, cls.tem = synth.make_data(wafers=WAFERS, careareas=("LE500", "LE1000"))
        df, cls.feats = expand_careareas(synth.as_loaded(sem), synth.FEATURES, "filter", "LE500")
        cls.df, _ = add_local_coords(df)
        cls.groups = location_groups(cls.df, cls.feats)
        cls.A, cls.B, cls.C = cls.groups

    def test_forward_row0(self):
        mt = build_model_table(self.df, self.feats, self.tem, {self.A.key: AlignmentSpec("series", "row", 0)})
        self.assertIsInstance(mt, ModelTable)
        self.assertEqual(mt.target, "TEM")
        self.assertEqual(list(mt.df.columns[:8]), ["LOTID", "WAFERID", "XINDEX", "YINDEX", "STRUCTURE", "ORD", "SITE", "TEM"])
        # D-31: every feature of the care area enters; the unaligned groups as their site's value or mean
        self.assertEqual(mt.features, self.feats)
        self.assertEqual({f: mt.report["enters"][f] for f in synth.A_FEATURES},
                         {f: "structure" for f in synth.A_FEATURES})
        self.assertEqual(len(mt.df), len(self.tem))
        self.assertEqual(sorted(mt.report["unaligned_groups"]), ["G2", "G3"])
        self.assertEqual(mt.report["n_rows"], len(self.tem))
        self.assertEqual(mt.report["n_wafers"], 2)
        self.assertEqual(mt.report["missing"]["GLR_FSW_L0"], 0.0)
        # structure j takes the value of row 0, column j of its die
        d = self.df
        r = mt.df.iloc[3]
        ref = d.loc[(d["LOTID"] == r["LOTID"]) & (d["WAFERID"] == r["WAFERID"]) & (d["XINDEX"] == r["XINDEX"])
                    & (d["YINDEX"] == r["YINDEX"]) & (d["RELATIVEID"] == 1 + int(r["ORD"])), ["GLR_FSW_L0", "SITE"]]
        self.assertAlmostEqual(r["GLR_FSW_L0"], ref["GLR_FSW_L0"].iloc[0])
        self.assertEqual(r["SITE"], ref["SITE"].iloc[0])
        # the relation of the fixture holds: TEM correlates with FSW inside dies
        c = np.corrcoef(mt.df["TEM"], mt.df["GLR_FSW_L0"])[0, 1]
        self.assertGreater(c, 0.5)

    def test_reversed_and_offset(self):
        spec = AlignmentSpec("series", "row", 0, True, 0)
        mt = build_model_table(self.df, self.feats, self.tem, {self.A.key: spec})
        fwd = build_model_table(self.df, self.feats, self.tem, {self.A.key: AlignmentSpec()})
        a = mt.df.iloc[:6]["GLR_FSW_L0"].to_numpy()
        b = fwd.df.iloc[:6]["GLR_FSW_L0"].to_numpy()
        self.assertTrue(np.allclose(a, b[::-1]))
        short = build_model_table(self.df, self.feats, self.tem, {self.A.key: AlignmentSpec("series", "row", 0, False, 2)})
        # ORD 4 and 5 fall outside the series: the rows stay, with NaN features
        self.assertEqual(len(short.df), len(self.tem))
        self.assertTrue(short.df.loc[short.df["ORD"] >= 4, "GLR_FSW_L0"].isna().all())
        self.assertAlmostEqual(short.report["missing"]["GLR_FSW_L0"], 2 / 6.0)

    def test_single_group_and_die_spec(self):
        aligns = {self.A.key: AlignmentSpec(), self.C.key: AlignmentSpec(kind="die"),
                  self.B.key: AlignmentSpec(kind="die")}
        mt = build_model_table(self.df, self.feats, self.tem, aligns)
        self.assertEqual(mt.features, self.feats)
        first = mt.df.loc[(mt.df["XINDEX"] == mt.df["XINDEX"].iloc[0]) & (mt.df["YINDEX"] == mt.df["YINDEX"].iloc[0])
                          & (mt.df["WAFERID"] == mt.df["WAFERID"].iloc[0])]
        self.assertEqual(first["OVL_X"].nunique(), 1)
        self.assertEqual(first["EDGE_RGH_L1"].nunique(), 1)
        self.assertEqual(mt.report["site_conflicts"], 0)  # one site per die (the fixture default)
        self.assertEqual(mt.report["unaligned_groups"], [])

    def test_wafer_override(self):
        over = {("LOT01", "W02"): {self.A.key: AlignmentSpec("series", "row", 1)}}
        mt = build_model_table(self.df, self.feats, self.tem, {self.A.key: AlignmentSpec()}, over)
        fwd = build_model_table(self.df, self.feats, self.tem, {self.A.key: AlignmentSpec()})
        w1 = mt.df["WAFERID"] == "W01"
        self.assertTrue(np.allclose(mt.df.loc[w1, "GLR_FSW_L0"], fwd.df.loc[w1, "GLR_FSW_L0"]))
        self.assertFalse(np.allclose(mt.df.loc[~w1, "GLR_FSW_L0"], fwd.df.loc[~w1, "GLR_FSW_L0"]))
        only = build_model_table(self.df, self.feats, self.tem, {}, over)
        self.assertTrue(only.df.loc[only.df["WAFERID"] == "W01", "GLR_FSW_L0"].isna().all())
        self.assertFalse(only.df.loc[only.df["WAFERID"] == "W02", "GLR_FSW_L0"].isna().any())

    def test_tem_die_without_sem(self):
        extra = pd.DataFrame({"LOTID": ["LOT01"], "WAFERID": ["W01"], "XINDEX": [40], "YINDEX": [40],
                              "STRUCTURE": ["T1"], "ORD": [0], "TEM": [20.0]})
        tem = pd.concat([self.tem, extra], ignore_index=True)
        mt = build_model_table(self.df, self.feats, tem, {self.A.key: AlignmentSpec()})
        self.assertEqual(len(mt.df), len(tem))
        row = mt.df.loc[mt.df["XINDEX"] == 40].iloc[0]
        self.assertTrue(np.isnan(row["GLR_FSW_L0"]))
        self.assertEqual(row["SITE"], -1)
        self.assertTrue(any("no SEM row" in w for w in mt.report["warnings"]))

    def test_no_alignment(self):
        # D-31: the STR level needs one aligned group, the anchor
        with self.assertRaises(DataError) as cm:
            build_model_table(self.df, self.feats, self.tem, {})
        self.assertIn("align the TEM series first", str(cm.exception))
        empty = build_model_table(self.df, self.feats, self.tem.iloc[0:0], {self.A.key: AlignmentSpec()})
        self.assertEqual(len(empty.df), 0)
        self.assertIn("GLR_FSW_L0", empty.df.columns)


class JoinTest(unittest.TestCase):
    def test_left_join(self):
        table = pd.DataFrame({"LOTID": ["L", "L", "L"], "WAFERID": ["W", "W", "W"], "SITE": [1, 2, -1],
                              "TEM": [1.0, 2.0, 3.0]})
        sf = pd.DataFrame({"LOTID": ["L", "L"], "WAFERID": ["W", "W"], "SITE": [2, 1],
                           "IMG_internal_mean": [0.2, 0.1]})
        out = join_site_features(table, sf)
        self.assertEqual(len(out), 3)
        self.assertEqual(out["IMG_internal_mean"].tolist()[:2], [0.1, 0.2])
        self.assertTrue(np.isnan(out["IMG_internal_mean"].iloc[2]))
        self.assertEqual(out["TEM"].tolist(), [1.0, 2.0, 3.0])


if __name__ == "__main__":
    unittest.main()
