"""W5-data-wafer-by (D-41, D-42, D-43, D-45, D-46): a collection's wafers by csv dataset (the default) or by lot +
wafer id; the TEM DATASET column, its default and `assign_tem`; `tem_for` with `attrs["unmatched"]`; one flow after
it; the search kept to rows or to columns and the stored choice.

The 4 csv set: four csv that all say lot A, wafer 1, with the same dies (values of their own). Expected counts are
written in the asserts before the first run."""
import os
import shutil
import sqlite3
import tempfile
import time
import unittest

import numpy as np
import pandas as pd

from semlab.data import (ALL_SEM, AlignmentError, AlignmentSpec, TemMapping, Workspace, WorkspaceError,
                         add_local_coords, build_die_table, build_model_table, feature_points, load_tem_csv,
                         location_groups, position_grid, search_alignment, sniff_csv, sniff_tem_csv,
                         suggest_main_feature, tem_grid_to_long, tem_long_to_grid)
from semlab.data.schema import DATASET, WAFERID_CSV
from tests.data import synth

load_tests = synth.prefetching("per_wafer")       # the trees below are written by child processes at once

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.join(os.path.dirname(os.path.dirname(HERE)), "sample_data")
KEYS = ["LOTID", "WAFERID", "XINDEX", "YINDEX"]
MAIN = "GLR_FSW_L0"
FOUR = ("c1", "c2", "c3", "c4")


def _plain(df):
    out = df.copy()
    for c in ("SOURCE", "LOTID", "WAFERID", "CAREAREA"):
        if c in out.columns:
            out[c] = out[c].astype(str)
    out.attrs.clear()
    return out


def _search_input(df, feature=MAIN):
    pts, grid = position_grid(feature_points(df, feature))
    p = pts[KEYS + ["ROW", "COL"]].copy()
    p["value"] = pts["value"].to_numpy()
    return p, grid


def _summary(res):
    return [(c.spec.to_json(), round(c.r2, 12), c.n_pairs, c.n_dies) for c in res.candidates]


class _Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="semlab_wafer_by_")
        self.data = os.path.join(self.dir, "data")
        self.ws = None

    def tearDown(self):
        if self.ws is not None:
            self.ws.close()
        shutil.rmtree(self.dir, ignore_errors=True)

    def open(self, source=None):
        self.ws = Workspace(os.path.join(self.dir, "ws"))
        self.ws.scan_source(self.ws.add_source(source or self.data))
        ds = self.ws.sem_datasets()
        self.ids = dict(zip(ds["name"], ds["id"].astype(int)))
        return self.ws

    def four(self):
        """The 4 csv set: lot A, wafer 1, the same dies (radius 25), values of their own (seed). Returns the TEM
        of c1 (lot A, wafer 1) and each csv's TEM."""
        tems = {}
        for k, name in enumerate(FOUR):
            sem, tem = synth.make_data(wafers=(("A", "1"),), radius=25.0, seed=11 + k)
            p = synth.write_csv(sem, os.path.join(self.data, "sem", name + ".csv"))
            self.assertEqual(sniff_csv(p).kind, "sem_csv")                       # R-21
            tems[name] = tem
        return tems


