"""Collections of SEM csv (contracts 1.8, D-25), one care area at a time (contracts 1.3, D-27) and the
spelling of care areas, lots and wafers (D-29)."""
import os
import shutil
import sqlite3
import tempfile
import time
import unittest

import numpy as np
import pandas as pd

from semlab.data import (ALL_SEM, AlignmentSpec, DataError, NameMap, Workspace, WorkspaceError, add_local_coords,
                         build_die_table, build_model_table, build_predict_table, expand_careareas, feature_points,
                         location_groups, normalize_carearea, position_grid, resolve_alignments, search_alignment,
                         sniff_csv)
from semlab.data.schema import normalize_wafer_text
from tests._timing import check_budget, quiet_baseline
from tests.data import synth

A_ROW0 = AlignmentSpec("series", "row", 0, False, 0)
A_ROW0_REV = AlignmentSpec("series", "row", 0, True, 0)
A_ROW1 = AlignmentSpec("series", "row", 1, False, 0)
DIE = AlignmentSpec(kind="die")
TABLE_COLS = ["LOTID", "WAFERID", "XINDEX", "YINDEX", "STRUCTURE", "ORD", "SITE", "TEM"]


class _Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="semlab_coll_")
        self.data = os.path.join(self.dir, "data")
        self.ws = None

    def tearDown(self):
        if self.ws is not None:
            self.ws.close()
        shutil.rmtree(self.dir, ignore_errors=True)

    def csv(self, name, lot="LOT01", waf="W01", radius=25.0, seed=7, careareas=("LE500",), frame=None, **kw):
        sem, tem = synth.make_data(wafers=((lot, waf),), radius=radius, seed=seed, careareas=careareas)
        if frame is not None:
            sem = frame(sem)
        p = synth.write_csv(sem, os.path.join(self.data, "sem", name + ".csv"))
        return p, sem, tem

    def open(self, names=None):
        self.ws = Workspace(os.path.join(self.dir, "ws"))
        if names is not None:
            self.ws.save_name_map(names)
        self.ws.scan_source(self.ws.add_source(self.data))
        ds = self.ws.sem_datasets()
        self.ids = dict(zip(ds["name"], ds["id"].astype(int)))
        return self.ws


