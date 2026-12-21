"""The comb by hand (W15-ml-comb-by-hand; owner's test on real data, brief W15 part M): a shift that costs nothing
(`fswlines.relay_lines`), the rows and columns the ROI does not cover placed by the grid, and the user's start and count.

Three parts: the arithmetic on plain peaks (`CombByHandTest`, a few ms, with the owner's counts of 20 rows on 18 gaps and of
76 rows on 74 and on 70), the product's chain on qa's fsw preset (`RelayTest`: `relay_lines` equals `propose_lines` for the
same say, does no search and reads no image; the csv's columns 20 against 18 gaps in the ROI; a stored place that holds on a
site a third of a pitch off; the refinement leaves the positions the grid placed alone), the per-site gate (`GateGridTest`,
synthetic) and `apply_to_csv` with two rows placed by the grid (`CsvGridTest`, qa's fsw_recipe).

Printed: `[comb grid]`, `[comb start]`, `[comb relay]`, `[comb cols]`, `[comb third]`, `[comb refine]`, `[comb gate]`,
`[comb csv]`, `[comb owner scale]`."""
import time
import unittest

import numpy as np

from semlab.ml import MlError
from semlab.ml import fswlines as fl
from semlab.ml import gate as gt
from semlab.ml import refine as rf
from tests.ml import test_fswlines as T
from tests.ml.test_fswsay import cut_site, lattice, run, same_points, two


def same_axis(test, a, b, msg=""):
    """Two AxisReadings are equal, field by field (arrays bit for bit, NaN with NaN)."""
    for f in a.__dataclass_fields__:
        x, y = getattr(a, f), getattr(b, f)
        if isinstance(x, np.ndarray):
            np.testing.assert_array_equal(x, y, "%s %s" % (msg, f))
        else:
            test.assertEqual(x, y, "%s %s" % (msg, f))


def same_fit(test, a, b, msg=""):
    """Two LinesFits are equal in everything a caller reads: placement, direction, every site's offset, points, stats, comb,
    reading and words, the counts, the masks and the flags."""
    test.assertEqual(a.placement, b.placement, msg)
    test.assertEqual((a.rotation, a.flip, a.counts_ok, a.placed_all, a.positioned_all), (
        b.rotation, b.flip, b.counts_ok, b.placed_all, b.positioned_all), msg)
    test.assertEqual(a.say, b.say, msg)
    test.assertEqual(a.words, b.words, msg)
    test.assertEqual(a.say_words, b.say_words, msg)
    test.assertEqual(a.counts, b.counts, msg)
    test.assertEqual(a.used_counts, b.used_counts, msg)
    test.assertEqual(a.grid_counts, b.grid_counts, msg)
    test.assertEqual(len(a.sites), len(b.sites), msg)
    for i, (x, y) in enumerate(zip(a.sites, b.sites)):
        m = "%s site %d" % (msg, i)
        test.assertEqual((x.offset, x.rows_on, x.n_rows, x.cols_on, x.n_cols, x.rms_px, x.worst_px, x.ok, x.words),
                         (y.offset, y.rows_on, y.n_rows, y.cols_on, y.n_cols, y.rms_px, y.worst_px, y.ok, y.words), m)
        np.testing.assert_array_equal(x.grid_px, y.grid_px, m)
        np.testing.assert_array_equal(a.measured[i], b.measured[i], m)
        np.testing.assert_array_equal(a.rows[i], b.rows[i], m)
        for ca, cb in zip(a.combs[i], b.combs[i]):
            test.assertEqual((ca.offset, ca.cost, ca.on_peaks, ca.n_rows, ca.n_peaks, ca.extra),
                             (cb.offset, cb.cost, cb.on_peaks, cb.n_rows, cb.n_peaks, cb.extra), m)
            for f in ("peak_of_row", "distance_px", "tick_px"):
                np.testing.assert_array_equal(getattr(ca, f), getattr(cb, f), "%s %s" % (m, f))
        for ra, rb in zip(a.readings[i], b.readings[i]):
            same_axis(test, ra, rb, m)


# ------------------------------------------------------------------------------------------------ plain peaks

