"""tem_coverage from the members' keys files (W3-data-status-time, inbox E-286): one row per (die, care area) of
each member, kept beside its table cache, gives the same coverage as the whole tables, and a warm call reads no
member's table."""
import glob
import os
import shutil
import tempfile
import time
import unittest

import pandas as pd

from semlab.data import ALL_SEM, Workspace
from semlab.data import store
from tests.data import synth


def _two_areas(sem):
    out = sem.copy()
    le = out["CAREAREA"] == "LE1000"
    out.loc[le, "WAFERXREL"] = out.loc[le, "WAFERXREL"] + 0.31
    # a die measured in LE1000 only
    return out.loc[~((out["XINDEX"] == 0) & (out["YINDEX"] == 0) & (out["CAREAREA"] == "LE500"))]


class CoverageKeysTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="semlab_covkeys_")
        self.data = os.path.join(self.dir, "data", "sem")
        self.ws = None
        a, tem = synth.make_data(wafers=(("LOT01", "W01"),), seed=1, careareas=("LE500", "LE1000"))
        synth.write_csv(_two_areas(a), os.path.join(self.data, "A.csv"))
        # B holds LOT01/W01 too with dies in common (the wafer rule leaves its rows out) and LOT01/W02
        b, tem_b = synth.make_data(wafers=(("LOT01", "W01"), ("LOT01", "W02")), seed=2, careareas=("LE500",))
        synth.write_csv(b, os.path.join(self.data, "B.csv"))
        # C has no lot or wafer: its rows take the dataset name as WAFERID
        c, _ = synth.make_data(wafers=(("LOT09", "W09"),), seed=3, careareas=("LE500", "LE1000"))
        synth.write_csv(c.assign(LOTID="", WAFERID=""), os.path.join(self.data, "C.csv"))
        self.tem = pd.concat([tem, tem_b.loc[tem_b["WAFERID"] == "W02"]], ignore_index=True)

    def tearDown(self):
        if self.ws is not None:
            self.ws.close()
        shutil.rmtree(self.dir, ignore_errors=True)

    def open(self):
        self.ws = Workspace(os.path.join(self.dir, "ws"))
        self.ws.scan_source(self.ws.add_source(os.path.dirname(self.data)))
        synth.by_ids(self.ws)    # the fixture holds the rules of lot + wafer ids (a wafer held twice); W5
        structs = sorted(self.tem["STRUCTURE"].astype(str).unique())
        self.tid = self.ws.create_tem_dataset("TEM", self.tem, structs)
        self.ids = dict(zip(self.ws.sem_datasets()["name"], self.ws.sem_datasets()["id"].astype(int)))
        return self.ws

    def keys_files(self):
        return glob.glob(os.path.join(self.ws.tables_dir, store.FACTS_FOLDER, "*.keys.pkl"))

    def calls(self):
        out = {}
        for ca in ("LE500", "LE1000"):
            out[("all", ca)] = self.ws.tem_coverage(self.tid, carearea=ca)
            for name, did in sorted(self.ids.items()):
                out[(name, ca)] = self.ws.tem_coverage(self.tid, dataset_id=did, carearea=ca)
        return out

    def whole_tables(self):
        """The coverage as before the keys files: every member's whole table through the same rules."""
        ws = self.ws
        keep = ws._member_keys
        ws._member_keys = lambda did, cancel=None: ws._load_sem_keyed(did, cancel=cancel)
        try:
            return self.calls()
        finally:
            ws._member_keys = keep

    def assert_same(self, got, want):
        self.assertEqual(sorted(got), sorted(want))
        for k in want:
            pd.testing.assert_frame_equal(got[k], want[k], obj=str(k))
            self.assertEqual(got[k].attrs, want[k].attrs, k)

    def test_same_coverage_and_no_table_read_warm(self):
        ws = self.open()
        want = self.whole_tables()
        # the fixture holds what the rules decide: a die measured in LE1000 only, the wafer rule, a nameless csv
        w01 = want[("all", "LE500")].set_index("WAFERID").loc["W01"]
        self.assertEqual(w01["note"], "die (0, 0) was not measured in LE500")
        self.assertIn("C", set(want[("all", "LE500")]["WAFERID"]))
        self.assertEqual(self.keys_files(), [])
        cold = self.calls()
        self.assertEqual(len(self.keys_files()), 3)
        self.assert_same(cold, want)

        def no_table(*a, **k):
            raise AssertionError("a warm tem_coverage read a member's table")
        ws._load_sem_keyed = no_table
        warm = self.calls()
        del ws._load_sem_keyed
        self.assert_same(warm, want)
        # what a keys file holds: one row per (die, care area), the key columns and SRCROW only
        t = ws._member_keys(self.ids["A"])[0]
        whole = ws.load_sem(self.ids["A"]).df
        self.assertEqual(list(t.df.columns), store.KEY_COLUMNS + [store.SRCROW])
        self.assertEqual(len(t.df), len(whole.drop_duplicates(["LOTID", "WAFERID", "XINDEX", "YINDEX", "CAREAREA"])))
        self.assertLess(len(t.df), len(whole))
        self.assertEqual(t.sources, [(self.ids["A"], "A")])

    def test_a_dies_load_writes_the_keys_files(self):
        ws = self.open()
        ws.load_sem_collection(ALL_SEM, carearea="LE500", dies=ws.tem_values(self.tid))
        self.assertEqual(len(self.keys_files()), 3)
        want = self.whole_tables()
        self.assert_same(self.calls(), want)

    def test_a_changed_csv_is_read_again(self):
        ws = self.open()
        before = ws.tem_coverage(self.tid, carearea="LE500")
        n = int(before.set_index("WAFERID").loc["W02", "n_matched"])
        self.assertEqual(n, before.set_index("WAFERID").loc["W02", "n_tem_dies"])
        self.assertGreater(n, 1)
        # B loses LOT01/W02 die by die: its keys file is named by the table's key (size, mtime), so it is rebuilt
        b = synth.make_data(wafers=(("LOT01", "W01"), ("LOT01", "W02")), seed=2, careareas=("LE500",))[0]
        first = b.loc[b["WAFERID"] == "W02", ["XINDEX", "YINDEX"]].drop_duplicates().iloc[0]
        b = b.loc[~((b["WAFERID"] == "W02") & (b["XINDEX"] == first["XINDEX"]) & (b["YINDEX"] == first["YINDEX"]))]
        time.sleep(0.05)
        synth.write_csv(b, os.path.join(self.data, "B.csv"))
        ws.scan_source(int(ws.sources()["id"].iloc[0]))
        after = ws.tem_coverage(self.tid, carearea="LE500")
        self.assertEqual(after.set_index("WAFERID").loc["W02", "n_matched"], n - 1)
        self.assert_same(self.calls(), self.whole_tables())

    def test_an_old_keys_file_is_built_again(self):
        ws = self.open()
        want = self.whole_tables()
        self.calls()
        keep = store.KEYS_VERSION
        store.KEYS_VERSION = keep + "-next"
        try:
            reads = []
            real = ws._load_sem_keyed
            ws._load_sem_keyed = lambda *a, **k: reads.append(1) or real(*a, **k)
            self.assert_same(self.calls(), want)
            self.assertGreater(len(reads), 0)     # the files of another version are not used
        finally:
            store.KEYS_VERSION = keep


if __name__ == "__main__":
    unittest.main()
