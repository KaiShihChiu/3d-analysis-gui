"""W5-data-meta-filter (D-44; contracts 1.6 "Rows kept by metadata"): `filter_rows`, `where=` on the loads,
`Workspace.meta_values` from each member's meta file, `Workspace.sem_roles` (E-337).

qa's `by_dataset` preset (tools.synth, shared tree): 6 csv, RECIPE `A` on 5 of the 16 dies and `B` on the others
in every csv, TOOL one value per csv. Expected counts, written before the first run (truth.json): a csv holds
10,592 rows in care area 500 (662 a die) and 5,792 in 1000; RECIPE A 3,310 / B 7,282 a csv at 500 (19,860 /
43,692 over the 6), 1,810 / 3,982 at 1000 (10,860 / 23,892). Under wafer_by 'ids' the 6 csv are one wafer held 6
times on the same dies, so only the first csv's rows stay (A 3,310, B 7,282 at 500; TOOL ETCH-03 alone)."""
import os
import shutil
import tempfile
import time
import unittest
from unittest import mock

import numpy as np
import pandas as pd

from semlab.data import (ALL_SEM, ConditionError, DataError, Workspace, WorkspaceError, build_die_table, build_model_table,
                         filter_rows, load_tem_csv, sniff_csv, sniff_tem_csv)
from semlab.data import store as S
from semlab.data.features import LOCAL_FRAME
from tests.data import synth
from tests.data.test_few_dies import aligns_for

load_tests = synth.prefetching("by_dataset")       # the trees below are written by child processes at once

NAMES = ["W%02d_LE" % i for i in range(1, 7)]
TOOLS = ["ETCH-%02d" % (3 + 2 * i) for i in range(6)]
KEYS = ["LOTID", "WAFERID", "XINDEX", "YINDEX"]
A_ROWS = {"500": 3310, "1000": 1810}
B_ROWS = {"500": 7282, "1000": 3982}


def _plain(df):
    out = df.copy()
    for c in ("SOURCE", "LOTID", "WAFERID", "CAREAREA"):
        if c in out.columns:
            out[c] = out[c].astype(str)
    out.attrs.clear()
    return out.reset_index(drop=True)


def _counts(got):
    return dict(zip(got["value"], got["n_rows"].astype(int)))


class FilterRowsTest(unittest.TestCase):
    def test_cells_and_values_compare_as_text(self):
        df = pd.DataFrame({"LOT": ["3.0", "3", " 3 ", "4", None, "03"], "R": ["A", "B", "A", "A", "A", "A"],
                           "N": [3.0, 3.0, np.nan, 4.0, 3.0, 3.0], "X": range(6)})
        df.attrs[LOCAL_FRAME] = (1.0, 2.0, None, None)
        got = filter_rows(df, {"LOT": [3], "R": "A"})          # one value alone is a value; 3.0 is 3
        self.assertEqual(list(got["X"]), [0, 2])                 # '03' keeps its zero, as a wafer cell does
        self.assertEqual(list(got.index), [0, 2])                # the index is kept, as a pandas filter keeps it
        self.assertEqual(got.attrs[LOCAL_FRAME], (1.0, 2.0, None, None))
        self.assertEqual(list(filter_rows(df, {"N": ["3"]})["X"]), [0, 1, 4, 5])
        self.assertEqual(list(filter_rows(df, {"LOT": [""]})["X"]), [4])   # a missing cell is ''
        self.assertEqual(list(filter_rows(df, {"N": [""]})["X"]), [2])
        self.assertEqual(len(filter_rows(df, {"R": []})), 0)
        self.assertIs(filter_rows(df, {}), df)
        self.assertIs(filter_rows(df, None), df)
        cat = df.astype({"R": "category"})
        self.assertEqual(list(filter_rows(cat, {"R": ["B"]})["X"]), [1])
        with self.assertRaises(DataError) as e:
            filter_rows(df, {"RECIPE": ["A"], "R": ["A"]})
        self.assertIn("RECIPE", str(e.exception))
        with self.assertRaises(DataError):
            filter_rows(df, ["R"])


class _Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="semlab_meta_filter_")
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
        tid = self.ws.create_tem_dataset("with_dataset", load_tem_csv(p, m), m.structures)
        return self.ws.tem_for(tid)


