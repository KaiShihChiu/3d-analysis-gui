"""W6-data-scope-rows (decision D-48): the rows condition is part of the data scope, as the care area is.

The condition is applied before anything is computed: the collection's facts built under it equal the steps of the
plain path on the rows a `where=` load keeps (pitch, groups, grids, dies), and the tables of a few-row load with those
facts equal the tables of every kept row. A stored alignment carries the condition it was found under and is given
back marked when the read's differs. `tem_coverage(where=)` counts the dies with a kept row from the keys and dies
files. `meta_values` says in how many csv a value lies and whether the column is constant inside every csv.

qa's `by_dataset` preset (tools.synth, shared tree; see test_meta_filter): 6 csv, RECIPE A on 5 of the 16 dies and B
on the others in every csv, TOOL one value per csv (ETCH-03, -05, ..., -13)."""
import os
import shutil
import sqlite3
import tempfile
import unittest
from unittest import mock

import numpy as np
import pandas as pd

from semlab.data import (ALL_SEM, AlignmentError, AlignmentSpec, ConditionError, DataError, SeriesChoice, Workspace, WorkspaceError,
                         add_local_coords, build_die_table, build_model_table, build_predict_table, features_in_carearea,
                         filter_rows, load_tem_csv, location_groups, position_grid, search_alignment, sniff_tem_csv,
                         suggest_main_feature)
from semlab.data import store as S
from semlab.data.features import LOCAL_FRAME, feature_points
from semlab.data.rows import WHERE_ATTR, where_key, where_sets
from tests.data import synth
from tests.data.test_few_dies import aligns_for

load_tests = synth.prefetching("by_dataset")       # the trees below are written by child processes at once

NAMES = ["W%02d_LE" % i for i in range(1, 7)]
KEYS = ["LOTID", "WAFERID", "XINDEX", "YINDEX"]
CA = "500"
A = {"RECIPE": ["A"]}


def _plain(df):
    out = df.copy()
    for c in ("SOURCE", "LOTID", "WAFERID", "CAREAREA"):
        if c in out.columns:
            out[c] = out[c].astype(str)
    out.attrs.clear()
    return out.reset_index(drop=True)


def _grid_sig(grid):
    return (grid.n_rows, grid.n_cols, round(float(grid.tol_x), 12), round(float(grid.tol_y), 12),
            [round(float(v), 9) for v in grid.row_centers], [round(float(v), 9) for v in grid.col_centers])


def _group_sig(groups):
    return [(g.key, tuple(g.features), g.kind, g.layout, int(g.positions_per_die)) for g in groups]


class _Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="semlab_scope_rows_")
        self.root, self.truth = synth.fixture_tree("by_dataset")       # shared, read only
        self.ws = Workspace(os.path.join(self.dir, "ws"))
        self.ws.scan_source(self.ws.add_source(os.path.join(self.root, "sem")))
        ds = self.ws.sem_datasets()
        self.ids = dict(zip(ds["name"], ds["id"].astype(int)))
        self.assertEqual(sorted(self.ids), NAMES)

    def tearDown(self):
        self.ws.close()
        shutil.rmtree(self.dir, ignore_errors=True)

    def tem(self):
        p = os.path.join(self.root, "tem", "with_dataset.csv")
        m = sniff_tem_csv(p).mapping
        self.assertEqual(m.dataset, "Dataset")                          # R-21: the layout is what it says
        self.tid = self.ws.create_tem_dataset("with_dataset", load_tem_csv(p, m), m.structures)
        return self.ws.tem_for(self.tid)