class CollectionTest(_Base):
    def test_all_sem_named_and_edits(self):
        p1, s1, _ = self.csv("W01", waf="W01", radius=25.0, seed=1)
        _, s2, _ = self.csv("W02", waf="W02", radius=18.0, seed=2)
        _, s3, _ = self.csv("W03", waf="W03", radius=12.0, seed=3)
        self.assertEqual(sniff_csv(p1).kind, "sem_csv")
        self.assertEqual(len({len(s1), len(s2), len(s3)}), 3)  # different die counts per wafer
        ws = self.open()
        cols = ws.sem_collections()
        self.assertEqual(list(cols.columns), ["id", "name", "members", "n_members", "n_wafers", "n_dies", "n_rows",
                                              "builtin", "wafer_by"])
        self.assertEqual(cols["wafer_by"].iloc[0], "dataset")          # D-45: the default, ALL_SEM too
        self.assertEqual((int(cols["id"].iloc[0]), bool(cols["builtin"].iloc[0]), int(cols["n_members"].iloc[0])),
                         (ALL_SEM, True, 3))
        self.assertIsNone(cols["n_rows"].iloc[0])  # not summarised yet
        t = ws.load_sem_collection(ALL_SEM)
        self.assertEqual(t.path, "")
        self.assertEqual(len(t.df), len(s1) + len(s2) + len(s3))
        self.assertEqual([n for _, n in t.sources], ["W01", "W02", "W03"])
        self.assertEqual(t.df["SOURCE"].unique().tolist(), ["W01", "W02", "W03"])
        self.assertEqual(t.df["SOURCEID"].dtype, np.int64)
        self.assertEqual(sorted(t.df["WAFERID"].unique()), ["W01", "W02", "W03"])
        self.assertEqual(t.features, ws.load_sem(self.ids["W01"]).features)
        self.assertEqual(ws.load_sem(self.ids["W02"]).sources, [(self.ids["W02"], "W02")])
        for i in self.ids.values():
            ws.summarise_sem(i)
        row = ws.sem_collections().iloc[0]
        self.assertEqual((row["n_wafers"], row["n_rows"]), (3, len(t.df)))
        self.assertEqual(row["n_dies"], len(t.df[["LOTID", "WAFERID", "XINDEX", "YINDEX"]].drop_duplicates()))
        cid = ws.create_sem_collection("pair", [self.ids["W03"], self.ids["W01"], self.ids["W03"]])
        pair = ws.load_sem_collection(cid)
        self.assertEqual(pair.df["SOURCE"].iloc[0], "W03")  # member order
        self.assertEqual(len(pair.df), len(s1) + len(s3))
        ws.set_sem_collection(cid, name="pair 2", dataset_ids=[self.ids["W02"]])
        got = ws.sem_collections().set_index("id").loc[cid]
        self.assertEqual((got["name"], got["members"]), ("pair 2", [self.ids["W02"]]))
        for bad in (lambda: ws.create_sem_collection("pair 2", []), lambda: ws.create_sem_collection("All SEM csv", []),
                    lambda: ws.set_sem_collection(ALL_SEM, name="x"), lambda: ws.delete_sem_collection(ALL_SEM),
                    lambda: ws.load_sem_collection(999), lambda: ws.create_sem_collection("z", [999]),
                    lambda: ws.load_sem_collection(cid, features="all")):
            with self.assertRaises(WorkspaceError):
                bad()
        ws.delete_sem_collection(cid)
        self.assertEqual(ws.sem_collections()["id"].tolist(), [ALL_SEM])

    def test_common_and_union_features_through_the_name_map(self):
        self.csv("W01", waf="W01", seed=1)
        self.csv("W02", waf="W02", seed=2, frame=lambda s: s.drop(columns=["OVL_Y"]))
        self.csv("W03", waf="W03", seed=3, frame=lambda s: s.rename(columns={"OVL_X": "ovl_x_v2"}))
        ws = self.open(NameMap(feature_aliases={"ovl_x_v2": "OVL_X"}))
        common = ws.load_sem_collection(ALL_SEM, features="common")
        self.assertNotIn("OVL_Y", common.features)
        self.assertIn("OVL_X", common.features)  # W03's ovl_x_v2 through the name map
        self.assertTrue(any("OVL_Y" in w and "W02" in w for w in common.warnings), common.warnings)
        union = ws.load_sem_collection(ALL_SEM, features="union")
        self.assertEqual(union.features, synth.FEATURES)
        w2 = union.df["SOURCE"] == "W02"
        self.assertTrue(union.df.loc[w2, "OVL_Y"].isna().all())
        self.assertTrue(union.df.loc[~w2 & union.df["OVL_X"].notna(), "OVL_Y"].notna().all())
        # the member lacking OVL_Y does not split the group: the keys are those of one whole csv
        one = add_local_coords(ws.load_sem(self.ids["W01"]).df)[0]
        df = add_local_coords(union.df)[0]
        self.assertEqual(sorted(g.key for g in location_groups(df, union.features)),
                         sorted(g.key for g in location_groups(one, synth.FEATURES)))

    def test_member_that_fails(self):
        self.csv("W01", waf="W01", seed=1)
        p2, _, _ = self.csv("W02", waf="W02", seed=2)
        ws = self.open()
        cid = ws.create_sem_collection("two", [self.ids["W01"], self.ids["W02"]])
        only = ws.create_sem_collection("broken", [self.ids["W02"]])
        os.remove(p2)
        t = ws.load_sem_collection(cid)
        self.assertEqual(t.df["SOURCE"].unique().tolist(), ["W01"])
        self.assertTrue(any(w.startswith("W02 is left out") for w in t.warnings), t.warnings)
        with self.assertRaises(WorkspaceError):
            ws.load_sem_collection(only)

    def test_same_wafer_twice_and_empty_keys(self):
        _, s1, _ = self.csv("A", waf="W01", seed=1)
        self.csv("B", waf="W01", seed=1)                                    # the same wafer again: overlaps
        self.csv("C", waf="W05", seed=5, frame=lambda s: s.loc[s["XINDEX"] < 0])
        _, s4, _ = self.csv("D", waf="W05", seed=5, frame=lambda s: s.loc[s["XINDEX"] >= 0])  # split, no overlap
        _, s5, _ = self.csv("E", seed=6, frame=lambda s: s.drop(columns=["LOTID", "WAFERID"]))
        ws = self.open()
        # the rules of lot + wafer ids (wafer_by 'ids', W5; by dataset see test_wafer_by)
        t = ws.load_sem_collection(ws.create_sem_collection("AB", [self.ids["A"], self.ids["B"]], wafer_by="ids"))
        self.assertEqual(len(t.df), len(s1))
        self.assertTrue(any("in both A and B" in w and "left out" in w for w in t.warnings), t.warnings)
        self.assertTrue(any("set the collection's wafers to one per csv" in w for w in t.warnings), t.warnings)
        self.assertFalse(t.df.duplicated(["WAFERID", "XINDEX", "YINDEX", "RELATIVEID", "CAREAREA"]).any())
        cd = ws.load_sem_collection(ws.create_sem_collection("CD", [self.ids["C"], self.ids["D"]], wafer_by="ids"))
        self.assertEqual(cd.df["SOURCE"].unique().tolist(), ["C", "D"])
        self.assertTrue(any("split over C and D" in w for w in cd.warnings), cd.warnings)
        ae = ws.load_sem_collection(ws.create_sem_collection("AE", [self.ids["A"], self.ids["E"]], wafer_by="ids"))
        self.assertEqual(ae.df.loc[ae.df["SOURCE"] == "E", "WAFERID"].unique().tolist(), ["E"])
        self.assertTrue(any("E has no lot or wafer" in w for w in ae.warnings), ae.warnings)
        alone = ws.load_sem_collection(ws.create_sem_collection("E only", [self.ids["E"]], wafer_by="ids"))
        self.assertEqual(alone.df["WAFERID"].unique().tolist(), [""])  # one member: kept as it is
        self.assertEqual(len(alone.df), len(s5))


