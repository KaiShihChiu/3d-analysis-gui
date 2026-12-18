"""W11-data-sumex-file: reading a folder in writes each complete site's sumExternal as the image file
SumEx_Site_<N>.tiff (float32, in the workspace's derived folder), the same values read_channel gave before.

Small tiffs made here with Pillow, no dependence on qa's fixtures."""
import os
import shutil
import tempfile
import time
import unittest

import numpy as np
from PIL import Image

from semlab.data import SUM_EXTERNAL, Workspace, load_image_array, mean_of_images
from semlab.data import store as S

TOPO = ("Topography1", "Topography2", "Topography3", "Topography4")


def _save(path, arr):
    Image.fromarray(arr).save(path, format="TIFF")


def _site(folder, site, rng, size=24, bits=8, skip=None, internal=True):
    dt = np.uint8 if bits == 8 else np.uint16
    top = 255 if bits == 8 else 65535
    for k, name in enumerate(TOPO, 1):
        if k == skip:
            continue
        _save(os.path.join(folder, "%s_Site_%d.tiff" % (name, site)), rng.integers(0, top, (size, size)).astype(dt))
    if internal:
        _save(os.path.join(folder, "Internal_Site_%d.tiff" % site), rng.integers(0, top, (size, size)).astype(dt))


class _Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="semlab_sumex_")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.data = os.path.join(self.dir, "data")
        os.makedirs(self.data)
        self.ws = Workspace(os.path.join(self.dir, "ws"))
        self.addCleanup(self.ws.close)
        self.rng = np.random.default_rng(5)

    def tiffs(self):
        out = []
        for root, _d, files in os.walk(self.ws.cache_dir):
            out += [os.path.join(root, f) for f in files if f.startswith("SumEx_Site_")]
        return sorted(out)


    def npys(self):
        d = os.path.join(self.ws.cache_dir, S.DERIVED_FOLDER)
        return sorted(f for f in os.listdir(d) if f.endswith(".npy")) if os.path.isdir(d) else []


