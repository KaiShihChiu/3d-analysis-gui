"""The placement score, the offset map and the per-site shift (decision D-51; plan item W8-ml-placement-score; inbox
E-451 and E-461), on qa's `placed` and `placed_approx` presets.

The fixtures are qa's generator's, made once a process by tests/ml/test_profiles.py (`placed`) and
tests/ml/test_refine.py (`placed_approx`, with its chain: pin, fit_sites, refine); this module uses theirs. The
check feature, its partner, the smooth one and the null one are the truth's names (GLR_FSW_L0, GLR_BSW_L0, GLR_TCD_L0,
GLR_HGT_L0). The arithmetic is semlab.data.placement's.

Printed: `[score truth]`, `[score wrong]`, `[map peak]`, `[map smooth]`, `[map null]`, `[map flip]`, `[score sites]`,
`[score approx]`, `[score timing]`."""
import atexit
import multiprocessing
import os
import time
import unittest
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from semlab.ml import MlError
from semlab.ml import placescore as ps
from semlab.ml import profiles as pf
from semlab.ml import refine as rf
from tests.ml import test_profiles as tp
from tests.ml import test_refine as tr
from tests.ml._budgets import check_budgets, quiet_baseline

try:
    from semlab.data import placement as P
    from tools.synth import placed as qa
except Exception as e:  # noqa: BLE001 - a half-written sibling may raise anything on import
    P = None
    _WHY = "needs semlab.data.placement and tools.synth: %s" % e

POOLED, PER_SITE, WRONG = 0.70, 0.55, 0.35
_CACHE = {}


def _cleanup():
    """The fixtures are test_profiles' and test_refine's: in a whole run those modules come after this one, use them
    and remove them in their own tearDownModule; run alone, this removes them at exit (each removal is idempotent)."""
    tp.tearDownModule()
    tr.tearDownModule()


atexit.register(_cleanup)


def _need():
    if P is None:
        raise unittest.SkipTest(_WHY)


class Area(object):
    """One csv and care area of `placed`: its sites (test_profiles.Site), values (per site n x 4, the truth's
    features), the truth's placement, the pitch along the image's axes."""

    def __init__(self, name, e, ca, ce, sites, df, feats):
        self.name, self.e, self.ca, self.ce, self.sites, self.feats = name, e, ca, ce, sites, feats
        self.rows = {s.site: [r for r, _c, _r in e["sites"][str(s.site)]["positions_px"]] for s in sites}
        self.values = {s.site: df.iloc[self.rows[s.site]][feats].to_numpy(dtype=np.float64) for s in sites}
        self.matrix = np.array(ce["placement"]["matrix"])
        self.pitch = tuple(float(v) for v in np.abs(self.matrix) @ np.array(ce["pitch_units"]))
        pl = ce["placement"]
        self.placement = P.Placement(pl["px_per_unit"], pl["px_per_unit"], float(pl["turn_deg"]), pl["flip"],
                                     float(pl["offset_px"][0]), float(pl["offset_px"][1]))

    def col(self, site, feat):
        return self.values[site][:, self.feats.index(feat)]

    def score(self, points, check=None, **kw):
        return ps.placement_score(ps.ScoreJob([ps.ScoreSite(s.site, s.image, p, self.values[s.site])
                                               for s, p in zip(self.sites, points)], self.feats, self.pitch, check,
                                              **kw))

    def map(self, feat, placement=None, offsets=None):
        offs = offsets or {s.site: s.shift for s in self.sites}
        return ps.offset_map(ps.OffsetMapJob(
            [ps.MapSite(s.site, s.image, s.xy, self.col(s.site, feat), offs[s.site]) for s in self.sites],
            placement or self.placement, self.sites[0].size, pf.arithmetic_of(P), self.pitch, feat))


def areas():
    _need()
    if "areas" not in _CACHE:
        root, truth = tp.fixture()
        out = []
        for name, e in sorted(truth["csv"].items()):
            df = pd.read_csv(os.path.join(root, *e["path"].split("/")))
            for ca, ce in sorted(e["careareas"].items()):
                out.append(Area(name, e, ca, ce, [tp.Site(root, e, df, s) for s in ce["sites"]], df,
                                list(truth["features"])))
        _CACHE["areas"] = (out, truth)
    return _CACHE["areas"]


