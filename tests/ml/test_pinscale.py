"""The pin's scale on an approximate csv (plan item W8-ml-pin-scale; inbox E-521, qa's D4).

The csv is the side with the error (D-53: each row out by up to half a pitch) and the peaks are exact, so the scale is
the csv's rows fitted on the lines they took by order (`profiles.one_scale`), never the pixels fitted on the csv's
coordinates (the csv's error sat in that fit's x and pulled the scale 0.45 % to 6.84 % low). The fit alone is still
1 to 4 % off on 6 to 12 rows whose errors lean with the row number by chance, so the owner's pixel size (1 or 0.5 nm
per pixel, csv in um or mm) is taken where the fit cannot tell it from its own (within 3 standard errors).

On qa's `placed_approx` (tests/ml/test_refine's fixture) every csv, care area and whole site; on `placed`
(tests/ml/test_profiles' fixture) seeded copies of each care area's csv disturbed per row and column by up to a third
and up to a half of a pitch, and one with a whole row 0.6 of a pitch off. Printed: `[pin scale approx]`,
`[pin scale disturbed]`, `[pin scale far row]`, `[pin scale off candidate]`, `[pin scale words]`, `[pin scale timing]`."""
import atexit
import time
import unittest

import numpy as np
import pandas as pd

from semlab.ml import profiles as pf
from tests.ml import test_profiles as tp
from tests.ml import test_refine as tr

try:
    from semlab.data import placement as P
except Exception as e:  # noqa: BLE001 - a half-written sibling may raise anything on import
    P = None
    _WHY = "needs semlab.data.placement: %s" % e

SCALE_TOL = 0.005        # the scale against the truth's px_per_unit
MARK_TOL = 1.0           # px: the csv's markers against where the truth puts the csv's own positions
OFFSET_TOL = 1.0         # px: the pin's offset against the truth's offset in the contract's reference


def _cleanup():
    """The fixtures belong to test_profiles and test_refine (removed in their own tearDownModule); run alone, this
    removes them at exit (each removal is idempotent)."""
    tp.tearDownModule()
    tr.tearDownModule()


atexit.register(_cleanup)


def _need():
    if P is None:
        raise unittest.SkipTest(_WHY)


def _frame(xy, rows, cols):
    """site_positions' shape: the coordinates with the data layer's ROW and COL (the position grid, 1.6)."""
    return pd.DataFrame({"WAFERXREL": xy[:, 0], "WAFERYREL": xy[:, 1], "ROW": rows, "COL": cols})


def _errors(rng, n, half, far=None, min_gap=0.4):
    """One error per csv row (column), in pitches: uniform within +-`half`, neighbours at least `min_gap` pitch apart
    in the csv; `far` (index, error): that row set to it. Redrawn until it holds."""
    for _ in range(2000):
        e = rng.uniform(-half, half, n)
        if far is not None:
            e[far[0]] = far[1]
        if n < 2 or (1.0 + np.diff(e)).min() >= min_gap:
            return e
    raise AssertionError("no draw of %d errors within %.2f held" % (n, half))


def disturbed(xy, pitch, rng, half, far=None, jitter=0.03):
    """A seeded approximate copy of exact csv positions `xy`: every csv column moved along x and every row along y
    by its own error within +-`half` of its pitch, each position by +-`jitter` more, the whole move centred over the
    positions (the contract's reference, the middle of the csv's own positions, stays where the truth's is). `far`:
    (row index, error in pitches) of one row along y, kept as it is (the other rows take the centring). Returns
    (xy, frame with ROW and COL, the move in pitches)."""
    ax = pf.csv_axes(xy)
    move = np.zeros_like(xy)
    for a in (0, 1):
        f = far if a == 1 else None
        e = _errors(rng, len(ax[a].values), half, f)
        move[:, a] = e[ax[a].labels] + rng.uniform(-jitter, jitter, len(xy))
        rest = ax[a].labels != (f[0] if f is not None else -2)
        move[rest, a] -= move[:, a].sum() / rest.sum()    # centred by the other rows: the far row keeps its error
    out = xy + move * np.asarray(pitch, dtype=np.float64)
    return out, _frame(out, ax[1].labels, ax[0].labels), move


