"""The csv job's memory does not grow with the number of sites (plan item W12-qa-probe, inbox E-614; decision D-60).

At the owner's scale (2000 x 2000 px, 90 sites) `tools/bench/probe_16bit_site.py` measures it in child processes (minutes,
GB of files). This pins the same thing in seconds: tiny simulated sites (6 gaps x 12 lines, 16-bit tiff on disk), seeded, the
job given every site's image as the reference `Workspace.image_file` makes (what `semlab/ui/siteimage.py` does), 4 sites
against 24: the peak of the job (tracemalloc, numpy's buffers included) must not grow with the sites. The same job on the
arrays read up front does grow, so the test can fail (if the references were read and kept it would).

No window, nothing started but this process.
"""
import gc
import os
import shutil
import tempfile
import tracemalloc
import unittest

import pandas as pd

from tests.e2e import _support as S

SEED = 5
SMALL, MANY = 4, 24
COLS, PAIRS = 6, 6


class FlatMemoryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        S.need("semlab.data", "Workspace")
        S.need("semlab.ml.csvjob", "apply_to_csv")
        from tools.bench import probe_16bit_site as probe
        cls.probe = probe
        cls.tmp = tempfile.mkdtemp(prefix="flatmem-")
        cls.addClassCleanup(shutil.rmtree, cls.tmp, True)
        cls.meta = probe.make(cls.tmp, MANY, seed=SEED, bits=16, shift_max=(4.0, 4.0), cols=COLS, pairs=PAIRS)
        cls.df = pd.read_csv(os.path.join(cls.tmp, "lot.csv"))
        from semlab.data import Workspace
        cls.ws = Workspace(os.path.join(cls.tmp, "ws"))
        cls.addClassCleanup(cls.ws.close)
        sid = cls.ws.add_source(os.path.join(cls.tmp, "images"))
        cls.ws.scan_source(sid, sum_external=True)
        for ch in ("internal", "sumex"):                 # the first run of a step pays for its imports: not in the peaks
            cls._warm = cls._peak(cls, 2, ch, False)

    def _peak(self, n, channel, arrays):
        """(peak bytes above the start, result) of the csv job on the first `n` sites."""
        from semlab.ml import csvjob as cj
        gc.collect()
        tracemalloc.start()
        try:
            name, imgs = self.probe.site_images(self.ws, os.path.join(self.tmp, "images"), n, channel,
                                                self.meta["data_bar_rows"], arrays)
            job = self.probe.job_of(self.df, self.meta, imgs, name, n)
            r = cj.apply_to_csv(job)
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        del imgs, job
        gc.collect()
        return peak, r

    def test_the_peak_does_not_grow_with_the_number_of_sites(self):
        for channel in ("internal", "sumex"):
            with self.subTest(channel=channel):
                p_small, r_small = self._peak(SMALL, channel, False)
                p_many, r_many = self._peak(MANY, channel, False)
                a_small, _ = self._peak(SMALL, channel, True)
                a_many, ra = self._peak(MANY, channel, True)
                print("[flat memory] %s: references %d sites %.1f MB, %d sites %.1f MB; arrays %.1f MB, %.1f MB" % (
                    channel, SMALL, p_small / 1e6, MANY, p_many / 1e6, a_small / 1e6, a_many / 1e6))
                for r in (r_small, r_many):
                    self.assertEqual(r.state, "done", r.reason)
                self.assertEqual(len(r_many.sites_done), MANY)
                self.assertEqual(r_many.sites_skipped, {})
                self.assertLess(p_many, 1.5 * p_small, "the peak grows with the sites: %.1f MB at %d, %.1f MB at %d" % (
                    p_small / 1e6, SMALL, p_many / 1e6, MANY))
                # the arrays way does grow (the test can fail), and gives the same features
                self.assertGreater(a_many, 2.0 * a_small, "the arrays way should grow: %.1f -> %.1f MB" % (
                    a_small / 1e6, a_many / 1e6))
                self.assertEqual(r_many.features.table.shape, ra.features.table.shape)


if __name__ == "__main__":
    unittest.main()