class CombByHandTest(unittest.TestCase):
    ROWS = np.arange(8, dtype=np.float64)           # 8 rows, 1 unit apart, 10 px a unit; lattice peaks start at 100

    def test_rows_without_a_peak_are_placed_by_the_grid_not_measured(self):
        """8 rows on 6 lines: the two rows without a line are `GRID` at the comb's own places (a lattice step beyond the
        lines), have no measured peak, and say that the comb fits in 3 places; a place outside the image is `NONE` and NaN. The
        comb the program proposes is the search's own, as before W15."""
        p, h = lattice(6)
        for sign in (1.0, -1.0):
            c, rd = fl.lay_axis(self.ROWS, p, h, 10.0, sign)
            lattice_all = 100.0 + 10.0 * np.arange(-2, 8)
            self.assertEqual((rd.n_grid, rd.n_no_line, rd.n_used, rd.places), (2, 0, 6, 3))
            self.assertTrue(np.isin(np.round(rd.place_px, 6), lattice_all).all(), rd.place_px)
            np.testing.assert_allclose(np.diff(np.sort(rd.place_px)), 10.0, atol=1e-9)
            self.assertEqual(sorted(c.peak_of_row[np.isfinite(c.peak_of_row)].tolist()), p.tolist())
            self.assertTrue(np.array_equal(np.isnan(c.peak_of_row), rd.row_state == fl.GRID))
            self.assertTrue(np.array_equal(rd.place_px[rd.row_state == fl.MEASURED], c.peak_of_row[rd.row_state == fl.MEASURED]))
            self.assertIn("2 of 8 rows by the grid, not measured", rd.words)
            ref = fl.rigid_comb(self.ROWS, p, 10.0, sign)                           # the proposal is the search's own comb
            np.testing.assert_array_equal(c.peak_of_row, ref.peak_of_row)
            np.testing.assert_array_equal(c.tick_px, ref.tick_px)
            # a place off the image is no place: the grid rows beyond 94 px
            c2, rd2 = fl.lay_axis(self.ROWS, p, h, 10.0, sign, extent=95.0)
            off = (c2.tick_px > 94.0) & (rd2.row_state != fl.MEASURED)
            self.assertEqual(int((rd2.row_state == fl.NONE).sum()), int(off.sum()))
            self.assertTrue(np.isnan(rd2.place_px[rd2.row_state == fl.NONE]).all())
            self.assertEqual(rd2.n_no_line, int(off.sum()))
            if off.any():
                self.assertIn("rows outside the image get no point (", rd2.words)
                self.assertIn("outside the image)", rd2.words)

    def test_the_places_are_measured_from_the_same_block_on_every_site(self):
        """The stored place of a line (`q_px`) is measured from a reference comb that does not depend on the site's noise:
        20 rows on 18 lines, the lines of three sites with noise and a site 3 px off give the same places to the noise, and
        the proposal itself is the search's own (not changed for the stored places)."""
        rows = np.arange(20.0)
        qs = []
        for shift, noise in ((0.0, 0.0), (0.0, 0.4), (3.0, -0.4), (-7.0, 0.3)):
            p, h = lattice(18)
            c, rd = fl.lay_axis(rows, p + shift + np.array([0.3, -0.2] * 9) * noise, h, 10.0, 1.0)
            qs.append(rd.q_px)                          # the place is from the site's own comb: a site moved by `shift` has the same
            self.assertEqual(rd.places, 3, (shift, noise))
        for q in qs[1:]:
            self.assertLess(float(np.abs(q - qs[0]).max()), 0.3)
        # the reference is the most central block: 1 tooth before the first line and 1 after the last
        np.testing.assert_allclose(qs[0], 10.0 * (np.arange(18) - 8.5), atol=1e-9)

    def test_the_roi_misses_the_first_rows_the_start_names_the_row_the_first_line_is(self):
        """The owner's case: 20 csv columns, 18 gaps in the ROI, and the ROI misses the first two columns. One number for the
        start (the first found gap's place) and one for its column (3rd: 2) lays them: 18 columns measured on 18 gaps, the
        first two placed by the grid at the lattice, no place invented for a gap. The same at the owner's 76 rows."""
        for n, m in ((20, 18), (76, 74), (76, 70)):
            rows = np.arange(float(n))
            p, h = lattice(m)
            for sign in (1.0, -1.0):
                c0, rd0 = fl.lay_axis(rows, p, h, 10.0, sign)
                c, rd = fl.lay_axis(rows, p, h, 10.0, sign, start=float(rd0.q_px[0]), start_row=2)
                if sign > 0:
                    got = np.arange(n) - 2
                else:
                    got = (n - 1 - np.arange(n)) - 2           # the first tooth is the last row
                want_place = 100.0 + 10.0 * got
                np.testing.assert_allclose(rd.place_px, want_place, atol=1e-6, err_msg=(n, m, sign))
                meas = (got >= 0) & (got < m)
                self.assertEqual(list(rd.row_state == fl.MEASURED), list(meas), (n, m, sign))
                np.testing.assert_allclose(c.peak_of_row[meas], p[got[meas]])
                self.assertTrue(np.isnan(c.peak_of_row[~meas]).all())
                self.assertEqual((rd.n_used, rd.n_grid, rd.n_no_line), (m, n - m, 0))
                self.assertEqual((rd.start, rd.start_row), (float(rd0.q_px[0]), 2))
                self.assertIn("%s 3 set on a %s (yours)" % ("row", "line"), rd.words)
                # the shift is the other way to the same comb: from the program's own block, whose first measured tooth is k
                # (counted up the image), moving the comb k - 2 lines puts tooth 2 on the first line
                order = np.argsort(c0.tick_px, kind="mergesort")
                k = int(np.flatnonzero(np.isfinite(c0.peak_of_row[order]))[0])
                rel = k - 2
                cs, rds = fl.lay_axis(rows, p, h, 10.0, sign, shift=rel)
                np.testing.assert_allclose(rds.place_px, rd.place_px, atol=1e-6, err_msg=("shift", n, m, sign))
        print("\n[comb start] 20 columns on 18 gaps, 76 rows on 74 and on 70 lines, both signs: start (place, tooth 3) lays "
              "the rows the ROI misses at the lattice, to 1e-6 px; the shift reaches the same comb")

    def test_the_start_on_more_lines_than_rows(self):
        """10 lines for 8 rows: start on the 4th line with the first row, or on the 4th line with the 3rd row."""
        p, h = lattice(10, [0.2] + [1.0] * 8 + [0.2])
        _c, rd0 = fl.lay_axis(self.ROWS, p, h, 10.0, 1.0)
        q = rd0.q_px
        c, rd = fl.lay_axis(self.ROWS, p, h, 10.0, 1.0, start=float(q[3]))
        np.testing.assert_allclose(c.peak_of_row[:7], p[3:10])
        self.assertEqual((rd.n_used, rd.n_grid), (7, 1))
        self.assertAlmostEqual(float(rd.place_px[7]), 200.0, places=6)
        c, rd = fl.lay_axis(self.ROWS, p, h, 10.0, 1.0, start=float(q[3]), start_row=2)
        np.testing.assert_allclose(c.peak_of_row, p[1:9])
        self.assertEqual((rd.n_used, rd.n_grid, list(rd.status)), (8, 0, [fl.NOT_USED] + [fl.USED] * 8 + [fl.NOT_USED]))
        c, rd = fl.lay_axis(self.ROWS, p, h, 10.0, -1.0, start=float(q[2]))          # the first tooth is the 8th row
        np.testing.assert_allclose(c.peak_of_row, p[9:1:-1])

    def test_the_count_keeps_the_first_rows_measured_and_places_the_rest(self):
        p, h = lattice(8)
        for sign in (1.0, -1.0):
            c, rd = fl.lay_axis(self.ROWS, p, h, 10.0, sign, count=5)
            first = np.arange(8) if sign > 0 else np.arange(8)[::-1]            # the rows from the lowest pixel up
            meas = np.zeros(8, dtype=bool)
            meas[first[:5]] = True
            self.assertEqual(list(rd.row_state == fl.MEASURED), list(meas))
            self.assertEqual((rd.n_used, rd.n_grid, rd.count), (5, 3, 5))
            # the three the count gave up are at the comb's places, which are where their lines stand, and are not measured
            np.testing.assert_allclose(np.sort(rd.place_px), p, atol=1e-6)
            self.assertTrue(np.isnan(c.peak_of_row[~meas]).all())
            self.assertEqual(rd.status.tolist().count(fl.NOT_USED), 3)
            self.assertIn("at most 5 rows used (yours)", rd.words)
        c, rd = fl.lay_axis(self.ROWS, p, h, 10.0, 1.0, count=8)               # no fewer than there are: nothing changes
        c0, rd0 = fl.lay_axis(self.ROWS, p, h, 10.0, 1.0)
        np.testing.assert_array_equal(c.peak_of_row, c0.peak_of_row)

    def test_a_shift_reaches_the_rows_beyond_the_peaks(self):
        """A comb with two teeth without a line (20 columns, 18 gaps, tooth 1 on the first gap) moved by one gap: the tooth
        that had none and now lies on a gap takes it; the one pushed off the end is placed by the grid. Before W15 the teeth
        without a gap stayed without and the move could not reach them."""
        p, h = lattice(18)
        rows = np.arange(20.0)
        q0 = float(fl.lay_axis(rows, p, h, 10.0, 1.0)[1].q_px[0])
        states = {}
        for sh in (-2, -1, 0, 1, 2):
            c, rd = fl.lay_axis(rows, p, h, 10.0, 1.0, start=q0, start_row=1, shift=sh)
            states[sh] = (rd.n_used, rd.n_grid, rd.row_state.tolist())
        self.assertEqual(states[0][2], [1] + [0] * 18 + [1])
        self.assertEqual(states[-1][2], [1, 1] + [0] * 18)
        self.assertEqual(states[1][2], [0] * 18 + [1, 1])
        self.assertEqual((states[-1][0], states[1][0]), (18, 18))
        self.assertEqual(states[2][2], [0] * 17 + [1, 1, 1])                    # one gap past the ends: 17 measured
        self.assertEqual(states[-2][2], [1, 1, 1] + [0] * 17)

    def test_the_say_is_checked(self):
        ok = fl._check_say({"start_y": 12.5, "start_row_y": 2, "count_y": 28, "count_x": 1.0})
        self.assertEqual((ok["start_y"], ok["start_row_y"], ok["count_y"], ok["count_x"]), (12.5, 2, 28, 1))
        for bad in ({"start_y": float("nan")}, {"start_y": "a"}, {"start_y": True}, {"start_row_x": -1}, {"start_row_y": 1.5},
                    {"count_y": 0}, {"count_x": 2.5}, {"count_y": True}, {"count_x": -3}):
            with self.assertRaises(MlError, msg=str(bad)):
                fl._check_say(bad)
        with self.assertRaises(MlError):
            fl._say_of(fl.LinesJob([], (10, 10), None, count_y=0))
        job = fl.LinesJob([], (10, 10), None, start_x=3.0, start_row_x=1, count_y=5)
        self.assertEqual(fl._say_of(job)["start_row_x"], 1)

    def test_a_given_auto_comb_changes_nothing(self):
        """`lay_axis(auto=auto_axis(...))` is `lay_axis(...)` under every part of the say (what a re-laying keeps)."""
        p, h = lattice(10, [0.2] + [1.0] * 8 + [0.2])
        q = fl.lay_axis(self.ROWS, p, h, 10.0, 1.0)[1].q_px
        au = fl.auto_axis(self.ROWS, p, h, 10.0, 1.0)
        for kw in ({}, {"shift": 1}, {"leave_out": [float(q[4])]}, {"start": float(q[2]), "start_row": 1}, {"count": 4},
                   {"leave_out": [float(q[4])], "shift": -1, "count": 6, "extent": 150.0}):
            a, ra = fl.lay_axis(self.ROWS, p, h, 10.0, 1.0, **kw)
            b, rb = fl.lay_axis(self.ROWS, p, h, 10.0, 1.0, auto=au, **kw)
            np.testing.assert_array_equal(a.tick_px, b.tick_px, str(kw))
            np.testing.assert_array_equal(a.peak_of_row, b.peak_of_row, str(kw))
            same_axis(self, ra, rb, str(kw))

    def test_leave_out_start_shift_and_count_together(self):
        """All four in one call: the order is leave out, start, shift, count."""
        p, h = lattice(10, [0.2] + [1.0] * 8 + [0.2])
        q = fl.lay_axis(self.ROWS, p, h, 10.0, 1.0)[1].q_px
        c, rd = fl.lay_axis(self.ROWS, p, h, 10.0, 1.0, leave_out=[float(q[9])], start=float(q[1]), shift=0, count=6)
        self.assertEqual(rd.status[9], fl.LEFT_OUT)
        np.testing.assert_allclose(c.peak_of_row[:6], p[1:7])
        self.assertEqual((rd.n_used, rd.n_grid, rd.n_left_out), (6, 2, 1))