class FourCsvTest(_Base):
    def test_ids_as_before_and_dataset_keeps_every_row(self):
        from semlab.ml.validate import group_labels     # the test only: semlab.data does not import ml
        self.four()
        ws = self.open()
        n1 = len(ws.load_sem(self.ids["c1"]).df)
        dies = ws.load_sem(self.ids["c1"]).df[KEYS].drop_duplicates()
        for name in FOUR[1:]:                       # the same dies in each csv
            d = ws.load_sem(self.ids[name]).df[KEYS].drop_duplicates()
            pd.testing.assert_frame_equal(d.reset_index(drop=True), dies.reset_index(drop=True))
        # ALL_SEM by dataset (D-45: the default)
        self.assertEqual(ws.sem_collections()["wafer_by"].iloc[0], "dataset")
        t = ws.load_sem_collection(ALL_SEM)
        self.assertEqual(len(t.df), 4 * n1)                                    # every row kept
        self.assertEqual(sorted(set(zip(t.df["LOTID"].astype(str), t.df["WAFERID"].astype(str)))),
                         [("A", n) for n in FOUR])                             # 4 wafers, named after the csv
        self.assertEqual(set(t.df[WAFERID_CSV]), {"1"})                        # the csv's own cell
        self.assertFalse(any("left out" in w for w in t.warnings), t.warnings)
        self.assertEqual(list(t.df.columns)[-4:], [WAFERID_CSV, "SRCROW", "SOURCE", "SOURCEID"])
        local = add_local_coords(t.df)[0]
        lowo = group_labels(local, "LOWO")
        self.assertEqual(len(set(lowo)), 4)
        lofo = group_labels(local, "LOFO", site_scope="wafer")
        per_csv_sites = sum(len(set(local.loc[local["SOURCE"] == n, "SITE"])) for n in FOUR)
        self.assertEqual(len(set(lofo)), per_csv_sites)                        # one per site of each csv
        self.assertEqual(len(set(lofo)), 4 * len(set(local.loc[local["SOURCE"] == "c1", "SITE"])))
        lodo = group_labels(local, "LODO")
        self.assertEqual(len(set(lodo)), 4 * len(dies))
        # ids: the rows of before, the warning of before with its new ending
        ws.set_sem_collection(ALL_SEM, wafer_by="ids")
        self.assertEqual(ws.sem_collections()["wafer_by"].iloc[0], "ids")
        u = ws.load_sem_collection(ALL_SEM)
        self.assertEqual(len(u.df), n1)
        self.assertEqual(len([w for w in u.warnings if "in both" in w and "left out" in w]), 3)
        self.assertTrue(all("set the collection's wafers to one per csv" in w for w in u.warnings if "in both" in w))
        self.assertNotIn(WAFERID_CSV, u.df.columns)
        self.assertEqual(len(set(group_labels(add_local_coords(u.df)[0], "LOWO"))), 1)
        # a collection of its own, and set_sem_collection's checks
        cid = ws.create_sem_collection("four", [self.ids[n] for n in FOUR])
        self.assertEqual(ws.sem_collections().set_index("id").loc[cid, "wafer_by"], "dataset")
        for i in self.ids.values():
            ws.summarise_sem(i)
        row = ws.sem_collections().set_index("id").loc[cid]
        self.assertEqual((row["n_wafers"], row["n_dies"]), (4, 4 * len(dies)))
        self.assertEqual(ws.sem_collections().set_index("id").loc[ALL_SEM, "n_wafers"], 1)   # ids: one wafer
        with self.assertRaises(WorkspaceError):
            ws.create_sem_collection("bad", [self.ids["c1"]], wafer_by="csv")
        with self.assertRaises(WorkspaceError):
            ws.set_sem_collection(ALL_SEM, name="x", wafer_by="ids")
        ws.set_sem_collection(cid, wafer_by="ids")
        self.assertEqual(len(ws.load_sem_collection(cid).df), n1)
        print("\n[wafer_by four] %d rows a csv: dataset %d rows, 4 wafers, LOWO %d, LOFO %d, LODO %d; ids %d rows, "
              "LOWO 1" % (n1, len(t.df), len(set(lowo)), len(set(lofo)), len(set(lodo)), len(u.df)), end="")

    def test_several_wafers_in_one_csv(self):
        """sample_data's awkward/two_wafers.csv (W6: the shape of before) holds LOT08/W01 and W02: by dataset two
        wafers named name:id, never one; LOT03_W01 beside it is one wafer named by its csv."""
        ws = self.open(SAMPLE)
        cid = ws.create_sem_collection("grid", [self.ids["two_wafers"], self.ids["LOT03_W01"]])
        t = ws.load_sem_collection(cid, carearea="LE500")
        got = sorted(set(zip(t.df["LOTID"].astype(str), t.df["WAFERID"].astype(str), t.df[WAFERID_CSV])))
        self.assertEqual(got, [("LOT03", "LOT03_W01", "W01"), ("LOT08", "two_wafers:W01", "W01"),
                               ("LOT08", "two_wafers:W02", "W02")])
        self.assertTrue(any("two_wafers holds 2 wafers" in w for w in t.warnings), t.warnings)
        # the same rows as by ids, the same order: only the wafer cell differs
        ws.set_sem_collection(cid, wafer_by="ids")
        u = ws.load_sem_collection(cid, carearea="LE500")
        a, b = _plain(t.df).drop(columns=[WAFERID_CSV, "WAFERID"]), _plain(u.df).drop(columns=["WAFERID"])
        pd.testing.assert_frame_equal(a, b, check_exact=True)

    def test_plan_dies_and_member_rows_by_dataset(self):
        """The plan, the facts, a dies= load (with and without facts) and load_sem_member follow the rule."""
        tems = self.four()
        ws = self.open()
        plan = ws.collection_plan(ALL_SEM)
        stack = ws.load_sem_collection(ALL_SEM, features="union")
        self.assertEqual(plan.wafer_by, "dataset")
        self.assertEqual(plan.columns, [c for c in stack.df.columns if c not in ("SOURCE", "SOURCEID")])
        for did, name in plan.sources:
            m = ws.load_sem_member(plan, did)
            ref = stack.df.loc[stack.df["SOURCEID"] == did].reset_index(drop=True)
            pd.testing.assert_frame_equal(_plain(m.df), _plain(ref), check_exact=True, obj=name)
        facts = ws.collection_facts(ALL_SEM)
        self.assertEqual(facts.wafer_by, "dataset")
        self.assertEqual(sorted(set(facts.dies["WAFERID"])), list(FOUR))
        # dies of c2 and c4 only: the TEM assigned to them
        tid = ws.create_tem_dataset("T", pd.concat([tems["c2"].assign(DATASET="c2"), tems["c4"].assign(DATASET="c4")]),
                                    ["T%d" % i for i in range(1, 7)])
        tem = ws.tem_for(tid)
        self.assertEqual(tem.attrs["unmatched"], [])
        self.assertEqual(sorted(set(tem["WAFERID"])), ["c2", "c4"])
        for f in (None, facts):
            few = ws.load_sem_collection(ALL_SEM, features="union", dies=tem, facts=f)
            self.assertEqual(sorted(set(few.df["SOURCE"].astype(str))), ["c2", "c4"])
            on = stack.df[KEYS].astype(str).merge(tem[KEYS].drop_duplicates().astype(str).assign(_t=1), on=KEYS,
                                                  how="left")["_t"].notna().to_numpy()
            if f is not None:
                pd.testing.assert_frame_equal(_plain(few.df), _plain(stack.df.loc[on].reset_index(drop=True)),
                                              check_exact=True)
        rows = ws.collection_die_rows(ALL_SEM, tem[KEYS].drop_duplicates().iloc[:3])
        self.assertEqual(set(rows["WAFERID"].astype(str)), {"c2"})
        self.assertEqual(set(rows[WAFERID_CSV]), {"1"})
        # TEM in the csv's spelling (tem_values as callers passed it before W5): the same rows, mapped by tem_for's
        # matching; a die of lot A wafer 1 with no DATASET is in 4 csv and matches nothing (no row from it)
        raw = ws.tem_values(tid)
        self.assertEqual(sorted(set(raw["WAFERID"])), ["1"])
        for f in (None, facts):
            a = ws.load_sem_collection(ALL_SEM, features="union", dies=tem, facts=f)
            b = ws.load_sem_collection(ALL_SEM, features="union", dies=raw, facts=f)
            pd.testing.assert_frame_equal(_plain(b.df), _plain(a.df), check_exact=True)
        raw_rows = ws.collection_die_rows(ALL_SEM, raw.loc[raw["DATASET"] == "c2"].drop_duplicates(KEYS).iloc[:3])
        pd.testing.assert_frame_equal(_plain(raw_rows), _plain(rows), check_exact=True)
        with self.assertRaises(WorkspaceError):          # no DATASET: 4 csv answer, so no die is taken
            ws.load_sem_collection(ALL_SEM, features="union", dies=raw.drop(columns=["DATASET"]))


