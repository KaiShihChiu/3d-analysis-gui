"""The Image features tab (W11-ui-split, D-59) and SumEx (W11-ui-sumex, E-568 / E-569 / E-574 / E-575).

`ImgFeatFolders` (the project of tests/ui/test_images.py: one wafer of images, scanned with SumEx): the two tabs, the
one folder selection, the one channel name, the SumEx files the scan wrote and what the scan said.
`ImgFeatSteps` (the `fsw` fixture of tests/ui/test_placing_lines.py, own workspace): the step bar, one step's
controls at a time, the grid kind's rows behind "Adjust by hand", the image area at 1920x1080 and 2048x1152.

Every window is App(test_mode=True), cloaked (D-18). The tests are numbered: each leaves what the next one reads.
"""
import os
import sys
import unittest

from tests.ui.test_images import ImagesApp
from tests.ui.test_placing_lines import CA, CHECK, LinesApp


def say(text):
    sys.stderr.write("[imgfeat] %s\n" % text)


class ImgFeatFolders(ImagesApp):
    def test_1_two_tabs_one_selection(self):
        app = self.app
        from semlab.ui.tabs import tab_names
        names = tab_names()
        self.assertEqual(names.index("imgfeat"), names.index("images") + 1, names)
        feat, imgs = app.tab("imgfeat"), app.tab("images")
        app.select_tab("imgfeat")
        self.idle()
        self.assertEqual(feat.test_state()["step"], "place")
        # the selection picked on one tab stands on the other
        self.assertEqual(feat.test_state()["selected_folders"], imgs.test_state()["selected_folders"])
        self.assertEqual(len(feat.test_state()["selected_folders"]), 1)
        feat.test_action("select_folders", folders=[])
        self.idle()
        self.assertEqual(imgs.test_state()["selected_folders"], [])
        self.assertEqual(feat.test_state()["selected_folders"], [])
        every = [f[0] for f in imgs.test_state()["folders"]]
        self.assertEqual(len(every), 1)
        folder = imgs.test_state()["all_folders"][0] if "all_folders" in imgs.test_state() else None
        if folder is not None:
            imgs.test_action("select_folders", folders=[folder])
            self.idle()
            self.assertEqual(feat.test_state()["selected_folders"], imgs.test_state()["selected_folders"])
        else:
            from semlab.ui import images_jobs  # noqa: F401
            f = self.app.ws.image_folders()
            imgs.test_action("select_folders", folders=[str(f["folder"].iloc[0])])
            self.idle()
            self.assertEqual(len(feat.test_state()["selected_folders"]), 1)

    def test_2_step_bar_says_why_a_step_cannot_be_entered(self):
        feat = self.app.tab("imgfeat")
        steps = feat.test_state()["steps"]
        self.assertEqual([s[0] for s in steps["steps"]], ["place", "refine", "proof", "posfeat", "recipe"])
        by = dict((s[0], s) for s in steps["steps"])
        self.assertTrue(by["place"][2])
        for k in ("refine", "proof", "posfeat"):
            self.assertFalse(by[k][2], k)
            self.assertTrue(by[k][3], "a disabled step says why: %s" % k)
        self.assertIn("Store a placement", by["refine"][3])
        self.assertIn("Accept", by["posfeat"][3])
        # a click on a disabled step goes nowhere
        self.assertFalse(feat.act_step("refine"))
        self.assertEqual(feat.test_state()["step"], "place")

    def test_3_one_channel_name(self):
        from semlab.ui import images_jobs as ij
        from semlab.ui.tabs.posfeat_page import short_name
        self.assertEqual([ij.channel_label(c) for c in ("internal", "topo3", "sumExternal", "SumExternal")],
                         ["BSE", "SE 3", "SumEx", "SumEx"])
        self.assertEqual(ij.channel_labels(["internal", "topo1", "sumExternal"]), ["BSE", "SE 1", "SumEx"])
        self.assertEqual(short_name("IMG_sumExternal_roi_mean"), "SumEx_roi_mean")
        self.assertEqual(short_name("IMG_topo2_roi_std"), "SE 2_roi_std")
        self.assertEqual(short_name("IMG_internal_roi_mean"), "BSE_roi_mean")
        self.assertEqual(short_name("GLR_FSW_L0"), "GLR_FSW_L0")
        self.assertIn("mean of the four Topography", ij.channel_tip("sumExternal"))
        tip = ij.channel_tip("sumExternal", os.path.join("x", "SumEx_Site_4.tiff"))
        self.assertIn("SumEx_Site_4.tiff", tip)
        self.assertEqual(ij.channel_order("sumExternal")[0], 3)

    def test_4_the_scan_made_the_sumex_files_and_said_so(self):
        reg = self.app.tab("registry")
        d = os.path.join(self.app.ws.cache_dir, "derived", "sumex")
        files = []
        for root, _dirs, names in os.walk(d):
            files.extend(n for n in names if n.startswith("SumEx_Site_") and n.endswith(".tiff"))
        self.assertEqual(len(files), 25, files)
        # the viewer's channel buttons: SumEx has the file's path (not the derived key)
        from semlab.ui import placing_jobs as pj

        class Ctx(object):
            def check(self):
                pass

            def progress(self, *a):
                pass
        f = self.app.ws.image_folders()
        pairs = pj.site_channels_job(Ctx(), self.app.ws, str(f["folder"].iloc[0]), 3)
        self.assertEqual(dict(pairs)["sumExternal"].rsplit(os.sep, 1)[-1], "SumEx_Site_3.tiff")
        self.assertEqual(pairs[-1][0], "sumExternal")

    def test_5_scan_warnings_are_shown(self):
        from semlab.ui.tabs import registry

        class S(object):
            n_files, n_new, n_changed = 10, 2, 0
            errors = []
            warnings = ["SumEx not written for 1 site(s) lacking a Topography image."]
            sum_external = {"computed": 3, "cached": 0, "lacking": {"x|1": "n"}, "warnings": []}
        reg = self.app.tab("registry")
        reg.scans = 1
        reg._scanned([S()])
        text = reg.test_state()["message"]
        self.assertIn("SumEx made for 3 sites", text)
        self.assertIn("not written for 1 site", text)
        self.assertEqual(reg.scan_warnings, S.warnings)
        self.assertTrue(registry)


