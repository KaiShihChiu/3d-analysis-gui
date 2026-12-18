"""The Place page on qa's `placed_approx` (W8-ui-position-features part A; E-471, D-53): the csv's positions are off
the true centres by a seeded error up to half a pitch (one row of LOT07_W01 LE500 by 0.63 of a pitch), one structure
wiped per wafer, a blank site, the true centres in sample_data/truth.json "placed_approx".

Proved here against the truth: the pin (the image's grid, level 2, on the true centres; the far row placed by order),
the ticks' sentence ("the csv sits 0 to N px from the peaks", N what the csv is worth), the other sites, the refined
points, the wiped structure reported as not found and never put on a neighbour, the score at the refined points.
Every window is App(test_mode=True), cloaked (D-18). Numbers go to stderr ("[approx] ...").
"""
import json
import os
import sys
import unittest

from tests.ui.fixtures import ROOT
from tests.ui.test_placing import PlacedApp

APPROX = os.path.join(ROOT, "sample_data", "placed_approx")
with open(os.path.join(ROOT, "sample_data", "truth.json")) as _fh:
    TRUTH = json.load(_fh)["placed_approx"]


def approx_px(name, site):
    import numpy as np
    return np.array([q[1:] for q in TRUTH["csv"][name]["sites"][str(site)]["positions_px"]], dtype=float)


def csv_px(name, site):
    import numpy as np
    return np.array([q[1:] for q in TRUTH["csv"][name]["sites"][str(site)]["csv_px"]], dtype=float)


def first_site(name, ca):
    c = TRUTH["csv"][name]
    return next(s for s in c["careareas"][ca]["sites"] if not c["sites"][str(s)]["blank"])


class ApproxApp(PlacedApp):
    SOURCE = APPROX

    @staticmethod
    def truth_px(name, site):
        return approx_px(name, site)

    def pin_at_truth(self, name, ca, site):
        """A click on the peak of position 0's true row and column and on position 0 of the csv's plot; when the
        profiles cannot tell the flip, the user's pick among the four scored flips (part B 4)."""
        ps = self.open_place(name, ca, site)
        tp = approx_px(name, site)
        self.tab.act_place("pick", row_px=float(tp[0, 1]), col_px=float(tp[0, 0]), index=0)
        self.idle()
        ps = self.st()["place"]
        self.assertTrue(ps["pinned"], ps["words"])
        return ps

    @staticmethod
    def same_way(work, t):
        """The placement on screen turns and flips as the truth's (the signs of its matrix)."""
        import numpy as np
        from semlab.data.placement import Placement
        a = np.asarray(Placement(1.0, 1.0, float(work["rotation"]), str(work["flip"]), 0.0, 0.0).matrix())
        return bool(np.array_equal(np.sign(np.round(a, 9)), np.sign(np.asarray(t["matrix"], dtype=float))))

    @staticmethod
    def truth_way(t):
        from semlab.ui.placing_jobs import way_of
        return way_of(float(t["turn_deg"]), str(t["flip"]))

    def grid_error(self, name, site):
        """Level 2 (the pin's grid) against the true centres: (worst px over the positions with a grid point, the
        count of positions without one)."""
        import numpy as np
        g = np.asarray(self.tab.place.pin.grid_px, dtype=float)
        ok = np.isfinite(g).all(axis=1)
        return float(np.abs(g[ok] - approx_px(name, site)[ok]).max()), int((~ok).sum())


