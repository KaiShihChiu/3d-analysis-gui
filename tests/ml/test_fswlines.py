"""Lines between bars (the owner's FSW structure; decision D-57; plan item W10-ml-fsw-lines), on qa's `fsw` preset.

Levels 1 and 2 (`semlab.ml.fswlines`: a polarity per axis, a ROI per projection, the csv's grid as a rigid comb, the
count check, the direction), level 3 of the kind `lines` (`refine_positions(RefineJob(kind="lines"))`, `semlab.ml.fswrefine`:
midline x, strip profile, mean line per kind, both point sets from one job) against the preset's truth (`fsw` key of
truth.json: `mid_x`, `peak_y`, `centre_y`, the kind, the wiped line, the ROIs, the flip).

The fixture is made once per process with qa's generator in a temporary folder (about 4 s); the chain is the product's:
`propose_lines` over both sites of a csv (ROIs from the truth, the direction decided by the score against GLR_FSW_L0),
then `refine_positions` over its level-2 points. The arithmetic is semlab.data.placement's.

Printed: `[fsw levels]`, `[fsw comb]`, `[fsw whole roi]`, `[fsw counts]`, `[fsw no roi]`, `[fsw direction]`, `[fsw shuffled]`,
`[fsw x]`, `[fsw peak]`, `[fsw centre]`, `[fsw centre ways]`, `[fsw wiped]`, `[fsw null]`, `[fsw bound]`, `[fsw point]`,
`[fsw timing]`."""
import os
import re
import shutil
import tempfile
import unittest

import numpy as np
import pandas as pd

from semlab.ml import Cancelled, MlError
from semlab.ml import fswlines as fl
from semlab.ml import fswrefine as fr
from semlab.ml import profiles as pf
from semlab.ml import refine as rf
from tests.ml._budgets import check_budgets, quiet_baseline

try:
    from PIL import Image
    from semlab.data import placement as P
    from tools.synth import images as synth_images
    from tools.synth import make_fixtures
except Exception as e:  # noqa: BLE001 - a half-written sibling may raise anything on import
    P = None
    _WHY = "needs semlab.data.placement, Pillow and tools.synth: %s" % e

CHECK = "GLR_FSW_L0"
NAMES = ("LOT10_W01", "LOT10_W02", "LOT10_W03")
PITCH = (59.0, 49.0)            # the profiles' pitches along x and y (a gap period; a pair)
# the brief's bounds (W10 part B point 3), per site
X_MAX, X_MEDIAN = 0.5, 0.15     # X_MAX bounds the 99th percentile of |error| per site; the single worst line of
X_ABS_MAX = 1.0                 # several thousand is noise's tail (0.52 seen on another seed) and gets this absolute bound
MEAN_MAX, MEDIAN_MAX, P95_MAX, WORST_MAX = 0.3, 0.5, 1.3, 5.0
# Lines a site leaves at level 2 (their y match is under MIN_MATCH, the null's 99th percentile: not an x failure) are
# Poisson-like, mean 0.74 a site. Measured over 22 seeds (7 9 59 61 88 4242 1-6 8 10-18), 132 sites: 0 lost on 63 sites,
# 1 on 47, 2 on 16, 3 on 5, 4 on 1 (seed 61, LOT10_W02 site 1); the six sites of a seed together 1 to 10, mean 4.5. A
# bound of 2 a site failed on 5 of the 22 seeds (3, 11, 13, 14, 61), so it was tighter than the method gives at this
# noise: 5 a site (the measured max 4; Poisson at 0.74 puts 6 or more at 5e-4 a site) and 12 over the six sites.
LOST_MAX = 5
LOST_ALL_MAX = 12
LOST_COLUMNS_MAX = 4            # ColumnsTest's shifted fixture (it was LOST_MAX + 2 when that was 2)
SEED = int(os.environ.get("SEMLAB_FSW_SEED", "7"))     # the fixture's seed: run the module on another one without editing it
_FIX = {}
_CACHE = {}


def fixture():
    """(root, truth['fsw']) of the fsw preset, made once a process."""
    if P is None:
        raise unittest.SkipTest(_WHY)
    if "fx" not in _FIX:
        tmp = tempfile.mkdtemp(prefix="semlab-ml-fsw-")
        root = os.path.join(tmp, "fx")
        truth = make_fixtures(root, preset="fsw", seed=SEED)
        _FIX["fx"] = (tmp, root, truth["fsw"])
    return _FIX["fx"][1], _FIX["fx"][2]


def tearDownModule():
    if "fx" in _FIX:
        shutil.rmtree(_FIX.pop("fx")[0], ignore_errors=True)


class Site(object):
    """One site of the truth: its image (data bar cut off), positions (csv row order) and truth arrays."""

    def __init__(self, root, entry, df, site):
        se = entry["sites"][str(site)]
        self.site = int(site)
        self.se = se
        self.srcrow = np.array(se["srcrow"])
        d = df.iloc[self.srcrow]
        self.xy = d[["WAFERXREL", "WAFERYREL"]].to_numpy(dtype=np.float64)
        self.feature = d[CHECK].to_numpy(dtype=np.float64)
        self.row = np.array(se["row"])
        self.col = np.array(se["col"])
        self.kind = np.array(se["kind"])
        self.frame = pd.DataFrame({"WAFERXREL": self.xy[:, 0], "WAFERYREL": self.xy[:, 1], "ROW": self.row,
                                   "COL": self.col})
        folder = os.path.join(root, *entry["image_folder"].split("/"))
        with Image.open(os.path.join(folder, synth_images.image_name("internal", self.site))) as img:
            arr = np.asarray(img).astype(np.float64)
        self.image = arr[:-synth_images.DATA_BAR_ROWS].astype(np.float32)
        self.size = (int(entry["image_size"][0]), int(entry["image_size"][1]))

        def f(k):
            return np.array([np.nan if v is None else v for v in se[k]], dtype=np.float64)

        self.mid, self.peak, self.centre = f("mid_x"), f("peak_y"), f("centre_y")
        self.wiped = np.isnan(self.peak)
        self.roi_x = tuple(se["roi_px"]["x_projection"])
        self.roi_y = tuple(se["roi_px"]["y_projection"])
        self.anchor = se["anchor"]["box_px"]


class Wafer(object):
    """One csv (one care area): its sites and the product's chain on them (`fit`: propose_lines; `result`: the
    refinement of the kind lines with the point `peak`)."""

    def __init__(self, name, entry, df, root, values=None, **job_kw):
        self.name, self.entry = name, entry
        self.sites = [Site(root, entry, df, s) for s in sorted(entry["sites"], key=int)]
        self.truth_flip = entry["flip"]
        self.arith = pf.arithmetic_of(P)
        self.job_kw = dict(job_kw)
        self.fit = None
        self.result = None

    def lines_job(self, values=True, roi=True, **kw):
        sites = []
        for i, s in enumerate(self.sites):
            v = s.feature if values is True else (None if values is None else values[i])
            sites.append(fl.LinesSite(s.site, s.image, s.frame, v, s.roi_x if roi else None, s.roi_y if roi else None))
        return fl.LinesJob(sites, tuple(self.entry["image_size"]), self.arith, check=CHECK, **kw)

    def propose(self, **kw):
        return fl.propose_lines(self.lines_job(**kw))

    def refine_job(self, fit, **kw):
        rsites = []
        for s, sf in zip(self.sites, fit.sites):
            csv_px = np.asarray(P.place(s.xy, fit.placement, s.size, P.site_centre(s.xy), sf.offset))
            rsites.append(rf.RefineSite(s.site, s.image, sf.grid_px, csv_px, s.srcrow, s.row))
        return rf.RefineJob(rsites, PITCH, matrix=fit.placement.matrix(), kind="lines", **kw)

    def refine(self, fit=None, **kw):
        fit = fit or self.fit
        return rf.refine_positions(self.refine_job(fit, **kw))


