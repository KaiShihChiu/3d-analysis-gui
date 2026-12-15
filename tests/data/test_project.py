"""W2c: the project's alignment (D-9) and the chance level (D-10).

`only=` in search_alignment, the project_alignment table, resolve_alignments, reuse over the three csv files
of one project (data-formats.md section 4), a spec whose series a csv lacks, and the chance level."""
import os
import shutil
import sqlite3
import tempfile
import time
import unittest

import numpy as np
import pandas as pd

from semlab.data import (AlignmentError, AlignmentSpec, LocationGroup, ResolvedAlignment, Workspace,
                         WorkspaceError, add_local_coords, build_model_table, chance_r2, feature_points,
                         location_groups, position_grid, resolve_alignments, search_alignment)
from semlab.data.features import group_key
from tests.data import synth

ROW7 = AlignmentSpec("series", "row", 7, False, 2)
ROW5 = AlignmentSpec("series", "row", 5, False, 2)
CA = "LE500"  # D-27: the csv have two care areas; every stored alignment names the one it was made on


def _prepared(real):
    df, _ = add_local_coords(real.loaded("LE500"))
    groups = location_groups(df, synth.FEATURES)
    pts, grid = position_grid(feature_points(df, "GLR_FSW_L0"))
    return df, groups, pts, grid


class _Project(object):
    """The three csv files, built once for the module."""
    _cache = None

    @classmethod
    def get(cls):
        if cls._cache is None:
            reals = synth.project_csvs()
            cls._cache = [(r,) + _prepared(r) for r in reals]
        return cls._cache


def _best_of(fn, n=3):
    out, best = None, float("inf")
    for _ in range(n):
        t = time.perf_counter()
        out = fn()
        best = min(best, time.perf_counter() - t)
    return out, best


class OnlyTest(unittest.TestCase):
    def test_only_one_row_on_real_geometry(self):
        real, df, groups, pts, grid = _Project.get()[0]
        tem, exp = real.case("grid_row_reversed")
        full, t_full = _best_of(lambda: search_alignment(pts, tem, grid, "GLR_FSW_L0"))
        one, t_one = _best_of(lambda: search_alignment(pts, tem, grid, "GLR_FSW_L0", only=("row", 7)))
        print("\n[W2c only=] full search %.3f s (%d candidates), only=('row', 7) %.3f s (%d candidates)"
              % (t_full, full.n_candidates, t_one, one.n_candidates))
        self.assertEqual(full.best.spec, AlignmentSpec(*exp))
        self.assertEqual(one.best.spec, AlignmentSpec("series", "row", 7, True, 2))
        self.assertAlmostEqual(one.best.r2, full.best.r2, places=9)
        self.assertTrue(all(c.spec.axis == "row" and c.spec.index == 7 for c in one.candidates))
        self.assertLess(one.n_candidates, full.n_candidates)
        full_row7 = [c for c in full.candidates if c.spec.axis == "row" and c.spec.index == 7]
        self.assertEqual(one.n_candidates, len(full_row7))
        self.assertLess(t_one, t_full)
        col = search_alignment(pts, tem, grid, "GLR_FSW_L0", only=("col", 11))
        self.assertTrue(all(c.spec.axis == "col" and c.spec.index == 11 for c in col.candidates))

    def test_only_a_series_the_grid_lacks(self):
        real, df, groups, pts, grid = _Project.get()[0]
        tem, _ = real.case("grid_row")
        for bad in (("row", 99), ("col", 20), ("diag", 1), ("row",), ("row", "x")):
            with self.assertRaises(AlignmentError):
                search_alignment(pts, tem, grid, "GLR_FSW_L0", only=bad)


class ProjectTableTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="semlab_proj_")
        self.root = os.path.join(self.dir, "ws")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_save_replace_round_trip(self):
        ws = Workspace(self.root)
        try:
            self.assertEqual(ws.project_alignments(), {})
            ws.save_project_alignment("Gaaa", ROW7, ["F1", "F2"], score={"r2": 0.9, "bad": float("nan")},
                                      source="auto")
            ws.save_project_alignment("Gbbb", AlignmentSpec(), ["X"])
            ws.save_project_alignment("Gaaa", ROW5, ["F1", "F2", "F3"])  # replaces the row of Gaaa
            with self.assertRaises(WorkspaceError):
                ws.save_project_alignment("Gccc", ROW7, ["F1"], source="robot")
            with self.assertRaises(WorkspaceError):
                ws.save_project_alignment("", ROW7, ["F1"])
        finally:
            ws.close()
        ws = Workspace(self.root)
        try:
            got = ws.project_alignments()
            self.assertEqual(got, {"Gaaa": (ROW5, ["F1", "F2", "F3"]), "Gbbb": (AlignmentSpec(), ["X"])})
            rows = ws.project_alignment_rows().set_index("group_key")
            self.assertEqual(rows.loc["Gaaa", "source"], "user")
            self.assertIsNone(rows.loc["Gaaa", "score"])
            ws.delete_project_alignment("Gbbb")
            ws.delete_project_alignment("Gnone")  # absent: no error
            self.assertEqual(list(ws.project_alignments()), ["Gaaa"])
        finally:
            ws.close()

    def test_older_workspace_gains_the_table(self):
        ws = Workspace(self.root)
        man = pd.DataFrame({"LOTID": ["L"], "WAFERID": ["W"], "XINDEX": [1], "YINDEX": [2], "STRUCTURE": ["S1"],
                            "TEM": [3.5]})
        tid = ws.create_tem_dataset("hand", man, ["S1"])
        db = ws.db_path
        ws.close()
        con = sqlite3.connect(db)
        con.execute("DROP TABLE project_alignment")  # a workspace written before the table existed
        con.commit()
        con.close()
        ws = Workspace(self.root)
        try:
            con = ws._conn()
            names = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            self.assertIn("project_alignment", names)
            self.assertEqual(ws.project_alignments(), {})
            self.assertEqual(ws.tem_values(tid)["TEM"].tolist(), [3.5])
            ws.save_project_alignment("Gaaa", ROW7, ["F1"])
            self.assertEqual(ws.project_alignments()["Gaaa"][0], ROW7)
        finally:
            ws.close()


def _group(features, key=None):
    return LocationGroup(key=key or group_key(features), name="A", features=list(features), n_rows=10,
                         positions_per_die=5, kind="multi")


class ResolveTest(unittest.TestCase):
    F = ["F%d" % i for i in range(6)]

    def test_pair_wins(self):
        g = _group(self.F)
        got = resolve_alignments([g], {g.key: (ROW7, self.F)}, {g.key: ROW5})
        self.assertEqual(got[g.key], ResolvedAlignment(ROW5, "pair", g.key))

    def test_project_same_key(self):
        g = _group(self.F)
        got = resolve_alignments([g], {g.key: (ROW7, self.F)}, {})
        self.assertEqual(got[g.key], ResolvedAlignment(ROW7, "project", g.key))

    def test_project_similar_by_one_feature(self):
        stored = self.F[:5] + ["OTHER"]  # five shared of seven: share 5/7
        g = _group(self.F)
        key = group_key(stored)
        got = resolve_alignments([g], {key: (ROW7, stored)}, {})
        self.assertEqual(got[g.key], ResolvedAlignment(ROW7, "project-similar", key))

    def test_share_below_half_gives_nothing(self):
        stored = self.F[:2] + ["O1", "O2"]  # 2 of 8
        g = _group(self.F)
        got = resolve_alignments([g], {group_key(stored): (ROW7, stored)}, {})
        self.assertNotIn(g.key, got)
        self.assertEqual(got, {})
        half = self.F[:4] + ["O1", "O2"]  # 4 of 8: exactly one half passes
        got = resolve_alignments([g], {group_key(half): (ROW7, half)}, {})
        self.assertEqual(got[g.key].origin, "project-similar")

    def test_two_passing_take_the_larger_share_then_the_smaller_key(self):
        g = _group(self.F)
        near = self.F[:5] + ["O1"]          # 5 of 7
        far = self.F[:4] + ["O1", "O2"]     # 4 of 8
        got = resolve_alignments([g], {"Gzzz": (ROW7, near), "Gaaa": (ROW5, far)}, {})
        self.assertEqual(got[g.key], ResolvedAlignment(ROW7, "project-similar", "Gzzz"))
        # a tie: the smaller key
        got = resolve_alignments([g], {"Gzzz": (ROW7, near), "Gmmm": (ROW5, list(near))}, {})
        self.assertEqual(got[g.key], ResolvedAlignment(ROW5, "project-similar", "Gmmm"))
        # the same key comes before any similar one, whatever its share
        got = resolve_alignments([g], {"G000": (ROW5, list(self.F)), g.key: (ROW7, ["X"])}, {})
        self.assertEqual(got[g.key], ResolvedAlignment(ROW7, "project", g.key))