class FactsUnderWhereTest(_Base):
    def test_facts_under_a_condition_are_those_of_the_kept_rows(self):
        ws = self.ws
        whole = ws.collection_facts(ALL_SEM, carearea=CA, features="union")
        fa = ws.collection_facts(ALL_SEM, carearea=CA, features="union", where=A)
        self.assertEqual((whole.where, fa.where), ([], [["RECIPE", ["A"]]]))
        self.assertNotEqual(whole.key, fa.key)
        # the plain path on the rows a where= load keeps: every number of the facts is that of these rows
        wl = ws.load_sem_collection(ALL_SEM, features="union", carearea=CA, where=A)
        self.assertEqual(wl.df.attrs[WHERE_ATTR], [["RECIPE", ["A"]]])
        local, pitch = add_local_coords(wl.df)
        filled = features_in_carearea(local, list(wl.features))
        self.assertEqual(fa.filled, filled)
        self.assertEqual((fa.pitch.pitch_x, fa.pitch.pitch_y), (pitch.pitch_x, pitch.pitch_y))
        pd.testing.assert_frame_equal(fa.local(wl.df)[["XLOCAL", "YLOCAL"]].reset_index(drop=True),
                                      local[["XLOCAL", "YLOCAL"]].reset_index(drop=True), check_exact=True)
        groups = location_groups(local, filled)
        self.assertEqual(_group_sig(fa.groups), _group_sig(groups))
        n_cells = 0
        for f in filled:
            pts, grid = position_grid(feature_points(local, f))
            fpts, fgrid = fa.feature_grid(wl.df, f)
            self.assertEqual(_grid_sig(fgrid), _grid_sig(grid), f)
            self.assertEqual(fpts[["ROW", "COL"]].to_numpy().tolist(), pts[["ROW", "COL"]].to_numpy().tolist(), f)
            self.assertEqual(fpts.attrs[WHERE_ATTR], [["RECIPE", ["A"]]])
            n_cells += len(pts)
        dies = _plain(wl.df[KEYS]).drop_duplicates().reset_index(drop=True)
        self.assertEqual(fa.dies[KEYS].astype({"LOTID": str, "WAFERID": str}).values.tolist(), dies.values.tolist())
        self.assertEqual(fa.n_rows, len(wl.df))
        # what the condition changes against the facts of every row (said, not asserted: the fixture decides it)
        moved = [n for n, a, b in (("dies", len(whole.dies), len(fa.dies)), ("rows", whole.n_rows, fa.n_rows),
                                   ("shift", whole.shift, fa.shift),
                                   ("groups", _group_sig(whole.groups), _group_sig(fa.groups))) if a != b]
        # warm: the facts of the condition are read from their own file, no csv table
        with mock.patch.object(S, "load_sem_cached", wraps=S.load_sem_cached) as reads:
            again = ws.collection_facts(ALL_SEM, carearea=CA, features="union", where={"RECIPE": "A"})
            self.assertEqual(reads.call_count, 0)
        self.assertEqual((again.key, again.where), (fa.key, fa.where))
        with self.assertRaises(WorkspaceError):
            ws.collection_facts(ALL_SEM, carearea=CA, where={"RECIPE": ["NOPE"]})    # no row: as the load
        print("\n[scope facts] RECIPE A at %s: %d of %d rows, %d of %d dies, %d feature grids equal to the plain path "
              "(%d points); differs from every row's facts in: %s" % (
                  CA, fa.n_rows, whole.n_rows, len(fa.dies), len(whole.dies), len(filled), n_cells,
                  ", ".join(moved) or "nothing"), end="")

    def test_tables_of_a_few_row_load_under_the_condition_equal_those_of_every_kept_row(self):
        ws = self.ws
        tem = self.tem()
        fa = ws.collection_facts(ALL_SEM, carearea=CA, features="union", where=A)
        few = ws.load_sem_collection(ALL_SEM, features="union", carearea=CA, dies=tem, facts=fa, where=A)
        wl = ws.load_sem_collection(ALL_SEM, features="union", carearea=CA, where=A)
        self.assertLess(len(few.df), len(wl.df))
        self.assertEqual(few.df.attrs[LOCAL_FRAME], (float(fa.pitch.pitch_x), float(fa.pitch.pitch_y),
                                                     fa.shift[0], fa.shift[1]))
        # R-124: the die selection is what the test says: TEM dies of RECIPE A in every csv, on more than one die row
        sel = _plain(few.df[KEYS + ["SOURCE"]]).drop_duplicates(KEYS)
        self.assertEqual(sorted(set(sel["SOURCE"])), NAMES)
        self.assertGreater(sel["YINDEX"].nunique(), 1)
        feats = list(fa.filled)
        aligns = aligns_for(wl.df, feats)                         # anchored, as the product stores them
        n = 0
        ma = build_model_table(few.df, feats, tem, aligns, facts=fa, where=A)
        mb = build_model_table(wl.df, feats, tem, aligns)
        pd.testing.assert_frame_equal(ma.df, mb.df, check_exact=True)
        self.assertGreater(int(ma.df[feats].notna().any(axis=1).sum()), 0)
        n += ma.df.size
        for die_features in ("all", "aligned"):
            da = build_die_table(few.df, feats, tem, die_features=die_features, alignments=aligns, facts=fa, where=A)
            db = build_die_table(wl.df, feats, tem, die_features=die_features, alignments=aligns)
            on = db.df[KEYS].astype({"LOTID": str, "WAFERID": str}).merge(
                da.df[KEYS].astype({"LOTID": str, "WAFERID": str}).assign(_h=1), on=KEYS, how="left")["_h"].notna()
            pd.testing.assert_frame_equal(da.df.reset_index(drop=True), db.df.loc[on.to_numpy()].reset_index(drop=True),
                                          check_exact=True)
            n += da.df.size
        pa = build_predict_table(few.df, feats, aligns, positions="all", tem=tem, facts=fa, where=A)
        pb = build_predict_table(wl.df, feats, aligns, positions="all", tem=tem)
        on = pb.df[KEYS].astype({"LOTID": str, "WAFERID": str}).merge(
            pa.df[KEYS].drop_duplicates().astype({"LOTID": str, "WAFERID": str}).assign(_h=1), on=KEYS,
            how="left")["_h"].notna()
        pd.testing.assert_frame_equal(pa.df.reset_index(drop=True), pb.df.loc[on.to_numpy()].reset_index(drop=True),
                                      check_exact=True)
        n += pa.df.size
        # the suggestion of the main feature: the few rows with the facts of the condition = every kept row alone
        sa = suggest_main_feature(few.df, feats, tem, top=None, facts=fa, where=A)
        sb = suggest_main_feature(wl.df, feats, tem, top=None)
        pd.testing.assert_frame_equal(sa.drop(columns=["spec"]), sb.drop(columns=["spec"]), check_exact=True)
        self.assertEqual([s.to_json() if s is not None else None for s in sa["spec"]],
                         [s.to_json() if s is not None else None for s in sb["spec"]])
        # the same with where= on the rows of every row: the builder keeps them itself
        whole = ws.load_sem_collection(ALL_SEM, features="union", carearea=CA)
        pd.testing.assert_frame_equal(build_model_table(whole.df, feats, tem, aligns, where=A).df, mb.df,
                                      check_exact=True)
        print("\n[scope tables] few-row load under RECIPE A with its facts: %d of %d rows; STR, DIE (2), predict and "
              "the suggestion equal every kept row's (%d cells)" % (len(few.df), len(wl.df), n), end="")

    def test_facts_of_another_condition_are_refused(self):
        ws = self.ws
        tem = self.tem()
        whole = ws.collection_facts(ALL_SEM, carearea=CA, features="union")
        fa = ws.collection_facts(ALL_SEM, carearea=CA, features="union", where=A)
        few = ws.load_sem_collection(ALL_SEM, features="union", carearea=CA, dies=tem, facts=fa, where=A)
        feats = list(fa.filled)
        for where in (None, {"RECIPE": ["B"]}):
            with self.assertRaises(DataError):
                ws.load_sem_collection(ALL_SEM, features="union", carearea=CA, dies=tem, facts=fa, where=where)
            with self.assertRaises(DataError):
                suggest_main_feature(few.df, feats, tem, facts=fa, where=where)
            with self.assertRaises(DataError):
                build_model_table(few.df, feats, tem, {}, facts=fa, where=where)
        # rows read under another condition do not go on these facts' grid
        fb_rows = ws.load_sem_collection(ALL_SEM, features="union", carearea=CA, dies=tem,
                                         facts=ws.collection_facts(ALL_SEM, carearea=CA, where={"RECIPE": "B"}),
                                         where={"RECIPE": "B"})
        with self.assertRaises(DataError):
            fa.feature_grid(fb_rows.df, feats[0])
        # the points carry the condition: a search asked under another one refuses them
        pts, grid = fa.feature_grid(few.df, feats[0])
        self.assertEqual(search_alignment(pts, tem, grid, feats[0], where=A).n_dies_with_tem,
                         search_alignment(pts, tem, grid, feats[0]).n_dies_with_tem)
        with self.assertRaises(AlignmentError):
            search_alignment(pts, tem, grid, feats[0], where={"RECIPE": ["B"]})
        with self.assertRaises(AlignmentError):
            search_alignment(pts, tem, grid, feats[0], where={})
        # facts of every row with a condition (the D-44 path) are refused since W6-data-where-tidy (main on E-428):
        # tests/data/test_where_tidy.py holds every call
        with self.assertRaises(ConditionError):
            ws.load_sem_collection(ALL_SEM, features="union", carearea=CA, dies=tem, facts=whole, where=A)

    def test_die_rows_plan_and_member_under_the_condition(self):
        ws = self.ws
        fa = ws.collection_facts(ALL_SEM, carearea=CA, features="union", where=A)
        wl = ws.load_sem_collection(ALL_SEM, features="union", carearea=CA, where=A)
        pick = _plain(wl.df[KEYS]).drop_duplicates().iloc[[0, 7, 20]]
        got = ws.collection_die_rows(ALL_SEM, pick, carearea=CA, features="union", where=A)
        self.assertEqual(got.attrs[WHERE_ATTR], [["RECIPE", ["A"]]])
        ref = _plain(wl.df).merge(pick.assign(_h=1), on=KEYS, how="left")
        ref = ref.loc[ref["_h"].notna().to_numpy()].drop(columns=["_h"])
        pd.testing.assert_frame_equal(_plain(got), ref.reset_index(drop=True), check_exact=True)
        # a die with B rows only gives no row under A
        b_only = _plain(ws.load_sem_collection(ALL_SEM, carearea=CA, where={"RECIPE": "B"}).df[KEYS]).drop_duplicates()
        b_only = b_only.merge(pick.assign(_h=1), on=KEYS, how="left")
        b_only = b_only.loc[b_only["_h"].isna().to_numpy(), KEYS].iloc[[0]]
        self.assertEqual(len(ws.collection_die_rows(ALL_SEM, b_only, carearea=CA, facts=fa, where=A)), 0)
        # the plan of the condition and one member under it
        plan = ws.collection_plan(ALL_SEM, carearea=CA, where=A)
        self.assertEqual(plan.where, [["RECIPE", ["A"]]])
        did = self.ids["W04_LE"]
        m = ws.load_sem_member(plan, did, where=A)
        self.assertEqual(m.df.attrs[WHERE_ATTR], [["RECIPE", ["A"]]])
        mine = _plain(wl.df.loc[(wl.df["SOURCEID"] == did).to_numpy()])
        pd.testing.assert_frame_equal(_plain(m.df), mine[list(m.df.columns)], check_exact=True)
        with self.assertRaises(DataError):
            ws.load_sem_member(plan, did)                       # a plan of a condition takes that condition only

    def test_no_condition_is_every_row(self):
        ws = self.ws
        tem = self.tem()
        a = ws.collection_facts(ALL_SEM, carearea=CA)
        b = ws.collection_facts(ALL_SEM, carearea=CA, where={})
        self.assertEqual((a.key, a.where), (b.key, []))
        pd.testing.assert_frame_equal(ws.tem_coverage(self.tid, carearea=CA), ws.tem_coverage(self.tid, carearea=CA,
                                                                                               where={}))
        few = ws.load_sem_collection(ALL_SEM, features="union", carearea=CA, dies=tem, facts=a)
        self.assertNotIn(WHERE_ATTR, few.df.attrs)
        feats = list(a.filled)
        aligns = aligns_for(few.df, feats)
        pd.testing.assert_frame_equal(build_model_table(few.df, feats, tem, aligns, facts=a).df,
                                      build_model_table(few.df, feats, tem, aligns, facts=a, where={}).df,
                                      check_exact=True)


