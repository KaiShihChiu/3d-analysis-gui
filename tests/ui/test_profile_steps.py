"""W15-ui-findings part B: the y projection on screen is one function of what is on screen (site, channel, ROIs in
force, polarity, Advanced arguments), whatever path was taken to it: a step change (Place -> Proof -> Place, Refine and
back), the Position features page and back, a ROI drawn and not yet stored.

On the `fsw` fixture (Lines between bars). Own workspace. Every window is App(test_mode=True), cloaked (D-18).
"""
import os
import sys
import unittest

import numpy as np

from tests.ui.test_placing_lines import CA, LinesApp, say


def drawn(tab):
    """What the y and x profile views hold now: (first pixel row, copy of the values) of each."""
    pl = tab.place
    out = {}
    for k, v in (("y", pl.yprof), ("x", pl.xprof)):
        out[k] = (int(v._start), None if v._vals is None else np.array(v._vals, dtype=float))
    return out


def want(tab):
    """The profiles the screen should show: `lines_profile_of` of the image on screen with the ROIs, polarities and
    arguments in force."""
    from semlab.ui import placing_jobs as pj
    pl = tab.place
    return pj.lines_profile_of(pl.data["arr"], *pl._lines_args()[:2], pl.pol_x, pl.pol_y, pl.adv["x_pitch"],
                               pl.adv["smooth_px"])


class ProfileStepsTest(LinesApp):
    def set_y_inside(self, name):
        """The truth's y ROI is the whole height: a narrower one (a profile that starts at another row and is shorter)."""
        rx, ry = self.truth_rois(name)
        ry = (ry[0], ry[1] + 100, ry[2], ry[3] - 125)
        self.assertTrue(self.tab.act_place("set_lines_roi", which="y", box=ry))
        self.idle()
        self.assertEqual(tuple(self.tab.place.roi_y), ry)

    def same(self, a, b, what):
        for k in ("y", "x"):
            self.assertEqual(a[k][0], b[k][0], "%s: %s profile starts at another pixel" % (what, k))
            self.assertIsNotNone(a[k][1], what)
            self.assertIsNotNone(b[k][1], what)
            self.assertEqual(len(a[k][1]), len(b[k][1]), "%s: %s profile has another length" % (what, k))
            self.assertTrue(np.array_equal(a[k][1], b[k][1]), "%s: %s profile has other values" % (what, k))

    def is_function_of_state(self, what):
        """The profile on screen equals the one `lines_profile_of` gives for the state on screen."""
        w = want(self.tab)
        got = drawn(self.tab)
        self.assertEqual(got["y"][0], w["y_start"], what)
        self.assertTrue(np.array_equal(got["y"][1], np.asarray(w["y"], dtype=float)), what)
        self.assertEqual(got["x"][0], w["x_profile"].x_start, what)
        self.assertTrue(np.array_equal(got["x"][1], np.asarray(w["x_profile"].x, dtype=float)), what)

    def test_1_a_step_change_leaves_the_profile_alone(self):
        name = "LOT10_W01"
        self.open_lines(name)
        self.keep_truth_rois(name)
        self.propose()
        self.tab.act_place("use")
        self.idle()
        pl = self.tab.place
        self.assertIsNotNone(pl.stored)
        self.set_y_inside(name)         # a narrower y ROI than the one the placement was found with: only the profile reads it
        roi_y = pl.roi_y
        roi0 = (pl.roi_x, pl.roi_y)
        self.assertIsNotNone(roi_y)
        before = drawn(self.tab)
        self.assertEqual(before["y"][0], int(roi_y[1]), "the y profile starts at the ROI's top")
        self.is_function_of_state("before the step change")
        say("y profile before the step change: starts at row %d, %d values; x: starts %d, %d values" % (
            before["y"][0], len(before["y"][1]), before["x"][0], len(before["x"][1])))
        for steps in (("proof", "place"), ("refine", "place"), ("proof", "refine", "place"), ("recipe", "place")):
            for s in steps:
                if not self.tab.act_step(s):
                    self.fail("step %s refused: %s" % (s, self.tab.steps.page_state()))
                self.idle()
            self.assertEqual((pl.roi_x, pl.roi_y), roi0, steps)
            self.same(before, drawn(self.tab), "after %s" % (steps,))
            self.is_function_of_state("after %s" % (steps,))
        self.assertEqual(self.app.errors, [])

    def test_2_a_step_change_reads_no_book_again_and_keeps_the_site(self):
        name = "LOT10_W01"
        self.open_lines(name)
        pl = self.tab.place
        sites = pl.book["sites"][pl.ca]
        self.assertGreaterEqual(len(sites), 2)
        pl.act_set_site(sites[-1])
        self.idle()
        self.assertEqual(pl.site, sites[-1])
        seen = []
        orig = pl._submit

        def spy(fn, *a, **kw):
            seen.append(kw.get("view"))
            return orig(fn, *a, **kw)
        pl._submit = spy
        try:
            for s in ("proof", "place", "refine", "place"):
                self.assertTrue(self.tab.act_step(s))
                self.idle()
        finally:
            del pl._submit
        say("jobs started by four step changes: %s" % (seen,))
        self.assertNotIn("book", seen)
        self.assertNotIn("lines_book", seen)
        self.assertNotIn("site", seen)
        self.assertEqual(pl.site, sites[-1])

    def test_3_a_roi_drawn_and_not_yet_kept_survives_a_step_change(self):
        """The y ROI drawn on screen is in force at once; a step change before the csv keeps it does not drop it."""
        name = "LOT10_W01"
        self.open_lines(name)
        pl = self.tab.place
        rx, ry = self.truth_rois(name)
        ry = (ry[0], ry[1] + 100, ry[2], ry[3] - 125)
        # the ROI is set on the page (in force) while the job that keeps it has not run: no idle in between
        self.assertTrue(self.tab.act_place("set_lines_roi", which="y", box=ry))
        self.assertTrue(self.tab.act_step("place"))
        self.idle()
        self.assertEqual(tuple(pl.roi_y), tuple(ry))
        self.is_function_of_state("a ROI drawn, then a step change at once")
        self.assertEqual(drawn(self.tab)["y"][0], int(ry[1]))

    def test_4_the_profile_follows_what_the_record_says_when_it_arrives_late(self):
        """The ROIs the csv keeps come from a job that may land after the site's profiles: the profile on screen is
        read again with them (it showed the whole image under the ROI's outline)."""
        name = "LOT10_W01"
        self.open_lines(name)
        self.keep_truth_rois(name)
        self.set_y_inside(name)
        pl = self.tab.place
        # a reopened csv: the site's profiles are read before the record is back
        pl.open_csv(pl.did)
        self.idle()
        self.assertIsNotNone(pl.roi_y)
        self.is_function_of_state("a csv opened again")
        self.assertEqual(drawn(self.tab)["y"][0], int(pl.roi_y[1]))


if __name__ == "__main__":
    unittest.main()