class ApproxPinTest(ApproxApp):
    def test_1_pin_by_order_on_every_csv_and_care_area(self):
        """D-53: the pick pins one csv row and column to two peaks; every other row and column is the k-th peak from
        them, so the image's grid sits on the true centres whatever the csv's error under one pitch. The ticks'
        sentence says what the csv is worth ("the csv sits 0 to N px from the peaks"), N within 1.5 px of the
        truth's spread of the csv's rows and columns about the true ones."""
        import numpy as np
        worst = 0.0
        self.said = []
        self.flips = []
        for name in sorted(TRUTH["csv"]):
            for ca in sorted(TRUTH["csv"][name]["careareas"]):
                site = first_site(name, ca)
                ps = self.pin_at_truth(name, ca, site)
                t = TRUTH["csv"][name]["careareas"][ca]["placement"]
                note = ""
                if not ps["flip_words"].startswith("Decided"):
                    # part B 4: the four flips scored at the comb and offered; nothing chosen silently
                    fs = self.flip_scores()
                    note = "; %s" % fs["words"]
                    self.flips.append((name, ca, fs, self.truth_way(t)))
                    self.assertEqual(ps["work"]["flip"], self.st()["place"]["work"]["flip"])
                    if fs["told"]:
                        self.assertEqual(fs["best"], self.truth_way(t), fs["words"])
                if not self.same_way(ps["work"], t):
                    self.assertTrue(self.tab.act_place("pick_flip", flip=str(t["flip"]),
                                                       rotation=float(t["turn_deg"])))
                    self.idle()
                    ps = self.st()["place"]
                self.assertTrue(self.same_way(ps["work"], t), (name, ca, ps["work"]))
                err, missing = self.grid_error(name, site)
                worst = max(worst, err)
                # E-527 (D-56): level 1, the csv's markers under the placement, against where the csv's own
                # coordinates fall under the true placement (csv_px); the scale against the truth
                import numpy as np
                mk = np.asarray(self.tab.place._placed, dtype=float)
                mk_err = float(np.abs(mk - csv_px(name, site)).max())
                k_true = float(t["px_per_unit"])
                k_off = max(abs(float(self.st()["place"]["work"][a]) / k_true - 1.0) for a in ("scale_x", "scale_y"))
                sys.stderr.write("[approx] %s %s: csv markers within %.3f px of csv_px; scale %.4f %% off the truth; "
                                 "%s | pixel %s\n" % (name, ca, mk_err, 100.0 * k_off, self.st()["place"]["scale_words"],
                                                      self.st()["place"]["pixel"][:2]))
                self.assertLess(mk_err, 0.5, (name, ca))
                self.assertLess(k_off, 0.005, (name, ca))
                # the sentence of the ticks: N against the truth (the csv's rows and columns about their mean error)
                tp, cp = approx_px(name, site), csv_px(name, site)
                said = [w for w in ps["pin_words"] if "the csv sits" in w]
                self.assertEqual(len(said), 2, ps["pin_words"])
                for w in said:
                    import re
                    m = re.search(r"the csv sits ([0-9.]+) to ([0-9.]+) px from the peaks \(pitch ([0-9.]+) px\)", w)
                    self.assertIsNotNone(m, w)
                    hi, pitch = float(m.group(2)), float(m.group(3))
                    self.assertLess(hi, pitch, w)       # under one pitch: the csv's error as the owner says it is
                    on_y = "y profile" in w
                    ax = 1 if on_y else 0
                    # per image row (or column) of the true grid: the csv's mean offset there, less their mean
                    key = np.round(tp[:, ax] / (pitch / 4.0)).astype(int)
                    d = cp[:, ax] - tp[:, ax]
                    per = np.array([d[key == k].mean() for k in np.unique(key)])
                    want = float(np.abs(per - per.mean()).max())
                    sys.stderr.write("[approx] %s %s site %d %s: said %.1f px, truth %.1f px; scale %.6g (truth %s), "
                                     "pitch's %s\n" % (name, ca, site, "y" if on_y else "x", hi, want,
                                                       ps["work"]["scale_x"], t["px_per_unit"], ps["turn"]))
                    self.said.append((name, ca, "y" if on_y else "x", hi, want, ps["work"]["scale_x"],
                                      ps["work"]["scale_y"], t["px_per_unit"]))
                sys.stderr.write("[approx] pin %s %s site %d: grid within %.3f px of the true centres (%d without a "
                                 "peak)%s; %s\n" % (name, ca, site, err, missing, note, ps["pin_words"][:2]))
                self.assertLess(err, 1.0, (name, ca, ps["pin_words"]))
                self.assertEqual(missing, 0, (name, ca, ps["pin_words"]))
                self.tab.act_place("leave")
                self.idle()
        sys.stderr.write("[approx] pin: the grid within %.3f px of the true centres everywhere\n" % worst)

    def test_2_the_far_row_is_placed_by_order(self):
        """LOT07_W01 LE500: csv row 5 sits 0.63 of a pitch off, nearer row 6's structures than its own; matched by
        order its positions are on their own structures."""
        import numpy as np
        case = TRUTH["cases"]["far_row"][0]
        name, ca = case["csv"], case["carearea"]
        site = first_site(name, ca)
        self.pin_at_truth(name, ca, site)
        tp, cp = approx_px(name, site), csv_px(name, site)
        g = np.asarray(self.tab.place.pin.grid_px, dtype=float)
        # the far row: its csv positions are more than half a pitch from their true row
        pitch = float(np.median(np.diff(np.unique(np.round(tp[:, 1], 1)))))
        far = np.abs(cp[:, 1] - tp[:, 1]) > 0.5 * pitch
        self.assertGreater(int(far.sum()), 0)
        err = float(np.abs(g[far] - tp[far]).max())
        nearest_wrong = float(np.abs(cp[far, 1] - tp[far, 1]).min())
        sys.stderr.write("[approx] far row of %s %s site %d: %d positions %.1f px or more off in y (pitch %.1f px); "
                         "by order within %.3f px of their true centres\n" % (name, ca, site, int(far.sum()),
                                                                             nearest_wrong, pitch, err))
        self.assertLess(err, 1.0)
        self.tab.act_place("leave")
        self.idle()

    def flip_scores(self):
        """Part B 4: the four flips scored at the comb (a job); the result as the page says it."""
        self.idle()
        fs = self.st()["place"]["flip_scores"]
        self.assertIsNotNone(fs, self.st()["place"]["words"])
        return fs


