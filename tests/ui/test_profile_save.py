"""W13-profile-export (D-61) on the `fsw` fixture (sample_data/fsw, LOT10_W01, two sites): the point in use marked on the image
and both profiles, the words (default / chosen by you), and "Save profile..." (PNGs, profile csv, one positions csv).

Own workspace and own App (D-18, cloaked). Numbered tests: they run in order and each leaves what the next one reads
(test_1 stores the lines set of LOT10_W01). The save writes into a folder of this test's own temp tree.
"""
import csv
import os
import sys
import unittest

from tests.ui.fixtures import ROOT, use_sample_tree
from tests.ui.test_placing_lines import CA, CHECK, LinesApp, say

use_sample_tree("fsw_recipe")      # the 8-bit tree is sample_data's, not generated again
FSWR = os.path.join(ROOT, "sample_data", "fsw_recipe")
ROI_X = (0, 0, 1293, 825)
ROI_Y = (80, 0, 1200, 825)

NAME = "LOT10_W01"


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


class ProfileSaveTest(LinesApp):
    @classmethod
    def out(cls, *names):
        d = os.path.join(cls.tmp, "saved", *names)
        os.makedirs(d, exist_ok=True)
        return d

    def save(self, folder, scope="site", image=False, overwrite=None):
        self.assertTrue(self.tab.act_place("save_profile", folder=folder, scope=scope, image=image, overwrite=overwrite))
        self.idle(600)
        self.assertEqual(self.app.errors, [])
        return self.L()["save"]

    def test_1_the_point_in_use_is_marked_on_the_image_and_both_profiles(self):
        import numpy as np
        self.open_lines(NAME)
        self.keep_truth_rois(NAME)
        self.assertFalse(self.L()["save"]["enabled"], "Save profile waits for a refinement")
        self.tab.act_place("side", page="refine")       # the empty state of the Refine step: whole too
        self.idle()
        for size in ("1920x1080", "2048x1152"):
            self.whole_in_pane(size)
        self.tab.act_place("side", page="lines")
        self.idle()
        self.refine_stored(NAME)
        L = self.L()
        self.assertEqual(L["point"], "peak")
        self.assertEqual(L["point_words"], "peak top (default)")
        self.assertEqual(L["best_words"], "peak top (default)")
        self.assertTrue(L["save"]["enabled"], L["save"])
        layers = dict((n, k) for n, k in self.st()["place"]["layers"])
        n_lines = L["set"]["n"]
        self.assertGreater(len(self.tab.place.lines_set["sites"]), 0)
        site = self.tab.place.site
        m = self.tab.place.lines_set["sites"][site]
        self.assertEqual(layers["refined"], len(m["found"]))
        self.assertIn("other point", layers, "the other point is on the image without Compare")
        by = dict((lay.get("name"), lay) for lay in self.tab.place.img.layers())
        use, oth = by["refined"], by["other point"]
        self.assertEqual(use["style"], "dot")
        self.assertEqual(oth["style"], "square")
        self.assertFalse(np.allclose(np.asarray(use["rgb"], dtype=float).reshape(-1, 3)[0],
                                     np.asarray(oth["rgb"], dtype=float).reshape(-1, 3)[0]))
        # fainter: every channel of the other point's colour is lighter than the plain orange square's
        plain = (232, 89, 12)
        self.assertTrue(all(o >= p for o, p in zip(oth["rgb"], plain)), oth["rgb"])
        self.assertLess(oth["r"], use["r"])
        self.assertFalse(oth.get("hit", True))
        # both profiles carry the marks of the site on screen
        px, py = self.st()["place"]["xprof"], self.st()["place"]["yprof"]
        for name, prof in (("x", px), ("y", py)):
            mk = prof["marks"]
            self.assertIsNotNone(mk, name)
            self.assertGreater(mk["use"], 0, (name, mk))
            self.assertGreater(mk["other"], 0, (name, mk))
            self.assertEqual(mk["point"], "peak")
            self.assertEqual(mk["drawn"]["use"], mk["use"], (name, mk))       # all inside the view and drawn
        say("%d lines; marks x %s y %s; layers %s" % (n_lines, px["marks"], py["marks"], layers))
        self.assertEqual(self.app.errors, [])

    def test_2_a_switch_says_chosen_by_you_and_moves_the_marks(self):
        import numpy as np
        place = self.tab.place
        before = np.array(place.yprof._marks["use"])
        self.assertTrue(self.tab.act_place("set_point", point="centre"))
        self.idle()
        L = self.L()
        self.assertEqual(L["point_words"], "geometric centre (chosen by you)")
        self.assertEqual(L["best_words"], "centre (chosen by you)")
        self.assertEqual(place.yprof.page_state()["marks"]["point"], "centre")
        after = np.array(place.yprof._marks["use"])
        self.assertEqual(len(before), len(after))
        self.assertFalse(np.allclose(before, after), "the centre stands elsewhere than the peak top")
        by = dict((lay.get("name"), lay) for lay in place.img.layers())
        self.assertEqual(by["refined"]["style"], "square")
        self.assertEqual(by["other point"]["style"], "dot")
        # back to the peak top: now it is the user's choice, not the default
        self.assertTrue(self.tab.act_place("set_point", point="peak"))
        self.idle()
        self.assertEqual(self.L()["point_words"], "peak top (chosen by you)")

    def test_3_a_line_not_found_is_marked_at_its_csv_position(self):
        import numpy as np
        from semlab.ui import profile_save as ps
        place = self.tab.place
        m = dict(place.lines_set["sites"][place.site])
        n = len(m["found"])
        found = np.array(m["found"], dtype=bool)
        # a row of the csv whose lines are all lost stays at its (level-2) position: a `lost` mark
        found[:] = True
        rc = m["rc"]
        gone = int(np.unique(rc[0])[3])
        found[np.asarray(rc[0]) == gone] = False
        m["found"] = found
        marks = ps.marker_positions(m, "y", "peak")
        self.assertEqual(len(marks["lost"]), 1)
        self.assertAlmostEqual(float(marks["lost"][0]), float(np.median(np.asarray(m["peak"])[np.asarray(rc[0]) == gone, 1])))
        self.assertEqual(len(marks["use"]), len(np.unique(rc[0])) - 1)
        self.assertEqual(len(marks["other"]), len(marks["use"]))
        self.assertFalse(np.allclose(marks["use"], marks["other"]))
        orig = np.array(place.lines_set["sites"][place.site]["found"], dtype=bool)
        place.lines_set["sites"][place.site]["found"] = found
        try:
            place._profile_marks()
            mk = place.yprof.page_state()["marks"]
            self.assertEqual((mk["use"], mk["lost"]), (len(marks["use"]), 1))
            self.assertEqual(mk["drawn"]["lost"], 1)
            self.assertEqual(n, len(m["found"]))
        finally:
            place.lines_set["sites"][place.site]["found"] = orig
            place._profile_marks()
        self.assertEqual(ps.reason_of(False, 0.31, 0.9, 0, {"min_match": 0.5}), "match 0.31 is under the least match 0.50")
        self.assertIn("level-2", ps.reason_of(False, float("nan"), float("nan"), -1, {}))
        self.assertEqual(ps.reason_of(True, 0.9, 1.0, 0, {}), "")

    def test_4_save_one_site_writes_the_pngs_and_both_csv(self):
        import numpy as np
        from PIL import Image
        place = self.tab.place
        folder = self.out("one")
        site = place.site
        # the dialog first: it opens, asks the folder and what to save
        self.assertTrue(self.tab.act_place("save_profile"))
        d = self.L()["save"]["dialog"]
        self.assertIsNotNone(d)
        self.assertEqual((d["scope"], d["image"], d["ok_enabled"]), ("site", False, False))
        place.save_dialog.act_set(folder=folder)
        self.assertTrue(place.save_dialog.act_ok())
        self.idle(600)
        self.assertEqual(self.app.errors, [])
        S = self.L()["save"]
        say("save one: %s" % S["words"])
        stem = "%s_%s" % (NAME, CA)
        want = sorted(["positions_%s.csv" % stem] + ["profile_%s_site%d_%s.%s" % (stem, site, a, e) for a in "xy"
                                                      for e in ("csv", "png")])
        self.assertEqual(sorted(os.listdir(folder)), want)
        self.assertEqual(sorted(S["files"]), want)
        self.assertIn("Saved 5 files for 1 site", S["words"])
        self.assertIn(os.path.basename(folder), S["words"])
        self.assertNotIn(folder, S["words"], "the status names the folder's name only")
        for a in "xy":
            with Image.open(os.path.join(folder, "profile_%s_site%d_%s.png" % (stem, site, a))) as im:
                self.assertEqual(im.size, (2400, 800))
        # positions.csv: one row per line asked for, the refined set's own numbers
        rows = read_csv(os.path.join(folder, "positions_%s.csv" % stem))
        df = self.app.ws.refined_lines_site(self.ids[NAME], site, CA)
        self.assertEqual(len(rows), len(df))
        self.assertEqual(list(rows[0]), list(__import__("semlab.ui.profile_save", fromlist=["x"]).POSITION_COLUMNS))
        py = np.array([float(r["peak_top_y"]) for r in rows])
        cy = np.array([float(r["centre_y"]) for r in rows])
        found = np.array([r["found"] == "yes" for r in rows])
        self.assertTrue(np.allclose(np.sort(py), np.sort(df["peak_y"].to_numpy(dtype=float)), atol=5e-6))
        self.assertTrue(np.allclose(np.sort(cy), np.sort(df["centre_y"].to_numpy(dtype=float)), atol=5e-6))
        self.assertEqual(int(found.sum()), int(df["found"].to_numpy(dtype=bool).sum()))
        self.assertTrue(all(r["point_in_use"] == "peak top" for r in rows))
        ux = np.array([float(r["x"]) for r in rows])
        self.assertTrue(np.allclose(np.sort(ux), np.sort(df["peak_x"].to_numpy(dtype=float)), atol=5e-6))
        self.assertTrue(all(r["reason"] == "" for r, f in zip(rows, found) if f))
        self.assertTrue(all(r["reason"] != "" for r, f in zip(rows, found) if not f))
        self.assertTrue(all(r["level2_pixel_x"] != "" for r in rows), "this session's refinement has the level-2 grid")
        # the profile csv: position and value (no smoothing was set: no smoothed column)
        px = read_csv(os.path.join(folder, "profile_%s_site%d_x.csv" % (stem, site)))
        self.assertEqual(list(px[0])[:1] + list(px[0])[-2:], ["position_px", "value", "read_on"])      # W14: + the curve read on
        self.assertGreater(len(px), 100)
        self.assertEqual(self.app.errors, [])

    def test_5_every_site_with_the_image_and_the_question_about_files_that_exist(self):
        from unittest import mock
        from PIL import Image
        place = self.tab.place
        folder = self.out("all")
        sites = sorted(place.lines_set["sites"])
        self.assertGreaterEqual(len(sites), 2)
        S = self.save(folder, scope="all", image=True)
        say("save all: %s" % S["words"])
        stem = "%s_%s" % (NAME, CA)
        names = os.listdir(folder)
        self.assertEqual(len(names), 1 + 5 * len(sites), names)
        self.assertEqual(len([n for n in names if n.startswith("image_")]), len(sites))
        for s in sites:
            with Image.open(os.path.join(folder, "image_%s_site%d.png" % (stem, s))) as im:
                self.assertGreater(im.size[0], 1000)
        rows = read_csv(os.path.join(folder, "positions_%s.csv" % stem))
        n_lines = sum(len(place.lines_set["sites"][s]["found"]) for s in sites)
        self.assertEqual(len(rows), n_lines)
        self.assertEqual(sorted(set(int(r["site"]) for r in rows)), sites)
        self.assertEqual(S["words"].split(" for ")[0], "Saved %d files" % len(names))
        # the same save again: the files are there; one question, and "no" leaves them as they were
        stamp = dict((n, os.path.getmtime(os.path.join(folder, n))) for n in names)
        asked = []
        real = self.app.confirm

        def spy(title, text, answer=None):
            asked.append(text)
            return real(title, text, answer=answer)
        with mock.patch.object(self.app, "confirm", spy):
            S = self.save(folder, scope="all", image=True, overwrite=False)
        self.assertEqual(len(asked), 1, asked)
        self.assertNotIn(folder, asked[0])
        self.assertTrue(S["words"].startswith("Not saved"), S["words"])
        self.assertEqual(stamp, dict((n, os.path.getmtime(os.path.join(folder, n))) for n in os.listdir(folder)))
        # "yes" writes them again
        S = self.save(folder, scope="all", image=True, overwrite=True)
        self.assertTrue(S["words"].startswith("Saved"), S["words"])
        self.assertEqual(self.app.errors, [])

    def test_6_cancel_stops_the_save(self):
        place = self.tab.place
        folder = self.out("cancel")
        self.assertTrue(self.tab.act_place("save_profile", folder=folder, scope="all", image=True))
        self.assertTrue(self.L()["save"]["running"])
        self.assertFalse(self.L()["save"]["enabled"], "no second save while one runs")
        self.tab.act_place("cancel")
        self.idle(600)
        S = self.L()["save"]
        self.assertFalse(S["running"])
        self.assertTrue(S["words"].startswith("Cancelled"), S["words"])
        self.assertNotIn(folder, S["words"])
        n = len(os.listdir(folder))
        import time
        time.sleep(1.0)
        self.idle(60)
        self.assertEqual(len(os.listdir(folder)), n, "nothing is written after Cancel")
        self.assertLess(n, 1 + 5 * len(place.lines_set["sites"]))
        self.assertTrue(self.L()["save"]["enabled"])
        self.assertEqual(self.app.errors, [])

    def test_7_a_folder_that_does_not_exist_is_said(self):
        S = self.save(os.path.join(self.tmp, "no-such-folder"))
        self.assertTrue(S["words"].startswith("Not saved"), S["words"])
        self.assertNotIn(self.tmp, S["words"])

    def whole_in_pane(self, size):
        """The Refine step's first two rows at `size`: every control inside the pane, none given less than it asks (the Strip
        spinbox was cut to half its width at 1920 x 1080 from W11-ui-recipe on, and every other test passed)."""
        from tests.ui.helpers import settle
        place = self.tab.place
        self.app.root.geometry(size)
        self.assertTrue(settle(self.app, rounds=1))
        pane = place.panes["refine"]
        self.assertTrue(pane.winfo_ismapped(), "the Refine pane is shown")
        right = pane.winfo_rootx() + pane.winfo_width()
        left = pane.winfo_rootx()
        out = {}
        for name in ("refine_btn", "take_btn", "save_btn", "best_label", "point_seg", "compare_cb", "strip_sb"):
            w = getattr(place, name)
            self.assertTrue(w.winfo_ismapped(), name)
            x0, x1 = w.winfo_rootx(), w.winfo_rootx() + w.winfo_width()
            out[name] = (x0, x1, w.winfo_width(), w.winfo_reqwidth())
            self.assertGreaterEqual(x0, left, "%s starts left of the pane at %s" % (name, size))
            self.assertLessEqual(x1, right, "%s runs past the pane's right edge at %s: %s, pane to %d" % (name, size, out[name], right))
            if name != "best_label":          # a CutLabel gives way by design (whole sentence in its tip)
                self.assertGreaterEqual(w.winfo_width(), w.winfo_reqwidth(), "%s is given less than it asks at %s: %s" % (name, size, out[name]))
        return out

    def test_8_the_refine_rows_are_whole_inside_the_pane_at_both_sizes(self):
        self.tab.act_place("side", page="refine")
        self.idle()
        for size in ("1920x1080", "2048x1152"):
            o = self.whole_in_pane(size)
            say("%s: strip spinbox %s" % (size, o["strip_sb"]))
        self.app.root.geometry("1280x775")
        self.idle()
        self.whole_in_pane("1280x775")
        self.app.root.geometry("1920x1080")
        self.idle()
        self.assertEqual(self.app.errors, [])

    def test_9_the_profile_csv_holds_the_curve_the_peaks_are_read_on(self):
        """W14-ui-follow-ups C (E-638): a fourth column `read_on` is `semlab.ml.read_curve` of the profile with the arguments the
        job used, against the same positions as `value`."""
        import numpy as np
        from semlab.ml import read_curve
        folder = os.path.join(self.tmp, "saved", "one")
        place = self.tab.place
        stem = "%s_%s" % (NAME, CA)
        py = read_csv(os.path.join(folder, "profile_%s_site%d_y.csv" % (stem, place.site)))
        px = read_csv(os.path.join(folder, "profile_%s_site%d_x.csv" % (stem, place.site)))
        self.assertEqual(list(py[0])[-1], "read_on")
        self.assertEqual(list(px[0])[-1], "read_on")
        v = np.array([float(r["value"]) for r in py])
        want = read_curve(v, "y", place.pol_y, place.adv["smooth_px"])
        got = np.array([float(r["read_on"]) if r["read_on"] != "" else np.nan for r in py])
        say("y read_on: %d samples, %d finite, range %.3g to %.3g (value %.3g to %.3g)" % (
            len(got), int(np.isfinite(got).sum()), np.nanmin(got), np.nanmax(got), v.min(), v.max()))
        self.assertTrue(np.isfinite(want).any(), "the fixture's y profile has peaks to read")
        self.assertTrue(np.allclose(got, want, atol=1e-4 * max(1.0, float(np.nanmax(np.abs(want)))), equal_nan=True))
        self.assertEqual(len(got), len(v))
        out = os.environ.get("SEMLAB_CAPTURE_DIR")
        if out:          # the pictures: this save's y and x PNG, and the same save without the curve (the picture before)
            import shutil
            from unittest import mock
            from semlab.ui import profile_save as ps
            os.makedirs(out, exist_ok=True)
            before = self.out("before")
            with mock.patch.object(ps, "read_on_curve", lambda *a, **k: None):
                self.save(before, scope="site")
            for a in "xy":
                name = "profile_%s_site%d_%s.png" % (stem, place.site, a)
                shutil.copyfile(os.path.join(folder, name), os.path.join(out, "after_%s" % name))
                shutil.copyfile(os.path.join(before, name), os.path.join(out, "before_%s" % name))
            for a in "xy":
                shutil.copyfile(os.path.join(folder, "profile_%s_site%d_%s.csv" % (stem, place.site, a)),
                                os.path.join(out, "profile_%s_site%d_%s.csv" % (stem, place.site, a)))

    def test_a_after_a_reopen_the_stored_level2_points_fill_the_positions_csv(self):
        """W14-ui-follow-ups B (E-641): no live refinement after the workspace is opened again; the level-2 columns come from
        the store and equal what the session that refined wrote (test_5's save of every site)."""
        import numpy as np
        from semlab.ui.app import App
        ws_path = os.path.join(self.tmp, "ws")
        stem = "%s_%s" % (NAME, CA)
        live = read_csv(os.path.join(self.out("all"), "positions_%s.csv" % stem))
        self.assertTrue(live and all(r["level2_pixel_x"] != "" for r in live), "the live save has them (precondition)")
        rp = self.app.ws.refined_points(self.ids[NAME], CA)
        self.assertTrue(all(np.isfinite(r.level2_px).any() for r in rp.sites.values()), "the store holds them (precondition)")
        self.app.close()
        self.app.jobs.shutdown(wait=True)
        type(self).app = App(workspace=ws_path, test_mode=True)
        self.assertTrue(self.app.wait_idle(60))
        type(self).tab = self.app.tab("imgfeat")
        self.app.select_tab("imgfeat")
        self.idle()
        self.tab.test_action("reload")
        self.idle()
        ds = self.app.ws.sem_datasets()
        type(self).ids = dict(zip(ds["name"], (int(x) for x in ds["id"])))
        self.open_lines(NAME, check=None)
        self.assertIsNone(self.tab.place.refined_raw, "no live refinement after a reopen")
        S = self.save(self.out("reopened"), scope="all")
        say("after the reopen: %s" % S["words"])
        got = read_csv(os.path.join(self.out("reopened"), "positions_%s.csv" % stem))
        self.assertEqual(len(got), len(live))
        key = lambda r: (int(r["site"]), int(r["row"]), int(r["col"]))          # noqa: E731
        want = dict((key(r), r) for r in live)
        n_filled = 0
        for r in got:
            w = want[key(r)]
            for c in ("level2_pixel_x", "level2_pixel_y"):
                self.assertEqual(r[c], w[c], (key(r), c))
                n_filled += r[c] != ""
        self.assertEqual(n_filled, 2 * len(live))
        self.assertEqual(self.app.errors, [])