class CollectionAlignmentTest(_Base):
    def setUp(self):
        super().setUp()
        _, _, t1 = self.csv("W01", waf="W01", radius=25.0, seed=1)
        _, _, t2 = self.csv("W02", waf="W02", radius=18.0, seed=2)
        self.csv("W03", waf="W03", radius=12.0, seed=3)
        _, t4 = synth.make_data(wafers=(("LOT01", "W04"),), radius=12.0, seed=4)
        d2 = t2[["XINDEX", "YINDEX"]].drop_duplicates().iloc[:5]
        t2 = t2.merge(d2, on=["XINDEX", "YINDEX"])
        self.tem = pd.concat([t1, t2, t4], ignore_index=True)  # W03 has no TEM, W04 no csv
        ws = self.open()
        self.tid = ws.create_tem_dataset("TEM", self.tem, ["T%d" % i for i in range(1, 7)])
        one = add_local_coords(ws.load_sem(self.ids["W01"]).df)[0]
        self.groups = location_groups(one, synth.FEATURES)
        for g in self.groups:
            ws.save_project_alignment(g.key, A_ROW0 if "GLR_FSW_L0" in g.features else DIE, g.features)
        self.a = [g for g in self.groups if "GLR_FSW_L0" in g.features][0]
        ws.save_alignment(self.tid, self.ids["W02"], self.a.key, A_ROW1)                           # W02's own
        ws.save_alignment(self.tid, self.ids["W01"], self.a.key, A_ROW0_REV, wafer=("LOT01", "W01"))  # override

    def test_collection_alignments_feed_the_builders(self):
        ws = self.ws
        project = {k: s for k, (s, _f) in ws.project_alignments().items()}
        defaults, overrides = ws.collection_alignments(self.tid, ALL_SEM)
        self.assertEqual(defaults, {})
        self.assertEqual(overrides[("LOT01", "W02")][self.a.key], A_ROW1)
        self.assertEqual(overrides[("LOT01", "W01")][self.a.key], A_ROW0_REV)
        self.assertNotIn(("LOT01", "W03"), overrides)
        coll = ws.load_sem_collection(ALL_SEM)
        # the stacked frame's text keys are categorical (memory); the tables must equal the per-file ones
        self.assertEqual([str(coll.df[c].dtype) for c in ("SOURCE", "LOTID", "WAFERID", "CAREAREA")],
                         ["category"] * 4)
        tem = ws.tem_values(self.tid)
        stacked = build_model_table(coll.df, coll.features, tem, project, overrides)
        parts = []
        for name in ("W01", "W02", "W03"):
            did = self.ids[name]
            df = ws.load_sem(did).df
            own, byw = ws.alignments(self.tid, did)
            al = dict(project)
            al.update(own)
            wafers = df[["LOTID", "WAFERID"]].drop_duplicates()
            t = tem.merge(wafers, on=["LOTID", "WAFERID"])
            parts.append(build_model_table(df, coll.features, t, al, byw).df)
        per_file = pd.concat(parts, ignore_index=True)
        keys = TABLE_COLS[:6]
        got = stacked.df.loc[stacked.df["WAFERID"] != "W04"].sort_values(keys).reset_index(drop=True)
        want = per_file.sort_values(keys).reset_index(drop=True)
        self.assertEqual(len(got), len(want))
        self.assertGreater(len(got), 0)
        pd.testing.assert_frame_equal(got[list(want.columns)], want, check_dtype=False, rtol=1e-9)
        self.assertTrue(stacked.df.loc[stacked.df["WAFERID"] == "W04", "GLR_FSW_L0"].isna().all())
        # the DIE level and the predict table take the stacked frame too
        die = build_die_table(coll.df, coll.features, tem, alignments=project, wafer_alignments=overrides)
        self.assertEqual(set(die.df["WAFERID"]), {"W01", "W02", "W03"}, die.report.get("warnings"))
        pred = build_predict_table(coll.df, coll.features, project, overrides)
        self.assertEqual(set(pred.df["WAFERID"]), {"W01", "W02", "W03"}, pred.report.get("warnings"))

    def test_tem_coverage_notes(self):
        ws = self.ws
        extra = pd.DataFrame({"LOTID": ["LOT01", ""], "WAFERID": ["W01", ""], "XINDEX": [99, 1], "YINDEX": [99, 1],
                              "STRUCTURE": ["T1", "T1"], "TEM": [1.0, 2.0]})
        ws.append_tem_values(self.tid, extra)
        raw = ws.tem_coverage(self.tid)
        cov = raw.set_index("WAFERID")
        self.assertEqual(list(raw.columns), ["LOTID", "WAFERID", "SOURCE", "n_tem_dies", "n_matched",
                                                           "unmatched", "n_sem_dies", "note"])
        self.assertEqual(cov.loc["W01", "note"], "wafer found, die (99, 99) is not in it")
        self.assertEqual(cov.loc["W01", "unmatched"], [(99, 99)])
        self.assertEqual(cov.loc["W01", "n_matched"], cov.loc["W01", "n_tem_dies"] - 1)
        self.assertEqual((cov.loc["W02", "n_matched"], cov.loc["W02", "note"]), (5, ""))
        self.assertEqual(cov.loc["W03", "note"], "no TEM die on this wafer")
        self.assertEqual(cov.loc["W04", "note"], "no csv has this wafer")
        self.assertEqual(cov.loc["", "note"], "TEM has no lot or wafer and the collection has 3 wafers")
        one = ws.tem_coverage(self.tid, dataset_id=self.ids["W02"])
        self.assertEqual(set(one.loc[one["WAFERID"] == "W02", "SOURCE"]), {"W02"})
        # W5-data-single-csv: one csv is a collection of one by dataset, so the TEM die with no lot or wafer goes to
        # its only wafer, as in ALL_SEM of one csv (under ids: "TEM has no lot or wafer and the csv has 1 wafer")
        self.assertEqual(sorted(one.loc[one["WAFERID"] == "W02", "n_tem_dies"].tolist()), [1, 5])
        synth.by_ids(ws)
        one = ws.tem_coverage(self.tid, dataset_id=self.ids["W02"]).set_index("WAFERID")
        self.assertEqual((one.loc["W02", "SOURCE"], one.loc["W02", "n_matched"]), ("W02", 5))
        self.assertEqual(one.loc["", "note"], "TEM has no lot or wafer and the csv has 1 wafer")
        with self.assertRaises(WorkspaceError):
            ws.tem_coverage(self.tid, collection_id=ALL_SEM, dataset_id=self.ids["W02"])

    def test_append_tem_values(self):
        ws = self.ws
        before = ws.tem_values(self.tid)
        d = before.iloc[:6].copy()
        d["TEM"] = d["TEM"] + 100.0
        out = ws.append_tem_values(self.tid, d.drop(columns=["ORD"]))
        self.assertEqual(len(out), len(before))
        self.assertTrue(any("replaced" in w for w in out.attrs["warnings"]), out.attrs["warnings"])
        k = ["LOTID", "WAFERID", "XINDEX", "YINDEX", "STRUCTURE"]
        m = out.merge(d[k + ["TEM"]], on=k, suffixes=("", "_new"))
        np.testing.assert_allclose(m["TEM"], m["TEM_new"])
        bad = d.drop(columns=["ORD"]).assign(STRUCTURE="T99")
        with self.assertRaises(WorkspaceError):
            ws.append_tem_values(self.tid, bad)