def _pin(py, px, positions, at_px, at, size, pl, **kw):
    return pf.pin(py, px, positions, at_px[1], at_px[0], at, size, P, rotation=pl["turn_deg"], flip=pl["flip"],
                  decide_flip=False, **kw)


def _true_matrix(pl):
    k = float(pl["px_per_unit"])
    return np.asarray(P.Placement(k, k, float(pl["turn_deg"]), pl["flip"], 0.0, 0.0).matrix())


class ApproxFixtureTest(unittest.TestCase):
    def test_scale_markers_and_offset_on_placed_approx(self):
        """qa's D4 in tests/ml: on every csv, care area and whole site of `placed_approx`, pinned (the truth's turn and
        flip) at the structure under the middle position with the csv given as the UI gives it (ROW and COL): the
        scale within 0.5 % of px_per_unit, every csv marker within 1 px of csv_px, the offset within 1 px of
        offset_px_contract (E-488: the contract's reference is the middle of the csv's own positions)."""
        _need()
        root, truth = tr.fixture()
        lines, worst = [], [0.0, 0.0, 0.0]
        for name, e, ca, ce, sites in tr.careareas():
            pl = ce["placement"]
            k_true = float(pl["px_per_unit"])
            rel, mark, off, fit = 0.0, 0.0, 0.0, []
            for s in sites:
                se = e["sites"][str(s.site)]
                if se["blank"]:
                    continue
                d = np.array(se["design_row_col"])
                _prof, py, px = s.peaks()
                at = len(s.xy) // 2
                pn = _pin(py, px, _frame(s.xy, d[:, 0], d[:, 1]), s.truth_px[at], at, s.size, pl)
                plc = pn.placement
                csv_px = np.array([[c, r] for _sr, c, r in se["csv_px"]])
                got = np.asarray(P.place(s.xy, plc, s.size, P.site_centre(s.xy)))
                r_ = max(abs(plc.scale_x / k_true - 1.0), abs(plc.scale_y / k_true - 1.0))
                m_ = float(np.abs(got - csv_px).max())
                o_ = float(np.abs(np.array([plc.offset_x, plc.offset_y]) - np.array(se["offset_px_contract"])).max())
                self.assertLess(r_, SCALE_TOL, (name, ca, s.site, pn.words[-1]))
                self.assertLess(m_, MARK_TOL, (name, ca, s.site, pn.words[-1]))
                self.assertLess(o_, OFFSET_TOL, (name, ca, s.site))
                self.assertIsNotNone(pn.scale.candidate, pn.scale.words)
                rel, mark, off = max(rel, r_), max(mark, m_), max(off, o_)
                fit.append(pn.scale.fitted / k_true - 1.0)
            worst = [max(worst[0], rel), max(worst[1], mark), max(worst[2], off)]
            lines.append("%s %s: scale %+.2f %%, markers %.2f px, offset %.2f px (the fit alone %+.1f..%+.1f %%)" % (
                name, ca, 100 * rel, mark, off, 100 * min(fit), 100 * max(fit)))
        print("\n[pin scale approx] worst scale %.3f %%, csv markers %.2f px from csv_px, offset %.2f px from "
              "offset_px_contract; %s" % (100 * worst[0], worst[1], worst[2], "; ".join(lines)))