# ------------------------------------------------------------------------------------------------ the chain

def narrowed_x(w, drop=2):
    """The wafer's sites with the x ROI cut so that the first `drop` gaps are outside it: 18 gaps for the csv's 20 columns."""
    out = []
    for i, s in enumerate(w.sites):
        g = w.fit.readings[i][1].peaks_px
        x0, y0, x1, y1 = s.roi_x
        out.append(fl.LinesSite(s.site, s.image, s.frame, s.feature, (int((g[drop - 1] + g[drop]) / 2), y0, x1, y1), s.roi_y))
    return out


class RelayTest(unittest.TestCase):
    def says(self, w):
        q = w.fit.readings[0][0].q_px
        qx = w.fit.readings[0][1].q_px
        return [{}, {"shift_y": 1}, {"shift_x": -1, "shift_y": 2},
                {"leave_out_y": [float(q[14])]}, {"start_y": float(q[3]), "start_row_y": 3, "count_y": 27},
                {"start_x": float(qx[1]), "start_row_x": 1, "count_x": 15, "leave_out_y": [float(q[14])], "shift_y": -1}]

    def test_relay_is_propose_for_the_same_say(self):
        """`relay_lines(fit, say)` equals `propose_lines(job with the say)` in everything the caller reads, for every part of
        the say and all together, on the wafer whose csv's y runs up and the one where it runs down (the direction is given,
        as relay keeps it); and `relay_lines(fit)` is the fit."""
        t_relay, t_propose = [], []
        for name, w in two():
            sites = [cut_site(s)[0] for s in w.sites]
            base = run(w, sites)
            same_fit(self, fl.relay_lines(base), base, "%s no say" % name)
            for say in self.says(w)[:4] if name != "LOT10_W01" else self.says(w):
                t = time.perf_counter()
                a = fl.relay_lines(base, **say)
                t_relay.append(time.perf_counter() - t)
                t = time.perf_counter()
                b = run(w, sites, **say)
                t_propose.append(time.perf_counter() - t)
                same_fit(self, a, b, "%s %s" % (name, sorted(say)))
                # relaying a relayed fit gives the same as relaying the first, a key not given keeps the fit's own
                same_fit(self, fl.relay_lines(a, **say), a, "%s again" % name)
        print("\n[comb relay] relay_lines equals propose_lines for %d says on two wafers; 2 sites: relay %.0f ms (median), "
              "propose %.0f ms" % (len(t_relay), 1000 * float(np.median(t_relay)), 1000 * float(np.median(t_propose))))

    def test_relay_reads_no_image_and_searches_no_peaks(self):
        """Every step that reads an image, finds peaks or a scale or tells the direction is replaced by one that fails: a
        shift, a start, a count (and a leave-out, which lays the comb on the peaks that are left) still go through."""
        w = T.wafers()["LOT10_W01"]
        base = run(w, [cut_site(s)[0] for s in w.sites])
        q = base.readings[0][0].q_px
        names = ["image_of", "x_gaps", "y_profile", "line_peaks", "column_offsets", "fit_scale", "propose_direction",
                 "_read_site", "read_curve", "gap_profiles"]
        saved = {n: getattr(fl, n) for n in names if hasattr(fl, n)}
        saved_scale = fl.pf.one_scale

        def boom(*a, **k):
            raise AssertionError("relay_lines went to the image or searched")

        try:
            for n in saved:
                setattr(fl, n, boom)
            fl.pf.one_scale = boom
            for say in ({"shift_y": 1}, {"shift_x": 1}, {"start_y": float(q[1]), "start_row_y": 1}, {"count_x": 12},
                        {"leave_out_y": [float(q[5])]}):
                out = fl.relay_lines(base, **say)
                self.assertEqual(len(out.sites), 2)
        finally:
            for n, f in saved.items():
                setattr(fl, n, f)
            fl.pf.one_scale = saved_scale
        with self.assertRaises(MlError):
            fl.relay_lines(base, shift_z=1)
        with self.assertRaises(MlError):
            fl.relay_lines(base, shift_y=100)
        none = fl.propose_lines(fl.LinesJob(
            [fl.LinesSite(1, np.zeros((50, 50)), cut_site(w.sites[0])[0].positions)], (50, 50), T.P, check=T.CHECK))
        with self.assertRaises(MlError):
            fl.relay_lines(none)

    def test_the_csv_has_20_columns_and_the_roi_shows_18_gaps(self):
        """The owner's case. The comb is laid as it is, the two columns without a gap are placed by the grid (not dropped,
        not measured), on every site the same two; the words say so; `placed_all` still says not every column is on a gap
        and `positioned_all` that every column has a place. One start (the first gap's place, the 3rd column) and the points
        of the 18 columns are those of the full csv's fit, the two the ROI misses lie where the grid puts them within a
        pixel of where the gaps stand; a shift of one gap gives the same comb."""
        worst_grid, worst_meas = [], []
        for name, w in two():
            fit = run(w, narrowed_x(w))
            self.assertFalse(fit.counts_ok)
            self.assertFalse(fit.placed_all)
            self.assertTrue(fit.positioned_all)
            self.assertEqual(fit.grid_counts, [(0, 2), (0, 2)], name)
            self.assertEqual(fit.used_counts[0], (30, 30, 20, 20))
            self.assertTrue(any("columns without a gap are placed by the grid" in x for x in fit.words))
            for rd in fit.readings:
                self.assertEqual(rd[1].places, 3)
                self.assertEqual(rd[1].n_grid, 2)
            self.assertIn("2 of 20 columns by the grid, not measured", fit.say_words[0])
            q0 = float(fit.readings[0][1].q_px[0])
            got = fl.relay_lines(fit, start_x=q0, start_row_x=2)
            self.assertEqual(got.grid_counts, [(0, 2), (0, 2)])
            for i, sf in enumerate(got.sites):
                ref = w.fit.sites[i].grid_px
                d = np.abs(sf.grid_px - ref)
                m = got.measured[i]
                self.assertEqual(int(m.sum()), 540)
                worst_meas.append(float(np.nanmax(d[m])))
                worst_grid.append(float(np.nanmax(d[~m])))
                self.assertTrue(np.isfinite(sf.grid_px).all())
            # the shift is the start only on a site whose own block is the first site's (the program's block is each site's
            # noise): the start's place holds on every site, which is why it is stored
            k = int(np.flatnonzero(fit.readings[0][1].row_state == fl.MEASURED)[0])
            moved = fl.relay_lines(fit, shift_x=k - 2)
            self.assertLess(float(np.abs(got.sites[0].grid_px - moved.sites[0].grid_px).max()), 0.05, "the shift is the start")
            self.assertEqual(got.say["start_row_x"], 2)
            self.assertTrue(got.positioned_all and not got.placed_all)
        print("\n[comb cols] 20 columns on 18 gaps, start at the first gap's place and column 3: the 540 measured points "
              "differ from the full csv's fit by at most %.2f px (the ROI changes the column offsets), the 60 placed by the "
              "grid by at most %.2f px (both wafers, both sites)" % (max(worst_meas), max(worst_grid)))
        self.assertLess(max(worst_meas), 0.5)
        self.assertLess(max(worst_grid), 0.6)

    def test_a_stored_start_holds_on_a_site_a_third_of_a_pitch_off(self):
        """The second site is the first moved 16 px down and 20 px right and gains a 31st bump at its top: the first site's
        place for the 15th line with the 15th row is, on the second site, the same line and row (an ordinal in the found
        list would be one off), and a start in the middle of the csv does not need the program to have drawn the same run."""
        w = T.wafers()["LOT10_W02"]
        a = w.sites[0]
        img = a.image
        moved = np.full_like(img, float(np.median(img)))
        moved[16:, 20:] = img[:-16, :-20]
        b = T.Site.__new__(T.Site)
        b.__dict__.update(a.__dict__)
        b.site, b.image = 2, moved
        sa, _ = cut_site(a, roi=False)
        sb, _ = cut_site(b, roi=False)
        fit0 = run(w, [sa, sb])
        q = float(fit0.readings[0][0].q_px[14])
        fit = fl.relay_lines(fit0, start_y=q, start_row_y=14)
        ra, rb = fit.readings[0][0], fit.readings[1][0]
        self.assertEqual((ra.n_found, rb.n_found), (30, 31))
        row_a = int(ra.row_of_peak[14])
        row_b = int(rb.row_of_peak[15])
        self.assertEqual(row_a, row_b)
        self.assertEqual((ra.n_used, rb.n_used), (30, 30))
        ga, gb = fit.sites[0].grid_px, fit.sites[1].grid_px
        move = gb - ga
        self.assertLess(abs(float(move[:, 0].mean()) - 20.0), 0.6)
        self.assertLess(abs(float(move[:, 1].mean()) - 16.0), 0.6)
        print("\n[comb third] start at the first site's 15th line (row 15): on the second site, 16 px down and 20 px right, "
              "with a 31st bump on top, it is its 16th found line and the same row; the points move by (%.2f, %.2f) px" % (
                  float(move[:, 0].mean()), float(move[:, 1].mean())))


