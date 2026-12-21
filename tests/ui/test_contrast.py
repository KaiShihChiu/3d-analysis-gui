"""W15-ui-findings part C: the contrast range slider of the Place page and of the Position features page.

The picture only: the profiles, the fits and the features read the array. The stretch runs in a thread job, after a
pause; the choice stays while the site changes; a 16-bit image is stretched by its own percentiles. On the `fsw`
fixture. Own workspace. Every window is App(test_mode=True), cloaked (D-18).
"""
import unittest

import numpy as np

from tests.ui.test_placing_lines import CA, LinesApp, say


def grey(img):
    return np.asarray(img.convert("L"), dtype=np.uint8)


class StretchJobTest(unittest.TestCase):
    """The job itself, on arrays of both depths (no window)."""

    def test_1_a_16_bit_array_is_stretched_by_its_own_percentiles(self):
        from semlab.ui import placing_jobs as pj
        rng = np.random.RandomState(3)
        a = (rng.randint(2000, 52000, size=(300, 400))).astype(np.uint16)
        a[:10, :10] = 65535                        # a bright speck: the 99th percentile ignores it
        default = grey(pj._stretched(a))
        wide = grey(pj._stretched(a, 0.0, 100.0))
        narrow = grey(pj._stretched(a, 40.0, 60.0))
        lo, hi = np.percentile(a.astype(np.float32), [40.0, 60.0])
        want = np.clip((a.astype(np.float32) - lo) * (255.0 / (hi - lo)) + 0.5, 0, 255).astype(np.uint8)
        self.assertTrue(np.array_equal(narrow, want))
        self.assertEqual(default.dtype, np.uint8)
        self.assertGreater(int((narrow == 0).sum() + (narrow == 255).sum()), int((default == 0).sum() +
                                                                                (default == 255).sum()))
        self.assertGreater(int(wide.min()), -1)
        self.assertFalse(np.array_equal(default, wide))
        r = pj.restretch_job(None, a, 40.0, 60.0, "k")
        self.assertEqual((r["lo"], r["hi"], r["key"]), (40.0, 60.0, "k"))
        self.assertTrue(np.array_equal(grey(r["image"]), want))


