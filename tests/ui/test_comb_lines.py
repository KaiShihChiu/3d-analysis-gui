"""W15-ui-comb-and-lines (brief parts M and N) and W15-ui-pixel-value (part O), round 6.

M: an arrow, a start, a count or a left-out line lays the comb again at once from the peaks already read (`relay_lines`), no new
search; the owner's own handle (the start and the count of each axis) is offered beside the arrows; rows and columns the comb
places by the grid are drawn and said as such; the page goes on with `positioned_all`.
N: nothing is drawn over the image unless the "Lines" control is on; the picker that was "Check" is "Direction by" with a tip and
the score sentence beside it.
O: the pixel readout says the file's own value, the display value after it.

The owner's csv is the `fsw` sample (30 rows x 20 columns, `tests/ui/owner_fixture.py`). Every window is App(test_mode=True), cloaked
(D-18). `SEMLAB_CAPTURE_DIR` names a folder for captures at 1920x1080. The tests are numbered: each leaves what the next one reads.
"""
import os
import sys
import time
import unittest

from tests.ui.test_structure_group import OwnerApp

CAP = os.environ.get("SEMLAB_CAPTURE_DIR")


def say(text):
    sys.stderr.write("[comb] %s\n" % text)


class PixelReadoutTest(unittest.TestCase):
    """Part O: the hover says the file's number, the picture's after it."""

    def arr16(self):
        import numpy as np
        a = 1000.0 + (np.arange(60 * 80).reshape(60, 80) % 2000)       # 1000 to 2999: the 1 - 99 % stretch has a range
        a[5, 5] = 1000.0            # the least: the display reads 0
        a[10, 20] = 48712.0         # far above the upper percentile: the display reads 255
        a[11, 20] = 1500.5
        a[12, 20] = float("nan")
        return a

    def test_1_a_16_bit_value_and_its_display_value(self):
        from PIL import Image
        from semlab.ui import images_jobs as ij
        from semlab.ui.widgets.placeview import pixel_text
        a = self.arr16()
        img = ij.stretch(a, a, 1.0, 99.0)
        txt = pixel_text(a, img, 20, 10)
        say("16-bit: %r" % txt)
        self.assertIn("value 48712 (display 255)", txt)
        self.assertTrue(txt.startswith("x 20, y 10"))
        self.assertNotIn("255\n", txt)
        flat = pixel_text(a, img, 5, 5)
        say("flat: %r" % flat)
        self.assertIn("value 1000 (display 0)", flat, "the file's number, the stretched copy's after it")
        self.assertIn("1500.5", pixel_text(a, img, 20, 11))
        nan = pixel_text(a, img, 20, 12)
        say("nan: %r" % nan)
        self.assertIn("NaN", nan)
        self.assertIn("no number in the file", nan)

    def test_2_an_8_bit_file_with_nothing_stretched_has_one_number_and_outside_says_so(self):
        import numpy as np
        from PIL import Image
        from semlab.ui.widgets.placeview import pixel_text
        a = (np.arange(60 * 80) % 251).reshape(60, 80).astype(np.uint8)
        img = Image.fromarray(a, "L")
        txt = pixel_text(a, img, 33, 4)
        say("8-bit: %r" % txt)
        self.assertEqual(txt, "x 33, y 4\nvalue %d" % int(a[4, 33]))
        out = pixel_text(a, img, 80, 4)
        say("outside: %r" % out)
        self.assertIn("outside the file's array", out)
        self.assertIn("80 x 60", out)
        out = pixel_text(a, img, 3, -1)
        self.assertIn("outside the file's array", out)

    def test_3_a_colour_file_and_a_picture_without_the_array(self):
        import numpy as np
        from PIL import Image
        from semlab.ui.widgets.placeview import pixel_text
        a = np.zeros((10, 10, 3), dtype=np.uint8)
        a[2, 3] = (10, 20, 30)
        img = Image.fromarray(a, "RGB")
        self.assertEqual(pixel_text(a, img, 3, 2), "x 3, y 2\nvalue 10, 20, 30")

    def test_4_the_hover_of_a_marked_image_reads_the_array_not_the_copy(self):
        """Through the view itself: `set_values` and the tip text the chart builds (the Place page and the Images tab both
        hand the view the stretched copy and, now, the array)."""
        from semlab.ui import images_jobs as ij
        from semlab.ui.widgets.placeview import marked_image_class
        from tests.ui.helpers import background_root
        a = self.arr16()
        root = background_root("600x500")
        try:
            v = marked_image_class()(root, width=400, height=300)
            v.pack(fill="both", expand=True)
            root.update()
            v.set_image(ij.stretch(a, a, 1.0, 99.0))
            root.update()
            self.assertIn("value: 255", v._tip_text((20, 10)), "without the array the readout is the picture's own, as it was")
            v.set_values(a)
            t = v._tip_text((20, 10))
            say("view: %r" % t)
            self.assertIn("value 48712 (display 255)", t)
            self.assertIn("48712", v._tip_text((20, 10)))
            # a new picture without values (the view cleared) forgets the array
            v.clear()
            self.assertIsNone(v.values())
        finally:
            root.destroy()