def _two_areas(sem):
    """Two care areas on different positions (the second landing energy measures elsewhere)."""
    out = sem.copy()
    le = out["CAREAREA"] == "LE1000"
    out.loc[le, "WAFERXREL"] = out.loc[le, "WAFERXREL"] + 0.31
    return out


class CareAreaTest(_Base):
    def test_one_care_area_at_a_time(self):
        self.csv("W01", waf="W01", seed=1, careareas=("LE500", "LE1000"), frame=_two_areas)
        self.csv("W02", waf="W02", seed=2, careareas=("LE500", "LE1000"), frame=_two_areas)
        ws = self.open()
        _, tem = synth.make_data(wafers=(("LOT01", "W01"),), seed=1)
        tid = ws.create_tem_dataset("TEM", tem, ["T%d" % i for i in range(1, 7)])
        did = self.ids["W01"]
        df = add_local_coords(ws.load_sem(did).df)[0]
        g500 = location_groups(expand_careareas(df, synth.FEATURES, "filter", "LE500")[0], synth.FEATURES)
        g1000 = location_groups(expand_careareas(df, synth.FEATURES, "filter", "LE1000")[0], synth.FEATURES)
        # the fault D-27 closes: the keys are the same on both landing energies
        self.assertTrue({g.key for g in g1000} <= {g.key for g in g500})
        self.assertTrue(len(g1000) >= 2)
        a = [g for g in g500 if "GLR_FSW_L0" in g.features][0]
        ws.save_project_alignment(a.key, A_ROW0, a.features, carearea="LE500")
        ws.save_alignment(tid, did, a.key, A_ROW1, carearea="LE500")
        ws.save_alignment(tid, did, a.key, A_ROW1, carearea="LE500", wafer=("LOT01", "W01"))
        self.assertIn(a.key, ws.project_alignments(carearea="LE500"))
        self.assertEqual(ws.project_alignments(carearea="LE1000"), {})
        self.assertEqual(ws.alignments(tid, did, carearea="LE1000"), ({}, {}))
        self.assertEqual(ws.alignments(tid, did, carearea="LE500")[1], {("LOT01", "W01"): {a.key: A_ROW1}})
        self.assertEqual(ws.collection_alignments(tid, ALL_SEM, carearea="LE1000"), ({}, {}))
        self.assertIn(("LOT01", "W01"), ws.collection_alignments(tid, ALL_SEM, carearea="LE500")[1])
        self.assertEqual(resolve_alignments(g1000, ws.project_alignments(carearea="LE1000"),
                                            ws.alignments(tid, did, carearea="LE1000")[0]), {})
        self.assertEqual(len(ws.alignment_rows(tid, did, carearea="LE1000")), 0)
        # carearea=None on data with two care areas: refused, never an arbitrary answer
        for call in (lambda: ws.alignments(tid, did), lambda: ws.project_alignments(),
                     lambda: ws.collection_alignments(tid, ALL_SEM), lambda: ws.tem_coverage(tid),
                     lambda: ws.save_alignment(tid, did, a.key, A_ROW0)):
            with self.assertRaises(DataError):
                call()
        # the functions hold the rule
        mixed = df
        pts = feature_points(mixed, "GLR_FSW_L0")
        for call in (lambda: build_model_table(mixed, synth.FEATURES, tem, {a.key: A_ROW0}),
                     lambda: build_die_table(mixed, synth.FEATURES, tem),
                     lambda: build_predict_table(mixed, synth.FEATURES, {a.key: A_ROW0}),
                     lambda: search_alignment(pts, tem, position_grid(pts)[1], "GLR_FSW_L0")):
            with self.assertRaises(DataError) as cm:
                call()
            self.assertIn("LE1000", str(cm.exception))
        piv, names = expand_careareas(df, synth.FEATURES, "pivot")
        one = piv.loc[piv["CAREAREA"] == "LE500"]
        with self.assertRaises(DataError):
            build_model_table(one, names, tem, {a.key: A_ROW0})
        # coverage per care area: a die measured only in LE1000
        cov = ws.tem_coverage(tid, dataset_id=did, carearea="LE500").set_index("WAFERID")
        self.assertEqual(cov.loc["W01", "note"], "")
        coll = ws.load_sem_collection(ALL_SEM, carearea="LE1000")
        self.assertEqual(coll.careareas, ["LE1000"])

    def test_die_not_measured_in_the_care_area(self):
        def drop_die(s):
            s = _two_areas(s)
            return s.loc[~((s["XINDEX"] == 0) & (s["YINDEX"] == 0) & (s["CAREAREA"] == "LE500"))]
        self.csv("W01", waf="W01", seed=1, careareas=("LE500", "LE1000"), frame=drop_die)
        self.csv("W02", waf="W02", seed=2, careareas=("LE1000",))
        ws = self.open()
        _, tem = synth.make_data(wafers=(("LOT01", "W01"),), seed=1)
        tid = ws.create_tem_dataset("TEM", tem, ["T%d" % i for i in range(1, 7)])
        cov = ws.tem_coverage(tid, carearea="LE500")
        w1 = cov.set_index("WAFERID").loc["W01"]
        self.assertEqual(w1["note"], "die (0, 0) was not measured in LE500")
        self.assertTrue(any("W02 has no row in care area LE500" in w for w in cov.attrs["warnings"]))
        t = ws.load_sem_collection(ALL_SEM, carearea="LE500")
        self.assertEqual(t.df["SOURCE"].unique().tolist(), ["W01"])
        self.assertTrue(any("W02 has no row in care area LE500" in w for w in t.warnings), t.warnings)

    def test_migration_from_schema_2(self):
        self.csv("ONE", waf="W01", seed=1)
        self.csv("TWO", waf="W02", seed=2, careareas=("LE500", "LE1000"))
        ws = self.open()
        for i in self.ids.values():
            ws.summarise_sem(i)
        _, tem = synth.make_data(wafers=(("LOT01", "W01"),), seed=1)
        tid = ws.create_tem_dataset("TEM", tem, ["T%d" % i for i in range(1, 7)])
        ids_before = ws.sem_datasets()[["id", "name"]].values.tolist()
        ws.close()
        self.ws = None
        con = sqlite3.connect(os.path.join(self.dir, "ws", "semlab.sqlite"), isolation_level=None)
        con.execute("BEGIN")
        con.execute("DROP TABLE alignment")
        con.execute("CREATE TABLE alignment (tem_dataset_id INTEGER NOT NULL REFERENCES tem_dataset(id) ON DELETE "
                    "CASCADE, sem_dataset_id INTEGER NOT NULL REFERENCES sem_dataset(id) ON DELETE CASCADE, "
                    "group_key TEXT NOT NULL, wafer_key TEXT NOT NULL DEFAULT '', spec_json TEXT NOT NULL, "
                    "score_json TEXT, source TEXT NOT NULL CHECK (source IN ('auto','user')), updated_at TEXT NOT "
                    "NULL, PRIMARY KEY (tem_dataset_id, sem_dataset_id, group_key, wafer_key))")
        con.execute("DROP TABLE project_alignment")
        con.execute("CREATE TABLE project_alignment (group_key TEXT PRIMARY KEY, spec_json TEXT NOT NULL, "
                    "features_json TEXT NOT NULL, score_json TEXT, source TEXT NOT NULL CHECK (source IN "
                    "('auto','user')), updated_at TEXT NOT NULL)")
        con.execute("DROP TABLE sem_collection_member")
        con.execute("DROP TABLE sem_collection")
        for name in ("ONE", "TWO"):
            con.execute("INSERT INTO alignment VALUES (?, ?, 'Gk', '', ?, NULL, 'user', 'then')",
                        (tid, self.ids[name], A_ROW0.to_json()))
        con.execute("INSERT INTO project_alignment VALUES ('Gk', ?, '[]', NULL, 'user', 'then')", (A_ROW0.to_json(),))
        con.execute("UPDATE meta SET value = '2' WHERE key = 'schema_version'")
        con.execute("COMMIT")
        con.close()
        ws = self.ws = Workspace(os.path.join(self.dir, "ws"))
        con = ws._conn()
        self.assertEqual(con.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()[0], "16")   # W8 pos features (D-50 C), W8 placement proof (D-51), W8 refined points (D-53), W6 (D-48), W7 (D-49), W8 (D-50), W8 placement
        self.assertEqual(con.execute("PRAGMA foreign_key_check").fetchall(), [])
        self.assertEqual(ws.sem_datasets()[["id", "name"]].values.tolist(), ids_before)
        self.assertEqual(ws.alignments(tid, self.ids["ONE"])[0], {"Gk": A_ROW0})          # its one care area
        self.assertEqual(ws.alignments(tid, self.ids["TWO"], carearea="LE500"), ({}, {}))  # kept under '?'
        rows = ws.alignment_rows(tid, self.ids["TWO"], carearea="LE500")
        self.assertEqual(rows["carearea"].tolist(), ["?"])
        self.assertEqual(ws.project_alignments(carearea="LE500"), {})   # the project had two care areas
        self.assertEqual(ws.project_alignment_rows(carearea="LE500")["carearea"].tolist(), ["?"])
        self.assertEqual(ws.sem_collections()["id"].tolist(), [ALL_SEM])  # the new tables exist


