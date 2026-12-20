"""W3-data-grid-anchor (E-140): a stored alignment names the same structures on any SEM data of its care area.

ROW and COL of a PositionGrid are ordinals inside the extent of the frame it was built from, so the same
structures get other numbers when a member with a larger extent joins. A series spec now carries a
SeriesAnchor in die-relative coordinates; `resolve_spec` places it on any grid by coordinate, or refuses
with the reason. The cases: (a) a collection of two members whose extents differ and each member alone,
(b) a member that lacks the anchored row, (c) qa's per_wafer preset (the shifted wafer keeps its own),
(d) sample_data (sem/ and awkward/, LOT01's two csv, LOT02's two csv)."""
import json
import os
import shutil
import tempfile
import time
import unittest

import numpy as np
import pandas as pd

from semlab.data import (ALL_SEM, AlignmentError, AlignmentSpec, SeriesAnchor, Workspace, add_local_coords,
                         anchor_spec, build_die_table, build_model_table, build_predict_table, expand_careareas,
                         feature_points, load_tem_csv, location_groups, position_grid, resolve_spec,
                         search_alignment, sniff_tem_csv)
from semlab.data.schema import DIE_KEYS, ORD
from tests.data import synth

load_tests = synth.prefetching("per_wafer")       # the trees below are written by child processes at once

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SAMPLE = os.path.join(ROOT, "sample_data")
MAIN = "GLR_FSW_L0"
KEYS = DIE_KEYS + [ORD]


def _drop_a(real, rows=None, cols=None):
    """`real`'s LE500 frame without group A's positions in `rows` / `cols`."""
    df = real.loaded("LE500")
    rid = df["RELATIVEID"].to_numpy()
    is_a = rid <= 600
    rc = real.rc[np.clip(rid - 1, 0, 599)]
    drop = np.zeros(len(df), dtype=bool)
    if rows is not None:
        drop |= is_a & np.isin(rc[:, 0], list(rows))
    if cols is not None:
        drop |= is_a & np.isin(rc[:, 1], list(cols))
    return df.loc[~drop].reset_index(drop=True)


def _stack(frames):
    """A collection as load_sem_collection stacks it: members in order with SOURCE and SOURCEID."""
    parts = []
    for i, (name, f) in enumerate(frames):
        parts.append(f.assign(SOURCE=name, SOURCEID=i + 1))
    return pd.concat(parts, ignore_index=True)


def _search_input(df):
    pts, grid = position_grid(feature_points(df, MAIN))
    p = pts[DIE_KEYS + ["ROW", "COL"]].copy()
    p["value"] = pts["value"].to_numpy()
    return p, grid


def _group_a(df):
    return [g for g in location_groups(df, synth.FEATURES) if MAIN in g.features][0]


def _frame_spec(sp):
    return (sp.kind, sp.axis, sp.index, sp.reverse, sp.offset)


class _Extents(object):
    """big: group A on rows 0..29 and columns 0..19 (LOT01); small: rows 2..29 and columns 1..19 (LOT02),
    so big has two more rows at the low end and one more column; their collection; each with local
    coordinates of its own frame. TEM: row 7, columns 2..17 (grid_row) on the dies of both."""
    _cache = None

    @classmethod
    def get(cls):
        if cls._cache is None:
            big = synth.Real("grid", seed=7, careareas=("LE500",))
            small = synth.Real("grid", seed=8, profile_seed=7, wafers=synth.LOT02_WAFERS, careareas=("LE500",))
            fb = big.loaded("LE500")
            fs = _drop_a(small, rows=(0, 1), cols=(0,))
            frames = {"big": fb, "small": fs, "both": _stack([("big", fb), ("small", fs)])}
            frames = {k: add_local_coords(v)[0] for k, v in frames.items()}
            cols = range(2, 18)
            tem = pd.concat([big._long(big.tem_dies(), [big.position(7, c) for c in cols]),
                             small._long(small.tem_dies(), [small.position(7, c) for c in cols])],
                            ignore_index=True)
            cls._cache = (big, small, frames, tem)
        return cls._cache


