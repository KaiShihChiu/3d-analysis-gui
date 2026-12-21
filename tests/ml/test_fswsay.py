"""The counts need not be equal (W15-ml-free-counts; owner's test on real data, brief W15 part F): `fswlines.lay_axis`,
`LinesJob.leave_out_y/x`, `shift_y/x`, `LinesFit.readings / say_words / used_counts / placed_all`, and the kinds of
`fswrefine` over a csv row that has no point.

Two parts: the arithmetic on plain peaks (`LayAxisTest`, a few ms) and the product's chain on qa's fsw preset (the
fixture of tests/ml/test_fswlines.py, made once a process): the csv is cut to fewer rows or columns than the image holds
(the same as a ROI larger than the grid), a found line is left out in the middle, the comb is shifted by one, fewer found
than asked, a site off by a third of a pitch. `GoldenTest` pins results with equal counts bit for bit against the file
made before the change (`tests/ml/golden/fsw_equal_counts.npz`, `tests/ml/fswsay_golden.py`).

Printed: `[say run]`, `[say cut rows]`, `[say cut cols]`, `[say middle]`, `[say shift]`, `[say fewer]`, `[say third]`,
`[say kinds]`, `[say chance]`, `[say golden]`."""
import unittest

import numpy as np

from semlab.ml import MlError
from semlab.ml import fswlines as fl
from semlab.ml import fswrefine as fr
from semlab.ml import refine as rf
from tests.ml import fswsay_golden as G
from tests.ml import test_fswlines as T


# ------------------------------------------------------------------------------------------------ plain peaks

def lattice(n_peaks, heights=None, start=100.0, step=10.0):
    p = start + step * np.arange(n_peaks)
    return p, (np.ones(n_peaks) if heights is None else np.asarray(heights, dtype=np.float64))