class TemDatasetColumnTest(_Base):
    def test_mapping_sniff_load_grid_and_store(self):
        os.makedirs(os.path.join(self.data, "tem"))
        p = os.path.join(self.data, "tem", "named.csv")
        pd.DataFrame({"die": ["(0, 0)", "(1, 0)", "(0, 0)"], "Dataset": [" c1 ", "c1", "c2"],
                      "T1": [1.0, 2.0, 3.0], "T2": [4.0, 5.0, 6.0]}).to_csv(p, index=False)
        sn = sniff_tem_csv(p)
        self.assertEqual((sn.mapping.dataset, sn.mapping.structures), ("Dataset", ["T1", "T2"]))
        self.assertIn("csv dataset column Dataset", sn.reason)
        self.assertEqual(TemMapping.from_json(sn.mapping.to_json()), sn.mapping)
        self.assertEqual(TemMapping.from_json('{"layout": "wide", "die": "die"}').dataset, None)   # stored before
        long = load_tem_csv(p, sn.mapping)
        self.assertEqual(list(long.columns), ["LOTID", "WAFERID", "XINDEX", "YINDEX", "STRUCTURE", "ORD", "TEM",
                                              DATASET])
        self.assertEqual(long[DATASET].tolist(), ["c1"] * 4 + ["c2"] * 2)
        # the same die of two csv is two dies, never averaged
        self.assertEqual(long.loc[long["STRUCTURE"] == "T1", "TEM"].tolist(), [1.0, 2.0, 3.0])
        grid = tem_long_to_grid(long, ["T1", "T2"])
        self.assertEqual(list(grid.columns), KEYS + [DATASET, "T1", "T2"])
        back = tem_grid_to_long(grid, ["T1", "T2"])
        pd.testing.assert_frame_equal(back, long, check_exact=True)
        self.assertEqual(list(tem_long_to_grid(long.assign(DATASET=""), ["T1", "T2"]).columns), KEYS + ["T1", "T2"])
        # default_dataset: the rows whose cell is empty
        m = TemMapping(die="die", structures=["T1"], default_dataset="c9")
        self.assertEqual(set(load_tem_csv(p, m)[DATASET]), {"c9"})
        plain = TemMapping(die="die", structures=["T1"])
        self.assertNotIn(DATASET, load_tem_csv(p, plain).columns)
        ws = Workspace(os.path.join(self.dir, "ws"))
        self.ws = ws
        tid = ws.create_tem_dataset("T", long, ["T1", "T2"])
        got = ws.tem_values(tid)
        pd.testing.assert_frame_equal(got.drop(columns=[]).reset_index(drop=True), long, check_exact=True,
                                      check_dtype=False)
        info = ws.tem_datasets().set_index("id").loc[tid]
        self.assertEqual((info["n_dies"], info["n_wafers"], info["n_values"]), (3, 2, 6))
        # append: a die of c1 replaced, the same die of c2 kept
        out = ws.append_tem_values(tid, pd.DataFrame({"LOTID": [""], "WAFERID": [""], "XINDEX": [0], "YINDEX": [0],
                                                      "STRUCTURE": ["T1"], "TEM": [9.0], DATASET: ["c1"]}))
        self.assertEqual(out.attrs["warnings"], ["1 die was already in the dataset replaced: c1: / (0, 0)"])
        self.assertEqual(sorted(out.loc[(out["XINDEX"] == 0) & (out["STRUCTURE"] == "T1"), "TEM"].tolist()), [3.0, 9.0])
        ws.replace_tem_values(tid, long)
        pd.testing.assert_frame_equal(ws.tem_values(tid), got, check_exact=True)

    def test_migration_keeps_every_value(self):
        """A workspace of schema 5: tem_value without `dataset`, sem_collection without `wafer_by`."""
        self.four()
        ws = self.open()
        _, tem = synth.make_data(wafers=(("A", "1"),), radius=25.0, seed=11)
        tid = ws.create_tem_dataset("T", tem, ["T%d" % i for i in range(1, 7)])
        cid = ws.create_sem_collection("two", [self.ids["c1"], self.ids["c2"]], wafer_by="ids")
        before = ws.tem_values(tid)
        ws.close()
        self.ws = None
        con = sqlite3.connect(os.path.join(self.dir, "ws", "semlab.sqlite"), isolation_level=None)
        con.execute("BEGIN")
        con.execute("CREATE TABLE tv5 (tem_dataset_id INTEGER NOT NULL REFERENCES tem_dataset(id) ON DELETE CASCADE, "
                    "wafer_id INTEGER NOT NULL REFERENCES wafer(id), xindex INTEGER NOT NULL, yindex INTEGER NOT NULL, "
                    "structure TEXT NOT NULL, value REAL NOT NULL, "
                    "PRIMARY KEY (tem_dataset_id, wafer_id, xindex, yindex, structure))")
        con.execute("INSERT INTO tv5 SELECT tem_dataset_id, wafer_id, xindex, yindex, structure, value FROM tem_value")
        con.execute("DROP TABLE tem_value")
        con.execute("ALTER TABLE tv5 RENAME TO tem_value")
        con.execute("CREATE TABLE sc5 (id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, created_at TEXT NOT NULL, "
                    "updated_at TEXT NOT NULL)")
        con.execute("INSERT INTO sc5 SELECT id, name, created_at, updated_at FROM sem_collection")
        con.execute("PRAGMA foreign_keys=OFF")
        con.execute("DROP TABLE sem_collection")
        con.execute("ALTER TABLE sc5 RENAME TO sem_collection")
        con.execute("DROP TABLE alignment_series")
        con.execute("UPDATE meta SET value = '5' WHERE key = 'schema_version'")
        con.execute("COMMIT")
        con.close()
        ws = self.ws = Workspace(os.path.join(self.dir, "ws"))
        con = ws._conn()
        self.assertEqual(con.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()[0], "17")   # W8 pos features (D-50 C), W8 placement proof (D-51), W8 refined points (D-53), W6 (D-48), W7 (D-49), W8 (D-50), W8 placement
        self.assertEqual(con.execute("PRAGMA foreign_key_check").fetchall(), [])
        pd.testing.assert_frame_equal(ws.tem_values(tid), before, check_exact=True)
        self.assertEqual(set(ws.tem_values(tid)[DATASET]), {""})
        self.assertEqual(ws.sem_collections().set_index("id").loc[cid, "wafer_by"], "dataset")   # D-45
        self.assertIsNone(ws.alignment_series(tid, carearea="LE500"))


