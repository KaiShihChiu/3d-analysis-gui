import os
import shutil
import tempfile
import unittest

import numpy as np
import pandas as pd

from semlab.data import (Cancelled, ColumnRoles, SemCsvError, detect_roles, load_sem_csv, sniff_csv)
from tests.data import synth


class Tmp(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="semlab_data_")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def write(self, name, text, encoding="utf-8"):
        p = os.path.join(self.dir, name)
        with open(p, "w", encoding=encoding, newline="") as fh:
            fh.write(text)
        return p


EXAMPLE = """LOTID,WAFERID,SITE,XINDEX,YINDEX,RELATIVEID,CAREAREA,WAFERXREL,WAFERYREL,WAFERRADIUS,GLR_FSW_L0,GLR_BSW_L0,GLR_HGT_L1,EDGE_RGH_L0
LOT01,W03,12,2,-1,1,LE500,20.150,-12.300,23.61,41.27,38.90,-999,-999
LOT01,W03,12,2,-1,2,LE500,20.350,-12.300,23.78,41.02,39.11,-999,-999
LOT01,W03,13,2,-1,7,LE500,20.900,-12.100,24.18,-999.0,-999.00,63.50,-999
LOT01,W03,13,2,-1,9,LE500,21.400,-11.700,24.39,-999,-999,-999,2.41
"""


class RolesTest(unittest.TestCase):
    def test_detect_any_case_and_blanks(self):
        r = detect_roles(["WaferXRel", " wAferyrel ", " xindex ", "YIndex", "lotid", "F1", "note"],
                         pd.DataFrame({"F1": ["1.5", "2"], "note": ["a", "b"]}))
        self.assertEqual((r.x, r.y, r.xindex, r.yindex, r.lot), ("WaferXRel", " wAferyrel ", " xindex ", "YIndex", "lotid"))
        self.assertEqual(r.features, ["F1"])
        self.assertEqual(r.meta, ["note"])
        self.assertIsNone(r.site)

    def test_no_sample_everything_is_feature(self):
        r = detect_roles(["WAFERXREL", "WAFERYREL", "XINDEX", "YINDEX", "a", "b"])
        self.assertEqual(r.features, ["a", "b"])

    def test_missing_required_named(self):
        with self.assertRaises(SemCsvError) as cm:
            detect_roles(["WAFERXREL", "XINDEX", "F"])
        self.assertIn("WAFERYREL", str(cm.exception))
        self.assertIn("YINDEX", str(cm.exception))

    def test_json_round_trip(self):
        r = detect_roles(["WAFERXREL", "WAFERYREL", "XINDEX", "YINDEX", "SITE", "a"])
        self.assertEqual(ColumnRoles.from_json(r.to_json()), r)


class SniffTest(Tmp):
    def test_kinds(self):
        sem = self.write("sem.csv", EXAMPLE)
        s = sniff_csv(sem)
        self.assertEqual(s.kind, "sem_csv")
        self.assertEqual(s.delimiter, ",")
        self.assertEqual(s.roles.features, ["GLR_FSW_L0", "GLR_BSW_L0", "GLR_HGT_L1", "EDGE_RGH_L0"])
        self.assertEqual(len(s.preview), 4)
        self.assertTrue(all(isinstance(v, str) for v in s.preview.iloc[0]))
        tem = self.write("tem.csv", 'die,T1,T2\n"2,-1",31.2,31.9\n"3,-1",30.7,\n')
        self.assertEqual(sniff_csv(tem).kind, "tem_csv")
        other = self.write("not_sem.csv", "name,qty,price\napple,3,1.2\n")
        self.assertEqual(sniff_csv(other).kind, "other_csv")
        bad = sniff_csv(os.path.join(self.dir, "nope.csv"))
        self.assertEqual(bad.kind, "other_csv")
        self.assertIn("cannot be read", bad.reason)

    def test_reads_only_the_head(self):
        p = self.write("big.csv", EXAMPLE + "LOT01,W03,13,2,-1,9,LE500,21.4,-11.7,24.39,1,2,3,4\n" * 500)
        self.assertEqual(len(sniff_csv(p, n_rows=7).preview), 7)

    def test_semicolon_and_tab(self):
        self.assertEqual(sniff_csv(self.write("a.csv", EXAMPLE.replace(",", ";"))).delimiter, ";")
        s = sniff_csv(self.write("b.csv", EXAMPLE.replace(",", "\t")))
        self.assertEqual((s.kind, s.delimiter), ("sem_csv", "\t"))