class LayAxisTest(unittest.TestCase):
    ROWS = np.arange(8, dtype=np.float64)          # 8 rows, 1 unit apart, 10 px a unit

    def test_no_more_peaks_than_rows_is_rigid_comb(self):
        """Equal counts and fewer peaks: lay_axis is rigid_comb, field by field, with no user's say."""
        for n_peaks in (8, 7, 6):
            p, h = lattice(n_peaks)
            for sign in (1.0, -1.0):
                a = fl.rigid_comb(self.ROWS, p, 10.0, sign)
                b, rd = fl.lay_axis(self.ROWS, p, h, 10.0, sign)
                for f in ("offset", "cost", "on_peaks", "n_rows", "n_peaks", "extra"):
                    self.assertEqual(getattr(a, f), getattr(b, f), f)
                for f in ("peak_of_row", "distance_px", "tick_px"):
                    np.testing.assert_array_equal(getattr(a, f), getattr(b, f))
                self.assertEqual(rd.runs, 1)

    def test_more_peaks_the_run_on_the_higher_lines(self):
        """10 evenly spaced lines for 8 rows: three runs fit equally; the weak ones at the two ends decide for the middle
        run, `runs` says 3, and the words say which lines were not used."""
        p, h = lattice(10, [0.2] + [1.0] * 8 + [0.2])
        c, rd = fl.lay_axis(self.ROWS, p, h, 10.0, 1.0)
        self.assertEqual(rd.runs, 3)
        np.testing.assert_allclose(c.peak_of_row, p[1:9])
        self.assertEqual(list(rd.status), [fl.NOT_USED] + [fl.USED] * 8 + [fl.NOT_USED])
        self.assertEqual(rd.n_found, 10)
        self.assertEqual(c.n_peaks, 10)
        self.assertIn("8 of 10 lines used; left out: 1st and 10th from the top (the program's", rd.words)
        self.assertIn("3 runs of lines fit as well", rd.words)
        self.assertEqual(list(rd.row_of_peak), [-1] + list(range(8)) + [-1])

    def test_shift_moves_the_comb_by_whole_lines(self):
        p, h = lattice(10, [0.2] + [1.0] * 8 + [0.2])
        c, rd = fl.lay_axis(self.ROWS, p, h, 10.0, 1.0, shift=1)
        np.testing.assert_allclose(c.peak_of_row, p[2:10])
        self.assertIn("moved 1 line down (yours)", rd.words)
        c, rd = fl.lay_axis(self.ROWS, p, h, 10.0, 1.0, shift=-1)
        np.testing.assert_allclose(c.peak_of_row, p[0:8])
        self.assertIn("moved 1 line up (yours)", rd.words)
        # past the last line: the row has none, and none is made up
        c, rd = fl.lay_axis(self.ROWS, p, h, 10.0, 1.0, shift=2)
        self.assertEqual(int(np.isnan(c.peak_of_row).sum()), 1)
        np.testing.assert_allclose(c.peak_of_row[:7], p[3:10])
        self.assertTrue(np.isnan(c.peak_of_row[7]))
        self.assertEqual((rd.n_no_line, rd.n_grid), (0, 1))                     # W15: placed by the grid, not dropped
        self.assertAlmostEqual(float(rd.place_px[7]), 190.0 + 10.0, places=6)    # one spacing past the last line
        self.assertIn("1 of 8 rows by the grid, not measured (8th from the top)", rd.words)
        c, rd = fl.lay_axis(self.ROWS, p[:8], h[:8], 10.0, -1.0, shift=1)           # gaps: right and left
        self.assertEqual(int(np.isnan(c.peak_of_row).sum()), 1)
        g, rg = fl.lay_axis(self.ROWS, p, h, 10.0, 1.0, shift=1, axis="gaps")
        self.assertIn("moved 1 gap right (yours)", rg.words)

    def test_leave_out_anywhere_and_the_match(self):
        """A line left out in the middle: its row has no point, the others stay on their own lines. The place is a number
        of pixels from the middle of the program's own comb; a place half a spacing from any line leaves nothing out."""
        p, h = lattice(8)
        auto, rd0 = fl.lay_axis(self.ROWS, p, h, 10.0, 1.0)
        q = rd0.q_px
        c, rd = fl.lay_axis(self.ROWS, p, h, 10.0, 1.0, leave_out=[float(q[3])])
        self.assertTrue(np.isnan(c.peak_of_row[3]))
        np.testing.assert_allclose(np.delete(c.peak_of_row, 3), np.delete(p, 3))
        self.assertEqual(rd.status[3], fl.LEFT_OUT)
        self.assertIn("7 of 8 lines used; left out: 4th from the top (yours)", rd.words)
        self.assertEqual((rd.n_no_line, rd.n_grid), (0, 1))
        self.assertAlmostEqual(float(rd.place_px[3]), float(p[3]), places=6)      # the grid puts it where its line stands
        # a little off still finds it (0.3 of a spacing), half a spacing or more does not
        c, rd = fl.lay_axis(self.ROWS, p, h, 10.0, 1.0, leave_out=[float(q[3]) + 3.0])
        self.assertEqual(rd.n_left_out, 1)
        c, rd = fl.lay_axis(self.ROWS, p, h, 10.0, 1.0, leave_out=[float(q[3]) + 5.0])
        self.assertEqual(rd.n_left_out, 0)
        # the first and the last line (the ends): the same arithmetic
        c, rd = fl.lay_axis(self.ROWS, p, h, 10.0, 1.0, leave_out=[float(q[0]), float(q[7])])
        self.assertEqual(rd.n_left_out, 2)
        self.assertEqual(int(np.isnan(c.peak_of_row).sum()), 2)

    def test_more_peaks_and_one_left_out_in_the_middle(self):
        """10 lines for 8 rows, a spurious one among them (20 % of a spacing off its place, as an extra bump would sit):
        the user leaves it out and the comb is laid on the nine that are left, the run again the best."""
        p = np.array([100, 110, 120, 130, 135, 140, 150, 160, 170, 180.0])
        h = np.array([1, 1, 1, 1, .4, 1, 1, 1, .5, .3])
        c, rd = fl.lay_axis(self.ROWS, p, h, 10.0, 1.0, leave_out=[float(fl.lay_axis(self.ROWS, p, h, 10.0, 1.0)[1].q_px[4])])
        self.assertEqual(rd.status[4], fl.LEFT_OUT)
        np.testing.assert_allclose(c.peak_of_row, np.delete(p, 4)[0:8])

    def test_the_job_refuses_what_is_not_a_number(self):
        for kw in ({"leave_out_y": ["a"]}, {"shift_y": 1.5}, {"shift_x": 100}, {"leave_out_x": [float("nan")]},
                   {"shift_y": True}):
            job = fl.LinesJob([], (10, 10), None, **kw)
            with self.assertRaises(MlError, msg=str(kw)):
                fl._say_of(job)
        ok = fl._say_of(fl.LinesJob([], (10, 10), None, leave_out_y=[1, 2.5], shift_x=-2))
        self.assertEqual(ok, {"leave_out_y": (1.0, 2.5), "shift_y": 0, "start_y": None, "start_row_y": 0, "count_y": None,
                              "leave_out_x": (), "shift_x": -2, "start_x": None, "start_row_x": 0, "count_x": None})


