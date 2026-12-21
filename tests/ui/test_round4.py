"""W15-ui-round3-fixes (brief part K): the csv positions plot is at least 300 px high at 1920x1080 and a third of the right
column, the image keeps 1100 px; the found lines over the image are off by default (short ticks at the image's edges and the
marks on the profiles stay), the "Lines" control draws them across the whole image, clicks work in both states and the three
looks (used, left out, not used) stay told apart. `SEMLAB_CAPTURE_DIR` names a folder for captures at 1920x1080.
Own fixture folder name: "owner_fsw_r4"."""
import os
import sys
import tkinter as tk
import unittest

from tests.ui.test_structure_group import OwnerApp

CAP = os.environ.get("SEMLAB_CAPTURE_DIR")


def say(text):
    sys.stderr.write("[r4] %s\n" % text)


class RoundFourTest(OwnerApp):
    DROP = 1
    NAME = "owner_fsw_r4"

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

    def big(self, size="1920x1080"):
        from tests.ui.helpers import settle
        self.app.root.geometry(size)
        settle(self.app, rounds=1)
        pl = self.tab.place
        for p in (pl.yprof, pl.xprof):
            p.flush()
        return pl

    def shot(self, name):
        if not CAP:
            return
        self.big()
        OwnerApp.shot(self, name)

    def items(self, pl, colour):
        img, out = pl.img, 0
        for i in img.find_all():
            try:
                if str(img.itemcget(i, "fill")).lower() == colour:
                    out += 1
            except tk.TclError:             # an image item has no colour
                pass
        return out

    # ------------------------------------------------------------------------------------------ the positions plot
    def test_1_the_positions_plot_is_300_px_high_and_a_third_of_the_column_with_the_image_whole(self):
        from semlab.plot import SHOWN_TOO_SMALL
        pl = self.page_lines()
        for size, least in (("1920x1080", 300), ("2048x1152", 300)):
            pl = self.big(size)
            h, col = pl.pos_plot.winfo_height(), pl.side.winfo_height()
            say("%s: plot %d x %d px, column %d px (%.0f %%), image area %d, views %d" % (
                size, pl.pos_plot.winfo_width(), h, col, 100.0 * h / col, pl.img.winfo_width(), pl.views.winfo_width()))
            self.assertGreaterEqual(h, least, "the csv positions plot is squeezed at %s" % size)
            self.assertGreaterEqual(3 * h, col, "the plot is under a third of the right column at %s" % size)
            self.assertGreaterEqual(pl.views.winfo_width(), 1100, "the image area gave room at %s" % size)
            self.assertNotEqual(pl.pos_plot.shown.what, SHOWN_TOO_SMALL)
            # the picker and its check box are one row under the plot, the plot has the rest of its cell
            self.assertLessEqual(abs(pl.pick_row.winfo_rooty() - (pl.pos_plot.winfo_rooty() + h)), 6)
            self.assertTrue(pl.feat_cb.winfo_ismapped() and pl.lone_cb.winfo_ismapped())
            self.assertEqual(pl.feat_cb.winfo_rooty() // 20, pl.lone_cb.winfo_rooty() // 20, "one row")
            self.assertLessEqual(pl.lone_cb.winfo_rootx() + pl.lone_cb.winfo_width(), pl.side.winfo_rootx() + pl.side.winfo_width())
        self.assertEqual(self.app.errors, [])

    def test_2_what_left_the_plots_cell_is_still_said(self):
        pl = self.page_lines()
        c = pl.choice_state()
        say("choice: %s" % {k: c[k] for k in ("feature", "lone", "note", "tip", "lone_n")})
        self.assertIn("Leave out rows / columns of one point", c["tip"])
        # the stale words and the feature gone are said under the views (not in a row under the plot)
        for text in (pl.choice_stale,):
            self.assertEqual(text, "")
        pl.choice_stale = "What is stored was made under another choice: fit again."
        pl._say()
        self.assertIn("fit again", pl.words.whole_text)
        pl.choice_stale = ""
        pl._say()
        self.assertEqual(self.app.errors, [])

    # ------------------------------------------------------------------------------------------ the lines
    def test_3_nothing_is_drawn_over_the_image_by_default_the_marks_stay_and_the_control_draws_the_lines(self):
        """W15 round 6 (the owner: "remove the lines altogether"): off, not even the edge ticks of round 4 stand on the image."""
        from semlab.ui.widgets.placeview import FOUND_LOOK
        pl = self.page_lines()
        F = self.F()
        self.assertFalse(F["visible"], "the lines are off until the user asks")
        self.assertTrue(F["check_enabled"])
        self.assertFalse(pl.img.found_visible())
        self.assertFalse(pl.yprof.page_state()["found_on"])
        n_lines = len(F["image"])
        used = FOUND_LOOK[0][0]
        off = dict((s, self.items(pl, FOUND_LOOK[s][0])) for s in (0, 1, 2, 3))
        say("off: %d found lines and gaps held, canvas items by look %s" % (n_lines, off))
        self.assertEqual(sum(off.values()), 0, "the image carries nothing of the fit while the lines are off (no ticks)")
        # the profiles' marks are there with the lines off
        for prof in (pl.yprof, pl.xprof):
            ps = prof.page_state()
            self.assertGreater(ps["peaks"], 0)
            self.assertGreater(sum(ps["found"]), 0)
        self.shot("place_lines_off")
        # on: the lines across the image, in their looks
        self.assertTrue(self.tab.act_place("show_lines", on=True))
        self.app.root.update()
        self.assertTrue(self.F()["visible"])
        self.assertTrue(pl.img.found_visible())
        self.assertTrue(pl.yprof.page_state()["found_on"])
        on = dict((s, self.items(pl, FOUND_LOOK[s][0])) for s in (0, 2))
        say("on: canvas items by look %s" % on)
        self.assertGreaterEqual(on[0], 20, "the used lines and gaps are drawn")
        self.assertGreater(on[2], 0)
        img_w = pl.img.winfo_width()
        longest = 0
        for i in pl.img.find_all():
            try:
                if str(pl.img.itemcget(i, "fill")).lower() != used:
                    continue
            except tk.TclError:
                continue
            x0, y0, x1, y1 = pl.img.bbox(i)
            longest = max(longest, x1 - x0, y1 - y0)
        self.assertGreater(longest, 0.4 * min(img_w, pl.img.winfo_height()), "the lines are not drawn across the image")
        self.shot("place_lines_on")
        self.assertTrue(self.tab.act_place("show_lines", on=False))
        self.app.root.update()
        self.assertEqual(self.items(pl, used), 0)
        self.assertEqual(self.app.errors, [])

    def test_4_the_profiles_take_clicks_always_the_image_only_with_the_lines_drawn(self):
        pl = self.page_lines()
        self.tab.act_place("show_lines", on=False)
        F = self.F()
        used = [i for i, s in enumerate(F["status"]["lines"]) if s == 0]
        k = used[3]
        q = float(F["y"][k][0])
        xr, _yr = pl._found_extent()
        mid = 0.5 * (xr[0] + xr[1])
        near_end = xr[0] + 2.0
        self.assertFalse(pl.lines_var.get())
        # off: nothing is drawn on the image, so it takes no click on a line (neither in the middle nor at its end)
        self.assertFalse(pl._found_image_click(mid, q), "a click on the image picks a line that is not drawn")
        self.assertFalse(pl._found_image_click(near_end, q), "a click where a tick used to be does nothing")
        self.assertEqual(self.F()["status"]["lines"][k], 0)
        self.assertEqual(pl._found_near("y", q), k, "the profile finds the line")
        # the profile's click leaves it out, a second takes it back
        self.assertTrue(pl._found_profile_click("y", q))
        self.idle(300)
        self.assertEqual(self.F()["status"]["lines"][k], 1, "the profile's click left the line out")
        self.assertTrue(pl._found_profile_click("y", q))
        self.idle(300)
        self.assertEqual(self.F()["status"]["lines"][k], 0, "the profile's second click took it back")
        # on: the image takes the click as it did
        self.assertTrue(self.tab.act_place("show_lines", on=True))
        self.app.root.update()
        self.assertEqual(pl._found_near("y", q, mid), k)
        self.assertTrue(pl._found_image_click(mid, q))
        self.idle(300)
        self.assertEqual(self.F()["status"]["lines"][k], 1)
        self.assertTrue(pl._found_image_click(mid, q))
        self.idle(300)
        self.assertEqual(self.F()["status"]["lines"][k], 0)
        self.tab.act_place("show_lines", on=False)
        self.assertEqual(self.app.errors, [])

    def test_5_the_looks_stand_apart_as_lines(self):
        from semlab.ui.widgets.placeview import FOUND_LOOK
        pl = self.page_lines()
        self.assertEqual(len(set(FOUND_LOOK.values())), 4, "used, left out, not used, placed by the grid")
        F = self.F()
        used = [i for i, s in enumerate(F["status"]["lines"]) if s == 0]
        self.assertTrue(pl.act_found_click("y", used[5]))
        self.idle(300)
        self.assertEqual(self.F()["status"]["lines"][used[5]], 1)
        for on in (False, True):
            self.assertTrue(self.tab.act_place("show_lines", on=on))
            self.app.root.update()
            got = dict((s, self.items(pl, FOUND_LOOK[s][0])) for s in (0, 1, 2))
            say("lines %s: items used %d, left out %d, not used %d" % (on, got[0], got[1], got[2]))
            for s in (0, 1, 2):
                if on:
                    self.assertGreater(got[s], 0, "look %d is not drawn with the lines on" % s)
                else:
                    self.assertEqual(got[s], 0, "look %d is drawn over the image with the lines off" % s)
            self.shot("place_looks_" + ("on" if on else "off"))
        self.assertTrue(pl.act_found_click("y", used[5]))
        self.idle(300)
        self.assertEqual(self.app.errors, [])
        self.tab.act_place("show_lines", on=False)

    def test_6_the_large_view_follows_the_control(self):
        pl = self.page_lines()
        self.tab.act_place("show_lines", on=False)
        self.assertTrue(self.tab.act_place("large_view"))
        self.idle()
        lv = pl.large
        self.assertFalse(lv.img.found_visible())
        self.assertFalse(lv.yprof.page_state()["found_on"])
        self.tab.act_place("close_large_view")
        self.idle()
        self.assertTrue(self.tab.act_place("show_lines", on=True))
        self.assertTrue(self.tab.act_place("large_view"))
        self.idle()
        lv = pl.large
        self.assertTrue(lv.img.found_visible())
        self.tab.act_place("close_large_view")
        self.idle()
        self.assertEqual(self.app.errors, [])

    def test_z_captures(self):
        if not CAP:
            self.skipTest("SEMLAB_CAPTURE_DIR not set")
        pl = self.page_lines()
        self.assertTrue(self.tab.act_place("show_lines", on=False))
        pl = self.big()
        self.shot("place_lines_default_off")
        self.assertTrue(self.tab.act_place("show_lines", on=True))
        self.shot("place_lines_on_taller_plot")
        self.assertEqual(pl.pos_plot.winfo_height() >= 300, True)


class SmallWindowTest(OwnerApp):
    """The 1280x775 client at this machine's display factor (125 %): the narrow column has the check box in a row of its own, the positions plot is not
    "Too small", nothing of the picker is cut (the short fold may put the plot and the controls in one cell)."""
    DROP = 1
    NAME = "owner_fsw_r4s"
    SIZE = "1280x775"

    def test_1_the_picker_fits_the_narrow_column_and_the_plot_says_something(self):
        from semlab.plot import SHOWN_TOO_SMALL
        from tests.ui.helpers import settle
        name = "LOT10_W01"
        self.open_lines(name)
        self.keep_truth_rois(name)
        self.propose()
        self.idle()
        pl = self.tab.place
        self.app.root.geometry(self.SIZE)
        settle(self.app, rounds=1)
        pl.frame.update_idletasks()
        say("%s dpi %s (client): wide %s, plot %dx%d, short %s, column %d px" % (
            self.SIZE, "125 %", pl._pick_wide, pl.pos_plot.winfo_width(), pl.pos_plot.winfo_height(), pl.short,
            pl.side.winfo_width()))
        self.assertFalse(pl._pick_wide, "the narrow column puts the check box in a row of its own")
        for view in ("step", "csv"):
            if pl.short:        # the plot and the step's controls share a cell: look at the plot's
                pl.act_side("csv" if view == "csv" else pl.side_page)
                settle(self.app, rounds=1)
            if not pl.pos_plot.winfo_ismapped():
                continue
            pl.pos_plot.update_idletasks()
            right = pl.side.winfo_rootx() + pl.side.winfo_width()
            say("%s dpi %s: view %s plot %dx%d, picker %s, check %s" % (
                self.SIZE, "125 %", view, pl.pos_plot.winfo_width(), pl.pos_plot.winfo_height(),
                (pl.feat_cb.winfo_rootx() + pl.feat_cb.winfo_width() - right, pl.feat_cb.winfo_width(), pl.feat_cb.winfo_reqwidth()),
                (pl.lone_cb.winfo_rootx() + pl.lone_cb.winfo_width() - right, pl.lone_cb.winfo_width(), pl.lone_cb.winfo_reqwidth())))
            for w in (pl.feat_cb, pl.lone_cb):
                self.assertLessEqual(w.winfo_rootx() + w.winfo_width(), right, "cut at the column's right edge")
                self.assertGreaterEqual(w.winfo_width(), w.winfo_reqwidth(), "a control is narrower than its request")
            self.assertNotEqual(pl.pos_plot.shown.what, SHOWN_TOO_SMALL, "Too small at %s" % self.SIZE)
            if CAP:
                self.shot("small_%s" % view)
        self.assertEqual(self.app.errors, [])


if __name__ == "__main__":
    unittest.main()