class TemForTest(_Base):
    def test_four_combinations_on_the_four_csv(self):
        tems = self.four()
        ws = self.open()
        d = len(tems["c1"][KEYS].drop_duplicates())
        plain = ws.create_tem_dataset("plain", tems["c1"], ["T%d" % i for i in range(1, 7)])
        named = ws.create_tem_dataset("named", pd.concat([t.assign(DATASET=n) for n, t in tems.items()]),
                                      ["T%d" % i for i in range(1, 7)])

        def counts(tid):
            t = ws.tem_for(tid)
            return len(t[KEYS].drop_duplicates()), len({u[:5] for u in t.attrs["unmatched"]}), t
        # expected before the run: (matched dies, unmatched dies)
        n, u, t = counts(plain)                                        # dataset, no DATASET: A/1 is in 4 csv
        self.assertEqual((n, u), (0, d))
        self.assertEqual(set(x[5] for x in t.attrs["unmatched"]), {"lot A wafer 1 is in 4 csv: c1, c2, c3, c4"})
        cov = ws.tem_coverage(plain).set_index("WAFERID")
        self.assertEqual(cov.loc["1", "note"], "lot A wafer 1 is in 4 csv: c1, c2, c3, c4")
        n, u, t = counts(named)                                        # dataset, DATASET: every die of each csv
        self.assertEqual((n, u), (4 * d, 0))
        self.assertEqual(sorted(set(t["WAFERID"])), list(FOUR))
        cov = ws.tem_coverage(named).set_index("WAFERID")
        self.assertEqual([int(cov.loc[w, "n_matched"]) for w in FOUR], [d] * 4)
        self.assertEqual(set(cov["note"]), {""})
        synth.by_ids(ws)
        n, u, t = counts(plain)                                        # ids, no DATASET: as before
        self.assertEqual((n, u), (d, 0))
        n, u, t = counts(named)                                        # ids: c2..c4's rows are left out
        self.assertEqual((n, u), (d, 3 * d))
        self.assertEqual({x[0] for x in t.attrs["unmatched"]}, {"c2", "c3", "c4"})
        self.assertTrue(all("no member has that name" in x[5] for x in t.attrs["unmatched"]))
        # one csv: the rows naming it, and the rows with none that match its lot and wafer
        one = ws.tem_for(named, dataset_id=self.ids["c3"])
        self.assertEqual((len(one[KEYS].drop_duplicates()), set(one["WAFERID"])), (d, {"1"}))
        self.assertEqual(len({x[:5] for x in one.attrs["unmatched"]}), 3 * d)
        self.assertEqual(len(ws.tem_for(plain, dataset_id=self.ids["c3"])[KEYS].drop_duplicates()), d)
        with self.assertRaises(WorkspaceError):
            ws.tem_for(plain, collection_id=ALL_SEM, dataset_id=self.ids["c3"])

    def test_four_combinations_on_sample_data(self):
        ws = self.open(SAMPLE)
        p = os.path.join(SAMPLE, "tem", "grid_row.csv")
        tem = load_tem_csv(p, sniff_tem_csv(p).mapping)
        d = len(tem[KEYS].drop_duplicates())
        self.assertEqual(d, 24)                                         # 12 dies of LOT01/W01 and of W02
        s = tem.attrs["structures"]
        csv = "LOT01_" + tem["WAFERID"].astype(str)                    # W6: each row's csv is LOT01_W01 or LOT01_W02
        plain = ws.create_tem_dataset("plain", tem, s)
        named = ws.create_tem_dataset("named", tem.assign(DATASET=csv), s)
        spelled = ws.create_tem_dataset("spelled", tem.assign(DATASET=csv.str.lower() + ".CSV"), s)
        nowhere = ws.create_tem_dataset("nowhere", tem.assign(DATASET="W07_LE500"), s)

        def counts(tid):
            t = ws.tem_for(tid)
            return len(t[KEYS].drop_duplicates()), len({u[:5] for u in t.attrs["unmatched"]}), t
        n, u, t = counts(plain)
        self.assertEqual((n, u), (24, 0))                              # dataset: each lot and wafer in one csv
        self.assertEqual(sorted(set(t["WAFERID"])), ["LOT01_W01", "LOT01_W02"])
        n, u, t2 = counts(named)
        self.assertEqual((n, u), (24, 0))
        pd.testing.assert_frame_equal(t2.drop(columns=[DATASET], errors="ignore"),   # the same frame as plain
                                      t.drop(columns=[DATASET], errors="ignore"), check_exact=True)
        t = t2
        pd.testing.assert_frame_equal(counts(spelled)[2], t, check_exact=True)   # case and .csv
        # the file that names its csv (tem/grid_row_by_csv.csv: Dataset, die, T1..T16; no lot or wafer column)
        q = os.path.join(SAMPLE, "tem", "grid_row_by_csv.csv")
        bycsv = load_tem_csv(q, sniff_tem_csv(q).mapping)
        n, u, tb = counts(ws.create_tem_dataset("by csv", bycsv, bycsv.attrs["structures"]))
        self.assertEqual((n, u), (48, 0))
        self.assertEqual(sorted(set(tb["WAFERID"])), ["LOT01_W01", "LOT01_W02", "LOT02_W01", "LOT02_W02"])
        n, u, t = counts(nowhere)
        self.assertEqual((n, u), (0, 24))
        cov = ws.tem_coverage(nowhere, carearea="LE500")
        self.assertIn("TEM names the csv 'W07_LE500' and no member has that name", set(cov["note"]))
        synth.by_ids(ws)
        self.assertEqual(counts(plain)[:2], (24, 0))                   # ids: the same 24 dies
        n, u, t = counts(named)
        self.assertEqual((n, u), (24, 0))
        self.assertEqual(sorted(set(t["WAFERID"])), ["W01", "W02"])
        # plain under ids equals the stored values (the spelling is the csv's already)
        pd.testing.assert_frame_equal(ws.tem_for(plain), ws.tem_values(plain).drop(columns=[DATASET]),
                                      check_exact=True)

    def test_assigned_file_and_assign_tem(self):
        """D-46: a TEM file with die and T columns only, read with default_dataset, matches that csv and no
        other; a second file appended for another csv; assign_tem moves rows."""
        tems = self.four()
        os.makedirs(os.path.join(self.data, "tem"))
        paths = {}
        for name in ("c2", "c3"):
            g = tem_long_to_grid(tems[name], ["T%d" % i for i in range(1, 7)])
            g = g.assign(die=["(%d, %d)" % (x, y) for x, y in zip(g["XINDEX"], g["YINDEX"])])
            p = os.path.join(self.data, "tem", "thk_%s.csv" % name)
            g[["die"] + ["T%d" % i for i in range(1, 7)]].to_csv(p, index=False)
            paths[name] = p
        ws = self.open()
        self.assertEqual(sorted(ws.files("tem_csv")["name"]), ["thk_c2.csv", "thk_c3.csv"])
        m = sniff_tem_csv(paths["c2"]).mapping
        self.assertEqual((m.dataset, m.lot, m.wafer), (None, None, None))
        m.default_dataset = "c2"
        tid = ws.create_tem_dataset("thk", load_tem_csv(paths["c2"], m), m.structures, mapping=m)
        t = ws.tem_for(tid)
        d = len(tems["c2"][KEYS].drop_duplicates())
        self.assertEqual((set(t["WAFERID"]), len(t[KEYS].drop_duplicates()), t.attrs["unmatched"]), ({"c2"}, d, []))
        cols = ["XINDEX", "YINDEX", "STRUCTURE", "TEM"]
        pd.testing.assert_frame_equal(t[cols].sort_values(cols[:3]).reset_index(drop=True),
                                      tems["c2"][cols].sort_values(cols[:3]).reset_index(drop=True), check_dtype=False)
        m3 = sniff_tem_csv(paths["c3"]).mapping
        m3.default_dataset = "c3"
        ws.append_tem_values(tid, load_tem_csv(paths["c3"], m3))
        t = ws.tem_for(tid)
        self.assertEqual(sorted(set(t["WAFERID"])), ["c2", "c3"])
        self.assertEqual(len(t[KEYS].drop_duplicates()), 2 * d)
        # assign_tem: c3's rows to c4, then one die of c2 to c4 (same die, same structures: replaced), then clear
        n3 = int((ws.tem_values(tid)[DATASET] == "c3").sum())
        self.assertEqual(ws.assign_tem(tid, self.ids["c4"], pd.DataFrame({DATASET: ["c3"]})), n3)
        self.assertEqual(sorted(set(ws.tem_for(tid)["WAFERID"])), ["c2", "c4"])
        die = tems["c2"][KEYS].drop_duplicates().iloc[:1]
        x0, y0 = int(die["XINDEX"].iloc[0]), int(die["YINDEX"].iloc[0])
        v = ws.tem_values(tid)
        n_die_c2 = int(((v[DATASET] == "c2") & (v["XINDEX"] == x0) & (v["YINDEX"] == y0)).sum())
        n_die_c4 = int(((v[DATASET] == "c4") & (v["XINDEX"] == x0) & (v["YINDEX"] == y0)).sum())
        self.assertEqual(n_die_c2, 6)
        self.assertEqual(ws.assign_tem(tid, self.ids["c4"], die.assign(LOTID="", WAFERID="")), 6)
        v = ws.tem_values(tid)
        # the c4 values of the same die and structure were replaced by c2's
        self.assertEqual(int((v[DATASET] == "c4").sum()), n3 + 6 - n_die_c4)
        self.assertEqual(ws.assign_tem(tid, None), len(v))
        self.assertEqual(set(ws.tem_values(tid)[DATASET]), {""})
        self.assertEqual(ws.assign_tem(tid, None), 0)
        with self.assertRaises(WorkspaceError):
            ws.assign_tem(tid, 999)


