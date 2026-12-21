"""W15-ui-profile-drawing (brief part I): the profiles of the Place page and of the Large view are one drawing code, a Pillow
picture drawn at 3x and reduced.

What the tests hold: the curve is antialiased (many grey levels, a preview has few); more samples than pixels draw each
pixel's minimum and maximum (a one-sample spike is not lost); the marks stand on the image's rows / columns at three zooms
and pans; the range outside the ROI is shaded; the value numbers are there (Large: ticks and position axis, small: minimum
and maximum); a burst of draws draws a preview and the fine picture once it rests; the redraw time of a 2000-sample
profile at the Large view's size is printed ("[draw] ..."). `SEMLAB_CAPTURE_DIR` names a folder for captures at 1920x1080
(none shows a path of the user's home: the fixture is under a temp folder and no page of these shows one).
Own fixture folder name: "owner_fsw_prof".
"""
import os
import sys
import time
import tkinter as tk
import unittest

import numpy as np

from tests.ui.test_structure_group import OwnerApp

CAP = os.environ.get("SEMLAB_CAPTURE_DIR")
PROFILE_SS_ = 3         # semlab.ui.widgets.placeview.PROFILE_SS: the fine picture's supersampling


def say(text):
    sys.stderr.write("[draw] %s\n" % text)


def rgb(h):
    return np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)], dtype=np.float64)


def near(img, colour, tol=30):
    a = np.asarray(img.convert("RGB"), dtype=np.float64)
    return np.abs(a - rgb(colour)).sum(axis=2) <= tol


