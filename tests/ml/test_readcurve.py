"""The curve the peaks of a pooled profile are read on (`semlab.ml.read_curve`; plan item W14-ml-read-curve), on qa's `fsw`
preset through test_fswlines' fixture (three csv, six sites, 30 lines and 20 gaps each).

Every peak a proposal reports (`line_peaks` for y, `x_gaps` for x) lies at a local maximum of the curve: y within
`Y_TOL_PX` of a sample that is one (the parabola's own bound is 0.5 px), x within `X_TOL_PX` (the x centre is the
middle of the bump's extent, not its vertex). The heights the peaks carry are the curve's values at those samples, to
rounding: the curve is the one the peaks were found on, not a look-alike.

Printed: `[read curve y]`, `[read curve x]`, `[read curve timing]`."""
import time
import unittest

import numpy as np

from semlab.ml import MlError, read_curve
from semlab.ml import fswlines as fl
from tests.ml import test_fswlines as tf
from tests.ml._budgets import check_budgets, quiet_baseline

Y_TOL_PX = 0.5 + 1e-9
X_TOL_PX = 1.5              # measured worst 1.03 px (seed 7, LOT10_W03 site 2): the extent's middle of a skewed bump
HEIGHT_TOL = 1e-9


def _local_maxima(c):
    i = np.arange(1, len(c) - 1)
    return i[(c[i] > c[i - 1]) & (c[i] >= c[i + 1])]


def _off_by(curve, centres, start):
    """Per centre the distance (px) to the nearest local maximum sample of the curve."""
    m = _local_maxima(curve)
    return np.array([float(np.abs(m - (c - start)).min()) for c in centres])


def _sites():
    for name, w in tf.wafers().items():
        for s in w.sites:
            yield name, s