class ExtentsTest(unittest.TestCase):
    """(a) the same structures on a collection and on each member alone."""

    def setUp(self):
        self.big, self.small, self.frames, self.tem = _Extents.get()
        self.inputs = {k: _search_input(f) for k, f in self.frames.items()}

    def test_the_grids_number_the_same_structures_differently(self):
        g = {k: v[1] for k, v in self.inputs.items()}
        self.assertEqual((g["big"].n_rows, g["big"].n_cols), (30, 20))
        self.assertEqual((g["small"].n_rows, g["small"].n_cols), (28, 19))
        self.assertEqual((g["both"].n_rows, g["both"].n_cols), (30, 20))
        for k in g:
            self.assertTrue(g[k].has_origin, k)
        # row 7 of big is row 5 of small: the same die-relative y
        self.assertAlmostEqual(g["big"].row_coords()[7], g["small"].row_coords()[5], delta=0.01)

    def test_the_search_finds_the_same_structures_on_all_three(self):
        own = {}
        for k, (pts, grid) in self.inputs.items():
            best = search_alignment(pts, self.tem, grid, MAIN).best
            self.assertIsNotNone(best.spec.anchor, k)
            own[k] = best.spec
        self.assertEqual(_frame_spec(own["big"]), ("series", "row", 7, False, 2))
        self.assertEqual(_frame_spec(own["both"]), ("series", "row", 7, False, 2))
        self.assertEqual(_frame_spec(own["small"]), ("series", "row", 5, False, 1))
        a = {k: s.anchor for k, s in own.items()}
        for k in a:
            self.assertAlmostEqual(a[k].line, a["big"].line, delta=a["big"].tol_line)
            self.assertAlmostEqual(a[k].start, a["big"].start, delta=a["big"].tol_along)
        labels = {s.place_label() for s in own.values()}
        self.assertEqual(labels, {"Row at y 2.95, forward, first TEM structure at x 1.4"})
        print("\n[anchor a] own best: big %s, small %s, both %s; place: %s"
              % (own["big"].label(), own["small"].label(), own["both"].label(), labels.pop()))

        # a spec stored from any of them (through its json) resolves on the other two to their own numbers
        # and to the same die-relative coordinates
        for made, sp in own.items():
            stored = AlignmentSpec.from_json(sp.to_json())
            self.assertEqual(stored.anchor, sp.anchor)
            for on, (_pts, grid) in self.inputs.items():
                r = resolve_spec(stored, grid)
                self.assertEqual(_frame_spec(r), _frame_spec(own[on]), (made, on))
                again = anchor_spec(r, grid).anchor
                self.assertAlmostEqual(again.line, stored.anchor.line, delta=stored.anchor.tol_line)
                self.assertAlmostEqual(again.start, stored.anchor.start, delta=stored.anchor.tol_along)

    def test_the_model_table_holds_the_same_values_per_structure(self):
        own = {k: search_alignment(p, self.tem, g, MAIN).best.spec for k, (p, g) in self.inputs.items()}
        tables = {}
        for made, sp in own.items():
            stored = AlignmentSpec.from_json(sp.to_json())
            for on, f in self.frames.items():
                mt = build_model_table(f, synth.FEATURES, self.tem, {_group_a(f).key: stored})
                d = mt.df.loc[mt.df[MAIN].notna(), KEYS + [MAIN]]
                tables[(made, on)] = d.sort_values(KEYS).reset_index(drop=True)
                self.assertFalse(any("not on this csv's grid" in w for w in mt.report["warnings"]))
                self.assertFalse(any("made before anchors" in w for w in mt.report["warnings"]))
        n_tem = {"big": 384, "small": 384, "both": 768}
        for (made, on), d in tables.items():
            self.assertEqual(len(d), n_tem[on], (made, on))
        both = tables[("both", "both")]
        for (made, on), d in tables.items():
            ref = both.merge(d[KEYS], on=KEYS)
            pd.testing.assert_frame_equal(d, ref[d.columns], check_dtype=False, obj="%s on %s" % (made, on))
        # and they are the values at the truth's positions: row 7, column 2 + ORD of each die
        for name, real, frame in (("big", self.big, self.frames["big"]), ("small", self.small, self.frames["small"])):
            src = frame.assign(_p=frame["RELATIVEID"] - 1)
            src = src.loc[src["_p"] < 600]
            truth = tables[("both", name)].copy()
            truth["_p"] = [real.position(7, 2 + int(o)) for o in truth[ORD]]
            m = truth.merge(src[DIE_KEYS + ["_p", MAIN]], on=DIE_KEYS + ["_p"], suffixes=("", "_truth"))
            self.assertEqual(len(m), len(truth))
            np.testing.assert_allclose(m[MAIN], m[MAIN + "_truth"])

    def test_negative_offset_and_reversed_and_column_resolve_too(self):
        cases = {"grid_long": None, "grid_row_reversed": None, "grid_col": None}
        for name in cases:
            tb, exp = self.big.case(name)
            ts, _ = self.small.case(name)
            tem = pd.concat([tb, ts], ignore_index=True)
            own = {k: search_alignment(p, tem, g, MAIN).best.spec for k, (p, g) in self.inputs.items()}
            self.assertEqual(_frame_spec(own["big"]), exp, name)
            for made, sp in own.items():
                for on, (_p, grid) in self.inputs.items():
                    self.assertEqual(_frame_spec(resolve_spec(sp, grid)), _frame_spec(own[on]), (name, made, on))
            cases[name] = (own["big"].label(), own["small"].label())
        # small lacks column 0: big's offset -2 (TEM 1 two steps left of column 0) is small's -3
        self.assertEqual(cases["grid_long"], ("Row 7, forward, offset -2", "Row 5, forward, offset -3"))
        self.assertEqual(cases["grid_col"], ("Column 11, forward, offset +3", "Column 10, forward, offset +1"))
        print("\n[anchor a] big vs small: %s" % cases)


