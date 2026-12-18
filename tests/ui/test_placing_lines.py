"""The Place page's Lines between bars (W10-ui-fsw-compare; D-57, D-55) on the `fsw` fixture (sample_data/fsw, its
truth in sample_data/truth.json "fsw"): LOT10_W01, _W02, _W03, two sites each, images 1381 x 831 with a 6 row data bar.

Own workspace (a placement stored is project-wide state). Every window is App(test_mode=True), cloaked (D-18).
Numbers against the truth are printed to stderr ("[lines] ..."). The tests are numbered: they run in that order and
each leaves what the next one reads (test_1 stores the lines set of LOT10_W01).
"""
import json
import os
import sys
import unittest

from tests.ui.fixtures import ROOT
from tests.ui.test_placing import PlacedApp

FSW = os.path.join(ROOT, "sample_data", "fsw")
with open(os.path.join(ROOT, "sample_data", "truth.json")) as _fh:
    TRUTH = json.load(_fh)["fsw"]
CA = "LE500"
CHECK = "GLR_FSW_L0"
# the part B bounds (tests/ml/test_fswlines.py)
MEAN_MAX, MEDIAN_MAX, P95_MAX, WORST_MAX = 0.3, 0.5, 1.3, 5.0
X_MAX, X_MEDIAN, LOST_MAX = 0.5, 0.15, 2


def say(text):
    sys.stderr.write("[lines] %s\n" % text)


class LinesApp(PlacedApp):
    SOURCE = FSW

    def L(self):
        return self.st()["place"]["lines"]

    def open_lines(self, name, check=CHECK):
        tab = self.tab
        tab.test_action("select_folders", folders=[self.folder_of(name)])
        self.idle()
        tab.test_action("set_page", page="place")
        self.idle()
        tab.act_place("set_carearea", ca=CA)
        self.idle()
        tab.act_place("set_crop", value=6)
        self.idle()
        tab.act_place("set_channel", label="internal")
        self.idle()
        tab.act_place("set_structure", value="lines")
        self.idle()
        if check:
            tab.act_place("set_check", name=check)
            self.idle()
        ps = self.st()["place"]
        self.assertTrue(ps["loaded"], ps)
        self.assertEqual(ps["structure"] if "structure" in ps else self.L()["structure"], "lines")
        return ps

    def truth_rois(self, name):
        r = TRUTH["csv"][name]["sites"]["1"]["roi_px"]
        return tuple(r["x_projection"]), tuple(r["y_projection"])

    def keep_truth_rois(self, name):
        rx, ry = self.truth_rois(name)
        self.assertTrue(self.tab.act_place("set_lines_roi", which="x", box=rx))
        self.idle()
        self.assertTrue(self.tab.act_place("set_lines_roi", which="y", box=ry))
        self.idle()
        rec = self.app.ws.rois(self.ids[name], CA)
        self.assertIsNotNone(rec)
        self.assertEqual((tuple(rec.roi_x), tuple(rec.roi_y)), (rx, ry))

    def refined_markers(self):
        """The px of the marker layer of the point in use (a copy)."""
        import numpy as np
        for layer in self.tab.place.img.layers():
            if layer.get("name") == "refined":
                return np.array(layer["px"], dtype=float)
        self.fail("no marker layer of the refined points")

    def propose(self):
        self.tab.act_place("propose_lines")
        self.idle(300)
        self.assertEqual(self.app.errors, [])
        return self.L()

    def refine_stored(self, name):
        """Propose, use, refine: the lines set stored for the csv."""
        self.propose()
        self.tab.act_place("use")
        self.idle()
        self.tab.act_place("refine")
        self.idle(600)
        self.assertEqual(self.app.errors, [])
        rp = self.app.ws.refined_points(self.ids[name], CA)
        self.assertIsNotNone(rp)
        return rp