class ReadCurveTest(unittest.TestCase):
    def test_y_peaks_are_maxima_of_the_curve(self):
        worst = 0.0
        rows = []
        for name, s in _sites():
            _p, gaps = fl.x_gaps(s.image, s.roi_x)
            yp, top, _n = fl.y_profile(s.image, gaps.centres, gaps.pitch_px, s.roi_y)
            for pol, prof in (("bright", yp), ("dark", -yp)):
                for smooth in (None, 0.0, 1.0, 3.0):
                    lp = fl.line_peaks(prof, pol, top, smooth)
                    self.assertTrue(lp.found, (name, s.site, pol, smooth))
                    cv = read_curve(prof, "y", pol, smooth)
                    self.assertEqual(cv.shape, (len(prof),))
                    self.assertTrue(np.isfinite(cv).all())
                    off = _off_by(cv, lp.centres, top)
                    worst = max(worst, float(off.max()))
                    self.assertLessEqual(float(off.max()), Y_TOL_PX, (name, s.site, pol, smooth))
                    idx = np.rint(lp.centres - top).astype(int)
                    self.assertLess(float(np.abs(cv[idx] - lp.heights).max()), HEIGHT_TOL, (name, s.site, pol, smooth))
                    rows.append(len(lp.centres))
        print("\n[read curve y] %d profiles (6 sites x bright/dark x smoothing None, 0, 1, 3 px), %d to %d peaks each: "
              "the farthest peak from a local maximum of the curve %.2f px (tolerance %.1f)" % (
                  len(rows), min(rows), max(rows), worst, Y_TOL_PX))

    def test_x_peaks_are_maxima_of_the_curve(self):
        worst, worst_given = 0.0, 0.0
        for name, s in _sites():
            prof, pk = fl.x_gaps(s.image, s.roi_x, "dark")
            self.assertTrue(pk.found)
            cv = read_curve(prof.x, "x", "dark")
            self.assertEqual(cv.shape, (len(prof.x),))
            self.assertTrue(np.isfinite(cv).all())
            off = _off_by(cv, pk.centres, pk.start)
            worst = max(worst, float(off.max()))
            self.assertLessEqual(float(off.max()), X_TOL_PX, (name, s.site))
            idx = np.rint(pk.centres - pk.start).astype(int)
            # the height is the curve at the maximum found, which may be a sample off the extent's middle
            m = _local_maxima(cv)
            near = np.array([m[np.abs(m - i).argmin()] for i in idx])
            self.assertLess(float(np.abs(cv[near] - pk.heights).max()), HEIGHT_TOL, (name, s.site))
            # the pitch given by hand (the x pitch of the job) smooths by a fifth of it
            _p2, pg = fl.x_gaps(s.image, s.roi_x, "dark", pitch=59.0)
            cg = read_curve(prof.x, "x", "dark", x_pitch=59.0)
            offg = _off_by(cg, pg.centres, pg.start)
            worst_given = max(worst_given, float(offg.max()))
            self.assertLessEqual(float(offg.max()), X_TOL_PX, (name, s.site, "pitch by hand"))
        print("\n[read curve x] 6 sites: the farthest gap from a local maximum of the curve %.2f px, with the pitch "
              "given 59 px %.2f px (tolerance %.1f)" % (worst, worst_given, X_TOL_PX))

    def test_a_dark_curve_is_the_turned_one(self):
        _n, s = next(_sites())
        _p, gaps = fl.x_gaps(s.image, s.roi_x)
        yp, _top, _c = fl.y_profile(s.image, gaps.centres, gaps.pitch_px, s.roi_y)
        a = read_curve(yp, "y", "bright")
        b = read_curve(-yp, "y", "dark")
        self.assertLess(float(np.abs(a - b).max()), 1e-9)
        self.assertTrue(float(a.max()) > 0)
        self.assertLess(float(np.abs(read_curve(yp)).max() - np.abs(a).max()), 1e-12)     # y bright is the default

    def test_no_peaks_no_curve_and_wrong_arguments(self):
        rng = np.random.RandomState(3)
        for prof in (np.zeros(500), np.full(500, 7.0), np.arange(500.0), np.ones(30), np.r_[np.sin(np.arange(500)), np.nan]):
            for d in ("x", "y"):
                cv = read_curve(prof, d)
                self.assertEqual(cv.shape, (len(prof),))
                if d == "y" or not np.isfinite(prof).any() or np.ptp(prof) == 0 or len(prof) < 60:
                    self.assertTrue(np.isnan(cv).all(), (d, prof[:3]))
        noise = read_curve(rng.randn(800), "y")
        self.assertEqual(noise.shape, (800,))
        for bad in (dict(direction="z"), dict(polarity="grey"), dict(smooth_px=7.0), dict(smooth_px=-1.0)):
            with self.assertRaises(MlError):
                read_curve(np.sin(np.arange(500) / 3.0), **bad)
        with self.assertRaises(MlError):
            read_curve(np.sin(np.arange(500) / 3.0), "x", x_pitch=2.0)
        p = np.sin(np.arange(500) / 3.0)
        keep = p.copy()
        read_curve(p, "y")
        self.assertTrue(np.array_equal(p, keep))

    def test_timing(self):
        rng = np.random.RandomState(5)
        t = np.arange(2000.0)
        prof = np.sin(2 * np.pi * t / 49.0) + 0.3 * rng.randn(2000) + t * 1e-3
        read_curve(prof, "y")
        base = [quiet_baseline()]
        t0 = time.perf_counter()
        for _ in range(20):
            read_curve(prof, "y")
        ty = (time.perf_counter() - t0) / 20.0
        t0 = time.perf_counter()
        for _ in range(20):
            read_curve(prof, "x", "bright")
        tx = (time.perf_counter() - t0) / 20.0
        base.append(quiet_baseline())
        print("\n[read curve timing] 2000 samples: y %.2f ms, x %.2f ms" % (ty * 1000, tx * 1000))
        check_budgets(self, [(ty, 0.02, "read_curve y, 2000 samples"), (tx, 0.02, "read_curve x, 2000 samples")], base)


if __name__ == "__main__":
    unittest.main()
