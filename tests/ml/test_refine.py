"""Every position refined on the image (decision D-53 level 3; the turn by the counts; plan item W8-ml-refine), on
qa's `placed_approx` preset (inbox E-470: qa's done-when numbers).

The fixture is made once per process with qa's generator (`tools.synth.make_fixtures(..., preset="placed_approx")`)
in a temporary folder; the truth is its `placed_approx` key: per position the true centre `positions_px` (the best
point: the disc's centre), the csv's own position under the true placement `csv_px`, the error; `cases` names the six
cases. The chain is the product's: profiles, a pick on one site (the truth's structure under the middle position,
the turn and flip the truth's, as the proposal, the other care area or the user gives them), `fit_sites` for the
others (level 2), `refine_positions` over the care area (level 3). The arithmetic is semlab.data.placement's.

Printed: `[refine whole]`, `[refine wiped]`, `[refine far row]`, `[refine flip]`, `[refine blank]`, `[refine turn]`,
`[refine best point]`, `[refine moves]`, `[refine timing]`."""
import multiprocessing
import os
import shutil
import tempfile
import time
import unittest
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from semlab.ml import MlError
from semlab.ml import profiles as pf
from semlab.ml import refine as rf
from tests.ml._budgets import check_budgets, quiet_baseline

try:
    from semlab.data import placement as P
    from tools.synth import make_fixtures
    from tests.ml.test_profiles import Site
except Exception as e:  # noqa: BLE001 - a half-written sibling may raise anything on import
    P = None
    _WHY = "needs semlab.data.placement and tools.synth: %s" % e

TOL = 0.5                # px: the refined point against the true centre
_FIX = {}
_CHAIN = {}


def fixture():
    """(root, truth['placed_approx']) of the placed_approx preset, made once a process."""
    if P is None:
        raise unittest.SkipTest(_WHY)
    if "fx" not in _FIX:
        tmp = tempfile.mkdtemp(prefix="semlab-ml-approx-")
        root = os.path.join(tmp, "fx")
        truth = make_fixtures(root, preset="placed_approx", seed=7)
        _FIX["fx"] = (tmp, root, truth["placed_approx"])
    return _FIX["fx"][1], _FIX["fx"][2]


def tearDownModule():
    if "fx" in _FIX:
        shutil.rmtree(_FIX.pop("fx")[0], ignore_errors=True)


def careareas():
    """(csv name, entry, care area, its truth entry, [Site]) over the preset."""
    root, truth = fixture()
    for name, e in sorted(truth["csv"].items()):
        df = pd.read_csv(os.path.join(root, *e["path"].split("/")))
        for ca, ce in sorted(e["careareas"].items()):
            yield name, e, ca, ce, [Site(root, e, df, s) for s in ce["sites"]]