class ReadInTest(_Base):
    def test_every_complete_site_gets_its_file_equal_to_the_mean(self):
        for s in (1, 2, 4):
            _site(self.data, s, self.rng, bits=8 if s != 4 else 16)
        _site(self.data, 3, self.rng, skip=3)                    # lacks topo3
        sid = self.ws.add_source(self.data)
        # before: what read_channel gives (the mean of the four files, taken on the read) is the reference
        self.ws.scan_source(sid)
        before = {s: self.ws.read_channel(s, SUM_EXTERNAL, folder=self.data) for s in (1, 2, 4)}
        shutil.rmtree(os.path.join(self.ws.cache_dir, S.DERIVED_FOLDER))
        got = self.ws.scan_source(sid, sum_external=True).sum_external
        self.assertEqual((got["computed"], got["cached"], sorted(got["lacking"])), (3, 0, [self.data + "|3"]))
        names = sorted(os.path.basename(p) for p in self.tiffs())
        self.assertEqual(names, ["SumEx_Site_1.tiff", "SumEx_Site_2.tiff", "SumEx_Site_4.tiff"])
        ch = self.ws.site_channels(1, folder=self.data).set_index("channel")
        path = ch.loc[SUM_EXTERNAL, "path"]
        self.assertTrue(path.endswith("SumEx_Site_1.tiff") and os.path.isfile(path))
        self.assertTrue(path.startswith(self.ws.cache_dir))        # never beside the originals
        self.assertEqual((bool(ch.loc[SUM_EXTERNAL, "cached"]), bool(ch.loc[SUM_EXTERNAL, "available"])), (True, True))
        lack = self.ws.site_channels(3, folder=self.data).set_index("channel")
        self.assertEqual((lack.loc[SUM_EXTERNAL, "path"], lack.loc[SUM_EXTERNAL, "missing"]), ("", ["topo3"]))
        self.assertEqual(list(ch.index)[-1], SUM_EXTERNAL)
        for s in (1, 2, 4):
            now = self.ws.read_channel(s, SUM_EXTERNAL, folder=self.data)
            np.testing.assert_array_equal(now, before[s])
            tif = self.ws.site_channels(s, folder=self.data).set_index("channel").loc[SUM_EXTERNAL, "path"]
            back = load_image_array(tif)
            self.assertEqual(back.dtype, np.float32)
            np.testing.assert_array_equal(back, before[s])          # bit for bit
        self.assertEqual(self.ws.image_channels(folder=self.data)[-1], SUM_EXTERNAL)

    def test_reading_in_again_computes_nothing_and_a_changed_file_gives_a_new_one(self):
        _site(self.data, 1, self.rng)
        sid = self.ws.add_source(self.data)
        first = self.ws.scan_source(sid, sum_external=True).sum_external
        self.assertEqual((first["computed"], first["cached"]), (1, 0))
        t1 = self.tiffs()
        stamp = os.stat(t1[0]).st_mtime_ns
        again = self.ws.scan_source(sid, sum_external=True).sum_external
        self.assertEqual((again["computed"], again["cached"]), (0, 1))
        self.assertEqual((self.tiffs(), os.stat(t1[0]).st_mtime_ns), (t1, stamp))
        old = self.ws.read_channel(1, SUM_EXTERNAL, folder=self.data)
        p = os.path.join(self.data, "Topography2_Site_1.tiff")
        time.sleep(0.02)
        _save(p, np.full((24, 24), 200, np.uint8))
        third = self.ws.scan_source(sid, sum_external=True).sum_external
        self.assertEqual((third["computed"], third["cached"]), (1, 0))
        t2 = self.tiffs()
        self.assertEqual(len(t2), 1)                                 # a new file; the old key's is removed (W11 size)
        self.assertNotEqual(t2[0], t1[0])
        self.assertFalse(os.path.exists(os.path.dirname(t1[0])))
        new = self.ws.read_channel(1, SUM_EXTERNAL, folder=self.data)
        self.assertFalse(np.array_equal(old, new))
        path = self.ws.site_channels(1, folder=self.data).set_index("channel").loc[SUM_EXTERNAL, "path"]
        self.assertIn(path, t2)
        self.assertNotEqual(path, t1[0])
        np.testing.assert_array_equal(load_image_array(path), new)
        names = [os.path.basename(f) for f in self.ws._channel_paths(
            [(c, q) for c, q in zip(self.ws._site_files(1, folder=self.data)["channel"],
                                    self.ws._site_files(1, folder=self.data)["path"])], SUM_EXTERNAL, 1)]
        self.assertEqual(names, ["Topography%d_Site_1.tiff" % k for k in (1, 2, 3, 4)])   # signature: four files

    def test_the_plain_scan_writes_nothing_and_an_old_derived_npy_gets_its_file_on_read(self):
        _site(self.data, 1, self.rng)
        sid = self.ws.add_source(self.data)
        summary = self.ws.scan_source(sid)
        self.assertIsNone(summary.sum_external)
        self.assertEqual(self.tiffs(), [])
        arr = self.ws.read_channel(1, SUM_EXTERNAL, folder=self.data)   # a read writes its file too
        self.assertEqual(len(self.tiffs()), 1)
        self.assertEqual(self.npys(), [])                              # W11 size: no .npy is written any more
        os.remove(self.tiffs()[0])
        self.assertEqual(self.ws.site_channels(1, folder=self.data).set_index("channel").loc[SUM_EXTERNAL, "path"], "")
        np.testing.assert_array_equal(self.ws.read_channel(1, SUM_EXTERNAL, folder=self.data), arr)
        self.assertEqual(len(self.tiffs()), 1)

    def _four(self, site):
        return [os.path.join(self.data, "%s_Site_%d.tiff" % (n, site)) for n in TOPO]

    def test_a_workspace_of_before_npy_only_npy_and_tiff(self):
        """W11 size items 1: an old .npy without a tiff is read (values as before) and the tiff is written; with both
        the tiff is read; the .npy is removed once the tiff stands (the first read of that site)."""
        for s, bits in ((1, 8), (2, 16), (3, 8)):
            _site(self.data, s, self.rng, bits=bits)
        sid = self.ws.add_source(self.data)
        self.ws.scan_source(sid)
        want = {}
        for s in (1, 2, 3):
            paths = self.ws._sum_external_files(self.ws._site_files(s, folder=self.data), s)[0]
            want[s] = mean_of_images(paths)
            os.makedirs(os.path.join(self.ws.cache_dir, S.DERIVED_FOLDER), exist_ok=True)
            np.save(self.ws._derived_path(paths), want[s])             # what the code of before left
        self.assertEqual((len(self.npys()), self.tiffs()), (3, []))
        self.assertEqual(bool(self.ws.site_channels(1, folder=self.data).set_index("channel").loc[SUM_EXTERNAL, "cached"]),
                         True)
        # site 3 has both files
        paths3 = self.ws._sum_external_files(self.ws._site_files(3, folder=self.data), 3)[0]
        self.ws._keep_file(self.ws._sumex_path(paths3, 3), lambda fh: self.ws._save_sumex(fh, want[3]))
        for s in (1, 2, 3):
            np.testing.assert_array_equal(self.ws.read_channel(s, SUM_EXTERNAL, folder=self.data), want[s])
            self.assertEqual(self.ws.read_channel(s, SUM_EXTERNAL, folder=self.data).dtype, np.float32)
        self.assertEqual(self.npys(), [])                                # removed once the tiff stood
        self.assertEqual(len(self.tiffs()), 3)
        for s in (1, 2, 3):
            tif = self.ws.site_channels(s, folder=self.data).set_index("channel").loc[SUM_EXTERNAL, "path"]
            np.testing.assert_array_equal(load_image_array(tif), want[s])

    def test_the_file_is_compressed_lossless_and_a_data_file_is_never_removed(self):
        yy, xx = np.mgrid[0:200, 0:200]
        for bits, top in ((8, 255), (16, 65535)):
            folder = os.path.join(self.data, "b%d" % bits)
            os.makedirs(folder)
            rng = np.random.default_rng(bits)
            for k, name in enumerate(TOPO, 1):
                base = 0.3 + 0.4 * ((xx // 20) % 2)
                a = np.clip(np.rint(base * top + rng.normal(0, 3 * (1 if bits == 8 else 257), base.shape)), 0, top)
                _save(os.path.join(folder, "%s_Site_1.tiff" % name), a.astype(np.uint8 if bits == 8 else np.uint16))
            sid = self.ws.add_source(folder)
            self.ws.scan_source(sid, sum_external=True)
            want = mean_of_images([os.path.join(folder, "%s_Site_1.tiff" % n) for n in TOPO])
            got = self.ws.read_channel(1, SUM_EXTERNAL, folder=folder)
            np.testing.assert_array_equal(got, want)
            tif = self.ws.site_channels(1, folder=folder).set_index("channel").loc[SUM_EXTERNAL, "path"]
            with Image.open(tif) as im:
                self.assertEqual((im.mode, im.info.get("compression")), ("F", S.SUMEX_COMPRESSION))
            self.assertLess(os.path.getsize(tif), 200 * 200 * 4 * 0.9)      # smaller than the raw float32
            np.testing.assert_array_equal(load_image_array(tif), want)        # lossless, bit for bit
        self.assertEqual(self.npys(), [])
        for b in (8, 16):                                                    # the four data files still stand
            self.assertEqual(len([f for f in os.listdir(os.path.join(self.data, "b%d" % b)) if f.startswith("Topo")]), 4)

    def test_an_old_key_is_removed_when_a_topography_file_changes_and_a_failure_is_a_warning(self):
        _site(self.data, 1, self.rng)
        sid = self.ws.add_source(self.data)
        self.ws.scan_source(sid, sum_external=True)
        paths = self._four(1)
        old_key = S.derived_key(SUM_EXTERNAL, paths)
        old_tiff = self.ws._sumex_path(paths, 1)
        old_npy = self.ws._derived_path(paths)
        np.save(old_npy, np.zeros((24, 24), np.float32))                      # a leftover of before for the old key
        before = sorted(os.listdir(self.data))
        time.sleep(0.02)
        _save(paths[2], np.full((24, 24), 99, np.uint8))                      # topo3 changes: another key
        got = self.ws.build_sum_external(source_id=sid)
        self.assertEqual((got["computed"], got["warnings"]), (1, []))
        self.assertNotEqual(S.derived_key(SUM_EXTERNAL, paths), old_key)
        self.assertFalse(os.path.exists(old_tiff))
        self.assertFalse(os.path.exists(os.path.dirname(old_tiff)))
        self.assertFalse(os.path.exists(old_npy))
        self.assertEqual(len(self.tiffs()), 1)
        self.assertEqual(sorted(os.listdir(self.data)), before)               # nothing in the data folder touched
        # a failure to remove: a warning, the new file stands, no error
        old2, new_key = self.ws._sumex_path(paths, 1), S.derived_key(SUM_EXTERNAL, paths)
        time.sleep(0.02)
        _save(paths[0], np.full((24, 24), 7, np.uint8))
        real = os.remove

        def refuse(p, *a, **k):
            if os.path.basename(p) == "SumEx_Site_1.tiff" and new_key in p:
                raise PermissionError("held open")
            return real(p, *a, **k)
        S.os.remove = refuse
        try:
            got = self.ws.build_sum_external(source_id=sid)
        finally:
            S.os.remove = real
        self.assertEqual(got["computed"], 1)
        self.assertEqual(len(got["warnings"]), 1)
        self.assertIn("was not removed", got["warnings"][0])
        self.assertTrue(os.path.isfile(old2))                                 # still there, said
        np.testing.assert_array_equal(self.ws.read_channel(1, SUM_EXTERNAL, folder=self.data),
                                      mean_of_images(paths))

    def test_cancel_keeps_the_scan(self):
        for s in range(1, 6):
            _site(self.data, s, self.rng)
        sid = self.ws.add_source(self.data)
        calls = {"n": 0}

        def cancel():
            calls["n"] += 1
            return calls["n"] > 3
        summary = self.ws.scan_source(sid, cancel=cancel, sum_external=True)
        self.assertEqual(summary.by_kind.get("image"), 25)
        self.assertTrue(any("cancelled" in w for w in summary.warnings), summary.warnings)

    def test_a_data_file_of_our_name_is_not_a_channel(self):
        _site(self.data, 1, self.rng)
        _save(os.path.join(self.data, "SumEx_Site_1.tiff"), np.zeros((24, 24), np.uint8))
        sid = self.ws.add_source(self.data)
        summary = self.ws.scan_source(sid, sum_external=True)
        self.assertEqual(summary.by_kind.get("image_unmatched"), 1)
        self.assertEqual(summary.sum_external["computed"], 1)
        ch = self.ws.site_channels(1, folder=self.data)
        self.assertEqual(list(ch["channel"]).count(SUM_EXTERNAL), 1)
        self.assertTrue(ch.set_index("channel").loc[SUM_EXTERNAL, "path"].startswith(self.ws.cache_dir))


class CostTest(_Base):
    def test_600_sites(self):
        size = 224
        base = self.rng.integers(0, 255, (size, size)).astype(np.uint8)
        for s in range(1, 601):
            for k, name in enumerate(TOPO):
                _save(os.path.join(self.data, "%s_Site_%d.tiff" % (name, s)), np.roll(base, s + k, axis=0))
        sid = self.ws.add_source(self.data)
        self.ws.scan_source(sid)
        t0 = time.perf_counter()
        got = self.ws.build_sum_external(source_id=sid)
        took = time.perf_counter() - t0
        self.assertEqual((got["computed"], got["lacking"]), (600, {}))
        tiffs = self.tiffs()
        self.assertEqual(len(tiffs), 600)
        tif = sum(os.path.getsize(p) for p in tiffs)
        npy = sum(os.path.getsize(os.path.join(self.ws.cache_dir, S.DERIVED_FOLDER, f))
                  for f in os.listdir(os.path.join(self.ws.cache_dir, S.DERIVED_FOLDER)) if f.endswith(".npy"))
        t0 = time.perf_counter()
        again = self.ws.build_sum_external(source_id=sid)
        warm = time.perf_counter() - t0
        self.assertEqual((again["computed"], again["cached"]), (0, 600))
        np.testing.assert_array_equal(load_image_array(tiffs[0]).shape, (size, size))
        print("\n[W11 sumex] 600 sites of 4 x %d px 8-bit: written in %.1f s (%.0f ms a site), warm %.1f s; "
              "tiff %.1f MB + npy %.1f MB on disk" % (size, took, took / 0.6, warm, tif / 1e6, npy / 1e6))


if __name__ == "__main__":
    unittest.main()
