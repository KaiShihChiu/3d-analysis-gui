import os
import shutil
import tempfile
import threading
import time
import unittest

import numpy as np
import pandas as pd

from semlab.data import (AlignmentSpec, Cancelled, ColumnRoles, ScanSummary, SemTable, TemMapping, Workspace,
                         WorkspaceError, load_tem_csv, sniff_tem_csv)
from tests.data import synth


def build_tree(root):
    sem, tem = synth.make_data(wafers=(("LOT01", "W01"), ("LOT01", "W02")))
    synth.write_csv(sem, os.path.join(root, "sem", "LOT01.csv"))
    synth.write_csv(sem.iloc[:50], os.path.join(root, "awkward", "nested", "a", "b", "c", "LOT01.csv"))
    wide = tem.pivot_table(index=["LOTID", "WAFERID", "XINDEX", "YINDEX"], columns="STRUCTURE", values="TEM").reset_index()
    synth.write_csv(wide, os.path.join(root, "tem", "tem_forward.csv"))
    synth.write_csv(pd.DataFrame({"name": ["a"], "qty": [1]}), os.path.join(root, "awkward", "not_sem.csv"))
    for ch in ("Internal_Site_1_.tiff", "Topography1_Site_1.tiff", "Topography2_Site_2.tif"):
        synth.tiny_tiff(os.path.join(root, "images", "LOT01", "W01", ch))
    synth.tiny_tiff(os.path.join(root, "images", "misc", "Internal_Site_5_.tiff"))
    with open(os.path.join(root, "awkward", "broken.tiff"), "w") as fh:
        fh.write("text")
    synth.tiny_tiff(os.path.join(root, "awkward", "Internal_Site_x_.tiff"))
    return sem, tem


class WorkspaceTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="semlab_ws_")
        self.data = os.path.join(self.dir, "data")
        self.sem, self.tem = build_tree(self.data)
        self.ws = Workspace(os.path.join(self.dir, "ws"))

    def tearDown(self):
        self.ws.close()
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_layout_and_pragmas(self):
        ws = self.ws
        self.assertTrue(os.path.isfile(ws.db_path))
        self.assertTrue(os.path.isdir(os.path.join(ws.cache_dir, "tables")))
        self.assertTrue(os.path.isdir(os.path.join(ws.cache_dir, "thumbs")))
        con = ws._conn()
        self.assertEqual(con.execute("PRAGMA journal_mode").fetchone()[0].lower(), "wal")
        self.assertEqual(con.execute("PRAGMA foreign_keys").fetchone()[0], 1)
        self.assertEqual(con.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()[0], "17")  # W8 pos features (D-50 C), W8 placement proof (D-51), W8 refined points (D-53), W8 placement (D-50 step 2), W8 (D-50), W3 (D-25, D-32, D-33), W5 (D-41..D-46), W6 (D-48), W7 (D-49)
        cols = [r[1] for r in con.execute("PRAGMA table_info(sem_dataset)").fetchall()]
        self.assertIn("roles_source", cols)
        Workspace(ws.root).close()  # reopening is fine

    def test_scan_and_registry(self):
        ws = self.ws
        sid = ws.add_source(self.data)
        self.assertEqual(ws.add_source(self.data + os.sep), sid)
        calls = []
        s = ws.scan_source(sid, progress=lambda f, m: calls.append(f))
        self.assertIsInstance(s, ScanSummary)
        self.assertEqual(s.n_files, 10)
        self.assertEqual(s.n_new, 10)
        # W2f: broken.tiff and Internal_Site_x_.tiff are kept as image_unmatched, not errors
        self.assertEqual(s.by_kind, {"sem_csv": 2, "tem_csv": 1, "other_csv": 1, "image": 4, "image_unmatched": 2})
        self.assertEqual(s.errors, [])
        self.assertEqual(calls[-1], 1.0)
        files = ws.files()
        self.assertEqual(list(files.columns), ["id", "source_id", "path", "folder", "name", "kind", "size", "mtime",
                                               "status", "error"])
        self.assertEqual(len(ws.files("image")), 4)
        self.assertEqual(len(ws.files("image_unmatched")), 2)
        self.assertEqual(int((files["status"] == "error").sum()), 0)
        src = ws.sources()
        self.assertEqual(src["n_files"].tolist(), [10])
        self.assertTrue(bool(src["recursive"].iloc[0]))
        ds = ws.sem_datasets()
        self.assertEqual(sorted(ds["name"]), ["LOT01", "LOT01 (2)"])
        self.assertEqual(ds["n_features"].tolist(), [12, 12])
        # rescan: nothing new, then a change and a deletion
        s2 = ws.scan_source(sid)
        self.assertEqual((s2.n_new, s2.n_changed, s2.n_missing, s2.n_files), (0, 0, 0, 10))
        time.sleep(0.02)
        synth.write_csv(self.sem.iloc[:100], os.path.join(self.data, "sem", "LOT01.csv"))
        os.remove(os.path.join(self.data, "awkward", "not_sem.csv"))
        s3 = ws.scan_source(sid)
        self.assertEqual((s3.n_new, s3.n_changed, s3.n_missing), (0, 1, 1))
        self.assertEqual(ws.files("other_csv")["status"].tolist(), ["missing"])

    def test_missing_source_path(self):
        sid = self.ws.add_source(os.path.join(self.dir, "nowhere"))
        s = self.ws.scan_source(sid)
        self.assertEqual(s.n_files, 0)
        self.assertEqual(len(s.errors), 1)

    def test_non_recursive(self):
        sid = self.ws.add_source(os.path.join(self.data, "awkward"), recursive=False)
        s = self.ws.scan_source(sid)
        self.assertEqual(s.by_kind.get("sem_csv", 0), 0)

    def test_cancel_scan(self):
        sid = self.ws.add_source(self.data)
        with self.assertRaises(Cancelled):
            self.ws.scan_source(sid, cancel=lambda: True)

    def test_sem_load_summary_wafers_images(self):
        ws = self.ws
        sid = ws.add_source(self.data)
        ws.scan_source(sid)
        folders = ws.image_folders()
        self.assertEqual(set(folders["wafer_source"]), {"none"})  # no wafer known yet
        ds = ws.sem_datasets()
        main_id = int(ds.loc[ds["path"] == os.path.join(self.data, "sem", "LOT01.csv"), "id"].iloc[0])
        t = ws.load_sem(main_id)
        self.assertIsInstance(t, SemTable)
        self.assertEqual(len(t.df), len(self.sem))
        ws.summarise_sem(main_id)
        row = ws.sem_datasets().set_index("id").loc[main_id]
        self.assertEqual(row["n_rows"], len(self.sem))
        self.assertEqual(row["n_wafers"], 2)
        self.assertEqual(row["careareas"], ["LE500"])
        self.assertEqual(row["n_sites"], len(self.sem[["WAFERID", "SITE"]].drop_duplicates()))
        w = ws.wafers(main_id)
        self.assertEqual(list(w.columns), ["LOTID", "WAFERID", "n_dies", "n_rows"])
        self.assertEqual(w["WAFERID"].tolist(), ["W01", "W02"])
        self.assertEqual(len(ws.wafers()), 2)
        # the folder .../LOT01/W01 is now guessed from its path
        folders = ws.image_folders().set_index("folder")
        f = os.path.join(self.data, "images", "LOT01", "W01")
        self.assertEqual(folders.loc[f, "wafer_source"], "path")
        self.assertEqual((folders.loc[f, "LOTID"], folders.loc[f, "WAFERID"]), ("LOT01", "W01"))
        self.assertEqual(folders.loc[f, "n_images"], 3)
        imgs = ws.images(lot="LOT01", wafer="W01")
        self.assertEqual(sorted(imgs["channel"]), ["internal", "topo1", "topo2"])
        self.assertEqual(list(imgs.columns), ["id", "path", "folder", "name", "channel", "site", "LOTID", "WAFERID",
                                              "detector"])
        misc = os.path.join(self.data, "images", "misc")
        self.assertEqual(ws.images(lot="", wafer="")["folder"].tolist(), [misc])
        ws.set_folder_wafer(misc, "LOT01", "W02")
        self.assertEqual(len(ws.images(wafer="W02", channel="internal")), 1)
        self.assertEqual(ws.image_folders().set_index("folder").loc[misc, "wafer_source"], "user")
        with self.assertRaises(WorkspaceError):
            ws.set_folder_wafer("/no/such/folder", "L", "W")
        # roles
        roles = t.roles
        roles2 = ColumnRoles.from_json(roles.to_json())
        roles2.features = roles2.features[:3]
        roles2.meta = roles.meta + roles.features[3:]
        ws.set_sem_roles(main_id, roles2)
        self.assertEqual(ws.load_sem(main_id).features, roles.features[:3])

    def test_tem_datasets(self):
        ws = self.ws
        sid = ws.add_source(self.data)
        ws.scan_source(sid)
        fid = int(ws.files("tem_csv")["id"].iloc[0])
        path = ws.files("tem_csv")["path"].iloc[0]
        mapping = sniff_tem_csv(path).mapping
        long = load_tem_csv(path, mapping)
        tid = ws.create_tem_dataset("TEM A", long, long.attrs["structures"], origin="file", file_id=fid,
                                    mapping=mapping)
        back = ws.tem_values(tid)
        # D-42: the stored rows carry DATASET ('' for a file without the column)
        self.assertEqual(list(back.columns), ["LOTID", "WAFERID", "XINDEX", "YINDEX", "STRUCTURE", "ORD", "TEM",
                                              "DATASET"])
        self.assertEqual(set(back["DATASET"]), {""})
        pd.testing.assert_frame_equal(back.drop(columns="DATASET").reset_index(drop=True), long.reset_index(drop=True),
                                      check_dtype=False)
        info = ws.tem_datasets().set_index("id").loc[tid]
        self.assertEqual(info["structures"], ["T1", "T2", "T3", "T4", "T5", "T6"])
        self.assertEqual(info["n_values"], len(long))
        self.assertEqual(info["n_wafers"], 2)
        self.assertEqual(info["path"], path)
        with self.assertRaises(WorkspaceError):
            ws.create_tem_dataset("TEM A", long, ["T1"])
        manual = pd.DataFrame({"LOTID": ["L"], "WAFERID": ["W"], "XINDEX": [1], "YINDEX": [2], "STRUCTURE": ["S1"],
                               "TEM": [3.5]})
        mid = ws.create_tem_dataset("hand", manual, ["S1", "S2"])
        ws.replace_tem_values(mid, pd.concat([manual, manual.assign(STRUCTURE="S2", TEM=4.0)]))
        self.assertEqual(ws.tem_values(mid)["ORD"].tolist(), [0, 1])
        ws.replace_tem_values(mid, manual, structures=["S0", "S1"])
        self.assertEqual(ws.tem_values(mid)["ORD"].tolist(), [1])
        ws.rename_tem_dataset(mid, "hand 2")
        with self.assertRaises(WorkspaceError):
            ws.rename_tem_dataset(mid, "TEM A")
        ws.delete_tem_dataset(mid)
        self.assertEqual(ws.tem_datasets()["name"].tolist(), ["TEM A"])
        for call in (lambda: ws.tem_values(999), lambda: ws.delete_tem_dataset(999),
                     lambda: ws.rename_tem_dataset(999, "x"), lambda: ws.replace_tem_values(999, manual)):
            with self.assertRaises(WorkspaceError):
                call()

    def test_alignments(self):
        ws = self.ws
        sid = ws.add_source(self.data)
        ws.scan_source(sid)
        did = int(ws.sem_datasets()["id"].iloc[0])
        tid = ws.create_tem_dataset("t", self.tem, ["T1", "T2", "T3", "T4", "T5", "T6"])
        spec = AlignmentSpec("series", "row", 0, True, 1)
        ws.save_alignment(tid, did, "Gabc", spec, score={"r2": 0.9, "bad": float("nan")}, source="auto")
        ws.save_alignment(tid, did, "Gabc", AlignmentSpec(), wafer=("LOT01", "W02"))
        ws.save_alignment(tid, did, "Gabc", spec)  # replaces
        defaults, overrides = ws.alignments(tid, did)
        self.assertEqual(defaults, {"Gabc": spec})
        self.assertEqual(overrides, {("LOT01", "W02"): {"Gabc": AlignmentSpec()}})
        ws.delete_alignment(tid, did, "Gabc", wafer=("LOT01", "W02"))
        self.assertEqual(ws.alignments(tid, did)[1], {})
        with self.assertRaises(WorkspaceError):
            ws.save_alignment(999, did, "G", spec)
        with self.assertRaises(WorkspaceError):
            ws.alignments(tid, 999)
        with self.assertRaises(WorkspaceError):
            ws.save_alignment(tid, did, "G", spec, source="robot")
        ws.delete_tem_dataset(tid)  # cascades
        self.assertEqual(ws._conn().execute("SELECT COUNT(*) FROM alignment").fetchone()[0], 0)

    def test_bad_ids(self):
        ws = self.ws
        for call in (lambda: ws.load_sem(5), lambda: ws.summarise_sem(5), lambda: ws.wafers(5),
                     lambda: ws.remove_source(5), lambda: ws.scan_source(5),
                     lambda: ws.set_sem_roles(5, ColumnRoles("a", "b", "c", "d"))):
            with self.assertRaises(WorkspaceError):
                call()

    def test_remove_source_cascades(self):
        ws = self.ws
        sid = ws.add_source(self.data)
        ws.scan_source(sid)
        ws.remove_source(sid)
        self.assertEqual(len(ws.files()), 0)
        self.assertEqual(len(ws.sem_datasets()), 0)
        self.assertEqual(len(ws.image_folders()), 0)
        self.assertEqual(list(ws.files().columns)[:3], ["id", "source_id", "path"])

    def test_two_threads_scan_and_read(self):
        ws = self.ws
        sid = ws.add_source(self.data)
        sid2 = ws.add_source(os.path.join(self.dir, "data2"))
        build_tree(os.path.join(self.dir, "data2"))
        errors = []
        reads = []
        done = threading.Event()

        def scanner():
            try:
                for _ in range(3):
                    ws.scan_source(sid)
                    ws.scan_source(sid2)
                ds = ws.sem_datasets()
                for i in ds["id"]:
                    ws.summarise_sem(int(i))
            except Exception as e:  # noqa
                errors.append(repr(e))
            finally:
                ws.close()
                done.set()

        def reader():
            try:
                while not done.is_set():
                    reads.append(len(ws.files()))
                    ws.sem_datasets()
                    ws.images()
                    ws.wafers()
                tid = ws.create_tem_dataset("from reader", self.tem, ["T1", "T2", "T3", "T4", "T5", "T6"])
                reads.append(len(ws.tem_values(tid)))
            except Exception as e:  # noqa
                errors.append(repr(e))
            finally:
                ws.close()

        threads = [threading.Thread(target=scanner), threading.Thread(target=reader)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(60)
        self.assertEqual(errors, [])
        self.assertGreater(len(reads), 1)
        self.assertEqual(len(ws.files()), 20)
        self.assertEqual(int(ws.sem_datasets()["n_rows"].notna().sum()), 4)


if __name__ == "__main__":
    unittest.main()