class SpellingByDatasetTest(_Base):
    def test_wafer_numbers_by_dataset(self):
        """D-29 by csv dataset: the one csv whose wafer reads as the same number is taken, with its name."""
        for name, waf, seed in (("A", "3.0", 1), ("B", "7", 2), ("C", "07", 3)):
            sem, _ = synth.make_data(wafers=(("L", waf),), seed=seed)
            synth.write_csv(sem, os.path.join(self.data, "sem", name + ".csv"))
        ws = self.open()
        _, tem = synth.make_data(wafers=(("L", "03"),), seed=1)
        _, tem7 = synth.make_data(wafers=(("L", "007"),), seed=2)
        tid = ws.create_tem_dataset("TEM", pd.concat([tem, tem7]), ["T%d" % i for i in range(1, 7)])
        t = ws.tem_for(tid)
        self.assertEqual(set(zip(t["LOTID"], t["WAFERID"])), {("L", "A")})
        cov = ws.tem_coverage(tid).set_index("WAFERID")
        self.assertEqual(cov.loc["A", "note"], "TEM wafer 'L/03' taken as wafer 'L/3' of the csv A")
        self.assertEqual(cov.loc["007", "note"], "lot L wafer 007 is in 2 csv: B, C")
        self.assertEqual(len({u[:5] for u in t.attrs["unmatched"]}), len(tem7[KEYS].drop_duplicates()))


