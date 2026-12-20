"""W12-data-derived-path (E-620): `Workspace.image_file` gives a picklable `ImageFile` whose call equals `read_channel` bit for
bit (Internal, a Topography file, sumExternal; crop 0 and 6), on qa's 8-bit `fsw_recipe` and 16-bit `fsw_recipe_16bit`
(read only: one workspace each, scanned with sum_external). A missing or stale SumEx file is a DataError sentence, never a
recompute; the reference pickles small."""
import os
import pickle
import shutil
import tempfile
import unittest

import numpy as np

from semlab.data import DataError, ImageFile, SUM_EXTERNAL, Workspace
from tests.data import synth

load_tests = synth.prefetching("fsw_recipe", "fsw_recipe_16bit")       # the trees below are written by child processes at once


class ImageFileTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix="semlab_imgfile_")
        cls.w = {}
        for bits, preset in ((8, "fsw_recipe"), (16, "fsw_recipe_16bit")):
            root, _p = synth.fixture_tree(preset)
            ws = Workspace(os.path.join(cls.dir, "ws%d" % bits))
            ws.scan_source(ws.add_source(os.path.join(root, "fsw_recipe")), sum_external=True)
            ds = ws.sem_datasets()
            ids = dict(zip(ds["name"], (int(x) for x in ds["id"])))
            ws.summarise_sem(ids["LOT11_W01"])           # links the csv's image folders
            ws.build_sum_external(dataset_id=ids["LOT11_W01"])
            sites = [s for s in range(1, 9) if ws.site_channels(s, dataset_id=ids["LOT11_W01"]).query(
                "channel == 'sumExternal'")["available"].any()]
            cls.sites = sites
            cls.w[bits] = (ws, ids["LOT11_W01"])

    @classmethod
    def tearDownClass(cls):
        for ws, _ in cls.w.values():
            ws.close()
        shutil.rmtree(cls.dir, ignore_errors=True)

    def test_the_lazy_read_equals_read_channel_bit_for_bit(self):
        for bits in (8, 16):
            ws, did = self.w[bits]
            chans = ws.image_channels(dataset_id=did)
            self.assertIn(SUM_EXTERNAL, chans)
            for ch in ("Internal", "topo1", SUM_EXTERNAL):
                for crop in (0, 6):
                    ref = ws.read_channel(self.sites[0], ch, dataset_id=did, crop_bottom=crop)
                    f = ws.image_file(self.sites[0], ch, dataset_id=did, crop_bottom=crop)
                    self.assertIsInstance(f, ImageFile)
                    got = pickle.loads(pickle.dumps(f))()
                    self.assertEqual(got.dtype, np.float32)
                    self.assertEqual(got.shape, ref.shape, (bits, ch, crop))
                    self.assertTrue(got.flags["C_CONTIGUOUS"])
                    self.assertEqual(got.tobytes(), ref.tobytes(), (bits, ch, crop))
            w, h = ws.image_file(self.sites[0], SUM_EXTERNAL, dataset_id=did).size()
            self.assertEqual((h, w), ws.read_channel(self.sites[0], SUM_EXTERNAL, dataset_id=did).shape)

    def test_the_reference_pickles_small_and_names_the_derived_file(self):
        ws, did = self.w[8]
        f = ws.image_file(self.sites[0], SUM_EXTERNAL, dataset_id=did, crop_bottom=4)
        self.assertLess(len(pickle.dumps(f)), 400)
        self.assertTrue(os.path.basename(f.path).startswith("SumEx_Site_%d" % self.sites[0]))
        self.assertTrue(f.path.startswith(ws.cache_dir))
        self.assertEqual(f, pickle.loads(pickle.dumps(f)))
        g = ws.image_file(self.sites[0], "Internal", dataset_id=did)
        self.assertLess(len(pickle.dumps(g)), 400)

    def test_a_missing_derived_file_is_a_sentence_and_nothing_is_recomputed(self):
        ws, did = self.w[8]
        f = ws.image_file(self.sites[-1], SUM_EXTERNAL, dataset_id=did)
        keep = f.path + ".away"
        os.replace(f.path, keep)
        try:
            with self.assertRaises(DataError) as c:        # the file taken away after the reference was made
                f()
            self.assertIn("sumExternal", str(c.exception))
            with self.assertRaises(DataError) as c:        # the reference asked for now
                ws.image_file(self.sites[-1], SUM_EXTERNAL, dataset_id=did)
            self.assertIn("build_sum_external", str(c.exception))
            self.assertFalse(os.path.exists(f.path))
        finally:
            os.replace(keep, f.path)
        self.assertEqual(ws.image_file(self.sites[-1], SUM_EXTERNAL, dataset_id=did).path, f.path)

    def test_a_stale_file_is_refused_not_read(self):
        """A Topography file that changed moves the key: the old SumEx file is not the one asked for."""
        ws, did = self.w[16]
        files = ws._site_files(self.sites[0], dataset_id=did)
        topo = [str(p) for c, p in zip(files["channel"], files["path"]) if str(c).lower() == "topo1"][0]
        with open(topo, "rb") as fh:
            raw = fh.read()
        st = os.stat(topo)
        try:
            os.utime(topo, ns=(st.st_atime_ns, st.st_mtime_ns + 5_000_000_000))
            with self.assertRaises(DataError) as c:
                ws.image_file(self.sites[0], SUM_EXTERNAL, dataset_id=did)
            self.assertIn("changed", str(c.exception))
        finally:
            os.utime(topo, ns=(st.st_atime_ns, st.st_mtime_ns))
        ws.image_file(self.sites[0], SUM_EXTERNAL, dataset_id=did)()

    def test_refusals_are_read_channels(self):
        ws, did = self.w[8]
        for ch, site in (("NoSuchChannel", self.sites[0]), (SUM_EXTERNAL, 9999)):
            with self.assertRaises(DataError) as a:
                ws.read_channel(site, ch, dataset_id=did)
            with self.assertRaises(DataError) as b:
                ws.image_file(site, ch, dataset_id=did)
            self.assertEqual(str(a.exception), str(b.exception))
        with self.assertRaises(DataError) as c:
            ws.image_file(self.sites[0], SUM_EXTERNAL, dataset_id=did, crop_bottom=10 ** 6)()
        self.assertIn("Cropping", str(c.exception))


if __name__ == "__main__":
    unittest.main()
