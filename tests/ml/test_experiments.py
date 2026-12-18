import os
import shutil
import sqlite3
import tempfile
import threading
import unittest

import numpy as np
import pandas as pd

from semlab.ml import (ExperimentRecord, ExperimentStore, ImageFeatureConfig, ImageFeatureResult, MlError,
                       ValidationConfig, run_validation)
from tests.ml.frames import FEATURES, group_a_frame


class ExperimentStoreTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        df = group_a_frame()
        df["LOTID"] = df["LOTID"].str.replace("L", "0")      # '0001': must stay text when read back
        cls.df = df
        cls.result = run_validation(df, FEATURES, ValidationConfig(scheme="LOWO"))
        keys = df.iloc[cls.result.predictions["row"].to_numpy()]
        for c in ("LOTID", "WAFERID", "XINDEX", "YINDEX", "STRUCTURE", "SITE"):
            cls.result.predictions[c] = keys[c].to_numpy()      # what the UI adds before save

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="semlab_ml_exp_")
        self.db = os.path.join(self.root, "semlab.sqlite")

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def _data(self):
        return {"sem_dataset": {"id": 1, "name": "LOT1", "path": "x.csv", "size": 10, "mtime": 1.5},
                "tem_dataset": {"id": 2, "name": "tem", "n_values": 400}, "carearea_mode": "filter",
                "carearea": "LE500", "alignments": {"A": {"kind": "row"}}, "features_in": FEATURES,
                "image_feature_set": None, "n_rows": 432}

    def test_save_reopen_get(self):
        s1 = ExperimentStore(self.db, self.root)
        exp_id = s1.save("first", self.result, self._data(), notes="hello", tags=["a", "b,c"])
        s1.close()
        s2 = ExperimentStore(self.db, self.root)            # a second store object on the same file
        rec = s2.get(exp_id)
        self.assertIsInstance(rec, ExperimentRecord)
        self.assertEqual(rec.name, "first")
        self.assertEqual(rec.scheme, "LOWO")
        self.assertEqual(rec.config, self.result.config.to_dict())
        self.assertEqual(ValidationConfig.from_dict(rec.config), self.result.config)
        self.assertEqual(rec.data, self._data())
        self.assertAlmostEqual(rec.metrics["r2"], self.result.metrics["r2"], places=12)
        self.assertEqual(rec.model, self.result.final_model.to_dict())
        self.assertEqual([f["feature"] for f in rec.features], list(self.result.selection["feature"]))
        self.assertEqual(set(rec.versions), {"python", "numpy", "pandas", "scipy", "sklearn", "semlab"})
        self.assertEqual(rec.tags, ["a", "b c"])
        self.assertEqual(rec.notes, "hello")
        self.assertGreater(rec.duration_s, 0)
        print("\n[store] experiment %d: %s, R2 %.4f, %d features in record" %
              (rec.id, rec.scheme, rec.metrics["r2"], len(rec.features)))

        pred = s2.predictions(exp_id)
        self.assertEqual(list(pred.columns), list(self.result.predictions.columns))
        self.assertEqual(pred["LOTID"].iloc[0], self.result.predictions["LOTID"].iloc[0])
        self.assertTrue(pred["LOTID"].iloc[0].startswith("0"))
        np.testing.assert_allclose(pred["y_pred"].to_numpy(), self.result.predictions["y_pred"].to_numpy(),
                                   rtol=1e-12)
        folds = s2.folds(exp_id)
        self.assertEqual(list(folds.columns), list(self.result.folds.columns))
        self.assertEqual(list(folds["group"]), list(self.result.folds["group"]))
        self.assertTrue(os.path.isfile(os.path.join(self.root, "experiments", str(exp_id), "predictions.csv")))

        lst = s2.list()
        self.assertEqual(list(lst.columns), ["id", "name", "created_at", "scheme", "r2", "rmse", "mae", "n_rows",
                                             "n_groups", "n_features", "selection", "tags", "notes",
                                             "level", "cross_r2", "cross_rmse"])
        row = lst.iloc[0]
        self.assertEqual(row["n_rows"], 432)
        self.assertEqual(row["n_groups"], 6)
        self.assertEqual(row["n_features"], 2)
        self.assertEqual(row["selection"], "auto")

    def test_update_delete_unknown(self):
        s = ExperimentStore(self.db, self.root)
        a = s.save("a", self.result, {})
        b = s.save("b", self.result, {})
        s.update(a, name="renamed", notes="n", tags=["x"])
        rec = s.get(a)
        self.assertEqual((rec.name, rec.notes, rec.tags), ("renamed", "n", ["x"]))
        s.update(a, notes="only notes")
        self.assertEqual(s.get(a).name, "renamed")
        s.delete(b)
        self.assertFalse(os.path.exists(os.path.join(self.root, "experiments", str(b))))
        self.assertEqual(list(s.list()["id"]), [a])
        for call in (lambda: s.get(b), lambda: s.predictions(b), lambda: s.folds(b),
                     lambda: s.update(b, name="x"), lambda: s.delete(b), lambda: s.get(999)):
            with self.assertRaises(MlError):
                call()

    def test_empty_lists_and_only_own_tables(self):
        s = ExperimentStore(self.db, self.root)
        self.assertEqual(len(s.list()), 0)
        self.assertIn("r2", s.list().columns)
        self.assertEqual(len(s.image_feature_sets()), 0)
        con = sqlite3.connect(self.db)
        tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        mode = con.execute("PRAGMA journal_mode").fetchone()[0]
        con.close()
        self.assertEqual(tables, {"experiment", "image_feature_set", "combination_run", "experiment_group",
                                  "experiment_group_member"})
        self.assertEqual(len(s.combination_runs()), 0)
        self.assertEqual(mode.lower(), "wal")

    def test_connection_per_thread(self):
        s = ExperimentStore(self.db, self.root)
        ids, errors = [], []

        def work():
            try:
                ids.append(s.save("t", self.result, {}))
                s.get(ids[-1])
                s.close()
            except Exception as e:      # reported below
                errors.append(e)
        threads = [threading.Thread(target=work) for _ in range(3)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(errors, [])
        self.assertEqual(sorted(s.list()["id"]), sorted(ids))

    def test_artifacts_dir_given_as_experiments_folder(self):
        s = ExperimentStore(self.db, os.path.join(self.root, "experiments"))
        exp_id = s.save("a", self.result, {})
        self.assertTrue(os.path.isfile(os.path.join(self.root, "experiments", str(exp_id), "folds.csv")))
        self.assertFalse(os.path.exists(os.path.join(self.root, "experiments", "experiments")))
        self.assertTrue(os.path.isdir(os.path.join(self.root, "imgfeat")))

    def test_image_feature_sets(self):
        s = ExperimentStore(self.db, self.root)
        feats = pd.DataFrame({"path": ["C:/x/Internal_Site_1_.tiff", "C:/x/Internal_Site_2_.tiff"],
                              "mean": [0.4, 0.5], "pc1": [1.0, -1.0]})
        res = ImageFeatureResult(features=feats, columns=["mean", "pc1"], pca=None, failed={"bad.tiff": "x"})
        sid = s.save_image_features("imgfeat-01", res, ImageFeatureConfig())
        sets = s.image_feature_sets()
        self.assertEqual(list(sets.columns), ["id", "name", "created_at", "n_images", "n_columns"])
        self.assertEqual((sets.iloc[0]["n_images"], sets.iloc[0]["n_columns"]), (2, 2))
        back = ExperimentStore(self.db, self.root).load_image_features(sid)
        pd.testing.assert_frame_equal(back, feats)
        self.assertTrue(os.path.isfile(os.path.join(self.root, "imgfeat", "%d.csv" % sid)))
        s.delete_image_features(sid)
        self.assertFalse(os.path.exists(os.path.join(self.root, "imgfeat", "%d.csv" % sid)))
        with self.assertRaises(MlError):
            s.load_image_features(sid)

    def test_image_feature_set_reader(self):
        """E-192: one set's settings and info through a public reader (the Images tab read `_row`)."""
        s = ExperimentStore(self.db, self.root)
        feats = pd.DataFrame({"path": ["a.tiff", "b.tiff", "c.tiff"], "mean": [0.4, 0.5, 0.6],
                              "std": [0.1, 0.2, 0.3], "pc1": [1.0, 0.0, -1.0]})
        cfg = ImageFeatureConfig(pca_components=1, crop_bottom=12)
        res = ImageFeatureResult(features=feats, columns=["mean", "std", "pc1"], pca=None,
                                 failed={"bad.tiff": "unreadable"})
        sid = s.save_image_features("imgfeat-07", res, cfg)
        got = ExperimentStore(self.db, self.root).image_feature_set(sid)
        self.assertEqual(sorted(got), ["columns", "config", "created_at", "id", "info", "n_columns", "n_images",
                                       "name"])
        row = s.image_feature_sets().iloc[0]
        self.assertEqual((got["id"], got["name"], got["created_at"], got["n_images"], got["n_columns"]),
                         (sid, "imgfeat-07", str(row["created_at"]), 3, 3))
        self.assertEqual(got["columns"], ["mean", "std", "pc1"])
        self.assertEqual(got["config"], cfg.to_dict())
        self.assertEqual(got["info"], {"failed": {"bad.tiff": "unreadable"}, "n_failed": 1})
        with self.assertRaises(MlError):
            s.image_feature_set(sid + 1)


if __name__ == "__main__":
    unittest.main()