class PlaceContrastTest(LinesApp):
    def picture(self):
        return grey(self.tab.place.data["display"])

    def test_1_the_slider_changes_the_picture_off_the_window_thread_and_nothing_else(self):
        name = "LOT10_W01"
        self.open_lines(name)
        self.keep_truth_rois(name)
        pl = self.tab.place
        self.assertEqual(self.st()["place"]["contrast"]["range"], (1.0, 99.0))
        before = self.picture().copy()
        yv, xv = np.array(pl.yprof._vals), np.array(pl.xprof._vals)
        prof_y = np.array(pl.data["profiles"].y)
        seen = []
        orig = pl._submit

        def spy(fn, *a, **kw):
            seen.append((getattr(fn, "__name__", ""), kw.get("view")))
            return orig(fn, *a, **kw)
        pl._submit = spy
        try:
            # a drag: many moves, one stretch after the pause, and the call itself is quick
            import time
            t0 = time.perf_counter()
            for lo in (2.0, 5.0, 10.0, 20.0, 30.0):
                pl.contrast_slider.set(lo, 60.0)
                pl._contrast_moved(lo, 60.0)
            took = time.perf_counter() - t0
            self.assertLess(took, 0.2, "five slider moves took %.3f s on the window's thread" % took)
            self.assertEqual(seen, [], "the stretch started before the pause")
            self.idle()
        finally:
            del pl._submit
        say("contrast: five moves took %.1f ms; jobs started: %s" % (took * 1e3, seen))
        self.assertEqual(seen, [("restretch_job", "contrast")])
        st = self.st()["place"]["contrast"]
        self.assertEqual((st["range"], st["picture"], st["label"]), ((30.0, 60.0), (30.0, 60.0), "30 - 60 %"))
        after = self.picture()
        self.assertEqual(after.shape, before.shape)
        self.assertFalse(np.array_equal(before, after))
        from semlab.ui import placing_jobs as pj
        self.assertTrue(np.array_equal(after, grey(pj._stretched(pl.data["arr"], 30.0, 60.0))))
        # the picture only: the profiles and the array are what they were
        self.assertTrue(np.array_equal(yv, np.array(pl.yprof._vals)))
        self.assertTrue(np.array_equal(xv, np.array(pl.xprof._vals)))
        self.assertTrue(np.array_equal(prof_y, np.array(pl.data["profiles"].y)))
        self.assertEqual(self.app.errors, [])

    def test_2_the_choice_stays_while_the_site_changes_and_a_double_click_resets(self):
        name = "LOT10_W01"
        self.open_lines(name)
        pl = self.tab.place
        self.assertTrue(self.tab.act_place("set_contrast", lo=15.0, hi=70.0))
        self.idle()
        site = [s for s in pl.book["sites"][pl.ca] if s != pl.site][0]
        pl.act_set_site(site)
        self.idle()
        st = self.st()["place"]["contrast"]
        self.assertEqual((st["range"], st["picture"], st["slider"]), ((15.0, 70.0),) * 3)
        from semlab.ui import placing_jobs as pj
        self.assertTrue(np.array_equal(self.picture(), grey(pj._stretched(pl.data["arr"], 15.0, 70.0))))
        self.assertFalse(self.tab.act_place("set_contrast", lo=50.0, hi=20.0))     # not a range
        self.assertTrue(pl.contrast_slider.bind("<Double-Button-1>"), "no double-click reset on the slider")
        pl.act_reset_contrast()         # what the double click calls
        self.idle()
        st = self.st()["place"]["contrast"]
        self.assertEqual((st["range"], st["picture"], st["label"]), ((1.0, 99.0), (1.0, 99.0), "1 - 99 %"))
        # the choice is kept in the workspace's settings
        self.tab.act_place("set_contrast", lo=3.0, hi=97.0)
        self.idle()
        self.assertEqual(list(self.app.settings.get("images.place.contrast")), [3.0, 97.0])
        self.tab.act_place("reset_contrast")
        self.idle()

    def test_3_the_slider_stands_in_the_corner_and_moves_nothing(self):
        name = "LOT10_W01"
        self.open_lines(name)
        pl = self.tab.place
        self.app.root.update_idletasks()
        c, s, lab = pl.corner, pl.contrast_slider, pl.contrast_label
        say("corner %dx%d, slider %dx%d, label %dx%d (req %d)" % (
            c.winfo_width(), c.winfo_height(), s.winfo_width(), s.winfo_height(), lab.winfo_width(),
            lab.winfo_height(), lab.winfo_reqwidth()))
        self.assertLessEqual(s.winfo_width(), c.winfo_width())
        self.assertLessEqual(s.winfo_height() + lab.winfo_height(), c.winfo_height())
        self.assertLessEqual(lab.winfo_reqwidth(), c.winfo_width(), "the range's words are cut by the corner")
        # the corner is the cell the y profile's column and the x profile's row leave: its size is theirs
        self.assertLessEqual(abs(c.winfo_height() - pl.xprof.winfo_height()), 4)    # the x profile's 2 px gap above it

    def test_4_the_position_features_page_has_one_too(self):
        name = "LOT10_W01"
        self.open_lines(name)
        self.keep_truth_rois(name)
        self.refine_stored(name)
        self.tab.act_set_page("posfeat")
        self.idle(300)
        pf = self.tab.posfeat
        st = self.st()["posfeat"]
        self.assertIsNotNone(st["mean"], st["mean_error"])
        self.assertEqual(st["contrast"]["range"], (0.0, 100.0))
        before = grey(pf.mean["picture"]).copy()
        mean_img = np.array(pf.mean["mean"].image)
        self.assertTrue(self.tab.act_posfeat("set_contrast", lo=10.0, hi=90.0))
        self.idle()
        st = self.st()["posfeat"]["contrast"]
        self.assertEqual((st["range"], st["picture"], st["label"]), ((10.0, 90.0), (10.0, 90.0), "10 - 90 %"))
        after = grey(pf.mean["picture"])
        self.assertEqual(after.shape, before.shape)
        self.assertFalse(np.array_equal(before, after))
        from semlab.ui.placing_jobs import structure_picture
        self.assertTrue(np.array_equal(after, grey(structure_picture(pf.mean["mean"], 10.0, 90.0))))
        self.assertTrue(np.array_equal(mean_img, np.array(pf.mean["mean"].image)))
        # the slider stands under the picture, inside its column, and its words are whole
        self.app.root.update_idletasks()
        row = pf.contrast_slider.master
        self.assertLessEqual(pf.contrast_label.winfo_reqwidth(), pf.contrast_label.winfo_width() + 1)
        self.assertGreater(pf.roi_words.winfo_width(), 20, "the ROI words were given no room")
        self.assertLessEqual(pf.contrast_slider.winfo_x() + pf.contrast_slider.winfo_width(), row.winfo_width())
        self.tab.act_posfeat("reset_contrast")
        self.idle()
        self.assertEqual(self.st()["posfeat"]["contrast"]["picture"], (0.0, 100.0))
        self.assertEqual(self.app.errors, [])


if __name__ == "__main__":
    unittest.main()