def area(name, ca):
    return next(a for a in areas()[0] if (a.name, a.ca) == (name, ca))


class ScoreAtTruthTest(unittest.TestCase):
    def test_check_feature_pooled_per_site_and_chance(self):
        """With the truth's placement (each site's own shift included) every csv and care area scores GLR_FSW_L0 at
        0.70 or more pooled, 0.55 or more per site, above the shuffled chance; the check is proposed by itself (the
        highest |r| of the GLR features). Raw gray levels (norm 'raw') are printed beside qa's internal_raw: they are
        not lower everywhere (LOT05_W02 LE500 reads 0.798 raw against 0.791, qa 0.798 against 0.828: its files'
        gains are close), so no order is asserted."""
        lines, chances = [], []
        for a in areas()[0]:
            got = a.score([s.truth_px for s in a.sites])
            self.assertEqual(got.check, "GLR_FSW_L0", got.words[0])
            self.assertTrue(got.proposed)
            self.assertGreaterEqual(got.r, POOLED, got.words)
            self.assertTrue(got.above, got.words[0])
            self.assertGreater(got.score, got.chance)
            for s in got.sites:
                self.assertGreaterEqual(s.r, PER_SITE, s.words)
                self.assertFalse(s.low, s.words)
            given = a.score([s.truth_px for s in a.sites], check="GLR_FSW_L0")
            self.assertFalse(given.proposed)
            self.assertAlmostEqual(given.r, got.r, places=12)
            self.assertLessEqual(given.chance, got.chance + 1e-12)      # the best of 4 has the higher chance
            raw = a.score([s.truth_px for s in a.sites], check="GLR_FSW_L0", norm="raw")
            self.assertTrue(raw.r == raw.r and raw.norm == "raw")
            chances.append(got.chance)
            q = areas()[1]["scores"][a.name][a.ca]
            lines.append("%s %s r %.3f (qa %.3f), raw %.3f (qa %.3f), sites %s, chance %.3f (given %.3f; qa p99 %.3f)"
                         % (a.name, a.ca, got.r, q["right"]["internal_norm"]["GLR_FSW_L0"], raw.r,
                            q["right"]["internal_raw"]["GLR_FSW_L0"], " ".join("%.2f" % s.r for s in got.sites),
                            got.chance, given.chance, q["chance_p99"]))
        print("\n[score truth] chance %.3f to %.3f (95th percentile of 1000 shuffles, best of 4 GLR)\n[score truth] "
              % (min(chances), max(chances)) + "\n[score truth] ".join(lines))
        print("[score truth] %s" % areas()[0][0].score([s.truth_px for s in areas()[0][0].sites]).words[0])

    def test_wrong_placements_and_null_feature(self):
        """One pitch off along x and y, flipped, turned 90 and at the other scale (qa's `wrong_placements`): GLR_FSW_L0
        scores |r| 0.35 or less; GLR_HGT_L0 (the null feature) 0.35 or less at the truth and every wrong one."""
        worst, worst_null, lines = 0.0, 0.0, []
        for a in areas()[0]:
            ways = qa.wrong_placements(a.matrix, a.ce["pitch_units"], qa.other_scales(a.e))
            got = {}
            for wn, (m, step) in ways.items():
                pts = []
                for s in a.sites:
                    se = a.e["sites"][str(s.site)]
                    pts.append(qa.to_pixels(s.xy + np.array(step), np.array(se["centre"]), m,
                                            np.array(se["centre_px"])))
                r = a.score(pts, check="GLR_FSW_L0").r
                null = a.score(pts, check="GLR_HGT_L0").r
                worst_null = max(worst_null, abs(null))
                self.assertLessEqual(abs(null), WRONG, (a.name, a.ca, wn))
                if wn != "right":
                    worst = max(worst, abs(r))
                    self.assertLessEqual(abs(r), WRONG, (a.name, a.ca, wn, r))
                got[wn] = r
            lines.append("%s %s: %s" % (a.name, a.ca, ", ".join("%s %+.2f" % kv for kv in sorted(got.items()))))
        print("\n[score wrong] worst |r| of a wrong placement %.3f, of the null feature %.3f\n[score wrong] "
              % (worst, worst_null) + "\n[score wrong] ".join(lines))