class MissingRowTest(unittest.TestCase):
    """(b) a member that lacks the anchored row: refused with the reason, never shifted."""

    def test_refused_with_the_coordinate_and_the_nearest_row(self):
        big, small, frames, tem = _Extents.get()
        pts, grid = _search_input(frames["big"])
        spec = search_alignment(pts, tem, grid, MAIN).best.spec
        lacking = add_local_coords(_drop_a(small, rows=range(0, 8)))[0]   # rows 8..29: no y 2.95
        _p, g2 = _search_input(lacking)
        with self.assertRaises(AlignmentError) as cm:
            resolve_spec(spec, g2)
        msg = str(cm.exception)
        self.assertIn("No row at y 2.95", msg)
        self.assertIn("the nearest is row 0 at y 3.30", msg)
        mt = build_model_table(lacking, synth.FEATURES, tem, {_group_a(lacking).key: spec})
        self.assertEqual(int(mt.df[MAIN].notna().sum()), 0)   # not shifted onto another row
        hits = [w for w in mt.report["warnings"] if "not on this csv's grid" in w]
        self.assertEqual(len(hits), 1, mt.report["warnings"])
        self.assertIn("y 2.95", hits[0])
        pt = build_predict_table(lacking, synth.FEATURES, {_group_a(lacking).key: spec})
        self.assertEqual(len(pt.df), 0)
        self.assertTrue(any("not on this csv's grid" in w for w in pt.report["warnings"]))
        dt = build_die_table(lacking, synth.FEATURES, tem, die_features="aligned",
                             alignments={_group_a(lacking).key: spec})
        self.assertEqual(int(dt.df[MAIN].notna().sum()), 0)
        print("\n[anchor b] %s" % msg)

    def test_a_grid_without_wafer_coordinates_is_refused_for_an_anchored_spec(self):
        _big, _small, frames, tem = _Extents.get()
        pts, grid = _search_input(frames["big"])
        spec = search_alignment(pts, tem, grid, MAIN).best.spec
        bare, g0 = position_grid(feature_points(frames["big"], MAIN).drop(columns=["WAFERXREL", "WAFERYREL"]))
        self.assertFalse(g0.has_origin)
        with self.assertRaises(AlignmentError):
            resolve_spec(spec, g0)
        # the search on such a grid gives specs without an anchor, read in that grid's numbers
        p = bare[DIE_KEYS + ["ROW", "COL"]].assign(value=bare["value"].to_numpy())
        b = search_alignment(p, tem, g0, MAIN).best.spec
        self.assertIsNone(b.anchor)
        self.assertEqual(resolve_spec(b, g0), b)


