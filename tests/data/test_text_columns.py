"""Feature or column of the file, decided over the whole file (D-33; E-131, E-138, D-28, acceptance E21).

Without roles, the sample proposes (sniff_csv: 50 rows, load_sem_csv: 500) and the load decides: among a
column's filled cells (not empty, not a missing value such as -999, not one of pandas' NA words) the column
is a feature when at least half read as numbers, else it is a column of the file (meta). A feature's text
cells are read as missing, counted and named in one warning. Roles given (set by the user) are kept as they
are. The inference output writes every column of the file back with its own text, except a feature that has
a value in the rows written."""
import csv
import os
import shutil
import tempfile
import unittest
from unittest import mock

import numpy as np
import pandas as pd

from semlab.data import (ALL_SEM, AlignmentSpec, Workspace, add_local_coords, build_predict_table,
                         inference_output, load_sem_csv, location_groups, sniff_csv)
from semlab.data import semcsv
from semlab.data.schema import ColumnRoles, text_cells
from tests.data import synth
from tests.data.test_inference import fake_prediction

LATE = 600   # past load_sem_csv's 500-row sample and sniff_csv's 50
NOTE = "re-measured, tilt 2°"


def file_text(path, sep=","):
    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        rows = [r for r in csv.reader(fh, delimiter=sep) if any(c.strip() for c in r)]
    return rows[0], rows[1:]


def late(n, value, every=37):
    """'' on the first LATE rows, then `value` on every `every`-th row."""
    out = np.full(n, "", dtype=object)
    out[np.arange(LATE, n, every)] = value
    return out


def kinds_frame(seed=7):
    """synth.make_data at radius 45 (over 1,000 rows), the numbers as text, plus one column per kind."""
    sem, tem = synth.make_data(radius=45.0, seed=seed)
    n = len(sem)
    assert n > LATE + 200, n
    df = sem.astype(str).astype(object)
    for f in synth.FEATURES:
        df[f] = np.where(sem[f].to_numpy() == -999.0, "-999", sem[f].round(4).astype(str))
    df["STAMP"] = "2026-12-14 21:03"                   # date and time on every row
    df["STAMP_LATE"] = late(n, "2026-12-14 21:03")      # ... only past the sample
    df["CLOCK"] = late(n, "21:03:55")
    df["CODE0"] = "0500"                                # a code with a leading zero, digits only: numbers
    df["CODE_A"] = late(n, "A12")
    df["FLAG"] = np.where(np.arange(n) % 2 == 0, "TRUE", "FALSE")   # pandas reads it as bool
    df["FLAG_LATE"] = late(n, "TRUE")                                # pandas: object with True / NaN
    df["UNIT"] = late(n, "1.5nm")
    df["THOUSANDS"] = late(n, "1,234.5")                # quoted by the csv writer; no locale is guessed
    df["NA_WORDS"] = np.where(np.arange(n) % 3 == 0, "N/A", np.where(np.arange(n) % 3 == 1, "nan", "4.25"))
    df["MINUS"] = "−1.5"                           # Unicode minus: a number (D-23)
    df["DEAD"] = "-999"                                 # no filled cell
    df["EMPTY"] = ""
    df["NOTE"] = late(n, NOTE)                          # as in qa's per_wafer fixture
    words = np.full(n, "", dtype=object)                # 10 numbers and 12 words, past the sample
    words[LATE:LATE + 10] = [str(1.5 + k) for k in range(10)]
    words[LATE + 10:LATE + 22] = "word"
    df["WORDS"] = words
    err = df["GLR_TCD_L0"].to_numpy(dtype=object).copy()   # a feature with numbers on every row and 3 ERR
    err[[LATE + 1, LATE + 50, n - 1]] = "ERR"
    df["GLR_TCD_L0"] = err
    return df, tem


FEATURE_KINDS = ["CODE0", "NA_WORDS", "MINUS", "DEAD", "EMPTY", "GLR_TCD_L0"]
META_KINDS = ["STAMP", "STAMP_LATE", "CLOCK", "CODE_A", "FLAG", "FLAG_LATE", "UNIT", "THOUSANDS", "NOTE", "WORDS"]
CORRECTED = ["STAMP_LATE", "CLOCK", "CODE_A", "FLAG_LATE", "UNIT", "THOUSANDS", "NOTE", "WORDS"]  # by the load