class WordsAndFilesTest(unittest.TestCase):
    """The pure parts: the words, the file names, the profile csv (no window)."""

    def test_the_words_say_default_until_the_user_chooses(self):
        from semlab.ui import profile_save as ps
        self.assertEqual(ps.point_words("peak", False), "peak top (default)")
        self.assertEqual(ps.point_words("peak", True), "peak top (chosen by you)")
        self.assertEqual(ps.point_words("centre", True), "geometric centre (chosen by you)")
        self.assertEqual(ps.best_words("peak", False), "peak top (default)")
        self.assertEqual(ps.best_words("centre", True), "centre (chosen by you)")
        self.assertIn("red cross", ps.legend_words("peak"))
        self.assertIn("fainter", ps.legend_words("centre"))

    def test_file_names_carry_csv_care_area_and_site(self):
        from semlab.ui import profile_save as ps
        n = ps.names_of("LOT 10/W01: a", "LE500", [3, 12], True)
        self.assertEqual(n["positions"], "positions_LOT_10_W01_a_LE500.csv")
        self.assertEqual(n["sites"][12]["y_png"], "profile_LOT_10_W01_a_LE500_site12_y.png")
        self.assertEqual(n["sites"][3]["image"], "image_LOT_10_W01_a_LE500_site3.png")
        self.assertEqual(len(ps.all_names(n)), 1 + 2 * 5)
        self.assertTrue(all(os.sep not in f and "/" not in f and ":" not in f for f in ps.all_names(n)))
        self.assertNotIn("image", ps.names_of("a", "", [1], False)["sites"][1])
        self.assertIn("none", ps.names_of("a", "", [1], False)["positions"])

    def test_the_profile_csv_has_nm_and_the_smoothed_curve_when_they_are_known(self):
        import numpy as np
        from semlab.ui import profile_save as ps
        v = np.sin(np.arange(200) / 7.0)
        head, rows = ps.profile_rows(v, 10, None, None)
        self.assertEqual(head, ["position_px", "value", "read_on"])
        self.assertEqual((rows[0][0], rows[-1][0], len(rows)), ("10", "209", 200))
        self.assertEqual(set(r[2] for r in rows), {""}, "no curve: the column is empty")
        head, rows = ps.profile_rows(v, 10, 0.5, 2.0)
        self.assertEqual(head, ["position_px", "position_nm", "value", "smoothed_gauss_2px", "read_on"])
        ro = np.linspace(-1.0, 1.0, 200)
        _h, with_ro = ps.profile_rows(v, 10, 0.5, 2.0, ro)
        self.assertAlmostEqual(float(with_ro[100][4]), float(ro[100]), places=5)
        _h, nan_ro = ps.profile_rows(v, 10, None, None, np.full(200, np.nan))
        self.assertEqual(set(r[2] for r in nan_ro), {""}, "all NaN: the column is empty")
        self.assertEqual(float(rows[4][1]), 7.0)
        self.assertAlmostEqual(float(rows[50][2]), float(v[50]), places=5)
        sm = np.array([float(r[3]) for r in rows])
        self.assertLess(float(np.abs(np.diff(sm)).max()), float(np.abs(np.diff(v)).max()) + 1e-9)

    def test_the_saved_profile_marks_are_symbols_on_the_curve(self):
        """W13-ui-save-polish: the point in use a filled circle, the other point a larger hollow circle, a line not found a
        cross, each ON the curve; in the x projection (one point by construction) a single series says so."""
        import numpy as np
        from semlab.ui import profile_save as ps
        v = np.sin(np.arange(300) / 9.0)
        marks = {"use": np.array([20.0, 80.0, 140.0]), "other": np.array([20.7, 80.7, 140.7]), "lost": np.array([200.0])}
        c = {"axis": "y", "values": v, "start": 10, "smoothed": None, "smooth_px": None, "marks": marks, "dark": False}
        ser = ps.profile_series(c, "peak")
        by = dict((s.name.split(" (")[0], s) for s in ser)
        self.assertEqual(len(ser), 4, [s.name for s in ser])
        use, oth, lost = by["peak top, in use"], by["centre, other"], by["not found"]
        for s in (use, oth, lost):
            self.assertFalse(s.line, s.name)
        self.assertEqual((use.marker, use.filled), ("circle", True))
        self.assertEqual((oth.marker, oth.filled), ("circle", False))
        self.assertGreater(oth.marker_size, use.marker_size)
        self.assertEqual(lost.marker, "cross")
        self.assertTrue(np.allclose(np.asarray(use.y), np.interp(marks["use"], 10 + np.arange(300), v)), "on the curve")
        self.assertIn("(3)", use.name)
        self.assertIn("(1)", lost.name)
        # x: the two points are one; one series, its name says so
        same = {"use": marks["use"], "other": marks["use"].copy(), "lost": np.array([])}
        ser = ps.profile_series(dict(c, axis="x", marks=same), "peak")
        names = [s.name for s in ser]
        self.assertEqual(len(ser), 3, names)
        self.assertTrue(any("peak top = centre in x" in n for n in names), names)

    def test_the_curve_read_on_is_a_thin_grey_line_on_its_own_axis(self):
        """W14-ui-follow-ups C: its values are detrended (another scale than the profile), so it stands on the chart's right
        axis and the raw profile keeps the left one; nothing is drawn when no peaks could be read."""
        import numpy as np
        from semlab.ui import profile_save as ps
        v = 150.0 + 20.0 * np.sin(np.arange(300) / 9.0)
        marks = {"use": np.array([20.0]), "other": np.array([21.0]), "lost": np.array([])}
        c = {"axis": "y", "values": v, "start": 10, "smoothed": None, "smooth_px": None, "marks": marks, "dark": False,
             "read_on": np.sin(np.arange(300) / 9.0)}
        ser = ps.profile_series(c, "peak")
        got = [s for s in ser if s.name == "read_on"]
        self.assertEqual(len(got), 1, [s.name for s in ser])
        self.assertEqual((got[0].axis, got[0].color, got[0].line, got[0].emphasis), ("right", ps.READ_ON_INK, True, False))
        self.assertTrue(got[0].plain)
        # W14-ui-read-on-axis: 2 px at 2400 x 800 (1.0), not heavier than the raw profile (width 0.6 / 1.0, emphasised)
        self.assertGreaterEqual(got[0].width, 0.75)
        self.assertLessEqual(got[0].width, 1.0)
        self.assertLess(int(ps.READ_ON_INK[1:3], 16), 0x8c)
        self.assertEqual(ps.READ_ON_INK[1:3], ps.READ_ON_INK[3:5])       # a grey
        self.assertTrue(np.allclose(np.asarray(got[0].y), c["read_on"]))
        entry = [s for s in ser if s.name == "curve the peaks are read on"]
        self.assertEqual(len(entry), 1, "the legend lists emphasised series only: its entry")
        self.assertTrue(entry[0].emphasis and not np.isfinite(np.asarray(entry[0].y)).any())
        self.assertEqual(sorted(s.name for s in ser if s.axis == "right"), sorted([got[0].name, entry[0].name]))
        none = ps.profile_series(dict(c, read_on=np.full(300, np.nan)), "peak")
        self.assertFalse(any(s.name in ("read_on", "curve the peaks are read on") for s in none))
        self.assertEqual(len(ps.profile_series(dict(c, read_on=None), "peak")), len(none))

    def test_the_reasons(self):
        from semlab.ui import profile_save as ps
        a = {"min_match": 0.5, "min_amp": 0.3}
        self.assertEqual(ps.reason_of(False, 0.9, 0.1, 0, a), "height 0.10 is under the least height 0.30")
        self.assertEqual(ps.reason_of(False, 0.9, 0.9, 0, a), "not found")
        self.assertIn("least match 0.50", ps.reason_of(False, 0.2, 0.9, 0, {}))


