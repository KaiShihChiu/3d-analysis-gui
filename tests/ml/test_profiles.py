"""Placement by profiles (decisions D-52, D-53 level 2; plan item W8-ml-profiles), on qa's `placed` preset.

The fixture is made once per process with qa's generator (`tools.synth.make_fixtures(..., preset="placed")`) in a
temporary folder; the truth is its `placed` key. The arithmetic is semlab.data.placement's (one arithmetic: every
pixel compared goes through `place`). Printed: `[profiles scale]`, `[profiles pin]`, `[profiles sites]`,
`[profiles turn]`, `[profiles timing]`."""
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

from semlab.ml import MlError
from semlab.ml import profiles as pf
from tests.ml._budgets import check_budgets, quiet_baseline

try:
    from semlab.data import placement as P
    from tools.synth import images as synth_images
    from tools.synth import make_fixtures
except Exception as e:  # noqa: BLE001 - a half-written sibling may raise anything on import
    P = None
    _WHY = "needs semlab.data.placement and tools.synth: %s" % e

_FIX = {}
SCALE_TOL = 0.005        # the pitch gives px_per_unit within 0.5 %
PIN_TOL = 0.5            # px: the pinned placement against the truth's, every position
SHIFT_TOL = 1.0          # px: the other sites' own offsets against site_shift_px


def fixture():
    """(root, truth['placed']) of the placed preset, made once a process."""
    if P is None:
        raise unittest.SkipTest(_WHY)
    if "placed" not in _FIX:
        tmp = tempfile.mkdtemp(prefix="semlab-ml-placed-")
        root = os.path.join(tmp, "fx")
        truth = make_fixtures(root, preset="placed", seed=7)
        _FIX["placed"] = (tmp, root, truth["placed"])
    return _FIX["placed"][1], _FIX["placed"][2]


def tearDownModule():
    if "placed" in _FIX:
        shutil.rmtree(_FIX.pop("placed")[0], ignore_errors=True)


class Site(object):
    """One site of the truth: its csv positions (csv row order), truth pixels, image (data bar cut off)."""

    def __init__(self, root, entry, df, site, channel="internal"):
        se = entry["sites"][str(site)]
        self.site = int(site)
        rows = [r for r, _c, _r in se["positions_px"]]
        self.truth_px = np.array([[c, r] for _s, c, r in se["positions_px"]], dtype=np.float64)
        self.xy = df.iloc[rows][["WAFERXREL", "WAFERYREL"]].to_numpy(dtype=np.float64)
        self.shift = tuple(float(v) for v in se["shift_px"])
        self.size = (int(entry["image_size"][0]), int(entry["image_size"][1]))
        folder = os.path.join(root, *entry["image_folder"].split("/"))
        if channel == "sumExternal":
            arr = np.mean([self._load(folder, ch) for ch in ("topo1", "topo2", "topo3", "topo4")], axis=0)
        else:
            arr = self._load(folder, channel)
        self.image = arr[:-synth_images.DATA_BAR_ROWS].astype(np.float32)

    def _load(self, folder, ch):
        with Image.open(os.path.join(folder, synth_images.image_name(ch, self.site))) as img:
            return np.asarray(img).astype(np.float64)

    def peaks(self, roi=None, polarity=None):
        prof = pf.roi_profiles(self.image, roi)
        pol = polarity or prof.polarity_guess
        return (prof, pf.profile_peaks(prof.y, pol, prof.y_start), pf.profile_peaks(prof.x, pol, prof.x_start))

    def pin_truth(self, ce, roi=None, polarity=None, at=0):
        """Pin the peak under the truth's pixel of position `at` to that position's row and column, with the
        truth's turn and flip."""
        _prof, py, px = self.peaks(roi, polarity)
        pl = ce["placement"]
        return pf.pin(py, px, self.xy, self.truth_px[at, 1], self.truth_px[at, 0], self.xy[at], self.size, P,
                      rotation=pl["turn_deg"], flip=pl["flip"], decide_flip=False)


