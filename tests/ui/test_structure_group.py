"""W15-ui-structure-group (the owner's point 3: ROW 0..30 where a feature has 30 rows) and W15-ui-free-counts (the lines
kind stops refusing when the ROI holds more lines or gaps than the csv).

The owner's csv is built on the `fsw` sample (`tests/ui/owner_fixture.py`): a site average at the site's centre, its column
filled on every row. Every window is App(test_mode=True), cloaked (D-18). Numbers are printed to stderr ("[group] ...").
`SEMLAB_CAPTURE_DIR` names a folder the captures at 1920x1080 are written to (no path of the user's home is on any of these
pages). The tests are numbered: they run in that order and each leaves what the next one reads.
"""
import os
import sys
import unittest

from tests.ui.owner_fixture import AVERAGE, owner_fsw
from tests.ui.test_placing_lines import CA, CHECK, LinesApp


def say(text):
    sys.stderr.write("[group] %s\n" % text)


class OwnerApp(LinesApp):
    DROP = 0                # rows of the csv left out at each end (the ROI then holds more lines than the csv has rows)
    NAME = "owner_fsw"

    @classmethod
    def setUpClass(cls):
        import atexit
        import shutil
        import tempfile
        base = tempfile.mkdtemp(prefix="semlab-owner-src-")
        atexit.register(shutil.rmtree, base, True)
        cls.SOURCE = owner_fsw(os.path.join(base, cls.NAME), cls.DROP)
        super().setUpClass()

    def shot(self, name):
        out = os.environ.get("SEMLAB_CAPTURE_DIR")
        if not out:
            return
        from semlab.ui import background as bg
        from tests.ui.helpers import settle
        os.makedirs(out, exist_ok=True)
        self.app.root.geometry("1920x1080")
        self.assertTrue(settle(self.app, rounds=1))
        bg.capture(self.app.root).save(os.path.join(out, "%s.png" % name))

    def P(self):
        return self.st()["place"]

    def positions(self):
        return self.P()["positions"]

    def label_of(self, feature):
        return next(k for k in self.tab.place.choice_labels if k.split()[0] == feature)