class OffsetMapTest(unittest.TestCase):
    def test_check_feature_one_peak_at_the_truth(self):
        """From a placement 1.3 pitches off along x and 0.6 along y and flipped (turn 0 <-> flip x of the truth's
        turn), the map of GLR_FSW_L0 has one clear peak: the truth's turn and flip, its centre within 0.15 of a
        pitch of the offset that gives the truth's placement."""
        lines = []
        for a in areas()[0]:
            t = a.placement
            d = np.array([1.3 * a.pitch[0], -0.6 * a.pitch[1]])
            start = P.Placement(t.scale_x, t.scale_y, t.rotation, "none" if t.flip == "x" else "x",
                                t.offset_x + d[0], t.offset_y + d[1])
            m = a.map("GLR_FSW_L0", start)
            self.assertTrue(m.clear, m.words)
            self.assertFalse(m.cannot_tell)
            self.assertEqual(m.ways[m.peak_way], (float(t.rotation) % 360.0, t.flip), m.words)
            err = (np.array(m.peak_centre_px) + d) / np.array(a.pitch)
            self.assertLess(float(np.abs(err).max()), 0.15, (a.name, a.ca, m.peak_centre_px, d))
            self.assertGreater(m.peak_r, m.map_chance)
            self.assertTrue(m.words[0].startswith("One clear peak: GLR_FSW_L0"), m.words[0])
            self.assertEqual(m.r.shape, (8, len(m.dy), len(m.dx)))
            lines.append("%s %s: |r| %.2f, centre %.2f/%.2f pitch from the truth, one pitch away %.2f, other way "
                         "%.2f, map chance %.2f" % (a.name, a.ca, abs(m.peak_r), err[0], err[1], m.neighbour_r,
                                                    m.other_way_r, m.map_chance))
        print("\n[map peak] " + "\n[map peak] ".join(lines))
        print("[map peak] %s" % a.map("GLR_FSW_L0").words[0])

    def test_smooth_feature_cannot_tell_neighbours_apart(self):
        """GLR_TCD_L0 (a plane over the site) at the truth's placement: peaks one pitch apart within 0.2 of each
        other, and the words say it cannot tell neighbours apart and do not choose (nor decide the flip)."""
        lines = []
        for a in areas()[0]:
            m = a.map("GLR_TCD_L0")
            self.assertTrue(m.cannot_tell, m.words)
            self.assertFalse(m.clear)
            self.assertLessEqual(abs(m.peak_r) - m.neighbour_r, 0.2)
            self.assertIn("cannot tell neighbours apart", m.words[0])
            self.assertIn("the map does not choose", m.words[0])
            self.assertFalse(m.flip_decided)
            lines.append("%s %s: %.2f and %.2f one pitch away" % (a.name, a.ca, abs(m.peak_r), m.neighbour_r))
        print("\n[map smooth] " + "; ".join(lines) + "\n[map smooth] " + m.words[0])

    def test_null_feature_not_above_the_maps_chance(self):
        """GLR_HGT_L0 (drawn nowhere): at the truth's own cell |r| 0.35 or less; its best anywhere on the map (8 ways
        x 33 x 33 offsets of 96 or 100 positions: 0.36 to 0.44 here, a search's maximum) is not above the map's
        chance (the same search on shuffled values), and the words say it does not tell the placement."""
        lines = []
        for a in areas()[0]:
            m = a.map("GLR_HGT_L0")
            j, i = int(np.argmin(np.abs(m.dy))), int(np.argmin(np.abs(m.dx)))
            self.assertLessEqual(abs(m.r[m.own, j, i]), WRONG)
            self.assertLessEqual(abs(m.peak_r), m.map_chance, m.words)
            self.assertIn("does not tell the placement", m.words[0])
            self.assertFalse(m.flip_decided)
            lines.append("%s %s: at the truth %+.2f, best %.2f, map chance %.2f" % (
                a.name, a.ca, m.r[m.own, j, i], abs(m.peak_r), m.map_chance))
        print("\n[map null] " + "\n[map null] ".join(lines))

    def test_map_at_its_own_cell_equals_the_score(self):
        """Two routes to one number (R-203): the map's own way at offset 0 equals placement_score at the placed
        points (the map reads float32 box means: within 1e-5)."""
        a = area("LOT05_W01", "LE500")
        m = a.map("GLR_FSW_L0")
        j, i = int(np.argmin(np.abs(m.dy))), int(np.argmin(np.abs(m.dx)))
        pts = [np.asarray(P.place(s.xy, a.placement, s.size, P.site_centre(s.xy), s.shift)) for s in a.sites]
        self.assertAlmostEqual(float(m.r[m.own, j, i]), a.score(pts, check="GLR_FSW_L0").r, delta=1e-5)
        raw = ps.offset_map(ps.OffsetMapJob(
            [ps.MapSite(s.site, s.image, s.xy, a.col(s.site, "GLR_FSW_L0"), s.shift) for s in a.sites], a.placement,
            a.sites[0].size, pf.arithmetic_of(P), a.pitch, "GLR_FSW_L0", norm="raw", map_shuffles=0))
        self.assertAlmostEqual(float(raw.r[raw.own, j, i]), a.score(pts, check="GLR_FSW_L0", norm="raw").r, delta=1e-5)