class Chain(object):
    """The product's chain on one csv and care area: `pin` (on the first whole site without a shift of its own,
    the truth's structure under its middle position picked), `fits` (fit_sites over every site), `result`
    (refine_positions over every site, the blank one with no level-2 point), `srcrows` per site."""

    def __init__(self, name, e, ca, ce, sites, best_point=None):
        self.name, self.e, self.ca, self.ce, self.sites = name, e, ca, ce, sites
        pl = ce["placement"]
        first = next(s for s in sites if s.shift == (0.0, 0.0) and not e["sites"][str(s.site)]["blank"])
        prof, py, px = first.peaks()
        self.peaks = (py, px)
        at = len(first.xy) // 2
        self.pin = pf.pin(py, px, first.xy, first.truth_px[at, 1], first.truth_px[at, 0], at, first.size, P,
                          rotation=pl["turn_deg"], flip=pl["flip"], decide_flip=False)
        self.fits = pf.fit_sites(pf.SitesJob(self.pin.placement, first.size, None, prof.polarity_guess,
                                             [pf.SiteInput(s.site, s.image, s.xy) for s in sites], pf.arithmetic_of(P)))
        self.srcrows = {}
        rsites = []
        for s, f in zip(sites, self.fits.sites):
            off = f.offset if f.offset[0] == f.offset[0] else (0.0, 0.0)
            csv_px = np.asarray(P.place(s.xy, self.pin.placement, s.size, P.site_centre(s.xy), off))
            rows = np.array([r for r, _c, _r in e["sites"][str(s.site)]["positions_px"]])
            self.srcrows[s.site] = rows
            rsites.append(rf.RefineSite(s.site, s.image, f.grid_px, csv_px, rows))
        self.job = rf.RefineJob(rsites, (px.pitch_px, py.pitch_px), prof.polarity_guess, best_point=best_point,
                                matrix=self.pin.placement.matrix(), channel="internal")
        self.result = rf.refine_positions(self.job)

    def site(self, n):
        return next(s for s in self.sites if s.site == n)

    def refined(self, n):
        return next(r for r in self.result.sites if r.site == n)

    def whole(self, n):
        """Per position: its structure is whole (not wiped, not on a blank site)."""
        se = self.e["sites"][str(n)]
        if se["blank"]:
            return np.zeros(len(se["positions_px"]), dtype=bool)
        return ~np.isin(self.srcrows[n], se["wiped_srcrows"])


def chain(name, ca):
    if (name, ca) not in _CHAIN:
        for n, e, c, ce, sites in careareas():
            if (n, c) == (name, ca):
                _CHAIN[(n, c)] = Chain(n, e, c, ce, sites)
    return _CHAIN[(name, ca)]


def chains():
    root, truth = fixture()
    for name, e in sorted(truth["csv"].items()):
        for ca in sorted(e["careareas"]):
            yield chain(name, ca)


class WholeStructuresTest(unittest.TestCase):
    def test_every_whole_structure_within_half_a_pixel(self):
        """(a) Every whole structure (all but the wiped and the blank site's: 4257) is refined, found, within 0.5 px
        of its true centre, on every csv and care area; the per-care-area worst is printed (qa's own centroid check
        reads up to 0.54 px on LOT07_W02's pads of radius 5.8 px)."""
        n, worst, lines = 0, 0.0, []
        for c in chains():
            w_ca = 0.0
            for s in c.sites:
                r = c.refined(s.site)
                whole = c.whole(s.site)
                self.assertTrue(r.found[whole].all(), (c.name, c.ca, s.site, r.words))
                d = np.hypot(*(r.refined_px - s.truth_px)[whole].T)
                if len(d):
                    w_ca = max(w_ca, float(d.max()))
                n += int(whole.sum())
            worst = max(worst, w_ca)
            self.assertLess(w_ca, TOL, (c.name, c.ca, c.result.summary))
            lines.append("%s %s %.3f" % (c.name, c.ca, w_ca))
        self.assertEqual(n, 4257)
        print("\n[refine whole] %d whole structures, worst %.3f px from the true centre (tolerance %.1f); per care "
              "area: %s" % (n, worst, TOL, "; ".join(lines)))

    def test_moves_in_pixels_and_csv_units(self):
        """The move from the csv's position: refined minus csv_px in pixels; in csv units through the matrix (A @
        units = pixels), and those equal the truth's csv error (the true centre minus the csv's position, in csv
        units) within a fifth of a pitch (the fitted placement is not the truth's: its scale is fitted on the csv's
        approximate rows); the summary sentence reads as the tab prints it."""
        c = chain("LOT07_W02", "LE1000")
        a = np.asarray(c.pin.placement.matrix())
        worst = 0.0
        for s in c.sites:
            r = c.refined(s.site)
            se = c.e["sites"][str(s.site)]
            np.testing.assert_allclose(r.move_px, r.refined_px - r.csv_px, atol=1e-9)
            np.testing.assert_allclose(r.move_units @ a.T, r.move_px, atol=1e-9)
            err = np.array(se["csv_err_pitch"]) * np.array(c.ce["pitch_units"])     # csv = true + err
            d = np.abs(r.move_units + err)[r.found] / np.array(c.ce["pitch_units"])
            worst = max(worst, float(d.max()))
            self.assertLess(float(d.max()), 0.2, r.words)
        self.assertRegex(c.result.summary, r"^1800 positions: median \d+\.\d px, max \d+\.\d; 1 not found$")
        print("\n[refine moves] LOT07_W02 LE1000: %s; the move in csv units equals the truth's csv error within %.3f "
              "of a pitch" % (c.result.summary, worst))