# ------------------------------------------------------------------------------------------------ the chain

def cut_site(site, rows=None, cols=None, image=None, roi=True):
    """The site's LinesSite with only the csv rows (labels in `rows`) and columns (in `cols`) kept and the labels made
    0..n-1 again; also the mask of the positions kept."""
    f = site.frame
    keep = np.ones(len(f), dtype=bool)
    if rows is not None:
        keep &= np.isin(f["ROW"].to_numpy(), list(rows))
    if cols is not None:
        keep &= np.isin(f["COL"].to_numpy(), list(cols))
    g = f[keep].copy()
    for c in ("ROW", "COL"):
        g[c] = np.unique(g[c].to_numpy(), return_inverse=True)[1]
    img = site.image if image is None else image
    return fl.LinesSite(site.site, img, g.reset_index(drop=True), site.feature[keep], site.roi_x if roi else None,
                        site.roi_y if roi else None), keep


def two():
    """The wafers with the csv's y running up the image (flip none, W01) and down it (flip y, W03): both directions."""
    ws = T.wafers()
    return [(n, ws[n]) for n in ("LOT10_W01", "LOT10_W03")]


def run(w, sites, **kw):
    """propose_lines over `sites` with the direction of the full fit (so a cut csv cannot change it)."""
    d = w.fit.direction
    return fl.propose_lines(fl.LinesJob(sites, tuple(w.entry["image_size"]), w.arith, check=T.CHECK, sign_y=d.sign_y,
                                        sign_x=d.sign_x, **kw))


def same_points(test, got, ref, msg=""):
    """The level-2 points are the same, NaN where NaN."""
    test.assertEqual(got.shape, ref.shape, msg)
    test.assertTrue(np.array_equal(np.isnan(got), np.isnan(ref)), msg)
    ok = np.isfinite(ref)
    test.assertEqual(float(np.abs(got[ok] - ref[ok]).max()) if ok.any() else 0.0, 0.0, msg)


def aligned(test, w, sites, which, first_true, ax):
    """(the fit, the shift the user needed, how many runs fit): the fit with the program's own run if every site started
    its axis `which` (0 lines, 1 gaps) on the found peak `first_true`, else with the one shift that brings every site to
    it (the sites must agree on where they started: one number serves all)."""
    fit = run(w, sites)
    starts = {int(np.flatnonzero(rd[which].row_of_peak >= 0)[0]) for rd in fit.readings}
    test.assertEqual(len(starts), 1, "every site starts on the same line: %s" % starts)
    runs = fit.readings[0][which].runs
    need = first_true - starts.pop()
    if need:
        fit = run(w, sites, **{"shift_" + ax: need})
    return fit, need, runs


