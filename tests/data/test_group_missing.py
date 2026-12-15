"""W3-data-group-missing (D-35, E-180): a feature with a few empty cells keeps its location group.

A feature's group says where it is measured, not which cells happen to be filled. A feature whose filled rows
lie inside a group's rows and cover at least GROUP_SHARE (90 %) of them is a member; its empty cells there
are missing values, said once per feature and csv. The group key, its rows and its grid are those without
the holes, so a stored alignment still applies. A feature at a strict part of the positions by design
(every second structure) stays a group of its own; a column filled on several groups' rows does not take
a group over."""
import unittest

import numpy as np
import pandas as pd

from semlab.data import (AlignmentSpec, add_local_coords, build_model_table, build_predict_table, feature_points,
                         location_groups, position_grid, resolve_spec, search_alignment)
from semlab.data.features import GROUP_SHARE
from semlab.data.schema import DIE_KEYS, ORD
from tests.data import synth

MAIN, BSW = "GLR_FSW_L0", "GLR_BSW_L0"
KEYS = DIE_KEYS + [ORD]


def _sig(groups):
    return [(g.key, g.name, list(g.features), g.n_rows, g.positions_per_die, g.kind, g.layout) for g in groups]


def _group_of(groups, f):
    return [g for g in groups if f in g.features][0]


class _Fix(object):
    _cache = None

    @classmethod
    def get(cls):
        if cls._cache is None:
            real = synth.Real("grid", seed=7, careareas=("LE500",))
            df = real.loaded("LE500")
            df["SRCROW"] = np.arange(len(df), dtype=np.int64)
            other = synth.Real("grid", seed=8, profile_seed=7, wafers=synth.LOT02_WAFERS, careareas=("LE500",))
            df2 = other.loaded("LE500")
            df2["SRCROW"] = np.arange(len(df2), dtype=np.int64)
            cls._cache = (real, df, df2)
        return cls._cache


def _a_rows(real, df, row=None, col=None):
    """Positions (frame rows) of group A, optionally on one grid row / column."""
    rid = df["RELATIVEID"].to_numpy()
    is_a = rid <= 600
    rc = real.rc[np.clip(rid - 1, 0, 599)]
    ok = is_a.copy()
    if row is not None:
        ok &= rc[:, 0] == row
    if col is not None:
        ok &= np.isin(rc[:, 1], np.atleast_1d(col))
    return np.flatnonzero(ok), rc


def _holes(df, feature, rows):
    out = df.copy()
    out.loc[rows, feature] = np.nan
    return out


def _stack(frames):
    return pd.concat([f.assign(SOURCE=n, SOURCEID=i + 1) for i, (n, f) in enumerate(frames)], ignore_index=True)