class RefineGridTest(unittest.TestCase):
    NAME = "LOT10_W02"

    def refine(self, w, fit, hide):
        """`hide`: the positions placed by the grid are given as NaN (what the refinement was given before W15) instead of
        with the `measured` mask."""
        rsites = []
        for i, (s, sf, rows) in enumerate(zip(w.sites, fit.sites, fit.rows)):
            csv_px = np.asarray(T.P.place(s.xy, fit.placement, s.size, T.P.site_centre(s.xy), sf.offset))
            m = fit.measured[i]
            start = np.where(m[:, None], sf.grid_px, np.nan) if hide else sf.grid_px
            rsites.append(rf.RefineSite(s.site, s.image, start, csv_px, s.srcrow, rows, None if hide else m))
        return rf.refine_positions(rf.RefineJob(rsites, T.PITCH, matrix=fit.placement.matrix(), kind="lines"))

    def test_positions_placed_by_the_grid_are_not_read_and_keep_their_place(self):
        """Two rows of the csv placed by the grid (`count_y`): the refinement reads the other 28, with the same points, kinds and
        mean lines as when the two rows have no start (the way before W15), bit for bit; the grid-placed positions come back
        where the grid put them with found False, as a position whose match fails does, and no measured value is made."""
        w = T.wafers()[self.NAME]
        fit = run(w, [cut_site(s)[0] for s in w.sites], count_y=28)
        self.assertEqual(fit.grid_counts, [(2, 0), (2, 0)])
        a = self.refine(w, fit, hide=False)
        b = self.refine(w, fit, hide=True)
        n_grid = 0
        for i, (ra, rb) in enumerate(zip(a.sites, b.sites)):
            m = fit.measured[i]
            np.testing.assert_array_equal(np.asarray(ra.found), np.asarray(rb.found))
            np.testing.assert_array_equal(np.asarray(ra.refined_px)[m], np.asarray(rb.refined_px)[m])
            self.assertFalse(np.asarray(ra.found)[~m].any())
            np.testing.assert_array_equal(np.asarray(ra.refined_px)[~m], fit.sites[i].grid_px[~m])
            self.assertTrue(np.isnan(np.asarray(rb.refined_px)[~m]).all())
            n_grid += int((~m).sum())
        self.assertEqual(n_grid, 2 * 2 * 20)
        self.assertEqual(a.lines.kinds, b.lines.kinds)
        for ma, mb in zip(a.lines.mean_lines, b.lines.mean_lines):
            np.testing.assert_array_equal(ma.profile, mb.profile)
        self.assertIn("placed by the grid", a.words[0])
        # without the mask the same grid places are read as positions: the lines there (the user gave them up) are found
        # and make measured values, which is what the mask is for
        rsites = []
        for i, (s, sf, rows) in enumerate(zip(w.sites, fit.sites, fit.rows)):
            csv_px = np.asarray(T.P.place(s.xy, fit.placement, s.size, T.P.site_centre(s.xy), sf.offset))
            rsites.append(rf.RefineSite(s.site, s.image, sf.grid_px, csv_px, s.srcrow, rows, None))
        c = rf.refine_positions(rf.RefineJob(rsites, T.PITCH, matrix=fit.placement.matrix(), kind="lines"))
        invented = sum(int(np.asarray(rc.found)[~fit.measured[i]].sum()) for i, rc in enumerate(c.sites))
        self.assertGreater(invented, 0)
        print("\n[comb refine] %d positions placed by the grid: not read, found False, at their grid place; the other points, "
              "found flags, kinds and mean lines equal the run that was given them as NaN, bit for bit (read without the mask, %d "
              "of them would be found)" % (n_grid, invented))


