"""W10-ui-lines-rest and W9-ui-tem-correlations on the `fsw` fixture (sample_data/fsw, truth.json "fsw", LOT10_W01 to _W03).

The Lines page: the column offsets' words under the counts (kept, and shown again after reopening), the Advanced row
(closed by default, fixed room, out-of-range values refused at the field, the smoothing to both jobs, the values in use
from the store), the count-mismatch path (red counts, nothing stored), the nm/px label whole, the position features
stale after a Best point switch. The Position features page: the csv's features and an image feature against TEM on
the same rows (qa's truth `fsw.tem`: the alignment in use on LOT10_W01 gives n 60, GLR_FSW_L0 r 0.782, the image at
the true points 0.909).

Numbered tests: they run in order and each leaves what the next one reads (own workspace, own App; D-18 cloaked).
"""
import os
import sys
import unittest
from unittest import mock

from tests.ui.test_placing_lines import CA, CHECK, TRUTH, LinesApp, say

NAME = "LOT10_W01"
TEM = TRUTH["tem"]
SIZES = ("1920x1080", "2048x1152")
HINT = "1 to 2 px helps on noisy images; 3 px and more costs accuracy"


def align_truth(ws, tem_id, did):
    """The product's own search on this csv, stored for the csv's check group (as tests/data/test_tem_by_row does)."""
    from semlab.data import add_local_coords, feature_points, position_grid, search_alignment
    tbl = ws.load_sem_dataset(did, carearea=CA)
    df, _ = add_local_coords(tbl.df)
    pts, grid = position_grid(feature_points(df, CHECK))
    tem = ws.tem_for(tem_id, dataset_id=did)
    res = search_alignment(pts, tem, grid, feature=CHECK)
    assert res.best is not None, res.messages
    facts = ws.collection_facts(ws.one_csv_collection(did), carearea=CA)
    key = [g.key for g in facts.groups if CHECK in g.features][0]
    ws.save_alignment(tem_id, did, key, res.best.spec, carearea=CA, feature=CHECK)
    return res.best.spec


def theme_px(n):
    from semlab.ui import theme
    return theme.px(n)