def each_carearea():
    """(csv name, entry, care area, its truth entry, [Site]) over the preset."""
    root, truth = fixture()
    for name, e in sorted(truth["csv"].items()):
        df = pd.read_csv(os.path.join(root, *e["path"].split("/")))
        for ca, ce in sorted(e["careareas"].items()):
            yield name, e, ca, ce, [Site(root, e, df, s) for s in ce["sites"]]


def truth_placement(ce, site):
    pl = ce["placement"]
    return P.Placement(pl["px_per_unit"], pl["px_per_unit"], float(pl["turn_deg"]), pl["flip"],
                       float(pl["offset_px"][0]) + site.shift[0], float(pl["offset_px"][1]) + site.shift[1])


class ScaleTest(unittest.TestCase):
    def test_pitch_gives_px_per_unit(self):
        """Every csv, care area and site: the profiles' pitch over the csv's pitch is px_per_unit within 0.5 %, and
        the words name the csv's unit and pixel size."""
        worst = 0.0
        for name, e, ca, ce, sites in each_carearea():
            k = ce["placement"]["px_per_unit"]
            for s in sites:
                _prof, py, px = s.peaks()
                self.assertTrue(py.found and px.found, (name, ca, s.site, py.words, px.words))
                o = pf.propose_orientation(py, px, s.xy)
                err = abs(o.px_per_unit / k - 1.0)
                worst = max(worst, err)
                self.assertLess(err, SCALE_TOL, (name, ca, s.site, o.words))
                for sc in (o.scale_y_profile, o.scale_x_profile):
                    self.assertEqual(sc.unit, e["unit"], sc.words)
                    self.assertAlmostEqual(sc.nm_per_px, e["nm_per_px"], delta=0.005 * e["nm_per_px"])
                    self.assertIn("px per unit (csv in %s at" % e["unit"], sc.words)
        print("\n[profiles scale] worst |pitch scale / truth - 1| over 32 sites: %.4f %%" % (100 * worst))

    def test_words_and_typed_check(self):
        s = pf.scale_from_pitch(24.0, 0.024)
        self.assertEqual(s.words, "pitch 24.0 px; csv pitch 0.024 -> 1000 px per unit (csv in um at 1 nm/px)")
        s = pf.scale_from_pitch(48.0, 0.000024, nm_per_px=0.5, unit="mm")
        self.assertEqual((s.unit, round(s.nm_per_px, 6)), ("mm", 0.5))
        self.assertIn("(+0.0 %)", s.words)
        with self.assertRaises(MlError):
            pf.scale_from_pitch(0.0, 1.0)