class ReuseTest(unittest.TestCase):
    """The alignment found on LOT01_grid serves LOT02_grid with no search; LOT03_fewer_rows needs its own."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="semlab_reuse_")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_reuse_over_three_csv_files(self):
        (r1, df1, g1, pts1, grid1), (r2, df2, g2, pts2, grid2), (r3, df3, g3, pts3, grid3) = _Project.get()
        self.assertEqual([g.key for g in g1], [g.key for g in g2])
        self.assertEqual([g.key for g in g1], [g.key for g in g3])
        a = g1[0]
        self.assertIn("GLR_FSW_L0", a.features)
        self.assertEqual((grid1.n_rows, grid3.n_rows), (30, 28))

        tem1, exp = r1.case("grid_row")
        res1 = search_alignment(pts1, tem1, grid1, "GLR_FSW_L0")
        self.assertEqual(res1.best.spec, AlignmentSpec(*exp))

        sem_dir = os.path.join(self.dir, "data", "sem")
        for name, r in (("LOT02_grid", r2), ("LOT03_fewer_rows", r3)):
            synth.write_csv(r.sem, os.path.join(sem_dir, name + ".csv"))
        ws = Workspace(os.path.join(self.dir, "ws"))
        try:
            ws.scan_source(ws.add_source(os.path.join(self.dir, "data")))
            ids = dict(zip(ws.sem_datasets()["name"], ws.sem_datasets()["id"].astype(int)))
            sem2, sem3 = ids["LOT02_grid"], ids["LOT03_fewer_rows"]
            tem2, _ = r2.case("grid_row")
            tem3, _ = r3.case("grid_row")
            t2 = ws.create_tem_dataset("TEM LOT02", tem2, ["T%d" % (i + 1) for i in range(24)])
            t3 = ws.create_tem_dataset("TEM LOT03", tem3, ["T%d" % (i + 1) for i in range(24)])
            ws.save_project_alignment(a.key, res1.best.spec, a.features, score={"r2": res1.best.r2}, source="auto", carearea=CA)

            # LOT02: the project's alignment, no search
            got2 = resolve_alignments(g2, ws.project_alignments(carearea=CA), ws.alignments(t2, sem2, carearea=CA)[0])
            self.assertEqual(got2[a.key], ResolvedAlignment(ROW7, "project", a.key))
            mt = build_model_table(df2, synth.FEATURES, ws.tem_values(t2), {k: v.spec for k, v in got2.items()})
            self.assertEqual(len(mt.df), len(tem2))
            self.assertEqual(int(mt.df["GLR_FSW_L0"].isna().sum()), 0)
            r2_inherited = np.corrcoef(mt.df["GLR_FSW_L0"], mt.df["TEM"])[0, 1] ** 2
            self.assertGreater(r2_inherited, 0.5)

            # LOT03: the inherited row 7 is wrong there (its own row 5 holds the project's row 7)
            res3 = search_alignment(pts3, tem3, grid3, "GLR_FSW_L0")
            self.assertEqual(res3.best.spec, ROW5)
            inherited = [c for c in res3.candidates if c.spec == ROW7]
            self.assertEqual(len(inherited), 1)
            self.assertLess(inherited[0].r2, 0.5)
            print("\n[W2c reuse] LOT03 best %s R2 %.3f; inherited %s R2 %.3f"
                  % (res3.best.spec.label(), res3.best.r2, ROW7.label(), inherited[0].r2))

            ws.save_alignment(t3, sem3, a.key, ROW5, score={"r2": res3.best.r2}, carearea=CA)
            got3 = resolve_alignments(g3, ws.project_alignments(carearea=CA), ws.alignments(t3, sem3, carearea=CA)[0])
            self.assertEqual(got3[a.key], ResolvedAlignment(ROW5, "pair", a.key))
            # the project's and the other csv's are untouched
            self.assertEqual(ws.project_alignments(carearea=CA)[a.key], (ROW7, a.features))
            self.assertEqual(ws.alignments(t2, sem2, carearea=CA), ({}, {}))
            got2 = resolve_alignments(g2, ws.project_alignments(carearea=CA), ws.alignments(t2, sem2, carearea=CA)[0])
            self.assertEqual(got2[a.key].origin, "project")
            mt3 = build_model_table(df3, synth.FEATURES, ws.tem_values(t3), {k: v.spec for k, v in got3.items()})
            self.assertEqual(int(mt3.df["GLR_FSW_L0"].isna().sum()), 0)

            ws.delete_alignment(t3, sem3, a.key, carearea=CA)
            got3 = resolve_alignments(g3, ws.project_alignments(carearea=CA), ws.alignments(t3, sem3, carearea=CA)[0])
            self.assertEqual(got3[a.key], ResolvedAlignment(ROW7, "project", a.key))
        finally:
            ws.close()


class MissingSeriesTest(unittest.TestCase):
    def test_spec_row_7_on_a_two_row_grid(self):
        sem, tem = synth.make_data()
        df, _ = add_local_coords(synth.as_loaded(sem))
        groups = location_groups(df, synth.FEATURES)
        a = groups[0]
        self.assertIn("GLR_FSW_L0", a.features)
        mt = build_model_table(df, synth.FEATURES, tem, {a.key: ROW7})
        self.assertEqual(len(mt.df), len(tem))
        self.assertTrue(mt.df["GLR_FSW_L0"].isna().all())
        hits = [w for w in mt.report["warnings"] if "row 7" in w]
        self.assertEqual(len(hits), 1)
        self.assertIn(a.name, hits[0])
        self.assertIn("GLR_FSW_L0", hits[0])
        self.assertIn("rows 0..1", hits[0])
        self.assertIn("columns 0..5", hits[0])


class ChanceTest(unittest.TestCase):
    """acceptance.md D10."""

    def test_formula(self):
        got = chance_r2([6, 576, 2, 3], [1, 24, 1, 1], 1900)
        self.assertGreater(got[0], 0.98)
        self.assertLess(got[1], 0.05)
        self.assertEqual(got[2], 1.0)  # dof 1
        self.assertTrue(np.all(np.diff(chance_r2([10, 20, 40, 80], 1, 100)) < 0))
        more = [float(chance_r2(30, 1, n)[0]) for n in (1, 10, 100, 1000)]
        self.assertEqual(more, sorted(more))  # more candidates, a higher level

    def test_shuffled_tem_is_under_chance(self):
        real, df, groups, pts, grid = _Project.get()[0]
        tem, _ = real.case("grid_row")
        sh = tem.copy()
        sh["TEM"] = np.random.RandomState(3).permutation(sh["TEM"].to_numpy())  # over dies and structures
        res = search_alignment(pts, sh, grid, "GLR_FSW_L0")
        self.assertLess(res.best.r2, res.best.r2_chance)
        self.assertTrue(any("not above what chance gives" in m for m in res.messages))
        self.assertFalse(any("prefer a different alignment" in m for m in res.messages))
        # the level is per die (over the candidates), not over the 24 dies: about 5 % may pass by luck
        self.assertLessEqual(int(res.by_die["determined"].sum()), 3)
        # the ranking is by R2 alone
        r2s = [c.r2 for c in res.candidates]
        self.assertTrue(all(r2s[i] >= r2s[i + 1] - 1e-9 for i in range(len(r2s) - 1)))  # ties within 1e-9

    def test_one_die_six_pairs(self):
        real, df, groups, pts, grid = _Project.get()[0]
        tem, _ = real.case("grid_row")
        sh = tem.copy()
        sh["TEM"] = np.random.RandomState(3).permutation(sh["TEM"].to_numpy())
        six = sh.loc[sh["ORD"] < 6]
        k = six.iloc[0]
        res = search_alignment(pts, six, grid, "GLR_FSW_L0",
                               die=(k["LOTID"], k["WAFERID"], int(k["XINDEX"]), int(k["YINDEX"])))
        self.assertGreater(res.best.r2, 0.9)  # high, and still luck
        self.assertLess(res.best.r2, res.best.r2_chance)
        self.assertFalse(bool(res.by_die["determined"].iloc[0]))
        self.assertTrue(any("not above what chance gives" in m for m in res.messages))

    def test_true_alignment_is_above_chance(self):
        real, df, groups, pts, grid = _Project.get()[0]
        tem, exp = real.case("grid_row")
        res = search_alignment(pts, tem, grid, "GLR_FSW_L0")
        self.assertEqual(res.best.spec, AlignmentSpec(*exp))
        self.assertGreater(res.best.r2, res.best.r2_chance)
        self.assertFalse(any("not above what chance gives" in m for m in res.messages))
        self.assertEqual(list(res.by_die.columns[-2:]), ["r2_chance", "determined"])
        self.assertTrue(res.by_die["determined"].all())
        self.assertTrue(all(np.isfinite(c.r2_chance) for c in res.candidates))


if __name__ == "__main__":
    unittest.main()