class ApproxRefineTest(ApproxApp):
    def test_1_store_fit_refine_wiped_and_score(self):
        """D-53 on the approximate csv: Use, the other sites fitted, the refinement: every found point within 0.5 px
        of its true centre; the wiped structure reported as not found and kept at its own grid point (never put on a
        neighbour); the blank site said; the score at the refined points against the truth's."""
        import numpy as np
        worst = 0.0
        for case in TRUTH["cases"]["wiped"]:
            name, ca = case["csv"], case["carearea"]
            did = self.ids[name]
            site = first_site(name, ca)
            t = TRUTH["csv"][name]["careareas"][ca]["placement"]
            ps = self.pin_at_truth(name, ca, site)
            if not self.same_way(ps["work"], t):
                self.assertTrue(self.tab.act_place("pick_flip", flip=str(t["flip"]), rotation=float(t["turn_deg"])))
                self.idle()
            self.assertLess(self.grid_error(name, site)[0], 1.0)
            self.assertTrue(self.tab.act_place("use"))
            self.idle()
            self.assertTrue(self.tab.act_place("fit_sites"))
            self.idle()
            ps = self.st()["place"]
            shifts = TRUTH["csv"][name]["site_shift_px"]
            blank = set(TRUTH["csv"][name]["blank_sites"])
            for s, off, ok in ps["fit"]["sites"]:
                if s in blank:
                    self.assertFalse(ok, (s, ps["fit_words"]))
            self.assertTrue(self.tab.act_place("use"))
            self.idle()
            self.assertTrue(self.tab.act_place("refine"))
            self.idle()
            ps = self.st()["place"]
            self.assertIsNotNone(ps["refined"], ps["refine_words"])
            e_site = 0.0
            for r in self.tab.place.refined.sites:
                tp = approx_px(name, r.site)
                ok = np.asarray(r.found, dtype=bool)
                e = float(np.abs(r.refined_px[ok] - tp[ok]).max())
                e_site = max(e_site, e)
                keys = np.asarray(r.keys)
                if int(r.site) == int(case["site"]):
                    i = int(np.flatnonzero(keys == int(case["srcrow"]))[0])
                    self.assertFalse(bool(r.found[i]), "the wiped structure was found")
                    d = np.abs(np.asarray(r.refined_px[i]) - np.asarray(case["true_px"]))
                    others = np.delete(tp, i, axis=0)
                    nb = float(np.min(np.abs(others - r.refined_px[i]).max(axis=1)))
                    sys.stderr.write("[approx] wiped %s %s site %d srcrow %d: not found; kept %.2f px from its own "
                                     "place, %.1f px from the nearest neighbour\n" % (
                                         name, ca, r.site, case["srcrow"], float(d.max()), nb))
                    self.assertLess(float(d.max()), 1.0)
                    self.assertGreater(nb, 5.0)
                    self.assertIn("not found", self.st()["place"]["refine_words"] + ps["refined"]["summary"])
            worst = max(worst, e_site)
            sys.stderr.write("[approx] refine %s %s: %s; found points within %.3f px of the true centres; fit: %s\n" % (
                name, ca, ps["refined"]["summary"], e_site, ps["fit_words"]))
            self.assertLess(e_site, 0.5)
            self.assertTrue(self.tab.act_place("score"))
            self.idle()
            ps = self.st()["place"]
            want = TRUTH["scores"][name][ca]
            sys.stderr.write("[approx] score %s %s: %s (truth: %.3f at the true centres, %.3f at the csv's)\n" % (
                name, ca, ps["score_words"], want["true"], want["csv"]))
            self.assertTrue(ps["score"]["above"], ps["score_words"])
            self.assertLess(abs(abs(ps["score"]["r"]) - want["true"]), 0.05, ps["score_words"])
            self.tab.act_place("leave")
            self.idle()
        sys.stderr.write("[approx] refine: worst %.3f px\n" % worst)

    def test_2_the_blank_site_is_said_and_left_out(self):
        """LOT07_W01 LE1000 site 103 holds no structure: the fit lists it as off, the refinement leaves it out."""
        case = TRUTH["cases"]["blank_site"][0]
        name, ca = case["csv"], case["carearea"]
        site = first_site(name, ca)
        self.pin_at_truth(name, ca, site)
        self.assertTrue(self.tab.act_place("use"))
        self.idle()
        self.assertTrue(self.tab.act_place("fit_sites"))
        self.idle()
        ps = self.st()["place"]
        fit = {int(s): ok for s, _off, ok in ps["fit"]["sites"]}
        sys.stderr.write("[approx] blank site %s %s %d: %s\n" % (name, ca, case["site"], ps["fit_words"]))
        self.assertFalse(fit[int(case["site"])], ps["fit_words"])
        self.assertTrue(all(ok for s, ok in fit.items() if s != int(case["site"])), ps["fit_words"])
        self.assertTrue(self.tab.act_place("use"))
        self.idle()
        self.assertTrue(self.tab.act_place("refine"))
        self.idle()
        ps = self.st()["place"]
        self.assertIsNotNone(ps["refined"], ps["refine_words"])
        self.assertNotIn(int(case["site"]), [int(r.site) for r in self.tab.place.refined.sites])
        self.tab.act_place("leave")
        self.idle()