class ProfileDrawTest(OwnerApp):
    DROP = 1
    NAME = "owner_fsw_prof"

    def F(self):
        return self.tab.place.found_state()

    def page_lines(self):
        name = "LOT10_W01"
        self.open_lines(name)
        self.keep_truth_rois(name)
        self.propose()
        self.idle()
        self.assertTrue(self.app.root.update() is None)
        return self.tab.place

    def fine(self, *profs):
        for p in profs:
            p.flush()

    def shot(self, name):
        """The page at 1920x1080 with the fine pictures of the profiles (a capture a moment after a drag is a preview)."""
        if not CAP:
            return
        pl = self.tab.place
        self.app.root.geometry("1920x1080")
        from tests.ui.helpers import settle
        settle(self.app, rounds=1)
        self.fine(pl.yprof, pl.xprof)
        OwnerApp.shot(self, name)

    def set_view(self, img, box):
        img._view = tuple(float(v) for v in box)
        img.redraw()

    def test_1_the_curve_is_antialiased_and_the_preview_is_not(self):
        pl = self.page_lines()
        for prof in (pl.yprof, pl.xprof):
            prof.flush()
            w, h = prof.winfo_width(), prof.winfo_height()
            m = prof._map()
            self.assertIsNotNone(m)
            fine = prof._paint(3, w, h, m)
            quick = prof._paint(1, w, h, m)
            self.assertEqual(fine.size, (w, h))
            self.assertEqual(quick.size, (w, h))
            g3 = np.unique(np.asarray(fine.convert("L")))
            g1 = np.unique(np.asarray(quick.convert("L")))
            say("%s profile %dx%d: grey levels fine %d, preview %d" % (prof.axis, w, h, len(g3), len(g1)))
            self.assertGreater(len(g3), len(g1) + 12, "the fine picture is not antialiased")
        self.assertEqual(self.app.errors, [])

    def test_2_more_samples_than_pixels_keep_each_pixels_minimum_and_maximum(self):
        pl = self.page_lines()
        prof = pl.yprof
        img = pl.img
        vm = img.view_map("y")
        lo, hi = vm[2], vm[3]
        n = int(hi - lo) + 1
        self.assertGreater(n, 600)
        vals = np.zeros(n) + 10.0
        j = n // 2 + 1
        vals[j] = 90.0
        prof.set_profile(vals, int(lo), [], False)
        prof.set_ticks([])
        prof.set_found([])
        prof.set_marks(None)
        prof.flush()
        a, b, _l, _h, _pl = prof._map()
        self.assertLess(abs(a), 1.0, "the premise: fewer than one canvas pixel per sample")
        w, h = prof.winfo_width(), prof.winfo_height()
        pic = np.asarray(prof._paint(3, w, h, prof._map()).convert("L"), dtype=np.float64)
        row = int(round(a * (int(lo) + j) + b))
        band = pic[max(0, row - 2):row + 3, w - 14:w - 3]
        say("spike at row %d: darkest value near the far end of the value axis %d" % (row, band.min()))
        self.assertLess(band.min(), 190, "the one-sample spike was lost between the pixel's samples")

    def test_3_the_marks_stand_on_the_image_rows_at_every_zoom_and_pan(self):
        pl = self.page_lines()
        prof, img = pl.yprof, pl.img
        used = [i for i, s in enumerate(self.F()["status"]["lines"]) if s == 0]
        q = float(self.F()["y"][used[2]][0])
        green = "#2fbf71"
        W, H = img._img.size
        views = [None, (0.0, float(W), q - 90.0, q + 90.0), (W * 0.25, W * 0.75, q - 400.0, q + 40.0)]
        for view in views:
            if view is None:
                img._view = None
                img.redraw()
            else:
                self.set_view(img, view)
            vals = np.linspace(0, 1, 4000)[:H] * 0 + 50.0 + 20.0 * np.sin(np.arange(H) / 7.0)
            prof.set_profile(vals, 0, [q], False)
            prof.set_found([(q, 0)])
            prof.set_ticks([])
            prof.set_marks(None)
            prof.flush()
            a, b, lo, hi, plot = prof._map()
            want = a * q + b
            w, h = prof.winfo_width(), prof.winfo_height()
            pic = prof._paint(3, w, h, prof._map())
            hit = near(pic, green, 60)
            ys, xs = np.nonzero(hit)
            self.assertGreater(len(ys), 10, "the used peak is not drawn (view %s)" % (view,))
            got = float(ys.mean())
            say("view %s: mark row %.2f, image row of the line %.2f (a=%.3f)" % (view, got, want, a))
            self.assertAlmostEqual(got, want, delta=1.0)
            # and the image draws its found line at the same canvas row
            tr = img._tr
            self.assertAlmostEqual(float(tr.py(q + 0.5)) + (img.winfo_rooty() - prof.winfo_rooty()), want, delta=0.51)
        img._view = None
        img.redraw()
        self.assertEqual(self.app.errors, [])

    def test_4_the_range_outside_the_roi_is_shaded_and_the_numbers_are_there(self):
        pl = self.page_lines()
        for prof in (pl.yprof, pl.xprof):
            prof.flush()
            a, b, lo, hi, plot = prof._map()
            w, h = prof.winfo_width(), prof.winfo_height()
            pic = np.asarray(prof._paint(3, w, h, prof._map()).convert("RGB"), dtype=np.float64)
            s0 = a * (prof._start - 0.5) + b
            e0 = a * (prof._start + len(prof._vals) - 0.5) + b
            say("%s: ROI from %.0f to %.0f on the canvas, plot %s" % (prof.axis, s0, e0, plot))
            shade = rgb("#eef1f4")
            outside = []
            if s0 - plot[0] > 6:
                outside.append(int(plot[0] + (s0 - plot[0]) / 2))
            if plot[1] - e0 > 6:
                outside.append(int(e0 + (plot[1] - e0) / 2))
            self.assertTrue(outside, "the premise: some of the image lies outside the ROI")
            for c in outside:
                px = pic[c, 4] if prof.axis == "y" else pic[4, c]
                px2 = pic[c, w - 3] if prof.axis == "y" else pic[h - 3, c]
                self.assertTrue(np.abs(px - shade).sum() < 6 or np.abs(px2 - shade).sum() < 6, (prof.axis, c, px, px2))
            self.assertEqual(len(prof.number_texts), 2, prof.number_texts)
        self.assertEqual(self.app.errors, [])

    def test_5_a_burst_draws_a_preview_and_the_fine_picture_comes_at_rest(self):
        pl = self.page_lines()
        prof, img = pl.yprof, pl.img
        prof.flush()
        self.assertEqual(prof._scale_drawn, 3)
        time.sleep(0.2)
        n0 = prof.draws
        for i in range(6):
            img._view = (0.0 + i * 5, float(img._img.size[0]), 0.0 + i * 5, float(img._img.size[1]))
            img.redraw()
        self.assertEqual(prof._scale_drawn, 1, "a draw in a burst is a preview")
        self.assertIsNotNone(prof._fine_id)
        end = time.perf_counter() + 3.0
        while prof._scale_drawn != 3 and time.perf_counter() < end:
            self.app.root.update()
            time.sleep(0.01)
        self.assertEqual(prof._scale_drawn, 3, "the fine picture did not come after the drag rested")
        self.assertIsNone(prof._fine_id)
        say("burst: %d draws for 6 redraws" % (prof.draws - n0))
        img._view = None
        img.redraw()
        self.assertEqual(self.app.errors, [])

    def test_6_redraw_time_of_2000_samples_at_the_large_views_size(self):
        from tests.ui.helpers import check_budget, idle_lateness, settle
        pl = self.page_lines()
        self.app.root.geometry("1920x1080")
        settle(self.app, rounds=1)
        self.assertTrue(self.tab.act_place("large_view"))
        self.idle()
        lv = pl.large
        self.app.root.update()
        base = [idle_lateness(self.app.root, 0.3)]
        worst = []
        for prof in (lv.xprof, lv.yprof):
            n = 2000
            rng = np.random.RandomState(3)
            vals = 80.0 + 40.0 * np.sin(np.arange(n) / 9.0) + rng.randn(n) * 6.0
            prof.set_profile(vals, 0, list(np.arange(20, n, 60.0)), False)
            prof.flush()
            w, h = prof.winfo_width(), prof.winfo_height()
            m = prof._map()
            for scale in (3, 1):
                prof._paint(scale, w, h, m)
                t = []
                for _ in range(15):
                    t0 = time.perf_counter()
                    prof._paint(scale, w, h, m)
                    t.append((time.perf_counter() - t0) * 1000.0)
                t2 = []
                for _ in range(15):
                    t0 = time.perf_counter()
                    prof._draw_now(scale)
                    t2.append((time.perf_counter() - t0) * 1000.0)
                say("Large %s profile %dx%d, %d samples, scale %d: paint median %.1f ms (max %.1f), whole draw median %.1f ms "
                    "(max %.1f)" % (prof.axis, w, h, n, scale, float(np.median(t)), max(t), float(np.median(t2)), max(t2)))
                if scale == PROFILE_SS_:
                    worst.append((float(np.median(t2)), max(t2)))
        base.append(idle_lateness(self.app.root, 0.3))
        med, mx = max(a for a, _b in worst), max(b for _a, b in worst)
        # a redraw is a Tk-thread stall: the page's budget is 50 ms (p99), so the fine picture must be well under it
        check_budget(self, med < 25.0 and mx < 50.0, "Large view profile, 2000 samples, fine redraw: median %.1f ms, max %.1f ms "
                     "(budget: median under 25 ms, max under 50 ms)" % (med, mx), base)
        self.tab.act_place("close_large_view")
        self.idle()
        self.assertEqual(self.app.errors, [])

    # ------------------------------------------------------------------------------------------------ part J
    def test_8_more_lines_than_rows_is_said_in_the_normal_ink_and_fewer_in_red_until_use_anyway(self):
        pl = self.page_lines()
        L = self.L()
        say("28 rows, 30 lines: counts %r ok %s red %s cols_red %s" % (L["counts_shown"], L["counts_ok"], L["counts_red"],
                                                                      L["cols_red"]))
        self.assertTrue(L["counts_ok"])
        self.assertFalse(L["counts_red"], "more lines than rows is no error")
        self.assertFalse(L["cols_red"])
        # the user leaves two lines out: 28 of 30 minus 2 is fewer than the csv asks: red until "Use anyway"
        used = [i for i, s in enumerate(self.F()["status"]["lines"]) if s == 0]
        for k in used[3:5]:
            self.assertTrue(pl.act_found_click("y", k))
            self.idle(300)
        # W15 round 6: the two rows left without a line are placed by the grid (inside the image): the page goes on, says so
        # in the normal ink, and asks for nothing
        self.assertFalse(self.F()["pending"])
        L = self.L()
        say("two left out: counts %r red %s cols_red %s" % (L["counts_shown"], L["counts_red"], L["cols_red"]))
        self.assertTrue(L["counts_ok"] and L["fit"]["positioned_all"])
        self.assertFalse(L["fit"]["placed_all"], "two rows stand on no line")
        self.assertIn("2 by the grid", L["counts_shown"])
        self.assertFalse(L["counts_red"] or L["cols_red"], "nothing for the user to do")
        name = "LOT10_W02"
        self.open_lines(name)
        rx, ry = self.truth_rois(name)
        self.assertTrue(self.tab.act_place("set_lines_roi", which="x", box=rx))
        self.idle()
        half = (ry[0], ry[1], ry[2], ry[1] + (ry[3] - ry[1]) // 2)
        self.assertTrue(self.tab.act_place("set_lines_roi", which="y", box=half))
        self.idle()
        L = self.propose()
        self.assertTrue(self.F()["pending"])
        self.assertTrue(L["counts_red"] or L["cols_red"], "the user must act: red")
        self.assertTrue(pl.act_use_anyway())
        self.idle()
        L = self.L()
        self.assertFalse(L["counts_red"])
        self.assertFalse(L["cols_red"])
        self.assertEqual(self.app.errors, [])

    def test_9_every_sentence_label_of_the_right_side_gives_its_whole_text_when_cut(self):
        from semlab.ui.widgets.cutlabel import CutLabel
        pl = self.page_lines()
        self.app.root.geometry("1920x1080")
        self.assertTrue(__import__("tests.ui.helpers", fromlist=["settle"]).settle(self.app, rounds=1))
        seen, cut, plain = 0, 0, []

        def walk(w):
            nonlocal seen, cut
            for c in w.winfo_children():
                if isinstance(c, CutLabel):
                    seen += 1
                    tip = c.tip.text_of(None)
                    if c.is_cut():
                        cut += 1
                        self.assertEqual(tip, c.whole_text, "a cut sentence has no tooltip with its whole text")
                    else:
                        self.assertIsNone(tip)
                elif c.winfo_class() == "TLabel" and len(str(c.cget("text"))) > 24:
                    plain.append(str(c.cget("text")))
                walk(c)
        walk(pl.side)
        say("right side: %d sentence labels, %d cut (each with its whole text in the tooltip); long plain labels %s" % (
            seen, cut, plain))
        self.assertGreater(seen, 8)
        self.assertEqual(plain, [], "a sentence label that is not a CutLabel has no tooltip")
        self.assertEqual(self.app.errors, [])

    def test_a_the_contrast_slider_is_110_wide_and_the_views_keep_1100(self):
        from tests.ui.helpers import settle
        pl = self.tab.place
        for size in ("1920x1080", "2048x1152"):
            self.app.root.geometry(size)
            settle(self.app, rounds=1)
            pl.frame.update_idletasks()
            sw, vw = pl.contrast_slider.winfo_width(), pl.views.winfo_width()
            say("%s: slider %d px, y profile %d px, image %d px, views %d" % (size, sw, pl.yprof.winfo_width(),
                                                                           pl.img.winfo_width(), vw))
            self.assertGreaterEqual(sw, 110)
            self.assertGreaterEqual(vw, 1100)
            self.assertLess(pl.contrast_label.winfo_rooty() - pl.contrast_slider.winfo_rooty(), 60)
        self.assertEqual(self.app.errors, [])

    def test_b_the_large_view_carries_the_pages_marks_on_its_projections(self):
        pl = self.page_lines()
        self.tab.act_place("use")
        self.idle()
        self.tab.act_place("refine")
        self.idle(600)
        self.assertTrue(self.tab.act_place("large_view"))
        self.idle()
        self.app.root.update()
        lv = pl.large
        for prof in (lv.yprof, lv.xprof):
            prof.flush()
        for page, big in ((pl.yprof, lv.yprof), (pl.xprof, lv.xprof)):
            a, b = page.page_state(), big.page_state()
            say("%s: page %s | large %s" % (page.axis, dict((k, a[k]) for k in ("n", "peaks", "ticks", "found")),
                                            dict((k, b[k]) for k in ("n", "peaks", "ticks", "found"))))
            for k in ("n", "peaks", "ticks", "off", "picked", "found", "found_on"):
                self.assertEqual(a[k], b[k], "%s: the Large view differs in %s" % (page.axis, k))
            self.assertGreater(a["ticks"], 0)
            self.assertGreater(sum(a["found"]), 0)
            self.assertEqual((a["marks"] is None), (b["marks"] is None))
            if a["marks"] is not None:
                self.assertEqual(a["marks"]["use"], b["marks"]["use"])
        self.assertGreater(lv.xprof.page_state()["marks"]["drawn"]["use"], 0, "the points in use are drawn on the Large view")
        self.assertEqual(lv.img.found_visible(), pl.img.found_visible())
        self.assertEqual(len(lv.img.found()), len(pl.img.found()))
        self.tab.act_place("close_large_view")
        self.idle()
        self.assertEqual(self.app.errors, [])

    def test_c_runs_that_fit_equally_are_said_and_the_say_reaches_the_recipe_job(self):
        from types import SimpleNamespace as NS
        from semlab.ml.csvjob import CsvJob
        from semlab.ui import placing_jobs as pj
        from semlab.ui import recipe_jobs as rj
        one = NS(runs=1)
        fit = NS(readings=[None, (NS(runs=3), one), (one, NS(runs=2))])
        self.assertEqual(pj.runs_words(fit), "3 runs of lines fit equally; 2 runs of gaps fit equally: shift if this is not the "
                                             "one.")
        self.assertEqual(pj.runs_words(NS(readings=[(one, one)])), "")
        self.assertEqual(pj.runs_words(NS(readings=None)), "")
        # the sentence reaches the page's found words
        pl = self.page_lines()
        from unittest import mock
        words = "4 runs of lines fit equally: shift if this is not the one."
        with mock.patch.object(pj, "runs_words", return_value=words):
            pl._found_shown()
            self.assertTrue(pl.found_words.endswith(words), pl.found_words)
            self.assertIn("4 runs of lines fit equally", pl.copy_label.whole_text)
        pl._found_shown()
        self.assertNotIn("runs of", pl.found_words)
        # the say of the recipe: the ten keys as they are (the start, the start row and the count too), none that the recipe
        # lacks, and CsvJob takes them
        say_in = {"leave_out_y": (12.5, 80.0), "shift_y": 1, "leave_out_x": (), "shift_x": -1, "start_x": 7.5, "start_row_x": 1,
                  "count_y": 4, "check": "F", "channel": "BSE"}
        self.assertEqual(rj.say_kw(say_in), {"leave_out_y": (12.5, 80.0), "shift_y": 1, "leave_out_x": (), "shift_x": -1,
                                             "start_x": 7.5, "start_row_x": 1, "count_y": 4})
        self.assertEqual(len(rj.SAY_KEYS), 10)
        self.assertEqual(rj.say_kw({"check": "F"}), {})
        fields = set(CsvJob.__dataclass_fields__) if hasattr(CsvJob, "__dataclass_fields__") else set()
        for k in rj.SAY_KEYS:
            self.assertIn(k, fields, "CsvJob does not take %s" % k)
        from semlab.data import rois as data_rois
        self.assertEqual(tuple(rj.SAY_KEYS), tuple(data_rois.SAY_KEYS))
        self.assertEqual(self.app.errors, [])

    # ------------------------------------------------------------------------------------------------ captures
    def test_z_captures(self):
        if not CAP:
            self.skipTest("SEMLAB_CAPTURE_DIR not set")
        from semlab.ui import background as bg
        from tests.ui.helpers import settle
        pl = self.page_lines()
        self.tab.act_place("show_lines", on=True)
        self.app.root.geometry("1920x1080")
        settle(self.app, rounds=1)
        for p in (pl.yprof, pl.xprof):
            p.flush()
        self.shot("place_lines_kind")
        self.assertTrue(self.tab.act_place("large_view"))
        self.idle()
        lv = pl.large
        self.app.root.update()
        F = self.F()
        used = [float(F["y"][i][0]) for i, s in enumerate(F["status"]["lines"]) if s == 0]
        W, H = lv.img._img.size
        for name, view in (("large_zoomed_out", None),
                           ("large_zoomed_in_five_lines", (W * 0.30, W * 0.62, used[4] - 20.0, used[8] + 20.0))):
            if view is None:
                lv.img._view = None
                lv.img.redraw()
            else:
                self.set_view(lv.img, view)
            settle(self.app, rounds=1)
            for p in (lv.yprof, lv.xprof):
                p.flush()
            say("%s: view asked %s, in force %s, map y %s, x %s" % (name, view, lv.img._view, lv.img.view_map("y"),
                                                                  lv.img.view_map("x")))
            os.makedirs(CAP, exist_ok=True)
            lv.top.update()
            bg.capture(lv.top).save(os.path.join(CAP, "%s.png" % name))
        self.tab.act_place("close_large_view")
        self.idle()


if __name__ == "__main__":
    unittest.main()
