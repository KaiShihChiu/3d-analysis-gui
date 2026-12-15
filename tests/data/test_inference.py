"""The inference output (decision D-28, contracts 1.6; the data side of acceptance E21)."""
import csv
import os
import shutil
import tempfile
import time
import unittest

import numpy as np
import pandas as pd

from semlab.data import (ALL_SEM, AlignmentSpec, DataError, Workspace, add_local_coords, build_predict_table,
                         expand_careareas, inference_output, load_sem_csv, location_groups, sniff_csv,
                         write_inference_csv)
from semlab.data.inference import APPENDED
from tests._timing import check_budget, quiet_baseline
from tests.data import synth

ROW7 = AlignmentSpec("series", "row", 7, False, 2)
DIE_KEYS = ["LOTID", "WAFERID", "XINDEX", "YINDEX"]


def file_text(path):
    """The file's header and data rows as text, read with the csv module (the reference)."""
    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        rows = [r for r in csv.reader(fh) if any(c.strip() for c in r)]
    return rows[0], rows[1:]


def fake_prediction(pt):
    """A prediction that tells cells and dies apart: 20 + ROW / 10 + COL / 100 + XINDEX / 1000."""
    d = pt.df.copy()
    d["TEM_PRED"] = (20.0 + 0.1 * d["ROW"] + 0.01 * d["COL"] + 0.001 * d["XINDEX"] + 0.0001 * d["YINDEX"])
    d["SEEN"] = np.where(d["WAFERID"] == "W01", "train", "wafer")
    return d


class InferenceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="semlab_infer_")
        real = synth.Real("grid")
        sem = real.sem.copy()
        sem = sem.rename(columns={"LOTID": "LOT_NAME"})          # a renamed key column
        sem.insert(3, "COMMENT", ["c%d" % i for i in range(len(sem))])  # given the role Ignore below
        sem["ROW"] = "r"                                          # a file column named like an appended one
        sem["TOOL"] = np.where(np.arange(len(sem)) % 2 == 0, "SEM-01", "SEM-02")
        # three rows without a position: the loader drops them, the output keeps them
        cls.bad = [5, 7000, 20001]
        sem["WAFERXREL"] = sem["WAFERXREL"].astype(object)
        for i in cls.bad:
            sem.at[i, "WAFERXREL"] = ""
        cls.path = synth.write_csv(sem, os.path.join(cls.tmp, "LOT01_grid.csv"))
        sn = sniff_csv(cls.path)
        assert sn.kind == "sem_csv", sn.reason
        roles = sn.roles
        roles.lot = "LOT_NAME"
        roles.meta = [c for c in roles.meta if c != "COMMENT"]
        roles.features = [c for c in roles.features if c != "COMMENT"]
        cls.roles = roles
        cls.st = load_sem_csv(cls.path, roles=roles)
        cls.tem, _ = real.case("grid_row")
        df, feats = expand_careareas(cls.st.df, cls.st.features, "filter", "LE500")
        cls.df, _ = add_local_coords(df)
        cls.feats = feats
        cls.groups = location_groups(cls.df, feats)
        cls.al = {cls.groups[0].key: ROW7}
        cls.pt = build_predict_table(cls.df, feats, cls.al, positions="all", tem=cls.tem)
        cls.pred = fake_prediction(cls.pt)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def output(self):
        return inference_output(self.st, self.pred, tem=self.tem, alignments=self.al,
                                extra={"MODEL": "ridge v1", "LEVEL": "STR"}, carearea="LE500")

    def test_rows_columns_and_text(self):
        self.assertIn("SRCROW", self.st.df.columns)
        self.assertEqual(self.st.n_dropped_rows, 3)
        out = self.output()
        header, rows = file_text(self.path)
        ca = header.index("CAREAREA")
        keep = [i for i, r in enumerate(rows) if r[ca] == "LE500"]
        # one output row per row of the file in the care area, in the file's order, dropped rows included
        self.assertEqual(len(out), len(keep))
        self.assertTrue(any("row(s) of other care areas" in w for w in out.attrs["warnings"]))
        feats = set(synth.FEATURES)
        own = [h for h in header if h not in feats]
        expect_cols = [h + "_orig" if h in APPENDED else h for h in own] + APPENDED + ["MODEL", "LEVEL"]
        self.assertEqual(list(out.columns), expect_cols)
        self.assertTrue(any("ROW_orig" in w for w in out.attrs["warnings"]))
        # cell by cell: the file's own text, the Ignore column and the renamed key column among them
        for h in own:
            col = h + "_orig" if h in APPENDED else h
            got = out[col].tolist()
            want = [rows[i][header.index(h)] for i in keep]
            self.assertEqual(got, want, h)
        # a dropped row is there with empty predictions
        bad_out = [keep.index(i) for i in self.bad if i in keep]
        self.assertTrue(bad_out)
        for j in bad_out:
            self.assertTrue(np.isnan(out["TEM_PRED"].iloc[j]) and np.isnan(out["TEM_PRED_DIE"].iloc[j]))
            self.assertTrue(pd.isna(out["HAS_TEM"].iloc[j]))
            self.assertEqual(out["WAFERXREL"].iloc[j], "")
        self.assertTrue((out["SOURCE"] == "LOT01_grid").all())
        self.assertTrue((out["MODEL"] == "ridge v1").all())

    def test_predictions_and_ground_truth(self):
        out = self.output()
        ok = out["WAFERXREL"] != ""
        o = out.loc[ok].reset_index(drop=True)
        o["XINDEX"] = o["XINDEX"].astype(int)
        o["YINDEX"] = o["YINDEX"].astype(int)
        # TEM_PRED: the anchor's rows take their own cell's prediction
        a = o.loc[o["ROW"].notna()]
        self.assertGreater(len(a), 25000)
        want = 20.0 + 0.1 * a["ROW"].astype(float) + 0.01 * a["COL"].astype(float) + 0.001 * a["XINDEX"] \
            + 0.0001 * a["YINDEX"]
        self.assertTrue(np.allclose(a["TEM_PRED"].to_numpy(dtype=float), want.to_numpy(dtype=float)))
        # rows of the other groups (not aligned) have no cell: empty TEM_PRED, but the die's prediction
        b = o.loc[o["ROW"].isna()]
        self.assertTrue(b["TEM_PRED"].isna().all())
        self.assertFalse(o["TEM_PRED_DIE"].isna().any())   # every die, with TEM or without
        # TEM_PRED_DIE: the mean along the TEM series (row 7, columns 2..17)
        d0 = o.loc[(o["XINDEX"] == -2) & (o["YINDEX"] == -2) & (o["WAFERID"] == "W01")]
        series = 20.0 + 0.7 + 0.01 * np.arange(2, 18) + 0.001 * -2 + 0.0001 * -2
        self.assertAlmostEqual(float(d0["TEM_PRED_DIE"].iloc[0]), float(series.mean()), places=9)
        # ground truth only on the dies with TEM, equal to the dataset's values
        tdies = set(map(tuple, self.tem[["WAFERID", "XINDEX", "YINDEX"]].drop_duplicates().values.tolist()))
        has = np.array([(w, x, y) in tdies for w, x, y in zip(o["WAFERID"], o["XINDEX"], o["YINDEX"])])
        self.assertEqual(o["HAS_TEM"].astype(int).tolist(), has.astype(int).tolist())
        self.assertTrue(o.loc[~has, ["TEM", "TEM_DIE"]].isna().all().all())
        self.assertFalse(o.loc[has, "TEM_DIE"].isna().any())
        g = o.loc[has & o["TEM"].notna()]
        self.assertEqual(len(g), len(self.tem))  # one row per TEM value (one SEM point per cell)
        tv = self.tem.set_index(["WAFERID", "XINDEX", "YINDEX", "ORD"])["TEM"]
        ref = tv.loc[list(zip(g["WAFERID"], g["XINDEX"], g["YINDEX"], g["ORD"].astype(int)))].to_numpy()
        self.assertTrue(np.allclose(g["TEM"].to_numpy(dtype=float), ref))
        self.assertTrue(np.allclose(g["RESIDUAL"], g["TEM"] - g["TEM_PRED"]))
        self.assertEqual(sorted(g["STRUCTURE"].unique().tolist()), sorted(self.tem["STRUCTURE"].unique().tolist()))
        means = self.tem.groupby(["WAFERID", "XINDEX", "YINDEX"])["TEM"].mean()
        first = o.loc[has].drop_duplicates(["WAFERID", "XINDEX", "YINDEX"])
        ref = means.loc[list(zip(first["WAFERID"], first["XINDEX"], first["YINDEX"]))].to_numpy()
        self.assertTrue(np.allclose(first["TEM_DIE"].to_numpy(dtype=float), ref))
        self.assertEqual(sorted(o["SEEN"].unique().tolist()), ["train", "wafer"])

    def test_write_and_budget(self):
        folder = os.path.join(self.tmp, "out")
        base = [quiet_baseline()]
        t0 = time.perf_counter()
        out = self.output()
        paths = write_inference_csv(out, folder, split="source")
        dt = time.perf_counter() - t0
        base.append(quiet_baseline())
        print("\n[inference] %d rows built and written in %.3f s (budget 2 s)" % (len(out), dt), end="")
        self.assertEqual([os.path.basename(p) for p in paths], ["LOT01_grid_pred.csv"])
        with open(paths[0], "rb") as fh:
            self.assertEqual(fh.read(3), b"\xef\xbb\xbf")
        header, rows = file_text(paths[0])
        self.assertEqual(header, list(out.columns))
        self.assertEqual(len(rows), len(out))
        j = header.index("TEM")
        self.assertTrue(all(r[j] != "-999" for r in rows))
        self.assertTrue(any(r[j] == "" for r in rows))
        one = write_inference_csv(out, folder, split="one")
        self.assertEqual([os.path.basename(p) for p in one], ["predictions.csv"])
        # last: a miss on a loaded machine skips the test, after every check above has run
        check_budget(self, dt, 2.0, "[inference] output built and written", base)

    def test_changed_file_is_refused(self):
        path = os.path.join(self.tmp, "small.csv")
        sem, tem = synth.make_data()
        synth.write_csv(sem, path)
        st = load_sem_csv(path)
        df, _ = add_local_coords(st.df)
        g = location_groups(df, st.features)[0]
        al = {g.key: AlignmentSpec("series", "row", 0)}
        pt = fake_prediction(build_predict_table(df, st.features, al, tem=tem))
        self.assertEqual(len(inference_output(st, pt, tem=tem, alignments=al)), len(sem))
        with open(path, "a") as fh:
            fh.write("\n")
        os.utime(path, None)
        with self.assertRaises(DataError) as cm:
            inference_output(st, pt, tem=tem, alignments=al)
        self.assertIn("changed since it was loaded", str(cm.exception))


class CollectionOutputTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="semlab_infer_coll_")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_split_by_source(self):
        data = os.path.join(self.dir, "data")
        sizes = {}
        tems = []
        for name, waf, radius, seed in (("A", "W01", 25.0, 1), ("B", "W02", 15.0, 2)):
            sem, tem = synth.make_data(wafers=(("LOT01", waf),), radius=radius, seed=seed,
                                       careareas=("LE500", "LE1000"))
            sem.insert(0, "NOTE", "%s-note" % name)
            synth.write_csv(sem, os.path.join(data, name + ".csv"))
            sizes[name] = int((sem["CAREAREA"] == "LE500").sum())
            tems.append(tem)
        tem = pd.concat(tems, ignore_index=True)
        ws = Workspace(os.path.join(self.dir, "ws"))
        try:
            ws.scan_source(ws.add_source(data))
            st = ws.load_sem_collection(ALL_SEM, carearea="LE500")
            self.assertEqual(len(st.files), 2)
            df, _ = add_local_coords(st.df)
            g = location_groups(df, st.features)[0]
            al = {g.key: AlignmentSpec("series", "row", 0)}
            pt = fake_prediction(build_predict_table(df, st.features, al, tem=tem))
            out = inference_output(st, pt, tem=tem, alignments=al, extra={"MODEL": "m"})
            self.assertEqual(out["SOURCE"].value_counts().to_dict(), sizes)
            self.assertEqual(out.loc[out["SOURCE"] == "B", "NOTE"].unique().tolist(), ["B-note"])
            paths = write_inference_csv(out, os.path.join(self.dir, "out"), split="source")
            self.assertEqual([os.path.basename(p) for p in paths], ["A_pred.csv", "B_pred.csv"])
            for p, name in zip(paths, ("A", "B")):
                header, rows = file_text(p)
                self.assertEqual(len(rows), sizes[name])
                self.assertEqual(header[0], "NOTE")
                self.assertFalse(set(header) & set(synth.FEATURES))
        finally:
            ws.close()


if __name__ == "__main__":
    unittest.main()