class ResultFieldsTest(unittest.TestCase):
    def test_the_fields_the_screen_draws(self):
        """Every field named to builder-ui, read from unsaved results: the score's ranking (highest |r| first, every
        feature), chance_p99 at or over chance, n and n_left_out, roi_half_px, per site roi_mean/read; the map's axes
        (dx, dy at step_px, 0 among them), its peak cell and peak_placement (the placement's offset plus the cell)."""
        a = area("LOT05_W02", "LE500")
        got = a.score([s.truth_px for s in a.sites])
        self.assertEqual([f.name for f in got.ranking][0], "GLR_FSW_L0")
        self.assertEqual(sorted(f.name for f in got.ranking), sorted(a.feats))
        self.assertTrue(all(abs(x.r) >= abs(y.r) for x, y in zip(got.ranking, got.ranking[1:])))
        self.assertGreaterEqual(got.chance_p99, got.chance)
        self.assertEqual((got.n, got.n_left_out, got.roi_half_px, got.norm, got.shuffles), (96, 0, 5, "site", 1000))
        s = got.sites[0]
        self.assertEqual((len(s.roi_mean), int(s.read.sum())), (24, 24))
        np.testing.assert_allclose(s.roi_mean, ps.roi_means(a.sites[0].image, a.sites[0].truth_px, 5))
        m = a.map("GLR_FSW_L0")
        self.assertEqual(m.step_px, (a.pitch[0] / 8, a.pitch[1] / 8))
        np.testing.assert_allclose(np.diff(m.dx), m.step_px[0])
        self.assertEqual((len(m.dx), len(m.dy), float(m.dx[16]), float(m.dy[16])), (33, 33, 0.0, 0.0))
        self.assertEqual(m.peak_placement, (m.ways[m.peak_way][0], m.ways[m.peak_way][1],
                                            a.placement.offset_x + m.peak_dx, a.placement.offset_y + m.peak_dy))
        j, i = int(np.flatnonzero(m.dy == m.peak_dy)[0]), int(np.flatnonzero(m.dx == m.peak_dx)[0])
        self.assertEqual(float(m.r[m.peak_way, j, i]), m.peak_r)
        self.assertEqual(m.map_shuffles, ps.MAP_SHUFFLES)
        self.assertEqual(m.feature, "GLR_FSW_L0")
        self.assertEqual(len(m.words), 2)


class MeanStructureTest(unittest.TestCase):
    def test_dots_toward_the_csvs_plus_x_and_plus_y(self):
        """E-451's last line: the mean structure of every csv and care area at the truth's points
        (`refine.mean_structure`, the picture `RefineResult.mean.image` shows) has its two dark dots toward the csv's
        +x and +y (the matrix's columns, at 0.78 of the pad radius): darker there than on the opposite side."""
        from scipy.ndimage import map_coordinates
        lines = []
        for a in areas()[0]:
            m = rf.mean_structure([s.image for s in a.sites], [s.truth_px for s in a.sites], a.pitch, "bright")
            rad = float(a.ce["pad_radius_px"]) * qa.NOTCH_AT
            got = []
            for k in (0, 1):
                d = a.matrix[:, k] / np.hypot(*a.matrix[:, k])
                at = [m.centre[1] + rad * d[1], m.centre[0] + rad * d[0]]
                opp = [m.centre[1] - rad * d[1], m.centre[0] - rad * d[0]]
                v = map_coordinates(m.image, np.array([at, opp]).T, order=1)
                self.assertLess(float(v[0]), float(v[1]) - 0.5, (a.name, a.ca, k, v))
                got.append("%+.2f against %+.2f" % (v[0], v[1]))
            lines.append("%s %s: +x %s, +y %s" % (a.name, a.ca, got[0], got[1]))
        print("\n[score mean structure] the dot against the opposite side (patches at mean 0, sd 1)\n"
              "[score mean structure] " + "\n[score mean structure] ".join(lines))