class OneFlowTest(_Base):
    """After tem_for there is one flow: per_wafer's TEM with lot and wafer, and the same values with only an assigned
    csv per file, give the same frame, candidates, scores and tables."""

    def test_per_wafer(self):
        root, truth = synth.fixture_tree("per_wafer")              # shared, read only
        ws = self.ws = Workspace(synth.workspace_copy("per_wafer", os.path.join(self.dir, "ws")))   # this test writes: its own copy
        by_ids, assigned = [], []
        for key in truth["wafer_order"]:
            e = truth["wafers"][key]
            if not e["tem_file"]:
                continue
            path = os.path.join(root, e["tem_file"])
            m = sniff_tem_csv(path).mapping
            m.default_lot, m.default_wafer = key.split("|")
            by_ids.append(load_tem_csv(path, m))
            m2 = sniff_tem_csv(path).mapping
            m2.default_dataset = os.path.splitext(os.path.basename(e["sem"]))[0]
            assigned.append(load_tem_csv(path, m2))
        s = by_ids[0].attrs["structures"]
        t_ids = ws.create_tem_dataset("ids", pd.concat(by_ids, ignore_index=True), s)
        t_as = ws.create_tem_dataset("assigned", pd.concat(assigned, ignore_index=True), s)
        a, b = ws.tem_for(t_ids), ws.tem_for(t_as)
        self.assertEqual((a.attrs["unmatched"], b.attrs["unmatched"]), ([], []))
        self.assertEqual(len(a[KEYS].drop_duplicates()), sum(e["n_tem_dies"] for e in truth["wafers"].values()
                                                             if e["tem_file"]))
        pd.testing.assert_frame_equal(a, b, check_exact=True)
        ca = "1000"       # half the rows of 500 (the suite's 240 s budget); 500 is in the run's before/after compare
        t = ws.load_sem_collection(ALL_SEM, carearea=ca)
        local = add_local_coords(t.df)[0]
        pts, grid = _search_input(local)
        ra, rb = search_alignment(pts, a, grid, MAIN), search_alignment(pts, b, grid, MAIN)
        self.assertEqual(_summary(ra), _summary(rb))
        self.assertGreater(len(ra.candidates), 0)
        feats = list(t.features)
        groups = location_groups(local, feats)
        aligns = {g.key: (ra.best.spec if MAIN in g.features else AlignmentSpec(kind="die")) for g in groups}
        pd.testing.assert_frame_equal(build_model_table(t.df, feats, a, aligns).df,
                                      build_model_table(t.df, feats, b, aligns).df, check_exact=True)
        pd.testing.assert_frame_equal(build_die_table(t.df, feats, a, alignments=aligns).df,
                                      build_die_table(t.df, feats, b, alignments=aligns).df, check_exact=True)
        sa = suggest_main_feature(local, feats, a, top=None)
        sb = suggest_main_feature(local, feats, b, top=None)
        pd.testing.assert_frame_equal(sa.drop(columns=["spec"]), sb.drop(columns=["spec"]), check_exact=True)
        cov_a = ws.tem_coverage(t_ids, carearea=ca)
        cov_b = ws.tem_coverage(t_as, carearea=ca)
        pd.testing.assert_frame_equal(cov_a, cov_b)
        print("\n[one flow] per_wafer: %d TEM dies by lot and wafer = by assigned csv; %d candidates, best %s R2 %.3f"
              % (len(a[KEYS].drop_duplicates()), len(ra.candidates), ra.best.spec.label(), ra.best.r2), end="")
        # per_wafer by csv dataset and by lot + wafer ids: the same rows in the same groups; STR and DIE tables
        # equal once the wafer names are mapped
        out = {}
        for by in ("dataset", "ids"):
            if by == "dataset":         # the load, frame and spec above (read once: the suite's 240 s budget)
                tem, spec = a, ra.best.spec
            else:
                ws.set_sem_collection(ALL_SEM, wafer_by=by)
                t = ws.load_sem_collection(ALL_SEM, carearea=ca)
                tem = ws.tem_for(t_ids)
                local = add_local_coords(t.df)[0]
                feats = list(t.features)
                groups = location_groups(local, feats)
                pts, grid = _search_input(local)
                spec = search_alignment(pts, tem, grid, MAIN).best.spec
            aligns = {g.key: (spec if MAIN in g.features else AlignmentSpec(kind="die")) for g in groups}
            out[by] = (t, [(g.key, g.features, g.n_rows, g.kind, g.layout) for g in groups], spec.to_json(),
                       build_model_table(t.df, feats, tem, aligns).df,
                       build_die_table(t.df, feats, tem, alignments=aligns).df)
        td, ti = out["dataset"][0], out["ids"][0]
        back = dict(zip(zip(td.df["LOTID"].astype(str), td.df["WAFERID"].astype(str)), td.df[WAFERID_CSV]))
        self.assertEqual(len(back), 8)
        pd.testing.assert_frame_equal(_plain(td.df).drop(columns=["WAFERID", WAFERID_CSV]),
                                      _plain(ti.df).drop(columns=["WAFERID"]), check_exact=True)
        self.assertEqual(out["dataset"][1], out["ids"][1])
        self.assertEqual(out["dataset"][2], out["ids"][2])
        n = 0
        for k in (3, 4):
            a, b = out["dataset"][k].copy(), out["ids"][k]
            a["WAFERID"] = [back[(l, w)] for l, w in zip(a["LOTID"].astype(str), a["WAFERID"].astype(str))]
            keys = [c for c in KEYS if c in a.columns]
            a = a.sort_values(keys + ([c for c in ("SITE", "ORD") if c in a.columns]), kind="mergesort")
            b = b.sort_values(keys + ([c for c in ("SITE", "ORD") if c in b.columns]), kind="mergesort")
            pd.testing.assert_frame_equal(_plain(a).reset_index(drop=True), _plain(b).reset_index(drop=True),
                                          check_exact=True)
            n += a.size
        print("\n[wafer_by tables] per_wafer %s: STR and DIE equal by dataset and by ids (%d cells)" % (ca, n),
              end="")


