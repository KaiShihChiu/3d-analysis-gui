"""W14-ml-grid-memory (E-645): the kind grid of `refine_positions` keeps no per-site buffer to the end of the call.

Before, every site kept its padded float32 image and an FFT cache until the call ended (9 GB at 90 sites of 2000 x 2000
with 625 positions). Now a site's padded image lives only inside the step that reads it, and the FFT caches of all sites
together are bounded by `_Matcher.CACHE_BYTES`. The numbers are the same whichever way the cache is kept."""
import gc
import unittest
import weakref
from unittest import mock

import numpy as np

from semlab.ml import refine as R


def _image(seed, n=6, pitch=24):
    y, x = np.mgrid[-pitch // 2:pitch // 2, -pitch // 2:pitch // 2].astype(np.float64)
    tile = 3000.0 * np.exp(-(x * x + y * y) / (2 * 3.0 ** 2)) + 1000.0
    rng = np.random.RandomState(seed)
    return (np.tile(tile, (n, n)) + rng.normal(0, 60, (n * pitch, n * pitch))).astype(np.uint16)


def _job(n_sites, lazy=True, n=6, pitch=24):
    gy, gx = np.mgrid[0:n, 0:n]
    lat = np.column_stack([gx.ravel() * float(pitch) + pitch / 2.0, gy.ravel() * float(pitch) + pitch / 2.0])
    sites = []
    for i in range(n_sites):
        st = lat + np.random.RandomState(i).uniform(-2, 2, lat.shape)
        img = (lambda i=i: _image(i, n, pitch)) if lazy else _image(i, n, pitch)
        sites.append(R.RefineSite(i, img, st, lat.copy(), np.arange(len(lat))))
    return R.RefineJob(sites, (float(pitch), float(pitch)))


def _same(a, b):
    for x, y in zip(a.sites, b.sites):
        for f in ("refined_px", "match", "found", "move_px"):
            if not np.array_equal(getattr(x, f), getattr(y, f), equal_nan=True):
                return False
    return np.array_equal(a.mean.image, b.mean.image) and a.settle_px == b.settle_px


class NoPerSiteBufferTest(unittest.TestCase):
    N = 8

    def test_padded_images_do_not_outlive_their_step(self):
        refs, live = [], []
        real = R._padded

        def spy(image, margin):
            gc.collect()
            live.append(sum(1 for r in refs if r() is not None))      # padded images still alive when one more is made
            out = real(image, margin)
            refs.append(weakref.ref(out))
            return out

        with mock.patch.object(R, "_padded", spy):
            R.refine_positions(_job(self.N))
        gc.collect()
        print("[refine memory padded] sites %d, padded images made %d, most alive at once beside a new one %d, alive "
              "after the call %d" % (self.N, len(refs), max(live), sum(1 for r in refs if r() is not None)))
        self.assertGreaterEqual(len(refs), 2 * self.N)               # one per site per pass: the test saw them
        self.assertLessEqual(max(live), 1)                           # per-site buffers kept would give N - 1 here
        self.assertEqual(sum(1 for r in refs if r() is not None), 0)

    def test_fft_caches_of_all_sites_stay_within_the_budget(self):
        made = []
        real_init = R._Matcher.__init__

        def spy(self, *a, **k):
            real_init(self, *a, **k)
            made.append(self)

        one = None
        with mock.patch.object(R._Matcher, "__init__", spy):
            R.refine_positions(_job(1, lazy=False))
        one = made[0].cache_bytes()
        del made[:]
        budget = int(2.5 * one)                                     # room for two sites' caches, not eight
        with mock.patch.object(R._Matcher, "CACHE_BYTES", budget), mock.patch.object(R._Matcher, "__init__", spy):
            R.refine_positions(_job(self.N))
        caches = {}
        for m in made:
            caches[id(m.cache)] = m.cache
        held = sum(sum(a.nbytes for a in v) for c in caches.values() for v in c.values())
        sites_cached = sum(1 for c in caches.values() if c)
        print("[refine memory cache] one site %d bytes, budget %d, %d of %d sites cached, %d bytes held" % (
            one, budget, sites_cached, self.N, held))
        self.assertLessEqual(sites_cached, 2)
        self.assertLessEqual(held, budget)
        self.assertGreater(sites_cached, 0)                          # the budget is used: a small job stays fast

    def test_results_do_not_depend_on_what_is_cached(self):
        job = _job(5)
        with mock.patch.object(R._Matcher, "CACHE_BYTES", 0):
            none = R.refine_positions(job)
        with mock.patch.object(R._Matcher, "CACHE_BYTES", 10 ** 12):
            allkept = R.refine_positions(job)
        n_found = sum(int(s.found.sum()) for s in none.sites)
        print("[refine memory same] 5 sites, %d positions found, cache none vs all: identical %s" % (
            n_found, _same(none, allkept)))
        self.assertGreater(n_found, 5 * 30)
        self.assertTrue(_same(none, allkept))


if __name__ == "__main__":
    unittest.main()