class GuessTemWaferTest(_Base):
    def test_from_folders_and_name(self):
        empty = Workspace(os.path.join(self.dir, "empty_ws"))
        try:
            guess, why = empty.guess_tem_wafer(os.path.join(self.dir, "LOT01", "W01", "tem.csv"))
            self.assertIsNone(guess)
            self.assertIn("knows no wafer", why)
        finally:
            empty.close()
        self.csv("ONE", waf="W01", seed=1)
        self.csv("TWO", waf="W02", seed=2)
        ws = self.open()
        for i in self.ids.values():
            ws.summarise_sem(i)
        guess, why = ws.guess_tem_wafer(os.path.join(self.dir, "tem", "LOT01", "W02", "tem.csv"))
        self.assertEqual(guess, ("LOT01", "W02"))
        self.assertIn("LOT01/W02", why)
        self.assertEqual(ws.guess_tem_wafer(os.path.join(self.dir, "tem", "thickness_LOT01_W01.csv"))[0],
                         ("LOT01", "W01"))
        guess, why = ws.guess_tem_wafer(os.path.join(self.dir, "tem", "thickness.csv"))
        self.assertIsNone(guess)
        self.assertIn("no single known wafer", why)
        # both wafers named: no single one
        self.assertIsNone(ws.guess_tem_wafer(os.path.join(self.dir, "tem", "LOT01_W01_W02.csv"))[0])