class CoverageUnderWhereTest(_Base):
    def _expected(self, tem, where):
        """{wafer: dies with TEM that have a row the condition keeps} from a where= load (every row)."""
        rows = self.ws.load_sem_collection(ALL_SEM, carearea=CA, where=where).df
        have = set(map(tuple, _plain(rows[KEYS]).drop_duplicates().values.tolist()))
        out = {}
        for k in map(tuple, _plain(tem[KEYS]).drop_duplicates().values.tolist()):
            out.setdefault((k[0], k[1]), set())
            if k in have:
                out[(k[0], k[1])].add(k)
        return {w: len(v) for w, v in out.items()}

    def test_coverage_counts_the_dies_with_a_kept_row_from_the_keys_and_dies_files(self):
        ws = self.ws
        tem = self.tem()
        plain = ws.tem_coverage(self.tid, carearea=CA)
        ws.load_sem_collection(ALL_SEM, carearea=CA)          # a load writes the keys, meta and dies files
        n_cases = 0
        for where in (A, {"TOOL": ["ETCH-03", "ETCH-07"]}, {"RECIPE": ["A"], "TOOL": ["ETCH-05"]},
                      {"WAFERID_CSV": ["W01"], "RECIPE": ["B"]}):
            with mock.patch.object(S, "load_sem_cached", wraps=S.load_sem_cached) as reads:
                cov = ws.tem_coverage(self.tid, carearea=CA, where=where)
                self.assertEqual(reads.call_count, 0, where)            # warm: no csv table is read
            self.assertEqual(cov.attrs["where"], where_key(where_sets(where)))
            want = self._expected(tem, where)
            got = {(str(r.LOTID), str(r.WAFERID)): int(r.n_matched) for r in cov.itertuples() if r.n_tem_dies}
            self.assertEqual({k: v for k, v in got.items() if k in want}, want, where)
            self.assertEqual({v for k, v in got.items() if k not in want}, {0} if len(got) > len(want) else set())
            self.assertEqual(list(cov[["LOTID", "WAFERID", "n_tem_dies"]].astype(str).values.tolist()),
                             list(plain[["LOTID", "WAFERID", "n_tem_dies"]].astype(str).values.tolist()))
            self.assertTrue((cov["n_matched"] <= plain["n_matched"]).all())
            n_cases += 1
        cov = ws.tem_coverage(self.tid, carearea=CA, where=A)
        lost = [r for r in cov.itertuples() if r.n_matched < r.n_tem_dies]
        self.assertTrue(lost)
        self.assertIn("no row where RECIPE = A", lost[0].note)
        # one csv alone, and a column read from the rows (SITE varies inside a die)
        did = self.ids["W02_LE"]
        one = ws.tem_coverage(self.tid, dataset_id=did, carearea=CA, where=A)
        self.assertEqual(int(one["n_matched"].sum()),
                         int(cov.loc[cov["WAFERID"].astype(str) == "W02_LE", "n_matched"].sum()))
        site = ws.tem_coverage(self.tid, carearea=CA, where={"SITE": ["1"]})
        self.assertEqual(sum(int(x) for x in site["n_matched"]), sum(self._expected(tem, {"SITE": ["1"]}).values()))
        print("\n[scope coverage] %d conditions: matched dies of each wafer = the TEM dies with a kept row; no csv "
              "table read" % n_cases, end="")