class DisturbedCsvTest(unittest.TestCase):
    def _case(self, half, seeds, far=None):
        """Per care area of `placed`, its first site without a shift of its own pinned with its exact csv and with
        seeded disturbed copies; per copy (scale error, marker distance), every assert inside."""
        rows = []
        for name, e, ca, ce, sites in tp.each_carearea():
            pl = ce["placement"]
            k_true = float(pl["px_per_unit"])
            a = _true_matrix(pl)
            s = next(x for x in sites if x.shift == (0.0, 0.0))
            _prof, py, px = s.peaks()
            exact = _pin(py, px, s.xy, s.truth_px[0], 0, s.size, pl)
            n_rows = len(pf.csv_axes(s.xy)[1].values)
            for seed in seeds:
                rng = np.random.RandomState(1000 * seed + len(s.xy))
                fr = None
                if far is not None:
                    if n_rows < 3:
                        continue
                    fr = (n_rows // 2, far)
                xy, frame, move = disturbed(s.xy, ce["pitch_units"], rng, half, fr)
                if fr is not None:
                    lab = pf.csv_axes(s.xy)[1].labels
                    # the far row is still beyond half a pitch after centring: by distance it is the neighbour's
                    self.assertGreater(float(np.abs(move[lab == fr[0], 1]).min()), 0.5)
                pn = _pin(py, px, frame, s.truth_px[0], 0, s.size, pl)
                want = s.truth_px + (xy - s.xy) @ a.T          # where the truth puts the disturbed csv
                got = np.asarray(P.place(xy, pn.placement, s.size, P.site_centre(xy)))
                r_ = max(abs(pn.placement.scale_x / k_true - 1.0), abs(pn.placement.scale_y / k_true - 1.0))
                m_ = float(np.abs(got - want).max())
                self.assertLess(r_, SCALE_TOL, (name, ca, half, seed, pn.words[-1]))
                self.assertLess(m_, MARK_TOL, (name, ca, half, seed, pn.words[-1]))
                # matched by order: every level-2 point the exact csv's
                np.testing.assert_array_equal(pn.grid_px, exact.grid_px)
                rows.append((name, ca, r_, m_, pn.scale.fitted / k_true - 1.0))
        return rows

    def test_rows_out_by_a_third_and_by_a_half(self):
        _need()
        out = []
        for half in (1.0 / 3.0, 0.5):
            rows = self._case(half, range(4))
            self.assertEqual(len(rows), 32)
            fit = np.array([r[4] for r in rows])
            out.append("within %.2f of a pitch: %d pins, worst scale %.3f %%, markers %.2f px (the fit alone %+.1f.."
                       "%+.1f %%)" % (half, len(rows), 100 * max(r[2] for r in rows), max(r[3] for r in rows),
                                      100 * fit.min(), 100 * fit.max()))
        print("\n[pin scale disturbed] %s" % "; ".join(out))

    def test_a_row_off_by_0_6_pitch_is_placed_by_order(self):
        """The middle csv row 0.6 of a pitch off (beyond half: by distance it is its neighbour's), the other rows
        within a third before they take the centring: by order every level-2 point is the exact csv's; scale and
        markers as above."""
        _need()
        rows = self._case(1.0 / 3.0, range(3), far=0.6)
        self.assertGreaterEqual(len(rows), 18)
        print("\n[pin scale far row] one row 0.6 of a pitch off, the others within a third: %d pins, worst scale "
              "%.3f %%, markers %.2f px, every level-2 point the exact csv's" % (
                  len(rows), 100 * max(r[2] for r in rows), max(r[3] for r in rows)))


class OffCandidateTest(unittest.TestCase):
    def test_a_pixel_size_not_offered_keeps_the_fit(self):
        """0.8 nm per pixel (1250 px per um), an exact csv: no candidate lies within the fit's window, the fit stands
        and the words say so; offered (pixel_sizes=(0.8,)) it is taken; offered none, the fit."""
        _need()
        xs = np.arange(8) * 0.024
        ys = np.arange(6) * 0.032
        xy = np.array([[x, y] for y in ys for x in xs]) + np.array([3.1e3, 4.2e3])
        truth = P.Placement(1250.0, 1250.0, 0.0, "none", 4.0, -3.0)
        size = (320, 300)
        tpx = np.asarray(P.place(xy, truth, size, P.site_centre(xy)))
        img = tp.render(size, tpx, 6.0)
        prof = pf.roi_profiles(img)
        py, px = pf.profile_peaks(prof.y, prof.polarity_guess), pf.profile_peaks(prof.x, prof.polarity_guess)
        pl = {"turn_deg": 0.0, "flip": "none"}
        pn = _pin(py, px, xy, tpx[0], 0, size, pl)
        self.assertIsNone(pn.scale.candidate, pn.scale.words)
        self.assertLess(abs(pn.placement.scale_x / 1250.0 - 1.0), SCALE_TOL, pn.scale.words)
        self.assertIn("Taken as fitted", pn.scale.words)
        self.assertLess(float(np.abs(pn.placed_px - tpx).max()), 0.5)
        given = _pin(py, px, xy, tpx[0], 0, size, pl, pixel_sizes=(0.8,))
        self.assertEqual(given.scale.candidate, (0.8, "um"))
        self.assertEqual(given.placement.scale_x, 1250.0)
        none = _pin(py, px, xy, tpx[0], 0, size, pl, pixel_sizes=())
        self.assertEqual(none.placement.scale_x, none.scale.fitted)
        o = pf.propose_orientation(py, px, xy)
        self.assertLess(abs(o.px_per_unit / 1250.0 - 1.0), SCALE_TOL, o.words)
        print("\n[pin scale off candidate] %s" % pn.scale.words)

    def test_one_scale_pools_both_axes(self):
        """`one_scale` alone: rows 0.03 apart at 30 px a line (1000 px per unit) with errors that do not lean with
        the row number, columns 0.02 apart at 20 px each at another place (an intercept each): one scale of 1000 with
        a standard error from the rows' scatter. Columns 0.0208 apart read 4 % off the rows: the words say the two
        differ by more than 3 % and that one scale is kept."""
        rows = (np.arange(6) * 0.03 + np.array([0.1, -0.1, 0.0, 0.0, -0.1, 0.1]) * 0.03, np.arange(6), 30.0)
        cols = (np.arange(5) * 0.02 + 5.0, np.arange(5), 20.0)
        s = pf.one_scale([rows, cols], ["rows", "columns"], pixel_sizes=())
        self.assertAlmostEqual(s.fitted, 1000.0, places=6)
        self.assertEqual(s.px_per_unit, s.fitted)
        self.assertIsNone(s.candidate)
        self.assertGreater(s.se_rel, 0.0)
        self.assertIn("the rows alone give 1000, the columns 1000", s.words)
        taken = pf.one_scale([rows, cols], ["rows", "columns"])
        self.assertEqual((taken.px_per_unit, taken.candidate), (1000.0, (1.0, "um")))
        apart = pf.one_scale([rows, (np.arange(5) * 0.0208, np.arange(5), 20.0)], ["rows", "columns"])
        self.assertIn("more than the 3 % of one scale", apart.words)
        self.assertIn("one scale is kept from both", apart.words)
        print("\n[pin scale words] %s" % apart.words)


class TimingTest(unittest.TestCase):
    def test_propose_and_pin_of_600_positions(self):
        """The proposal and the pin of LOT07_W02 LE1000 (600 positions, 640 px) on one thread (thread jobs in the
        tab): printed, no budget of their own."""
        _need()
        for name, e, ca, ce, sites in tr.careareas():
            if (name, ca) != ("LOT07_W02", "LE1000"):
                continue
            s = sites[0]
            _prof, py, px = s.peaks()
            pl = ce["placement"]
            t0 = time.perf_counter()
            o = pf.propose_orientation(py, px, s.xy)
            t1 = time.perf_counter()
            _pin(py, px, s.xy, s.truth_px[0], 0, s.size, pl)
            t2 = time.perf_counter()
            self.assertEqual(o.px_per_unit, pl["px_per_unit"])
            print("\n[pin scale timing] LOT07_W02 LE1000 (600 positions): propose_orientation %.0f ms, pin %.0f ms" % (
                1e3 * (t1 - t0), 1e3 * (t2 - t1)))


if __name__ == "__main__":
    unittest.main()