class PinTest(unittest.TestCase):
    def test_truth_peak_pinned_gives_truth_placement(self):
        """With the truth's peak pinned to its row and column, place() of the pin's placement equals the truth's
        pixels within 0.5 px at every position, every csv, care area and site; the placement's fields equal the
        truth's (offset with the site's own shift)."""
        worst = 0.0
        for name, e, ca, ce, sites in each_carearea():
            for s in sites:
                pn = s.pin_truth(ce)
                got = np.asarray(P.place(s.xy, pn.placement, s.size, P.site_centre(s.xy)))
                np.testing.assert_allclose(got, pn.placed_px, atol=1e-9)
                d = float(np.abs(got - s.truth_px).max())
                worst = max(worst, d)
                self.assertLess(d, PIN_TOL, (name, ca, s.site))
                tp = truth_placement(ce, s)
                self.assertEqual((pn.placement.rotation, pn.placement.flip), (tp.rotation, tp.flip))
                self.assertLess(abs(pn.placement.offset_x - tp.offset_x), PIN_TOL)
                self.assertLess(abs(pn.placement.offset_y - tp.offset_y), PIN_TOL)
                self.assertLess(abs(pn.placement.scale_x / tp.scale_x - 1), SCALE_TOL)
                self.assertLess(abs(pn.placement.scale_y / tp.scale_y - 1), SCALE_TOL)
                # the store takes it: a Placement that passes its own check
                self.assertIsInstance(pn.placement, P.Placement)
                pn.placement.check()
                # level 2 of D-53: the crossings sit on the structures (the csv's 0.2 nm jitter is in the truth)
                self.assertLess(float(np.nanmax(np.abs(pn.grid_px - s.truth_px))), 1.0, (name, ca, s.site))
                self.assertFalse(np.isnan(pn.grid_px).any())
        print("\n[profiles pin] worst distance of the pinned placement from the truth: %.3f px (tolerance %.1f)"
              % (worst, PIN_TOL))

    def test_a_click_near_a_peak_snaps_and_any_position_pins(self):
        name, e, ca, ce, sites = next(x for x in each_carearea() if x[0] == "LOT05_W02" and x[2] == "LE500")
        s = sites[0]
        ref = s.pin_truth(ce)
        for at in (0, 7, len(s.xy) - 1):
            _prof, py, px = s.peaks()
            pl = ce["placement"]
            pn = pf.pin(py, px, s.xy, s.truth_px[at, 1] + 9.0, s.truth_px[at, 0] - 8.0, s.xy[at], s.size, P,
                        rotation=pl["turn_deg"], flip=pl["flip"], decide_flip=False)
            self.assertLess(float(np.abs(pn.placed_px - ref.placed_px).max()), 0.05)

    def test_ticks_say_what_the_csv_is_worth(self):
        name, e, ca, ce, sites = next(x for x in each_carearea() if x[0] == "LOT05_W01" and x[2] == "LE500")
        pn = sites[0].pin_truth(ce)
        self.assertEqual(len(pn.rows.tick_px), 4)
        self.assertEqual(len(pn.cols.tick_px), 6)
        self.assertLess(float(np.abs(pn.rows.distance_px).max()), 1.0)
        self.assertTrue(pn.words[0].startswith("4 csv rows on the y profile; the csv sits "), pn.words[0])
        self.assertIn("(pitch 32.0 px)", pn.words[0])
        self.assertTrue(pn.words[1].startswith("6 csv columns on the x profile"), pn.words[1])
        # the comb one peak at a time: the pinned one and a neighbour (the ring of pads around the site)
        shifts = [c.shift for c in pn.rows.candidates]
        self.assertIn(0, shifts)
        self.assertTrue(set(shifts) & {-1, 1}, shifts)

    def test_roi_sumexternal_and_dark(self):
        """A ROI box, sumExternal (the mean of the four Topography files) and the image turned over (dark
        structures, guessed dark) place the same."""
        root, truth = fixture()
        e = truth["csv"]["LOT06_W01"]
        ce = e["careareas"]["LE500"]
        df = pd.read_csv(os.path.join(root, *e["path"].split("/")))
        s = Site(root, e, df, 1)
        ref = s.pin_truth(ce)
        self.assertLess(float(np.abs(ref.placed_px - s.truth_px).max()), PIN_TOL)
        roi = (20, 30, s.size[0] - 15, s.size[1] - 40)
        a = s.pin_truth(ce, roi=roi)
        self.assertLess(float(np.abs(a.placed_px - s.truth_px).max()), PIN_TOL)
        ext = Site(root, e, df, 1, channel="sumExternal")
        b = ext.pin_truth(ce)
        self.assertLess(float(np.abs(b.placed_px - s.truth_px).max()), PIN_TOL)
        s.image = (s.image.max() - s.image).astype(np.float32)
        prof = pf.roi_profiles(s.image)
        self.assertEqual(prof.polarity_guess, "dark")
        c = s.pin_truth(ce)
        self.assertLess(float(np.abs(c.placed_px - s.truth_px).max()), PIN_TOL)