class GateGridTest(unittest.TestCase):
    def site(self, k, grid_counts=(0, 2), grid_rows=2):
        """A 10 x 10 lattice of bright dots, the check feature the box mean at each (r = 1 exactly); the last `grid_rows`
        x 10 positions are placed by the grid: their points are the lattice's, found False."""
        rng = np.random.RandomState(k)
        img = 0.05 * rng.randn(130, 130)
        yy, xx = np.mgrid[0:130, 0:130]
        pts = np.array([(15.0 + 10 * c, 15.0 + 10 * r) for r in range(10) for c in range(10)])
        amp = 1.0 + 0.5 * rng.rand(len(pts))
        for (x, y), a in zip(pts, amp):
            img += a * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / 6.0)
        vals = gt.rect_means(img, 1, 4)[pts[:, 1].astype(int), pts[:, 0].astype(int)]
        found = np.ones(len(pts), dtype=bool)
        grid = np.zeros(len(pts), dtype=bool)
        grid[len(pts) - 10 * grid_rows:] = True
        found[grid] = False
        return gt.GateSite(k, img, pts, vals, found, (10, 10, 10, 10), grid if grid_rows else None,
                           grid_counts if grid_rows else None)

    def test_the_grid_placed_are_out_of_the_share_and_a_die_with_another_count_is_skipped(self):
        sites = [self.site(1), self.site(2), self.site(3, grid_counts=(0, 3))]
        out = gt.site_gates(sites, shuffles=200)
        by = {g.site: g for g in out}
        for k in (1, 2):
            self.assertTrue(by[k].passed, by[k].reason)
            self.assertEqual((by[k].n_grid, by[k].n), (20, 80))
            self.assertEqual(by[k].found_share, 1.0)
            self.assertIn("20 positions placed by the grid, not measured: left out of the score and the share", by[k].reason)
        self.assertFalse(by[3].passed)
        self.assertIn("this die has 0 rows and 3 columns placed by the grid, the other dies 0 and 2", by[3].reason)
        # without the mask the same site fails its share found (0.8 of the positions are found): what the gate did before
        plain = gt.GateSite(1, sites[0].image, sites[0].points_px, sites[0].values, sites[0].found, (10, 10, 10, 10))
        g = gt.site_gates([plain], shuffles=200)[0]
        self.assertFalse(g.passed)
        self.assertIn("found 80 of the 100 positions", g.reason)
        print("\n[comb gate] 100 positions, 20 placed by the grid: share found %.2f with the mask, %.2f without; a die with 3 "
              "grid columns among dies with 2 is skipped: %s" % (by[1].found_share, g.found_share, by[3].reason[:80]))
        # no site has a grid: bit for bit the verdicts of before
        a = gt.site_gates([gt.GateSite(1, sites[0].image, sites[0].points_px, sites[0].values, None, (10, 10, 10, 10))],
                          shuffles=200)[0]
        b = gt.site_gates([gt.GateSite(1, sites[0].image, sites[0].points_px, sites[0].values, None, (10, 10, 10, 10),
                                       None, (0, 0))], shuffles=200)[0]
        self.assertEqual((a.score, a.chance, a.n, a.found_share, a.verdict), (b.score, b.chance, b.n, b.found_share, b.verdict))