def wafers():
    root, truth = fixture()
    if "w" not in _CACHE:
        out = {}
        for name in NAMES:
            e = truth["csv"][name]
            df = pd.read_csv(os.path.join(root, *e["path"].split("/")))
            w = Wafer(name, e, df, root)
            w.fit = w.propose()
            w.result = w.refine()
            out[name] = w
        _CACHE["w"] = out
    return _CACHE["w"]


def stats(err):
    a = np.abs(err)
    return "mean %+.2f median %.2f p95 %.2f max %.2f" % (float(err.mean()), float(np.median(a)),
                                                         float(np.percentile(a, 95)), float(a.max()))


# ------------------------------------------------------------------------------------------------ levels 1 and 2

class LevelsTest(unittest.TestCase):
    def test_polarity_per_axis(self):
        """The csv's columns are the DARK gaps of the x profile and its rows the BRIGHT lines of the y profile: the x
        profile read bright gives the 21 bars, read dark the 20 gaps; the y profile of the gap columns gives 30 lines, two
        to a pitch at the truth's two spacings (each within 1.5 px: a skewed line's peak is not its centre)."""
        for name, w in wafers().items():
            for s in w.sites:
                _p, bars = fl.x_gaps(s.image, s.roi_x, "bright")
                _p, gaps = fl.x_gaps(s.image, s.roi_x, "dark")
                self.assertEqual((len(bars.centres), len(gaps.centres)), (21, 20), (name, s.site))
                yp, top, ncol = fl.y_profile(s.image, gaps.centres, gaps.pitch_px, s.roi_y)
                lp = fl.line_peaks(yp, "bright", top)
                self.assertTrue(lp.found and len(lp.centres) == 30, (name, s.site, lp.words))
                sp = lp.spacings_px
                near, far = float(np.median(sp[0::2])), float(np.median(sp[1::2]))
                self.assertLess(abs(near - 20.6), 1.5, (name, s.site, near))
                self.assertLess(abs(far - 28.4), 1.5, (name, s.site, far))
                dark_y = fl.line_peaks(yp, "dark", top)
                print("\n[fsw levels] %s site %d: %d bars (bright x), %d gaps (dark x), %d lines, spacings %.1f and %.1f "
                      "px; y read dark: %d peaks" % (name, s.site, len(bars.centres), len(gaps.centres),
                                                     len(lp.centres), near, far, len(dark_y.centres)))
                # the gaps' middles are the truth's gap columns' middles to a pixel
                mids = np.array([np.mean(g) for g in s.se["roi_px"]["y_gap_columns_px"]]) - 0.5
                self.assertLess(float(np.abs(gaps.centres - mids).max()), 2.5, (name, s.site))

    def test_whole_roi_against_the_gap_columns(self):
        """The bars (constant along y, 0.5 gray against a line's 0.1) dilute the whole ROI's y profile: its lines are 0.6
        of the gap columns' signal at the same noise. The whole profile still shows the lines on most sites but one
        finds 32 where the csv holds 30; the gap columns alone found 30 on every site."""
        counts, ratios = [], []
        for name, w in wafers().items():
            for s in w.sites:
                x0, _y0, x1, y1 = s.roi_x
                whole = s.image[:y1, x0:x1].mean(axis=1)
                lp_whole = fl.line_peaks(whole, "bright", 0)
                _p, gaps = fl.x_gaps(s.image, s.roi_x)
                yp, top, _n = fl.y_profile(s.image, gaps.centres, gaps.pitch_px, s.roi_y)
                lp = fl.line_peaks(yp, "bright", top)
                self.assertEqual(len(lp.centres), 30, (name, s.site))
                counts.append(len(lp_whole.centres))
                from scipy.ndimage import gaussian_filter1d

                def signal(p):
                    return float(gaussian_filter1d(p - gaussian_filter1d(p, 25), 1.5).std())

                ratios.append(signal(whole) / signal(yp))
        print("\n[fsw whole roi] lines found in the whole ROI's y profile per site: %s (the csv has 30); its line signal "
              "is %.2f to %.2f of the gap columns'" % (counts, min(ratios), max(ratios)))
        self.assertLess(max(ratios), 0.75)

    def test_rigid_comb_fits_one_way(self):
        """The csv's rows as one rigid comb: every tooth reaches its line (30 of 30), the comb moved by one line costs at
        least 10 more, also on the site whose csv is off by 13 px (LOT10_W01 site 1: the nearest line to a csv row is
        the other line of its pair), and each row lands on its own line of the truth (|mean peak_y of its row - the
        row's place| under 2 px)."""
        for name, w in wafers().items():
            for s, sf, combs in zip(w.sites, w.fit.sites, w.fit.combs):
                cy, cx = combs
                self.assertEqual((cy.on_peaks, cx.on_peaks), (30, 20), (name, s.site))
                ax = pf.csv_axes(s.frame)[1]
                u = ax.values
                _p, gaps = fl.x_gaps(s.image, s.roi_x)
                yp, top, _n = fl.y_profile(s.image, gaps.centres, gaps.pitch_px, s.roi_y)
                peaks = fl.line_peaks(yp, "bright", top).centres
                tau = fl._tau_of(u, cy.scale)
                t = cy.sign * cy.scale * (u - u.mean())
                best = fl._comb_costs(np.array([cy.offset]), t, peaks, tau)[0]
                moved = [fl._comb_costs(np.array([cy.offset + d]), t, peaks, tau)[0] for d in (-28.4, -20.6, 20.6, 28.4)]
                self.assertGreater(min(moved), best + 10.0, (name, s.site, best, moved))
                # each row on its own line: the truth's mean peak per image row (rows 0..29 from the top)
                truth_rows = np.array([np.mean(s.peak[(s.row == r) & ~s.wiped]) for r in range(30)])
                got = np.sort(cy.peak_of_row)
                self.assertLess(float(np.abs(got - truth_rows).max()), 2.0, (name, s.site))
                print("\n[fsw comb] %s site %d: %d of 30 rows, %d of 20 columns on peaks; cost %.2f, moved one line "
                      "%.2f at least; rows on their own line within %.2f px; csv shift %s px" % (
                          name, s.site, cy.on_peaks, cx.on_peaks, best, min(moved),
                          float(np.abs(got - truth_rows).max()), s.se["csv_shift_px"]))

    def test_counts_that_do_not_hold_are_said(self):
        """30 rows asked, 29 lines in the ROI (a y ROI that stops above the last line): said in the words, the comb is laid
        as it is, the row without a line is placed by the grid (W15: its point is the comb's own place, `measured` False,
        not a measured one; before W15 it was NaN)."""
        w = wafers()["LOT10_W01"]
        s = w.sites[0]
        last = float(np.max(s.peak[~s.wiped]))
        x0, y0, x1, y1 = s.roi_y
        cut = (x0, y0, x1, int(last - 12))
        job = w.lines_job(roi=True)
        sites = [fl.LinesSite(q.site, q.image, q.positions, q.values, q.roi_x, cut if q.site == s.site else q.roi_y)
                 for q in job.sites]
        fit = fl.propose_lines(fl.LinesJob(sites, job.image_size, job.arith, check=CHECK, sign_y=-1.0, sign_x=1.0))
        text = " ".join(fit.words)
        print("\n[fsw counts] %s" % [x for x in fit.words if "csv has" in x])
        self.assertFalse(fit.counts_ok)
        self.assertIn("the csv has 30 rows but the y profile of the ROI shows 29 lines", text)
        self.assertEqual(fit.sites[0].rows_on, 29)
        self.assertEqual(int(np.isnan(fit.sites[0].grid_px[:, 1]).sum()), 0)        # every position has a place ...
        self.assertEqual(int((~fit.measured[0]).sum()), 20)                         # ... 20 of them (one row) by the grid
        self.assertEqual(fit.grid_counts[0], (1, 0))
        self.assertFalse(fit.sites[0].ok)
        self.assertEqual(fit.sites[1].rows_on, 30)

    def test_no_roi_leaves_the_anchor_out(self):
        """Without a ROI (the whole image, the anchor pattern at its right side): the x profile holds the same 20 gaps (the
        anchor is bright, not a gap, not on the comb), the y projection reads the gap columns only, so the level-2 points
        are the ROI'd ones to 0.01 px and no gap or line lies in the anchor's box."""
        for name, w in wafers().items():
            fit = w.propose(roi=False)
            self.assertEqual(fit.direction.sign_y, w.fit.direction.sign_y)
            worst = 0.0
            for s, a, b in zip(w.sites, fit.sites, w.fit.sites):
                worst = max(worst, float(np.nanmax(np.abs(a.grid_px - b.grid_px))))
                x0, y0, x1, y1 = s.anchor
                inside = (a.grid_px[:, 0] >= x0) & (a.grid_px[:, 1] >= y0) & (a.grid_px[:, 1] < y1)
                self.assertFalse(inside.any(), (name, s.site))
                self.assertEqual((a.rows_on, a.cols_on), (30, 20), (name, s.site))
            print("\n[fsw no roi] %s: the whole image gives the ROI'd level-2 points to %.4f px; no point in the anchor"
                  % (name, worst))
            self.assertLess(worst, 0.01)