class StoredBeforeAnchorsTest(unittest.TestCase):
    """Point 4: a spec without an anchor is read in the numbers of the grid at hand, as before, and marked."""

    def test_json_without_anchor_reads_and_is_marked(self):
        old = AlignmentSpec.from_json('{"axis": "row", "index": 7, "kind": "series", "offset": 2, "reverse": false}')
        self.assertIsNone(old.anchor)
        self.assertFalse(old.anchored)
        self.assertEqual(old.place_label(), "Row 7, forward, offset +2 (made before anchors: check)")
        self.assertEqual(old.to_json(), '{"axis": "row", "index": 7, "kind": "series", "offset": 2, "reverse": false}')
        self.assertTrue(AlignmentSpec(kind="die").anchored)
        self.assertEqual(AlignmentSpec(kind="die").place_label(), "One value per die")
        _big, _small, frames, tem = _Extents.get()
        f = frames["big"]
        mt = build_model_table(f, synth.FEATURES, tem, {_group_a(f).key: old})
        self.assertEqual(int(mt.df[MAIN].notna().sum()), 384)
        hits = [w for w in mt.report["warnings"] if "made before anchors: check" in w]
        self.assertEqual(len(hits), 1, mt.report["warnings"])

    def test_equality_and_hash_ignore_the_anchor(self):
        a = AlignmentSpec("series", "row", 7, False, 2, anchor=SeriesAnchor(2.95, 1.4, 0.45, 0.09, 0.11))
        b = AlignmentSpec("series", "row", 7, False, 2)
        self.assertEqual(a, b)
        self.assertEqual(hash(a), hash(b))
        self.assertNotEqual(a.to_json(), b.to_json())
        self.assertEqual(json.loads(a.to_json())["anchor"]["line"], 2.95)

    def test_specs_alike_in_numbers_but_not_in_place_stay_apart_in_a_table(self):
        """A default and a wafer's override with the same numbers from two grids are two alignments."""
        big, small, frames, tem = _Extents.get()
        f = frames["both"]
        p_b, g_b = _search_input(frames["big"])
        p_s, g_s = _search_input(frames["small"])
        on_big = search_alignment(p_b, tem, g_b, MAIN).best.spec          # row 7 of big: y 2.95
        on_small = anchor_spec(AlignmentSpec("series", "row", 7, False, 2), g_s)   # row 7 of small: y 3.65
        self.assertEqual(on_big, on_small)
        self.assertGreater(on_small.anchor.line - on_big.anchor.line, 0.6)
        key = _group_a(f).key
        lot02 = {w: {key: on_small} for w in synth.LOT02_WAFERS}
        mt = build_model_table(f, synth.FEATURES, tem, {key: on_big}, lot02)
        ref = build_model_table(f, synth.FEATURES, tem, {key: on_big})
        is02 = (mt.df["LOTID"] == "LOT02").to_numpy()
        np.testing.assert_allclose(mt.df.loc[~is02, MAIN], ref.df.loc[~is02, MAIN])
        self.assertFalse(np.allclose(mt.df.loc[is02, MAIN], ref.df.loc[is02, MAIN], equal_nan=True))


# ------------------------------------------------------------------------- (c) qa's per_wafer preset