def predict_output(t, tem):
    frame, _ = add_local_coords(t.df)
    g = location_groups(frame, t.features)[0]
    al = {g.key: AlignmentSpec("series", "row", 0)}
    pt = fake_prediction(build_predict_table(frame, t.features, al, tem=tem))
    return inference_output(t, pt, tem=tem, alignments=al)


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="semlab_text_cols_")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def write(self, df, name="kinds.csv", sep=","):
        return synth.write_csv(df, os.path.join(self.dir, "data", name), sep=sep)

    def assert_written_back(self, out, path, columns, sep=","):
        header, rows = file_text(path, sep)
        for c in columns:
            with self.subTest(column=c):
                j = header.index(c)
                self.assertEqual(out[c].tolist(), [r[j] for r in rows])     # byte for byte


class CellTest(unittest.TestCase):
    def test_text_cells(self):
        s = pd.Series(["1.5", "", " ", "-999", "nan", "N/A", "NA", "−2", "３", "1e-3", "inf",
                       "1.5nm", "A12", "21:03:55", "2026-12-14 21:03", "1,5", "1,234.5", "TRUE", None],
                      dtype=object)
        got = dict(zip(s.fillna("<None>"), text_cells(s)))
        for v in ("1.5", "", " ", "-999", "nan", "N/A", "NA", "−2", "３", "1e-3", "inf", "<None>"):
            self.assertFalse(got[v], v)
        for v in ("1.5nm", "A12", "21:03:55", "2026-12-14 21:03", "1,5", "1,234.5", "TRUE"):
            self.assertTrue(got[v], v)
        self.assertEqual(text_cells(pd.Series([True, np.nan], dtype=object)).tolist(), [True, False])
        self.assertTrue(text_cells(pd.Series([True, False])).all())
        self.assertFalse(text_cells(pd.Series([1.0, np.nan])).any())