class SpellingTest(_Base):
    def test_normalize_carearea(self):
        minus, fw = chr(0x2212), lambda t: "".join(chr(ord(c) + 0xFEE0) for c in t)
        for v in ("1", "1.0", "01", " 1 ", "1e0", 1, 1.0, "+1", fw("1"), fw("1.0")):
            self.assertEqual(normalize_carearea(v), "1", repr(v))
        self.assertEqual(normalize_carearea(minus + "2"), "-2")
        self.assertEqual(normalize_carearea("1.5"), "1.5")
        self.assertEqual(normalize_carearea("5e2"), "500")
        self.assertEqual(normalize_carearea(" LE500 "), "LE500")
        for v in ("", None, float("nan"), "  "):
            self.assertEqual(normalize_carearea(v), "")
        for v, want in (("3.0", "3"), ("03", "03"), ("03.00", "03"), ("W01", "W01"), (" 3 ", "3"), ("3.5", "3.5")):
            self.assertEqual(normalize_wafer_text(v), want, v)

    def test_one_spelling_in_csv_and_collection(self):
        def spell(values):
            def f(s):
                s = s.copy()
                s["CAREAREA"] = [values[i % len(values)] for i in range(len(s))]
                return s
            return f
        self.csv("A", waf="3.0", seed=1, frame=spell(["500", "500.0", "0500", "1000", "2000", ""]))
        self.csv("B", waf="W02", seed=2, frame=spell(["5e2", "1000.0"]))
        ws = self.open()
        ta = ws.load_sem(self.ids["A"])
        self.assertEqual(ta.careareas, ["500", "1000", "2000", ""])   # numbers by value, then texts
        self.assertEqual(sorted(ta.df["WAFERID"].unique()), ["3"])
        self.assertTrue(any("blank care area" in w for w in ta.warnings), ta.warnings)
        coll = ws.load_sem_collection(ALL_SEM)
        self.assertEqual(coll.careareas, ["500", "1000", "2000", ""])
        self.assertEqual(ws.collection_careareas(ALL_SEM), ["500", "1000", "2000", ""])
        ws.save_project_alignment("Gk", A_ROW0, ["F"], carearea=500.0)
        self.assertIn("Gk", ws.project_alignments(carearea="0500"))
        self.assertEqual(len(expand_careareas(coll.df, coll.features, "filter", 500)[0]),
                         int((coll.df["CAREAREA"] == "500").sum()))

    def test_wafer_numbers_between_sem_and_tem(self):
        self.csv("A", lot="L", waf="3.0", seed=1)
        self.csv("B", lot="L", waf="7", seed=2)
        self.csv("C", lot="L", waf="07", seed=3)
        ws = synth.by_ids(self.open())     # the notes of lot + wafer ids (W5; by dataset: test_wafer_by)
        _, tem = synth.make_data(wafers=(("L", "03"),), seed=1)
        _, tem7 = synth.make_data(wafers=(("L", "007"),), seed=2)
        _, tem3 = synth.make_data(wafers=(("L", "3.00"),), seed=1)
        tid = ws.create_tem_dataset("TEM", pd.concat([tem, tem7]), ["T%d" % i for i in range(1, 7)])
        cov = ws.tem_coverage(tid).set_index("WAFERID")
        self.assertEqual(cov.loc["03", "note"], "TEM wafer 'L/03' taken as csv wafer 'L/3'")
        self.assertEqual(cov.loc["03", "n_matched"], cov.loc["03", "n_tem_dies"])
        self.assertIn("none is taken", cov.loc["007", "note"])   # '7' and '07' could both be meant
        self.assertEqual(cov.loc["007", "n_matched"], 0)
        t3 = ws.create_tem_dataset("TEM 3", tem3, ["T%d" % i for i in range(1, 7)])
        self.assertEqual(ws.tem_values(t3)["WAFERID"].unique().tolist(), ["3"])  # '3.00' is '3' in TEM too
        self.assertEqual(ws.tem_coverage(t3).set_index("WAFERID").loc["3", "note"], "")