class FreeCountsTest(unittest.TestCase):
    def test_a_csv_with_fewer_rows_than_the_image_has_lines(self):
        """The csv holds 28 (26) of the image's 30 lines, the two (four) lines at its ends have no row: on every site,
        both directions of the csv's y, the comb lies on the lines of its rows and the level-2 points are those of the
        full csv's fit, bit for bit; the words say which lines are not used."""
        for cut in (1, 2):
            for name, w in two():
                sites, keeps = zip(*[cut_site(s, rows=range(cut, 30 - cut)) for s in w.sites])
                fit, need, runs = aligned(self, w, list(sites), 0, cut, "y")
                self.assertEqual(need, 0, "the program's own run is the truth's (%s, cut %d)" % (name, cut))
                self.assertEqual(runs, 1 if cut == 1 else 3, (name, cut))
                for i, (sf, keep) in enumerate(zip(fit.sites, keeps)):
                    same_points(self, sf.grid_px, w.fit.sites[i].grid_px[keep], "%s site %d cut %d" % (name, i, cut))
                    ry, rx = fit.readings[i]
                    self.assertEqual((ry.n_found, ry.n_asked, ry.n_used, ry.n_not_used, ry.n_no_line), (
                        30, 30 - 2 * cut, 30 - 2 * cut, 2 * cut, 0), (name, i))
                    self.assertEqual((rx.n_found, rx.n_used), (20, 20))
                    self.assertTrue(sf.ok, sf.words)
                    self.assertEqual(fit.used_counts[i], (30 - 2 * cut, 30 - 2 * cut, 20, 20))
                    self.assertEqual(fit.counts[i], (30 - 2 * cut, 30, 20, 20))
                self.assertFalse(fit.counts_ok)
                self.assertTrue(fit.placed_all)
                self.assertTrue(any("30 lines" in x and "are used" in x for x in fit.words), fit.words)
                if name == "LOT10_W01":
                    print("\n[say cut rows] cut %d each end: %s | %s" % (cut, fit.say_words[0], fit.words[0][:100]))
                    ends = "1st and 30th" if cut == 1 else "1st, 2nd, 29th and 30th"
                    self.assertIn("%d of 30 lines used; left out: %s from the top (the program's" % (30 - 2 * cut, ends),
                                  fit.say_words[0])

    def test_a_csv_with_fewer_columns_than_the_image_has_gaps(self):
        """The csv's columns are the last 18 of the image's 20 gaps (2 gaps more than it asks): the gaps are evenly spaced,
        so the three runs of 18 fit equally and the program cannot know which is meant. It proposes the same run on every
        site (the most centred), the words say that 3 runs fit, and the user's shift (one number for all sites) reaches the
        run that holds the csv's columns; the points are then those of the full csv's fit, bit for bit."""
        shifts = []
        for name, w in two():
            sites, keeps = zip(*[cut_site(s, cols=range(2, 20)) for s in w.sites])
            fit, need, runs = aligned(self, w, list(sites), 1, 2, "x")
            self.assertEqual(runs, 3, name)
            self.assertIn("3 runs of gaps fit as well", fit.say_words[0])
            shifts.append(need)
            for i, keep in enumerate(keeps):
                same_points(self, fit.sites[i].grid_px, w.fit.sites[i].grid_px[keep], "%s site %d" % (name, i))
                self.assertEqual((fit.readings[i][1].n_used, fit.readings[i][1].n_not_used), (18, 2))
            self.assertTrue(fit.placed_all)
        print("\n[say cut cols] 18 columns on 20 gaps: 3 runs fit; the shift that reaches the truth's run, per wafer: %s "
              "(the proposal is the centred run, 1 gap before and after; the truth is 2 before, 0 after)" % shifts)
        self.assertEqual(shifts, [1, 1])

    def test_a_line_left_out_in_the_middle(self):
        """The user leaves out the 15th line (any line, not the end): its row is placed by the grid (W15: the comb's own
        place, not measured; before it had no point), the other 29 rows are on their own lines as in the full fit, the
        sentence says it, and `placed_all` (every row on a line) reads False. The place is the one the reading gave
        (`q_px`): the same number leaves out the 15th line on the other site, too."""
        errs = []
        for name, w in two():
            ry0 = w.fit.readings[0][0]
            q = float(ry0.q_px[14])
            fit = run(w, [cut_site(s)[0] for s in w.sites], leave_out_y=[q])
            for i, sf in enumerate(fit.sites):
                ry, _rx = fit.readings[i]
                self.assertEqual(list(np.flatnonzero(ry.status == fl.LEFT_OUT)), [14], (name, i))
                ref = w.fit.sites[i].grid_px.copy()
                lab = np.asarray(w.fit.rows[i])
                row_of_line = int(w.fit.readings[i][0].row_of_peak[14])
                gone = lab == row_of_line
                self.assertTrue(gone.any())
                # the 29 rows on their lines are the full fit's bit for bit; the row of the line left out is the comb's place
                same_points(self, np.where(gone[:, None], 0.0, sf.grid_px), np.where(gone[:, None], 0.0, ref),
                            "%s site %d" % (name, i))
                self.assertTrue(np.isfinite(sf.grid_px).all())
                self.assertTrue(((~fit.measured[i]) == gone).all())
                err = float(np.abs(sf.grid_px[gone, 1] - ref[gone, 1]).max())
                errs.append(err)
                self.assertLess(err, 1.0, "the grid's place of the line left out is within a pixel of where it stands")
                self.assertEqual((ry.n_used, ry.n_no_line, ry.n_grid), (29, 0, 1))
                self.assertEqual(fit.grid_counts[i], (1, 0))
                self.assertEqual(fit.used_counts[i], (30, 30, 20, 20))        # the csv's counts hold: no more lines than rows
            self.assertFalse(fit.placed_all)
            self.assertTrue(fit.positioned_all)
            self.assertTrue(fit.counts_ok)
            if name == "LOT10_W01":
                print("\n[say middle] %s" % fit.say_words)
            self.assertIn("29 of 30 lines used; left out: 15th from the top (yours); 1 of 30 rows by "
                          "the grid, not measured", fit.say_words[0])
        print("[say middle grid] the grid's place of the 15th line less the line's own place in the full fit: max %.2f px "
              "(per site and wafer: %s)" % (max(errs), ["%.2f" % e for e in errs]))

    def test_the_shift_by_one(self):
        """The comb moved one line down the image: each row takes the next line, the last row has none (and none is made
        up); one up the other way. Spacings that alternate show it as the distance of the teeth from the lines."""
        for name, w in two():
            for sh in (1, -1):
                fit = run(w, [cut_site(s)[0] for s in w.sites], shift_y=sh)
                for i, sf in enumerate(fit.sites):
                    cy = fit.combs[i][0]
                    base = w.fit.combs[i][0]
                    order = np.argsort(base.tick_px, kind="mergesort")             # the rows from the top of the image
                    lines = base.peak_of_row[order]
                    want = np.full(30, np.nan)
                    if sh > 0:
                        want[:-1] = lines[1:]
                    else:
                        want[1:] = lines[:-1]
                    np.testing.assert_array_equal(cy.peak_of_row[order], want, "%s %d" % (name, sh))
                    self.assertEqual(fit.readings[i][0].shift, sh)
                    self.assertEqual(int((~fit.measured[i]).sum()), 20)              # one row of 20 columns by the grid
                    self.assertEqual(int(np.isnan(sf.grid_px).sum()), 0)
                self.assertFalse(fit.placed_all)
                self.assertTrue(fit.positioned_all)
                if name == "LOT10_W01":
                    print("\n[say shift] %+d: %s | distance of the teeth from their lines: median %.1f px, max %.1f px" % (
                        sh, fit.say_words[0], float(np.nanmedian(np.abs(fit.combs[0][0].distance_px))),
                        float(np.nanmax(np.abs(fit.combs[0][0].distance_px)))))

    def test_fewer_lines_found_than_asked(self):
        """29 lines for 30 rows (a y ROI cut above the last line): said as today, the fit goes on, the row without a line is
        placed by the grid (W15, not measured); `placed_all` False (not every row stands on a line), `positioned_all` True,
        `used_counts` counts the row the grid placed (30 rows, 30), this site's grid count is 1 row and the other's 0."""
        w = T.wafers()["LOT10_W01"]
        s = w.sites[0]
        last = float(np.max(s.peak[~s.wiped]))
        x0, y0, x1, y1 = s.roi_y
        cut = (x0, y0, x1, int(last - 12))
        sites = [fl.LinesSite(q.site, q.image, q.frame, q.feature, q.roi_x, cut if q.site == s.site else q.roi_y)
                 for q in w.sites]
        fit = run(w, sites)
        ry, _ = fit.readings[0]
        self.assertEqual((ry.n_found, ry.n_asked, ry.n_used, ry.n_no_line, ry.n_grid), (29, 30, 29, 0, 1))
        self.assertFalse(fit.placed_all)
        self.assertTrue(fit.positioned_all)
        self.assertEqual(fit.used_counts[0], (30, 30, 20, 20))
        self.assertEqual(fit.used_counts[1], (30, 30, 20, 20))
        self.assertEqual(fit.grid_counts, [(1, 0), (0, 0)])
        self.assertIn("1 of 30 rows by the grid, not measured", fit.say_words[0])
        self.assertEqual(int(np.isnan(fit.sites[0].grid_px[:, 1]).sum()), 0)
        self.assertEqual(int((~fit.measured[0]).sum()), 20)
        print("\n[say fewer] %s" % fit.say_words[0])

    def test_a_site_off_by_a_third_of_a_pitch(self):
        """The second site is the first site's image moved 16 px down and 20 px right (a third of the pair period 49 px and
        of the gap period 59 px), the whole image read (no ROI): the same stored place leaves out the same (15th) line and
        the lines and gaps of the second are those of the first moved, and with the csv cut to 28 rows the two lines at the
        ends are the ones not used on both."""
        w = T.wafers()["LOT10_W02"]
        a = w.sites[0]
        img = a.image
        moved = np.full_like(img, float(np.median(img)))
        moved[16:, 20:] = img[:-16, :-20]
        b = T.Site.__new__(T.Site)
        b.__dict__.update(a.__dict__)
        b.site, b.image = 2, moved
        # the leave-out place of the first site's 15th line from its own reading
        sa, _ = cut_site(a, roi=False)
        sb, _ = cut_site(b, roi=False)
        fit0 = run(w, [sa, sb])
        for i in (0, 1):
            ry, rx = fit0.readings[i]
            self.assertEqual((ry.n_used, rx.n_used), (30, 20), (i, fit0.words))
        q = float(fit0.readings[0][0].q_px[14])
        rb = fit0.readings[1][0]
        # the moved image's padding makes a 31st bump at the top of the second site (an ordinal would now be one off): the
        # place from the comb's middle is the same number for the same line
        self.assertEqual((fit0.readings[0][0].n_found, rb.n_found), (30, 31))
        jb = int(np.argmin(np.abs(rb.q_px - q)))
        self.assertEqual(jb, 15)
        self.assertLess(abs(float(rb.q_px[jb]) - q), 1.5)
        fit = run(w, [sa, sb], leave_out_y=[q])
        self.assertEqual(list(np.flatnonzero(fit.readings[0][0].status == fl.LEFT_OUT)), [14])
        self.assertEqual(list(np.flatnonzero(fit.readings[1][0].status == fl.LEFT_OUT)), [15])
        self.assertEqual(list(np.flatnonzero(fit.readings[1][0].status == fl.NOT_USED)), [0])
        ga, gb = fit.sites[0].grid_px, fit.sites[1].grid_px
        ok = np.isfinite(ga).all(axis=1) & np.isfinite(gb).all(axis=1)
        move = (gb - ga)[ok]
        # the second site's points lie 20 px right and 16 px down of the first's, to what a peak is read to
        print("\n[say third] the second site's points less the first's: x %.2f +- %.2f px, y %.2f +- %.2f px "
              "(moved 20 and 16); %d of 600 positions with a point on both; offsets of the sites %s" % (
                  float(move[:, 0].mean()), float(move[:, 0].std()), float(move[:, 1].mean()), float(move[:, 1].std()),
                  int(ok.sum()), [tuple(round(v, 1) for v in sf.offset) for sf in fit.sites]))
        self.assertLess(abs(float(move[:, 0].mean()) - 20.0), 0.6)
        self.assertLess(abs(float(move[:, 1].mean()) - 16.0), 0.6)
        self.assertEqual(int(ok.sum()), 600)                     # the 15th line left out is placed by the grid, not dropped
        # the csv cut to the middle 28 rows: the lines at the ends are the ones not used, on both sites
        ca, _ = cut_site(a, rows=range(1, 29), roi=False)
        cb, _ = cut_site(b, rows=range(1, 29), roi=False)
        fit2 = run(w, [ca, cb])
        self.assertEqual(list(np.flatnonzero(fit2.readings[0][0].status == fl.NOT_USED)), [0, 29])
        self.assertEqual(list(np.flatnonzero(fit2.readings[1][0].status == fl.NOT_USED)), [0, 1, 30])   # + the 31st bump