class KindsTest(Base):
    def test_roles_warnings_and_cells(self):
        df, _ = kinds_frame()
        path = self.write(df)
        sn = sniff_csv(path)
        self.assertEqual(sn.kind, "sem_csv", sn.reason)
        for c in ("STAMP", "FLAG"):                     # the 50-row proposal, by the half rule
            self.assertIn(c, sn.roles.meta)
        for c in CORRECTED:
            self.assertIn(c, sn.roles.features, c)
        t = load_sem_csv(path)
        print("\n[text columns] %s" % " | ".join(w for w in t.warnings if "text" in w)[:600], end="")
        for c in FEATURE_KINDS:
            self.assertIn(c, t.features, c)
            self.assertIn(c, t.roles.features, c)
        for c in META_KINDS:
            with self.subTest(column=c):
                self.assertNotIn(c, t.features)
                self.assertIn(c, t.roles.meta)
                self.assertNotIn(c, t.roles.features)
                self.assertIn(c, t.df.columns)
        n = len(df)
        k = len(range(LATE, n, 37))
        self.assertIn("Column NOTE holds text in %d of %d filled cells (data row %d: '%s'): it is a column of the "
                      "file, not a feature." % (k, k, LATE + 1, NOTE), t.warnings)
        self.assertIn("Column WORDS holds text in 12 of 22 filled cells (data row %d: 'word'): it is a column of "
                      "the file, not a feature." % (LATE + 11), t.warnings)
        self.assertIn("Feature GLR_TCD_L0: 3 cells hold text (data row %d: 'ERR'); they are read as missing."
                      % (LATE + 2), t.warnings)
        for c in CORRECTED:
            self.assertTrue(any(w.startswith("Column %s holds text in " % c) for w in t.warnings), c)
        for c in ("STAMP", "FLAG"):                     # meta from the start: nothing to say
            self.assertFalse(any(w.startswith("Column %s " % c) for w in t.warnings), c)
        self.assertEqual(int(t.df["GLR_TCD_L0"].isna().sum()), int((df["GLR_TCD_L0"] == "-999").sum()) + 3)
        self.assertTrue(np.allclose(t.df["CODE0"], 500.0))
        self.assertTrue(np.allclose(t.df["MINUS"], -1.5))
        self.assertTrue(t.df["DEAD"].isna().all() and t.df["EMPTY"].isna().all())
        self.assertEqual(int(t.df["NA_WORDS"].notna().sum()), int((df["NA_WORDS"] == "4.25").sum()))
        self.assertTrue(any("No valid value in feature columns: DEAD, EMPTY" in w for w in t.warnings), t.warnings)
        notes = t.df["NOTE"].to_numpy(dtype=object)
        self.assertEqual(int(sum(v == NOTE for v in notes)), k)
        self.assertEqual(list(t.df.columns[-1:]), ["SRCROW"])

    def test_text_in_a_later_chunk(self):
        df, _ = kinds_frame()
        path = self.write(df)
        with mock.patch.object(semcsv, "CHUNK_ROWS", 200):
            t = load_sem_csv(path)
        ref = load_sem_csv(path)
        self.assertEqual(t.features, ref.features)
        self.assertEqual(t.roles, ref.roles)
        self.assertEqual(t.warnings, ref.warnings)
        self.assertEqual(list(t.df.columns), list(ref.df.columns))
        for c in ("NOTE", "UNIT", "FLAG_LATE", "WORDS", "GLR_TCD_L0"):
            a = t.df[c].to_numpy(dtype=object)
            b = ref.df[c].to_numpy(dtype=object)
            self.assertTrue(all((x == y) or (pd.isna(x) and pd.isna(y)) for x, y in zip(a, b)), c)

    def test_every_column_of_the_file_is_in_the_output(self):
        df, tem = kinds_frame()
        path = self.write(df)
        t = load_sem_csv(path)
        out = predict_output(t, tem)
        header, rows = file_text(path)
        self.assertEqual(len(out), len(rows))
        with_values = [f for f in t.features if t.df[f].notna().any()]
        self.assertEqual([h for h in header if h not in out.columns], with_values)
        self.assert_written_back(out, path, META_KINDS + ["DEAD", "EMPTY"])
        self.assertEqual(sorted(set(out["DEAD"])), ["-999"])
        self.assertEqual(sorted(set(out["FLAG"])), ["FALSE", "TRUE"])
        self.assertEqual(sorted(set(out["THOUSANDS"])), ["", "1,234.5"])
        for c in ("CODE0", "NA_WORDS", "MINUS", "GLR_TCD_L0"):
            self.assertNotIn(c, out.columns)

    def test_decimal_comma_is_text(self):
        """A semicolon csv with a decimal comma: no locale is guessed, the column is text and comes back."""
        df, tem = kinds_frame()
        df = df[[c for c in df.columns if c not in META_KINDS]].copy()
        df["DEC"] = late(len(df), "1,5")
        df["DEC_ALL"] = "2,25"
        path = self.write(df, "semicolon.csv", sep=";")
        t = load_sem_csv(path)
        self.assertIn("DEC", t.roles.meta)
        self.assertIn("DEC_ALL", t.roles.meta)
        self.assert_written_back(predict_output(t, tem), path, ["DEC", "DEC_ALL"], sep=";")

    def test_words_first_then_numbers_is_a_feature(self):
        """A column proposed as meta by its sample that reads as numbers over the file becomes a feature."""
        text = ["WAFERXREL,WAFERYREL,XINDEX,YINDEX,F1,F2"]
        text += ["1,2,0,0,1.0,x"] * 300 + ["1,2,0,0,1.0,%d.5" % k for k in range(1000)]  # 200 of 500 parse
        os.makedirs(os.path.join(self.dir, "data"))
        p = os.path.join(self.dir, "data", "late_numbers.csv")
        with open(p, "w", newline="") as fh:
            fh.write("\n".join(text) + "\n")
        self.assertIn("F2", sniff_csv(p, n_rows=20).roles.meta)
        t = load_sem_csv(p)
        self.assertEqual(t.features, ["F1", "F2"])
        self.assertIn("Column F2 reads as numbers in 1000 of 1300 filled cells: it is a feature.", t.warnings)
        self.assertIn("Feature F2: 300 cells hold text (data row 1: 'x'); they are read as missing.", t.warnings)

    def test_nothing_but_text_is_refused(self):
        text = "WAFERXREL,WAFERYREL,XINDEX,YINDEX,F1\n" + "1,2,0,0,\n" * 600 + "1,2,0,0,x\n"
        os.makedirs(os.path.join(self.dir, "data"))
        p = os.path.join(self.dir, "data", "only_text.csv")
        with open(p, "w", newline="") as fh:
            fh.write(text)
        with self.assertRaises(semcsv.SemCsvError) as cm:
            load_sem_csv(p)
        self.assertIn("no feature column", str(cm.exception))