class TurnAndFlipTest(unittest.TestCase):
    def test_turn_proposed(self):
        """LOT06_W01 (turned 90, flipped x): LE500 (pitches 24 x 32) is proposed turn 90; LE1000 (28 x 28, and 5
        rows by 5 columns: the counts cannot tell either, W8-ml-refine) cannot tell and takes the csv's turn from
        LE500 (`shared_turn`); every other csv is proposed no turn where its pitches tell. The flip is never told by
        the pitches. (The turn by the counts, 30 x 20 at one pitch, is qa's placed_approx: tests/ml/test_refine.)"""
        told = {}
        for name, e, ca, ce, sites in each_carearea():
            for s in sites:
                _prof, py, px = s.peaks()
                o = pf.propose_orientation(py, px, s.xy)
                told.setdefault(name, {}).setdefault(ca, set()).add(o.turn)
                self.assertEqual(o.flip, "none")
                if o.turn is None:
                    self.assertIn("one pitch and one count", o.words[0])
                    self.assertIn("the csv has 5 rows and 5 columns", o.words[0])
        self.assertEqual(told["LOT06_W01"]["LE500"], {90.0})
        self.assertEqual(told["LOT06_W01"]["LE1000"], {None})
        for name in ("LOT05_W01", "LOT05_W02"):
            self.assertEqual(told[name]["LE500"], {0.0})
            self.assertEqual(told[name]["LE1000"], {None})
        self.assertEqual(told["LOT06_W02"]["LE500"], {0.0})
        o90 = pf.Orientation(90.0, 90.0, "none", None, None, 1.0, [])
        onone = pf.Orientation(None, 0.0, "none", None, None, 1.0, [])
        self.assertEqual(pf.shared_turn([o90, onone]), 90.0)
        self.assertIsNone(pf.shared_turn([onone]))
        print("\n[profiles turn] LOT06_W01: LE500 proposed %s, LE1000 %s (5 x 5 at one pitch: neither the pitches "
              "nor the counts tell) -> shared %s" % (sorted(told["LOT06_W01"]["LE500"]),
                                                     sorted(told["LOT06_W01"]["LE1000"], key=str),
                                                     pf.shared_turn([o90, onone])))

    def test_flip_of_an_even_grid_is_undecided(self):
        """LOT06_W01 pinned from the proposal (turn 90, flip none) with the fit asked to decide: the csv's spacing
        is even, so the flip stays undecided and is said so; with flip x given it is the truth."""
        root, truth = fixture()
        e = truth["csv"]["LOT06_W01"]
        df = pd.read_csv(os.path.join(root, *e["path"].split("/")))
        for ca in ("LE500", "LE1000"):
            ce = e["careareas"][ca]
            s = Site(root, e, df, ce["sites"][1])
            _prof, py, px = s.peaks()
            pn = pf.pin(py, px, s.xy, s.truth_px[0, 1], s.truth_px[0, 0], s.xy[0], s.size, P, rotation=90.0,
                        flip="none", decide_flip=True)
            self.assertFalse(pn.flip_decided)
            self.assertTrue(pn.flip_words.startswith("Undecided"), pn.flip_words)
            self.assertEqual((pn.rotation, pn.flip), (90.0, "none"))
            self.assertGreater(float(np.abs(pn.placed_px - s.truth_px).max()), 10.0)
            right = s.pin_truth(ce)
            self.assertLess(float(np.abs(right.placed_px - s.truth_px).max()), PIN_TOL)
        print("\n[profiles turn] LOT06_W01 flip: undecided by the fit (even csv spacing): %s" % pn.flip_words)

    def test_flip_decided_where_the_csv_is_uneven(self):
        """A grid with a missing row and column in the csv and on the image, mirrored in x: from (0, none) the fit
        decides flip x; the same grid even stays undecided."""
        xs = np.array([0, 1, 3, 4, 5]) * 0.020          # um, one column skipped
        ys = np.array([0, 1, 2, 4]) * 0.030              # one row skipped
        xy = np.array([[x, y] for y in ys for x in xs]) + np.array([100.0, 200.0])
        truth = P.Placement(1000.0, 1000.0, 0.0, "x", 3.0, -2.0)
        size = (260, 240)
        img = render(size, P.place(xy, truth, size, P.site_centre(xy)), 6.0)
        prof = pf.roi_profiles(img)
        py = pf.profile_peaks(prof.y, prof.polarity_guess)
        px = pf.profile_peaks(prof.x, prof.polarity_guess)
        tpx = np.asarray(P.place(xy, truth, size, P.site_centre(xy)))
        pn = pf.pin(py, px, xy, tpx[0, 1], tpx[0, 0], xy[0], size, P, rotation=0.0, flip="none")
        self.assertTrue(pn.flip_decided, pn.flip_words)
        self.assertEqual((pn.rotation, pn.flip), (0.0, "x"))
        self.assertLess(float(np.abs(pn.placed_px - tpx).max()), PIN_TOL)
        self.assertTrue(pn.flip_words.startswith("Decided by the fit"), pn.flip_words)
        even = np.array([[x, y] for y in np.arange(4) * 0.03 for x in np.arange(5) * 0.02])
        img2 = render(size, P.place(even, truth, size, P.site_centre(even)), 6.0)
        prof2 = pf.roi_profiles(img2)
        t2 = np.asarray(P.place(even, truth, size, P.site_centre(even)))
        pn2 = pf.pin(pf.profile_peaks(prof2.y), pf.profile_peaks(prof2.x), even, t2[0, 1], t2[0, 0], even[0], size,
                     P)
        self.assertFalse(pn2.flip_decided)