class StoredConditionTest(_Base):
    def test_a_stored_alignment_says_its_condition_and_is_marked_never_dropped(self):
        ws = self.ws
        self.tem()
        did = self.ids["W01_LE"]
        spec = AlignmentSpec("series", "row", 3, False, 1)
        ws.save_project_alignment("G1", spec, ["F1"], carearea=CA, where=A)
        ws.save_project_alignment("G2", spec, ["F2"], carearea=CA)
        ws.save_alignment(self.tid, did, "G1", spec, carearea=CA, where={"RECIPE": "A", "TOOL": ["ETCH-03"]})
        ws.set_alignment_series(self.tid, CA, ("row", 3), where=A)
        for where, differs in ((None, {"G1": True, "G2": False}), (A, {"G1": False, "G2": True}),
                               ({"RECIPE": ["B"]}, {"G1": True, "G2": True})):
            rows = ws.project_alignment_rows(carearea=CA, where=where)
            self.assertEqual(dict(zip(rows["group_key"], rows["where_differs"])), differs)
            self.assertEqual(dict(zip(rows["group_key"], rows["where"])), {"G1": {"RECIPE": ["A"]}, "G2": {}})
            self.assertEqual(sorted(ws.project_alignments(carearea=CA)), ["G1", "G2"])     # never left out
        pr = ws.alignment_rows(self.tid, did, carearea=CA, where={"TOOL": "ETCH-03", "RECIPE": "A"})
        self.assertEqual((pr["where"].iloc[0], bool(pr["where_differs"].iloc[0])),
                         ({"RECIPE": ["A"], "TOOL": ["ETCH-03"]}, False))
        self.assertTrue(bool(ws.alignment_rows(self.tid, did, carearea=CA)["where_differs"].iloc[0]))
        self.assertEqual(sorted(ws.alignments(self.tid, did, carearea=CA)[0]), ["G1"])
        got = ws.alignment_series(self.tid, CA)
        self.assertIsInstance(got, SeriesChoice)
        self.assertEqual(got, ("row", 3))
        self.assertEqual((got.where, got.where_differs), ({"RECIPE": ["A"]}, True))
        self.assertFalse(ws.alignment_series(self.tid, CA, where=A).where_differs)
        empty = ws.project_alignment_rows(carearea="1000")
        self.assertEqual(list(empty.columns)[-2:], ["where", "where_differs"])

    def test_a_schema_6_workspace_keeps_its_records_with_no_condition(self):
        root = os.path.join(self.dir, "ws6")
        ws = Workspace(root)
        ws.save_project_alignment("G1", AlignmentSpec("series", "row", 2, False, 0), ["F1"], carearea="")
        ws.close()
        con = sqlite3.connect(os.path.join(root, "semlab.sqlite"))
        for table, sql in (("project_alignment", S.PROJECT_ALIGNMENT_TABLE), ("alignment", S.ALIGNMENT_TABLE),
                           ("alignment_series", S.ALIGNMENT_SERIES_TABLE)):
            old = sql.replace(" where_json TEXT NOT NULL DEFAULT '',", "")
            self.assertNotIn("where_json", old)
            cols = [r[1] for r in con.execute("PRAGMA table_info(%s)" % table).fetchall() if r[1] != "where_json"]
            con.execute(old.replace("CREATE TABLE IF NOT EXISTS %s (" % table, "CREATE TABLE %s_old (" % table))
            con.execute("INSERT INTO %s_old SELECT %s FROM %s" % (table, ", ".join(cols), table))
            con.execute("DROP TABLE %s" % table)
            con.execute("ALTER TABLE %s_old RENAME TO %s" % (table, table))
        con.execute("UPDATE meta SET value = '6' WHERE key = 'schema_version'")
        con.commit()
        con.close()
        ws = Workspace(root)
        try:
            rows = ws.project_alignment_rows(carearea="")
            self.assertEqual((list(rows["group_key"]), rows["where"].iloc[0], bool(rows["where_differs"].iloc[0])),
                             (["G1"], {}, False))
            self.assertEqual(ws._one("SELECT value FROM meta WHERE key = 'schema_version'")[0], S.SCHEMA_VERSION)
        finally:
            ws.close()