# ------------------------------------------------------------------------------------------------ the direction

class DirectionTest(unittest.TestCase):
    def test_flip_told_by_the_score(self):
        """The csv's y grows up the image (flip none: rows against the csv's coordinate) on LOT10_W01 and W02 and with the
        rows on LOT10_W03 (flip y): each is proposed its flip by the placement score against GLR_FSW_L0 with the
        reason, the right way scoring at least 3 times the chance level and 2.5 times the others; the columns run with the csv's x on all."""
        for name, w in wafers().items():
            d = w.fit.direction
            sc = d.scores
            best = sc[(d.sign_y, d.sign_x)]
            self.assertEqual(len(sc), 4, name)
            self.assertTrue(all(len(v) == 2 for v in sc.values()), name)        # pairs (|r|, chance_99), as set_direction takes
            self.assertEqual(set(d.chance_95), set(sc), name)
            self.assertTrue(all(d.chance_95[k] <= sc[k][1] + 1e-12 for k in sc), name)
            others = [v[0] for k, v in sc.items() if k != (d.sign_y, d.sign_x)]
            print("\n[fsw direction] %s: truth flip %s -> proposed rotation %g flip %s by %s; |r| right way %.2f, "
                  "the other three %s, chance (99th) %.2f" % (name, w.truth_flip, w.fit.rotation, w.fit.flip, d.by,
                                                              best[0], ["%.2f" % o for o in others], best[1]))
            self.assertTrue(d.decided_y and d.decided_x and d.by == "score", (name, d.words))
            self.assertEqual(w.fit.flip, w.truth_flip, name)
            self.assertEqual(w.fit.rotation, 0.0, name)
            self.assertEqual(d.sign_x, 1.0)
            self.assertEqual(d.sign_y, 1.0 if w.truth_flip == "y" else -1.0)
            # the others are draws of noise near the chance level (the 99th percentile, 0.07): a ratio to the largest of
            # three draws moves with them (seeds 5 and 101: 0.34 against 0.072, 0.27 against 0.079), so the right way is held
            # to a multiple of the chance level and to 2.5 times the largest other (seen over 10 seeds: 3.9 to 6.8 and 3.4 to 40 times)
            self.assertGreater(best[0], 3.0 * best[1])
            self.assertGreater(best[0], 2.5 * max(others))
            self.assertIn("placement score against " + CHECK, d.words)

    def test_shuffled_feature_cannot_tell(self):
        """With GLR_FSW_L0 shuffled among the positions of each site, no way is above chance: 'cannot tell', not decided,
        the default stands and the words ask the user. 8 shuffles per wafer on a lighter score (100 shuffles): the rate
        of a decision is at most 1 in 6 (the chance level is the 99th percentile of a way's |r|, four ways are read)."""
        decided = 0
        total = 0
        first = None
        for name, w in wafers().items():
            for seed in range(8):
                rng = np.random.RandomState(100 + seed)
                vals = [rng.permutation(s.feature) for s in w.sites]
                d = w.propose(values=vals, shuffles=100, seed=seed).direction
                total += 1
                if d.decided_y or d.decided_x:
                    decided += 1
                elif first is None:
                    first = d
        print("\n[fsw shuffled] decided on %d of %d shuffled runs; e.g. %s" % (decided, total, first.words[:230]))
        self.assertLessEqual(decided, total // 6)
        self.assertIn("Cannot tell", first.words)
        self.assertFalse(first.decided_y)
        self.assertEqual((first.sign_y, first.sign_x), (-1.0, 1.0))        # the data layer's default: flip none
        self.assertEqual(first.by, "")

    def test_no_feature_cannot_tell(self):
        w = wafers()["LOT10_W03"]
        fit = w.propose(values=None)
        self.assertFalse(fit.direction.decided_y)
        self.assertIn("Cannot tell", fit.direction.words)
        self.assertIn("no site has the feature", fit.direction.words)
        self.assertEqual(fit.flip, "none")                       # the default, said: LOT10_W03's truth is y

    def test_given_signs_stand(self):
        w = wafers()["LOT10_W03"]
        fit = w.propose(sign_y=1.0, sign_x=1.0)
        self.assertEqual(fit.flip, "y")
        self.assertEqual(fit.direction.by, "given")
        self.assertTrue(fit.direction.decided_y and fit.direction.decided_x)


class PlacementTest(unittest.TestCase):
    def test_the_placement_puts_the_csv_on_its_lines(self):
        """The placement and each site's own offset, through semlab.data.placement, put every csv position within 3.5 px
        (rms; the csv's own error is 2 px per axis) and 14 px (worst) of its level-2 point."""
        for name, w in wafers().items():
            for s, sf in zip(w.sites, w.fit.sites):
                placed = np.asarray(P.place(s.xy, w.fit.placement, s.size, P.site_centre(s.xy), sf.offset))
                d = placed - sf.grid_px
                rms = float(np.sqrt(np.mean(d ** 2)))
                print("\n[fsw placement] %s site %d: placed against level 2: rms %.2f px, worst %.1f px; own offset "
                      "(%+.1f, %+.1f) px" % (name, s.site, rms, float(np.abs(d).max()), sf.offset[0], sf.offset[1]))
                self.assertLess(rms, 3.5)
                self.assertLess(float(np.abs(d).max()), 14.0)
            self.assertEqual(w.fit.placement.scale_x, w.entry["careareas"]["LE500"]["placement"]["px_per_unit"])

    def test_a_turned_csv_is_turned_by_the_counts(self):
        """A csv whose x holds the 30 rows and y the 20 columns (the axes swapped): the counts say the turn (30 lines, 20
        gaps), the direction is told by the score as before, and the placement puts the csv on the lines all the same."""
        w = wafers()["LOT10_W01"]
        sites = [fl.LinesSite(s.site, s.image, pd.DataFrame({"WAFERXREL": s.xy[:, 1], "WAFERYREL": s.xy[:, 0],
                                                             "ROW": s.col, "COL": s.row}),
                              s.feature, s.roi_x, s.roi_y) for s in w.sites]
        fit = fl.propose_lines(fl.LinesJob(sites, tuple(w.entry["image_size"]), w.arith, check=CHECK))
        print("\n[fsw turn] rotation %g flip %s; %s" % (fit.rotation, fit.flip, [x for x in fit.words if "Turn" in x]))
        self.assertTrue(any("Turn 90 by the counts" in x for x in fit.words))
        self.assertIn(fit.rotation, (90.0, 270.0))
        self.assertTrue(fit.direction.decided_y and fit.direction.decided_x)
        for s, sf in zip(w.sites, fit.sites):
            xy = np.column_stack([s.xy[:, 1], s.xy[:, 0]])
            placed = np.asarray(P.place(xy, fit.placement, s.size, P.site_centre(xy), sf.offset))
            self.assertLess(float(np.sqrt(np.mean((placed - sf.grid_px) ** 2))), 3.5)
            self.assertEqual((sf.rows_on, sf.cols_on), (30, 20))


# ------------------------------------------------------------------------------------------------ level 3

class RefineLinesTest(unittest.TestCase):
    def test_x_by_the_midline(self):
        """x against `mid_x` at every line that is not wiped, on every site: 99 % of the lines within 0.5 px, none over
        1.0 px (a max of 0.5 over a few thousand lines is a noise tail that moves with the seed), median at most 0.15."""
        lost_all = 0
        for name, w in wafers().items():
            for s, rs, pts in zip(w.sites, w.result.sites, w.result.lines.points):
                ok = ~s.wiped & rs.found
                lost = int((~rs.found & ~s.wiped).sum())
                lost_all += lost
                self.assertLessEqual(lost, LOST_MAX, (name, s.site))
                e = pts.peak_px[ok, 0] - s.mid[ok]
                print("\n[fsw x] %s site %d: %s px (%d lines not found besides the wiped one)" % (name, s.site, stats(e),
                                                                                          lost))
                self.assertLessEqual(float(np.percentile(np.abs(e), 99)), X_MAX, (name, s.site))
                self.assertLessEqual(float(np.abs(e).max()), X_ABS_MAX, (name, s.site))
                self.assertLessEqual(float(np.median(np.abs(e))), X_MEDIAN, (name, s.site))
        self.assertLessEqual(lost_all, LOST_ALL_MAX, "lines lost over the six sites")

    def test_seed_61_loses_lines_by_the_match_not_by_x(self):
        """Seed 61 (SEMLAB_FSW_SEED=61 once failed `test_x_by_the_midline` on LOT10_W02 site 1: 4 lines lost, 2 allowed):
        its 4 lost lines there are the noise tail of the y match (each under MIN_MATCH, none because the midline strayed),
        the lines found keep their x within the bounds, and the count is inside the bound set from 22 seeds. Own fixture."""
        if P is None:
            raise unittest.SkipTest(_WHY)
        tmp = tempfile.mkdtemp(prefix="semlab-ml-fsw61-")
        try:
            root = os.path.join(tmp, "fx")
            truth = make_fixtures(root, preset="fsw", seed=61)["fsw"]
            e = truth["csv"]["LOT10_W02"]
            df = pd.read_csv(os.path.join(root, *e["path"].split("/")))
            w = Wafer("LOT10_W02", e, df, root)
            w.fit = w.propose()
            w.result = w.refine()
            s, rs, pts = w.sites[0], w.result.sites[0], w.result.lines.points[0]
            lost = np.flatnonzero(~rs.found & ~s.wiped)
            ok = ~s.wiped & rs.found
            e_x = pts.peak_px[ok, 0] - s.mid[ok]
            print("\n[fsw seed 61] LOT10_W02 site 1: %d lines lost, match %s; max |x error| of the %d found %.2f px" % (
                len(lost), np.round(rs.match[lost], 2).tolist(), int(ok.sum()), float(np.abs(e_x).max())))
            self.assertEqual(len(lost), 4)                                     # as measured: the count is the seed's
            self.assertLessEqual(len(lost), LOST_MAX)
            self.assertTrue(bool((rs.match[lost] < fr.MIN_MATCH).all()), "a line lost for another reason than its match")
            self.assertTrue(bool((np.abs(rs.level2_px[lost, 0] - s.mid[lost]) < 0.5 * PITCH[0]).all()))   # x was not the cause
            self.assertLessEqual(float(np.percentile(np.abs(e_x), 99)), X_MAX)
            self.assertLessEqual(float(np.abs(e_x).max()), X_ABS_MAX)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def _check_points(self, which, label):
        for name, w in wafers().items():
            for s, rs, pts in zip(w.sites, w.result.sites, w.result.lines.points):
                got = pts.peak_px if which == "peak" else pts.centre_px
                truth = s.peak if which == "peak" else s.centre
                for ok, how in ((~s.wiped & rs.found, "found"), (~s.wiped, "every line, a lost one at level 2")):
                    e = got[ok, 1] - truth[ok]
                    print("\n[fsw %s] %s site %d, %s: %s px" % (label, name, s.site, how, stats(e)))
                    self.assertLessEqual(abs(float(e.mean())), MEAN_MAX, (name, s.site, how))
                    self.assertLessEqual(float(np.median(np.abs(e))), MEDIAN_MAX, (name, s.site, how))
                    self.assertLessEqual(float(np.percentile(np.abs(e), 95)), P95_MAX, (name, s.site, how))
                    self.assertLessEqual(float(np.abs(e).max()), WORST_MAX, (name, s.site, how))

    def test_peak_top(self):
        """The peak top against `peak_y`: mean within +-0.3, median |error| at most 0.5, 95 % at most 1.3, none over 5 px."""
        self._check_points("peak", "peak")

    def test_geometric_centre(self):
        """The geometric centre against `centre_y`: the same bounds."""
        self._check_points("centre", "centre")

    def test_ways_of_the_centre_and_of_the_top(self):
        """The two ways of getting the centre (carried over from the mean line by the match; read on each line's own
        profile; a mix) and the plain top against the matched top: the numbers are printed; the carried centre is the
        best of the three (median and 95 %), the matched top beats the plain top."""
        from scipy.ndimage import gaussian_filter1d
        w = wafers()["LOT10_W01"]
        rows = {}
        for by in ("mean", "own", "mix"):
            res = w.refine(centre_by=by)
            e = np.concatenate([pts.centre_px[~s.wiped, 1] - s.centre[~s.wiped]
                                for s, pts in zip(w.sites, res.lines.points)])
            rows[by] = e
            print("\n[fsw centre ways] centre by %-4s: %s px" % (by, stats(e)))
        plain, matched = [], []
        for s, rs, pts in zip(w.sites, w.result.sites, w.result.lines.points):
            for i in np.flatnonzero(~s.wiped):
                m = int(round(pts.peak_px[i, 0]))
                prof = gaussian_filter1d(s.image[:, m - 4:m + 5].astype(np.float64).mean(axis=1), 2.0)
                c = int(round(rs.level2_px[i, 1]))
                k = c - 6 + int(np.argmax(prof[c - 6:c + 7]))
                a, b, d = prof[k - 1], prof[k], prof[k + 1]
                plain.append(k + 0.5 * (a - d) / (a - 2 * b + d) - s.peak[i])
                matched.append(pts.peak_px[i, 1] - s.peak[i])
        plain, matched = np.array(plain), np.array(matched)
        print("[fsw centre ways] plain top (smoothed 2 px): %s px; matched top: %s px" % (stats(plain), stats(matched)))
        for by in ("own", "mix"):
            self.assertLess(float(np.median(np.abs(rows["mean"]))), float(np.median(np.abs(rows[by]))))
            self.assertLess(float(np.percentile(np.abs(rows["mean"]), 95)), float(np.percentile(np.abs(rows[by]), 95)))
        self.assertLess(float(np.median(np.abs(matched))), float(np.median(np.abs(plain))))
        self.assertLess(float(np.percentile(np.abs(matched), 95)), float(np.percentile(np.abs(plain), 95)))

    def test_both_points_from_one_job_and_the_comparison(self):
        """One job gives both point sets, the kinds, the mean line of each with its peak and centre, and the comparison:
        the centre lies above the peak on both kinds of LOT10_W01 and LOT10_W03, above on the first and below on the
        second of LOT10_W02 (the truth's signs, a mean gap within 0.3 px of the truth's by kind)."""
        for name, w in wafers().items():
            lines = w.result.lines
            self.assertEqual(lines.kinds, 2)
            self.assertEqual([m.kind for m in lines.mean_lines], [0, 1])
            for k, m in enumerate(lines.mean_lines):
                self.assertGreater(m.n, 590)
                truth_gap = float(np.mean(np.concatenate([(s.centre - s.peak)[(s.kind == k) & ~s.wiped]
                                                          for s in w.sites])))
                got = m.centre - m.peak
                print("\n[fsw point] %s kind %d: gap centre - peak %+.2f px (truth %+.2f); %s" % (
                    name, k, got, truth_gap, m.words))
                self.assertLess(abs(got - truth_gap), 0.3, (name, k))
                self.assertEqual(np.sign(got), np.sign(truth_gap))
                self.assertEqual(len(m.u), len(m.profile))
                self.assertTrue(m.u[0] < m.peak < m.u[-1] and m.u[0] < m.centre < m.u[-1])
            for s, pts, rs in zip(w.sites, lines.points, w.result.sites):
                fd = rs.found
                self.assertTrue(np.array_equal(pts.kind, s.kind), (name, s.site))
                # the point in use is the peak; both sets share the midline; the gap is the mean line's, by kind
                np.testing.assert_array_equal(rs.refined_px, pts.peak_px)
                np.testing.assert_array_equal(pts.peak_px[fd, 0], pts.centre_px[fd, 0])
                np.testing.assert_allclose(pts.gap_px[fd], (pts.centre_px - pts.peak_px)[fd, 1])
                for k, m in enumerate(lines.mean_lines):
                    np.testing.assert_allclose(pts.gap_px[fd & (s.kind == k)], m.centre - m.peak, atol=1e-9)
                # in csv units through the matrix (flip none: the csv's y grows up the image, so the sign turns)
                inv = np.linalg.inv(w.fit.placement.matrix())
                np.testing.assert_allclose(pts.gap_units[fd], inv[1, 1] * pts.gap_px[fd], rtol=1e-9, atol=1e-12)
            print("[fsw point] %s: %s" % (name, lines.sentence))
            self.assertIn("lines (", lines.sentence)
            self.assertIn("the centre lies", lines.sentence)
            if name == "LOT10_W02":
                self.assertIn("above the peak on first lines", lines.sentence)
                self.assertIn("below the peak on second lines", lines.sentence)

    def test_the_point_in_use_changes_nothing_else(self):
        """Switching the best point is the same job: both sets equal to the last bit, `refined_px` the one named."""
        w = wafers()["LOT10_W02"]
        a = w.result
        b = w.refine(point="centre")
        for pa, pb, ra, rb in zip(a.lines.points, b.lines.points, a.sites, b.sites):
            np.testing.assert_array_equal(pa.peak_px, pb.peak_px)
            np.testing.assert_array_equal(pa.centre_px, pb.centre_px)
            np.testing.assert_array_equal(ra.found, rb.found)
            np.testing.assert_array_equal(ra.refined_px, pa.peak_px)
            np.testing.assert_array_equal(rb.refined_px, pb.centre_px)
        self.assertEqual((a.lines.point, b.lines.point), ("peak", "centre"))
        with self.assertRaises(MlError):
            w.refine(point="top")
        with self.assertRaises(MlError):
            w.refine(centre_by="guess")

    def test_wiped_line_is_not_found_and_not_placed_on_a_neighbour(self):
        """The wiped line (drawn with no line, its csv row kept) is reported not found and stays at level 2, which is
        where its row's other columns put it: no refined point of it lies nearer than 8 px to a neighbouring line's
        truth than to its own place."""
        for name, w in wafers().items():
            for s, rs, pts in zip(w.sites, w.result.sites, w.result.lines.points):
                for i in np.flatnonzero(s.wiped):
                    self.assertFalse(rs.found[i])
                    np.testing.assert_array_equal(rs.refined_px[i], rs.level2_px[i])
                    np.testing.assert_array_equal(pts.peak_px[i], rs.level2_px[i])
                    neighbours = s.peak[(s.col == s.col[i]) & (np.abs(s.row - s.row[i]) == 1)]
                    print("\n[fsw wiped] %s site %d row %d col %d: match %.2f, kept at level 2 (%.1f, %.1f); the "
                          "neighbours' lines at %s" % (name, s.site, s.row[i], s.col[i], rs.match[i],
                                                         rs.level2_px[i, 0], rs.level2_px[i, 1],
                                                         np.round(neighbours, 1)))
                    self.assertGreater(float(np.abs(neighbours - rs.refined_px[i, 1]).min()), 8.0)

    def test_nothing_is_found_on_the_ground(self):
        """The thresholds of `fswrefine` (MIN_MATCH, MIN_AMP) are the 99th percentile of what bare ground gives the same
        search: level-2 points on the ground (the margins above the first and below the last line, whole windows on the
        image and 28 px or more from a line) are found at most 2 % of the time, and the real lines are lost at most 0.5 %."""
        grounds, reals = [], []
        for name, w in wafers().items():
            rsites = []
            for s, sf in zip(w.sites, w.fit.sites):
                start = sf.grid_px
                top, bot = float(np.nanmin(start[:, 1])), float(np.nanmax(start[:, 1]))
                h = s.image.shape[0]
                ground = []
                for y in list(np.arange(22.0, top - 27.0, 3.0)) + list(np.arange(bot + 28.0, h - 22.0, 3.0)):
                    g = start[start[:, 1] == (top if y < top else bot)].copy()
                    g[:, 1] = y
                    ground.append(g)
                both = np.vstack([start] + ground)
                rows = np.concatenate([s.row, np.full(len(both) - len(start), -1)])
                rsites.append(rf.RefineSite(s.site, s.image, both, both.copy(), np.arange(len(both)), rows))
            res = rf.refine_positions(rf.RefineJob(rsites, PITCH, kind="lines", min_match=0.0))
            for s, rs, pts in zip(w.sites, res.sites, res.lines.points):
                n = len(s.row)
                grounds.append(np.column_stack([rs.match[n:], pts.amp[n:]]))
                real = ~s.wiped
                reals.append(np.column_stack([rs.match[:n][real], pts.amp[:n][real]]))
        g, r = np.vstack(grounds), np.vstack(reals)
        passed = int(((g[:, 0] >= fr.MIN_MATCH) & (g[:, 1] >= fr.MIN_AMP)).sum())
        lost = int((~((r[:, 0] >= fr.MIN_MATCH) & (r[:, 1] >= fr.MIN_AMP))).sum())
        print("\n[fsw null] %d ground positions: match 50th/99th/max %.2f/%.2f/%.2f, height %.2f/%.2f/%.2f of the mean "
              "line; %d pass (match %.2f, height %.2f); real lines (%d): weakest match %.2f, height %.2f; %d lost" % (
                  len(g), np.percentile(g[:, 0], 50), np.percentile(g[:, 0], 99), g[:, 0].max(),
                  np.percentile(g[:, 1], 50), np.percentile(g[:, 1], 99), g[:, 1].max(), passed, fr.MIN_MATCH,
                  fr.MIN_AMP, len(r), r[:, 0].min(), r[:, 1].min(), lost))
        self.assertGreater(len(g), 300)
        self.assertLessEqual(passed, 0.02 * len(g))
        self.assertLessEqual(lost, 0.005 * len(r))

    def test_the_bound_keeps_a_point_off_the_other_line(self):
        """Level-2 points off their lines by 6 px (inside the 8 px the search reaches) are brought onto their own line; off
        by 10 px (under half the 20.6 px spacing, so the other line of the pair is 10.6 px on the other side) none moves
        farther than half the smaller spacing from its start, and every refined point of the 6 px case is on its own line
        (no refined point within 3 px of a neighbour's truth)."""
        w = wafers()["LOT10_W01"]
        s, sf = w.sites[1], w.fit.sites[1]
        for dy in (6.0, -6.0, 10.0, -10.0):
            start = sf.grid_px + np.array([0.0, dy])
            res = rf.refine_positions(rf.RefineJob([rf.RefineSite(s.site, s.image, start, sf.grid_px.copy(), s.srcrow,
                                                                  s.row)], PITCH, kind="lines"))
            rs = res.sites[0]
            moved = np.abs(rs.refined_px[:, 1] - start[:, 1])
            self.assertLess(float(moved.max()), 0.5 * 20.0)
            own = np.abs(rs.refined_px[:, 1] - s.peak)
            fd = rs.found & ~s.wiped
            wrong = 0
            for i in np.flatnonzero(rs.found):
                nb = s.peak[(s.col == s.col[i]) & (np.abs(s.row - s.row[i]) == 1) & ~s.wiped]
                wrong += int((np.abs(nb - rs.refined_px[i, 1]) < 3.0).any())
            print("\n[fsw bound] starts %+.0f px off: %d of %d found, %d of them on their own line (within 3 px), largest "
                  "move %.1f px, %d on a neighbouring line" % (dy, int(rs.found.sum()), len(rs.found),
                                                               int((own[fd] < 3.0).sum()), float(moved.max()), wrong))
            if abs(dy) < 8.0:
                self.assertGreater(int(rs.found.sum()), 450)    # the level-2 error and the start's 6 px reach the window's end
                self.assertEqual(wrong, 0)
                self.assertLess(float(np.percentile(own[fd], 99)), 3.0)

    def test_strip_width(self):
        """The strip's half width is the user's: 2, 4 and 6 px all keep the bounds of the peak top (the wider strip
        averages more noise and reads the bow of the line), and a wider strip is not worse than a narrower."""
        w = wafers()["LOT10_W01"]
        med = {}
        for half in (2, 4, 6):
            res = w.refine(strip_half=half)
            e = np.concatenate([pts.peak_px[~s.wiped, 1] - s.peak[~s.wiped] for s, pts in zip(w.sites, res.lines.points)])
            med[half] = float(np.median(np.abs(e)))
            print("\n[fsw strip] half width %d px: peak %s px" % (half, stats(e)))
            self.assertLessEqual(float(np.percentile(np.abs(e), 95)), P95_MAX, half)
        with self.assertRaises(MlError):
            w.refine(strip_half=-1.0)

    def test_arguments_and_cancel(self):
        w = wafers()["LOT10_W01"]
        with self.assertRaises(MlError):
            w.refine(window=0.5)
        with self.assertRaises(MlError):
            rf.refine_positions(rf.RefineJob(w.refine_job(w.fit).sites, PITCH, kind="mystery"))
        with self.assertRaises(Cancelled):
            rf.refine_positions(w.refine_job(w.fit), cancel=lambda: True)
        seen = []
        rf.refine_positions(w.refine_job(w.fit), progress=lambda f, t: seen.append(f))
        self.assertTrue(seen and seen[-1] > 0.5)

    def test_positions_without_a_level2_point(self):
        """A position without a level-2 point (NaN) is counted, not found, and does not move the others."""
        w = wafers()["LOT10_W01"]
        job = w.refine_job(w.fit)
        site = job.sites[0]
        start = site.start_px.copy()
        start[[3, 77]] = np.nan
        job2 = rf.RefineJob([rf.RefineSite(site.site, site.image, start, site.csv_px, site.keys, site.rows)]
                            + job.sites[1:], PITCH, matrix=job.matrix, kind="lines")
        res = rf.refine_positions(job2)
        self.assertFalse(res.sites[0].found[[3, 77]].any())
        self.assertTrue(np.isnan(res.sites[0].refined_px[[3, 77]]).all())
        self.assertIn("2 without a level-2 point", res.sites[0].words)
        ok = np.ones(len(start), dtype=bool)
        ok[[3, 77]] = False
        base = w.result.sites[0].refined_px
        self.assertLess(float(np.nanmax(np.abs(res.sites[0].refined_px[ok] - base[ok]))), 0.3)   # a sub-pixel change of the mean lines

    def test_timing(self):
        """600 lines on a 1381 x 825 image as one job (the brief: under 2 s; a budget kept under half: 1 s) and the
        levels 1 and 2 of one site pair."""
        import time
        w = wafers()["LOT10_W02"]
        job = w.refine_job(w.fit)
        one = rf.RefineJob(job.sites[:1], PITCH, matrix=job.matrix, kind="lines")
        times, base = [], []
        for _ in range(3):
            t0 = time.perf_counter()
            res = rf.refine_positions(one)
            times.append(time.perf_counter() - t0)
        base.append(quiet_baseline())
        dt = float(np.median(times))
        t0 = time.perf_counter()
        w.propose()
        lv = time.perf_counter() - t0
        base.append(quiet_baseline())
        print("\n[fsw timing] 600 lines on a %d x %d image: %.3f s, %d rounds; levels 1 and 2 of two sites with the "
              "direction: %.2f s" % (w.sites[0].image.shape[1], w.sites[0].image.shape[0], dt, res.rounds, lv))
        check_budgets(self, [(dt, 1.0, "refine 600 lines (kind lines)"), (lv, 4.0, "propose_lines, two sites")], base)


def staggered(name, shifts, noise=0.0, seed=0):
    """A Wafer of the fixture whose gap columns are rolled down in the images: `shifts` = {gap rank (left to right): px}.
    The truth's peak_y and centre_y of those columns move the same way. `noise`: the factor of the image's own pixel noise
    (1: twice the amplitude is not meant, the added noise has this many times the noise's sd; 0: none)."""
    root, truth = fixture()
    e = truth["csv"][name]
    df = pd.read_csv(os.path.join(root, *e["path"].split("/")))
    w = Wafer(name, e, df, root)
    rs = np.random.RandomState(seed)
    for s in w.sites:
        centres = np.array([np.nanmean(s.mid[s.col == c]) for c in range(int(s.col.max()) + 1)])
        rank_of_col = np.argsort(np.argsort(centres))
        img = s.image.astype(np.float64)
        for c, x in enumerate(centres):
            d = shifts.get(int(rank_of_col[c]), 0.0)
            if d:
                x0, x1 = int(round(x)) - 24, int(round(x)) + 25
                img[:, x0:x1] = np.roll(img[:, x0:x1], int(d), axis=0)
                s.peak[s.col == c] += d
                s.centre[s.col == c] += d
        if noise:
            sd = float(np.diff(img[:, 5:25], axis=0).std() / np.sqrt(2.0))      # the bars' flat edge strip: pixel noise
            img = img + rs.normal(0.0, noise * sd, img.shape)
        s.image = img.astype(np.float32)
        s.given = np.array([shifts.get(int(r), 0.0) for r in rank_of_col])      # per csv column
        s.rank_of_col = rank_of_col
    w.fit = w.propose()
    w.result = w.refine()
    return w


def peak_err(w, res, which="peak"):
    out = []
    for s, rs, pts in zip(w.sites, res.sites, res.lines.points):
        ok = ~s.wiped & rs.found
        got = pts.peak_px if which == "peak" else pts.centre_px
        out.append(got[ok, 1] - (s.peak if which == "peak" else s.centre)[ok])
    return np.concatenate(out)


class ColumnsTest(unittest.TestCase):
    """D-57 fourth round: a y offset per gap column, found by matching, used only when needed."""

    def test_unchanged_images_line_up(self):
        """The columns of the fixture's images line up (every offset small), the pooled profile is today's: the level-2
        points equal those without the matching and the words say so."""
        for name, w in wafers().items():
            plain = w.propose(match_columns=False)
            for i, (a, b) in enumerate(zip(w.fit.sites, plain.sites)):
                co = w.fit.columns[i]
                self.assertFalse(co.used, (name, i, co.words))
                self.assertIn("line up", co.words)
                self.assertLess(float(np.abs(a.grid_px - b.grid_px).max()), 0.05, (name, i))
                print("\n[fsw columns] %s site %d unchanged: %s" % (name, i, co.words))
                self.assertTrue(any("line up" in t for t in w.fit.words))

    def _case(self, label, name, shifts, rolled_cols):
        w = staggered(name, shifts)
        for s, fit in zip(w.sites, w.fit.columns):
            self.assertTrue(fit.used, (label, s.site, fit.words))
            gap_given = np.zeros(len(fit.offsets))
            for c, r in enumerate(s.rank_of_col):
                gap_given[r] = s.given[c]
            # the found offset is the mean over the column's lines: the truth to compare with is the planted shift plus
            # the column's own mean jitter (each line's peak_y against the mean of its row over the columns, unshifted)
            ok = ~s.wiped
            rowmean = {r: np.mean((s.peak - s.given[s.col])[ok & (s.row == r)]) for r in np.unique(s.row[ok])}
            jit = np.zeros(len(fit.offsets))
            for c, r in enumerate(s.rank_of_col):
                sel = ok & (s.col == c)
                jit[r] = float(np.mean([s.peak[i] - s.given[c] - rowmean[s.row[i]] for i in np.flatnonzero(sel)]))
            s.expected = gap_given + jit                  # per gap rank: what the words' numbers should read
            diff = fit.offsets - (gap_given + jit)
            diff -= np.median(diff)
            print("\n[fsw columns] %s %s site %d: offsets found vs given + own jitter, largest error %.2f px "
                  "(against the given alone %.2f); %s" % (label, name, s.site, float(np.abs(diff).max()),
                                                          float(np.abs((fit.offsets - gap_given) - np.median(fit.offsets - gap_given)).max()),
                                                          fit.words))
            self.assertLess(float(np.abs(diff).max()), 0.3, (label, s.site))      # measured 0.10 to 0.22 on seeds 7, 23, 41
        self.assertTrue(w.fit.counts_ok, w.fit.words)
        for s, rs in zip(w.sites, w.result.sites):
            lost = int((~rs.found & ~s.wiped).sum())
            self.assertLessEqual(lost, LOST_COLUMNS_MAX, (label, s.site))
        for which in ("peak", "centre"):
            e = peak_err(w, w.result, which)
            print("[fsw columns] %s %s %s error: %s px (%d lines)" % (label, name, which, stats(e), len(e)))
            self.assertLessEqual(abs(float(e.mean())), MEAN_MAX, (label, which))
            self.assertLessEqual(float(np.median(np.abs(e))), MEDIAN_MAX, (label, which))
            self.assertLessEqual(float(np.percentile(np.abs(e), 95)), P95_MAX, (label, which))
            self.assertLessEqual(float(np.abs(e).max()), WORST_MAX, (label, which))
        return w

    def test_every_second_gap_12_px_lower(self):
        w = self._case("12 px", "LOT10_W01", {r: 12.0 for r in range(1, 20, 2)}, None)
        words = w.fit.columns[0].words
        self.assertRegex(words, r"columns 2, 4, 6, 8, 10 \.\.\. 20 .* sit \d+\.\d px lower")
        said = float(re.search(r"sit (\d+\.\d) px lower", words).group(1))
        self.assertAlmostEqual(said, 12.0, delta=0.5, msg=words)      # the number is the mean of the columns' offsets
        for cy, _cx in w.fit.combs:                                       # 30 lines read, each on a csv row
            self.assertEqual((cy.n_rows, cy.on_peaks), (30, 30))

    def test_every_second_gap_5_px_lower_first_among_them(self):
        self._case("5 px", "LOT10_W02", {r: 5.0 for r in range(0, 20, 2)}, None)

    def test_one_single_gap_8_px_lower(self):
        w = self._case("8 px single", "LOT10_W03", {9: 8.0}, None)
        # the number is the column's found offset: the planted 8 px plus the column's own mean jitter (not a fixed "8.x")
        words = w.fit.columns[0].words
        for i, s in enumerate(w.sites):
            m = re.search(r"column 10 sits (\d+\.\d) px", w.fit.columns[i].words)
            self.assertIsNotNone(m, w.fit.columns[i].words)
            print("\n[fsw columns] 8 px single site %d: the words say %s px, planted 8 + own jitter %.2f" % (
                s.site, m.group(1), float(s.expected[9])))
            self.assertAlmostEqual(float(m.group(1)), float(s.expected[9]), delta=0.4, msg=w.fit.columns[i].words)
        self.assertIn("column 10 sits", words)

    def test_a_weak_column_takes_its_neighbours(self):
        """A gap column wiped to its mean level (no line to match) is said and takes its neighbours' offset."""
        root, truth = fixture()
        w = wafers()["LOT10_W01"]
        s = w.sites[0]
        centres = np.sort(np.array([np.nanmean(s.mid[s.col == c]) for c in range(int(s.col.max()) + 1)]))
        img = s.image.copy()
        x = int(round(centres[6]))
        img[:, x - 13:x + 14] = img[:, x - 13:x + 14].mean()
        job = w.lines_job()
        sites = [fl.LinesSite(s.site, img, s.frame, s.feature, s.roi_x, s.roi_y)]
        fit = fl.propose_lines(fl.LinesJob(sites, job.image_size, job.arith, check=CHECK))
        co = fit.columns[0]
        print("\n[fsw columns] weak: %s" % co.words)
        self.assertTrue(co.weak[6] and co.weak.sum() == 1)
        self.assertIn("column 7", co.words)
        self.assertLess(abs(float(co.offsets[6])), 2.0)

    def test_the_cost_of_the_matching(self):
        import time
        w = wafers()["LOT10_W02"]
        t = []
        for kw in ({"match_columns": False}, {}):
            ts = []
            for _ in range(3):
                t0 = time.perf_counter()
                w.propose(**kw)
                ts.append(time.perf_counter() - t0)
            t.append(float(np.median(ts)))
        print("\n[fsw columns timing] propose_lines, two sites: %.3f s without the matching, %.3f s with: +%.3f s" % (
            t[0], t[1], t[1] - t[0]))
        self.assertLess(t[1] - t[0], 1.0)


class ArgumentsTest(unittest.TestCase):
    """D-57 fourth round: least match, least height, centre level, x pitch by hand, smoothing."""

    def test_least_match_loses_lines_and_says_so(self):
        w = wafers()["LOT10_W01"]
        base = w.result
        hi = w.refine(min_match=0.95)
        nb = sum(int(r.found.sum()) for r in base.sites)
        nh = sum(int(r.found.sum()) for r in hi.sites)
        print("\n[fsw args] least match 0.5: %d found; 0.95: %d found (%d under the limit)" % (nb, nh, hi.lines.n_under_match))
        self.assertLess(nh, 0.5 * nb)
        self.assertGreater(hi.lines.n_under_match, 0.5 * nb)
        self.assertIn("Least match 0.95", hi.lines.sentence)
        self.assertEqual(base.lines.min_match, fr.MIN_MATCH)
        for bad in (-0.1, 1.0):
            with self.assertRaises(MlError):
                w.refine(min_match=bad)

    def test_least_height(self):
        w = wafers()["LOT10_W01"]
        hi = w.refine(min_amp=0.9)
        nb = sum(int(r.found.sum()) for r in w.result.sites)
        nh = sum(int(r.found.sum()) for r in hi.sites)
        print("\n[fsw args] least height 0.3: %d found; 0.9: %d found (%d under the limit)" % (nb, nh, hi.lines.n_under_height))
        self.assertLess(nh, nb)
        self.assertIn("least height 0.90", hi.lines.sentence)
        with self.assertRaises(MlError):
            w.refine(min_amp=1.5)

    def test_centre_level_moves_the_centre_only(self):
        w = wafers()["LOT10_W01"]
        base = w.result
        hi = w.refine(centre_level=0.5)
        for a, b, ra, rb in zip(base.lines.points, hi.lines.points, base.sites, hi.sites):
            np.testing.assert_array_equal(a.peak_px, b.peak_px)
            np.testing.assert_array_equal(ra.found, rb.found)
        gaps0 = np.concatenate([p.gap_px[r.found] for p, r in zip(base.lines.points, base.sites)])
        gaps5 = np.concatenate([p.gap_px[r.found] for p, r in zip(hi.lines.points, hi.sites)])
        print("\n[fsw args] centre level 0.15: mean |centre - peak| %.2f px; 0.5: %.2f px" % (
            float(np.abs(gaps0).mean()), float(np.abs(gaps5).mean())))
        self.assertLess(float(np.abs(gaps5).mean()), float(np.abs(gaps0).mean()))
        self.assertIn("centre is read at 0.50", hi.lines.sentence)
        for bad in (0.0, 0.95):
            with self.assertRaises(MlError):
                w.refine(centre_level=bad)

    def test_x_pitch_by_hand(self):
        w = wafers()["LOT10_W01"]
        fit = w.propose(x_pitch=59.0)
        for a, b in zip(fit.sites, w.fit.sites):
            self.assertLess(float(np.nanmax(np.abs(a.grid_px - b.grid_px))), 1.0)
        self.assertTrue(fit.counts_ok)
        # a wrong pitch does not find the 20 gaps
        bad = w.propose(x_pitch=40.0)
        self.assertFalse(bad.counts_ok)
        with self.assertRaises(MlError):
            w.propose(x_pitch=2.0)

    def test_smoothing_is_not_a_bias(self):
        """smooth_px 0, 1.5 and 4 (the lines found and the columns aligned after it, the strips matched after it): the
        mean peak error stays within +-0.3 px up to smooth 2 px; at 4 px within +-0.5 px: a wide smoothing widens the
        error (median 0.4 to 0.7 px, p95 1.4 to 2.2 px measured on seeds 7, 23, 41) and with twice the noise the mean
        reached -0.34 px, so the bias bound is stated wider there; on an image with twice the noise smoothing helps the
        count found."""
        rows = []
        for noise in (0.0, 1.73):
            w = staggered("LOT10_W01", {}, noise=noise, seed=3) if noise else wafers()["LOT10_W01"]
            for sm in (0.0, 1.5, 4.0):
                fit = w.propose(smooth_px=sm)
                res = w.refine(fit, smooth_px=sm)
                e = peak_err(w, res)
                found = sum(int(r.found.sum()) for r in res.sites)
                print("\n[fsw smooth] noise x%.1f smooth %.1f: %d found, peak error mean %+.2f median %.2f p95 %.2f px, "
                      "counts ok %s" % (1 + noise / 1.73 * 1.0 if noise else 1.0, sm, found, float(e.mean()),
                                        float(np.median(np.abs(e))), float(np.percentile(np.abs(e), 95)), fit.counts_ok))
                self.assertLessEqual(abs(float(e.mean())), 0.3 if sm <= 2.0 else 0.5, (noise, sm))
                rows.append((noise, sm, found))
        base = {(n, s): f for n, s, f in rows}
        self.assertGreaterEqual(base[(1.73, 1.5)], base[(1.73, 0.0)])
        with self.assertRaises(MlError):
            wafers()["LOT10_W01"].propose(smooth_px=7.0)
        with self.assertRaises(MlError):
            wafers()["LOT10_W01"].refine(smooth_px=-1.0)


class KindsTest(unittest.TestCase):
    def test_kinds_come_from_the_spacings(self):
        ys = 60.0 + np.concatenate([[0.0], np.cumsum(np.tile([20.6, 28.4], 15)[:29])])
        kind, words = fr.line_kinds(ys)
        self.assertTrue(np.array_equal(kind, np.tile([0, 1], 15)))
        self.assertIn("two kinds", words)
        # the input order is kept
        order = np.random.RandomState(0).permutation(30)
        k2, _w = fr.line_kinds(ys[order])
        self.assertTrue(np.array_equal(k2, kind[order]))
        # even spacing: one kind; spacings that do not alternate: one kind
        self.assertEqual(set(fr.line_kinds(np.arange(10) * 30.0)[0]), {0})
        irregular = np.cumsum([20.0, 20.0, 29.0, 20.0, 29.0, 29.0, 20.0])
        self.assertEqual(set(fr.line_kinds(irregular)[0]), {0})
        self.assertEqual(set(fr.line_kinds(np.array([5.0]))[0]), {0})

    def _sites(self, seed, near=20.6, far=28.4, spread=1.5, n_sites=2, flip=False):
        rs = np.random.RandomState(seed)
        out = []
        for _ in range(n_sites):
            d = np.tile([near, far], 15)[:29] + rs.uniform(-spread, spread, 29)
            ys = 60.0 + np.concatenate([[0.0], np.cumsum(d)])
            out.append(ys[::-1] * -1.0 if flip else ys)
        return out

    def test_one_decision_for_every_site(self):
        """Spacings that jitter by +-3 px (a site's own estimate sits near the cut) give the same two kinds on every site,
        and a site read alone against the job's decision is no different where it is clear; flip y reads the same way."""
        for seed in range(30):
            sites = self._sites(seed, spread=3.0)
            kinds, words = fr.job_kinds(sites)
            self.assertIn("two kinds", words, (seed, words))
            for k in kinds:
                self.assertTrue(np.array_equal(k, np.tile([0, 1], 15)), (seed, words))
            flipped = self._sites(seed, spread=3.0, flip=True)
            fl_kinds, fw = fr.job_kinds(flipped)
            self.assertIn("two kinds", fw, (seed, fw))
            for ys, k in zip(flipped, fl_kinds):                 # a csv written the other way: kind 0 = the next line down is the near one
                d = np.diff(ys)
                near = d < 24.5                                  # between the near (17.6 to 23.6) and far (25.4 to 31.4)
                self.assertTrue(np.array_equal(k[:-1] == 0, near), seed)
            self.assertTrue(np.array_equal(fl_kinds[0], fl_kinds[1]))

    def test_too_close_to_tell_says_so(self):
        sites = self._sites(3, near=24.0, far=26.0, spread=0.5)
        kinds, words = fr.job_kinds(sites)
        self.assertEqual({int(v) for k in kinds for v in k}, {0})
        self.assertIn("too close to tell", words)
        self.assertIn("ratio", words)
        # the same input twice, and the sites in another order, decide the same
        k2, w2 = fr.job_kinds(sites[::-1])
        self.assertEqual(words, w2)

    def test_a_site_with_another_row_count_keeps_the_job_labelling(self):
        sites = self._sites(5, spread=1.0, n_sites=3)
        sites[2] = sites[2][1:]                                  # the first row missing: its phase turns
        kinds, words = fr.job_kinds(sites)
        self.assertTrue(np.array_equal(kinds[0], np.tile([0, 1], 15)))
        self.assertTrue(np.array_equal(kinds[2], np.tile([1, 0], 15)[:29]), kinds[2])
        self.assertIn("own spacings", words)


if __name__ == "__main__":
    unittest.main()