class EvenGridFlipTest(unittest.TestCase):
    def test_map_decides_the_flip_the_comb_left_open(self):
        """LOT06_W01 LE1000 (5 x 5 at one pitch, truth turn 90 flip x): the comb fit from turn 90, flip none leaves
        the flip undecided; the offset map of GLR_FSW_L0 from that pin decides turn 90, flip x with its margin."""
        a = area("LOT06_W01", "LE1000")
        s = next(x for x in a.sites if x.shift == (0.0, 0.0))
        _prof, py, px = s.peaks()
        at = len(s.xy) // 2
        pn = pf.pin(py, px, s.xy, s.truth_px[at, 1], s.truth_px[at, 0], at, s.size, P, rotation=90.0, flip="none",
                    decide_flip=True)
        self.assertFalse(pn.flip_decided, pn.flip_words)
        fits = pf.fit_sites(pf.SitesJob(pn.placement, s.size, None, _prof.polarity_guess,
                                        [pf.SiteInput(x.site, x.image, x.xy) for x in a.sites], pf.arithmetic_of(P)))
        offs = {f.site: f.offset for f in fits.sites}
        m = a.map("GLR_FSW_L0", pn.placement, offs)
        self.assertTrue(m.flip_decided, m.flip_words)
        self.assertEqual(m.flip, (90.0, "x"))
        self.assertTrue(m.flip_words.startswith("Decided by the score: turn 90, flip x"), m.flip_words)
        self.assertGreaterEqual(m.flip_margin, ps.WAY_GAP)
        self.assertEqual(m.ways[m.own], (90.0, "none"))
        print("\n[map flip] LOT06_W01 LE1000: the comb: %s\n[map flip] the map: %s" % (pn.flip_words, m.flip_words))


class PerSiteTest(unittest.TestCase):
    def test_shifted_sites_and_no_other(self):
        """`placed`, the product's chain per csv and care area (a pick on the first unshifted site with the truth's
        turn and flip, fit_sites, refine): scored at the refined points, every site 0.55 or more; the sites that sit
        apart are exactly the four with a site_shift_px, each shift within 1 px of the truth's."""
        apart, lines = [], []
        for a in areas()[0]:
            first = next(x for x in a.sites if x.shift == (0.0, 0.0))
            _prof, py, px = first.peaks()
            pn = pf.pin(py, px, first.xy, first.truth_px[0, 1], first.truth_px[0, 0], 0, first.size, P,
                        rotation=a.placement.rotation, flip=a.placement.flip, decide_flip=False)
            fits = pf.fit_sites(pf.SitesJob(pn.placement, first.size, None, _prof.polarity_guess,
                                            [pf.SiteInput(x.site, x.image, x.xy) for x in a.sites],
                                            pf.arithmetic_of(P)))
            rsites, bases = [], []
            for x, f in zip(a.sites, fits.sites):
                c = P.site_centre(x.xy)
                bases.append(np.asarray(P.place(x.xy, pn.placement, x.size, c)))
                rsites.append(rf.RefineSite(x.site, x.image, f.grid_px, np.asarray(P.place(x.xy, pn.placement, x.size,
                                                                                         c, f.offset))))
            ref = rf.refine_positions(rf.RefineJob(rsites, (px.pitch_px, py.pitch_px), _prof.polarity_guess))
            got = ps.placement_score(ps.ScoreJob(
                [ps.ScoreSite(x.site, x.image, r.refined_px, a.values[x.site], r.found, b)
                 for x, r, b in zip(a.sites, ref.sites, bases)], a.feats, a.pitch, "GLR_FSW_L0"))
            want = {int(k): v for k, v in a.e["site_shift_px"].items() if int(k) in a.ce["sites"]}
            self.assertEqual(sorted(got.apart), sorted(want), got.words)
            for s in got.sites:
                self.assertGreaterEqual(s.r, PER_SITE, s.words)
                if s.site in want:
                    d = np.array(s.shift_px) - np.array(got.shift_px) - np.array(want[s.site])
                    self.assertLess(float(np.hypot(*d)), 1.0, s.words)
                    lines.append("%s %s %s (truth %+d, %+d)" % (a.name, a.ca, s.words, want[s.site][0],
                                                               want[s.site][1]))
            apart.extend((a.name, v) for v in got.apart)
        self.assertEqual(len(apart), 4)
        print("\n[score sites] " + "\n[score sites] ".join(lines))