class RowsOnlyTest(unittest.TestCase):
    """D-43: only=('row', None) / ('col', None)."""

    @classmethod
    def setUpClass(cls):
        real = synth.Real("grid", seed=7, careareas=("LE500",))
        cls.tem, cls.spec = real.case("grid_row")
        cls.df = add_local_coords(real.sem)[0]
        cls.pts, cls.grid = _search_input(cls.df)

    def test_rows_only_finds_auto_and_columns_only_no_row(self):
        from tests._timing import check_budget, quiet_baseline
        search_alignment(self.pts, self.tem.iloc[:50], self.grid)  # warm numpy paths once
        base = [quiet_baseline()]
        t0 = time.perf_counter()
        auto = search_alignment(self.pts, self.tem, self.grid, MAIN)
        t_auto = time.perf_counter() - t0
        t0 = time.perf_counter()
        rows = search_alignment(self.pts, self.tem, self.grid, MAIN, only=("row", None))
        t_rows = time.perf_counter() - t0
        base.append(quiet_baseline())
        cols = search_alignment(self.pts, self.tem, self.grid, MAIN, only=("col", None))
        self.assertEqual(auto.best.spec.axis, "row")
        self.assertEqual(rows.best.spec.to_json(), auto.best.spec.to_json())
        self.assertEqual(rows.best.r2, auto.best.r2)
        self.assertEqual(rows.best.n_pairs, auto.best.n_pairs)
        self.assertEqual({c.spec.axis for c in rows.candidates}, {"row"})
        self.assertNotIn("row", {c.spec.axis for c in cols.candidates})
        self.assertEqual(_summary(rows), [s for s, c in zip(_summary(auto), auto.candidates) if c.spec.axis == "row"])
        print("\n[rows only] grid_row: Auto %s R2 %.4f (%d candidates, %.3f s); Rows only the same (%d, %.3f s); "
              "Columns only best %s R2 %.4f" % (auto.best.spec.label(), auto.best.r2, len(auto.candidates), t_auto,
                                                len(rows.candidates), t_rows,
                                                cols.best.spec.label() if cols.best else "-",
                                                cols.best.r2 if cols.best else float("nan")), end="")
        check_budget(self, t_rows, 0.5, "[rows only] search, Rows only", base)   # contracts 1.5 Scale: 0.5 s

    def test_an_axis_without_series_and_bad_input(self):
        full = position_grid(feature_points(self.df, MAIN))[0]
        p1, g1 = position_grid(full.loc[full["COL"] == 3].drop(columns=["ROW", "COL"]))
        self.assertEqual(g1.n_cols, 1)                                  # one column: no row has 3 positions
        p = p1[KEYS + ["ROW", "COL"]].copy()
        p["value"] = p1["value"].to_numpy()
        r = search_alignment(p, self.tem, g1, MAIN, only=("row", None))
        self.assertEqual((r.candidates, r.best), ([], None))
        self.assertTrue(any(m.startswith("Rows only: no row") for m in r.messages), r.messages)
        self.assertTrue(len(search_alignment(p, self.tem, g1, MAIN, only=("col", None)).candidates) > 0)
        for bad in (("diag", None), ("row",), "row", ("row", "x")):
            with self.assertRaises(AlignmentError):
                search_alignment(self.pts, self.tem, self.grid, MAIN, only=bad)
        with self.assertRaises(AlignmentError):
            search_alignment(self.pts, self.tem, self.grid, MAIN, only=("row", 999))

    def test_suggest_passes_it(self):
        feats = ["GLR_FSW_L0", "GLR_BSW_L0"]
        auto = suggest_main_feature(self.df, feats, self.tem, top=None)
        cols = suggest_main_feature(self.df, feats, self.tem, top=None, only=("col", None))
        for s in cols["spec"]:
            if s is not None and s.kind == "series":
                self.assertEqual(s.axis, "col")
        rows = suggest_main_feature(self.df, feats, self.tem, top=None, only=("row", None))
        a = auto.set_index("feature")
        r = rows.set_index("feature")
        for f in feats:
            if a.loc[f, "spec"] is not None and a.loc[f, "spec"].axis == "row":
                self.assertEqual(r.loc[f, "r2"], a.loc[f, "r2"])
        fixed = suggest_main_feature(self.df, feats, self.tem, top=None, only=("row", 10 ** 6))
        self.assertTrue(fixed["r2"].isna().all())