def disturbed(xy, pitch, seed, per_row=0.25, per_position=0.08):
    """A copy of a site's csv positions as an approximate csv (D-53): every csv row and column moved by up to
    `per_row` of its pitch, every position by up to `per_position` of a pitch more (each position within a third
    of a pitch); and its ROW and COL (from the exact positions, as the data layer's grid counts them)."""
    rng = np.random.RandomState(seed)
    ax = pf.csv_axes(xy)
    out = xy.copy()
    for a in (0, 1):
        move = rng.uniform(-per_row, per_row, len(ax[a].values)) * pitch[a]
        out[:, a] += move[ax[a].labels]
        out[:, a] += rng.uniform(-per_position, per_position, len(xy)) * pitch[a]
    frame = pd.DataFrame({"WAFERXREL": out[:, 0], "WAFERYREL": out[:, 1], "ROW": ax[1].labels, "COL": ax[0].labels})
    return out, frame


class ApproximateCsvTest(unittest.TestCase):
    def test_rows_match_by_order_whatever_the_csv_error(self):
        """Every csv and care area, 10 seeds: the csv's rows and columns moved by up to 0.25 of a pitch and each
        position by 0.08 more (a third in all): pinned at the same pick, every position's level-2 point is the same peak
        crossing as with the exact csv, and the other sites' rows all find their peaks."""
        n = 0
        for name, e, ca, ce, sites in each_carearea():
            pitch = ce["pitch_units"]
            first = next(s for s in sites if s.shift == (0.0, 0.0))
            exact = first.pin_truth(ce)
            _prof, py, px = first.peaks()
            pl = ce["placement"]
            for seed in range(10):
                _xy, frame = disturbed(first.xy, pitch, seed)
                pn = pf.pin(py, px, frame, first.truth_px[0, 1], first.truth_px[0, 0], 0, first.size, P,
                            rotation=pl["turn_deg"], flip=pl["flip"], decide_flip=False)
                np.testing.assert_array_equal(pn.grid_px, exact.grid_px)
                self.assertEqual((pn.rotation, pn.flip), (pl["turn_deg"], pl["flip"]))
                job = pf.SitesJob(pn.placement, first.size, None, "bright",
                                  [pf.SiteInput(s.site, s.image, disturbed(s.xy, pitch, 100 + seed)[1])
                                   for s in sites], pf.arithmetic_of(P))
                for s, f in zip(sites, pf.fit_sites(job).sites):
                    self.assertEqual((f.rows_on, f.cols_on), (f.n_rows, f.n_cols), f.words)
                    self.assertFalse(np.isnan(f.grid_px).any())
                    # level 2 sits on the structures (the csv's 0.2 nm jitter stays in the truth)
                    self.assertLess(float(np.abs(f.grid_px - s.truth_px).max()), 1.0, (name, ca, seed, f.words))
                n += 1
        print("\n[profiles approximate] %d pins of a csv out by up to a third of a pitch: every level-2 point on its "
              "own structure" % n)

    def test_csv_axis_counts_gaps(self):
        ax = pf.csv_axis([0.0, 0.03, 0.03, 0.06, 0.12, 0.12])
        self.assertEqual(list(ax.steps), [0, 1, 2, 4])
        self.assertAlmostEqual(ax.pitch, 0.03)
        self.assertFalse(ax.even)
        self.assertEqual(list(ax.labels), [0, 1, 1, 2, 3, 3])
        lab = pf.csv_axis([0.1, 0.0, 0.21, 0.29], labels=[7, 3, 9, 11])
        self.assertEqual(list(lab.labels), [1, 0, 2, 3])
        self.assertEqual(list(lab.steps), [0, 1, 2, 3])
        self.assertTrue(pf.csv_axis([1.0, 2.0, 3.0]).even)