class LinesRestTest(LinesApp):
    def A(self):
        return self.L()["advanced"]

    def boxes(self, names):
        place = self.tab.place
        place.frame.update_idletasks()
        out = {}
        for n in names:
            w = getattr(place, n)
            out[n] = (w.winfo_rootx(), w.winfo_rooty(), w.winfo_width(), w.winfo_height(), bool(w.winfo_ismapped()))
        return out

    def size(self, size):
        from tests.ui.helpers import settle
        self.app.root.geometry(size)
        self.assertTrue(settle(self.app, rounds=1))

    def shot(self, name):
        """The page at 1920x1080 and 2048x1152 into $SEMLAB_CAPTURE_DIR when it is set (the cloaked window's own pixels)."""
        out = os.environ.get("SEMLAB_CAPTURE_DIR")
        if not out:
            return
        from semlab.ui import background as bg
        os.makedirs(out, exist_ok=True)
        for size in SIZES:
            self.size(size)
            bg.capture(self.app.root).save(os.path.join(out, "%s_%s.png" % (name, size)))

    def set_adv(self, key, text):
        ok = self.tab.act_place("set_advanced", key=key, text=text)
        self.idle(600)
        self.assertEqual(self.app.errors, [])
        return ok

    def refined(self):
        return self.app.ws.refined_points(self.ids[NAME], CA)

    # ------------------------------------------------------------------------------------------ a: the columns' words
    def test_1_the_columns_words_under_the_counts_are_kept(self):
        self.open_lines(NAME)
        self.keep_truth_rois(NAME)
        L = self.propose()
        words = L["columns_words"]
        say("columns words after Propose: %s" % words)
        self.assertTrue(words, L)
        self.assertIn("column", words.lower())
        fit = self.tab.place.lines_fit
        self.assertEqual(len(fit.columns), len(fit.sites))
        self.assertIn("line up", words)
        self.assertIn("%.1f" % max(c.largest for c in fit.columns), words)
        rp = self.refine_stored(NAME)
        L = self.L()
        self.assertEqual(L["columns_words"], words)
        cols = rp.lines["columns"]
        self.assertIsNotNone(cols)
        self.assertEqual(sorted(cols), sorted(int(s) for s in TRUTH["csv"][NAME]["sites"]))
        for s, c in cols.items():
            self.assertTrue(c["words"].startswith("Columns line up"), c)
            df = self.app.ws.refined_lines_site(self.ids[NAME], int(s), CA)
            self.assertEqual(df.attrs["columns"]["words"], c["words"])
        self.assertEqual(self.app.errors, [])

    # ------------------------------------------------------------------------------------------ b: the Advanced row
    def test_2_advanced_is_closed_has_a_fixed_room_and_refuses_what_is_out_of_range(self):
        # W10-ui-polish: the lower right is a switch between two views of the chart's whole cell, "csv positions" |
        # "Advanced": the chart is never squeezed, and nothing around it changes size when the view switches
        names = ["csv_host", "adv_cb", "adv_summary", "counts_label", "cols_label", "dir_label", "how_label",
                 "copy_label", "propose_btn", "pane_host", "words", "act_row", "side_sum"]
        self.tab.act_place("side", page="lines")
        self.idle()
        from semlab.plot import SHOWN_TOO_SMALL
        for size in SIZES:
            self.size(size)
            A = self.A()
            self.assertFalse(A["open"])
            self.assertEqual(A["shown"], [])
            self.assertIn("least match 0.5", A["summary"])
            closed = self.boxes(names + ["pos_plot"])
            place = self.tab.place
            lp = place.panes["lines"]
            asked = lp.winfo_reqheight()
            self.assertTrue(closed["pos_plot"][4], "the csv positions chart is shown while Advanced is closed")
            # W15: the picker, the check box and the sentence under the chart take their own rows of the cell; the chart has
            # the rest, whole
            ch = self.boxes(["pick_row", "lone_cb", "lone_label"])
            rows_h = sum(ch[k][3] for k in ch) + theme_px(2)
            self.assertEqual(closed["pos_plot"][2], closed["csv_host"][2], "the chart is not the cell's whole width")
            self.assertLessEqual(abs(closed["pos_plot"][3] + rows_h - closed["csv_host"][3]), theme_px(6),
                                 "the chart is not the cell's whole size less the picker rows")
            self.assertNotEqual(place.pos_plot.shown.what, SHOWN_TOO_SMALL, "Too small at %s: %s %s" % (
                size, tuple(place.pos_plot.shown), closed["pos_plot"]))
            say("%s: the chart's cell is %d x %d px, the pane asks %d, its host %d" % (
                size, closed["csv_host"][2], closed["csv_host"][3], asked, closed["pane_host"][3]))
            # the cell was 156 px at 1920x1080 (the old row minsize) and the plot in it about 55 px high
            self.assertGreaterEqual(closed["csv_host"][3], theme_px(160), "the chart's cell is squashed at %s" % size)
            if size == SIZES[0]:
                self.shot("lines_closed")
                self.size(size)
            self.assertTrue(self.tab.act_place("advanced", on=True))
            self.idle()
            A = self.A()
            self.assertTrue(A["open"])
            self.assertEqual(sorted(A["shown"]), sorted(["min_match", "min_amp", "centre_level", "x_pitch", "smooth_px"]))
            opened = self.boxes(names + ["adv_room", "pos_plot"])
            say("%s: the Lines pane asks %d px (host %d); chart cell %s; Advanced view %s" % (
                size, asked, opened["pane_host"][3], opened["csv_host"][2:4], opened["adv_room"][2:4]))
            self.assertEqual(lp.winfo_reqheight(), asked, "the pane asks more when Advanced opens")
            self.assertLessEqual(asked, opened["pane_host"][3], "the Lines pane asks more than its host has at %s" % size)
            for n in names:
                self.assertEqual(closed[n], opened[n], "%s moved when Advanced opened at %s" % (n, size))
            self.assertFalse(opened["pos_plot"][4], "the chart stays under the Advanced view")
            self.assertEqual(opened["adv_room"][:3], opened["csv_host"][:3], "the Advanced view is not the cell's width")
            self.assertEqual(opened["adv_room"][3], closed["pos_plot"][3], "the Advanced view is not the chart's size")
            self.assertLessEqual(place.adv_room.winfo_reqheight(), opened["adv_room"][3],
                                 "the Advanced fields are cut at %s" % size)
            self.assertEqual(A["hint"], HINT)
            if size == SIZES[0]:
                self.shot("lines_open")
                self.size(size)
            self.assertTrue(self.tab.act_place("advanced", on=False))
            self.idle()
            back = self.boxes(names + ["pos_plot"])
            self.assertEqual(back, closed, "the layout moved after Advanced was closed again at %s" % size)
            self.assertNotEqual(place.pos_plot.shown.what, SHOWN_TOO_SMALL, "Too small at %s" % size)
        self.assertTrue(self.tab.act_place("advanced", on=True))
        self.idle()
        # out of range: refused at the field, the range said, the value back, nothing runs, nothing stored
        set_id = self.refined().set_id
        for key, bad, want in (("min_match", "1.5", "0 to 0.99"), ("min_amp", "-1", "0 to 1"),
                               ("centre_level", "0.95", "0.02 to 0.9"), ("centre_level", "0.01", "0.02 to 0.9"),
                               ("smooth_px", "7", "0 to 6"), ("x_pitch", "2", "3 to"), ("x_pitch", "99999", "3 to"),
                               ("min_match", "abc", "0 to 0.99")):
            self.assertFalse(self.set_adv(key, bad), (key, bad))
            A = self.A()
            self.assertIn(want, A["message"], (key, bad, A["message"]))
            self.assertEqual(A["hint"], A["message"])
            self.assertEqual(A["fields"][key], {"min_match": "0.5", "min_amp": "0.3", "centre_level": "0.15",
                                                 "x_pitch": "", "smooth_px": ""}[key])
            self.assertIsNone(A["values"][key])
            self.assertEqual(self.st()["place"]["running"], {})
            say("refused %s %s: %s" % (key, bad, A["message"]))
        self.assertEqual(self.refined().set_id, set_id)
        self.assertTrue(self.set_adv("min_match", "0.5"))
        self.assertEqual(self.A()["message"], "")
        self.assertEqual(self.A()["hint"], HINT)

    # ------------------------------------------------------------------------------------------ W10-ui-polish: whole
    def sentence_labels(self):
        """Every sentence of the Lines page: (name, label) of the CutLabels that carry words, mapped."""
        place = self.tab.place
        names = ["counts_label", "cols_label", "dir_label", "how_label", "copy_label", "adv_summary", "adv_hint",
                 "words", "stored_label"]
        out = [(n, getattr(place, n)) for n in names]
        out += [("roi_label_" + k, v) for k, v in sorted(place.roi_label.items())]
        return out

    def measure(self, size, state):
        """Each sentence against its widget's width: the lines it shows fit the label, and it shows all it says."""
        from tkinter import font as tkfont
        bad = []
        for name, lab in self.sentence_labels():
            whole = lab.whole_text
            if not whole or not lab.winfo_ismapped():
                continue
            font = tkfont.nametofont(str(lab.cget("font")) or "TkDefaultFont")
            room = lab.winfo_width() - 4
            lines = lab.shown_text().split("\n")
            wide = max(font.measure(x) for x in lines)
            say("%s %s %s: %d of %d px, %d line(s): %r" % (size, state, name, wide, room, len(lines), whole[:70]))
            if lab.is_cut():
                bad.append("%s is cut at %s (%s): %r shows %r" % (name, size, state, whole, lab.shown_text()))
            if wide > room:
                bad.append("%s is %d px of %d at %s (%s)" % (name, wide, room, size, state))
        self.assertEqual(bad, [])

    def test_2b_every_sentence_of_the_lines_page_is_whole_at_both_sizes(self):
        place = self.tab.place
        self.tab.act_place("side", page="lines")
        self.idle()
        for size in SIZES:
            self.size(size)
            self.assertTrue(self.tab.act_place("advanced", on=True))
            self.idle()
            self.assertTrue(self.L()["counts_shown"] and self.L()["direction_how"], self.L())
            self.measure(size, "the set kept")
            # the words that come and go: the copy's, a refusal at the field, the roi note, the proposal
            for words in ("The ROIs went to LOT10_W02, LOT10_W03.", "No other csv of the project has care area LE500.",
                          "Proposed from LOT10_W02 (same image size)"):
                place.copy_words = words
                place._lines_shown()
                self.idle()
                self.measure(size, "copy words")
            place.copy_words = ""
            for key, bad in (("x_pitch", "99999"), ("centre_level", "0.95"), ("smooth_px", "7")):
                self.assertFalse(self.set_adv(key, bad))
                self.measure(size, "refused " + key)
            self.assertTrue(self.set_adv("smooth_px", ""))
            self.assertEqual(self.A()["hint"], HINT)
            self.measure(size, "hint")
            self.assertTrue(self.tab.act_place("advanced", on=False))
            self.idle()
            self.measure(size, "closed")

    def test_3_the_constants_act_and_are_kept(self):
        base = self.L()["set"]
        self.assertTrue(self.set_adv("min_match", "0.95"))
        L = self.L()
        say("least match 0.95: %d of %d lines not found (was %d); %s" % (
            L["set"]["not_found"], L["set"]["n"], base["not_found"], L["set"]["sentence"][-200:]))
        self.assertGreater(L["set"]["not_found"], base["not_found"] + 100)
        self.assertIn("0.95", L["set"]["sentence"])
        rp = self.refined()
        self.assertAlmostEqual(rp.lines["min_match"], 0.95)
        self.assertGreater(rp.lines["n_under_match"], 100)
        self.assertEqual(self.A()["values"]["min_match"], 0.95)
        self.assertIn("least match 0.95", self.A()["summary"])
        self.assertTrue(self.set_adv("min_match", ""))
        self.assertEqual(self.L()["set"]["not_found"], base["not_found"])
        # the centre's level moves the centre only
        peak0 = self.app.ws.refined_lines_site(self.ids[NAME], 1, CA)
        self.assertTrue(self.set_adv("centre_level", "0.5"))
        rp = self.refined()
        self.assertAlmostEqual(rp.lines["centre_level"], 0.5)
        peak1 = self.app.ws.refined_lines_site(self.ids[NAME], 1, CA)
        import numpy as np
        ok = peak0["found"].to_numpy(dtype=bool) & peak1["found"].to_numpy(dtype=bool)
        self.assertTrue(np.allclose(peak0["peak_y"].to_numpy(dtype=float)[ok], peak1["peak_y"].to_numpy(dtype=float)[ok]))
        self.assertFalse(np.allclose(peak0["centre_y"].to_numpy(dtype=float)[ok],
                                     peak1["centre_y"].to_numpy(dtype=float)[ok]))
        self.assertTrue(self.set_adv("centre_level", ""))
        self.assertTrue(self.set_adv("min_amp", "0.6"))
        self.assertAlmostEqual(self.refined().lines["min_amp"], 0.6)
        self.assertTrue(self.set_adv("min_amp", ""))
        self.assertEqual(self.L()["set"]["not_found"], base["not_found"])

    def test_4_the_smoothing_goes_to_both_jobs_and_the_pitch_can_be_typed(self):
        from semlab.ui import placing_jobs as pj
        seen = {"lines": [], "refine": []}
        real_l, real_r = pj.lines_build_job, pj.refine_build_job

        def lines_job(*a, **kw):                       # the request the job built: what it carries
            job = real_l(*a, **kw)
            seen["lines"].append({"smooth_px": job.smooth_px, "x_pitch": job.x_pitch})
            return job

        def refine_job(*a, **kw):
            job = real_r(*a, **kw)
            seen["refine"].append({"smooth_px": job.smooth_px})
            return job
        with mock.patch.object(pj, "lines_build_job", lines_job), mock.patch.object(pj, "refine_build_job",
                                                                                    refine_job):
            self.assertTrue(self.set_adv("smooth_px", "1.5"))
            P = self.st()["place"]
            say("smoothing 1.5: counts %r; fit words %r; message %r; running %s" % (
                self.L()["counts_shown"], P["fit_words"], P["message"], P["running"]))
            self.assertEqual([k.get("smooth_px") for k in seen["lines"]], [1.5])
            self.assertEqual([k.get("smooth_px") for k in seen["refine"]], [1.5])
            rp = self.refined()
            self.assertAlmostEqual(rp.lines["smooth_px"], 1.5)
            self.assertIn("smoothing 1.5 px", self.A()["summary"])
            self.assertTrue(self.L()["counts_ok"], self.L()["counts_shown"])
            found = self.A()["pitch_used"]
            self.assertIsNotNone(found)
            typed = round(found, 1)
            seen["lines"], seen["refine"] = [], []
            self.assertTrue(self.set_adv("x_pitch", str(typed)))
            self.assertEqual([k.get("x_pitch") for k in seen["lines"]], [typed])
            self.assertAlmostEqual(self.refined().lines["x_pitch"], typed)
            self.assertIn("x pitch %g px (typed)" % typed, self.A()["summary"])
            say("x pitch found %.2f px, typed %s: %s; counts %s" % (found, typed, self.L()["set"]["sentence"][:60],
                                                                     self.L()["counts_shown"]))
            seen["lines"] = []
            self.assertTrue(self.set_adv("x_pitch", ""))
            self.assertEqual([k.get("x_pitch") for k in seen["lines"]], [None])
        self.assertEqual(self.L()["advanced"]["fields"]["x_pitch"], "")
        self.assertTrue(self.set_adv("smooth_px", ""))                 # the later tests read the defaults
        self.assertIsNone(self.refined().lines["smooth_px"] or None)

    # ------------------------------------------------------------------------------------------ e: counts that disagree
    def test_5_a_count_that_does_not_hold_is_red_and_nothing_is_stored(self):
        """LOT10_W02 with a y ROI that holds half of its lines: the csv's 30 rows against fewer lines found."""
        name = "LOT10_W02"
        did = self.ids[name]
        self.open_lines(name)
        rx, ry = self.truth_rois(name)
        self.assertTrue(self.tab.act_place("set_lines_roi", which="x", box=rx))
        self.idle()
        half = (ry[0], ry[1], ry[2], ry[1] + (ry[3] - ry[1]) // 2)
        self.assertTrue(self.tab.act_place("set_lines_roi", which="y", box=half))
        self.idle()
        self.assertIsNone(self.app.ws.direction(did, CA))
        L = self.propose()
        say("count mismatch: %s | %s" % (L["counts_shown"], self.tab.place.fit_words.whole_text))
        # W15-ui-free-counts: fewer lines found than the csv has rows: the page does not refuse, it says so, waits for
        # "Use anyway", and keeps nothing meanwhile
        F = self.tab.place.found_state()
        say("count mismatch: %s | %s | %s" % (L["counts_shown"], F["words"], F["note"]))
        self.assertFalse(L["fit"]["placed_all"])
        self.assertTrue(F["pending"], F)
        self.assertTrue(F["anyway"], F)
        self.assertTrue(F["words"], F)
        for size in SIZES:
            self.size(size)
            self.measure(size, "counts that do not hold")
        self.assertIsNone(self.tab.place.fit)                        # nothing adopted yet
        self.assertIsNone(self.app.ws.direction(did, CA))            # no direction kept
        self.assertIsNone(self.app.ws.placement(did, CA))            # no placement
        self.assertIsNone(self.app.ws.refined_points(did, CA))
        self.assertEqual(self.app.errors, [])
        # go on with what was found
        self.assertTrue(self.tab.place.act_use_anyway())
        self.idle()
        self.assertFalse(self.tab.place.found_state()["pending"])
        self.assertIsNotNone(self.tab.place.fit)
        # the whole ROI holds again: the counts agree
        self.assertTrue(self.tab.act_place("set_lines_roi", which="y", box=ry))
        self.idle()
        L = self.propose()
        self.assertTrue(L["fit"]["placed_all"], L["counts_shown"])
        self.assertFalse(self.tab.place.found_state()["pending"])

    # ------------------------------------------------------------------------------------------ c: the nm/px label
    def test_6_the_pixel_size_label_is_whole_at_every_size(self):
        self.open_lines(NAME, check=None)
        app = self.app
        for size in ("1920x1080", "2048x1152", "1280x775"):
            app.root.geometry(size)
            from tests.ui.helpers import settle
            self.assertTrue(settle(app, rounds=1))
            for typed in (None, "0.8"):
                self.tab.act_place("set_pixel", text=typed or "")
                self.idle()
                ps = self.st()["place"]
                src = ps["pixel_src"]
                say("%s nm/px label %r of %r, width %d px" % (size, src["shown"], src["whole"], src["width"]))
                self.assertFalse(src["cut"], (size, src))
                self.assertTrue(src["whole"].startswith("nm/px"), src)
        self.tab.act_place("set_pixel", text="")
        self.idle()

    # ------------------------------------------------------------------------------------------ d: stale after a point
    def features_kept(self):
        """The precondition of the stale test: an accepted placement score and one image feature kept."""
        tab, ws, did = self.tab, self.app.ws, self.ids[NAME]
        self.open_lines(NAME)
        self.assertTrue(tab.act_place("score"))
        self.idle(300)
        ps = self.st()["place"]
        self.assertIsNotNone(ps["score"], ps["score_words"])
        self.assertTrue(tab.act_place("accept"))
        self.idle()
        self.assertTrue(ws.placement_accepted(did, CA).accepted, self.st()["place"]["proof_words"])
        tab.test_action("set_page", page="posfeat")
        self.idle()
        tab.act_posfeat("set_carearea", ca=CA)
        self.idle()
        pf = self.st()["posfeat"]
        self.assertIsNotNone(pf["mean"], pf["mean_error"])
        ox, oy = pf["mean"]["origin"]
        w, h = pf["mean"]["size"]
        # a small ROI on the line at its refined peak point (9 x 1 px along the line) and, as the reference, the ground
        # of the same gap 10 px above it (29 x 2 px, the patch's top rows): the feature is the line less its ground
        self.assertTrue(tab.act_posfeat("add_roi", name="strip", box=(ox - 4, oy, ox + 5, oy + 1)),
                        self.st()["posfeat"]["roi_words"])
        self.assertTrue(tab.act_posfeat("add_roi", name="ground", box=(ox - 14, 0, ox + 15, 2)),
                        self.st()["posfeat"]["roi_words"])
        tab.act_posfeat("reference", name="ground")
        tab.act_posfeat("set_norm", norm="ref_sub")
        self.assertTrue(tab.act_posfeat("keep_rois"))
        self.idle()
        tab.act_posfeat("set_channels", channels=[pf["mean"]["channel"]])
        self.assertTrue(tab.act_posfeat("compute"), self.st()["posfeat"]["why_not"])
        self.idle(300)
        self.assertEqual(self.app.errors, [])
        kept = ws.position_features(did, CA)
        self.assertTrue(kept, kept.stale if kept is not None else "none kept")
        self.assertGreaterEqual(len(kept.columns), 1)
        return kept

    def test_7_the_features_are_stale_in_their_page_after_a_best_point_switch(self):
        ws, did, tab = self.app.ws, self.ids[NAME], self.tab
        kept = self.features_kept()
        self.assertEqual(kept.refined_point, "peak")
        before = self.st()["posfeat"]
        self.assertFalse((before["kept"] or {}).get("stale"), before["kept"])
        # on the Place page: Best point Geometric centre
        tab.test_action("set_page", page="place")
        self.idle()
        self.assertTrue(tab.act_place("set_point", point="centre"))
        self.idle()
        self.assertEqual(self.app.errors, [])
        self.assertTrue(ws.position_features(did, CA).stale)
        tab.test_action("set_page", page="posfeat")
        self.idle()
        pf = self.st()["posfeat"]
        say("after the switch, Position features says: %s" % pf["kept_words"])
        self.assertTrue(pf["kept"]["stale"], pf["kept"])
        self.assertIn("no longer hold", pf["kept_words"])
        self.assertIn(pf["kept"]["stale"][:30], pf["kept_words"])
        # the reason names the point: put back, they hold again
        tab.test_action("set_page", page="place")
        self.idle()
        self.assertTrue(tab.act_place("set_point", point="peak"))
        self.idle()
        tab.test_action("set_page", page="posfeat")
        self.idle()
        pf = self.st()["posfeat"]
        self.assertFalse(pf["kept"]["stale"], pf["kept"])
        self.assertNotIn("no longer hold", pf["kept_words"])


    # ------------------------------------------------------------------------------------------ W9: against TEM
    def P(self):
        return self.st()["posfeat"]

    def test_8a_the_reference_row_and_an_image_feature_against_tem_on_the_same_rows(self):
        app, ws, tab = self.app, self.app.ws, self.tab
        reg = app.tab("registry")
        app.select_tab("registry")
        self.assertTrue(reg.test_action("create_tem_dataset", name="with_dataset.csv", dataset_name="tem_ds"))
        self.idle()
        did = self.ids[NAME]
        tid = int(ws.tem_datasets()["id"].iloc[0])
        align_truth(ws, tid, did)
        s = ws.tem_by_row(tid, did, CA)
        num = TEM["by_csv"][NAME]["numbers"]
        self.assertEqual(s.attrs["n"], num["n"])
        app.set_context(sem_dataset=NAME, tem_dataset="tem_ds", carearea=CA)
        self.idle()
        app.select_tab("imgfeat")
        tab.test_action("set_page", page="posfeat")
        self.idle()
        tab.act_posfeat("table", page="tem")
        self.idle(300)
        self.assertEqual(self.app.errors, [])
        T = self.P()["tem"]
        say("TEM page words: %s" % T["words"])
        for row in T["rows"]:
            say("  %s" % (row,))
        self.assertEqual(T["n"], num["n"])
        self.assertIn("n = %d positions with TEM" % num["n"], T["words"])
        self.assertEqual(T["sentence"], "A screen, not a proof: an ROI chosen by this number is judged by the Model "
                                        "tab's validation (LOWO, LODO, LOFO).")
        self.assertTrue(T["shown"])
        nums = dict((r[0], r) for r in T["numbers"])
        self.assertEqual(T["refs"][0], CHECK)                             # the check feature first (not alphabetical)
        self.assertEqual(T["check"], CHECK)
        self.assertIn(CHECK, T["refs"])
        ref = nums[CHECK]
        self.assertEqual(ref[1], "csv (check feature)")                   # marked as the check feature
        for r in T["numbers"]:
            if r[0] in T["refs"][1:]:
                self.assertEqual(r[1], "csv (reference)", r)
        order = [r[0] for r in T["numbers"]]
        self.assertEqual(order[:len(T["refs"])], T["refs"])               # the csv's features, then the image features
        self.assertEqual(order[len(T["refs"]):], sorted(T["img"], key=lambda c: -abs(nums[c][2])))
        self.assertNotEqual(T["refs"], sorted(T["refs"]), "the fixture does not test the order")
        self.assertAlmostEqual(ref[2], num["r_gl"], delta=0.02)
        self.assertEqual(ref[3], num["n"])
        img = [nums[c] for c in T["img"]]
        self.assertTrue(img)
        for r in img:
            self.assertEqual(r[3], num["n"], r)                            # one n for the table
            self.assertIn("peak top", r[1])
        best = max(img, key=lambda r: r[2])
        say("reference %s r %.3f (truth %.3f), n %d; best image feature %s r %.3f (truth at the true points %.3f), "
            "read at %s; chance %.3f" % (CHECK, ref[2], num["r_gl"], ref[3], best[0], best[2], num["r_image_true"],
                                         best[1], ref[4]))
        self.assertGreater(best[2], ref[2])
        self.assertGreater(ref[4], 0.0)
        # the same rows as the truth's
        rows = ws.tem_common_rows(tid, did, [CHECK] + list(T["img"]), CA)
        self.assertEqual(sorted(rows.rows.index.tolist()), sorted(num["srcrow"]))
        self.shot("posfeat_tem")

    def test_8aa_against_tem_follows_the_rows_condition_of_the_scope(self):
        """W14-ui-follow-ups A (D-48): the table reads the scope's Rows under `where=`; its head line says the condition and
        the one n; the condition that keeps nothing, and a column the csv lacks, show the data layer's sentence; every row
        again gives the table of before."""
        app, ws, tab = self.app, self.app.ws, self.tab
        did = self.ids[NAME]
        tid = int(ws.tem_datasets()["id"].iloc[0])
        all_n = self.P()["tem"]["n"]
        self.assertIn("Rows: all rows of the care area; n = %d" % all_n, self.P()["tem"]["words"])
        sites = sorted(int(s) for s in TRUTH["csv"][NAME]["sites"])
        keep = [str(sites[0])]                 # the fixture has two sites: one is the half of the rows
        app.set_context(where={"SITE": keep})
        self.idle(300)
        self.assertEqual(app.errors, [])
        T = self.P()["tem"]
        self.assertEqual(T["where"], {"SITE": keep})
        want = ws.tem_common_rows(tid, did, [CHECK] + list(T["img"]), CA, where={"SITE": keep})
        say("Rows SITE in %s: n %d (all rows %d); words %r" % (keep, T["n"], all_n, T["words"]))
        self.assertEqual(T["n"], want.n)
        self.assertLess(T["n"], all_n)
        self.assertEqual(T["head"], "Rows: SITE = %s; n = %d" % (", ".join(keep), want.n))
        self.assertTrue(T["words"].startswith(T["head"]), T["words"])
        self.assertTrue(all(r[3] in (want.n, "-") for r in T["rows"]), T["rows"])      # the one n of the table
        # the line is one fixed line: cut, the whole text in the tooltip
        self.assertEqual(self.P()["tem_words"], T["words"])
        self.shot("posfeat_tem_rows_condition")
        # a condition that keeps no row: the data layer's sentence, as it is
        app.set_context(where={"SITE": ["no-such-site"]})
        self.idle(300)
        self.shot("posfeat_tem_rows_keeps_none")
        P = self.P()
        say("a condition that keeps nothing: %r" % P["tem_words"])
        self.assertTrue(P["tem_words"], P)
        self.assertNotIn("Not read", P["tem_words"])
        self.assertEqual(app.errors, [])
        # W14-ui-small-fixes: the empty table says what is the case (not "Choose a TEM"), in a fixed slot, cut, whole in its tip
        from semlab.ui import posfeat_jobs as fj
        self.assertEqual(P["tem_empty"], fj.EMPTY_NO_ROW)
        self.assertIn('change or clear "Rows"', P["tem_empty"])
        self.assertNotIn("Choose a TEM", P["tem_empty"])
        self.assertNotIn("Choose a TEM", P["tem_empty_shown"])
        say("keeps no row: empty text %r, drawn %r" % (P["tem_empty"], P["tem_empty_shown"]))
        tbl = tab.posfeat.tem_table
        cut = P["tem_empty_shown"] != P["tem_empty"]
        if cut:
            self.assertTrue(P["tem_empty_shown"].endswith("\u2026"), P["tem_empty_shown"])
        from semlab.ui.tabs.posfeat_page import cell_tip
        tip = cell_tip(tbl, type("E", (), {"x": 5, "y": 5})())
        self.assertEqual(tip, P["tem_empty"] if cut else None)
        # a text longer than the slot (another reason's sentence) is cut with an ellipsis, whole in the tip
        long = "No row has every column; " * 8
        tbl.set_empty_text(long)
        P = self.P()
        self.assertNotEqual(P["tem_empty_shown"], long)
        self.assertTrue(P["tem_empty_shown"].endswith("\u2026"), P["tem_empty_shown"])
        self.assertEqual(P["tem_empty"], long)
        self.assertEqual(cell_tip(tbl, type("E", (), {"x": 5, "y": 5})()), long)
        tbl.set_empty_text(fj.EMPTY_NO_ROW)
        # a column the csv lacks: its own words
        app.set_context(where={"NO_SUCH_COLUMN": ["1"]})
        self.idle(300)
        P = self.P()
        say("a column the csv lacks: empty text %r" % P["tem_empty"])
        self.assertEqual(P["tem_empty"], fj.EMPTY_NO_COLUMN)
        # every row again: the table of before
        app.set_context(where={})
        self.idle(300)
        T = self.P()["tem"]
        self.assertEqual(T["n"], all_n)
        self.assertEqual(T["where"], {})
        self.assertIn("Rows: all rows of the care area; n = %d" % all_n, T["words"])
        self.assertEqual(app.errors, [])

    def test_8ab_the_empty_text_of_each_state(self):
        """W14-ui-small-fixes: no TEM chosen keeps its words; a condition that keeps no row and a column the csv lacks say so
        and to change or clear Rows; the other reasons (no alignment, the TEM of another csv, no row with every column)
        are the job's own `meta["reason"]`; each text fits one fixed line cut by the table, the whole in its tip."""
        from semlab.data import DataError, WorkspaceError
        from semlab.ui import posfeat_jobs as fj
        where = {"SITE": ["1"]}
        self.assertEqual(fj.tem_empty_text(None), "Choose a TEM in the data scope: the features against it come here")
        self.assertEqual(fj.tem_empty_text(None, exc=WorkspaceError("x"), where=where), fj.EMPTY_NO_TEM)
        self.assertEqual(fj.tem_empty_text(3, exc=WorkspaceError("x"), where=where), fj.EMPTY_NO_ROW)
        self.assertEqual(fj.tem_empty_text(3, exc=DataError("x"), where=where), fj.EMPTY_NO_COLUMN)
        self.assertEqual(fj.tem_empty_text(3, exc=DataError("boom"), where={}), "Not read: boom")
        for why in ("No alignment is in use for this csv (Alignment tab).", "The TEM dataset has no value for this csv.",
                    "No row has a value in every column."):
            self.assertEqual(fj.tem_empty_text(3, meta={"n": 0, "reason": why}), why)
        self.assertEqual(fj.tem_empty_text(3, meta={"n": 5, "reason": ""}), fj.EMPTY_NO_TEM)
        for t in (fj.EMPTY_NO_ROW, fj.EMPTY_NO_COLUMN):
            self.assertIn('"Rows"', t)
            self.assertNotIn("Choose a TEM", t)

    def test_8b_with_no_tem_chosen_the_column_says_why(self):
        app, tab = self.app, self.tab
        app.state.set(tem_dataset=None)
        self.idle()
        tab.act_posfeat("table", page="tem")
        self.idle(300)
        T = self.P()["tem"]
        say("no TEM chosen: words %r; rows %s" % (T["words"], T["rows"][:2]))
        self.assertIsNone(self.P()["tem_chosen"])
        self.assertEqual(T["n"], 0)
        self.assertIn("No TEM is chosen", T["reason"])
        self.assertIn("No TEM is chosen", T["words"])
        self.assertTrue(T["rows"])
        for r in T["rows"]:
            self.assertEqual(r[2], "no TEM chosen", r)
        self.assertEqual(T["sentence"][:16], "A screen, not a ")

    # ------------------------------------------------------------------------------------------ reopened
    def test_9_a_reopened_workspace_shows_the_column_words_and_the_values_in_use(self):
        from semlab.ui.app import App
        self.app.state.set(tem_dataset=None)
        self.tab.test_action("set_page", page="place")
        self.idle()
        self.open_lines(NAME)
        self.assertTrue(self.tab.act_place("advanced", on=True))
        self.assertTrue(self.set_adv("min_amp", "0.2"))
        self.assertTrue(self.set_adv("smooth_px", "2"))
        # W10-ui-polish: a pitch typed by hand comes back in its field (the store keeps it: LINES_ARGS "x_pitch")
        found = self.A()["pitch_used"]
        typed = round(found, 1)
        self.assertTrue(self.set_adv("x_pitch", str(typed)))
        self.assertAlmostEqual(self.refined().lines["x_pitch"], typed)
        L0 = self.L()
        want = {"words": L0["columns_words"], "values": dict(L0["advanced"]["values"]),
                "fields": dict(L0["advanced"]["fields"]), "pitch": L0["advanced"]["pitch_used"],
                "kept": self.refined().lines["columns"]}
        self.assertTrue(want["words"])
        self.assertEqual((want["values"]["min_amp"], want["values"]["smooth_px"]), (0.2, 2.0))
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
        self.open_lines(NAME, check=None)
        L = self.L()
        say("reopened: columns %r; advanced %s; set %s; kept %s" % (
            L["columns_words"], L["advanced"]["summary"], L["set"] and L["set"]["stored"],
            self.app.ws.refined_points(self.ids[NAME], CA) is not None))
        self.assertEqual(L["columns_words"], want["words"])
        A = L["advanced"]
        self.assertEqual(A["values"], want["values"])
        self.assertEqual(A["fields"], want["fields"])
        self.assertAlmostEqual(A["pitch_used"], want["pitch"], places=6)
        self.assertIn("smoothing 2 px", A["summary"])
        self.assertIn("least height 0.2", A["summary"])
        self.assertEqual(A["args_kept"]["smooth_px"], 2.0)
        self.assertEqual(A["values"]["x_pitch"], typed)
        self.assertEqual(A["fields"]["x_pitch"], "%g" % typed, "the typed pitch is not in its field on reopening")
        self.assertIn("x pitch %g px (typed)" % typed, A["summary"])
        # a pitch left to be found stays empty on reopening, and the summary says the pitch found
        self.assertTrue(self.tab.act_place("advanced", on=True))
        self.assertTrue(self.set_adv("x_pitch", ""))
        self.assertIsNone(self.refined().lines["x_pitch"])
        A = self.L()["advanced"]
        self.assertEqual(A["fields"]["x_pitch"], "")
        self.assertIn("(found)", A["summary"])
        self.assertEqual(self.app.errors, [])


class CheckFeatureTest(unittest.TestCase):
    """W10-ui-polish: the check feature heads the reference rows, whichever record names it (no window)."""
    FEATS = ["GLR_BSW_L0", "GLR_FSW_L0", "GLR_HGT_L0", "GLR_TCD_L0", "CD_X"]

    def ws(self, proof=None, direction=None, aligned=()):
        import pandas as pd
        ws = mock.Mock()
        ws.placement_proof.return_value = None if proof is None else mock.Mock(check=proof)
        ws.direction.return_value = None if direction is None else mock.Mock(check=direction)
        ws.alignment_rows.return_value = pd.DataFrame({"feature": list(aligned)})
        return ws

    def refs(self, ws, tem_id=7):
        from semlab.ui import posfeat_jobs as fj
        with mock.patch("semlab.ui.placing_jobs.csv_features", return_value=list(self.FEATS)):
            return fj.reference_features(ws, 1, "LE500", tem_id), fj.check_feature(ws, 1, "LE500", tem_id)

    def test_the_check_feature_is_first_and_the_rest_keep_the_csv_order(self):
        for kw, want in (({"proof": "GLR_HGT_L0"}, "GLR_HGT_L0"), ({"direction": "GLR_TCD_L0"}, "GLR_TCD_L0"),
                         ({"aligned": ["", "GLR_FSW_L0"]}, "GLR_FSW_L0"),
                         ({"proof": "GLR_HGT_L0", "direction": "GLR_TCD_L0"}, "GLR_TCD_L0"),
                         ({"proof": "GLR_HGT_L0", "direction": "GLR_TCD_L0", "aligned": ["GLR_FSW_L0"]}, "GLR_FSW_L0")):
            refs, check = self.refs(self.ws(**kw))
            self.assertEqual(check, want, kw)
            self.assertEqual(refs[0], want, kw)
            self.assertEqual(refs[1:], [f for f in self.FEATS[:4] if f != want], kw)      # no CD_X: not a GL column
            self.assertEqual(len(refs), 4)

    def test_without_a_record_no_row_is_marked_and_the_order_is_the_csv(self):
        refs, check = self.refs(self.ws())
        self.assertEqual(check, "")
        self.assertEqual(refs, self.FEATS[:4])
        refs, check = self.refs(self.ws(aligned=["GLR_FSW_L0"]), tem_id=None)       # no TEM chosen: no alignment to ask
        self.assertEqual(check, "")

    def test_the_rows_job_marks_the_check_feature_and_puts_the_image_features_last(self):
        from semlab.ui import posfeat_jobs as fj
        meta = {"refs": ["GLR_FSW_L0", "GLR_BSW_L0"], "check": "GLR_FSW_L0", "img": ["IMG_a", "IMG_b"], "point": "peak top",
                "reason": "", "n": 5, "spread": {}}
        out = fj.tem_rows_job(None, meta, None)
        self.assertEqual([r[0] for r in out["rows"]], ["GLR_FSW_L0", "GLR_BSW_L0", "IMG_a", "IMG_b"])
        self.assertEqual([r[1] for r in out["rows"]], ["csv (check feature)", "csv (reference)", "image, peak top",
                                                       "image, peak top"])


if __name__ == "__main__":
    unittest.main()
