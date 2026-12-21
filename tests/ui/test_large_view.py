"""W15-ui-findings part E: the Place page's Large view (a window with the image and both projections large).

It draws what the page holds and follows the page; closing it changes nothing on the page; one window at a time; in
tests it is a background window (cloaked, never the foreground, D-18). On the `fsw` fixture. Own workspace.
"""
import unittest

import numpy as np

from tests.ui.test_placing_lines import LinesApp, say


class LargeViewTest(LinesApp):
    def L(self):
        return self.st()["place"]["large"]

    def test_1_it_opens_in_the_background_with_what_the_page_holds(self):
        from semlab.ui import background
        name = "LOT10_W01"
        self.open_lines(name)
        self.keep_truth_rois(name)
        pl = self.tab.place
        self.assertIsNone(self.st()["place"]["large"])
        self.assertTrue(self.tab.act_place("large_view"))
        self.idle()
        lv = pl.large
        self.assertIsNotNone(lv)
        self.assertTrue(background.is_background(lv.top), "the Large view is not a background window")
        self.assertFalse(background.foreground_is(lv.top), "the Large view took the foreground")
        self.app.root.update_idletasks()
        s = self.L()
        say("large view: window %s, image %s, y %s, x %s" % (s["window"], s["image"]["size"], s["yprof"]["thickness"],
                                                            s["xprof"]["thickness"]))
        self.assertTrue(s["alive"])
        self.assertTrue(s["image"]["has_image"])
        self.assertEqual(s["image"]["boxes"], len(pl.img.boxes()))
        self.assertEqual(s["image"]["boxes"], 2)
        self.assertEqual(s["image"]["layers"], [(L.get("name"), len(L["px"])) for L in pl.img.layers()])
        for k, prof in (("yprof", pl.yprof), ("xprof", pl.xprof)):
            self.assertEqual(s[k]["n"], prof.page_state()["n"], k)
            self.assertGreater(s[k]["n"], 0)
            self.assertEqual(s[k]["peaks"], prof.page_state()["peaks"], k)
            self.assertGreaterEqual(s[k]["thickness"], 240, "the %s projection is under 240 px thick" % k)
            self.assertGreater(s[k]["axis_ticks"], 1, "%s: no value axis" % k)
        self.assertTrue(np.array_equal(lv.yprof._vals, pl.yprof._vals))
        self.assertEqual(lv.yprof._start, pl.yprof._start)
        # the page's own views are what they were
        self.assertLess(pl.yprof.winfo_width(), 240)
        # one at a time
        self.assertTrue(self.tab.act_place("large_view"))
        self.assertIs(pl.large, lv)
        self.assertEqual(self.app.errors, [])

    def test_2_it_follows_the_page_and_closing_it_changes_nothing(self):
        name = "LOT10_W01"
        self.open_lines(name)
        pl = self.tab.place
        self.tab.act_place("large_view")
        self.idle()
        lv = pl.large
        site = [s for s in pl.book["sites"][pl.ca] if s != pl.site][0]
        pl.act_set_site(site)
        self.idle()
        self.idle()
        self.assertIn("site %d" % site, lv.top.title())
        self.assertIs(lv._shown_image, pl.data["display"])
        # a ROI: the page reads the y profile inside it, the window shows the same curve
        rx, ry = self.truth_rois(name)
        ry = (ry[0], ry[1] + 100, ry[2], ry[3] - 125)
        self.assertTrue(self.tab.act_place("set_lines_roi", which="y", box=ry))
        self.idle()
        self.idle()
        self.assertEqual(lv.yprof._start, 100)
        self.assertEqual(len(lv.yprof._vals), len(pl.yprof._vals))
        self.assertEqual(self.L()["image"]["boxes"], len(pl.img.boxes()))
        # contrast: the picture follows
        self.tab.act_place("set_contrast", lo=20.0, hi=80.0)
        self.idle()
        self.idle()
        self.assertIs(lv._shown_image, pl.data["display"])
        # closing it
        before = (np.array(pl.yprof._vals), np.array(pl.xprof._vals), pl.site, pl.roi_y, pl.contrast)
        self.assertTrue(self.tab.act_place("close_large_view"))
        self.idle()
        self.assertIsNone(pl.large)
        self.assertFalse(lv.alive())
        self.assertIsNone(self.st()["place"]["large"])
        self.assertTrue(np.array_equal(before[0], pl.yprof._vals))
        self.assertTrue(np.array_equal(before[1], pl.xprof._vals))
        self.assertEqual(before[2:], (pl.site, pl.roi_y, pl.contrast))
        # the page goes on, nothing watches the closed window
        pl.act_set_site(pl.book["sites"][pl.ca][0])
        self.idle()
        self.assertEqual(self.app.errors, [])
        self.tab.act_place("reset_contrast")
        self.idle()


if __name__ == "__main__":
    unittest.main()