class WipedTest(unittest.TestCase):
    def test_wiped_structures_not_found_and_kept_at_level_2(self):
        """(b) The three wiped structures (cases.wiped) are reported not found, kept at level 2 (their own row and
        column's crossing, within 1 px of where the structure was) and never within half a pitch of a neighbour."""
        root, truth = fixture()
        lines = []
        for w in truth["cases"]["wiped"]:
            c = chain(w["csv"], w["carearea"])
            r = c.refined(w["site"])
            i = int(np.flatnonzero(c.srcrows[w["site"]] == w["srcrow"])[0])
            self.assertFalse(bool(r.found[i]), r.words)
            np.testing.assert_array_equal(r.refined_px[i], r.level2_px[i])
            s = c.site(w["site"])
            self.assertLess(float(np.hypot(*(r.refined_px[i] - s.truth_px[i]))), 1.0)
            pitch = min(c.job.pitch_px)
            others = np.delete(s.truth_px, i, axis=0)
            near = float(np.hypot(*(others - r.refined_px[i]).T).min())
            self.assertGreater(near, 0.5 * pitch)
            self.assertIn("1 not found (kept at level 2)", r.words)
            lines.append("%s %s site %d srcrow %d: match %.2f, %.1f px from the nearest neighbour (pitch %.0f)"
                         % (w["csv"], w["carearea"], w["site"], w["srcrow"], r.match[i], near, pitch))
        self.assertEqual(len(lines), 3)
        print("\n[refine wiped] " + "; ".join(lines))


class FarRowTest(unittest.TestCase):
    def test_a_row_out_by_more_than_half_a_pitch_is_placed_by_order(self):
        """(c) LOT07_W01 LE500 design row 5: the csv puts it 0.59 to 0.67 of a pitch off, nearer row 6's
        structures; matched by order it is refined onto its own structures within 0.5 px, all 36."""
        root, truth = fixture()
        far = truth["cases"]["far_row"][0]
        c = chain(far["csv"], far["carearea"])
        n, worst, csv_off = 0, 0.0, []
        for s in c.sites:
            se = c.e["sites"][str(s.site)]
            row5 = np.array([rc[0] == far["design_row"] for rc in se["design_row_col"]])
            r = c.refined(s.site)
            d = np.hypot(*(r.refined_px - s.truth_px)[row5].T)
            self.assertTrue(r.found[row5].all())
            self.assertLess(float(d.max()), TOL)
            worst = max(worst, float(d.max()))
            n += int(row5.sum())
            csv_off.extend(np.abs(np.array(se["csv_err_pitch"])[row5, 1]).tolist())
        self.assertEqual(n, 36)
        self.assertGreater(min(csv_off), 0.5)
        print("\n[refine far row] %s %s design row %d: the csv %.2f to %.2f of a pitch off; all %d refined onto their "
              "own structures, worst %.3f px" % (far["csv"], far["carearea"], far["design_row"], min(csv_off),
                                                 max(csv_off), n, worst))