class MetaValuesTest(_Base):
    def test_counts_are_the_truth_and_no_table_is_read(self):
        ws, truth = self.ws, self.truth
        self.assertEqual({r: truth["n_rows_by_recipe_carearea"][r]["500"] for r in "AB"}, {"A": 19860, "B": 43692})
        ws.load_sem_collection(ALL_SEM, features="union")             # every collection load writes the meta files
        folder = os.path.join(ws.tables_dir, S.FACTS_FOLDER)
        self.assertEqual(len([n for n in os.listdir(folder) if n.endswith(".meta.pkl")]), 6)
        with mock.patch.object(S, "load_sem_cached", wraps=S.load_sem_cached) as reads:
            for ca in ("500", "1000"):
                got = ws.meta_values("RECIPE", carearea=ca)
                self.assertEqual(list(got.columns), ["value", "n_rows", "n_csv"])   # n_csv: W6 (D-48)
                self.assertEqual(list(got["value"]), ["B", "A"])                  # most rows first
                self.assertEqual(_counts(got), {r: truth["n_rows_by_recipe_carearea"][r][ca] for r in "AB"})
                self.assertEqual((got.attrs["more"], got.attrs["note"]), (0, ""))
            self.assertEqual(_counts(ws.meta_values("RECIPE")), {"A": 30720, "B": 67584})   # every care area
            tools = {e["tool"]: e["n_rows_by_carearea"]["500"] for e in truth["sem_files"].values()}
            self.assertEqual(_counts(ws.meta_values("TOOL", carearea="500")), tools)
            self.assertEqual(sorted(tools), TOOLS)
            for name in NAMES:
                one = ws.meta_values("RECIPE", dataset_id=self.ids[name], carearea="500")
                self.assertEqual(_counts(one), {"A": A_ROWS["500"], "B": B_ROWS["500"]})
            self.assertEqual(_counts(ws.meta_values("WAFERID_CSV", carearea="500")), {"W01": 63552})
            said = ws.meta_values("RECIPE", carearea="500", limit=1)        # more values than the limit: said
            self.assertEqual((len(said), said.attrs["more"]), (0, 2))
            self.assertIn("more than 1 different values", said.attrs["note"])
            with self.assertRaises(DataError) as e:
                ws.meta_values("GLR_FSW_L0")
            self.assertIn("RECIPE, NOTE, TOOL, WAFERID_CSV", str(e.exception))
            with self.assertRaises(WorkspaceError):
                ws.meta_values("RECIPE", collection_id=ALL_SEM, dataset_id=self.ids["W01_LE"])
            self.assertEqual(reads.call_count, 0)                         # no member table was read
            ws.load_sem(self.ids["W01_LE"])
            self.assertEqual(reads.call_count, 1)                         # (the trap does see a read)

    def test_counts_equal_the_loads_under_both_wafer_rules(self):
        ws = self.ws
        cid = ws.create_sem_collection("two", [self.ids["W02_LE"], self.ids["W05_LE"]])
        for rule in ("dataset", "ids"):
            if rule == "ids":
                synth.by_ids(ws, cid)
            for coll in (ALL_SEM, cid):
                for ca in ("500", "1000"):
                    df = ws.load_sem_collection(coll, carearea=ca).df
                    for col in ("RECIPE", "TOOL", "NOTE") + (("WAFERID_CSV",) if rule == "dataset" else ()):
                        got = ws.meta_values(col, collection_id=coll, carearea=ca)
                        ref = df[col].astype(object).where(df[col].notna(), "").astype(str).value_counts()
                        self.assertEqual(_counts(got), {k: int(v) for k, v in ref.items()}, (rule, coll, ca, col))
        # under 'ids' the 6 csv are one wafer held 6 times: only the first csv's rows stay
        self.assertEqual(_counts(ws.meta_values("RECIPE", carearea="500")), {"A": 3310, "B": 7282})
        self.assertEqual(_counts(ws.meta_values("TOOL", carearea="500")), {"ETCH-03": 10592})

    def test_a_missing_or_old_meta_file_is_written_again(self):
        ws = self.ws
        did = self.ids["W03_LE"]
        first = _counts(ws.meta_values("RECIPE", dataset_id=did, carearea="1000"))   # cold: read once, written
        self.assertEqual(first, {"A": A_ROWS["1000"], "B": B_ROWS["1000"]})
        folder = os.path.join(ws.tables_dir, S.FACTS_FOLDER)
        names = [n for n in os.listdir(folder) if n.endswith(".meta.pkl")]
        self.assertEqual(len(names), 1)
        import pickle
        with open(os.path.join(folder, names[0]), "rb") as fh:
            obj = pickle.load(fh)
        self.assertEqual(obj.version, S.META_VERSION)
        obj.version = "0"                                                   # a file of an older format
        with open(os.path.join(folder, names[0]), "wb") as fh:
            pickle.dump(obj, fh)
        self.assertEqual(_counts(ws.meta_values("RECIPE", dataset_id=did, carearea="1000")), first)
        with open(os.path.join(folder, names[0]), "rb") as fh:
            self.assertEqual(pickle.load(fh).version, S.META_VERSION)