class BudgetTest(_Base):
    def test_twenty_members_from_warm_caches(self):
        rng = np.random.RandomState(0)
        n = 30000
        feats = ["F%02d" % i for i in range(20)]
        xi = rng.randint(-7, 8, n)
        yi = rng.randint(-7, 8, n)
        df = pd.DataFrame({"LOTID": "LOT01", "WAFERID": "WXX", "SITE": 1, "XINDEX": xi, "YINDEX": yi,
                           "CAREAREA": "LE500", "WAFERXREL": xi * 10.0 + rng.uniform(0, 9, n),
                           "WAFERYREL": yi * 12.0 + rng.uniform(0, 11, n)})
        for f in feats:
            df[f] = rng.normal(0, 1, n).round(5)
        text = df.to_csv(index=False)
        os.makedirs(os.path.join(self.data, "sem"))
        for i in range(20):
            with open(os.path.join(self.data, "sem", "M%02d.csv" % i), "w", newline="") as fh:
                fh.write(text.replace(",WXX,", ",W%02d," % i))
        ws = self.open()
        ws.load_sem_collection(ALL_SEM)  # cold: fills the caches
        best = float("inf")
        base = [quiet_baseline()]
        for _ in range(2):
            t0 = time.perf_counter()
            t = ws.load_sem_collection(ALL_SEM)
            best = min(best, time.perf_counter() - t0)
        base.append(quiet_baseline())
        mb = t.df.memory_usage(deep=True).sum() / 1e6
        print("\n[collection] 20 members x 30,000 rows x 20 features from warm caches: %.2f s, frame %.0f MB "
              "(%d rows)" % (best, mb, len(t.df)))
        self.assertEqual(len(t.df), 20 * n)
        check_budget(self, best, 2.0, "[collection] 20 members from warm caches", base)


if __name__ == "__main__":
    unittest.main()