class LinesFlowTest(LinesApp):
    def test_1_w01_propose_refine_stores_the_peaks_of_the_truth(self):
        """LOT10_W01: Lines -> propose -> refine stores a lines set whose peak points are the truth's `peak_y` within
        the part B bounds (x within 0.5 px, median 0.15; at most 2 real lines lost per site)."""
        import numpy as np
        name = "LOT10_W01"
        self.open_lines(name)
        self.keep_truth_rois(name)
        rp = self.refine_stored(name)
        self.assertEqual(rp.structure, "lines")
        L = self.L()
        self.assertEqual(L["set"]["point"], "peak")
        self.assertTrue(L["set"]["stored"])
        self.assertEqual(L["list_rows"], L["set"]["n"])
        self.assertEqual(L["list_shown"], L["list_rows"])
        self.assertTrue(L["counts_ok"], L["counts_shown"])
        say("W01 counts: %s; set: %s" % (L["counts_shown"], L["set"]["sentence"]))
        entry = TRUTH["csv"][name]
        for site, se in sorted(entry["sites"].items(), key=lambda kv: int(kv[0])):
            df = self.app.ws.refined_lines_site(self.ids[name], int(site), CA)
            self.assertEqual(len(df), len(se["srcrow"]))
            want = dict((int(r), (p, m)) for r, p, m in zip(se["srcrow"], se["peak_y"], se["mid_x"]))
            wiped = np.array([want[int(r)][0] is None for r in df["SRCROW"]])
            found = df["found"].to_numpy(dtype=bool)
            py = np.array([np.nan if want[int(r)][0] is None else want[int(r)][0] for r in df["SRCROW"]])
            mx = np.array([np.nan if want[int(r)][1] is None else want[int(r)][1] for r in df["SRCROW"]])
            lost = int((~found & ~wiped).sum())
            self.assertLessEqual(lost, LOST_MAX, site)
            ok = found & ~wiped
            e = df["peak_y"].to_numpy(dtype=float)[ok] - py[ok]
            say("W01 site %s: peak y mean %+.2f median %.2f p95 %.2f max %.2f px; %d lost" % (
                site, e.mean(), np.median(np.abs(e)), np.percentile(np.abs(e), 95), np.abs(e).max(), lost))
            self.assertLessEqual(abs(float(e.mean())), MEAN_MAX)
            self.assertLessEqual(float(np.median(np.abs(e))), MEDIAN_MAX)
            self.assertLessEqual(float(np.percentile(np.abs(e), 95)), P95_MAX)
            self.assertLessEqual(float(np.abs(e).max()), WORST_MAX)
            ex = df["peak_x"].to_numpy(dtype=float)[ok] - mx[ok]
            ex = ex[~np.isnan(ex)]
            self.assertLessEqual(float(np.abs(ex).max()), X_MAX)
            self.assertLessEqual(float(np.median(np.abs(ex))), X_MEDIAN)

    def test_2_w03_says_opposite_with_the_score(self):
        """LOT10_W03 (its csv y runs against the image): the page says "opposite" for y, the score is the reason."""
        self.open_lines("LOT10_W03")
        L = self.propose()
        self.assertIsNotNone(L["direction"], L)
        self.assertEqual(L["direction"]["by"], "score")
        self.assertGreater(L["direction"]["sign_y"], 0)
        self.assertIn("opposite", L["direction_line"].lower())
        self.assertIn("score", L["direction_how"].lower())
        self.assertIn(CHECK, L["direction_how"])
        say("W03: %s | %s" % (L["direction_line"], L["direction_how"]))
        rec = self.app.ws.direction(self.ids["LOT10_W03"], CA)
        self.assertIsNotNone(rec)
        self.assertGreater(rec.sign_y, 0)

    def test_3_the_user_decides_and_it_is_kept_as_the_user(self):
        """The user's pick (Same | Opposite) is kept by `set_direction` as 'user'."""
        self.open_lines("LOT10_W01")
        self.propose()
        self.assertTrue(self.tab.act_place("set_direction", y="opposite"))
        self.idle()
        rec = self.app.ws.direction(self.ids["LOT10_W01"], CA)
        self.assertEqual(rec.by, "user")
        self.assertGreater(rec.sign_y, 0)
        self.assertEqual(self.L()["direction_buttons"][0], "opposite")
        self.assertTrue(self.tab.act_place("set_direction", y="same"))
        self.idle()
        self.assertLess(self.app.ws.direction(self.ids["LOT10_W01"], CA).sign_y, 0)

    def test_4_the_point_switch_is_no_job(self):
        """Best point Geometric centre: markers and list change with no job (nothing is found again), the stored set
        stays the same set; the position features, if kept, are marked stale."""
        from unittest import mock
        from semlab.ui import placing_jobs as pj
        name = "LOT10_W01"
        self.open_lines(name)
        rp0 = self.app.ws.refined_points(self.ids[name], CA)
        if rp0 is None or rp0.structure != "lines":
            self.refine_stored(name)
            rp0 = self.app.ws.refined_points(self.ids[name], CA)
        self.idle()
        L0 = self.L()
        self.assertEqual(L0["point"], "peak")
        ref0 = self.refined_markers()
        heavy = ("lines_build_job", "refine_build_job", "site_job", "lines_book_job")
        counts = dict((k, 0) for k in heavy)
        patches = []
        for k in heavy:
            orig = getattr(pj, k)

            def wrap(*a, _k=k, _o=orig, **kw):
                counts[_k] += 1
                return _o(*a, **kw)
            patches.append(mock.patch.object(pj, k, wrap))
        for p in patches:
            p.start()
        try:
            self.assertTrue(self.tab.act_place("set_point", point="centre"))
            self.idle()
        finally:
            for p in patches:
                p.stop()
        self.assertEqual(counts, dict((k, 0) for k in heavy))
        self.assertEqual(self.app.errors, [])
        L = self.L()
        self.assertEqual((L["point"], L["set"]["point"]), ("centre", "centre"))
        import numpy as np
        ref = self.refined_markers()
        self.assertFalse(np.allclose(ref0, ref, equal_nan=True))
        self.assertTrue(self.tab.place.pos_tree.get_children())
        rp = self.app.ws.refined_points(self.ids[name], CA)
        self.assertEqual(rp.point, "centre")
        self.assertEqual(rp.set_id, rp0.set_id)
        df = self.app.ws.refined_lines_site(self.ids[name], 1, CA)
        import numpy as np
        ok = df["found"].to_numpy(dtype=bool)
        self.assertTrue(np.allclose(df["used_y"].to_numpy(dtype=float)[ok], df["centre_y"].to_numpy(dtype=float)[ok]))
        pf = self.app.ws.position_features(self.ids[name], CA)
        say("centre: layers %s; features kept: %s" % (L["mean_line"].get("point"), None if pf is None else pf.stale))
        if pf is not None:
            self.assertTrue(pf.stale)
        # and back, the same way
        self.assertTrue(self.tab.act_place("set_point", point="peak"))
        self.idle()
        self.assertEqual(self.app.ws.refined_points(self.ids[name], CA).point, "peak")

    def test_5_rois_drawn_stored_and_proposed_to_a_second_csv(self):
        """A second csv is proposed the ROIs of the first and takes them on Use; "Use for other csv" copies them."""
        self.open_lines("LOT10_W01")
        self.keep_truth_rois("LOT10_W01")
        roi = self.app.ws.rois(self.ids["LOT10_W01"], CA)
        self.open_lines("LOT10_W02", check=None)
        L = self.L()
        self.assertEqual(L["proposal"]["state"], "proposed", L["proposal"])
        self.assertEqual(L["proposal"]["from"], "LOT10_W01")
        self.assertEqual(L["proposal_buttons"], [True, True])
        self.assertIsNone(self.app.ws.rois(self.ids["LOT10_W02"], CA))
        self.assertTrue(self.tab.act_place("use_proposed_rois"))
        self.idle()
        got = self.app.ws.rois(self.ids["LOT10_W02"], CA)
        self.assertEqual((got.roi_x, got.roi_y), (roi.roi_x, roi.roi_y))
        self.assertEqual(got.taken_from, "LOT10_W01")
        L = self.L()
        self.assertEqual((L["roi_x"], L["roi_y"]), (tuple(roi.roi_x), tuple(roi.roi_y)))
        self.assertEqual(L["proposal_buttons"], [False, False])
        self.assertEqual(len(L["boxes"]), 2)
        # copy to the third csv from the first
        self.open_lines("LOT10_W01", check=None)
        self.assertTrue(self.tab.act_place("copy_rois", names=["LOT10_W03"]))
        self.idle()
        c = self.app.ws.rois(self.ids["LOT10_W03"], CA)
        self.assertEqual((c.roi_x, c.roi_y, c.taken_from), (roi.roi_x, roi.roi_y, "LOT10_W01"))
        self.assertIn("LOT10_W03", self.L()["copy_words"])

    def test_6_grid_is_still_there(self):
        """The structure switch back to Grid brings the grid page (its list columns, the mean chart)."""
        self.open_lines("LOT10_W01", check=None)
        self.tab.act_place("set_structure", value="grid")
        self.idle()
        L = self.L()
        self.assertEqual(L["structure"], "grid")
        self.assertEqual(L["columns"], list(self.tab.place.LIST_GRID))
        self.tab.act_place("set_structure", value="lines")
        self.idle()
        self.assertEqual(self.L()["structure"], "lines")

    def test_9_rois_survive_a_reopened_workspace(self):
        """ROIs drawn and kept, the workspace closed and opened again: the page shows the same ROIs."""
        from semlab.ui.app import App
        name = "LOT10_W01"
        want = self.truth_rois(name)
        ws_path = os.path.join(self.tmp, "ws")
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
        self.open_lines(name, check=None)
        L = self.L()
        self.assertEqual((L["roi_x"], L["roi_y"]), want)
        self.assertEqual(len(L["boxes"]), 2)
        self.assertEqual(self.app.errors, [])


if __name__ == "__main__":
    unittest.main()