class PerWaferTest(unittest.TestCase):
    """(c) the shifted wafer of qa's per_wafer preset keeps its own alignment, found on the collection and
    used on its csv alone, and the others keep theirs."""
    CA = "500"

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="semlab-anchor-pw-")
        cls.root, cls.truth = synth.fixture_tree("per_wafer")     # shared, read only
        ws = cls.ws = Workspace(os.path.join(cls.tmp, "ws"))
        ws.scan_source(ws.add_source(os.path.join(cls.root, "sem")))
        sem = ws.sem_datasets()
        cls.ids = {n: int(i) for n, i in zip(sem["name"], sem["id"])}
        parts = []
        for key in cls.truth["wafer_order"]:
            e = cls.truth["wafers"][key]
            if not e["tem_file"]:
                continue
            path = os.path.join(cls.root, e["tem_file"])
            m = sniff_tem_csv(path).mapping
            lot, waf = key.split("|")
            m.default_lot, m.default_wafer = lot, waf
            t = load_tem_csv(path, m)
            parts.append(t)
        # W5: the collection's wafers (by csv dataset: each csv of per_wafer is its wafer)
        cls.tem = synth.on_collection(ws, pd.concat(parts, ignore_index=True))

    @classmethod
    def tearDownClass(cls):
        cls.ws.close()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def _frame(self, did=None):
        if did is None:
            df = self.ws.load_sem_collection(ALL_SEM, carearea=self.CA).df
        else:
            t = self.ws.load_sem(did)
            df, _ = expand_careareas(t.df, t.features, mode="filter", carearea=self.CA)
        return add_local_coords(df)[0]

    def test_the_shifted_wafer_keeps_its_own(self):
        t = self.truth
        shifted = t["shifted_wafer"]
        lot, _waf = shifted.split("|")
        waf = os.path.splitext(os.path.basename(t["wafers"][shifted]["sem"]))[0]   # W5: the csv is the wafer
        own_truth = t["wafers"][shifted]["series"][self.CA]
        normal = [e for k, e in t["wafers"].items() if not e["shifted"]][0]["series"][self.CA]
        self.assertNotEqual((own_truth["index"], own_truth["offset"]), (normal["index"], normal["offset"]))
        both = self._frame()
        pts, grid = _search_input(both)
        on_w = (self.tem["LOTID"].astype(str) == lot) & (self.tem["WAFERID"].astype(str) == waf)
        pooled = search_alignment(pts, self.tem.loc[~on_w.to_numpy()], grid, MAIN).best.spec
        own = search_alignment(pts, self.tem.loc[on_w.to_numpy()], grid, MAIN).best.spec
        self.assertIsNotNone(pooled.anchor)
        self.assertIsNotNone(own.anchor)
        # the shifted wafer's own place differs from the pooled one by the shift along the row
        self.assertAlmostEqual(own.anchor.line, pooled.anchor.line, delta=pooled.anchor.tol_line)
        self.assertGreater(abs(own.anchor.start - pooled.anchor.start), own.anchor.step)
        # on the shifted wafer's csv alone, and on a normal wafer's csv alone, each resolves to the truth
        name = os.path.splitext(os.path.basename(t["wafers"][shifted]["sem"]))[0]
        alone = self._frame(self.ids[name])
        _p, g1 = _search_input(alone)
        r_own = resolve_spec(AlignmentSpec.from_json(own.to_json()), g1)
        r_pool = resolve_spec(AlignmentSpec.from_json(pooled.to_json()), g1)
        self.assertEqual((r_own.axis, r_own.index, r_own.reverse, r_own.offset),
                         (own_truth["axis"], own_truth["index"], own_truth["reverse"], own_truth["offset"]))
        self.assertEqual((r_pool.axis, r_pool.index, r_pool.reverse, r_pool.offset),
                         (normal["axis"], normal["index"], normal["reverse"], normal["offset"]))
        # the model table through the anchored specs, wafer override included, is the table qa builds from
        # the truth's numbers on the collection
        key = _group_a(both).key
        mt = build_model_table(both, list(synth.FEATURES), self.tem, {key: pooled}, {(lot, waf): {key: own}})

        def truth_spec(d):
            return AlignmentSpec(d["kind"], d["axis"], int(d["index"]), bool(d["reverse"]), int(d["offset"]))

        ref = build_model_table(both, list(synth.FEATURES), self.tem, {key: truth_spec(normal)},
                                {(lot, waf): {key: truth_spec(own_truth)}})
        pd.testing.assert_series_equal(mt.df[MAIN], ref.df[MAIN])
        self.assertGreater(int(mt.df[MAIN].notna().sum()), 0)
        print("\n[anchor c] %s: own %s | pooled %s; on its csv alone: %s / %s"
              % (shifted, own.place_label(), pooled.place_label(), r_own.label(), r_pool.label()))


# --------------------------------------------------------------------------------------- (d) sample_data