class RefinementTest(unittest.TestCase):
    """The kinds of line are the csv's own: a row that got no point (the user left it out, or none was found) moves none
    of them. LOT10_W02 (two sites, 600 positions each, the rows alternate 20.6 and 28.4 px)."""
    NAME = "LOT10_W02"

    def refine(self, fit):
        w = T.wafers()[self.NAME]
        rsites = []
        for s, sf, rows in zip(w.sites, fit.sites, fit.rows):
            csv_px = np.asarray(T.P.place(s.xy, fit.placement, s.size, T.P.site_centre(s.xy), sf.offset))
            m = fit.measured[len(rsites)]
            rsites.append(rf.RefineSite(s.site, s.image, sf.grid_px, csv_px, s.srcrow, rows, None if m.all() else m))
        return rf.refine_positions(rf.RefineJob(rsites, T.PITCH, matrix=fit.placement.matrix(), kind="lines"))

    def test_a_row_without_a_point_moves_no_kind(self):
        w = T.wafers()[self.NAME]
        ref = w.result
        worst = {}
        for label, at in (("the first line", 0), ("the 15th line", 14), ("the 16th line", 15)):
            q = float(w.fit.readings[0][0].q_px[at])
            fit = run(w, [cut_site(s)[0] for s in w.sites], leave_out_y=[q])
            res = self.refine(fit)
            self.assertEqual(res.lines.kinds, 2, label)
            diffs = []
            for i, rs in enumerate(res.sites):
                both = np.asarray(rs.found) & np.asarray(ref.sites[i].found)
                d = np.linalg.norm(np.asarray(rs.refined_px)[both] - np.asarray(ref.sites[i].refined_px)[both], axis=1)
                diffs.append(d)
                gone = ~fit.measured[i]                          # placed by the grid: not read, not found, kept where it is
                self.assertEqual(int(gone.sum()), 20, label)
                self.assertFalse(np.asarray(rs.found)[gone].any(), label)
                np.testing.assert_array_equal(np.asarray(rs.refined_px)[gone], fit.sites[i].grid_px[gone], label)
            d = np.concatenate(diffs)
            worst[label] = (float(np.median(d)), float(np.percentile(d, 99)), float(d.max()), len(d))
            # the same lines on the same kinds give the same points to the strip match's own noise: a swapped kind would
            # give lines matched to the other kind's mean line (the pair partner), far more than a pixel
            self.assertLess(float(np.percentile(d, 99)), 0.5, (label, worst[label]))
        print("\n[say kinds] refined points of the lines that are left against the full csv's: median / p99 / max px, n: %s"
              % worst)