class OneCsvTest(unittest.TestCase):
    def setUp(self):
        self.real, self.df, _ = _Fix.get()
        self.ref = location_groups(self.df, synth.FEATURES)
        a, _rc = _a_rows(self.real, self.df)
        self.a = a

    def test_five_empty_cells_keep_the_group_key_and_say_so(self):
        holes = self.a[[3, 400, 7000, 15000, 29000]]
        df = _holes(self.df, BSW, holes)
        got = location_groups(df, synth.FEATURES)
        self.assertEqual(_sig(got), _sig(self.ref))   # key, name, features, rows, layout: as without holes
        g = _group_of(got, BSW)
        self.assertEqual(len(g.notes), 1, g.notes)
        r = df.iloc[holes[0]]
        want = ("GLR_BSW_L0 has no value at 5 of 30,000 positions of its group (first: %s %s, die (%d,%d), data row "
                "%d); they are read as missing." % (r["LOTID"], r["WAFERID"], r["XINDEX"], r["YINDEX"], holes[0] + 1))
        self.assertEqual(g.notes[0], want)
        self.assertEqual([n for x in self.ref for n in x.notes], [])
        print("\n[D-35 one] %s" % g.notes[0])

    def test_one_hole_is_singular(self):
        got = location_groups(_holes(self.df, MAIN, self.a[[10]]), synth.FEATURES)
        self.assertEqual(_sig(got), _sig(self.ref))
        self.assertIn("no value at 1 of 30,000 positions", _group_of(got, MAIN).notes[0])
        self.assertTrue(_group_of(got, MAIN).notes[0].endswith("it is read as missing."))

    def test_no_member_whole(self):
        """FSW lacks 2 cells, BSW 3 others: the group's rows are the union, every feature a member."""
        df = _holes(_holes(self.df, MAIN, self.a[[5, 6]]), BSW, self.a[[100, 200, 300]])
        got = location_groups(df, synth.FEATURES)
        self.assertEqual(_sig(got), _sig(self.ref))
        notes = _group_of(got, MAIN).notes
        self.assertEqual(len(notes), 2, notes)
        self.assertIn("GLR_FSW_L0 has no value at 2 of 30,000", notes[0])
        self.assertIn("GLR_BSW_L0 has no value at 3 of 30,000", notes[1])

    def test_a_feature_at_every_second_structure_stays_apart(self):
        a, rc = _a_rows(self.real, self.df)
        df = self.df.copy()
        df["HALF"] = np.nan
        even = a[rc[a, 1] % 2 == 0]
        df.loc[even, "HALF"] = df.loc[even, MAIN].to_numpy()
        got = location_groups(df, synth.FEATURES + ["HALF"])
        self.assertEqual(_group_of(got, MAIN).key, _group_of(self.ref, MAIN).key)
        half = _group_of(got, "HALF")
        self.assertEqual(half.features, ["HALF"])
        self.assertEqual(half.n_rows, 15000)

    def test_the_threshold_by_share(self):
        """19 of 20 columns (95 %) joins with one position missing in every die; 17 of 20 (85 %) stays apart;
        18 of 20 is exactly GROUP_SHARE and joins."""
        a, rc = _a_rows(self.real, self.df)
        out = {}
        for n_cols in (19, 18, 17):
            df = self.df.copy()
            df["PART"] = np.nan
            on = a[rc[a, 1] < n_cols]
            df.loc[on, "PART"] = df.loc[on, MAIN].to_numpy()
            got = location_groups(df, synth.FEATURES + ["PART"])
            out[n_cols] = "PART" in _group_of(got, MAIN).features
            if out[n_cols]:
                g = _group_of(got, MAIN)
                self.assertEqual(g.n_rows, 30000)
                self.assertIn("PART has no value at %s of 30,000" % "{:,}".format(30000 - len(on)), g.notes[-1])
        self.assertEqual(GROUP_SHARE, 0.9)
        self.assertEqual(out, {19: True, 18: True, 17: False})

    def test_a_column_on_every_row_takes_no_group_over(self):
        """A code filled on the rows of A, B and C (like LAYER_CODE) stays its own group and A keeps its key."""
        df = self.df.copy()
        df["CODE"] = 1.0
        got = location_groups(df, synth.FEATURES + ["CODE"])
        self.assertEqual(_group_of(got, MAIN).key, _group_of(self.ref, MAIN).key)
        self.assertEqual(_group_of(got, "CODE").features, ["CODE"])
        # and with holes in BSW too: BSW joins A, not CODE
        df = _holes(df, BSW, self.a[[1, 2, 3]])
        got = location_groups(df, synth.FEATURES + ["CODE"])
        self.assertEqual(_group_of(got, BSW).key, _group_of(self.ref, MAIN).key)


