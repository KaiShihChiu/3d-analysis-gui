"""W11-data-mixed-units (E-594) and W11-data-recipe-keep (E-590).

E-594: csv written in different units (um and mm) in one collection are compared in one unit. Fixture: qa's `fsw_recipe`
(tools.synth through `synth.fixture_tree`): LOT11_W01, W03, W05, W06, W08 in um, W02, W04, W07 in mm; 4 sites of 30 x 20
lines (600 rows) a csv; the five wafers with TEM and an image read are W01, W02, W03, W04, W06 (two of them mm). The unit
of a csv is the one kept with its placement when every member has one, else read from its die pitch (a mm csv's is a
thousandth of a um csv's); a member whose pitch cannot be measured is read as written, and the words say so. Before, the
mixed collection read one position per die (kind 'single'): its stack had positions of two units side by side.

E-590: `Workspace.set_refined(typed=)` keeps the settings as typed (smoothing None = automatic, polarities, x pitch), so a
recipe made from a UI-made refinement holds after a batch that passes the same ones."""
import os
import shutil
import tempfile
import unittest

import numpy as np
import pandas as pd

from semlab.data import (DataError, Placement, Workspace, add_local_coords, build_model_table, feature_points,
                         features_in_carearea, fingerprint_differences, load_tem_csv, location_groups, position_grid,
                         search_alignment, sniff_tem_csv)
from tests.data import synth
from tests.data.test_recipe import CA, _Recipe, _refine_result
from tests.data.test_tem_by_row import _align

load_tests = synth.prefetching("fsw_recipe")       # the trees below are written by child processes at once

CHECK = "GLR_FSW_L0"
FIVE = ["LOT11_W01", "LOT11_W02", "LOT11_W03", "LOT11_W04", "LOT11_W06"]
MM = ["LOT11_W02", "LOT11_W04"]
UM_ONLY = ["LOT11_W01", "LOT11_W03", "LOT11_W06"]
CASE_DIES = {("LOT11_W02", 3), ("LOT11_W04", 2), ("LOT11_W01", 2)}      # qa: the dies whose image read is refused
UNIT_NM = {"um": 1e3, "mm": 1e6}


def _open(root, name):
    """A workspace on the fsw_recipe tree: ({csv name: id}, workspace, work dir)."""
    work = tempfile.mkdtemp(prefix="semlab_mixed_")
    ws = Workspace(os.path.join(work, name))
    ws.scan_source(ws.add_source(os.path.join(root, "fsw_recipe")))
    ds = ws.sem_datasets()
    ids = dict(zip(ds["name"], (int(i) for i in ds["id"])))
    for i in ids.values():
        ws.summarise_sem(i)
    return ids, ws, work


def _group(df, feats):
    g = [g for g in location_groups(df, feats) if CHECK in g.features]
    assert len(g) == 1, g
    return g[0]