class ApproximateTest(unittest.TestCase):
    def test_refined_points_score_at_least_the_csvs(self):
        """`placed_approx` (the csv off by up to half a pitch): per csv and care area, GLR_FSW_L0 at the refined
        points scores at least as high as at the csv's own points (level 1, the same positions), and 0.70 or more;
        the wiped structures (and the blank site) are not read."""
        root, truth = tr.fixture()
        lines = []
        for c in tr.chains():
            df = pd.read_csv(os.path.join(root, *c.e["path"].split("/")))
            feats = list(truth["features"])
            ss_ref, ss_csv = [], []
            for x, r in zip(c.sites, c.result.sites):
                vals = df.iloc[c.srcrows[x.site]][feats].to_numpy(dtype=np.float64)
                ss_ref.append(ps.ScoreSite(x.site, x.image, r.refined_px, vals, r.found))
                ss_csv.append(ps.ScoreSite(x.site, x.image, r.csv_px, vals, r.found))
            pitch = c.job.pitch_px
            got = ps.placement_score(ps.ScoreJob(ss_ref, feats, pitch, "GLR_FSW_L0"))
            csv = ps.placement_score(ps.ScoreJob(ss_csv, feats, pitch, "GLR_FSW_L0"))
            self.assertGreaterEqual(got.r, csv.r, (c.name, c.ca))
            self.assertGreaterEqual(got.r, POOLED, got.words)
            self.assertTrue(got.above)
            for w in truth["cases"]["wiped"]:
                if (w["csv"], w["carearea"]) == (c.name, c.ca):
                    s = next(v for v in got.sites if v.site == w["site"])
                    i = int(np.flatnonzero(c.srcrows[w["site"]] == w["srcrow"])[0])
                    self.assertFalse(bool(s.read[i]))
                    self.assertTrue(np.isnan(s.roi_mean[i]))
            q = truth["scores"][c.name][c.ca]
            lines.append("%s %s: refined %.3f, csv %.3f (qa: true %.3f, csv %.3f), %d read, %d left out"
                         % (c.name, c.ca, got.r, csv.r, q["true"], q["csv"], got.n, got.n_left_out))
        print("\n[score approx] " + "\n[score approx] ".join(lines))