class OwnerScaleTest(Base):
    def test_30000_rows_with_err_cells(self):
        """30,000 numbers with 3 ERR, a site average of 51 values (the rest -999) with 2 ERR: features."""
        rng = np.random.RandomState(0)
        n = 30000
        xi = rng.randint(-7, 8, n)
        yi = rng.randint(-7, 8, n)
        df = pd.DataFrame({"LOTID": "LOT01", "WAFERID": "W01", "SITE": 1, "XINDEX": xi, "YINDEX": yi,
                           "CAREAREA": "500", "WAFERXREL": (xi * 10.0 + rng.uniform(0, 9, n)).round(4),
                           "WAFERYREL": (yi * 12.0 + rng.uniform(0, 11, n)).round(4)})
        fsw = rng.normal(40, 3, n).round(4).astype(object)
        fsw[[700, 15000, 29999]] = "ERR"
        df["GLR_FSW_L0"] = fsw
        site = np.full(n, "-999", dtype=object)
        at = np.arange(51) * 580 + 7
        site[at] = [str(round(25 + 0.01 * k, 3)) for k in range(51)]
        site[[1000, 20000]] = "ERR"
        df["SITE_AVG_CD"] = site
        df["NOTE"] = late(n, NOTE, every=997)
        path = self.write(df, "scale.csv")
        t = load_sem_csv(path)
        self.assertEqual(t.features, ["GLR_FSW_L0", "SITE_AVG_CD"])
        self.assertIn("NOTE", t.roles.meta)
        self.assertEqual(int(t.df["GLR_FSW_L0"].isna().sum()), 3)
        self.assertEqual(int(t.df["SITE_AVG_CD"].notna().sum()), 51)
        self.assertIn("Feature GLR_FSW_L0: 3 cells hold text (data row 701: 'ERR'); they are read as missing.",
                      t.warnings)
        self.assertIn("Feature SITE_AVG_CD: 2 cells hold text (data row 1001: 'ERR'); they are read as missing.",
                      t.warnings)


class HandSetTest(Base):
    def test_given_roles_are_kept(self):
        df, tem = kinds_frame()
        path = self.write(df)
        roles = sniff_csv(path).roles
        roles.features = [c for c in roles.features if c != "CODE0"] + ["STAMP"]   # a text column as a feature
        roles.meta = [c for c in roles.meta if c != "STAMP"] + ["CODE0"]           # a code column kept as text
        t = load_sem_csv(path, roles=roles)
        self.assertEqual(t.roles, roles)
        self.assertIn("STAMP", t.features)
        self.assertNotIn("CODE0", t.features)
        self.assertIn("NOTE", t.features)               # proposed as a feature, given so: kept
        self.assertTrue(t.df["STAMP"].isna().all() and t.df["NOTE"].isna().all())
        self.assertTrue(any(w.startswith("No valid value in feature columns: ") and "STAMP" in w and "NOTE" in w
                            for w in t.warnings), t.warnings)
        self.assertTrue(any(w.startswith("Feature STAMP: %d cells hold text" % len(df)) for w in t.warnings))
        out = predict_output(t, tem)
        self.assert_written_back(out, path, ["CODE0", "STAMP", "NOTE"])
        self.assertEqual(sorted(set(out["CODE0"])), ["0500"])