class SampleDataTest(unittest.TestCase):
    """(d) the csv of sample_data's sem/ and awkward/ (a 32 x 25 grid), LOT01's two csv (LOT01_W01, LOT01_W02,
    the former LOT01_grid) and LOT02's two: grid_row and grid_row_lot02 find the truth's structures, wherever the
    spec was found."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="semlab-anchor-sample-")
        with open(os.path.join(SAMPLE, "truth.json")) as fh:
            cls.truth = json.load(fh)
        ws = cls.ws = Workspace(os.path.join(cls.tmp, "ws"))
        t0 = time.perf_counter()
        # W6: sample_data is one csv per wafer; sem/ (the grid csv) and awkward/ (the small-geometry csv) are the
        # collection of other extents E-140 meant; line/ (another layout) is not registered
        for sub in ("sem", "awkward"):
            ws.scan_source(ws.add_source(os.path.join(SAMPLE, sub)))
        # E-140's numbers are of the stack by lot + wafer ids (the TEM's own LOT01/W01 keys meet the frame's)
        synth.by_ids(ws)
        sem = ws.sem_datasets()
        ids = {n: int(i) for n, i in zip(sem["name"], sem["id"])}
        cls.frames = {"all": add_local_coords(ws.load_sem_collection(ALL_SEM, carearea="LE500").df)[0]}
        for n in ("LOT01_grid", "LOT02_grid"):          # the former csv: its two csv in a collection, by ids
            members = [ids[os.path.splitext(os.path.basename(r))[0]] for r in cls.truth["former"][n]["files"]]
            cid = ws.create_sem_collection(n, members, wafer_by="ids")
            cls.frames[n] = add_local_coords(ws.load_sem_collection(cid, carearea="LE500").df)[0]
        cls.inputs = {k: _search_input(f) for k, f in cls.frames.items()}
        cls.tems = {}
        for n in ("grid_row", "grid_row_lot02"):
            p = os.path.join(SAMPLE, "tem", n + ".csv")
            cls.tems[n] = load_tem_csv(p, sniff_tem_csv(p).mapping)
        cls.t_setup = time.perf_counter() - t0

    @classmethod
    def tearDownClass(cls):
        cls.ws.close()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_every_selection_gives_the_truth(self):
        g_all = self.inputs["all"][1]
        self.assertEqual((g_all.n_rows, g_all.n_cols), (32, 25))   # E-140's grid
        lines = []
        for tn, home in (("grid_row", "LOT01_grid"), ("grid_row_lot02", "LOT02_grid")):
            exp = self.truth["tem_files"][tn]["expected"]
            expected = (exp["kind"], exp["axis"], exp["index"], exp["reverse"], exp["offset"])
            tem = self.tems[tn]
            found = {}
            for made in ("all", home):
                p, g = self.inputs[made]
                found[made] = AlignmentSpec.from_json(search_alignment(p, tem, g, MAIN).best.spec.to_json())
            self.assertEqual(_frame_spec(found["all"])[2], 8)          # the collection's own number
            self.assertEqual(_frame_spec(found[home]), expected)
            for made, sp in found.items():
                for on in ("LOT01_grid", "LOT02_grid"):
                    r = resolve_spec(sp, self.inputs[on][1])
                    self.assertEqual(_frame_spec(r), expected, (tn, made, on))
                f = self.frames[home]
                mt = build_model_table(f, list(synth.FEATURES), tem, {_group_a(f).key: sp})
                ref = build_model_table(f, list(synth.FEATURES), tem,
                                        {_group_a(f).key: AlignmentSpec(*expected)})
                pd.testing.assert_series_equal(mt.df[MAIN], ref.df[MAIN])
                self.assertEqual(int(mt.df[MAIN].notna().sum()), self.truth["tem_files"][tn]["model_rows_with_sem"])
            self.assertEqual(found["all"].place_label(), found[home].place_label())
            lines.append("%s: all csv %s, %s %s, both '%s'" % (tn, found["all"].label(), home,
                                                                found[home].label(), found[home].place_label()))
        print("\n[anchor d] setup %.1f s; %s" % (self.t_setup, "; ".join(lines)))


if __name__ == "__main__":
    unittest.main()