class RoiMeansTest(unittest.TestCase):
    def test_box_means_and_bilinear_against_brute_force(self):
        rng = np.random.RandomState(3)
        img = rng.normal(0, 1, (40, 50))
        pts = np.array([[10.0, 12.0], [10.25, 12.75], [3.0, 3.0], [2.5, 30.0], [48.0, 20.0], [np.nan, 1.0]])
        got = ps.roi_means(img, pts, 3)

        def box(c, r):
            if c - 3 < 0 or r - 3 < 0 or c + 3 > 49 or r + 3 > 39:
                return np.nan
            return img[r - 3:r + 4, c - 3:c + 4].mean()

        self.assertAlmostEqual(got[0], box(10, 12), places=12)
        want = (0.75 * 0.25 * box(10, 12) + 0.25 * 0.25 * box(11, 12) + 0.75 * 0.75 * box(10, 13)
                + 0.25 * 0.75 * box(11, 13))
        self.assertAlmostEqual(got[1], want, places=12)
        self.assertAlmostEqual(got[2], box(3, 3), places=12)
        self.assertTrue(np.isnan(got[3:]).all())
        bm = ps.box_means(img, 3)
        self.assertAlmostEqual(bm[12, 10], box(10, 12), places=12)
        self.assertTrue(np.isnan(bm[2, 10]) and np.isnan(bm[12, 47]))
        holed = img.copy()
        holed[12, 11] = np.nan
        self.assertTrue(np.isnan(ps.roi_means(holed, pts[:1], 3)[0]))
        self.assertEqual(ps.roi_half_of((24.0, 32.0)), 2)
        self.assertEqual(ps.roi_half_of((56.0, 56.0)), 6)

    def test_requests_refused_with_words(self):
        img = np.zeros((20, 20))
        s = ps.ScoreSite(1, img, np.array([[5.0, 5.0]] * 4), np.ones((4, 2)))
        with self.assertRaises(MlError):
            ps.placement_score(ps.ScoreJob([s], ["A", "B"], (8.0, 8.0), check="C"))
        with self.assertRaises(MlError):
            ps.placement_score(ps.ScoreJob([s], ["A", "B"], (8.0, 8.0), norm="image"))
        with self.assertRaises(MlError):
            ps.placement_score(ps.ScoreJob([s], ["A"], (8.0, 8.0)))
        with self.assertRaises(MlError):
            ps.roi_half_of((0.0, 4.0))


class SyntheticTest(unittest.TestCase):
    def test_chance_is_stable_and_a_flat_site_has_no_r(self):
        """The chance level over 1000 shuffles moves by less than 0.03 between seeds; a feature named without GLR_
        is proposed when no GLR feature is given; a site whose ROIs are flat has no r and is listed low."""
        rng = np.random.RandomState(0)
        sites, ch = [], []
        for k in range(4):
            img = np.full((120, 120), 0.2)
            pts = np.array([[10.0 + 12 * c, 10.0 + 12 * r] for r in range(8) for c in range(8)])
            v = rng.normal(0, 1, (64, 2))
            for (u, w), z in zip(pts, v[:, 0]):
                img[int(w) - 2:int(w) + 3, int(u) - 2:int(u) + 3] = 0.5 + 0.1 * z
            img += rng.normal(0, 0.01, img.shape)
            sites.append(ps.ScoreSite(k + 1, img if k else np.full((120, 120), 0.3), pts, v))
        for seed in (0, 1, 2):
            got = ps.placement_score(ps.ScoreJob(sites, ["CD", "HGT"], (12.0, 12.0), seed=seed))
            ch.append(got.chance)
        self.assertEqual(got.check, "CD")
        self.assertIn("of 2 features", got.words[0])
        self.assertLess(max(ch) - min(ch), 0.03, ch)
        self.assertTrue(np.isnan(got.sites[0].r))
        self.assertIn(1, got.low)
        self.assertGreater(got.r, 0.9)