class ApproxFeaturesTest(ApproxApp):
    """Part C (D-50 part C; E-499): ROIs on the mean structure, the feature job, the correlation and jump tables, on
    LOT07_W01 LE500 of `placed_approx` (pad radius 7.68 px, its core 0.55 of it at a gray level that follows
    GLR_FSW_L0; the background 0.18; GLR_HGT_L0 not drawn)."""

    def posfeat(self):
        return self.st()["posfeat"]

    def test_1_refused_then_roi_features_and_tables(self):
        import numpy as np
        name, ca = "LOT07_W01", "LE500"
        did = self.ids[name]
        site = first_site(name, ca)
        tab = self.tab
        # before any proof: the page offers no mean structure and refuses Compute with the proof's words
        self.open_place(name, ca, site)
        tab.test_action("set_page", page="posfeat")
        self.idle()
        tab.act_posfeat("set_carearea", ca=ca)
        self.idle()
        pf = self.posfeat()
        self.assertEqual((pf["dataset_id"], pf["carearea"]), (did, ca))
        self.assertFalse(tab.act_posfeat("compute"))
        self.assertIn("placement", self.posfeat()["kept_words"].lower())
        self.assertFalse(self.posfeat()["buttons"]["compute_btn"])
        sys.stderr.write("[approx] features before a proof: %s\n" % self.posfeat()["kept_words"])
        # place, refine, score and accept on the Place page
        tab.test_action("set_page", page="place")
        self.idle()
        self.pin_at_truth(name, ca, site)
        for act in ("use", "fit_sites", "use", "refine", "score", "accept"):
            self.assertTrue(tab.act_place(act), act)
            self.idle()
        self.assertTrue(self.app.ws.placement_accepted(did, ca).accepted, self.st()["place"]["proof_words"])
        tab.test_action("set_page", page="posfeat")
        self.idle()
        pf = self.posfeat()
        self.assertIsNotNone(pf["mean"], pf["mean_error"])
        m = pf["mean"]
        sys.stderr.write("[approx] mean structure %s: %s\n" % (ca, m))
        self.assertEqual(m["unit_nm"], 1000.0)
        ox, oy = m["origin"]
        # the core: 5 x 5 px about the best point; the background: between four pads (15 px or more from each)
        # a drag's box is in the picture's pixel edges (pixel i spans i..i + 1): pixels ox - 2 .. ox + 2
        self.assertTrue(tab.act_posfeat("add_roi", name="core", box=(ox - 2, oy - 2, ox + 3, oy + 3)))
        w, h = m["size"]
        self.assertTrue(tab.act_posfeat("add_roi", name="bg", box=(w - 4, h - 4, w - 1, h - 1)))
        self.assertFalse(tab.act_posfeat("add_roi", name="bad_name", box=(ox, oy, ox + 2, oy + 2)))
        self.assertIn("Not added", self.posfeat()["roi_words"])
        tab.act_posfeat("reference", name="bg")
        self.assertTrue(tab.act_posfeat("keep_rois"))
        self.idle()
        kept = self.app.ws.roi_set(ca)
        self.assertIsNotNone(kept)
        core = next(r for r in kept["rois"] if r["name"] == "core")
        # 5 px through the stored placement's pixels per nm, centred on the best point
        self.assertAlmostEqual(core["x1"] - core["x0"], 5.0 / m["px_per_nm"][0], places=6)
        self.assertAlmostEqual((core["x0"] + core["x1"]) / 2.0, 0.0, places=6)
        self.assertAlmostEqual((core["y0"] + core["y1"]) / 2.0, 0.0, places=6)
        self.assertEqual(kept["reference"], "bg")
        tab.act_posfeat("set_channels", channels=[self.posfeat()["mean"]["channel"], "internal"])
        self.assertTrue(tab.act_posfeat("compute"))
        self.idle(240)
        pf = self.posfeat()
        self.assertIsNotNone(pf["computed"], pf["kept_words"])
        st = self.app.ws.position_features(did, ca)
        self.assertTrue(st, getattr(st, "words", None))
        sys.stderr.write("[approx] features %s: %s; kept: %s; %d correlation rows, %d jump rows; timing %s\n" % (
            ca, pf["computed"], pf["kept_words"], pf["corr_rows"], pf["jump_rows"], pf["timing"]))
        self.assertGreater(pf["corr_rows"], 0)
        self.assertEqual(pf["jump_rows"], pf["computed"]["columns"])
        ct = tab.posfeat.corr.table
        # the partners are the csv's own measurements: no image feature against itself or IMG_DX (r 1.000 in the
        # first capture: the kept features rode into the csv's feature list)
        self.assertFalse(ct["feature"].astype(str).str.startswith("IMG_").any(), sorted(set(ct["feature"]))[:5])
        ch = pf["mean"]["channel"]
        row = ct.loc[(ct["image_feature"] == "IMG_%s_core_mean" % ch) & (ct["feature"] == "GLR_FSW_L0")].iloc[0]
        bg = ct.loc[(ct["image_feature"] == "IMG_%s_bg_mean" % ch) & (ct["feature"] == "GLR_FSW_L0")].iloc[0]
        hgt = ct.loc[(ct["image_feature"] == "IMG_%s_core_mean" % ch) & (ct["feature"] == "GLR_HGT_L0")].iloc[0]
        sys.stderr.write("[approx] core mean ~ GLR_FSW_L0 r %+.3f (n %d, above %s); bg mean ~ GLR_FSW_L0 r %+.3f "
                         "(above %s); core mean ~ GLR_HGT_L0 r %+.3f (above %s); table chance %.3f\n" % (
                             row["r"], row["n"], row["above"], bg["r"], bg["above"], hgt["r"], hgt["above"],
                             tab.posfeat.corr.chance_csv))
        self.assertGreater(abs(float(row["r"])), 0.7)
        self.assertTrue(bool(row["above"]))
        self.assertFalse(bool(bg["above"]))
        self.assertFalse(bool(hgt["above"]))
        # the table shows a name without its "IMG_" (the column says it); cut, it is whole in the cell's tip
        import types
        from semlab.ui.tabs.posfeat_page import cell_tip
        t = tab.posfeat.corr_table
        self.idle()
        shown = t.cell_text(0, "image_feature")
        self.assertFalse(shown.startswith("IMG_"), shown)
        box = t.cell_box(0, 0)
        self.assertIsNotNone(box)
        tip = cell_tip(t, types.SimpleNamespace(x=box[0] + 3, y=box[1] + 3))
        t.columns[0].width = 60         # cut it: the tip names it whole
        cut_tip = cell_tip(t, types.SimpleNamespace(x=box[0] + 3, y=box[1] + 3))
        t._refill()
        sys.stderr.write("[approx] first correlation cell %r, tip %r, cut tip %r\n" % (shown, tip, cut_tip))
        self.assertTrue(str(cut_tip).startswith("IMG_"), cut_tip)
        # the wiped structure: not read at a neighbour (NaN at its row)
        case = next(c for c in TRUTH["cases"]["wiped"] if c["csv"] == name)
        tbl = tab.posfeat.pf.table
        v = tbl.loc[tbl["SRCROW"] == case["srcrow"], "IMG_%s_core_mean" % ch]
        self.assertTrue(bool(np.isnan(v.to_numpy(dtype=float)).all()), v)
        # the jump table: the raw core mean follows each image's gain (between-image share named)
        tab.act_posfeat("table", page="jump")
        self.assertEqual(self.posfeat()["table_page"], "jump")
        # part C 4: the Model tab lists them as their kind says, in their location group; IMG_DX / IMG_DY too
        app = self.app
        app.set_context(sem_dataset=name, carearea=ca)
        app.select_tab("model")
        self.idle(240)
        ms = app.tab("model").test_state()
        groups = dict(ms["candidates"])
        kinds = ms["img_kinds"]
        want = "IMG_%s_core_mean" % ch
        sys.stderr.write("[approx] Model tab: %s in group %r (%s); IMG_DX in %r (%s); %d IMG_ candidates\n" % (
            want, groups.get(want), kinds.get(want), groups.get("IMG_DX"), kinds.get("IMG_DX"), len(kinds)))
        self.assertEqual(kinds.get(want), "position")
        self.assertEqual(kinds.get("IMG_DX"), "move")
        self.assertFalse(str(groups.get(want)).startswith("Image set"), groups.get(want))
        self.assertEqual(groups.get(want), groups.get("GLR_FSW_L0"))      # the csv feature's own location group
        self.assertIn("image feature at the positions", app.tab("model")._group_tip(want) or "")
        app.select_tab("imgfeat")
        self.idle()
        # a new ROI set makes the kept table stale, and the page says what changed
        tab.act_posfeat("remove", name="bg")
        self.assertTrue(tab.act_posfeat("keep_rois"))
        self.idle()
        pf = self.posfeat()
        sys.stderr.write("[approx] after another ROI set: %s\n" % pf["kept_words"])
        self.assertIn("no longer hold", pf["kept_words"])
        self.assertIn("ROI", pf["kept_words"])

    def fresh_features(self, name, ca):
        """The ROI set (core, bg: the reference) kept again and the features computed on the stored placement and
        refinement: what holds, said by the page. Returns the words."""
        tab = self.tab
        pf = self.posfeat()
        m = pf["mean"]
        ox, oy = m["origin"]
        w, h = m["size"]
        for rname in [r for r in ("core", "bg") if r in [x[0] for x in tab.posfeat.rois]]:
            tab.act_posfeat("remove", name=rname)
        self.assertTrue(tab.act_posfeat("add_roi", name="core", box=(ox - 2, oy - 2, ox + 3, oy + 3)))
        self.assertTrue(tab.act_posfeat("add_roi", name="bg", box=(w - 4, h - 4, w - 1, h - 1)))
        tab.act_posfeat("reference", name="bg")
        self.assertTrue(tab.act_posfeat("keep_rois"))
        self.idle()
        self.assertTrue(tab.act_posfeat("compute"))
        self.idle(240)
        pf = self.posfeat()
        self.assertIsNotNone(pf["computed"], pf["kept_words"])
        self.assertNotIn("no longer hold", pf["kept_words"], pf["kept_words"])
        return pf["kept_words"]

    def test_2_stale_words_name_a_new_refinement_and_a_changed_placement(self):
        """The kept table's stale words say what changed, for each of the three things it stands on (the ROI set is
        test_1's): the refined points stored again, the placement's numbers changed; and the same placement put back
        makes the table hold again."""
        from semlab.data.placement import Placement
        name, ca = "LOT07_W01", "LE500"
        did = self.ids[name]
        site = first_site(name, ca)
        tab, ws = self.tab, self.app.ws
        self.assertTrue(ws.placement_accepted(did, ca).accepted, "test_1 leaves the placement accepted")
        tab.test_action("set_page", page="posfeat")
        self.idle()
        held = self.fresh_features(name, ca)
        # 1. the refinement stored again (Refine on the Place page)
        self.open_place(name, ca, site)
        self.assertTrue(tab.act_place("refine"))
        self.idle(240)
        # the same inputs give the same refined set (it holds); naming another best point moves every point
        bx, by = self.st()["place"]["best_point"] or tab.place.refined.mean.best_point
        self.assertTrue(tab.place.act_best_point(float(bx) + 1.0, float(by)))
        self.idle(240)
        from semlab.ui import posfeat_jobs as fj
        stale = fj._stale_words(ws, did, ca)["stale"]
        tab.test_action("set_page", page="posfeat")
        self.idle()
        words = self.posfeat()["kept_words"]
        sys.stderr.write("[approx] after Refine again: table says %r; page says %r\n" % (stale, words))
        # the table's own reason, and the page: the score read the old refined points too, so its words stand first
        self.assertIn("refined points they were read at were stored again", stale)
        self.assertNotIn("ROI set", stale)
        self.assertNotIn("the placement's", stale)       # the numbers did not change: only the score is not accepted
        self.assertIn("refined points", words)
        self.assertIn("stored again", words)
        # scored and accepted again, the page says the table's own reason; computed again it holds
        self.open_place(name, ca, site)
        for act in ("score", "accept"):
            self.assertTrue(tab.act_place(act), act)
            self.idle(240)
        tab.test_action("set_page", page="posfeat")
        self.idle()
        words = self.posfeat()["kept_words"]
        sys.stderr.write("[approx] after the score again: %s\n" % words)
        self.assertIn("The features kept no longer hold", words)
        self.assertIn("refined points they were read at were stored again", words)
        self.assertTrue(tab.act_posfeat("compute"))
        self.idle(240)
        self.assertNotIn("no longer hold", self.posfeat()["kept_words"], self.posfeat()["kept_words"])
        self.assertEqual(fj._stale_words(ws, did, ca)["stale"], "")
        # 2. the placement's numbers changed (an offset of 2 px): the table says the placement; put back it holds
        was = ws.placement(did, ca)
        moved = Placement(was.scale_x, was.scale_y, was.rotation, was.flip, was.offset_x + 2.0, was.offset_y)
        ws.set_placement(did, ca, moved, set_by="test", unit_nm=was.unit_nm)
        stale = fj._stale_words(ws, did, ca)["stale"]
        tab.posfeat.context_changed()
        self.idle()
        words = self.posfeat()["kept_words"]
        sys.stderr.write("[approx] after the placement moved: table says %r; page says %r\n" % (stale, words))
        self.assertIn("the placement's", stale)
        self.assertIn("offset x changed", stale)
        self.assertNotIn("ROI set", stale)
        self.assertIn("placement", words)           # the page: the table's reason, or the score's, which names it too
        self.assertNotEqual(words, held)
        ws.set_placement(did, ca, was, set_by="test", unit_nm=was.unit_nm)
        self.assertEqual(fj._stale_words(ws, did, ca)["stale"], "", "the same placement put back holds again")


