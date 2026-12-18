"""The main feature (decision D-32, contracts 1.8): suggest_main_feature on the real preset, the stored
main feature per TEM dataset and care area, and the feature an alignment was found with."""
import os
import shutil
import sqlite3
import tempfile
import time
import unittest

import numpy as np
import pandas as pd

from semlab.data import AlignmentSpec, DataError, Workspace, sniff_csv, suggest_main_feature
from semlab.data.align import SUGGEST_COLUMNS
from tests._timing import check_budget, quiet_baseline
from tests.data import synth

ROW7 = AlignmentSpec("series", "row", 7, False, 2)


class SuggestTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.real = synth.Real("grid")
        cls.df = cls.real.loaded("LE500")
        cls.tem, cls.expect = cls.real.case("grid_row")

    def test_ranks_by_margin_and_marks_site_average(self):
        base = [quiet_baseline()]
        t0 = time.perf_counter()
        out = suggest_main_feature(self.df, synth.FEATURES, self.tem, top=None)
        dt = time.perf_counter() - t0
        base.append(quiet_baseline())
        n_dies = self.tem[["LOTID", "WAFERID", "XINDEX", "YINDEX"]].drop_duplicates().shape[0]
        print("\n[main feature] suggest_main_feature: %d features, %d dies with TEM, 600 positions: %.3f s "
              "(budget 1 s); best %s R2 %.3f over chance %.3f" % (len(out), n_dies, dt, out["feature"].iloc[0],
                                                                  out["r2"].iloc[0], out["r2_chance"].iloc[0]))
        self.assertEqual(list(out.columns), SUGGEST_COLUMNS)
        self.assertEqual(len(out), 12)
        # the relation is carried by FSW and BSW: one of them first, at the expected alignment
        self.assertIn(out["feature"].iloc[0], ("GLR_FSW_L0", "GLR_BSW_L0"))
        self.assertEqual(out["spec"].iloc[0], ROW7)
        m = out["margin"].to_numpy(dtype=float)
        fin = m[np.isfinite(m)]
        self.assertTrue(np.all(np.diff(fin) <= 1e-12))  # best first
        self.assertTrue(np.allclose(out["margin"], out["r2"] - out["r2_chance"], equal_nan=True))
        # the site average (OVL_X, OVL_Y: one point per die) is scored one value per die, DIE level only
        ovl = out.loc[out["feature"].isin(synth.C_FEATURES)]
        self.assertEqual(ovl["kind"].tolist(), ["die", "die"])
        self.assertEqual(ovl["level"].tolist(), ["DIE", "DIE"])
        self.assertEqual(ovl["layout"].tolist(), ["site", "site"])
        self.assertTrue((ovl["n_dies"] == n_dies).all())
        self.assertEqual(len(suggest_main_feature(self.df, synth.FEATURES, self.tem)), 5)
        # last: a miss on a loaded machine skips the test, after every check above has run
        check_budget(self, dt, 1.0, "[main feature] suggest_main_feature, 24 dies with TEM", base)

    def test_owners_scale(self):
        """50 dies of 600 positions, every die with TEM along row 7 (timed, reported)."""
        tem = self.real._long(np.arange(len(self.real.keys)),
                              [self.real.position(7, c) for c in range(synth.GRID_COLS)])
        base = [quiet_baseline()]
        t0 = time.perf_counter()
        out = suggest_main_feature(self.df, synth.FEATURES, tem, top=None)
        dt = time.perf_counter() - t0
        base.append(quiet_baseline())
        print("\n[main feature] owner's scale: 12 features, 50 dies with TEM, 600 positions: %.3f s; best %s"
              % (dt, out["feature"].iloc[0]), end="")
        self.assertIn(out["feature"].iloc[0], ("GLR_FSW_L0", "GLR_BSW_L0"))
        check_budget(self, dt, 3.0, "[main feature] owner's scale, 50 dies with TEM", base)

    def test_chance_only(self):
        """TEM unrelated to every feature: the margin is the guard; at alpha 0.05 per feature about 0.6 of
        12 pass by luck, chance_bound.py 12 says at most 4."""
        real = synth.Real("grid", relation=False, seed=21)
        tem, _ = real.case("grid_row")
        out = suggest_main_feature(real.loaded("LE500"), synth.FEATURES, tem, top=None)
        n_over = int((out["margin"] > 0).sum())
        print("\n[main feature] no relation: %d of 12 features above their chance level, best margin %.3f"
              % (n_over, float(out["margin"].iloc[0])), end="")
        self.assertLessEqual(n_over, 4)

    def test_one_care_area(self):
        with self.assertRaises(DataError):
            suggest_main_feature(self.real.loaded(None), synth.FEATURES, self.tem)
        # a feature empty in the care area is not scored (OVL_* only exist in LE500)
        out = suggest_main_feature(self.real.loaded("LE1000"), synth.FEATURES, self.tem, top=None)
        self.assertEqual(sorted(out["feature"]), sorted(synth.A_FEATURES + synth.B_FEATURES))


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="semlab_main_")
        data = os.path.join(self.dir, "data")
        sem, self.tem = synth.make_data(wafers=(("LOT01", "W01"),), careareas=("LE500", "LE1000"))
        p = synth.write_csv(sem, os.path.join(data, "sem", "ONE.csv"))
        self.assertEqual(sniff_csv(p).kind, "sem_csv")
        self.ws = Workspace(os.path.join(self.dir, "ws"))
        self.ws.scan_source(self.ws.add_source(data))
        self.sid = int(self.ws.sem_datasets()["id"].iloc[0])
        self.tid = self.ws.create_tem_dataset("TEM", self.tem, ["T%d" % i for i in range(1, 7)])

    def tearDown(self):
        if self.ws is not None:
            self.ws.close()
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_main_feature_per_care_area(self):
        ws = self.ws
        self.assertIsNone(ws.main_feature(self.tid, carearea="LE500"))
        with self.assertRaises(DataError):  # two care areas: name one
            ws.set_main_feature(self.tid, "GLR_FSW_L0")
        ws.set_main_feature(self.tid, "GLR_FSW_L0", carearea="LE500")
        ws.set_main_feature(self.tid, "GLR_BSW_L0", carearea="LE1000")
        self.assertEqual(ws.main_feature(self.tid, carearea="LE500"), "GLR_FSW_L0")
        self.assertEqual(ws.main_feature(self.tid, carearea="LE1000"), "GLR_BSW_L0")
        mf = ws.main_features()
        self.assertEqual(list(mf.columns), ["tem_dataset_id", "tem_name", "carearea", "feature", "set_at"])
        self.assertEqual(mf["carearea"].tolist(), ["LE500", "LE1000"])  # natural order
        self.assertEqual(mf["tem_name"].tolist(), ["TEM", "TEM"])
        ws.set_main_feature(self.tid, "GLR_TCD_L0", carearea="LE500")   # replaced
        self.assertEqual(ws.main_feature(self.tid, carearea="LE500"), "GLR_TCD_L0")
        ws.set_main_feature(self.tid, None, carearea="LE500")            # cleared
        self.assertIsNone(ws.main_feature(self.tid, carearea="LE500"))
        self.assertEqual(len(ws.main_features()), 1)

    def test_alignment_records_its_feature(self):
        ws = self.ws
        ws.save_alignment(self.tid, self.sid, "Gk", ROW7, carearea="LE500", feature="GLR_FSW_L0")
        ws.save_alignment(self.tid, self.sid, "Gp", ROW7, carearea="LE500")  # pooled: ''
        rows = ws.alignment_rows(self.tid, self.sid, carearea="LE500").set_index("group_key")
        # W6 (D-48): the condition it was found under follows the feature
        self.assertEqual(list(rows.columns)[-3:], ["feature", "where", "where_differs"])
        self.assertEqual((rows.loc["Gk", "feature"], rows.loc["Gp", "feature"]), ("GLR_FSW_L0", ""))
        ws.save_project_alignment("Gk", ROW7, ["GLR_FSW_L0"], carearea="LE500", feature="GLR_FSW_L0")
        prow = ws.project_alignment_rows(carearea="LE500")
        self.assertEqual(prow["feature"].tolist(), ["GLR_FSW_L0"])

    def test_migration_from_schema_3(self):
        ws = self.ws
        ws.save_alignment(self.tid, self.sid, "Gk", ROW7, carearea="LE500")
        ws.save_project_alignment("Gk", ROW7, ["F"], carearea="LE500")
        ws.close()
        self.ws = None
        con = sqlite3.connect(os.path.join(self.dir, "ws", "semlab.sqlite"), isolation_level=None)
        con.execute("BEGIN")
        for table in ("alignment", "project_alignment"):  # the schema 3 tables: no column feature
            cols = [r[1] for r in con.execute("PRAGMA table_info(%s)" % table).fetchall() if r[1] != "feature"]
            con.execute("CREATE TABLE old_%s AS SELECT %s FROM %s" % (table, ", ".join(cols), table))
            con.execute("DROP TABLE %s" % table)
            con.execute("ALTER TABLE old_%s RENAME TO %s" % (table, table))
        con.execute("DROP TABLE main_feature")
        con.execute("UPDATE meta SET value = '3' WHERE key = 'schema_version'")
        con.execute("COMMIT")
        con.close()
        ws = self.ws = Workspace(os.path.join(self.dir, "ws"))
        con = ws._conn()
        self.assertEqual(con.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()[0], "16")   # W8 pos features (D-50 C), W8 placement proof (D-51), W8 refined points (D-53), W6 (D-48), W7 (D-49), W8 (D-50), W8 placement
        rows = ws.alignment_rows(self.tid, self.sid, carearea="LE500")
        self.assertEqual((rows["group_key"].tolist(), rows["feature"].tolist()), (["Gk"], [""]))
        self.assertEqual(ws.alignments(self.tid, self.sid, carearea="LE500")[0], {"Gk": ROW7})
        self.assertEqual(ws.project_alignment_rows(carearea="LE500")["feature"].tolist(), [""])
        ws.set_main_feature(self.tid, "GLR_FSW_L0", carearea="LE500")  # the new table exists
        self.assertEqual(ws.main_feature(self.tid, carearea="LE500"), "GLR_FSW_L0")


if __name__ == "__main__":
    unittest.main()