class FlipTest(unittest.TestCase):
    def test_gapped_flip_decided_by_the_fit(self):
        """(d) LOT08_W01 LE500 (a missing row and column in csv and image, flipped x): from (turn 0, flip none) the
        fit decides turn 0 + flip x, said "by the fit", from a pick in a corner or in the middle; its other care
        area (an even grid) stays undecided."""
        c = chain("LOT08_W01", "LE500")
        py, px = c.peaks
        s = next(x for x in c.sites if x.shift == (0.0, 0.0))
        for at in (0, len(s.xy) // 2, len(s.xy) - 1):
            pn = pf.pin(py, px, s.xy, s.truth_px[at, 1], s.truth_px[at, 0], at, s.size, P, rotation=0.0,
                        flip="none", decide_flip=True)
            self.assertTrue(pn.flip_decided, pn.flip_words)
            self.assertEqual((pn.rotation, pn.flip), (0.0, "x"))
            self.assertTrue(pn.flip_words.startswith("Decided by the fit"), pn.flip_words)
            self.assertLess(float(np.nanmax(np.abs(pn.grid_px - s.truth_px))), 1.0)
        even = chain("LOT08_W01", "LE1000")
        s2 = next(x for x in even.sites if x.shift == (0.0, 0.0))
        py2, px2 = even.peaks
        pn2 = pf.pin(py2, px2, s2.xy, s2.truth_px[0, 1], s2.truth_px[0, 0], 0, s2.size, P, rotation=0.0,
                     flip="none", decide_flip=True)
        self.assertFalse(pn2.flip_decided, pn2.flip_words)
        print("\n[refine flip] LOT08_W01 LE500: %s | LE1000: %s" % (pn.flip_words, pn2.flip_words))


class BlankTest(unittest.TestCase):
    def test_no_structure_nothing_proposed_or_refined(self):
        """(e) LOT07_W01 site 103 (no structure): the profiles find none, nothing is proposed, the site is not
        fitted, and no position of it is refined (no level-2 point)."""
        c = chain("LOT07_W01", "LE1000")
        s = c.site(103)
        _prof, py, px = s.peaks()
        self.assertFalse(py.found or px.found)
        o = pf.propose_orientation(py, px, s.xy)
        self.assertIsNone(o.turn)
        self.assertIn("nothing is proposed", o.words[0])
        f = next(x for x in c.fits.sites if x.site == 103)
        self.assertIn("not fitted", f.words)
        r = c.refined(103)
        self.assertFalse(r.found.any())
        self.assertTrue(np.isnan(r.refined_px).all())
        self.assertIn("54 without a level-2 point", r.words)
        self.assertIn("54 without a level-2 point", c.result.summary)
        print("\n[refine blank] LOT07_W01 site 103: %s | %s | %s" % (o.words[0], f.words, r.words))


class TurnByCountsTest(unittest.TestCase):
    def test_turn_by_pitch_counts_extents_or_not(self):
        """(f) Per care area, every site with structures: LOT07_W02 LE1000 turn 90 by the counts (30 x-lines, 20
        y-lines); LOT07_W02 LE500 90 by the extents (34 x 24); LOT07_W01 LE1000 0 by the extents (8 x 11);
        LOT08_W01 LE1000 cannot tell (about 10 x 10) and takes LE500's turn; the two care areas whose pitches
        differ are told by the pitch."""
        want = {("LOT07_W02", "LE1000"): (90.0, "counts"), ("LOT07_W02", "LE500"): (90.0, "extents"),
                ("LOT07_W01", "LE1000"): (0.0, "extents"), ("LOT08_W01", "LE1000"): (None, ""),
                ("LOT07_W01", "LE500"): (0.0, "pitch"), ("LOT08_W01", "LE500"): (0.0, "pitch")}
        told, lines = {}, []
        for name, e, ca, ce, sites in careareas():
            got = set()
            for s in sites:
                if e["sites"][str(s.site)]["blank"]:
                    continue
                _prof, py, px = s.peaks()
                o = pf.propose_orientation(py, px, s.xy)
                got.add((o.turn, o.by))
                self.assertLess(abs(o.px_per_unit / ce["placement"]["px_per_unit"] - 1.0), 0.05, o.words)
            self.assertEqual(got, {want[(name, ca)]}, (name, ca, o.words))
            told[(name, ca)] = o
            lines.append("%s %s: %s" % (name, ca, o.words[0]))
        self.assertEqual(pf.shared_turn([told[("LOT08_W01", "LE500")], told[("LOT08_W01", "LE1000")]]), 0.0)
        print("\n[refine turn] " + "\n[refine turn] ".join(lines))

    def test_square_pitch_equal_counts_cannot_tell(self):
        """A square pitch with as many rows as columns, the image holding exactly them: cannot tell."""
        xy = np.array([[x, y] for y in range(6) for x in range(6)], dtype=float) * 0.024
        pl = P.Placement(1000.0, 1000.0, 0.0, "none", 0.0, 0.0)
        size = (220, 220)
        img = _render(size, np.asarray(P.place(xy, pl, size, P.site_centre(xy))), 7.0)
        prof = pf.roi_profiles(img)
        o = pf.propose_orientation(pf.profile_peaks(prof.y, prof.polarity_guess, prof.y_start),
                                   pf.profile_peaks(prof.x, prof.polarity_guess, prof.x_start), xy)
        self.assertIsNone(o.turn)
        self.assertIn("one pitch and one count", o.words[0])

    def test_a_pick_that_leaves_rows_without_peaks_is_said(self):
        """LOT07_W02 LE1000 (the image holds exactly the csv's 30 x 20): a pick two peaks off along the x profile
        leaves two csv rows without a peak, and the words say so and which way the pick is off."""
        c = chain("LOT07_W02", "LE1000")
        s = next(x for x in c.sites if x.shift == (0.0, 0.0))
        py, px = c.peaks
        at = 0
        two = 2 * px.pitch_px if s.truth_px[at, 0] + 2 * px.pitch_px < px.centres[-1] else -2 * px.pitch_px
        pn = pf.pin(py, px, s.xy, s.truth_px[at, 1], s.truth_px[at, 0] + two, at, s.size, P,
                    rotation=90.0, flip="none", decide_flip=False)
        said = [w for w in pn.words if "no peak" in w]
        self.assertEqual(len(said), 1, pn.words)
        self.assertRegex(said[0], r"^csv rows \d+, \d+ have no peak on the x profile: the pick may be 2 peaks too "
                                  r"far (left|right) \(2 (left|right) puts every one on a peak\)\.$")
        right = pf.pin(py, px, s.xy, s.truth_px[at, 1], s.truth_px[at, 0], at, s.size, P, rotation=90.0,
                       flip="none", decide_flip=False)
        self.assertFalse([w for w in right.words if "no peak" in w], right.words)
        print("\n[refine turn] a pick 2 peaks off: %s" % said[0])


class BestPointTest(unittest.TestCase):
    def test_refined_point_is_the_disc_centre_not_the_spot(self):
        """(g) With the best point at the mean structure's centre, the refined point is the disc's centre (within
        0.5 px, test (a)); the mean structure's brightest pixel (the spot on the ring) lies 3 px or more from that
        centre, toward the truth's brightest_offset_px; a best point named there is found as that same point on
        every structure (each refined point moves by the same offset)."""
        root, truth = fixture()
        lines = []
        for bp in truth["cases"]["best_point"]:
            c = chain(bp["csv"], bp["carearea"])
            m = c.result.mean
            self.assertEqual(m.best_point, m.centre)
            self.assertLess(abs(m.centre[0] - m.origin[0]) + abs(m.centre[1] - m.origin[1]), 0.5)
            img = m.image if c.job.polarity == "bright" else -m.image
            iy, ix = np.unravel_index(int(np.argmax(img)), img.shape)
            off = np.array([ix - m.centre[0], iy - m.centre[1]])
            want = np.array(bp["brightest_offset_px"])
            self.assertGreater(float(np.hypot(*off)), 3.0, (bp, off))
            self.assertGreater(float(off @ want) / (np.hypot(*off) * np.hypot(*want)), 0.9, (bp, off))
            lines.append("%s %s: spot %.1f px from the centre (truth %.1f)" % (bp["csv"], bp["carearea"],
                                                                             np.hypot(*off), np.hypot(*want)))
        c = chain("LOT07_W01", "LE500")
        m = c.result.mean
        img = m.image
        iy, ix = np.unravel_index(int(np.argmax(img)), img.shape)
        named = rf.refine_positions(rf.RefineJob(c.job.sites, c.job.pitch_px, c.job.polarity,
                                                 best_point=(float(ix), float(iy)), matrix=c.job.matrix))
        for a, b in zip(c.result.sites, named.sites):
            f = a.found & b.found
            d = (b.refined_px - a.refined_px)[f]
            np.testing.assert_allclose(d, np.tile([ix - m.centre[0], iy - m.centre[1]], (len(d), 1)), atol=1e-6)
        with self.assertRaises(MlError):
            rf.refine_positions(rf.RefineJob(c.job.sites, c.job.pitch_px, best_point=(999.0, 0.0)))
        print("\n[refine best point] " + "; ".join(lines))


class LazyImagesTest(unittest.TestCase):
    """E-619: the profiles' site fit and the grid refine take a site's image as a function too (`lazyimg.image_of`)."""

    def test_functions_give_the_arrays_results(self):
        c = chain("LOT07_W02", "LE500")
        reads = []

        def lazy(a):
            def read():
                reads.append(1)
                return a
            return read
        fsites = [pf.SiteInput(s.site, lazy(s.image), s.xy) for s in c.sites]
        prof = pf.roi_profiles(c.sites[0].image)
        fits = pf.fit_sites(pf.SitesJob(c.pin.placement, c.sites[0].size, None, prof.polarity_guess, fsites,
                                        pf.arithmetic_of(P)))
        self.assertEqual(len(reads), len(c.sites))
        for a, b in zip(fits.sites, c.fits.sites):
            self.assertEqual((a.site, a.offset), (b.site, b.offset))
            self.assertEqual(float(np.nanmax(np.abs(np.asarray(a.grid_px) - np.asarray(b.grid_px)))), 0.0)
        del reads[:]
        rsites = [rf.RefineSite(s.site, lazy(s.image), s.start_px, s.csv_px, s.keys) for s in c.job.sites]
        job = rf.RefineJob(rsites, c.job.pitch_px, c.job.polarity, best_point=c.job.best_point, matrix=c.job.matrix,
                           channel="internal")
        res = rf.refine_positions(job)
        # W14 (E-645): no padded copy is kept between steps, so a function image is read once for the mean at level 2
        # and once per round (it was once in all, with a padded copy and an FFT cache per site kept to the end)
        self.assertEqual(len(reads), len(c.sites) * (1 + res.rounds))
        d = max(float(np.nanmax(np.abs(a.refined_px - b.refined_px))) for a, b in zip(res.sites, c.result.sites))
        print("\n[lazy images] %d site fits and %d grid reads through functions: refined points differ by %g px" % (
            len(fits.sites), len(reads), d))
        self.assertEqual(d, 0.0)
        self.assertEqual([a.found.tolist() for a in res.sites], [b.found.tolist() for b in c.result.sites])


class MeanStructureTest(unittest.TestCase):
    def test_mean_structure_alone(self):
        """`mean_structure` of the level-2 points: about one pitch each way, its centre near its middle pixel."""
        c = chain("LOT07_W02", "LE500")
        m = rf.mean_structure([s.image for s in c.job.sites], [s.start_px for s in c.job.sites], c.job.pitch_px,
                              c.job.polarity, channel="internal")
        hx, hy = int(c.job.pitch_px[0] // 2), int(c.job.pitch_px[1] // 2)
        self.assertEqual(m.image.shape, (2 * hy + 1, 2 * hx + 1))
        self.assertEqual(m.n_used, 1800)
        self.assertLess(abs(m.centre[0] - hx) + abs(m.centre[1] - hy), 1.5)
        self.assertIn("of internal", m.words)
        with self.assertRaises(MlError):
            rf.mean_structure([c.job.sites[0].image], [np.full((3, 2), np.nan)], c.job.pitch_px)


class TimingTest(unittest.TestCase):
    def test_600_positions_on_a_2048_image_as_a_job(self):
        """600 positions (30 x 20, pitch 64 x 90 px) on a 2048 px image, level 2 up to 3 px off and the csv up to 20
        px: through a spawned worker the same answer; refined within 0.5 px of the truth; in under 2 s."""
        os.environ["OPENBLAS_NUM_THREADS"] = "1"
        os.environ["OMP_NUM_THREADS"] = "1"
        os.environ["MKL_NUM_THREADS"] = "1"
        rng = np.random.RandomState(5)
        cc, rr = np.meshgrid(np.arange(30), np.arange(20))
        truth = np.column_stack([90.0 + 64.0 * cc.ravel(), 120.0 + 90.0 * rr.ravel()]) + rng.uniform(0, 1, (600, 2))
        img = _render((2048, 2048), truth, 18.0, seed=5)
        start = truth + rng.uniform(-3, 3, truth.shape)
        csv = truth + rng.uniform(-20, 20, truth.shape)
        job = rf.RefineJob([rf.RefineSite(1, img, start, csv)], (64.0, 90.0), "bright")
        with ProcessPoolExecutor(max_workers=1, mp_context=multiprocessing.get_context("spawn")) as ex:
            remote = ex.submit(rf.refine_positions, job).result(timeout=300)
        here = rf.refine_positions(job)
        np.testing.assert_array_equal(remote.sites[0].refined_px, here.sites[0].refined_px)
        self.assertTrue(here.sites[0].found.all(), here.summary)
        worst = float(np.hypot(*(here.sites[0].refined_px - truth).T).max())
        self.assertLess(worst, TOL)
        base = [quiet_baseline()]
        times = []
        for _ in range(3):
            t0 = time.perf_counter()
            rf.refine_positions(job)
            times.append(time.perf_counter() - t0)
        base.append(quiet_baseline())
        dt = float(np.median(times))
        print("\n[refine timing] 600 positions on 2048 x 2048 (pitch 64 x 90 px): %.3f s, %d rounds, worst %.3f px; "
              "%s" % (dt, here.rounds, worst, here.summary))
        check_budgets(self, [(dt, 2.0, "refine 600 positions on a 2048 px image")], base)


def _render(size, pts, radius, seed=0):
    """Discs of `radius` px at `pts` (col, row) with a darker core and a bright spot on the rim toward -x -y (the
    brightest pixel off the centre), on a ground, with noise; drawn patch by patch."""
    w, h = size
    img = np.full((h, w), 0.2)
    span = int(np.ceil(radius + 2))
    for u, v in pts:                                   # a loop over structures (patches)
        c0, c1 = max(0, int(u) - span), min(w, int(u) + span + 2)
        r0, r1 = max(0, int(v) - span), min(h, int(v) + span + 2)
        cc, rr = np.meshgrid(np.arange(c0, c1, dtype=float), np.arange(r0, r1, dtype=float))
        d = np.hypot(cc - u, rr - v)
        lev = 0.2 + 0.5 * np.clip(radius - d + 0.5, 0, 1) - 0.2 * np.clip(0.5 * radius - d + 0.5, 0, 1)
        sp = np.hypot(cc - u + 0.7 * radius * 0.707, rr - v + 0.7 * radius * 0.707)
        lev = lev + (0.95 - lev) * np.clip(0.15 * radius - sp + 0.5, 0, 1)
        img[r0:r1, c0:c1] = lev
    return (img + np.random.RandomState(seed).normal(0.0, 0.02, img.shape)).astype(np.float32)


if __name__ == "__main__":
    unittest.main()