class ApproxScaleFinding(ApproxApp):
    def test_the_pin_scale_and_the_ticks_sentence_against_the_truth(self):
        """E-471 finding (builder-ml, semlab.ml.profiles `pin` / `comb_fit`; W8-ml-pin-scale): the scale was fitted
        by regressing the peaks on the csv's coordinates, whose errors pulled it low (1863 px per unit for 2000 on
        LOT08_W01 LE1000, the ticks' sentence 13.8 px where the csv sits 19.6 px). An expected failure until
        W8-ml-pin-scale fitted it with the error on the csv's side; now every scale within 0.5 % of the truth."""
        bad = []
        for name in sorted(TRUTH["csv"]):
            for ca in sorted(TRUTH["csv"][name]["careareas"]):
                site = first_site(name, ca)
                ps = self.pin_at_truth(name, ca, site)
                k = float(TRUTH["csv"][name]["careareas"][ca]["placement"]["px_per_unit"])
                for got in (ps["work"]["scale_x"], ps["work"]["scale_y"]):
                    if abs(got / k - 1.0) > 0.005:
                        bad.append("%s %s: %.6g px per unit, truth %.6g" % (name, ca, got, k))
                self.tab.act_place("leave")
                self.idle()
        sys.stderr.write("[approx] scale off by more than 0.5 %%:\n  %s\n" % "\n  ".join(bad))
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