class CsvGridTest(unittest.TestCase):
    def test_a_csv_with_two_rows_placed_by_the_grid_goes_through_and_scores_what_it_measured(self):
        """qa's fsw_recipe csv LOT11_W01 with `count_y` 28 (two of the 30 rows given to the grid on every site): done, every
        site passes (they all have the same two), the proofs read the 28 measured rows (the same positions as a csv of 28
        rows has), the refinement and the features carry the grid-placed with found False."""
        from tests.ml import test_recipe as R
        base = R.result("LOT11_W01")
        res = R.cj.apply_to_csv(R.make_job("LOT11_W01", count_y=28))
        self.assertEqual((res.state, res.stage), ("done", "features"), res.reason)
        self.assertEqual(res.sites_done, [1, 2, 3, 4])
        self.assertEqual(res.fit.grid_counts, [(2, 0)] * 4)
        self.assertEqual([g.n_grid for g in res.gates], [40] * 4)
        self.assertEqual(res.fit.used_counts[0], (30, 30, 20, 20))
        self.assertEqual((res.lines_found, res.lines_asked), (120, 120))
        self.assertEqual(res.proof_level2.n, 4 * 28 * 20)
        self.assertEqual(base.proof_level2.n, 4 * 30 * 20)
        self.assertTrue(res.proof_level2.above and res.proof.above)
        for rs, m in zip(res.refined.sites, res.fit.measured):
            self.assertFalse(np.asarray(rs.found)[~m].any())
        print("\n[comb csv] LOT11_W01, 28 of 30 rows measured: proof at level 2 over %d positions (30 rows: %d), score %.3f "
              "chance %.3f (30 rows: %.3f / %.3f); refined proof %.3f / %.3f; %s" % (
                  res.proof_level2.n, base.proof_level2.n, res.proof_level2.score, res.proof_level2.chance_p99,
                  base.proof_level2.score, base.proof_level2.chance_p99, res.proof.score, res.proof.chance_p99,
                  res.words[-1][:120]))