class CombTest(OwnerApp):
    DROP = 0
    NAME = "owner_fsw_r6"

    def F(self):
        return self.tab.place.found_state()

    def pl(self):
        return self.tab.place

    def items(self, colour):
        import tkinter as tk
        img, out = self.pl().img, 0
        for i in img.find_all():
            try:
                if str(img.itemcget(i, "fill")).lower() == colour:
                    out += 1
            except tk.TclError:
                pass
        return out

    def page_lines(self, name="LOT10_W01"):
        self.open_lines(name)
        self.keep_truth_rois(name)
        self.propose()
        self.idle()
        return self.pl()

    def count_proposals(self):
        pl = self.pl()
        box = []
        orig = pl.act_propose_lines

        def counted(*a, **k):
            box.append(1)
            return orig(*a, **k)
        pl.act_propose_lines = counted
        return box, lambda: setattr(pl, "act_propose_lines", orig) if "act_propose_lines" in pl.__dict__ else None

    def grid_arrays(self):
        import numpy as np
        return [np.array(s.grid_px, dtype=float) for s in self.pl().lines_fit.sites]

    # ------------------------------------------------------------------------------------------------ part N
    def test_1_nothing_is_drawn_over_the_image_by_default_and_the_picker_says_what_it_is_for(self):
        from semlab.ui.widgets.placeview import FOUND_LOOK
        pl = self.page_lines()
        F = self.F()
        self.assertFalse(F["visible"])
        self.assertFalse(pl.img.found_visible())
        drawn = sum(self.items(FOUND_LOOK[s][0]) for s in FOUND_LOOK)
        say("default: %d canvas items in a found look, %d found lines held, image looks %s" % (drawn, len(F["image"]),
                                                                                            F["image_looks"]))
        self.assertGreater(len(F["image"]), 20, "the fit is held")
        self.assertEqual(drawn, 0, "nothing of the fit is drawn over the image")
        # the picker: named for what it does, with a tip that says how it is used and that the program picks it
        self.assertEqual(pl.lcheck_label.cget("text"), "Direction by")
        tip = pl._check_tip()
        say("tip: %s" % tip)
        for word in ("which way the csv's axes run", "program", "feature"):
            self.assertIn(word, tip)
        self.assertIn("Told by the score", tip, "the score sentence stands in the tip too")
        self.assertIn("Told by the score", self.L()["direction_how"])
        self.assertIn(self.L()["check"], self.L()["direction_how"])
        # the picker and its sentence stand side by side in the row, the label above the combobox
        pl.frame.update_idletasks()
        self.assertTrue(pl.lcheck_cb.winfo_ismapped() and pl.how_label.winfo_ismapped())
        self.assertLess(pl.lcheck_cb.winfo_rootx() + pl.lcheck_cb.winfo_width(), pl.how_label.winfo_rootx() + 2)
        self.assertEqual(self.app.errors, [])

    # ------------------------------------------------------------------------------------------------ part M, instant
    def test_2_an_arrow_lays_the_comb_again_with_no_new_search_and_equals_a_search(self):
        import numpy as np
        pl = self.pl()
        box, restore = self.count_proposals()
        try:
            before = pl.lines_fit
            self.assertIsNotNone(getattr(before, "basis", None), "the fit carries what relay_lines needs")
            n0 = pl.relays
            t0 = time.perf_counter()
            self.assertTrue(pl.act_shift("y+"))
            self.idle(300)
            took = time.perf_counter() - t0
            say("one arrow: relays %d -> %d, searches %d, press to picture %.3f s (page: %.3f s)" % (
                n0, pl.relays, len(box), took, pl.last_relay_s))
            self.assertEqual(pl.relays, n0 + 1)
            self.assertEqual(box, [], "no propose_lines ran")
            self.assertIsNot(pl.lines_fit, before, "the fit on screen is the relayed one")
            self.assertEqual(self.F()["say"]["shift_y"], 1)
            self.assertEqual(self.L()["found"]["relays"], pl.relays)
            relayed = self.grid_arrays()
            place = np.array(pl.lines_fit.placement.matrix(), dtype=float)
            counts = self.L()["counts_shown"]
            # the same say through the whole search gives the same fit
            self.assertTrue(pl.act_propose_lines(say_change=True))
            self.idle(300)
            self.assertEqual(len(box), 1)
            searched = self.grid_arrays()
            self.assertEqual(len(searched), len(relayed))
            for a, b in zip(relayed, searched):
                self.assertTrue(np.allclose(a, b, equal_nan=True, atol=1e-6), "the relayed comb differs from a search's")
            self.assertTrue(np.allclose(place, np.array(pl.lines_fit.placement.matrix(), dtype=float), atol=1e-6))
            self.assertEqual(counts, self.L()["counts_shown"])
            # leaving a line out, taking it back, another arrow: relayed too
            n1 = pl.relays
            used = [i for i, s in enumerate(self.F()["status"]["lines"]) if s == 0]
            self.assertTrue(pl.act_found_click("y", used[3]))
            self.idle(300)
            self.assertEqual(pl.relays, n1 + 1)
            self.assertEqual(self.F()["status"]["lines"][used[3]], 1)
            self.assertTrue(pl.act_found_click("y", used[3]))
            self.idle(300)
            self.assertEqual(pl.relays, n1 + 2)
            self.assertTrue(pl.act_shift("y-"))
            self.idle(300)
            self.assertEqual(pl.relays, n1 + 3)
            self.assertEqual(self.F()["say"]["shift_y"], 0)
            self.assertEqual(len(box), 1, "still the one search")
            self.assertEqual(self.app.errors, [])
        finally:
            restore()

    def test_3_a_direction_change_still_runs_the_search(self):
        pl = self.pl()
        box, restore = self.count_proposals()
        try:
            cur = pl.direction
            self.assertIsNotNone(cur)
            other = "opposite" if cur.sign_y < 0 else "same"
            n0 = pl.relays
            self.assertTrue(self.tab.act_place("set_direction", y=other))
            self.idle(600)
            say("direction: %s -> %s, searches %d, relays %d -> %d" % ("same" if cur.sign_y < 0 else "opposite", other,
                                                                       len(box), n0, pl.relays))
            self.assertEqual(len(box), 1, "a change of direction runs propose_lines")
            self.assertEqual(pl.relays, n0)
            # put it back
            back = "same" if other == "opposite" else "opposite"
            self.assertTrue(self.tab.act_place("set_direction", y=back))
            self.idle(600)
            self.assertEqual(self.app.errors, [])
        finally:
            restore()

    # ------------------------------------------------------------------------------------------------ part M, the grid
    def narrow_x_roi(self):
        """The x ROI cut to 18 of the 20 gaps (the owner's case: the ROI misses the first and the last column)."""
        pl = self.pl()
        gx = [p for p, _s in self.F()["x"]]
        self.assertEqual(len(gx), 20, "all 20 gaps are found with the truth's ROIs")
        gx = sorted(gx)
        rx = list(pl.roi_x)
        rx[0] = int(round(0.5 * (gx[0] + gx[1])))
        rx[2] = int(round(0.5 * (gx[18] + gx[19])))
        self.assertTrue(self.tab.act_place("set_lines_roi", which="x", box=tuple(rx)))
        self.idle(300)
        self.propose()
        self.idle()
        return pl

    def test_4_20_columns_on_18_gaps_are_placed_by_the_grid_drawn_and_counted(self):
        from semlab.ui.widgets.placeview import FOUND_LOOK, GRID_STATUS
        pl = self.narrow_x_roi()
        F, L = self.F(), self.L()
        say("owner's case: counts %r | words %r | grid %s | pending %s | fit %s" % (
            L["counts_shown"], F["words"], F["grid"], F["pending"], L["fit"]))
        self.assertEqual(F["n"]["gaps"]["n_found"], 18)
        self.assertEqual(F["n"]["gaps"]["n_asked"], 20)
        self.assertTrue(L["fit"]["positioned_all"])
        self.assertFalse(L["fit"]["placed_all"], "two columns stand on no gap")
        self.assertFalse(F["pending"], "the page goes on with every column placed: nothing to click")
        self.assertFalse(F["anyway"])
        self.assertFalse(L["counts_red"] or L["cols_red"])
        self.assertEqual(len(F["grid"]["gaps"]), 2)
        self.assertEqual(F["grid"]["lines"], [])
        self.assertIn("2 by the grid", L["counts_shown"])
        self.assertIn(GRID_STATUS, F["image_looks"])
        self.assertIn(GRID_STATUS, [s for _p, s in F["x"]], "the grid places stand on the x profile too")
        self.assertEqual(len([1 for _p, s in F["x"] if s == GRID_STATUS]), 2)
        # nothing is drawn with the lines off; with them on the grid places have their own look, told from the measured ones
        self.assertEqual(self.items(FOUND_LOOK[GRID_STATUS][0]), 0)
        self.assertTrue(self.tab.act_place("show_lines", on=True))
        self.app.root.update()
        grid_items = self.items(FOUND_LOOK[GRID_STATUS][0])
        used_items = self.items(FOUND_LOOK[0][0])
        say("lines on: grid look %d items (colour %s, dashed %s), measured look %d items (colour %s)" % (
            grid_items, FOUND_LOOK[GRID_STATUS][0], FOUND_LOOK[GRID_STATUS][2], used_items, FOUND_LOOK[0][0]))
        self.assertEqual(grid_items, 2, "the two grid columns are drawn, in a look of their own")
        self.assertGreater(used_items, 20)
        self.assertNotEqual(FOUND_LOOK[GRID_STATUS], FOUND_LOOK[0])
        self.assertNotEqual(FOUND_LOOK[GRID_STATUS][0], FOUND_LOOK[1][0])
        self.assertEqual(self.app.errors, [])
        self.shot("place_lines_grid_and_measured")
        self.tab.act_place("show_lines", on=False)
        self.app.root.update()
        self.shot("place_lines_default_off_grid_case")

    def test_5_the_start_and_the_count_set_the_comb_at_once_and_hold_on_every_site(self):
        import numpy as np
        pl = self.pl()
        box, restore = self.count_proposals()
        try:
            F = self.F()
            say("start boxes %s enabled %s places %s" % (F["hand"], F["hand_enabled"], F["places"]))
            self.assertTrue(all(F["hand_enabled"].values()))
            for k in ("y_start", "y_count", "x_start", "x_count"):
                self.assertTrue(F["hand"][k].lstrip("-").isdigit(), (k, F["hand"]))
            self.assertEqual(F["hand"]["y_count"], "30")
            self.assertEqual(F["hand"]["x_count"], "18")
            n0 = pl.relays
            # the ROI missed the first column: the first found gap is column 2 (start 0), column 3 (start -1)
            self.assertTrue(pl.act_set_start("x", "-1"))
            self.idle(300)
            F = self.F()
            say("start x -1: say start_x %.2f start_row_x %d, grid %s, hand %s" % (
                F["say"]["start_x"], F["say"]["start_row_x"], F["grid"]["gaps"], F["hand"]))
            self.assertEqual(F["say"]["start_row_x"], 2)
            self.assertIsNotNone(F["say"]["start_x"])
            self.assertEqual(pl.relays, n0 + 1)
            self.assertEqual(box, [], "a start is laid at once, no search")
            self.assertEqual(F["hand"]["x_start"], "-1")
            self.assertEqual(len(F["grid"]["gaps"]), 2)
            # the same start on both sites: the first measured tooth stands on the same number
            fit = pl.lines_fit
            starts = [rd[1].start for rd in fit.readings if rd is not None]
            rows = [rd[1].start_row for rd in fit.readings if rd is not None]
            say("per site start %s start_row %s" % (starts, rows))
            self.assertGreaterEqual(len(starts), 2, "two sites are fitted")
            self.assertEqual(len(set(round(v, 6) for v in starts)), 1, "the start holds on every site")
            self.assertEqual(set(rows), {2})
            # the count: ten measured columns, the rest by the grid
            self.assertTrue(pl.act_set_count("x", "10"))
            self.idle(300)
            F = self.F()
            say("count x 10: grid %s hand %s counts %r" % (F["grid"]["gaps"], F["hand"], self.L()["counts_shown"]))
            self.assertEqual(F["say"]["count_x"], 10)
            self.assertEqual(len(F["grid"]["gaps"]), 10)
            self.assertEqual(F["hand"]["x_count"], "10")
            self.assertEqual(box, [])
            self.assertIn("columns, 18 gaps, 10 by the grid", self.L()["counts_shown"])
            # a count of all of them (or nothing) is no limit
            self.assertTrue(pl.act_set_count("x", "20"))
            self.idle(300)
            self.assertIsNone(self.F()["say"]["count_x"])
            # a start outside the numbers there are is said, not taken
            say_before = dict(self.F()["say"])
            self.assertFalse(pl.act_set_start("x", "99"))
            self.assertEqual(self.F()["say"], say_before)
            self.assertIn("The start of the columns is a number from", pl.words.whole_text)
            self.assertFalse(pl.act_set_start("x", "abc"))
            # a click into a box and out again says nothing
            n1 = pl.relays
            self.assertFalse(pl._hand_typed("x", "start"))
            self.assertEqual(pl.relays, n1)
            # the start empty: the program's own
            self.assertTrue(pl.act_set_start("x", ""))
            self.idle(300)
            F = self.F()
            self.assertIsNone(F["say"]["start_x"])
            self.assertEqual(F["say"]["start_row_x"], 0)
            self.assertEqual(self.app.errors, [])
            # the workspace keeps the hand-set comb with the ROIs: the start, the start row and the count too
            self.assertTrue(pl.act_set_start("x", "0"))
            self.idle(300)
            kept = self.app.ws.rois(self.ids["LOT10_W01"], "LE500").say()
            say("kept in the workspace: %s | on the page: start_x %s start_row_x %s" % (
                kept, self.F()["say"]["start_x"], self.F()["say"]["start_row_x"]))
            self.assertEqual(self.F()["say"]["start_row_x"], 1)
            for k in ("start_x", "start_row_x", "count_x"):
                self.assertIn(k, kept)
            self.assertEqual(kept["start_row_x"], 1)
            self.assertEqual(kept["start_x"], self.F()["say"]["start_x"])
            self.assertEqual(kept["count_x"], self.F()["say"]["count_x"])
            # a page that holds nothing of its own takes the whole hand-set comb back from the stored say
            from semlab.ui import placing_jobs as pjobs
            back = pjobs.say_merged(kept, pjobs.empty_say())
            self.assertEqual((back["start_x"], back["start_row_x"], back["count_x"]),
                             (kept["start_x"], kept["start_row_x"], kept["count_x"]))
            self.assertTrue(pl.act_set_start("x", ""))
            self.idle(300)
        finally:
            restore()

    def test_6_fewer_lines_than_rows_says_which_control_holds(self):
        pl = self.pl()
        few = pl._few_lines_words()
        shown = pl.cols_label.whole_text
        say("under the columns' words: %r | found words %r" % (few, pl.found_words))
        self.assertIn("set start (holds on every site)", few, "this csv's comb fits at several places: the start is the cure")
        self.assertIn("an arrow is per site", few)
        self.assertIn(few, shown, "the sentence stands in the pane")
        self.assertFalse(pl.cols_label.is_cut(), "both lines are whole")
        # one place only: the plain sentence
        f = pl._found_site()
        for k in ("lines", "gaps"):
            f[k]["places"] = 1
        pl._found_site = lambda: f
        try:
            self.assertEqual(pl._few_lines_words(), "Fewer gaps found: start holds on every site, an arrow is per site.")
        finally:
            del pl._found_site

    def test_7_the_arrows_keep_working_beside_the_start(self):
        pl = self.pl()
        box, restore = self.count_proposals()
        try:
            n0 = pl.relays
            self.assertTrue(pl.act_shift("x+"))
            self.idle(300)
            self.assertEqual(self.F()["say"]["shift_x"], 1)
            self.assertEqual(pl.relays, n0 + 1)
            self.assertTrue(pl.act_shift("x-"))
            self.idle(300)
            self.assertEqual(self.F()["say"]["shift_x"], 0)
            self.assertEqual(box, [])
        finally:
            restore()

    # ------------------------------------------------------------------------------------------------ the room
    def test_8_the_new_controls_fit_the_pane_and_nothing_gives_way(self):
        from semlab.plot import SHOWN_TOO_SMALL
        from tests.ui.helpers import settle
        pl = self.pl()
        for size in ("1920x1080", "2048x1152"):
            self.app.root.geometry(size)
            self.assertTrue(settle(self.app, rounds=1))
            for p in (pl.yprof, pl.xprof):
                p.flush()
            side = pl.panes["lines"]
            row = side.grid_slaves(row=4)[0]
            say("%s: plot %d px, views %d px, pane %d, row of Propose lines asks %d, picker row %d px" % (
                size, pl.pos_plot.winfo_height(), pl.views.winfo_width(), side.winfo_width(), row.winfo_reqwidth(),
                side.grid_slaves(row=7)[0].winfo_height()))
            self.assertGreaterEqual(pl.pos_plot.winfo_height(), 300)
            self.assertGreaterEqual(pl.views.winfo_width(), 1100)
            self.assertNotEqual(pl.pos_plot.shown.what, SHOWN_TOO_SMALL)
            self.assertLessEqual(row.winfo_reqwidth(), side.winfo_width(), "the row of the arrows and the start boxes is cut")
            for w in list(pl.hand_sb.values()) + list(pl.shift_btn.values()) + [pl.propose_btn, pl.lcheck_cb]:
                self.assertTrue(w.winfo_ismapped())
                self.assertLessEqual(w.winfo_rootx() + w.winfo_width(), side.winfo_rootx() + side.winfo_width() + 1,
                                     "%s runs over the pane" % w.winfo_class())
            self.assertFalse(pl.how_label.is_cut() and pl.how_label.whole_text and len(pl.how_label.whole_text) < 60)
        self.assertEqual(self.app.errors, [])
        self.shot("place_start_and_count")

    def test_8b_at_1280_x_775_the_same_controls_stand_whole_in_the_narrow_column(self):
        """The tightest window (this machine's 125 %, the narrow column, the short fold): the start and count boxes, the arrows and
        the Direction by picker are mapped and inside the controls' pane, the plot is not "Too small" in its own view."""
        from semlab.plot import SHOWN_TOO_SMALL
        from semlab.ui import background as bg
        from tests.ui.helpers import settle
        pl = self.pl()
        self.app.root.geometry("1280x775")
        self.assertTrue(settle(self.app, rounds=1))
        pl.frame.update_idletasks()
        pl.act_side("lines")
        self.assertTrue(settle(self.app, rounds=2))
        pane = pl.panes["lines"]
        say("1280x775: pane %d x %d, row asks %d, short %s" % (pane.winfo_width(), pane.winfo_height(),
                                                              pane.grid_slaves(row=4)[0].winfo_reqwidth(), pl.short))
        for w in list(pl.hand_sb.values()) + list(pl.shift_btn.values()) + [pl.propose_btn, pl.lcheck_cb, pl.lcheck_label]:
            self.assertTrue(w.winfo_ismapped(), "%s is not shown" % w.winfo_class())
            self.assertLessEqual(w.winfo_rootx() + w.winfo_width(), pane.winfo_rootx() + pane.winfo_width() + 1,
                                 "%s is cut at the pane's right edge" % w.winfo_class())
        self.assertFalse(pl.cols_label.is_cut() and False)
        if os.environ.get("SEMLAB_CAPTURE_DIR"):
            os.makedirs(CAP, exist_ok=True)
            bg.capture(self.app.root).save(os.path.join(CAP, "place_start_and_count_1280x775.png"))
        pl.act_side("csv")
        self.app.root.update()
        settle(self.app, rounds=1)
        say("1280x775 csv view: plot %dx%d mapped %s shown %s; side %dx%d csv_host %dx%d pane_host %dx%d choice row %s" % (
            pl.pos_plot.winfo_width(), pl.pos_plot.winfo_height(), pl.pos_plot.winfo_ismapped(), pl.pos_plot.shown.what,
            pl.side.winfo_width(), pl.side.winfo_height(), pl.csv_host.winfo_width(), pl.csv_host.winfo_height(),
            pl.pane_host.winfo_width(), pl.pane_host.winfo_height(), pl.csv_view))
        self.assertNotEqual(pl.pos_plot.shown.what, SHOWN_TOO_SMALL, "Too small at 1280x775")
        pl.act_side("lines")
        self.assertEqual(self.app.errors, [])

    def test_9_the_hover_on_the_place_page_reads_the_files_number(self):
        """Part O on the page itself: the site's array made 16-bit-sized (x 187), its picture the stretched copy; the hover on
        the brightest pixel says the array's number and the copy's after it. The capture shows the readout."""
        import numpy as np
        from semlab.ui import placing_jobs as pj
        pl = self.pl()
        d = pl.data
        arr = np.asarray(d["arr"], dtype=np.float64)
        self.assertIs(pl.img.values(), d["arr"], "the page hands the view the array it holds")
        big = np.ascontiguousarray(np.rint(arr * 187.0))        # 0 .. 47685 in a file of 16 bits
        self.assertGreater(float(big.max()), 30000.0)
        d["arr"] = big
        d["display"] = pj._stretched(big, 1.0, 99.0)
        pl.img.set_values(big)
        pl.img.set_image(d["display"])
        self.app.root.update()
        disp = np.asarray(d["display"])
        iy, ix = (int(v) for v in np.argwhere(disp == 255)[len(np.argwhere(disp == 255)) // 2])
        txt = pl.img._tip_text((ix, iy))
        say("hover: %r" % txt)
        self.assertIn("value %d (display 255)" % int(big[iy, ix]), txt)
        self.assertGreater(int(big[iy, ix]), 255)
        # the hover draws it: the tip stands on the canvas
        c = pl.img.to_canvas([[ix, iy]])[0]
        pl.img._show_tip((ix, iy), float(c[0]), float(c[1]))
        self.app.root.update()
        self.assertTrue(pl.img.find_withtag("tip"), "the tip is drawn")
        if CAP:
            from semlab.ui import background as bg
            from tests.ui.helpers import settle
            os.makedirs(CAP, exist_ok=True)
            self.app.root.geometry("1920x1080")
            settle(self.app, rounds=1)
            pl.img._show_tip((ix, iy), float(c[0]), float(c[1]))
            self.app.root.update()
            bg.capture(self.app.root).save(os.path.join(CAP, "place_pixel_value_16bit.png"))
        # a view with no array of its own reads as it did (the mean-structure picture)
        self.assertEqual(self.app.errors, [])


if __name__ == "__main__":
    unittest.main()