class OtherSitesTest(unittest.TestCase):
    def test_other_sites_offsets_equal_their_shift(self):
        """Pinned on the first site without a shift of its own; the job fits every site of the csv and care area:
        each site's own offset equals site_shift_px within 1 px, and every site sits well."""
        worst = 0.0
        lines = []
        for name, e, ca, ce, sites in each_carearea():
            first = next(s for s in sites if s.shift == (0.0, 0.0))
            pn = first.pin_truth(ce)
            job = pf.SitesJob(pn.placement, first.size, None, pf.roi_profiles(first.image).polarity_guess,
                              [pf.SiteInput(s.site, s.image, s.xy) for s in sites], pf.arithmetic_of(P))
            res = pf.fit_sites(job)
            for s, f in zip(sites, res.sites):
                self.assertEqual(f.site, s.site)
                self.assertTrue(f.ok, f.words)
                d = max(abs(f.offset[0] - s.shift[0]), abs(f.offset[1] - s.shift[1]))
                worst = max(worst, d)
                self.assertLess(d, SHIFT_TOL, (name, ca, f.words, s.shift))
                # the stored record: placement + the site's own offset gives the truth's pixels
                got = np.asarray(P.place(s.xy, pn.placement, s.size, P.site_centre(s.xy), f.offset))
                self.assertLess(float(np.abs(got - s.truth_px).max()), SHIFT_TOL)
            lines.append("%s %s: %s" % (name, ca, res.words))
        print("\n[profiles sites] worst own offset against site_shift_px: %.3f px; %s" % (worst, "; ".join(lines)))

    def test_job_runs_in_a_spawned_process_within_budget(self):
        """The job pickles into a spawned worker and gives the same answer; 8 sites of 448 px in under 2 s."""
        os.environ["OPENBLAS_NUM_THREADS"] = "1"
        os.environ["OMP_NUM_THREADS"] = "1"
        os.environ["MKL_NUM_THREADS"] = "1"
        name, e, ca, ce, sites = next(x for x in each_carearea() if x[0] == "LOT05_W02" and x[2] == "LE500")
        pn = sites[0].pin_truth(ce)
        eight = [pf.SiteInput(s.site, s.image, s.xy) for s in sites + sites]
        job = pf.SitesJob(pn.placement, sites[0].size, None, "bright", eight, pf.arithmetic_of(P))
        with ProcessPoolExecutor(max_workers=1, mp_context=multiprocessing.get_context("spawn")) as ex:
            remote = ex.submit(pf.fit_sites, job).result(timeout=120)
        here = pf.fit_sites(job)
        self.assertEqual([f.offset for f in remote.sites], [f.offset for f in here.sites])
        base = [quiet_baseline()]
        t0 = _clock()
        for _ in range(3):
            pf.fit_sites(job)
        dt = (_clock() - t0) / 3.0
        base.append(quiet_baseline())
        print("\n[profiles timing] fit of 8 sites of 448 px: %.3f s" % dt)
        check_budgets(self, [(dt, 2.0, "the fit of 8 sites (448 px) in the job")], base)