class GroupTest(OwnerApp):
    NAME = "owner_fsw"

    def test_1_the_title_says_30_rows_x_20_cols_and_the_average_is_no_row(self):
        name = "LOT10_W01"
        self.open_lines(name)
        pos = self.positions()
        say("positions %s title %r" % (pos, pos["plot_title"]))
        self.assertFalse(pos["kept"], "viewing must not keep the choice")
        self.assertIn("30 rows x 20 cols", pos["plot_title"])
        self.assertIn("GLR_FSW_L0  30 x 20", pos["labels"])
        self.assertIn(AVERAGE, " ".join(pos["labels"]))
        self.assertNotEqual(pos["feature"], AVERAGE)
        self.assertTrue(pos["check_box"])
        self.assertEqual(pos["enabled"], [True, True])
        # the grid read: its rows 1..30 (never a 31st), by the feature the program chose
        ws = self.app.ws
        did = self.ids[name]
        kw = dict(by_feature=pos["feature"], leave_out_lone=True)
        df = ws.site_positions(did, 1, CA, **kw)
        self.assertEqual((int(df["ROW"].max()) + 1, int(df["COL"].max()) + 1), (30, 20))   # rows 0..29: never a Row 30
        self.assertEqual(self.app.errors, [])
        self.shot("picker_owner_csv")

    def test_2_the_average_s_own_column_is_still_30_x_20_with_the_check_box_on(self):
        name = "LOT10_W01"
        pg = self.tab.place
        self.assertTrue(self.tab.act_place("set_positions_feature", value=self.label_of(AVERAGE)))
        self.idle()
        pos = self.positions()
        say("average chosen: %s" % pos)
        self.assertEqual(pos["feature"], AVERAGE)
        self.assertTrue(pos["kept"], "a choice made on the page is kept")
        self.assertIn("30 rows x 20 cols", pos["plot_title"])
        self.assertTrue(pos["lone_note"], "the sentence of what was left out")
        self.assertTrue(pos["note"])
        self.assertIn("1 point left out", pos["tip"])       # W15 round 4: the sentence is the check box's tip
        self.assertEqual(pg.pos_plot.faint_count(), 1)
        self.shot("picker_average_lone_on")
        # the check box off: the average's centre row and column are in
        self.assertTrue(self.tab.act_place("set_lone", on=False))
        self.idle()
        pos = self.positions()
        self.assertIn("31 rows x 21 cols", pos["plot_title"])
        self.assertEqual(pg.pos_plot.faint_count(), 0)
        self.assertEqual(self.app.errors, [])
        ch = self.app.ws.placing_choice(self.ids[name], CA)
        self.assertEqual((ch.by_feature, ch.leave_out_lone, ch.kept), (AVERAGE, False, True))
        # back to the program's choice
        self.assertTrue(self.tab.act_place("set_lone", on=True))
        self.idle()
        self.assertTrue(self.tab.act_place("set_positions_feature", value=self.label_of(CHECK)))
        self.idle()
        pos = self.positions()
        self.assertEqual(pos["feature"], CHECK)
        self.assertIn("30 rows x 20 cols", pos["plot_title"])

    def test_3_a_stored_placement_is_said_to_be_of_another_choice(self):
        name = "LOT10_W01"
        did = self.ids[name]
        self.keep_truth_rois(name)
        self.refine_stored(name)
        pos = self.positions()
        self.assertTrue(pos["kept"])
        self.assertEqual(pos["stale"], "", pos)
        ws = self.app.ws
        kw = dict(by_feature=CHECK, leave_out_lone=True)
        rp = ws.refined_points(did, CA, **kw)
        self.assertIsNotNone(rp)
        n_pos = len(ws.site_positions(did, 1, CA, **kw))
        self.assertEqual(n_pos, 600)
        # another feature: the rows differ, the stored lines were made under the first choice
        self.assertTrue(self.tab.act_place("set_positions_feature", value=self.label_of("GLR_BSW_L0")))
        self.idle()
        pos = self.positions()
        say("after another feature: stale %r note %r" % (pos["stale"], pos["note"]))
        self.assertIn("fit again", pos["stale"])
        self.assertIn("fit again", pos["note"])
        self.assertIn("fit again", self.tab.place.words.whole_text, "said under the views, not under the plot")
        self.assertEqual(self.app.errors, [])
        self.assertTrue(self.tab.act_place("set_positions_feature", value=self.label_of(CHECK)))
        self.idle()