class CollectionTest(unittest.TestCase):
    def test_holes_in_one_member_give_the_groups_of_the_collection_without_them(self):
        real, df1, df2 = _Fix.get()
        ref = location_groups(_stack([("A", df1), ("B", df2)]), synth.FEATURES)
        a2, _ = _a_rows(real, df2)
        h = a2[[7, 70, 700, 7000, 20000]]
        got = location_groups(_stack([("A", df1), ("B", _holes(df2, BSW, h))]), synth.FEATURES)
        self.assertEqual(_sig(got), _sig(ref))   # the same groups, keys and feature order
        notes = _group_of(got, BSW).notes
        self.assertEqual(len(notes), 1, notes)
        self.assertTrue(notes[0].startswith("GLR_BSW_L0 in B has no value at 5 of 30,000 positions"), notes[0])
        self.assertIn("data row %d" % (h[0] + 1), notes[0])
        # a member lacking the feature altogether is no hole (D-25)
        got = location_groups(_stack([("A", df1), ("B", df2.assign(**{BSW: np.nan}))]), synth.FEATURES)
        self.assertEqual(_group_of(got, MAIN).key, _group_of(ref, MAIN).key)
        self.assertEqual(_group_of(got, MAIN).notes, [])


class StoredAlignmentTest(unittest.TestCase):
    def test_a_stored_alignment_applies_and_the_holes_are_missing_at_their_positions(self):
        real, df, _ = _Fix.get()
        tem, expected = real.case("grid_row")
        local = add_local_coords(df)[0]
        pts, grid = position_grid(feature_points(local, MAIN))
        p = pts[DIE_KEYS + ["ROW", "COL"]].assign(value=pts["value"].to_numpy())
        spec = AlignmentSpec.from_json(search_alignment(p, tem, grid, MAIN).best.spec.to_json())
        self.assertEqual((spec.kind, spec.axis, spec.index, spec.reverse, spec.offset), expected)
        key = _group_of(location_groups(df, synth.FEATURES), MAIN).key
        # holes on the TEM row (row 7, columns 2..) of some TEM dies, and elsewhere
        on_row, _rc = _a_rows(real, df, row=7, col=[3, 5])
        tem_dies = set(map(tuple, tem[DIE_KEYS].astype(str).drop_duplicates().to_numpy()))
        on_tem = [i for i in on_row if tuple(df.loc[i, DIE_KEYS].astype(str)) in tem_dies][:4]
        a, _ = _a_rows(real, df)
        holes = np.array(on_tem + [int(a[50]), int(a[9000])])
        holed = _holes(df, BSW, holes)
        g = _group_of(location_groups(holed, synth.FEATURES), BSW)
        self.assertEqual(g.key, key)
        # the group's grid is the grid without holes, and the stored spec resolves on it to the same numbers
        lp = add_local_coords(holed)[0]
        m = lp[g.features].notna().any(axis=1)
        _p, g_holed = position_grid(lp.loc[m, DIE_KEYS + ["XLOCAL", "YLOCAL", "WAFERXREL", "WAFERYREL"]])
        self.assertEqual((g_holed.n_rows, g_holed.n_cols), (30, 20))
        r = resolve_spec(spec, g_holed)
        self.assertEqual((r.axis, r.index, r.offset), ("row", 7, 2))
        ref = build_model_table(df, synth.FEATURES, tem, {key: spec})
        mt = build_model_table(holed, synth.FEATURES, tem, {key: spec})
        self.assertEqual(mt.report["enters"].get(BSW), "structure")
        self.assertTrue(any("GLR_BSW_L0 has no value at 6 of 30,000" in w for w in mt.report["warnings"]),
                        mt.report["warnings"])
        pd.testing.assert_series_equal(mt.df[MAIN], ref.df[MAIN])
        miss = mt.df[BSW].isna() & ref.df[BSW].notna()
        self.assertEqual(int(miss.sum()), len(on_tem))   # only the holes on TEM cells are missing
        ok = ~miss
        np.testing.assert_allclose(mt.df.loc[ok, BSW].to_numpy(dtype=float), ref.df.loc[ok, BSW].to_numpy(dtype=float))
        pt = build_predict_table(holed, synth.FEATURES, {key: spec}, tem=tem)
        self.assertTrue(any("GLR_BSW_L0 has no value" in w for w in pt.report["warnings"]))
        print("\n[D-35 stored] %s on the csv with %d holes in %s: key kept, enters %s, %d TEM cells missing"
              % (spec.place_label(), len(holes), BSW, mt.report["enters"].get(BSW), int(miss.sum())))


if __name__ == "__main__":
    unittest.main()