class StoredRolesTest(Base):
    def open(self):
        ws = Workspace(os.path.join(self.dir, "ws"))
        ws.scan_source(ws.add_source(os.path.join(self.dir, "data")))
        return ws, int(ws.sem_datasets()["id"].iloc[0])

    def source(self, ws, did):
        return ws._one("SELECT roles_source FROM sem_dataset WHERE id = ?", (did,))[0]

    def test_proposed_roles_follow_the_load(self):
        df, _ = kinds_frame()
        self.write(df)
        ws, did = self.open()
        try:
            self.assertEqual(self.source(ws, did), "scan")
            _, stored = ws._sem_row(did)
            self.assertIn("NOTE", stored.features)          # the scan's proposal from 20 rows
            t = ws.load_sem(did)
            self.assertNotIn("NOTE", t.features)
            self.assertIn("GLR_TCD_L0", t.features)
            _, stored = ws._sem_row(did)
            self.assertIn("NOTE", stored.meta)
            self.assertEqual(self.source(ws, did), "scan")
            said = []
            again = ws.load_sem(did, progress=lambda f, m: said.append(m))
            self.assertTrue(any("from the cache" in m for m in said), said)
            self.assertEqual(again.features, t.features)
            ws.summarise_sem(did)
            feats = ws._one("SELECT features_json FROM sem_dataset WHERE id = ?", (did,))[0]
            self.assertNotIn('"NOTE"', feats)
        finally:
            ws.close()

    def test_roles_set_by_hand_are_never_changed(self):
        df, tem = kinds_frame()
        path = self.write(df)
        ws, did = self.open()
        try:
            _, stored = ws._sem_row(did)
            mine = ColumnRoles.from_json(stored.to_json())
            mine.features = [c for c in mine.features if c != "CODE0"]       # NOTE stays a feature
            mine.meta = list(mine.meta) + ["CODE0"]
            ws.set_sem_roles(did, mine)
            self.assertEqual(self.source(ws, did), "user")
            t = ws.load_sem(did)
            self.assertEqual(t.roles, mine)
            self.assertIn("NOTE", t.features)
            self.assertNotIn("CODE0", t.features)
            self.assertEqual(ws._sem_row(did)[1], mine)
            st = os.stat(path)
            os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 10 ** 9))   # a rescan reads the file again
            ws.scan_source(int(ws._one("SELECT id FROM source")[0]))
            self.assertEqual(self.source(ws, did), "user")
            t = ws.load_sem(did)
            self.assertEqual(ws._sem_row(did)[1], mine)
            out = predict_output(t, tem)
            self.assert_written_back(out, path, ["CODE0", "NOTE"])
        finally:
            ws.close()

    def test_a_row_stored_before_schema_5(self):
        df, _ = kinds_frame()
        self.write(df)
        ws, did = self.open()
        try:
            _, proposed = ws._sem_row(did)
            with ws._write() as con:
                con.execute("UPDATE sem_dataset SET roles_source = NULL WHERE id = ?", (did,))
            t = ws.load_sem(did)                            # equal to the scan's proposal: decided by the load
            self.assertEqual(self.source(ws, did), "scan")
            self.assertNotIn("NOTE", t.features)
            mine = ColumnRoles.from_json(proposed.to_json())
            mine.meta = list(mine.meta) + ["CODE0"]
            mine.features = [c for c in mine.features if c != "CODE0"]
            with ws._write() as con:
                con.execute("UPDATE sem_dataset SET roles_json = ?, roles_source = NULL WHERE id = ?",
                            (mine.to_json(), did))
            t2 = ws.load_sem(did)                           # differs from the proposal: someone set it
            self.assertEqual(self.source(ws, did), "user")
            self.assertEqual(t2.roles, mine)
        finally:
            ws.close()


class CollectionTest(Base):
    def test_note_text_in_one_member_empty_in_the_other(self):
        a, tem_a = kinds_frame(seed=1)
        b, tem_b = kinds_frame(seed=2)
        b["WAFERID"] = "W02"
        tem_b = tem_b.assign(WAFERID="W02")
        b["NOTE"] = ""                 # B: NOTE empty on every row, so a feature with no value
        b["UNIT"] = ""
        self.write(a, "A.csv")
        self.write(b, "B.csv")
        tem = pd.concat([tem_a, tem_b], ignore_index=True)
        ws = Workspace(os.path.join(self.dir, "ws"))
        try:
            ws.scan_source(ws.add_source(os.path.join(self.dir, "data")))
            st = ws.load_sem_collection(ALL_SEM)
            self.assertNotIn("NOTE", st.features)
            self.assertFalse([w for w in st.warnings if "Feature NOTE" in w or "Feature UNIT" in w], st.warnings)
            union = ws.load_sem_collection(ALL_SEM, features="union")
            src = union.df["SOURCE"].astype(str).to_numpy()
            self.assertTrue(union.df.loc[src == "A", "NOTE"].isna().all())   # A's text is not a feature value
            frame, _ = add_local_coords(st.df)
            g = location_groups(frame, st.features)[0]
            al = {g.key: AlignmentSpec("series", "row", 0)}
            pt = fake_prediction(build_predict_table(frame, st.features, al, tem=tem))
            for which, table in (("common", st), ("union", union)):
                out = inference_output(table, pt, tem=tem, alignments=al)
                for name in ("A", "B"):
                    header, rows = file_text(os.path.join(self.dir, "data", name + ".csv"))
                    block = out[(out["SOURCE"].astype(str) == name).to_numpy()]
                    for c in ("NOTE", "UNIT", "DEAD", "EMPTY", "STAMP"):
                        with self.subTest(features=which, csv=name, column=c):
                            j = header.index(c)
                            self.assertEqual(block[c].tolist(), [r[j] for r in rows])
        finally:
            ws.close()


if __name__ == "__main__":
    unittest.main()