class ChanceTest(unittest.TestCase):
    def test_the_score_on_the_points_measured_and_its_chance(self):
        """The placement score (csvjob's proofs and the gate) reads the positions that were measured: a line left out takes
        its 20 positions out (W15: they are placed by the grid, `fit.measured` False, passed as `found`), a csv cut to 28
        rows has 560, so the count and the chance level are those of before W15, to the shuffles' own noise. The same
        points read with the grid-placed ones put back are printed beside (not asserted to be equal: n is 1200)."""
        from semlab.ml.placescore import ScoreJob, ScoreSite, placement_score
        w = T.wafers()["LOT10_W02"]
        out = []
        for label, kw, rows in (("full csv", {}, None), ("15th line left out", {"leave_out_y": [float(
                w.fit.readings[0][0].q_px[14])]}, None), ("csv cut to 28 rows", {}, range(1, 29))):
            sites, keeps = zip(*[cut_site(s, rows=rows) for s in w.sites])
            fit = run(w, list(sites), **kw)
            vals = [np.asarray(s.values, dtype=np.float64).reshape(-1, 1) for s in sites]
            for what, found in (("measured", fit.measured), ("with the grid's", None)):
                ss = [ScoreSite(s.site, s.image, sf.grid_px, v, None if found is None else found[i])
                      for i, (s, sf, v) in enumerate(zip(w.sites, fit.sites, vals))]
                sc = placement_score(ScoreJob(ss, [T.CHECK], (59.0, 49.0), T.CHECK, fl.SCORE_HALF, "site", 400, 0))
                out.append((label, what, sc.n, round(float(sc.score), 3), round(float(sc.chance_p99), 3), sc.above))
                self.assertTrue(sc.above, (label, what))
        print("\n[say chance] (what, positions read, n, |r|, chance p99, above): %s" % out)
        by = {(o[0], o[1]): o for o in out}
        self.assertLess(by[("15th line left out", "measured")][2], by[("full csv", "measured")][2])
        self.assertLess(by[("csv cut to 28 rows", "measured")][2], by[("15th line left out", "measured")][2])
        self.assertEqual(by[("15th line left out", "with the grid's")][2], by[("full csv", "measured")][2])


def tearDownModule():
    T.tearDownModule()


class GoldenTest(unittest.TestCase):
    def test_equal_counts_are_bit_identical_to_the_code_before(self):
        """The three wafers of the fsw preset (30 rows on 30 lines, 20 columns on 20 gaps): the fit's placement, direction,
        words, each site's offset, level-2 points, comb (offset, cost, peak and distance and tick per row), counts and rows,
        and the refinement of the kind lines, equal the file made with the code before this change (75 arrays)."""
        gold = np.load(G.GOLDEN, allow_pickle=False)
        snap = G.snapshot()
        self.assertEqual(sorted(gold.files), sorted(snap))
        bad = []
        for k in gold.files:
            a, b = gold[k], np.asarray(snap[k])
            if a.dtype.kind in "US" or b.dtype.kind in "US":
                same = a.tolist() == b.tolist()
            else:
                same = a.shape == b.shape and np.array_equal(a, b, equal_nan=True)
            if not same:
                bad.append(k)
        print("\n[say golden] %d arrays compared bit for bit, %d differ %s" % (len(gold.files), len(bad), bad[:5]))
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