class NoStructureTest(unittest.TestCase):
    def test_no_structure_says_so_and_proposes_nothing(self):
        rng = np.random.RandomState(3)
        for img in (rng.normal(100.0, 5.0, (300, 280)).astype(np.float32), np.full((200, 200), 7.0, np.float32)):
            prof = pf.roi_profiles(img)
            py = pf.profile_peaks(prof.y, prof.polarity_guess)
            px = pf.profile_peaks(prof.x, prof.polarity_guess)
            for p in (py, px):
                self.assertFalse(p.found)
                self.assertEqual(len(p.centres), 0)
                self.assertTrue(p.words.startswith(("No repeating structure", "The profile is flat")), p.words)
            xy = np.array([[x, y] for y in range(4) for x in range(5)], dtype=float) * 0.03
            o = pf.propose_orientation(py, px, xy)
            self.assertIsNone(o.turn)
            self.assertTrue(math.isnan(o.px_per_unit))
            self.assertIn("nothing is proposed", o.words[0])
            with self.assertRaises(MlError):
                pf.pin(py, px, xy, 10.0, 10.0, xy[0], (280, 300), P)
            job = pf.SitesJob(P.Placement(1000.0, 1000.0), (img.shape[1], img.shape[0]), None, "bright",
                              [pf.SiteInput(5, img, xy)], pf.arithmetic_of(P))
            f = pf.fit_sites(job).sites[0]
            self.assertFalse(f.ok)
            self.assertTrue(math.isnan(f.offset[0]))
            self.assertIn("not fitted", f.words)

    def test_white_noise_profiles_find_nothing(self):
        """40 seeds of a noise image (the projection of pixel noise): no structure found in any profile."""
        found = 0
        for seed in range(40):
            img = np.random.RandomState(seed).normal(100.0, 5.0, (224 + 8 * seed, 448)).astype(np.float32)
            prof = pf.roi_profiles(img)
            for pol in pf.POLARITIES:
                found += pf.profile_peaks(prof.y, pol).found + pf.profile_peaks(prof.x, pol).found
        self.assertEqual(found, 0)


class TimingTest(unittest.TestCase):
    def test_profiles_and_peaks_of_a_2048_image(self):
        """roi_profiles and both profile_peaks of a 2048 x 2048 float32 image under 50 ms."""
        n = 2048
        t = np.arange(n, dtype=np.float32)
        img = (100.0 + 50.0 * ((np.cos(2 * np.pi * t / 37.0)[:, None] > 0.3)
                               & (np.cos(2 * np.pi * t / 41.0)[None, :] > 0.3))).astype(np.float32)
        img += np.random.RandomState(1).normal(0, 3.0, img.shape).astype(np.float32)

        def run():
            prof = pf.roi_profiles(img)
            return (pf.profile_peaks(prof.y, prof.polarity_guess), pf.profile_peaks(prof.x, prof.polarity_guess))

        py, px = run()                                     # scipy's import outside the timing
        self.assertAlmostEqual(py.pitch_px, 37.0, delta=0.1)
        self.assertAlmostEqual(px.pitch_px, 41.0, delta=0.1)
        base = [quiet_baseline()]
        times = []
        for _ in range(5):
            t0 = _clock()
            run()
            times.append(_clock() - t0)
        base.append(quiet_baseline())
        dt = float(np.median(times))
        print("\n[profiles timing] profiles and peaks of 2048 x 2048: median %.1f ms" % (1000 * dt))
        check_budgets(self, [(dt, 0.05, "profiles and peaks of a 2048 px image")], base)


def _clock():
    import time
    return time.perf_counter()


def render(size, pts, radius, background=0.2, level=0.7, noise=0.01, seed=0):
    """Bright discs of `radius` px at `pts` (col, row) on a ground, with a little noise."""
    w, h = size
    cc, rr = np.meshgrid(np.arange(w, dtype=float), np.arange(h, dtype=float))
    img = np.full((h, w), background)
    for u, v in pts:                                   # a loop over structures (tens)
        d = np.hypot(cc - u, rr - v)
        img = np.maximum(img, background + (level - background) * np.clip(radius - d + 0.5, 0.0, 1.0))
    return (img + np.random.RandomState(seed).normal(0.0, noise, img.shape)).astype(np.float32)


if __name__ == "__main__":
    unittest.main()