class SeriesChoiceStoreTest(_Base):
    def test_stored_per_tem_dataset_and_care_area(self):
        self.four()
        ws = self.open()
        _, tem = synth.make_data(wafers=(("A", "1"),), seed=11)
        tid = ws.create_tem_dataset("T", tem, ["T%d" % i for i in range(1, 7)])
        self.assertIsNone(ws.alignment_series(tid))
        ws.set_alignment_series(tid, None, ("row", None))
        self.assertEqual(ws.alignment_series(tid), ("row", None))
        self.assertEqual(ws.alignment_series(tid, carearea="LE500"), ("row", None))
        ws.set_alignment_series(tid, "LE500", ("col", 3))
        self.assertEqual(ws.alignment_series(tid), ("col", 3))
        self.assertIsNone(ws.alignment_series(tid, carearea="LE1000"))
        with self.assertRaises(AlignmentError):
            ws.set_alignment_series(tid, None, ("diag", None))
        ws.set_alignment_series(tid, None, None)
        self.assertIsNone(ws.alignment_series(tid))
        ws.set_alignment_series(tid, None, ("col", None))
        ws.delete_tem_dataset(tid)
        self.assertEqual(ws._query("SELECT COUNT(*) FROM alignment_series")[0][0], 0)


if __name__ == "__main__":
    unittest.main()