class ImgFeatSteps(LinesApp):
    """The lines kind of the `fsw` fixture; the tab is `imgfeat`."""

    def P(self):
        return self.st()["place"]

    def test_1_lines_kind_hides_the_grid_rows_until_adjust_by_hand(self):
        self.open_lines("LOT10_W01")
        ps = self.P()
        self.assertFalse(ps["grid_rows"], "Draw ROI, Whole, Flip, Turn 0 ok are behind Adjust by hand in Lines")
        self.assertFalse(ps["hand_row"])
        self.tab.act_place("adjust", on=True)
        self.idle()
        ps = self.P()
        self.assertTrue(ps["grid_rows"])
        self.assertTrue(ps["hand_row"])
        self.tab.act_place("adjust", on=False)
        self.idle()
        self.assertFalse(self.P()["grid_rows"])

    def test_2_one_steps_controls_at_a_time_and_the_summaries(self):
        tab = self.tab
        self.assertEqual(self.st()["step"], "place")
        self.assertFalse(dict((s[0], s[2]) for s in self.st()["steps"]["steps"])["refine"])
        self.keep_truth_rois("LOT10_W01")
        self.propose()
        tab.act_place("use")
        self.idle()
        by = dict((s[0], s[2]) for s in self.st()["steps"]["steps"])
        self.assertTrue(by["refine"] and by["proof"], by)
        self.assertFalse(by["posfeat"])
        self.assertEqual(tab.place.summaries()["refine"], "")
        self.assertTrue(tab.place.summaries()["place"].startswith("Place:"), tab.place.summaries())
        # to Refine: the Place step is one clickable line above
        self.assertTrue(tab.act_step("refine"))
        self.idle()
        st = self.st()
        self.assertEqual((st["step"], st["place"]["step"]), ("refine", "refine"))
        self.assertTrue(st["place"]["summaries"]["place"].startswith("Place:"))
        self.assertEqual(st["place"]["side_page"], "refine")
        # a click on the line goes back; its line is gone, its controls are back
        tab.place.act_goto("place")
        self.idle()
        self.assertEqual(self.st()["step"], "place")
        # the Position features step stays shut until a proof is accepted
        self.assertFalse(tab.act_step("posfeat"))
        self.assertEqual(self.st()["step"], "place")

    def test_3_stored_and_proof_words_are_two_lines(self):
        ps = self.P()
        self.assertTrue(ps["stored_words"])
        self.assertNotEqual(ps["stored_words"], ps["proof_line"])
        self.assertNotIn("On screen (not stored)", ps["stored_words"])

    def test_4_the_image_area_at_1920_and_2048(self):
        from tests.ui.helpers import settle

        def box(w):
            return (w.winfo_width(), w.winfo_height())
        self.app.select_tab("imgfeat")
        for size, want in (("1920x1080", (1100, 560)), ("2048x1152", (1100, 560))):
            self.app.root.geometry(size)
            settle(self.app, rounds=1)
            p = self.tab.place
            p.frame.update_idletasks()
            w, h = box(p.views)
            say("%s: image and profiles %d x %d px (image %s)" % (size, w, h, box(p.img)))
            self.assertGreaterEqual(w, want[0], size)
            self.assertGreaterEqual(h, want[1], size)
        self.assertEqual(self.app.errors, [])

    def test_5_a_step_change_moves_nothing(self):
        """D-55: the boxes of the step bar and of the Place frame stay when the step changes."""
        from tests.ui.helpers import settle
        tab = self.tab
        self.app.root.geometry("1920x1080")
        settle(self.app, rounds=1)

        def boxes():
            return [(w.winfo_rootx(), w.winfo_rooty(), w.winfo_width(), w.winfo_height())
                    for w in (tab.steps, tab.place.frame)]
        tab.act_step("place")
        self.idle()
        at_place = boxes()
        tab.act_step("refine")
        self.idle()
        at_refine = boxes()
        tab.act_step("proof")
        self.idle()
        at_proof = boxes()
        tab.act_step("place")
        self.idle()
        self.assertEqual(at_place, at_refine)
        self.assertEqual(at_place, at_proof)
        self.assertEqual(at_place, boxes())

    def test_6_the_image_and_the_side_column_have_one_geometry_for_every_step_and_kind(self):
        """W11-ui-recipe A1: the image canvas's and the side column's x, y, width and height are equal across Place,
        Refine and Proof, for both kinds of structure, at 1920x1080 and 2048x1152 (the side column was 18 px wider on
        Refine, and the image moved)."""
        from tests.ui.helpers import settle
        tab = self.tab
        place = tab.place
        seen = {}
        for size in ("1920x1080", "2048x1152"):
            self.app.root.geometry(size)
            settle(self.app, rounds=1)
            for kind in ("lines", "grid"):
                place.act_set_structure(kind, user=True)
                self.idle()
                for step in ("place", "refine", "proof"):
                    self.assertTrue(tab.act_step(step), (kind, step))
                    self.idle()
                    place.frame.update_idletasks()
                    seen[(size, kind, step)] = [(w.winfo_rootx(), w.winfo_rooty(), w.winfo_width(), w.winfo_height())
                                                for w in (place.img, place.side)]
            for kind in ("lines", "grid"):
                base = seen[(size, kind, "place")]
                say("%s %s: image %s, side column %s" % (size, kind, base[0], base[1]))
                for step in ("refine", "proof"):
                    self.assertEqual(seen[(size, kind, step)], base, "%s %s %s moved against Place" % (size, kind, step))
            # the two kinds share the columns; the Lines kind hides the hand row by design (D-59 point 3), so its image
            # is taller: x and width are one, y and height are each kind's own and still equal across the steps
            one, two = seen[(size, "lines", "place")], seen[(size, "grid", "place")]
            for k in (0, 1):
                self.assertEqual((one[k][0], one[k][2]), (two[k][0], two[k][2]), "%s: the kinds' columns differ" % size)
        tab.act_step("place")
        self.assertEqual(self.app.errors, [])


if __name__ == "__main__":
    unittest.main()
