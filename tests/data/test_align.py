import unittest

import numpy as np
import pandas as pd

from semlab.data import (AlignmentError, AlignmentResult, AlignmentSpec, add_local_coords, alignment_pairs,
                         expand_careareas, feature_points, position_grid, search_alignment)
from tests.data import synth

WAFERS = (("LOT01", "W01"), ("LOT01", "W02"))


def prepared(feature="GLR_FSW_L0", **kw):
    sem, tem = synth.make_data(wafers=kw.pop("wafers", WAFERS), **kw)
    df, feats = expand_careareas(synth.as_loaded(sem), synth.FEATURES, "filter", "LE500")
    df, _ = add_local_coords(df)
    pts, grid = position_grid(feature_points(df, feature))
    return df, pts, grid, tem


class SpecTest(unittest.TestCase):
    def test_label_and_json(self):
        s = AlignmentSpec("series", "row", 2, True, 1)
        self.assertEqual(s.label(), "Row 2, reversed, offset +1")
        self.assertEqual(AlignmentSpec("series", "col", 0, False, -1).label(), "Column 0, forward, offset -1")
        self.assertEqual(AlignmentSpec(kind="die").label(), "One value per die")
        self.assertEqual(AlignmentSpec.from_json(s.to_json()), s)
        self.assertEqual(hash(AlignmentSpec.from_json(s.to_json())), hash(s))


class SearchTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.df, cls.pts, cls.grid, cls.tem = prepared()

    def best(self, tem, **kw):
        res = search_alignment(self.pts, tem, self.grid, "GLR_FSW_L0", **kw)
        self.assertIsInstance(res, AlignmentResult)
        self.assertIsNotNone(res.best, res.messages)
        return res

    def test_grid_is_two_by_six(self):
        self.assertEqual((self.grid.n_rows, self.grid.n_cols), (2, 6))

    def test_forward(self):
        res = self.best(synth.tem_variant(self.tem, "forward"))
        self.assertEqual(res.best.spec, AlignmentSpec("series", "row", 0, False, 0))
        self.assertGreater(res.best.r2, 0.8)
        self.assertEqual(res.best.series_length, 6)
        self.assertEqual(res.best.tem_length, 6)
        self.assertEqual(res.n_dies_with_tem, res.best.n_dies)
        self.assertEqual(res.best.n_pairs, 6 * res.best.n_dies)
        self.assertGreater(res.best.slope, 0)
        # ranked best first, ties aside
        r2 = [c.r2 for c in res.candidates]
        self.assertTrue(all(r2[i] >= r2[i + 1] - 1e-9 for i in range(len(r2) - 1)))
        self.assertTrue(res.by_die["agrees"].mean() > 0.75)
        self.assertEqual(list(res.by_die.columns), ["LOTID", "WAFERID", "XINDEX", "YINDEX", "axis", "index",
                                                    "reverse", "offset", "r2", "n_pairs", "agrees", "r2_chance",
                                                    "determined"])
        self.assertFalse(any("direction" in m for m in res.messages), res.messages)

    def test_reversed(self):
        res = self.best(synth.tem_variant(self.tem, "reversed"))
        self.assertEqual(res.best.spec, AlignmentSpec("series", "row", 0, True, 0))

    def test_tem_shorter_offset_plus_one(self):
        res = self.best(synth.tem_variant(self.tem, "short"))
        self.assertEqual(res.best.spec, AlignmentSpec("series", "row", 0, False, 1))
        self.assertEqual(res.best.tem_length, 4)

    def test_tem_longer_offset_minus_one(self):
        res = self.best(synth.tem_variant(self.tem, "long"))
        self.assertEqual(res.best.spec, AlignmentSpec("series", "row", 0, False, -1))
        self.assertEqual(res.best.tem_length, 8)
        self.assertEqual(res.best.n_pairs, 6 * res.best.n_dies)

    def test_offsets_respect_allow_partial(self):
        tem = synth.tem_variant(self.tem, "short")
        res = search_alignment(self.pts, tem, self.grid, min_pairs=2)
        rows = [c.spec for c in res.candidates if c.spec.axis == "row"]
        self.assertTrue(all(0 <= s.offset <= 2 for s in rows))
        res2 = search_alignment(self.pts, tem, self.grid, allow_partial=True)
        offs = {c.spec.offset for c in res2.candidates if c.spec.axis == "row"}
        # every offset from -(n-1) to m-1 whose overlap still holds min_pairs (3) positions
        self.assertEqual(offs, {-1, 0, 1, 2, 3})
        self.assertEqual(res2.best.spec, AlignmentSpec("series", "row", 0, False, 1))
        res3 = search_alignment(self.pts, tem, self.grid, allow_partial=True, min_pairs=1)
        offs = {c.spec.offset for c in res3.candidates if c.spec.axis == "row"}
        self.assertEqual(offs, {-1, 0, 1, 2, 3})  # overlap >= 3 still

    def test_columns_of_two_are_never_candidates(self):
        # an overlap needs max(min_pairs, 3) positions (contracts 1.5, accepted as built)
        tem = synth.tem_variant(self.tem, "forward")
        for mp in (1, 2, 3):
            res = search_alignment(self.pts, tem, self.grid, min_pairs=mp)
            self.assertFalse([c for c in res.candidates if c.spec.axis == "col"])
            self.assertEqual(res.best.spec, AlignmentSpec("series", "row", 0, False, 0))
            self.assertEqual(res.n_candidates, 4)  # rows 0 and 1, forward and reversed

    def test_single_die(self):
        tem = synth.tem_variant(self.tem, "forward")
        key = tem.iloc[0]
        die = (key["LOTID"], key["WAFERID"], int(key["XINDEX"]), int(key["YINDEX"]))
        res = search_alignment(self.pts, tem, self.grid, die=die)
        self.assertEqual(res.n_dies_with_tem, 1)
        self.assertEqual(len(res.by_die), 1)
        self.assertEqual(res.best.n_pairs, 6)
        self.assertAlmostEqual(res.best.r2, res.best.r2_raw, places=12)

    def test_centring_judges_order_inside_die(self):
        # die-to-die variation shared by SEM and TEM, with no order inside the die: high raw R2, low R2
        rng = np.random.RandomState(1)
        pts = self.pts.copy()
        dies = pts[["LOTID", "WAFERID", "XINDEX", "YINDEX"]].drop_duplicates()
        dies["off"] = rng.normal(0, 10.0, len(dies))
        pts = pts.merge(dies, on=["LOTID", "WAFERID", "XINDEX", "YINDEX"])
        pts["value"] = pts["value"] + pts["off"]
        tem = self.tem.merge(dies, on=["LOTID", "WAFERID", "XINDEX", "YINDEX"])
        tem["TEM"] = 2 * tem["off"] + rng.normal(0, 1.0, len(tem))
        tem = tem.drop(columns="off")
        res = search_alignment(pts, tem, self.grid)
        for c in res.candidates:
            self.assertLess(c.r2, 0.5)
        any_raw = max(c.r2_raw for c in res.candidates)
        self.assertGreater(any_raw, 0.5)

    def test_missing_point_leaves_gap(self):
        drop = {("LOT01", "W01", 0, 0, "A", 0, 2), ("LOT01", "W01", 0, -1, "A", 0, 0)}
        df, pts, grid, tem = prepared(drop=drop)
        res = search_alignment(pts, tem, grid)
        self.assertEqual(res.best.spec, AlignmentSpec("series", "row", 0, False, 0))
        pairs = alignment_pairs(pts, tem, grid, res.best.spec, die=("LOT01", "W01", 0, 0))
        self.assertEqual(len(pairs), 5)
        self.assertNotIn(2, pairs["ORD"].tolist())
        # the points after the gap keep their column: ORD j pairs with COL j
        self.assertEqual(pairs["ORD"].tolist(), pairs["COL"].tolist())
        # the grid is the same as without the gap
        self.assertEqual((grid.n_rows, grid.n_cols), (2, 6))
        sem_ord3 = pairs.loc[pairs["ORD"] == 3, "SEM"].iloc[0]
        ref = pts.loc[(pts["XINDEX"] == 0) & (pts["YINDEX"] == 0) & (pts["LOTID"] == "LOT01")
                      & (pts["WAFERID"] == "W01") & (pts["ROW"] == 0) & (pts["COL"] == 3), "value"].mean()
        self.assertAlmostEqual(sem_ord3, ref)

    def test_missing_structure(self):
        tem = self.tem.copy()
        dies = tem[["XINDEX", "YINDEX"]].drop_duplicates().iloc[:2]
        hole = tem["ORD"].eq(2) & tem["XINDEX"].isin(dies["XINDEX"]) & tem["YINDEX"].isin(dies["YINDEX"])
        tem = tem.loc[~hole]
        res = search_alignment(self.pts, tem, self.grid)
        self.assertEqual(res.best.spec, AlignmentSpec("series", "row", 0, False, 0))
        pairs = alignment_pairs(self.pts, tem, self.grid, res.best.spec)
        self.assertEqual(len(pairs), res.best.n_pairs)
        self.assertEqual(len(pairs), len(tem))

    def test_one_value_per_die(self):
        tem = self.tem.groupby(["LOTID", "WAFERID", "XINDEX", "YINDEX"], as_index=False)["TEM"].mean()
        tem["STRUCTURE"] = "TEM"
        tem["ORD"] = 0
        res = search_alignment(self.pts, tem, self.grid)
        self.assertEqual(len(res.candidates), 1)
        self.assertEqual(res.best.spec, AlignmentSpec(kind="die"))
        self.assertEqual(res.best.r2, res.best.r2_raw)
        self.assertEqual(res.best.n_pairs, res.n_dies_with_tem)
        pairs = alignment_pairs(self.pts, tem, self.grid, res.best.spec)
        self.assertEqual(len(pairs), res.n_dies_with_tem)
        self.assertEqual(set(pairs["ORD"]), {-1})

    def test_single_position_group_is_per_die(self):
        pts, grid = position_grid(feature_points(self.df, "OVL_X"))
        res = search_alignment(pts, self.tem, grid)
        self.assertEqual([c.spec.kind for c in res.candidates], ["die"] if res.candidates else [])
        self.assertTrue(any("One value per die" in m for m in res.messages))
        one = pts.copy()
        one["ROW"] = 0
        one["COL"] = 0
        _, g1 = position_grid(one.assign(XLOCAL=1.0, YLOCAL=1.0))
        self.assertEqual(len(g1.cells), 1)
        res = search_alignment(one, self.tem, g1)
        self.assertEqual(res.n_dies_with_tem, len(res.by_die))
        self.assertTrue(any("One value per die" in m for m in res.messages))

    def test_column_of_four_is_one_series(self):
        pts, grid = position_grid(feature_points(self.df, "EDGE_RGH_L1"))
        self.assertEqual((grid.n_rows, grid.n_cols), (4, 1))
        self.assertEqual(len(grid.series_cells("col", 0)), 4)

    def test_slope_sign(self):
        # a straight-line profile: forward and reversed score the same, the slope sign settles it
        pts = self.pts
        lin = pts.copy()
        rng = np.random.RandomState(5)
        lin["value"] = lin["COL"] * 1.0 + rng.normal(0, 0.05, len(lin)) + lin["XINDEX"] * 0.3
        tem = self.tem.copy()
        tem["TEM"] = 10 + 2.0 * tem["ORD"] + rng.normal(0, 0.05, len(tem))
        res0 = search_alignment(lin, tem, self.grid)
        top = res0.candidates[:2]
        self.assertEqual({c.spec.reverse for c in top}, {False, True})
        self.assertTrue(any("direction cannot be told" in m for m in res0.messages), res0.messages)
        pos = search_alignment(lin, tem, self.grid, slope_sign=1)
        self.assertEqual(pos.best.spec, AlignmentSpec("series", "row", 0, False, 0))
        self.assertTrue(all(c.slope > 0 for c in pos.candidates))
        neg = search_alignment(lin, tem, self.grid, slope_sign=-1)
        self.assertEqual(neg.best.spec, AlignmentSpec("series", "row", 0, True, 0))
        self.assertTrue(all(c.slope < 0 for c in neg.candidates))
        with self.assertRaises(AlignmentError):
            search_alignment(lin, tem, self.grid, slope_sign=2)

    def test_messages_few_pairs_and_none(self):
        tem = synth.tem_variant(self.tem, "forward")
        key = tem.iloc[0]
        die = (key["LOTID"], key["WAFERID"], int(key["XINDEX"]), int(key["YINDEX"]))
        res = search_alignment(self.pts, tem.loc[tem["ORD"] < 4], self.grid, die=die)
        self.assertTrue(any("can be high by chance" in m for m in res.messages), res.messages)
        res = search_alignment(self.pts, tem, self.grid, die=die, min_pairs=50)
        self.assertEqual(res.candidates, [])
        self.assertIsNone(res.best)
        self.assertTrue(any("No alignment reaches 50 pairs" in m for m in res.messages), res.messages)
        self.assertTrue(np.isnan(res.by_die["r2"].iloc[0]))
        self.assertFalse(bool(res.by_die["agrees"].iloc[0]))

    def test_disagreement_message(self):
        tem = self.tem.copy()
        # half of the dies get a reversed TEM: many dies disagree with the pooled best
        dies = tem[["LOTID", "WAFERID", "XINDEX", "YINDEX"]].drop_duplicates().reset_index(drop=True)
        flip = dies.iloc[::2]
        m = tem.merge(flip.assign(_f=1), how="left", on=["LOTID", "WAFERID", "XINDEX", "YINDEX"])["_f"].eq(1).to_numpy()
        tem.loc[m, "ORD"] = 5 - tem.loc[m, "ORD"]
        res = search_alignment(self.pts, tem, self.grid)
        self.assertTrue(any("prefer a different alignment" in msg for msg in res.messages), res.messages)

    def test_no_common_die(self):
        tem = self.tem.copy()
        tem["LOTID"] = "OTHER"
        res = search_alignment(self.pts, tem, self.grid)
        self.assertEqual(res.candidates, [])
        self.assertEqual(res.n_dies_with_tem, 0)
        self.assertEqual(len(res.by_die), 0)
        self.assertTrue(res.messages)
        self.assertEqual(len(alignment_pairs(self.pts, tem, self.grid, AlignmentSpec())), 0)

    def test_missing_columns_raise(self):
        with self.assertRaises(AlignmentError):
            search_alignment(self.pts.drop(columns=["ROW"]), self.tem, self.grid)
        with self.assertRaises(AlignmentError):
            search_alignment(self.pts, self.tem.drop(columns=["ORD"]), self.grid)
        with self.assertRaises(AlignmentError):
            alignment_pairs(self.pts, self.tem, self.grid, AlignmentSpec("series", "row", 9))
        with self.assertRaises(AlignmentError):
            alignment_pairs(self.pts, self.tem, self.grid, AlignmentSpec("series", "diag", 0))

    def test_pairs_columns_and_order(self):
        spec = AlignmentSpec("series", "row", 0, True, 0)
        pairs = alignment_pairs(self.pts, self.tem, self.grid, spec)
        self.assertEqual(list(pairs.columns), ["LOTID", "WAFERID", "XINDEX", "YINDEX", "STRUCTURE", "ORD", "ROW",
                                               "COL", "XLOCAL", "YLOCAL", "TEM", "SEM"])
        first = pairs.iloc[:6]
        self.assertEqual(first["ORD"].tolist(), list(range(6)))
        self.assertEqual(first["COL"].tolist(), [5, 4, 3, 2, 1, 0])
        self.assertEqual(first["STRUCTURE"].tolist(), ["T%d" % i for i in range(1, 7)])
        self.assertTrue((first["ROW"] == 0).all())
        self.assertTrue(np.allclose(first["XLOCAL"].to_numpy(), self.grid.col_centers[[5, 4, 3, 2, 1, 0]]))

    def test_empty_tem(self):
        res = search_alignment(self.pts, self.tem.iloc[0:0], self.grid)
        self.assertEqual(res.candidates, [])
        self.assertTrue(res.messages)


if __name__ == "__main__":
    unittest.main()
