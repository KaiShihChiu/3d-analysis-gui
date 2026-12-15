import os
import shutil
import tempfile
import unittest

import numpy as np

from semlab.data import (DataError, ImageName, guess_wafer_from_path, load_image_array, make_thumbnail,
                         parse_image_name, to_display_image)
from tests.data import synth


class NameTest(unittest.TestCase):
    def test_names(self):
        self.assertEqual(parse_image_name("Internal_Site_12_.tiff"), ImageName("internal", 12))
        self.assertEqual(parse_image_name("internal_site_3.TIF"), ImageName("internal", 3))
        self.assertEqual(parse_image_name("Topography4_Site_7.tiff"), ImageName("topo4", 7))
        self.assertEqual(parse_image_name("TOPOGRAPHY1_SITE_7_.tif"), ImageName("topo1", 7))
        self.assertEqual(parse_image_name(os.path.join("a", "b", "Topography2_Site_1.tiff")), ImageName("topo2", 1))
        # D-16: any N after Topography, and every extension of IMAGE_EXTENSIONS
        self.assertEqual(parse_image_name("Topography5_Site_1.tiff"), ImageName("topo5", 1))
        self.assertEqual(parse_image_name("Internal_Site_1_.png"), ImageName("internal", 1))
        for bad in ("Internal_Site_x_.tiff", "Internal_Site_1_.txt", "broken.tiff", ""):
            self.assertIsNone(parse_image_name(bad), bad)

    def test_wafer_guess(self):
        known = [("LOT01", "W03"), ("LOT01", "W04"), ("LOT02", "W03"), ("LOT02", "W09")]
        self.assertEqual(guess_wafer_from_path("/root/lot01/W03/images", known), ("LOT01", "W03"))
        self.assertEqual(guess_wafer_from_path("C:\\data\\W04\\img", known), ("LOT01", "W04"))
        self.assertEqual(guess_wafer_from_path("/x/W09", known), ("LOT02", "W09"))
        self.assertIsNone(guess_wafer_from_path("/x/W03", known))  # W03 is in two lots
        self.assertIsNone(guess_wafer_from_path("/x/y", known))
        self.assertIsNone(guess_wafer_from_path("/x/W03x", known))


class ImageFileTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="semlab_img_")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_8bit_16bit_rgb(self):
        p8 = synth.tiny_tiff(os.path.join(self.dir, "Internal_Site_1_.tiff"))
        a = load_image_array(p8)
        self.assertEqual((a.dtype, a.shape), (np.float32, (12, 16)))
        self.assertEqual(a[0, 5], 5.0)
        p16 = synth.tiny_tiff(os.path.join(self.dir, "Topography1_Site_1.tiff"), mode="I;16")
        b = load_image_array(p16)
        self.assertEqual(b.dtype, np.float32)
        self.assertEqual(b.max(), float((16 * 12 - 1) * 100))
        prgb = synth.tiny_tiff(os.path.join(self.dir, "rgb.tiff"), mode="RGB")
        c = load_image_array(prgb)
        self.assertEqual(c.ndim, 2)
        self.assertAlmostEqual(float(c[0, 0]), 0.299 * 255, places=3)

    def test_crop_and_errors(self):
        p = synth.tiny_tiff(os.path.join(self.dir, "Internal_Site_1_.tiff"))
        self.assertEqual(load_image_array(p, crop_bottom=6).shape, (6, 16))
        with self.assertRaises(DataError):
            load_image_array(p, crop_bottom=12)
        broken = os.path.join(self.dir, "broken.tiff")
        with open(broken, "w") as fh:
            fh.write("not an image")
        with self.assertRaises(DataError):
            load_image_array(broken)
        with self.assertRaises(DataError):
            load_image_array(os.path.join(self.dir, "missing.tiff"))

    def test_display_and_thumbnail(self):
        arr = np.linspace(0, 1000, 200, dtype=np.float32).reshape(10, 20)
        img = to_display_image(arr)
        self.assertEqual((img.mode, img.size), ("L", (20, 10)))
        px = np.asarray(img)
        self.assertEqual((px.min(), px.max()), (0, 255))
        flat = to_display_image(np.ones((4, 4), dtype=np.float32))
        self.assertEqual(flat.mode, "L")
        p = synth.tiny_tiff(os.path.join(self.dir, "Internal_Site_1_.tiff"), size=(100, 40), mode="I;16")
        cache = os.path.join(self.dir, "thumbs")
        t = make_thumbnail(p, 32, cache)
        self.assertTrue(os.path.isfile(t))
        self.assertTrue(t.endswith(".png"))
        from PIL import Image
        with Image.open(t) as im:
            self.assertEqual(max(im.size), 32)
        mtime = os.path.getmtime(t)
        self.assertEqual(make_thumbnail(p, 32, cache), t)
        self.assertEqual(os.path.getmtime(t), mtime)
        self.assertNotEqual(make_thumbnail(p, 16, cache), t)
        self.assertEqual([f for f in os.listdir(cache) if f.endswith(".tmp")], [])


if __name__ == "__main__":
    unittest.main()