class LoadTest(Tmp):
    def test_example(self):
        t = load_sem_csv(self.write("sem.csv", EXAMPLE))
        df = t.df
        self.assertEqual(len(df), 4)
        self.assertEqual(t.features, ["GLR_FSW_L0", "GLR_BSW_L0", "GLR_HGT_L1", "EDGE_RGH_L0"])
        self.assertTrue(np.isnan(df.loc[2, "GLR_FSW_L0"]))  # -999.0
        self.assertTrue(np.isnan(df.loc[2, "GLR_BSW_L0"]))  # -999.00
        self.assertEqual(df.loc[2, "GLR_HGT_L1"], 63.5)
        self.assertEqual(df["XINDEX"].dtype, np.int64)
        self.assertEqual(df["SITE"].dtype, np.int64)
        self.assertEqual(df["GLR_FSW_L0"].dtype, np.float64)
        self.assertEqual(df.loc[0, "LOTID"], "LOT01")
        self.assertEqual(t.careareas, ["LE500"])
        self.assertEqual(t.n_dropped_rows, 0)
        self.assertIsInstance(df.index, pd.RangeIndex)
        for c in ["LOTID", "WAFERID", "SITE", "XINDEX", "YINDEX", "RELATIVEID", "CAREAREA", "WAFERXREL",
                  "WAFERYREL", "WAFERRADIUS"]:
            self.assertIn(c, df.columns)

    def test_mixed_case_semicolon_no_optional(self):
        text = "WaferXRel; WaferYRel ; xindex ;YINDEX;F1;F2;F3\n1.0;2.0;0;1;5;-999;7\n1.5;2.0;0;1;6;8;-999\n"
        t = load_sem_csv(self.write("mixed_case.csv", text, encoding="utf-8-sig"))
        df = t.df
        self.assertEqual(len(df), 2)
        self.assertEqual(df["LOTID"].tolist(), ["", ""])
        self.assertEqual(df["SITE"].tolist(), [-1, -1])
        self.assertEqual(t.careareas, [""])
        self.assertTrue(np.isnan(df.loc[0, "F2"]))
        self.assertTrue(any("WAFERRADIUS" in w for w in t.warnings))

    def test_bad_rows_and_text_in_feature(self):
        text = ("WAFERXREL,WAFERYREL,XINDEX,YINDEX,F1,F2\n"
                "1,2,0,0,1.0,2.0\n"
                "1,2,,0,1.0,2.0\n"
                "1,2,0,abc,1.0,2.0\n"
                "x,2,0,0,1.0,2.0\n"
                "1,2,1,0,oops,3.0\n")
        t = load_sem_csv(self.write("bad_rows.csv", text))
        self.assertEqual(t.n_dropped_rows, 3)
        self.assertEqual(len(t.df), 2)
        # D-33: 4 numbers and one text cell: a feature, its text read as missing and named
        self.assertTrue(np.isnan(t.df.loc[1, "F1"]))
        self.assertEqual(t.df.loc[1, "F2"], 3.0)
        self.assertEqual(t.features, ["F1", "F2"])
        self.assertIn("Feature F1: 1 cell holds text (data row 5: 'oops'); it is read as missing.", t.warnings)

    def test_all_missing_feature_warned(self):
        text = "WAFERXREL,WAFERYREL,XINDEX,YINDEX,F1,DEAD\n1,2,0,0,1.0,-999\n1,3,0,0,2.0,-999\n"
        t = load_sem_csv(self.write("all_missing_feature.csv", text))
        self.assertIn("DEAD", t.df.columns)
        self.assertTrue(t.df["DEAD"].isna().all())
        self.assertTrue(any("DEAD" in w for w in t.warnings))

    def test_custom_missing_values(self):
        text = "WAFERXREL,WAFERYREL,XINDEX,YINDEX,F1\n1,2,0,0,-1\n1,3,0,0,2.0\n"
        t = load_sem_csv(self.write("m.csv", text), missing_values=(-1.0,))
        self.assertTrue(np.isnan(t.df.loc[0, "F1"]))

    def test_errors(self):
        with self.assertRaises(SemCsvError):
            load_sem_csv(self.write("empty.csv", "WAFERXREL,WAFERYREL,XINDEX,YINDEX,F1\n"))
        with self.assertRaises(SemCsvError):
            load_sem_csv(self.write("nothing.csv", ""))
        with self.assertRaises(SemCsvError):
            load_sem_csv(self.write("not_sem.csv", "name,qty,price\napple,3,1.2\n"))
        with self.assertRaises(SemCsvError):
            load_sem_csv(self.write("nofeat.csv", "WAFERXREL,WAFERYREL,XINDEX,YINDEX,note\n1,2,0,0,a\n"))
        with self.assertRaises(SemCsvError):
            load_sem_csv(os.path.join(self.dir, "missing.csv"))
        roles = detect_roles(["WAFERXREL", "WAFERYREL", "XINDEX", "YINDEX", "GONE"])
        with self.assertRaises(SemCsvError):
            load_sem_csv(self.write("r.csv", "WAFERXREL,WAFERYREL,XINDEX,YINDEX,F\n1,2,0,0,1\n"), roles=roles)

    def test_user_roles(self):
        text = "PX,PY,DX,DY,F1,F2\n1,2,0,0,1.0,2.0\n"
        roles = ColumnRoles(x="PX", y="PY", xindex="DX", yindex="DY", features=["F2"], meta=["F1"])
        t = load_sem_csv(self.write("u.csv", text), roles=roles)
        self.assertEqual(t.features, ["F2"])
        self.assertIn("F1", t.df.columns)
        self.assertEqual(t.df.loc[0, "WAFERXREL"], 1.0)

    def test_chunks_cancel_progress(self):
        sem, _ = synth.make_data(radius=45.0, careareas=("LE500", "LE1000"))
        big = pd.concat([sem] * 30, ignore_index=True)  # well over one chunk of 50,000 rows
        p = synth.write_csv(big, os.path.join(self.dir, "big.csv"))
        calls = []
        t = load_sem_csv(p, progress=lambda f, m: calls.append(f))
        self.assertEqual(len(t.df), len(big))
        self.assertEqual(t.careareas, ["LE500", "LE1000"])  # natural order (D-29)
        self.assertGreaterEqual(len(calls), 2)
        self.assertEqual(calls[-1], 1.0)
        self.assertTrue(all(0.0 <= f <= 1.0 for f in calls))
        # the order of the rows is the file's order
        self.assertTrue(np.allclose(t.df["WAFERXREL"].to_numpy(), big["WAFERXREL"].to_numpy()))
        state = {"n": 0}

        def cancel():
            state["n"] += 1
            return state["n"] > 2

        with self.assertRaises(Cancelled):
            load_sem_csv(p, cancel=cancel)


if __name__ == "__main__":
    unittest.main()