class WhereLoadTest(_Base):
    def test_where_keeps_the_rows_and_the_tables_are_those_of_the_rows_filtered_by_hand(self):
        ws = self.ws
        tem = self.tem()
        ca = "500"
        whole = ws.load_sem_collection(ALL_SEM, features="union", carearea=ca)
        got = ws.load_sem_collection(ALL_SEM, features="union", carearea=ca, where={"RECIPE": ["A"]})
        self.assertEqual(len(got.df), 6 * A_ROWS[ca])
        self.assertEqual(set(got.df["RECIPE"]), {"A"})
        hand = filter_rows(whole.df, {"RECIPE": ["A"]})
        pd.testing.assert_frame_equal(got.df, hand.reset_index(drop=True), check_exact=True)
        self.assertEqual((got.features, got.sources, got.warnings), (whole.features, whole.sources, whole.warnings))
        # the dies with TEM: both RECIPE values in every csv (truth), so the condition keeps some TEM dies
        die_recipe = _plain(whole.df[KEYS + ["RECIPE"]]).drop_duplicates(KEYS)
        on_tem = die_recipe.merge(tem[KEYS].drop_duplicates().astype({"LOTID": str, "WAFERID": str}), on=KEYS)
        self.assertEqual(sorted(set(on_tem["RECIPE"])), ["A", "B"])
        self.assertEqual(sorted(set(on_tem["WAFERID"].astype(str))), NAMES)
        feats = list(whole.features)
        aligns = aligns_for(whole.df, feats)                             # anchored, as the product stores them
        n = 0
        for frame_a, frame_b in ((got.df, hand),):
            ma = build_model_table(frame_a, feats, tem, aligns)
            mb = build_model_table(frame_b, feats, tem, aligns)
            pd.testing.assert_frame_equal(ma.df, mb.df, check_exact=True)
            self.assertEqual(ma.report, mb.report)
            self.assertGreater(int(ma.df[feats].notna().any(axis=1).sum()), 0)
            n += ma.df.size
            for die_features in ("all", "aligned"):
                da = build_die_table(frame_a, feats, tem, die_features=die_features, alignments=aligns)
                db = build_die_table(frame_b, feats, tem, die_features=die_features, alignments=aligns)
                pd.testing.assert_frame_equal(da.df, db.df, check_exact=True)
                self.assertEqual(da.report, db.report)
                n += da.df.size
        # the STR rows with values are those of RECIPE A's dies
        valued = ma.df.loc[ma.df[feats].notna().any(axis=1).to_numpy()]
        self.assertEqual(len(valued[KEYS].drop_duplicates()), int((on_tem["RECIPE"] == "A").sum()))
        print("\n[where] RECIPE A at %s: %d of %d rows; STR %d rows, DIE equal to the rows filtered by hand "
              "(%d cells)" % (ca, len(got.df), len(whole.df), len(ma.df), n), end="")

    def test_a_few_row_load_stays_a_few_row_load(self):
        ws = self.ws
        tem = self.tem()
        ca, where = "500", {"RECIPE": ["A"]}
        facts = ws.collection_facts(ALL_SEM, carearea=ca, features="union")
        few = ws.load_sem_collection(ALL_SEM, features="union", carearea=ca, dies=tem, facts=facts)
        # D-48 (W6-data-where-tidy): the facts that go with a condition are those of the condition; every row's
        # facts with one (the D-44 path) are refused
        facts_w = ws.collection_facts(ALL_SEM, carearea=ca, features="union", where=where)
        with self.assertRaises(ConditionError):
            ws.load_sem_collection(ALL_SEM, features="union", carearea=ca, dies=tem, facts=facts, where=where)
        fw = ws.load_sem_collection(ALL_SEM, features="union", carearea=ca, dies=tem, facts=facts_w, where=where)
        self.assertLess(len(fw.df), len(few.df))
        pd.testing.assert_frame_equal(_plain(fw.df), _plain(filter_rows(few.df, where)), check_exact=True)
        self.assertEqual(fw.df.attrs[LOCAL_FRAME], (float(facts_w.pitch.pitch_x), float(facts_w.pitch.pitch_y),
                                                    facts_w.shift[0], facts_w.shift[1]))   # the kept rows' frame
        feats = list(few.features)
        whole = ws.load_sem_collection(ALL_SEM, features="union", carearea=ca)
        aligns = aligns_for(whole.df, feats)
        hand = filter_rows(few.df, where)          # the same rows, read on every row's facts then kept by hand
        pd.testing.assert_frame_equal(build_model_table(fw.df, feats, tem, aligns, facts=facts_w, where=where).df,
                                      build_model_table(hand, feats, tem, aligns, facts=facts_w, where=where).df,
                                      check_exact=True)
        for die_features in ("all", "aligned"):
            pd.testing.assert_frame_equal(
                build_die_table(fw.df, feats, tem, die_features=die_features, alignments=aligns, facts=facts_w,
                                where=where).df,
                build_die_table(hand, feats, tem, die_features=die_features, alignments=aligns, facts=facts_w,
                                where=where).df,
                check_exact=True)
        # without facts (the guarded load): no more rows than without the condition, and the tables of the load
        # with the condition alone
        guarded = ws.load_sem_collection(ALL_SEM, features="union", carearea=ca, dies=tem, where=where)
        plain = ws.load_sem_collection(ALL_SEM, features="union", carearea=ca, dies=tem)
        self.assertLessEqual(len(guarded.df), len(plain.df))
        self.assertEqual(len(guarded.df), len(fw.df))
        wl = ws.load_sem_collection(ALL_SEM, features="union", carearea=ca, where=where)
        pd.testing.assert_frame_equal(build_model_table(guarded.df, feats, tem, aligns).df,
                                      build_model_table(wl.df, feats, tem, aligns).df, check_exact=True)
        # one csv alone and one member of a plan
        did = self.ids["W04_LE"]
        one = ws.load_sem_dataset(did, features="union", carearea=ca, where={"RECIPE": "B", "TOOL": "ETCH-09"})
        self.assertEqual(len(one.df), B_ROWS[ca])
        with self.assertRaises(WorkspaceError):
            ws.load_sem_dataset(did, carearea=ca, where={"TOOL": ["ETCH-03"]})       # no row meets it
        plan = ws.collection_plan(ALL_SEM, carearea=ca)
        with self.assertRaises(ConditionError):
            ws.load_sem_member(plan, did, where=where)            # a plan of every row takes no condition (D-48)
        m = ws.load_sem_member(ws.collection_plan(ALL_SEM, carearea=ca, where=where), did, where=where)
        mw = ws.load_sem_member(plan, did)
        pd.testing.assert_frame_equal(_plain(m.df), _plain(filter_rows(mw.df, where)), check_exact=True)
        tool = {"TOOL": ["ETCH-05"]}                               # W04_LE's tool is ETCH-09: no row of it kept
        self.assertIsNone(ws.load_sem_member(ws.collection_plan(ALL_SEM, carearea=ca, where=tool), did, where=tool))
        with self.assertRaises(DataError):
            ws.collection_plan(ALL_SEM, carearea=ca, where={"NOPE": ["x"]})
        with self.assertRaises(DataError):
            ws.load_sem_collection(ALL_SEM, carearea=ca, where={"NOPE": ["x"]})
        print("\n[where few] %d of %d rows with facts, %d of %d guarded" % (len(fw.df), len(few.df), len(guarded.df),
                                                                         len(plain.df)), end="")