class _Tree(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root, cls.p = synth.fixture_tree("fsw_recipe")
        cls.p = cls.p["fsw_recipe"]
        cls.units = {n: e["unit"] for n, e in cls.p["csv"].items()}


class PitchTest(_Tree):
    """No placement is kept: the unit is read from each csv's die pitch."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.ids, cls.ws, cls.work = _open(cls.root, "pitch")

    @classmethod
    def tearDownClass(cls):
        cls.ws.close()
        shutil.rmtree(cls.work, ignore_errors=True)

    made = {}

    def collection(self, names, tag=""):
        key = (tuple(names), tag)
        if key not in self.made:
            self.made[key] = self.ws.create_sem_collection(
                "c%s%s" % ("-".join(n[-3:] for n in names), tag), [self.ids[n] for n in names])
        return self.made[key]

    def test_the_fixture_is_mixed_as_qa_says(self):
        self.assertEqual([self.units[n] for n in FIVE], ["um", "mm", "um", "mm", "um"])
        self.assertEqual({n for n in FIVE if self.units[n] == "mm"}, set(MM))

    def test_one_unit_collections_read_as_they_are(self):
        """A collection of um csv and one of mm csv: no factor, no words, the csv's own numbers, one position per line."""
        for names in (UM_ONLY, ["LOT11_W02", "LOT11_W04", "LOT11_W07"]):
            cid = self.collection(names)
            t = self.ws.load_sem_collection(cid, carearea=CA)
            self.assertEqual(self.ws.collection_facts(cid, carearea=CA).unit_scale, {})
            self.assertFalse([w for w in t.warnings if "unit" in w], t.warnings)
            df, _ = add_local_coords(t.df)
            g = _group(df, features_in_carearea(df, list(t.features)))
            self.assertEqual((g.kind, g.layout, g.positions_per_die), ("series", "grid", 600), names)
            raw = pd.read_csv(os.path.join(self.root, "fsw_recipe", "csv", names[0] + ".csv"))
            mine = t.df[t.df["SOURCE"].astype(str) == names[0]]
            np.testing.assert_array_equal(mine["WAFERXREL"].to_numpy(), raw["WAFERXREL"].to_numpy())

    def test_mixed_collection_keeps_a_position_per_line(self):
        """E-594: the five wafers read 30 x 20 positions per site (600 per die), not one per die; the two mm csv are
        multiplied by 1000 and say so; the same line is the same cell on every wafer."""
        cid = self.collection(FIVE)
        t = self.ws.load_sem_collection(cid, carearea=CA)
        facts = self.ws.collection_facts(cid, carearea=CA)
        self.assertEqual(facts.unit_scale, {self.ids[n]: 1000.0 for n in MM})
        said = [w for w in t.warnings if "1000 times larger" in w]
        self.assertEqual(len(said), 1, t.warnings)
        for n in MM:
            self.assertIn(n, said[0])
        for n in UM_ONLY:
            self.assertNotIn(n, said[0])
        self.assertIn("die pitch", said[0])                          # where the unit comes from
        self.assertEqual(facts.warnings, t.warnings)
        # the stack: mm rows in um
        raw = pd.read_csv(os.path.join(self.root, "fsw_recipe", "csv", "LOT11_W02.csv"))
        mine = t.df[t.df["SOURCE"].astype(str) == "LOT11_W02"]
        np.testing.assert_allclose(mine["WAFERXREL"].to_numpy(), raw["WAFERXREL"].to_numpy() * 1000.0, rtol=1e-12)
        np.testing.assert_allclose(mine["WAFERRADIUS"].to_numpy(), raw["WAFERRADIUS"].to_numpy() * 1000.0, rtol=1e-12)
        um = pd.read_csv(os.path.join(self.root, "fsw_recipe", "csv", "LOT11_W01.csv"))
        np.testing.assert_array_equal(t.df[t.df["SOURCE"].astype(str) == "LOT11_W01"]["WAFERXREL"].to_numpy(),
                                      um["WAFERXREL"].to_numpy())
        # one position per line: the group and the grid
        df, pitch = add_local_coords(t.df)
        self.assertAlmostEqual(pitch.pitch_x, 10000.0, delta=1.0)
        feats = features_in_carearea(df, list(t.features))
        g = _group(df, feats)
        self.assertEqual((g.kind, g.layout, g.positions_per_die), ("series", "grid", 600))
        fg = [x for x in facts.groups if CHECK in x.features][0]
        self.assertEqual((fg.kind, fg.layout, fg.positions_per_die), ("series", "grid", 600))
        pts, grid = position_grid(feature_points(df, CHECK))
        self.assertEqual((grid.n_rows, grid.n_cols), (30, 20))
        cells = pts.groupby(["ROW", "COL"], observed=True).size()
        self.assertEqual((len(cells), int(cells.min()), int(cells.max())), (600, 20, 20))   # 5 wafers x 4 sites a cell
        # the same line of two csv in different units (W01 and W06 um, W04 mm; none mirrored or flipped, qa's truth) is one cell
        by = {}
        for n in ("LOT11_W01", "LOT11_W06", "LOT11_W04"):
            self.assertEqual((self.p["csv"][n]["mirror"], self.p["csv"][n]["flip"]), (False, "none"))
            m = pts[pts["WAFERID"].astype(str) == n]      # a wafer is its csv; the rows in the csv's order
            by[n] = list(zip(m["ROW"], m["COL"]))
        self.assertEqual(by["LOT11_W01"], by["LOT11_W04"])
        self.assertEqual(by["LOT11_W06"], by["LOT11_W04"])
        print("\n[E-594 pitch] 5 wafers: %s; group %s/%s, %d per die, grid %d x %d, %d cells of %d points; %s" % (
            facts.unit_scale, g.kind, g.layout, g.positions_per_die, grid.n_rows, grid.n_cols, len(cells),
            int(cells.min()), said[0][:100]))

    def test_the_old_reading_collapsed(self):
        """The reading before: the mixed stack as the csv wrote it has no common pitch and one position per die."""
        cid = self.collection(FIVE)
        t = self.ws.load_sem_collection(cid, carearea=CA)
        old = t.df.copy()
        for n in MM:                                        # undo the factor: the csv's own numbers
            m = (old["SOURCE"].astype(str) == n).to_numpy()
            for c in ("WAFERXREL", "WAFERYREL", "WAFERRADIUS"):
                old.loc[m, c] = old.loc[m, c].to_numpy() / 1000.0
        df, _ = add_local_coords(old)
        g = _group(df, features_in_carearea(df, list(t.features)))
        self.assertEqual((g.kind, g.layout), ("single", "site"))

    def test_dies_member_and_die_rows_read_the_same_stack(self):
        """The few-dies load, `collection_die_rows` and `load_sem_member` give the rows of the stack (mm csv in um)."""
        cid = self.collection(FIVE)
        stack = self.ws.load_sem_collection(cid, features="union", carearea=CA).df
        facts = self.ws.collection_facts(cid, carearea=CA)
        keys = ["LOTID", "WAFERID", "XINDEX", "YINDEX"]
        dies = stack[keys].astype(str).drop_duplicates().iloc[::5].reset_index(drop=True)
        dies = dies.assign(XINDEX=dies["XINDEX"].astype(int), YINDEX=dies["YINDEX"].astype(int))
        self.assertTrue(dies["WAFERID"].isin(MM).any())
        on = stack[keys].astype(str).merge(dies.astype(str).assign(_k=1), on=keys, how="left")["_k"].notna().to_numpy()
        want = stack.loc[on].reset_index(drop=True)
        cols = ["SOURCE", "SRCROW", "WAFERXREL", "WAFERYREL", "WAFERRADIUS", CHECK]

        def plain(df):
            return df[cols].assign(SOURCE=df["SOURCE"].astype(str)).reset_index(drop=True)

        few = self.ws.load_sem_collection(cid, features="union", carearea=CA, dies=dies, facts=facts).df
        pd.testing.assert_frame_equal(plain(few), plain(want))
        rows = self.ws.collection_die_rows(cid, dies, carearea=CA, facts=facts)
        pd.testing.assert_frame_equal(plain(rows), plain(want))
        plan = self.ws.collection_plan(cid, carearea=CA)
        self.assertEqual(plan.unit_scale, facts.unit_scale)
        for n in ("LOT11_W02", "LOT11_W03"):
            m = self.ws.load_sem_member(plan, self.ids[n]).df
            s = stack[stack["SOURCE"].astype(str) == n]
            pd.testing.assert_frame_equal(plain(m), plain(s))

    def test_facts_are_kept_apart_per_reading(self):
        """The facts of the mixed collection are their own file: a collection of the um csv alone does not read them."""
        a = self.collection(FIVE, "x")
        b = self.collection(UM_ONLY, "x")
        fa = self.ws.collection_facts(a, carearea=CA)
        fb = self.ws.collection_facts(b, carearea=CA)
        self.assertNotEqual(fa.key, fb.key)
        self.assertEqual(fb.unit_scale, {})
        again = self.ws.collection_facts(a, carearea=CA)                      # warm: the same facts back
        self.assertEqual((again.key, again.unit_scale, again.n_rows), (fa.key, fa.unit_scale, fa.n_rows))

    def test_a_pitch_that_cannot_be_measured_is_said(self):
        """One csv on one die has no pitch and no unit: its positions are read as written and the words say so."""
        work = tempfile.mkdtemp(prefix="semlab_mixed_one_")
        try:
            folder = os.path.join(work, "csv")
            os.makedirs(folder)
            for n in ("LOT11_W01", "LOT11_W02"):
                shutil.copy(os.path.join(self.root, "fsw_recipe", "csv", n + ".csv"), os.path.join(folder, n + ".csv"))
            raw = pd.read_csv(os.path.join(folder, "LOT11_W01.csv"))
            one = raw[(raw["XINDEX"] == -1) & (raw["YINDEX"] == -1)]
            one.to_csv(os.path.join(folder, "LOT11_ONE.csv"), index=False)
            ws = Workspace(os.path.join(work, "ws"))
            self.addCleanup(ws.close)
            ws.scan_source(ws.add_source(folder))
            ds = ws.sem_datasets()
            ids = dict(zip(ds["name"], (int(i) for i in ds["id"])))
            for i in ids.values():
                ws.summarise_sem(i)
            cid = ws.create_sem_collection("c", [ids["LOT11_W01"], ids["LOT11_W02"], ids["LOT11_ONE"]])
            t = ws.load_sem_collection(cid, carearea=CA)
            f = ws.collection_facts(cid, carearea=CA)
            self.assertEqual(f.unit_scale, {ids["LOT11_W02"]: 1000.0})
            lost = [w for w in t.warnings if "cannot be measured" in w]
            self.assertEqual(len(lost), 1, t.warnings)
            self.assertIn("LOT11_ONE", lost[0])
            self.assertIn("as written", lost[0])
            alone = ws.create_sem_collection("c2", [ids["LOT11_W01"], ids["LOT11_ONE"]])
            self.assertEqual(ws.collection_facts(alone, carearea=CA).unit_scale, {})
            self.assertFalse([w for w in ws.load_sem_collection(alone, carearea=CA).warnings if "cannot" in w])
        finally:
            shutil.rmtree(work, ignore_errors=True)


class StoredUnitTest(_Tree):
    """The unit kept with each csv's placement is the unit when every member has one."""

    def test_stored_units_decide_and_a_disagreement_is_said(self):
        ids, ws, work = _open(self.root, "stored")
        self.addCleanup(shutil.rmtree, work, True)
        self.addCleanup(ws.close)
        pl = Placement(1.0, 1.0, 0.0, "none", 0.0, 0.0)
        for n in FIVE:
            ws.set_placement(ids[n], CA, pl, unit_nm=UNIT_NM[self.units[n]])
        cid = ws.create_sem_collection("c", [ids[n] for n in FIVE])
        t = ws.load_sem_collection(cid, carearea=CA)
        f = ws.collection_facts(cid, carearea=CA)
        self.assertEqual(f.unit_scale, {ids[n]: 1000.0 for n in MM})
        said = [w for w in t.warnings if "1000 times larger" in w]
        self.assertEqual(len(said), 1, t.warnings)
        self.assertIn("kept with its placement", said[0])
        self.assertFalse([w for w in t.warnings if "disagree" in w], t.warnings)
        df, _ = add_local_coords(t.df)
        self.assertEqual(_group(df, features_in_carearea(df, list(t.features))).kind, "series")
        # the owner says every csv is um: the kept units win, the die pitches disagree, and the words say it
        for n in MM:
            ws.set_placement_unit(ids[n], CA, 1e3)
        t2 = ws.load_sem_collection(cid, carearea=CA)
        self.assertEqual(ws.collection_facts(cid, carearea=CA).unit_scale, {})
        gone = [w for w in t2.warnings if "disagree" in w]
        self.assertEqual(len(gone), 1, t2.warnings)
        self.assertIn("kept units are used", gone[0])
        # one member whose unit is not known: the die pitch decides again, and the words say where the unit comes from
        for n in MM:
            ws.set_placement_unit(ids[n], CA, 1e6)
        ws.set_placement_unit(ids["LOT11_W01"], CA, None)
        t3 = ws.load_sem_collection(cid, carearea=CA)
        self.assertEqual(ws.collection_facts(cid, carearea=CA).unit_scale, {ids[n]: 1000.0 for n in MM})
        self.assertTrue(any("die pitch read from the csv" in w for w in t3.warnings), t3.warnings)


class RecipeCollectionTest(_Recipe):
    """The five wafers with TEM and image features at the positions: the model table has the rows builder-ml's tests
    reach by hand (30 positions a die, 17 dies after qa's three refused ones: 510)."""

    def table(self, name, cols):
        t = super().table(name, cols)
        gone = [s for (n, s) in CASE_DIES if n == name]
        return t[~t["SITE"].isin(gone)].reset_index(drop=True) if gone else t

    def test_model_table_over_the_mixed_collection(self):
        ws = self.ws
        names = FIVE
        for n in names:
            self.prepare(n)
        col = "IMG_internal_core_mean"
        cid = ws.create_sem_collection("five", [self.ids[n] for n in names])
        path = os.path.join(self.root, *self.p["tem"]["file"].split("/"))
        sn = sniff_tem_csv(path)
        tid = ws.create_tem_dataset("tem", load_tem_csv(path, sn.mapping), sn.mapping.structures, origin="file")
        tem = ws.tem_for(tid, cid)
        t = ws.load_sem_collection(cid, carearea=CA)
        facts = ws.collection_facts(cid, carearea=CA)
        self.assertEqual(facts.unit_scale, {self.ids[n]: 1000.0 for n in MM})
        self.assertTrue(any("kept with its placement" in w for w in t.warnings), t.warnings)
        df, _ = add_local_coords(t.df)
        feats = features_in_carearea(df, list(t.features))
        self.assertIn(col, feats)
        g = _group(df, feats)
        self.assertEqual((g.kind, g.layout, g.positions_per_die), ("series", "grid", 600))
        self.assertIn(col, g.features)                              # the image feature rides on the csv's positions
        pts, grid = position_grid(feature_points(df, CHECK))
        res = search_alignment(pts, tem, grid, feature=CHECK)
        exp = self.p["tem"]["expected"]
        spec = res.best.spec
        self.assertEqual((spec.kind, spec.axis, spec.index, spec.reverse, spec.offset),
                         (exp["kind"], exp["axis"], exp["index"], exp["reverse"], exp["offset"]))
        mt = build_model_table(df, list(g.features), tem, {g.key: spec})
        d = mt.df
        self.assertEqual(mt.report["enters"][CHECK], "structure")
        self.assertEqual(mt.report["enters"][col], "structure")      # per row: at the TEM position, not a site average
        self.assertEqual(len(d), 600)                                # 20 dies x 30 lines (the csv feature alone)
        n_dies = len(d[["WAFERID", "XINDEX", "YINDEX"]].drop_duplicates())
        self.assertEqual(n_dies, 20)
        clean = d.dropna(subset=[CHECK, col, "TEM"])
        self.assertEqual(len(clean), self.p["reference"]["n_rows"])   # 510: qa's three refused dies have no image feature
        self.assertEqual(len(clean[["WAFERID", "XINDEX", "YINDEX"]].drop_duplicates()), 17)
        # the same rows, value for value, as each csv read alone (tem_common_rows, the csv's own units)
        per, total = [], 0
        for n in names:
            _align(ws, tid, self.ids[n])
            r = ws.tem_common_rows(tid, self.ids[n], [CHECK, col], CA)
            total += r.n
            per.append(r.rows)
        self.assertEqual(total, len(clean))
        alone = pd.concat(per)
        a = alone.sort_values(["TEM", CHECK, col]).reset_index(drop=True)
        b = clean[["TEM", CHECK, col]].sort_values(["TEM", CHECK, col]).reset_index(drop=True)
        np.testing.assert_allclose(a[["TEM", CHECK, col]].to_numpy(), b.to_numpy(), rtol=0, atol=1e-9)
        print("\n[E-594 table] five wafers (2 mm): %d rows with TEM and the csv feature, %d clean with the image feature "
              "(%d dies), per csv alone %d; qa %d" % (len(d), len(clean), 17, total, self.p["reference"]["n_rows"]))


class RecipeKeepTest(_Recipe):
    """E-590: the typed smoothing and polarities of a UI-made lines refinement are kept and compared."""

    def keep(self, name="LOT11_W01", typed=None, **refine):
        did = self.ids[name]
        res = _refine_result(self.p["csv"][name], "lines", smooth_px=0.0, **refine)       # builder-ml's "as used" 0 for automatic
        self.prepare(name, result=res, typed=typed)
        return did

    def test_typed_smoothing_and_polarities_are_in_the_recipe(self):
        did = self.keep(typed={"smooth_px": None, "polarity_x": "dark", "polarity_y": "bright"})
        fp = self.fp("LOT11_W01").fingerprint
        self.assertIsNone(fp["refine"]["smooth_px"])
        self.assertEqual((fp["placing"]["polarity_x"], fp["placing"]["polarity_y"]), ("dark", "bright"))
        r = self.ws.keep_recipe("typed", did, CA, made_by="test")
        a = r.job_arguments()
        self.assertIsNone(a["smooth_px"])
        self.assertEqual((a["polarity_x"], a["polarity_y"], a["x_pitch"]), ("dark", "bright", None))
        # without the typed value the result's own (0 px: "as used") is what the recipe says
        self.keep(typed=None)
        self.assertEqual(self.fp("LOT11_W01").fingerprint["refine"]["smooth_px"], 0)

    def test_a_batch_that_passes_the_recipes_arguments_holds_without_a_workaround(self):
        """The recipe's job arguments go to the batch as they are (smoothing None stays None, a typed 0 stays 0) and the
        csv it makes holds the recipe: um csv and mm csv alike."""
        typed = {"smooth_px": None, "polarity_x": "dark", "polarity_y": "bright"}
        did = self.keep(typed=typed)
        r = self.ws.keep_recipe("typed", did, CA, made_by="test")
        a = r.job_arguments()
        for name in ("LOT11_W03", "LOT11_W04"):
            res = _refine_result(self.p["csv"][name], "lines", smooth_px=0.0)       # the job reports 0 as used
            t = {k: a[k] for k in ("smooth_px", "polarity_x", "polarity_y", "x_pitch")}
            self.prepare(name, result=res, typed=t)
            h = self.ws.recipe_holds("typed", self.ids[name])
            self.assertTrue(h.holds, h.words)
        # the old way, no typed value: 0 as used is another smoothing than automatic
        self.prepare("LOT11_W06", result=_refine_result(self.p["csv"]["LOT11_W06"], "lines", smooth_px=0.0))
        h = self.ws.recipe_holds("typed", self.ids["LOT11_W06"])
        self.assertFalse(h.holds)
        self.assertTrue(any("smoothing is automatic in the recipe and 0 px on the csv" in d for d in h.differences),
                        h.differences)

    def test_typed_none_and_typed_zero_are_other_settings(self):
        did = self.keep(typed={"smooth_px": None})
        self.ws.keep_recipe("auto", did, CA)
        self.keep("LOT11_W03", typed={"smooth_px": 0.0})
        h = self.ws.recipe_holds("auto", self.ids["LOT11_W03"])
        self.assertFalse(h.holds)
        self.assertTrue(any("the smoothing is automatic" in d and "0 px" in d for d in h.differences), h.differences)
        self.keep("LOT11_W03", typed={"smooth_px": 1.5})
        self.assertEqual(self.fp("LOT11_W03").fingerprint["refine"]["smooth_px"], 1.5)

    def test_the_real_job_and_typed(self):
        """builder-ml's real job told no smoothing reports 0 as used; typed None keeps it automatic, and it is the digest
        of the same settings made by hand."""
        real = self.real_refine("LOT11_W01")
        self.assertEqual(real.lines.smooth_px, 0.0)
        self.prepare("LOT11_W01", features=False, result=real, typed={"smooth_px": None, "polarity_x": "dark",
                                                                      "polarity_y": "bright", "x_pitch": None})
        a = self.fp("LOT11_W01")
        self.assertIsNone(a.fingerprint["refine"]["smooth_px"])
        self.assertEqual(a.fingerprint["refine"]["args"], {"window": 0.4, "rounds": 3, "centre_by": "mean"})
        self.prepare("LOT11_W01", features=False, result=real)
        b = self.fp("LOT11_W01")
        self.assertNotEqual(a.digest, b.digest)
        self.assertIn("the smoothing is automatic there and 0 px here", fingerprint_differences(a.fingerprint, b.fingerprint))

    def test_typed_is_checked(self):
        e = self.p["csv"]["LOT11_W01"]
        with self.assertRaises(DataError):
            self.prepare("LOT11_W01", features=False, typed={"no_such": 1})
        with self.assertRaises(DataError):
            self.prepare("LOT11_W01", features=False, typed={"polarity_x": "grey"})
        with self.assertRaises(DataError):
            self.prepare("LOT11_W01", features=False, typed={"smooth_px": float("nan")})
        with self.assertRaises(DataError):                       # the kind grid has no such settings
            self.prepare("LOT11_W01", kind="grid", features=False, args={"n": 5, "polarity": "bright"}, typed={"smooth_px": None})
        del e


if __name__ == "__main__":
    unittest.main()