class TimingTest(unittest.TestCase):
    def test_score_and_map_of_8_sites_of_600_as_jobs(self):
        """8 sites of 600 positions on 2048 px images with 40 features: the score in under 1 s; the offset map of
        GLR_0 (8 ways x 33 x 33 offsets, 100 shuffled maps for its chance) a job of seconds (budget 6 s); through a
        spawned worker the same answers."""
        os.environ["OPENBLAS_NUM_THREADS"] = "1"
        os.environ["OMP_NUM_THREADS"] = "1"
        os.environ["MKL_NUM_THREADS"] = "1"
        _need()
        rng = np.random.RandomState(1)
        cc, rr = np.meshgrid(np.arange(30), np.arange(20))
        xy = np.column_stack([0.064 * cc.ravel(), -0.090 * rr.ravel()])
        pl = P.Placement(1000.0, 1000.0, 0.0, "none", 0.0, 0.0)
        size = (2048, 2048)
        pts = np.asarray(P.place(xy, pl, size, P.site_centre(xy)))
        feats = ["GLR_%d" % i for i in range(40)]
        ss, ms = [], []
        for s in range(8):
            vals = rng.normal(0, 1, (600, 40))
            img = rng.normal(0, 1, (size[1], size[0])).astype(np.float32)
            for (u, w), z in zip(pts, vals[:, 0]):
                img[int(round(w)) - 4:int(round(w)) + 5, int(round(u)) - 4:int(round(u)) + 5] += 2.0 + z
            ss.append(ps.ScoreSite(s + 1, img, pts, vals))
            ms.append(ps.MapSite(s + 1, img, xy, vals[:, 0]))
        sjob = ps.ScoreJob(ss, feats, (64.0, 90.0))
        mjob = ps.OffsetMapJob(ms, pl, size, pf.arithmetic_of(P), (64.0, 90.0), "GLR_0")
        with ProcessPoolExecutor(max_workers=1, mp_context=multiprocessing.get_context("spawn")) as ex:
            rs = ex.submit(ps.placement_score, sjob).result(timeout=300)
            rm = ex.submit(ps.offset_map, mjob).result(timeout=300)
        base = [quiet_baseline()]
        t0 = time.perf_counter()
        here = ps.placement_score(sjob)
        t_score = time.perf_counter() - t0
        t0 = time.perf_counter()
        hm = ps.offset_map(mjob)
        t_map = time.perf_counter() - t0
        base.append(quiet_baseline())
        self.assertEqual((rs.check, rs.r, rs.chance), (here.check, here.r, here.chance))
        np.testing.assert_array_equal(rm.r, hm.r)
        self.assertEqual(here.check, "GLR_0")
        self.assertTrue(hm.clear, hm.words)
        print("\n[score timing] 8 sites x 600 positions on 2048 px, 40 features: score %.3f s (budget 1 s); offset "
              "map %.2f s (budget 6 s); %s" % (t_score, t_map, hm.words[0]))
        check_budgets(self, [(t_score, 1.0, "the placement score of 8 sites x 600"),
                             (t_map, 6.0, "the offset map of 8 sites x 600")], base)

    @unittest.skipUnless(os.environ.get("SEMLAB_SLOW"), "30,000 positions only with SEMLAB_SLOW=1")
    def test_30000_positions(self):
        """R-4: 50 sites of 600 positions (1024 px images), 40 features, the check planted in GLR_0 with sd-1 noise:
        the score proposes GLR_0, the chance stays near the null (40 candidates), and the times are printed (the
        score's budget 5 s, the map's 60 s)."""
        _need()
        rng = np.random.RandomState(2)
        cc, rr = np.meshgrid(np.arange(30), np.arange(20))
        xy = np.column_stack([0.032 * cc.ravel(), -0.045 * rr.ravel()])
        pl = P.Placement(1000.0, 1000.0, 0.0, "none", 0.0, 0.0)
        size = (1024, 1024)
        pts = np.asarray(P.place(xy, pl, size, P.site_centre(xy)))
        feats = ["GLR_%d" % i for i in range(40)]
        ss, ms = [], []
        for s in range(50):
            vals = rng.normal(0, 1, (600, 40))
            img = rng.normal(0, 1, (size[1], size[0])).astype(np.float32)
            for (u, w), z in zip(pts, vals[:, 0] + rng.normal(0, 1, 600)):
                img[int(round(w)) - 2:int(round(w)) + 3, int(round(u)) - 2:int(round(u)) + 3] += 2.0 + z
            ss.append(ps.ScoreSite(s + 1, img, pts, vals))
            ms.append(ps.MapSite(s + 1, img, xy, vals[:, 0]))
        base = [quiet_baseline()]
        t0 = time.perf_counter()
        got = ps.placement_score(ps.ScoreJob(ss, feats, (32.0, 45.0)))
        t_score = time.perf_counter() - t0
        t0 = time.perf_counter()
        m = ps.offset_map(ps.OffsetMapJob(ms, pl, size, pf.arithmetic_of(P), (32.0, 45.0), "GLR_0"))
        t_map = time.perf_counter() - t0
        base.append(quiet_baseline())
        self.assertEqual(got.check, "GLR_0")
        self.assertLess(got.chance, 0.05)
        self.assertTrue(m.clear, m.words)
        print("\n[score scale] 30,000 positions (50 sites x 600, 1024 px), 40 features: score %.2f s, r %.3f, chance "
              "%.3f; offset map %.1f s, %s" % (t_score, got.r, got.chance, t_map, m.words[0]))
        check_budgets(self, [(t_score, 5.0, "the placement score of 30,000 positions"),
                             (t_map, 60.0, "the offset map of 30,000 positions")], base)


if __name__ == "__main__":
    unittest.main()