class RecipeSaveTest(LinesApp):
    """"Every site" on `fsw_recipe` (LOT11_W01: 4 sites of 30 rows x 20 columns = 600 lines each): one row for each line asked
    for, the refined set's own numbers, and Cancel stops it between sites."""
    SOURCE = FSWR
    NAME = "LOT11_W01"

    def test_1_every_site_writes_one_row_per_line_asked_for(self):
        import numpy as np
        from PIL import Image
        from semlab.ui import profile_save as ps
        tab, name = self.tab, self.NAME
        tab.test_action("select_folders", folders=[self.folder_of(name)])
        self.idle()
        tab.test_action("set_page", page="place")
        self.idle()
        for act, kw in (("set_carearea", {"ca": CA}), ("set_crop", {"value": 6}), ("set_channel", {"label": "internal"}),
                        ("set_structure", {"value": "lines"}), ("set_check", {"name": CHECK})):
            tab.act_place(act, **kw)
            self.idle()
        self.assertTrue(tab.act_place("set_lines_roi", which="x", box=ROI_X))
        self.idle()
        self.assertTrue(tab.act_place("set_lines_roi", which="y", box=ROI_Y))
        self.idle()
        self.refine_stored(name)
        place = tab.place
        sites = sorted(place.lines_set["sites"])
        self.assertEqual(sites, [1, 2, 3, 4])
        asked = sum(len(place.lines_set["sites"][s]["found"]) for s in sites)
        self.assertEqual(asked, 2400)
        folder = os.path.join(self.tmp, "saved_all")
        os.makedirs(folder)
        self.assertTrue(tab.act_place("save_profile", folder=folder, scope="all", image=False))
        self.idle(900)
        self.assertEqual(self.app.errors, [])
        S = self.L()["save"]
        say("every site: %s" % S["words"])
        stem = "%s_%s" % (name, CA)
        rows = read_csv(os.path.join(folder, "positions_%s.csv" % stem))
        self.assertEqual(len(rows), asked, "one row for each line asked for")
        for s in sites:
            mine = [r for r in rows if int(r["site"]) == s]
            df = self.app.ws.refined_lines_site(self.ids[name], s, CA)
            self.assertEqual(len(mine), len(df))
            self.assertTrue(np.allclose(sorted(float(r["peak_top_y"]) for r in mine),
                                        np.sort(df["peak_y"].to_numpy(dtype=float)), atol=5e-6), s)
            self.assertTrue(np.allclose(sorted(float(r["centre_y"]) for r in mine),
                                        np.sort(df["centre_y"].to_numpy(dtype=float)), atol=5e-6), s)
            self.assertEqual(sum(r["found"] == "yes" for r in mine), int(df["found"].to_numpy(dtype=bool).sum()))
            for a in "xy":
                with Image.open(os.path.join(folder, "profile_%s_site%d_%s.png" % (stem, s, a))) as im:
                    self.assertEqual(im.size, (2400, 800))
                self.assertTrue(os.path.getsize(os.path.join(folder, "profile_%s_site%d_%s.csv" % (stem, s, a))) > 1000)
        self.assertEqual(len(os.listdir(folder)), 1 + 4 * len(sites))
        self.assertEqual(list(rows[0]), list(ps.POSITION_COLUMNS))
        self.assertTrue(all(r["csv"] == name and r["care_area"] == CA for r in rows))

    def test_2_cancel_between_sites_keeps_what_was_written_and_stops(self):
        import time
        place = self.tab.place
        folder = os.path.join(self.tmp, "saved_cancel")
        os.makedirs(folder)
        self.assertTrue(self.tab.act_place("save_profile", folder=folder, scope="all", image=True))
        end = time.time() + 120
        while time.time() < end and not any(n.startswith("profile_") and n.endswith("_y.png") for n in os.listdir(folder)):
            self.app.wait_idle(0.05)
        self.assertTrue(self.L()["save"]["running"], "the save is still running after its first site")
        self.tab.act_place("cancel")
        self.idle(120)
        S = self.L()["save"]
        self.assertFalse(S["running"])
        self.assertTrue(S["words"].startswith("Cancelled: "), S["words"])
        n = len(os.listdir(folder))
        time.sleep(2.0)
        self.idle(60)
        self.assertEqual(len(os.listdir(folder)), n, "nothing is written after Cancel")
        self.assertLess(n, 1 + 5 * 4, "not every site was saved")
        self.assertGreaterEqual(n, 3)
        self.assertEqual(self.app.errors, [])

    def test_3_a_save_of_every_site_does_not_hold_the_tk_thread(self):
        """W13-ui-save-polish: each profile's PNG is encoded in a job (`Chart.render_image` on the Tk thread, about 20 ms,
        `image.save` in the thread); before, each chart held the thread 50-68 ms. A save of every site of the recipe, the
        image with markers too, under a StallMonitor (10 ms ticks); R-1: judged only on a quiet machine."""
        import time
        from semlab.runtime import StallMonitor
        from tests.ui.helpers import check_budget, idle_lateness
        tab, root = self.tab, self.app.root
        folder = os.path.join(self.tmp, "saved_stall")
        os.makedirs(folder)
        root.geometry("1920x1080")
        self.idle()
        before = idle_lateness(root)
        mon = StallMonitor(root.after, interval_ms=10, cancel=root.after_cancel)
        mon.start()
        self.assertTrue(tab.act_place("save_profile", folder=folder, scope="all", image=True))
        end = time.perf_counter() + 180

        def look():
            if self.L()["save"]["running"] and time.perf_counter() < end:
                root.after(20, look)
            else:
                root.quit()
        root.after(20, look)
        root.mainloop()
        mon.stop()
        rep = mon.report()
        after = idle_lateness(root)
        self.idle(60)
        S = self.L()["save"]
        say("stall during the save of every site: %s | %s" % (StallMonitor.format_report(rep), S["words"]))
        self.assertTrue(S["words"].startswith("Saved"), S["words"])
        self.assertEqual(len(os.listdir(folder)), 1 + 5 * 4)
        self.assertEqual(self.app.errors, [])
        check_budget(self, rep["over_50ms"] == 0 and rep["max_ms"] < 100.0,
                     "stall during a save of every site (no tick over 50 ms, max < 100 ms)", [before, after],
                     readings=[("ui.profile_save_every_site.max", rep["max_ms"], 50.0)])


if __name__ == "__main__":
    unittest.main()
