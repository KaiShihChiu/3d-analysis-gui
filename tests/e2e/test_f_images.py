"""Acceptance F: images (docs/spec/acceptance.md)."""
import os
import unittest

import numpy as np
import pandas as pd

from tests.e2e import _support as S

DATA = "semlab.data"
ML = "semlab.ml"


def listing(folder):
    out = {}
    for d, _, files in os.walk(folder):
        for f in files:
            p = os.path.join(d, f)
            out[p] = os.stat(p).st_mtime_ns
    return out


class ImagesTest(unittest.TestCase):

    def test_F1_thumbnails_made_once_and_cached(self):
        data = S.need(DATA, "make_thumbnail")
        root, truth = S.fixture("small")
        cache = os.path.join(S.tmpdir(), "thumbs")
        os.makedirs(cache)
        paths = [os.path.join(root, f["path"]) for f in truth["images"]["files"]]
        first = [data.make_thumbnail(p, 64, cache) for p in paths]
        self.assertEqual(len(set(first)), len(paths))
        self.assertTrue(all(os.path.isfile(p) for p in first))
        before = listing(cache)
        second = [data.make_thumbnail(p, 64, cache) for p in paths]
        self.assertEqual(first, second)
        self.assertEqual(listing(cache), before, "the second pass wrote files")
        print("\n  %d thumbnails, second pass wrote none" % len(first))

    def _real_internal(self, ml):
        root, truth = S.fixture("real")
        internal = [f for f in truth["images"]["files"] if f["channel"] == "internal"]
        broken = os.path.join(root, truth["awkward"]["broken_tiff"]["path"])
        cfg = ml.ImageFeatureConfig(crop_bottom=truth["images"]["data_bar_rows"])
        res = ml.extract_image_features([os.path.join(root, f["path"]) for f in internal] + [broken], cfg)
        return root, truth, internal, broken, res

    def test_F2_image_features_of_real(self):
        ml = S.need(ML, "ImageFeatureConfig", "extract_image_features", "STAT_NAMES")
        root, truth, internal, broken, res = self._real_internal(ml)
        self.assertEqual(len(res.features), len(internal))
        want = list(ml.STAT_NAMES) + ["pc%d" % i for i in range(1, 9)]
        for c in want:
            self.assertIn(c, res.features.columns)
        self.assertFalse(res.features[want].isna().any().any())
        self.assertEqual(list(res.failed), [broken])
        print("\n  %d internal images, %d columns, failed %s" % (len(res.features), len(res.columns),
                                                                   [os.path.basename(p) for p in res.failed]))

    def test_F3_image_features_join_the_model_table(self):
        data = S.need(DATA, "build_model_table", "join_site_features")
        ml = S.need(ML, "ImageFeatureConfig", "extract_image_features", "site_feature_table", "run_validation",
                    "ValidationConfig")
        root, truth, internal, broken, res = self._real_internal(ml)
        index = pd.DataFrame({"path": [os.path.join(root, f["path"]) for f in internal],
                              "LOTID": [f["LOTID"] for f in internal],
                              "WAFERID": [f["WAFERID"] for f in internal],
                              "SITE": [f["SITE"] for f in internal],
                              "channel": [f["channel"] for f in internal]})
        sites = ml.site_feature_table(res.features, index)
        mt = S.model_table(data, root, truth, "grid_row_full")
        joined = data.join_site_features(mt.df, sites)
        img_cols = [c for c in sites.columns if c.startswith("IMG_")]
        self.assertTrue(img_cols)
        matched = joined[img_cols[0]].notna() & joined["GLR_FSW_L0"].notna()
        self.assertGreater(int(matched.sum()), 0, "no model row found its site's image features")
        out = ml.run_validation(joined, list(mt.features) + img_cols, ml.ValidationConfig(scheme="LODO"))
        self.assertTrue(np.isfinite(out.metrics["r2"]))
        print("\n  joined %d image columns onto %d rows (%d matched); LODO R2 %.3f" % (
            len(img_cols), len(joined), int(matched.sum()), out.metrics["r2"]))


if __name__ == "__main__":
    unittest.main()
