import math
import multiprocessing
import os
import shutil
import tempfile
import unittest
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd
from PIL import Image

from semlab.ml import (STAT_NAMES, ImageFeatureConfig, MlError, assemble_image_features,
                       extract_image_features, fit_pca, image_stats, image_vector, site_feature_table)


def _pattern(h=64, w=64, pitch=8.0, rough=0.0, seed=0):
    rng = np.random.RandomState(seed)
    x = np.arange(w)[None, :] + rough * rng.normal(size=(h, 1))
    img = 0.5 + 0.4 * np.sin(2 * np.pi * x / pitch) + 0.05 * rng.normal(size=(h, w))
    return np.clip(img, 0, 1)


class ImageFeatureTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="semlab_ml_img_")
        cls.paths = []
        for k in range(6):
            img = _pattern(pitch=6.0 + k, rough=0.5 * k, seed=k)
            p = os.path.join(cls.tmp, "Internal_Site_%d_.tiff" % (k + 1))
            Image.fromarray((img * 255).astype(np.uint8)).save(p)
            cls.paths.append(p)
        base = _pattern(pitch=7.0, seed=42)
        cls.p8 = os.path.join(cls.tmp, "eight.tiff")
        Image.fromarray((base * 255).round().astype(np.uint8)).save(cls.p8)
        cls.p16 = os.path.join(cls.tmp, "sixteen.tiff")
        Image.fromarray((base * 65535).round().astype(np.uint16)).save(cls.p16)
        cls.flat = os.path.join(cls.tmp, "flat.tiff")
        Image.fromarray(np.full((32, 40), 77, dtype=np.uint8)).save(cls.flat)
        cls.rgb = os.path.join(cls.tmp, "rgb.tiff")
        Image.fromarray(np.dstack([(base * 255).astype(np.uint8)] * 3)).save(cls.rgb)
        barred = (base * 255).round().astype(np.uint8)
        barred = np.vstack([barred, np.full((6, barred.shape[1]), 255, dtype=np.uint8)])
        cls.barred = os.path.join(cls.tmp, "barred.tiff")
        Image.fromarray(barred).save(cls.barred)
        cls.broken = os.path.join(cls.tmp, "broken.tiff")
        with open(cls.broken, "w") as fh:
            fh.write("not an image")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_16bit_is_read_as_16bit(self):
        with Image.open(self.p16) as im:
            self.assertTrue(im.mode.startswith("I"))

    def test_stats_keys_and_finite(self):
        cfg = ImageFeatureConfig()
        for p in (self.p8, self.p16, self.flat, self.rgb):
            s = image_stats(p, cfg)
            self.assertEqual(tuple(s.keys()), STAT_NAMES, p)
            for k, v in s.items():
                self.assertIsInstance(v, float)
                self.assertTrue(math.isfinite(v), "%s %s %r" % (os.path.basename(p), k, v))
        bands = [image_stats(self.p8, cfg)["fft_b%d" % i] for i in range(8)]
        self.assertAlmostEqual(sum(bands), 1.0, places=9)
        flat = image_stats(self.flat, cfg)
        self.assertEqual(flat["std"], 0.0)
        self.assertEqual(flat["glcm_contrast"], 0.0)

    def test_8_and_16_bit_agree(self):
        cfg = ImageFeatureConfig()
        a, b = image_stats(self.p8, cfg), image_stats(self.p16, cfg)
        for k in STAT_NAMES:
            self.assertAlmostEqual(a[k], b[k], delta=0.02 * max(1.0, abs(a[k])), msg=k)
        c = image_stats(self.rgb, cfg)
        self.assertAlmostEqual(a["mean"], c["mean"], delta=0.01)

    def test_crop_bottom_removes_the_bar(self):
        plain = image_stats(self.p8, ImageFeatureConfig())
        cropped = image_stats(self.barred, ImageFeatureConfig(crop_bottom=6))
        uncropped = image_stats(self.barred, ImageFeatureConfig())
        for k in STAT_NAMES:
            self.assertAlmostEqual(plain[k], cropped[k], places=9, msg=k)
        self.assertNotAlmostEqual(plain["p95"] + plain["mean"], uncropped["p95"] + uncropped["mean"], places=3)
        with self.assertRaises(MlError):
            image_stats(self.flat, ImageFeatureConfig(crop_bottom=32))

    def test_vector(self):
        v = image_vector(self.p16, ImageFeatureConfig(thumb_size=16))
        self.assertEqual(v.dtype, np.float32)
        self.assertEqual(v.shape, (256,))
        self.assertTrue(np.isfinite(v).all())
        self.assertGreaterEqual(float(v.min()), 0.0)
        self.assertLessEqual(float(v.max()), 1.0)

    def test_unreadable_raises(self):
        with self.assertRaises(MlError):
            image_stats(self.broken, ImageFeatureConfig())
        with self.assertRaises(MlError):
            image_vector(os.path.join(self.tmp, "absent.tiff"), ImageFeatureConfig())

    def test_fit_pca(self):
        cfg = ImageFeatureConfig(thumb_size=16)
        V = np.vstack([image_vector(p, cfg) for p in self.paths])
        r = fit_pca(V, 8)
        self.assertEqual(r.scores.shape, (6, 5))
        self.assertEqual(r.components.shape, (5, 256))
        self.assertEqual(r.mean.shape, (256,))
        self.assertTrue(np.all(np.diff(r.explained_variance_ratio) <= 1e-12))
        one = fit_pca(V[:1], 8)
        self.assertEqual(one.scores.shape, (1, 0))
        self.assertEqual(fit_pca(V, 0).scores.shape, (6, 0))

    def test_extract_with_a_broken_file(self):
        cfg = ImageFeatureConfig(pca_components=3, thumb_size=16)
        seen = []
        res = extract_image_features(self.paths + [self.broken], cfg, progress=lambda f, m: seen.append(f))
        self.assertEqual(list(res.failed), [self.broken])
        self.assertEqual(len(res.features), 6)
        self.assertEqual(res.columns, list(STAT_NAMES) + ["pc1", "pc2", "pc3"])
        self.assertEqual(list(res.features.columns), ["path"] + res.columns)
        self.assertFalse(res.features[res.columns].isna().any().any())
        self.assertEqual(seen[-1], 1.0)

    def test_assemble_from_process_map_equals_reference(self):
        cfg = ImageFeatureConfig(pca_components=4, thumb_size=16)
        paths = self.paths + [self.broken]
        for k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
            os.environ[k] = "1"           # the BLAS thread rule (contracts 2.3): before the pool starts
        ctx = multiprocessing.get_context("spawn")
        with ProcessPoolExecutor(max_workers=2, mp_context=ctx) as pool:
            sf = [pool.submit(image_stats, p, cfg) for p in paths]
            vf = [pool.submit(image_vector, p, cfg) for p in paths]
            stats = [f.result() if f.exception() is None else None for f in sf]
            vectors = [f.result() if f.exception() is None else None for f in vf]
        self.assertIsInstance(sf[-1].exception(), MlError)
        got = assemble_image_features(paths, stats, vectors, cfg)
        ref = extract_image_features(paths, cfg)
        self.assertEqual(got.columns, ref.columns)
        self.assertEqual(list(got.failed), list(ref.failed))
        np.testing.assert_allclose(got.features[got.columns].to_numpy(), ref.features[ref.columns].to_numpy(),
                                   atol=1e-9)

    def test_stats_only_and_empty(self):
        res = extract_image_features(self.paths[:2], ImageFeatureConfig(pca_components=0))
        self.assertIsNone(res.pca)
        self.assertEqual(res.columns, list(STAT_NAMES))
        empty = extract_image_features([], ImageFeatureConfig())
        self.assertEqual(len(empty.features), 0)
        self.assertEqual(list(empty.features.columns), ["path"] + empty.columns)

    def test_config_round_trip(self):
        cfg = ImageFeatureConfig(stats=False, pca_components=3, thumb_size=32, crop_bottom=6, glcm_levels=8)
        self.assertEqual(ImageFeatureConfig.from_dict(cfg.to_dict()), cfg)

    def test_site_feature_table(self):
        feats = pd.DataFrame({"path": ["a", "b", "c", "d"], "mean": [1.0, 2.0, 3.0, 5.0],
                              "pc1": [0.1, 0.2, 0.3, 0.5]})
        index = pd.DataFrame({"path": ["a", "b", "c", "d"], "LOTID": ["L1"] * 4, "WAFERID": ["W1"] * 4,
                              "SITE": [1, 1, 2, 2], "channel": ["internal", "topo1", "internal", "internal"]})
        t = site_feature_table(feats, index)
        self.assertEqual(list(t.columns), ["LOTID", "WAFERID", "SITE", "IMG_internal_mean", "IMG_internal_pc1",
                                           "IMG_topo1_mean", "IMG_topo1_pc1"])
        self.assertEqual(list(t["SITE"]), [1, 2])
        self.assertEqual(t["SITE"].dtype, np.int64)
        self.assertAlmostEqual(t.loc[1, "IMG_internal_mean"], 4.0)     # two images of one site averaged
        self.assertTrue(np.isnan(t.loc[1, "IMG_topo1_mean"]))
        empty = site_feature_table(feats.iloc[:0], index)
        self.assertEqual(list(empty.columns), ["LOTID", "WAFERID", "SITE"])

    def test_site_feature_table_free_channel_names(self):
        # decision D-15: channels are whatever the image names give; nothing assumes internal/topo1..4
        feats = pd.DataFrame({"path": ["a", "b", "c", "d"], "mean": [1.0, 2.0, 3.0, 5.0]})
        index = pd.DataFrame({"path": ["a", "b", "c", "d"], "LOTID": ["L1"] * 4, "WAFERID": ["W1"] * 4,
                              "SITE": [1, 1, 2, 2], "channel": ["Topography3", "SE_low", "Topography3", "SE_low"]})
        t = site_feature_table(feats, index)
        self.assertEqual(list(t.columns), ["LOTID", "WAFERID", "SITE", "IMG_Topography3_mean", "IMG_SE_low_mean"])
        self.assertEqual(list(t["IMG_SE_low_mean"]), [2.0, 5.0])


if __name__ == "__main__":
    unittest.main()