class SemRolesTest(_Base):
    def test_header_and_stored_roles_with_no_row_read(self):
        ws = self.ws
        dids = [self.ids[n] for n in NAMES]
        with mock.patch.object(S, "load_sem_cached", wraps=S.load_sem_cached) as reads:
            t0 = time.perf_counter()
            got = ws.sem_roles(dids)
            took = time.perf_counter() - t0
            self.assertEqual(reads.call_count, 0)
        self.assertEqual(sorted(got), sorted(dids))
        for did in dids:
            cols, roles = got[did]
            path = ws.sem_datasets().set_index("id").loc[did, "path"]
            self.assertEqual(cols, sniff_csv(path, n_rows=20, names=ws.name_map()).columns)
            # before any load the stored roles are the scan's (20 rows: NOTE, empty in its first 50 rows, is a
            # feature); the load decides over the whole file (D-33: metadata) and stores what it decided
            self.assertIn("NOTE", roles.features)
            loaded = ws.load_sem(did).roles
            self.assertIn("NOTE", loaded.meta)
            self.assertEqual(ws.sem_roles([did])[did], (cols, loaded))
        self.assertIn("RECIPE", got[dids[0]][1].meta)
        with self.assertRaises(WorkspaceError):
            ws.sem_roles([max(dids) + 100])
        print("\n[sem_roles] 6 csv in %.4f s" % took, end="")