class MetaValuesCsvTest(_Base):
    def test_values_say_their_csv_and_whether_the_column_is_constant_inside_each(self):
        ws = self.ws
        ws.load_sem_collection(ALL_SEM, features="union")
        with mock.patch.object(S, "load_sem_cached", wraps=S.load_sem_cached) as reads:
            rec = ws.meta_values("RECIPE", carearea=CA)
            tool = ws.meta_values("TOOL", carearea=CA)
            waf = ws.meta_values("WAFERID_CSV", carearea=CA)
            one = ws.meta_values("TOOL", dataset_id=self.ids["W03_LE"], carearea=CA)
            self.assertEqual(reads.call_count, 0)                 # the list's first show reads no table
        self.assertEqual(list(rec.columns), ["value", "n_rows", "n_csv"])
        self.assertEqual(dict(zip(rec["value"], rec["n_csv"])), {"A": 6, "B": 6})
        self.assertEqual((rec.attrs["constant_in_csv"], rec.attrs["n_csv"]), (False, 6))
        self.assertEqual(set(tool["n_csv"]), {1})
        self.assertEqual((tool.attrs["constant_in_csv"], tool.attrs["n_csv"]), (True, 6))
        self.assertEqual((list(waf["n_csv"]), waf.attrs["constant_in_csv"]), ([6], True))
        self.assertEqual((list(one["n_csv"]), one.attrs["constant_in_csv"], one.attrs["n_csv"]), ([1], True, 1))
        said = ws.meta_values("RECIPE", carearea=CA, limit=1)
        self.assertEqual((list(said.columns), said.attrs["constant_in_csv"]), (["value", "n_rows", "n_csv"], False))


if __name__ == "__main__":
    unittest.main()