class OwnerScaleRelayTest(unittest.TestCase):
    def test_a_shift_over_90_sites_of_76_lines_is_instant(self):
        """The owner's size (30 gaps x 76 lines, 2000 x 1960 px): six sites drawn and read once (`propose_lines`), the fit's
        readings repeated to 90 sites, and the comb laid again on them: a shift, a start with a count and a leave-out, with no
        image and no search of peaks. Printed in seconds; the budget is a second (kept under half), the same call took
        about 0.07 s in a probe without load. The shift's points equal propose_lines' on the six sites (bit for bit)."""
        import pandas as pd
        from semlab.data import placement as PL
        from semlab.ml import profiles as pf
        from tests.ml import test_owner_scale as O
        from tests.ml._budgets import check_budgets, quiet_baseline
        sites, size, rows_ok = [], None, None
        for i in range(6):
            df, img, (w, h, rows_ok) = O.draw(7, i + 1, (3.0 * i - 6.0, 4.0 * (i % 3) - 4.0))
            size = (w, h)
            rel = df["RELATIVEID"].to_numpy() - 1
            frame = pd.DataFrame({"WAFERXREL": df["WAFERXREL"].to_numpy(float), "WAFERYREL": df["WAFERYREL"].to_numpy(float),
                                  "ROW": rel // O.COLS, "COL": rel % O.COLS})
            sites.append(fl.LinesSite(i + 1, img, frame, df[O.CHECK].to_numpy(float)))
        roi = (0, 0, size[0] - 130, rows_ok)
        job = fl.LinesJob(sites, size, pf.arithmetic_of(PL), roi, roi, "dark", "bright", -1.0, 1.0, O.CHECK)
        fit = fl.propose_lines(job)
        self.assertEqual(fit.counts[0], (76, 76, 30, 30))
        self.assertTrue(fit.placed_all)
        said = fl.relay_lines(fit, shift_y=1)
        again = fl.propose_lines(fl.LinesJob(sites, size, pf.arithmetic_of(PL), roi, roi, "dark", "bright", -1.0, 1.0, O.CHECK,
                                             shift_y=1))
        same_fit(self, said, again, "owner scale shift_y 1")
        fr, bases = fit.basis
        from dataclasses import replace
        many = [replace(bases[k % 6], site=k + 1) for k in range(90)]
        q = fit.readings[0][0].q_px
        say_of = lambda **kw: fl._check_say(dict(fit.say, **kw))
        base = quiet_baseline()
        out = []
        for what, kw in (("a shift of one line", {"shift_y": 1}), ("a start and a count", {
                "start_y": float(q[0]), "count_y": 70}), ("a line left out", {"leave_out_y": [float(q[10])]})):
            say = say_of(**kw)
            t0 = time.perf_counter()
            res = fl._lay_sites(fr, many, say)
            out.append((time.perf_counter() - t0, what))
            self.assertEqual(len(res.sites), 90)
            self.assertEqual(sum(c is not None for c in res.combs), 90)
        print("\n[comb owner scale] 90 sites of 76 lines x 30 gaps laid again: %s" % ", ".join(
            "%s %.3f s" % (w_, s_) for s_, w_ in out))
        check_budgets(self, [(s_, 1.0, "90 sites, " + w_) for s_, w_ in out], [base, quiet_baseline()])


class UntouchedTest(unittest.TestCase):
    def test_unequal_counts_with_no_say_are_the_code_before(self):
        """The csv cut to 28 rows, cut to 18 columns, and 29 lines for 30 rows, on two wafers, with no say: the counts, offsets,
        placement, direction, every comb (offset, cost, peak, distance, tick per row), reading (peaks, places, status) and the
        points equal, bit for bit, the file made by the code before the comb by hand (`golden/fsw_unequal_counts.npz`, 132
        arrays). What differs, and only that: the 29-line case's row without a line has its point at the grid's place (NaN
        before) and `used_counts` counts it, and the words say 'placed by the grid' for 'not placed'."""
        from tests.ml import fswcomb_golden as G
        gold = np.load(G.GOLDEN, allow_pickle=False)
        snap = G.snapshot()
        self.assertEqual(sorted(gold.files), sorted(snap))
        exact, allowed = 0, []
        for k in sorted(gold.files):
            a, b = gold[k], np.asarray(snap[k])
            if a.dtype.kind in "US":
                if np.array_equal(a, b):
                    exact += 1
                else:
                    self.assertIn("/fewer/", k)
                    old = np.char.replace(a, "the rows without a line are not placed",
                                          "rows without a line are placed by the grid")
                    new = np.char.replace(b, "; 20 positions placed by the grid, not measured", "")      # the site's own line
                    np.testing.assert_array_equal(old, new, k)
                    allowed.append(k)
            elif a.shape == b.shape and np.array_equal(a, b, equal_nan=True):
                exact += 1
            elif k.endswith("/fewer/s0/grid"):
                self.assertTrue(np.array_equal(a[np.isfinite(a)], b[np.isfinite(a)]), k)
                self.assertTrue(np.isfinite(b).all(), k)
                allowed.append(k)
            elif k.endswith("/fewer/used"):
                self.assertEqual([tuple(x) for x in a][0], (30, 29, 20, 20))
                self.assertEqual([tuple(x) for x in b][0], (30, 30, 20, 20))
                self.assertEqual([tuple(x) for x in a][1:], [tuple(x) for x in b][1:])
                allowed.append(k)
            else:
                self.fail("changed: %s" % k)
        print("\n[comb untouched] %d arrays: %d bit for bit, %d differ only as said (the grid's place for the missing row, "
              "its count, the words): %s" % (len(gold.files), exact, len(allowed), sorted(allowed)))
        self.assertEqual(len(allowed), 6)                            # per wafer: the words, the points, the count


def tearDownModule():
    T.tearDownModule()
    try:
        from tests.ml import test_recipe as R
        R.tearDownModule()
    except unittest.SkipTest:                              # pragma: no cover
        pass


if __name__ == "__main__":
    unittest.main()