class FreeCountsTest(OwnerApp):
    DROP = 1                # 28 rows in the csv; the truth ROI holds 30 lines: two more than the rows
    NAME = "owner_fsw_drop1"

    def F(self):
        return self.tab.place.found_state()

    def used(self, F):
        return [i for i, s in enumerate(F["status"]["lines"]) if s == 0]

    def test_1_more_lines_than_rows_is_not_refused(self):
        name = "LOT10_W01"
        self.open_lines(name)
        self.keep_truth_rois(name)
        L = self.propose()
        F = self.F()
        say("free counts: counts %r | %r | %r" % (L["counts_shown"], F["words"], F["n"]["lines"]))
        self.assertTrue(L["fit"]["placed_all"], L["fit"])
        self.assertFalse(F["pending"])
        st = F["status"]["lines"]
        self.assertIn(0, st)
        self.assertIn(2, st)
        self.assertNotIn(1, st)
        self.assertEqual(len(self.tab.place.found_items["image"]), len(st) + len(F["status"]["gaps"]))
        self.assertEqual(len(F["y"]), len(st))
        self.assertTrue(F["words"])
        self.assertEqual(self.app.errors, [])
        self.shot("lines_two_more_than_rows")

    def test_2_a_click_leaves_a_line_out_and_a_second_takes_it_back(self):
        name = "LOT10_W01"
        did = self.ids[name]
        F = self.F()
        k = self.used(F)[3]
        q = F["q"]["lines"][k]
        self.assertTrue(self.tab.place.act_found_click("y", k))
        self.idle(300)
        F = self.F()
        say("left out line %d (q %.2f): say %s status %s" % (k, q, F["say"], F["status"]["lines"]))
        self.assertEqual(len(F["say"]["leave_out_y"]), 1)
        self.assertAlmostEqual(F["say"]["leave_out_y"][0], q, delta=0.6)
        self.assertEqual(F["status"]["lines"][k], 1)
        kept = self.app.ws.rois(did, CA).say()
        self.assertEqual(len(kept["leave_out_y"]), 1)
        self.assertEqual(self.app.errors, [])
        self.shot("lines_one_left_out")
        # the same click takes it back
        self.assertTrue(self.tab.place.act_found_click("y", k))
        self.idle(300)
        F = self.F()
        self.assertEqual(list(F["say"]["leave_out_y"]), [])
        self.assertEqual(F["status"]["lines"][k], 0)
        self.assertEqual(self.app.errors, [])

    def test_3_the_shift_buttons_move_the_comb_and_are_kept(self):
        name = "LOT10_W01"
        did = self.ids[name]
        self.assertTrue(self.tab.place.act_shift("y+"))
        self.idle(300)
        F = self.F()
        self.assertEqual(F["say"]["shift_y"], 1)
        self.assertEqual(self.app.ws.rois(did, CA).say()["shift_y"], 1)
        self.assertTrue(self.tab.place.act_shift("x-"))
        self.idle(300)
        F = self.F()
        self.assertEqual(F["say"]["shift_x"], -1)
        self.assertEqual(F["say"]["shift_y"], 1)
        self.assertEqual(self.app.errors, [])
        self.shot("lines_after_shift")
        # the polarity changes what is found: the say goes
        self.assertTrue(self.tab.act_place("set_lines_polarity", axis="y", value="dark"))
        self.idle(300)
        F = self.F()
        self.assertEqual(F["say"]["shift_y"], 0)
        self.assertEqual(F["say"]["shift_x"], 0)
        kept = self.app.ws.rois(did, CA).say()
        self.assertFalse(any(kept[k] for k in ("leave_out_y", "leave_out_x")) or kept["shift_y"] or kept["shift_x"], kept)
        self.assertTrue(self.tab.act_place("set_lines_polarity", axis="y", value="bright"))
        self.idle(300)
        self.assertEqual(self.app.errors, [])

    def test_4_fewer_found_than_asked_waits_for_use_anyway(self):
        name = "LOT10_W02"
        self.open_lines(name)
        rx, ry = self.truth_rois(name)
        self.assertTrue(self.tab.act_place("set_lines_roi", which="x", box=rx))
        self.idle()
        half = (ry[0], ry[1], ry[2], ry[1] + (ry[3] - ry[1]) // 2)
        self.assertTrue(self.tab.act_place("set_lines_roi", which="y", box=half))
        self.idle()
        self.propose()
        F = self.F()
        say("fewer found: %r" % F["words"])
        self.assertTrue(F["pending"])
        self.assertTrue(F["anyway"])
        self.assertTrue(F["words"])
        self.assertIsNone(self.app.ws.placement(self.ids[name], CA))
        self.assertTrue(self.tab.place.act_use_anyway())
        self.idle()
        self.assertFalse(self.F()["pending"])
        self.assertEqual(self.app.errors, [])


class DrawTest(unittest.TestCase):
    """The found marks and the faint points on their own (no window of the application)."""

    def test_1_found_items_and_faint_points_are_kept_by_the_widgets(self):
        import tkinter as tk
        from semlab.ui.widgets.placeview import FOUND_LOOK
        self.assertEqual(sorted(FOUND_LOOK), [0, 1, 2, 3])
        looks = set(FOUND_LOOK.values())
        self.assertEqual(len(looks), 4, "four different looks: used, left out, not used, placed by the grid")


if __name__ == "__main__":
    unittest.main()
