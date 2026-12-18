"""The Images tab's positions and the Place page (W8-ui-image-positions; D-50, D-51, D-52, D-53, D-55) on the
`placed` fixture (sample_data/placed, its truth in sample_data/truth.json "placed"): four csv, two care areas each,
sites shifted on the stage, LOT06_W01 turned 90 and flipped in x, LOT06_W02 with every site under both care areas.

Each class has its own workspace (a placement stored is project-wide state). Every window is App(test_mode=True),
cloaked (D-18). Numbers against the truth are printed to stderr ("[placing] ...").
"""
import gc
import json
import os
import shutil
import sys
import tempfile
import time
import unittest

from tests.ui.fixtures import ROOT, drop_live, live_copy, workspace_copy

PLACED = os.path.join(ROOT, "sample_data", "placed")
with open(os.path.join(ROOT, "sample_data", "truth.json")) as _fh:
    TRUTH = json.load(_fh)["placed"]
CSVS = ("LOT05_W01", "LOT05_W02", "LOT06_W01", "LOT06_W02")


def truth_px(name, site):
    import numpy as np
    return np.array([q[1:] for q in TRUTH["csv"][name]["sites"][str(site)]["positions_px"]], dtype=float)


def truth_placement(name, ca):
    """The fixture's placement of a csv and care area as semlab.data's Placement."""
    from semlab.data.placement import Placement
    t = TRUTH["csv"][name]["careareas"][ca]["placement"]
    k = float(t["px_per_unit"])
    return Placement(k, k, float(t["turn_deg"]), str(t["flip"]), float(t["offset_px"][0]), float(t["offset_px"][1]))


class PlacedApp(unittest.TestCase):
    app = None
    SOURCE = PLACED         # the fixture folder copied (test_placing_approx: sample_data/placed_approx)

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="semlab-placing-")
        cls._old_home = os.environ.get("SEMLAB_HOME")
        os.environ["SEMLAB_HOME"] = os.path.join(cls.tmp, "home")
        # W12-ui-suite-time: the data at one path for every class of the process, scanned and summarised once into a
        # workspace that each class copies (the scan and the summaries were 2-3 s of each class)
        cls.data = live_copy(cls.SOURCE, os.path.basename(cls.SOURCE))
        ws = os.path.join(cls.tmp, "ws")
        workspace_copy(("placed", cls.data), ws, lambda a: cls._scan_and_summarise(a, cls.data))
        from semlab.ui.app import App
        cls.app = App(workspace=ws, test_mode=True)
        app = cls.app
        assert app.wait_idle(60), "the project did not open"
        ds = app.ws.sem_datasets()
        cls.ids = dict(zip(ds["name"], (int(x) for x in ds["id"])))
        cls.tab = app.tab("imgfeat")       # W11-ui-split: the Image features tab (Place, Position features)
        cls.imgs = app.tab("images")       # the viewer
        app.select_tab("imgfeat")
        assert app.wait_idle(120)
        cls.tab.test_action("reload")
        cls.imgs.test_action("reload")
        assert app.wait_idle(120)

    @staticmethod
    def _scan_and_summarise(app, data):
        reg = app.tab("registry")
        reg.test_action("add_folder", path=data)
        assert app.wait_idle(240), "the scan did not finish"
        ds = app.ws.sem_datasets()
        for did in ds["id"]:
            app.ws.summarise_sem(int(did))

    @classmethod
    def tearDownClass(cls):
        if cls.app is not None:
            cls.app.close()
            cls.app.jobs.shutdown(wait=True)
            cls.app = cls.tab = cls.imgs = None
        gc.collect()
        drop_live(cls.data)
        if cls._old_home is None:
            os.environ.pop("SEMLAB_HOME", None)
        else:
            os.environ["SEMLAB_HOME"] = cls._old_home
        shutil.rmtree(cls.tmp, ignore_errors=True)

    @staticmethod
    def truth_px(name, site):
        return truth_px(name, site)

    def idle(self, timeout=120):
        self.assertTrue(self.app.wait_idle(timeout), "the application did not become idle")

    def st(self):
        return self.tab.test_state()

    def folder_of(self, name):
        f = self.app.ws.image_folders()
        hit = [str(x) for x, d in zip(f["folder"], f["dataset_id"]) if d is not None and d == d
               and int(d) == self.ids[name]]
        if hit:
            return hit[0]
        want = os.path.normpath(os.path.join(self.data, "images", name[:5], name[6:]))
        return next(str(x) for x in f["folder"] if os.path.normpath(str(x)) == want)

    def open_place(self, name, ca, site=None):
        tab = self.tab
        tab.test_action("select_folders", folders=[self.folder_of(name)])
        self.idle()
        tab.test_action("set_page", page="place")
        self.idle()
        tab.act_place("set_carearea", ca=ca)
        self.idle()
        if site is not None:
            tab.act_place("set_site", site=site)
            self.idle()
        ps = self.st()["place"]
        self.assertTrue(ps["loaded"], ps)
        return ps

    def placed_error(self, name, site):
        """The largest distance (px, either axis) between the markers on the Place page and the truth."""
        import numpy as np
        got = np.asarray(self.tab.place._placed, dtype=float)
        want = self.truth_px(name, site)
        self.assertEqual(got.shape, want.shape)
        return float(np.abs(got - want).max())


class FoldersAndViewerTest(PlacedApp):
    def test_1_csv_guess_and_coverage(self):
        """D-50 answer 1 (E-452): each folder's csv by its display name, the path's guess said as a guess; the
        coverage line "5 channels x 8 sites, none lacking" (4 sites on LOT06_W02)."""
        tab = self.tab
        for name in CSVS:
            tab.test_action("select_folders", folders=[self.folder_of(name)])
            self.idle()
            st = self.st()
            n_sites = len(TRUTH["csv"][name]["sites"])
            sys.stderr.write("[placing] %s: csv %r; coverage %r\n" % (name, st["csv"]["shown"], st["coverage_line"]))
            self.assertEqual(st["csv"]["linked"], self.ids[name])
            self.assertEqual(st["csv"]["shown"], "%s (guess from the path)" % name)
            self.assertIn("none", st["csv"]["choices"])
            self.assertTrue(st["coverage_line"].startswith("5 channels x %d sites, none lacking" % n_sites),
                            st["coverage_line"])
            self.assertTrue(st["coverage"]["notes"])
        # "none", then the csv by hand: no guess any more
        name = "LOT05_W01"
        tab.test_action("select_folders", folders=[self.folder_of(name)])
        self.idle()
        self.assertTrue(tab.test_action("set_csv", choice="none"))
        self.idle()
        st = self.st()
        self.assertIsNone(st["csv"]["linked"])
        self.assertEqual(st["csv"]["shown"], "none")
        self.assertIn("Not linked", st["coverage_line"])
        self.assertTrue(tab.test_action("set_csv", choice=name))
        self.idle()
        st = self.st()
        self.assertEqual(st["csv"]["linked"], self.ids[name])
        self.assertEqual(st["csv"]["shown"], name)

    def test_2_positions_on_the_image(self):
        """D-50 answer 3 (E-452): with the truth placement stored the markers sit on the pad centres; the die map
        beside the image marks what the image's hover marks and the other way round; the colour bar outside."""
        import numpy as np
        ws = self.app.ws
        for name, ca, site in (("LOT05_W02", "LE500", 1), ("LOT06_W01", "LE1000", 101), ("LOT06_W01", "LE500", 3)):
            did = self.ids[name]
            ws.set_placement(did, ca, truth_placement(name, ca), set_by="test")
            for s, off in TRUTH["csv"][name]["site_shift_px"].items():
                if int(s) in TRUTH["csv"][name]["careareas"][ca]["sites"]:
                    ws.set_site_offset(did, int(s), off, carearea=ca)
        tab = self.imgs
        self.app.select_tab("images")
        tab.test_action("set_page", page="images")
        tab.test_action("set_channel", channel="internal")
        self.app.state.set(feature=None)
        tab.test_action("positions", on=True)
        self.idle()
        worst = 0.0
        for name, site in (("LOT05_W02", 1), ("LOT06_W01", 101), ("LOT06_W01", 3)):
            tab.test_action("select_folders", folders=[self.folder_of(name)])
            self.idle()
            it = tab.items
            i = next(k for k in range(it["n"]) if it["site"][k] == site and it["channel"][k] == "internal")
            tab.test_action("pick", index=i)
            self.idle()
            pos = self.imgs.test_state()["positions"]
            self.assertIsNotNone(pos)
            got = np.asarray(pos["px"], dtype=float)
            err = float(np.abs(got - truth_px(name, site)).max())
            worst = max(worst, err)
            sys.stderr.write("[placing] viewer %s site %d: %d markers drawn, %d positions, worst %.3f px from the "
                             "truth; %s\n" % (name, site, pos["marks"], pos["n"], err, pos["words"]))
            self.assertLess(err, 0.5)
            self.assertEqual(pos["marks"], pos["n"])
        # the hover of a marker marks the die map's point; the die map's hover marks the marker
        tab._view_hover(("mark", 0, 5))
        self.assertEqual(self.imgs.test_state()["positions"]["map_marked"], 5)
        tab._pos_map_hover(7)
        self.assertEqual(self.imgs.test_state()["positions"]["view_marked"], (0, 7))
        # coloured by a feature: the bar says it, outside the image
        feat = TRUTH["check_feature"] if isinstance(TRUTH.get("check_feature"), str) else "GLR_FSW_L0"
        self.app.state.set(feature=feat)
        self.idle()
        pos = self.imgs.test_state()["positions"]
        self.assertEqual(pos["feature"], feat, pos["words"])
        self.assertEqual(pos["bar"]["title"], feat)
        self.assertIsNotNone(pos["bar"]["range"])
        # part B 2: one colour scale, outside the plot, named once: the die map draws no bar of its own
        lo, hi = pos["bar"]["range"]
        self.assertFalse(tab.pos_map._colorbar_shown(lo, hi))
        self.assertEqual(self.imgs.test_state()["positions"]["map_scale"], False)
        tab.test_action("positions", on=False)
        self.idle()
        self.assertFalse(self.imgs.test_state()["positions_on"])
        sys.stderr.write("[placing] viewer: worst marker %.3f px from the truth\n" % worst)

    def test_3_the_info_line_names_the_sites_care_area(self):
        """Part B 3 (the owner's capture: "No SEM row for site 101 of LOT06 W01" under an image whose positions are
        drawn): with care area LE500 in the top bar, site 101 (LE1000's) says whose it is and what the bar shows;
        site 1 (LE500's) gives its row."""
        tab = self.imgs
        self.app.select_tab("images")
        self.app.set_context(sem_dataset="LOT06_W01", carearea="LE500")
        self.idle()
        tab.test_action("set_page", page="images")
        tab.test_action("select_folders", folders=[self.folder_of("LOT06_W01")])
        self.idle()
        it = tab.items
        for site, want in ((101, "care area LE1000's; the top bar shows care area LE500"), (1, "Site 1: die")):
            i = next(k for k in range(it["n"]) if it["site"][k] == site and it["channel"][k] == "internal")
            tab.test_action("pick", index=i)
            self.idle()
            info = self.imgs.test_state()["viewer"]["info"]
            sys.stderr.write("[placing] info line of site %d with LE500 in the top bar: %s\n" % (site, info))
            self.assertIn(want, info)
            self.assertNotIn("No SEM row", info)
            if site == 101:
                # the die map names the site shown (not the last drawn); the words are said once, not in the bar too
                tab.test_action("positions", on=True)
                self.idle()
                pos = self.imgs.test_state()["positions"]
                self.assertIn("site 101", tab.pos_map._title_text)
                if pos["px"] is None:
                    self.assertNotEqual(tab.pos_bar.page_state()["note"], pos["words"])
                tab.test_action("positions", on=False)
                self.idle()


class PlacePinTest(PlacedApp):
    def test_1_pin_every_csv_and_care_area(self):
        """D-52 / D-53: a click on a peak of each profile and on position 0 of the csv's plot pins the csv there;
        every position of the site then sits on its pad (truth). LOT06_W01 (turn 90, flip x): the flip is not
        chosen silently; the user's Flip x pins it again at the pick."""
        worst = 0.0
        for name in CSVS:
            for ca in sorted(TRUTH["csv"][name]["careareas"]):
                site = TRUTH["csv"][name]["careareas"][ca]["sites"][0]
                ps = self.open_place(name, ca, site)
                self.assertEqual((ps["carearea"], ps["site"]), (ca, site))
                tp = truth_px(name, site)
                t0 = time.perf_counter()
                self.tab.act_place("pick", row_px=float(tp[0, 1]), col_px=float(tp[0, 0]), index=0)
                self.idle()
                ps = self.st()["place"]
                self.assertTrue(ps["pinned"], ps["words"])
                err = self.placed_error(name, site)
                note = ""
                t = TRUTH["csv"][name]["careareas"][ca]["placement"]
                if err >= 0.5:
                    # the flip (or a turn the square grid cannot tell) by hand, at the same pick
                    self.tab.act_place("orient", rotation=float(t["turn_deg"]), flip=str(t["flip"]))
                    self.idle()
                    note = " after the hand's turn %s flip %s (pin alone: %.1f px; %s)" % (
                        t["turn_deg"], t["flip"], err, ps["flip_words"][:70])
                    err = self.placed_error(name, site)
                worst = max(worst, err)
                sys.stderr.write("[placing] pin %s %s site %d: worst %.3f px%s; %.3f s; turn proposed %s\n" % (
                    name, ca, site, err, note, time.perf_counter() - t0, ps["turn"]))
                self.assertLess(err, 0.5, (name, ca, ps["words"]))
                if not note:
                    self.assertEqual(str(t["flip"]), "none")
                # Esc leaves: the stored placement (none) comes back
                self.tab.act_place("leave")
                self.idle()
                self.assertIsNone(self.st()["place"]["work"])
        sys.stderr.write("[placing] pin: worst %.3f px over every csv and care area\n" % worst)

    def test_2_arrow_keys_move_the_comb_one_peak(self):
        ps = self.open_place("LOT05_W01", "LE500", 1)
        tp = truth_px("LOT05_W01", 1)
        self.tab.act_place("pick", row_px=float(tp[0, 1]), col_px=float(tp[0, 0]), index=0)
        self.idle()
        y0 = self.st()["place"]["picks"]["row"]
        self.tab.act_place("key", which="row", step=1)
        self.idle()
        ps = self.st()["place"]
        self.assertGreater(ps["picks"]["row"], y0)
        self.assertGreater(self.placed_error("LOT05_W01", 1), 5.0)      # one peak off
        self.tab.act_place("key", which="row", step=-1)
        self.idle()
        self.assertLess(self.placed_error("LOT05_W01", 1), 0.5)
        self.assertEqual(self.st()["place"]["yprof"]["picked"], y0)
        self.tab.act_place("leave")
        self.idle()

    def test_3_adjust_by_hand_undo_and_leave(self):
        ps = self.open_place("LOT05_W02", "LE500", 1)
        tp = truth_px("LOT05_W02", 1)
        self.tab.act_place("pick", row_px=float(tp[0, 1]), col_px=float(tp[0, 0]), index=0)
        self.idle()
        self.assertLess(self.placed_error("LOT05_W02", 1), 0.5)
        self.tab.act_place("adjust", on=True)
        self.tab.act_place("drag_by", dx=10.0, dy=-4.0)
        self.idle()
        ps = self.st()["place"]
        self.assertEqual(ps["work_by"], "drag")
        import numpy as np
        d = np.asarray(self.tab.place._placed) - truth_px("LOT05_W02", 1)
        self.assertLess(float(np.abs(d - [10.0, -4.0]).max()), 0.5)
        self.assertTrue(self.tab.act_place("undo"))
        self.idle()
        self.assertLess(self.placed_error("LOT05_W02", 1), 0.5)
        w = self.st()["place"]["work"]
        self.assertTrue(self.tab.act_place("apply_fields", scale=w["scale_x"], offset_x=w["offset_x"] + 2.0,
                                           offset_y=w["offset_y"]))
        self.idle()
        d = np.asarray(self.tab.place._placed) - truth_px("LOT05_W02", 1)
        self.assertLess(float(np.abs(d - [2.0, 0.0]).max()), 0.5)
        # two points: positions 0 and 23 to their pads
        self.tab.act_place("two_click", index=0, x=float(tp[0, 0]), y=float(tp[0, 1]))
        self.tab.act_place("two_click", index=23, x=float(tp[23, 0]), y=float(tp[23, 1]))
        self.idle()
        ps = self.st()["place"]
        self.assertEqual(ps["work_by"], "two points")
        self.assertLess(self.placed_error("LOT05_W02", 1), 0.5)
        self.tab.act_place("leave")
        self.idle()
        ps = self.st()["place"]
        self.assertIsNone(ps["work"])
        self.assertIsNone(ps["stored"])
        self.tab.act_place("adjust", on=False)

    def test_4_the_scale_reads_as_a_person_reads_it(self):
        """Part B 1 (the owner's capture: "1.99976e+" cut): the px/unit field holds pixels per csv unit with
        thousands separated, its unit named (LOT05_W02's csv is in mm: 2,000,000 px per mm), never an exponent, and
        the text fits the field; the tip gives px per nm; Apply with the field as shown keeps the exact scale."""
        from semlab.ui import placing_jobs as pj
        self.assertEqual(pj.scale_text(1999760.4), "1,999,760")
        self.assertEqual(pj.scale_text(1000.0), "1,000")
        self.assertEqual(pj.scale_text(28.54), "28.5")
        self.assertEqual(pj.scale_value("1,999,760"), 1999760.0)
        for name, want_unit in (("LOT05_W02", "mm"), ("LOT05_W01", "um")):
            ps = self.open_place(name, "LE500", 1)
            tp = truth_px(name, 1)
            self.tab.act_place("pick", row_px=float(tp[0, 1]), col_px=float(tp[0, 0]), index=0)
            self.idle()
            pl = self.tab.place
            text = pl.scale_var.get()
            k = float(self.st()["place"]["work"]["scale_x"])
            sys.stderr.write("[placing] %s scale field %r %r (scale %.8g); tip: %s\n" % (
                name, pl.scale_unit.cget("text"), text, k, pl._scale_tip()))
            self.assertNotIn("e", text.lower())
            self.assertLessEqual(len(text), int(pl.scale_entry.cget("width")))
            self.assertEqual(pl.scale_unit.cget("text"), "px/%s" % want_unit)
            self.assertLess(abs(pj.scale_value(text) / k - 1.0), 1e-5)
            self.assertIn("px per nm", pl._scale_tip())
            self.assertNotIn("e+", self.st()["place"]["stored_words"])
            self.tab.act_place("adjust", on=True)
            w = self.st()["place"]["work"]
            self.assertTrue(self.tab.act_place("apply_fields"))
            self.idle()
            self.assertEqual(self.st()["place"]["work"]["scale_x"], w["scale_x"])
            self.tab.act_place("adjust", on=False)
            self.tab.act_place("leave")
            self.idle()


class PlaceProveTest(PlacedApp):
    def test_1_store_fit_refine_score_accept(self):
        """D-52 point 6 and D-53 / D-51: Use stores; the other sites are fitted (each site's shift found); the
        refinement lands on the pads; the score and its map; Accept keeps the proof."""
        import numpy as np
        name, ca = "LOT05_W01", "LE500"
        did = self.ids[name]
        site = TRUTH["csv"][name]["careareas"][ca]["sites"][0]
        self.open_place(name, ca, site)
        tp = truth_px(name, site)
        self.tab.act_place("pick", row_px=float(tp[0, 1]), col_px=float(tp[0, 0]), index=0)
        self.idle()
        self.assertTrue(self.tab.act_place("use"))
        self.idle()
        ps = self.st()["place"]
        self.assertIsNotNone(ps["stored"])
        self.assertFalse(ps["unsaved"])
        self.assertIsNotNone(self.app.ws.placement(did, ca))
        self.assertTrue(self.tab.act_place("fit_sites"))
        self.idle()
        ps = self.st()["place"]
        self.assertIsNotNone(ps["fit"], ps["fit_words"])
        shifts = TRUTH["csv"][name]["site_shift_px"]
        worst_off = 0.0
        for s, off, ok in ps["fit"]["sites"]:
            want = shifts.get(str(s), [0, 0])
            e = max(abs(off[0] - want[0]), abs(off[1] - want[1]))
            worst_off = max(worst_off, e)
            self.assertTrue(ok, (s, ps["fit_words"]))
            self.assertLess(e, 1.0, (s, off, want))
        sys.stderr.write("[placing] fit %s %s: %s; offsets within %.2f px of the shifts\n" % (
            name, ca, ps["fit_words"], worst_off))
        self.assertTrue(self.tab.act_place("use"))
        self.idle()
        offs = self.app.ws.site_offsets(did, ca)
        got = {int(s): (float(x), float(y)) for s, x, y in zip(offs["site"], offs["offset_x"], offs["offset_y"])}
        for s, want in shifts.items():
            self.assertLess(max(abs(got[int(s)][0] - want[0]), abs(got[int(s)][1] - want[1])), 1.0)
        # every site placed by the stored placement and its own offset lands on its pads
        for s in TRUTH["csv"][name]["careareas"][ca]["sites"]:
            self.tab.act_place("set_site", site=s)
            self.idle()
            self.assertLess(self.placed_error(name, s), 0.5, s)
        # the refinement (a process job)
        self.assertTrue(self.tab.act_place("refine"))
        self.idle()
        ps = self.st()["place"]
        self.assertIsNotNone(ps["refined"], ps["refine_words"])
        self.assertTrue(ps["refined_stored"])
        worst_ref = 0.0
        for r in self.tab.place.refined.sites:
            ok = np.asarray(r.found, dtype=bool)
            e = float(np.abs(r.refined_px[ok] - truth_px(name, r.site)[ok]).max())
            worst_ref = max(worst_ref, e)
        sys.stderr.write("[placing] refine %s %s: %s; refined within %.3f px of the truth\n" % (
            name, ca, ps["refined"]["summary"], worst_ref))
        self.assertLess(worst_ref, 0.5)
        self.assertGreater(ps["positions_listed"], 0)
        self.assertIn("layers", ps)
        self.assertIn(("refined", len(truth_px(name, ps["site"]))), [tuple(x) for x in ps["layers"]])
        # the score and its offset map; then Accept
        self.assertTrue(self.tab.act_place("score"))
        self.idle()
        ps = self.st()["place"]
        self.assertIsNotNone(ps["score"], ps["score_words"])
        self.assertTrue(ps["score"]["above"], ps["score_words"])
        self.assertIsNotNone(ps["map"], ps["map_words"])
        sys.stderr.write("[placing] score %s %s: %s | map: %s\n" % (name, ca, ps["score_words"], ps["map_words"]))
        self.assertTrue(self.tab.act_place("accept"))
        self.idle()
        ps = self.st()["place"]
        self.assertTrue(ps["accepted"], ps["proof_words"])
        self.assertTrue(self.app.ws.placement_accepted(did, ca).accepted)
        sys.stderr.write("[placing] accepted: %s\n" % ps["proof_words"])

    def test_2_the_map_decides_a_flip_the_profiles_cannot(self):
        """LOT06_W01 (turn 90, flip x; E-480): a placement stored with the right turn and offset but no flip is
        scored; the offset map decides flip x; "Use the map's peak" puts it on screen, Use stores it, and every
        position sits on its pad."""
        import dataclasses
        name = "LOT06_W01"
        did = self.ids[name]
        for ca in ("LE500", "LE1000"):
            site = TRUTH["csv"][name]["careareas"][ca]["sites"][0]
            wrong = dataclasses.replace(truth_placement(name, ca), flip="none")
            self.app.ws.set_placement(did, ca, wrong, set_by="test")
            for s, off in TRUTH["csv"][name]["site_shift_px"].items():
                if int(s) in TRUTH["csv"][name]["careareas"][ca]["sites"]:
                    self.app.ws.set_site_offset(did, int(s), off, carearea=ca)
            self.open_place(name, ca, site)
            e0 = self.placed_error(name, site)
            self.assertTrue(self.tab.act_place("score"))
            self.idle()
            ps = self.st()["place"]
            sys.stderr.write("[placing] %s %s stored with flip none (%.1f px off): score: %s | map: %s\n" % (
                name, ca, e0, ps["score_words"], ps["map_words"]))
            self.assertIsNotNone(ps["map"], ps["map_words"])
            if not ps["map"]["flip_decided"]:
                # the check feature the user picks next from the ranking (a feature that cannot tell neighbours
                # apart says so and chooses nothing)
                self.assertNotIn("flip x", ps["map_words"].split("stands")[-1])
                for chk in list(self.tab.place.check_cb.cget("values"))[1:]:
                    if chk == ps["score"]["check"]:
                        continue
                    self.assertTrue(self.tab.act_place("score", check=chk))
                    self.idle()
                    ps = self.st()["place"]
                    sys.stderr.write("[placing]   check %s: %s\n" % (chk, ps["map_words"]))
                    if ps["map"]["flip_decided"]:
                        break
            self.assertTrue(ps["map"]["flip_decided"], ps["map_words"])
            self.assertEqual(ps["map"]["flip"][1], "x", ps["map_words"])
            self.assertTrue(self.tab.act_place("use_map"))
            self.idle()
            e1 = self.placed_error(name, site)
            sys.stderr.write("[placing] %s %s after the map's peak: %.3f px; %s\n" % (
                name, ca, e1, self.st()["place"]["work"]))
            self.assertLess(e1, 0.5)
            self.assertTrue(self.tab.act_place("use"))
            self.idle()
            self.assertEqual(self.app.ws.placement(did, ca).flip, "x")


class MarkerBudgetTest(unittest.TestCase):
    def test_600_markers_on_a_2048_image(self):
        """ui.md 9 / D-54: 600 markers on a 2048 px image: a render, a pick (hover), a drag step and a site step
        (a new image and its markers) each within 50 ms of the Tk thread."""
        import numpy as np
        from PIL import Image

        from semlab.ui.widgets.placeview import marked_image_class
        from tests.ui.helpers import background_root, check_budget, idle_lateness
        root = background_root("1280x775")
        try:
            v = marked_image_class()(root, width=900, height=700)
            v.pack(fill="both", expand=True)
            rng = np.random.RandomState(3)
            img = Image.fromarray(rng.randint(0, 255, (2048, 2048)).astype(np.uint8), "L")
            img2 = Image.fromarray(rng.randint(0, 255, (2048, 2048)).astype(np.uint8), "L")
            g = np.stack(np.meshgrid(np.arange(30) * 64 + 60.0, np.arange(20) * 96 + 60.0), -1).reshape(-1, 2)
            rgb = rng.randint(0, 255, (600, 3)).astype(np.uint8)
            root.update()
            base0 = idle_lateness(root)
            times = {}
            t0 = time.perf_counter()
            v.set_image(img)
            v.set_layers([{"name": "p", "px": g, "rgb": rgb, "style": "dot", "r": 3.5}])
            v.redraw()
            root.update_idletasks()
            times["render"] = (time.perf_counter() - t0) * 1000.0
            self.assertEqual(v.drawn_marks, 600)
            c = v.to_canvas(g[100])[0]
            t0 = time.perf_counter()
            hit = v._hit(float(c[0]), float(c[1]))
            times["pick"] = (time.perf_counter() - t0) * 1000.0
            self.assertEqual(hit, ("mark", 0, 100))
            t0 = time.perf_counter()
            v.set_layers([{"name": "p", "px": g + [7.0, -3.0], "rgb": rgb, "style": "dot", "r": 3.5}])
            v.redraw()
            root.update_idletasks()
            times["drag"] = (time.perf_counter() - t0) * 1000.0
            t0 = time.perf_counter()
            v.set_image(img2)
            v.set_layers([{"name": "p", "px": g, "rgb": rgb, "style": "ring", "r": 4.5}])
            v.redraw()
            root.update_idletasks()
            times["site"] = (time.perf_counter() - t0) * 1000.0
            base1 = idle_lateness(root)
            worst = max(times.values())
            what = "600 markers on 2048 px: render %.1f, pick %.1f, drag %.1f, site step %.1f ms (budget 50)" % (
                times["render"], times["pick"], times["drag"], times["site"])
            sys.stderr.write("[placing] %s\n" % what)
            check_budget(self, worst < 50.0, what, [base0, base1],
                         readings=[("ui.place_markers_600.%s" % k, val, 50.0) for k, val in sorted(times.items())])
        finally:
            root.destroy()


class QaFindingsTest(PlacedApp):
    """qa's window acceptance (W8-qa-image-acceptance) of the Place page."""

    def test_1_the_roi_belongs_to_its_images(self):
        """E-522: a drawn ROI is said while in force ("ROI 448 x 448 px of 2048 x 2048"), stays across the sites of
        its csv and care area, and goes back to Whole when the care area or the csv (the folder) changes: a leftover
        ROI never reads another csv's profiles."""
        tab = self.tab
        name = "LOT05_W01"
        cas = sorted(TRUTH["csv"][name]["careareas"])
        sites = TRUTH["csv"][name]["careareas"][cas[0]]["sites"]
        ps = self.open_place(name, cas[0], sites[0])
        w, h = (int(v) for v in ps["size"])
        box = (10, 12, 10 + w // 2, 12 + h // 3)
        tab.act_place("set_roi", box=box)
        self.idle()
        ps = self.st()["place"]
        want = "ROI %d x %d px of %d x %d" % (w // 2, h // 3, w, h)
        sys.stderr.write("[placing] ROI in force: %r; words %r\n" % (ps["roi_words"], ps["words"][:120]))
        self.assertEqual(tuple(ps["roi"]), box)
        self.assertTrue(ps["roi_words"].startswith(want), ps["roi_words"])
        self.assertTrue(ps["words"].startswith(want), ps["words"])
        # another site of the same csv and care area: the ROI stays, and says so
        tab.act_place("set_site", site=sites[1])
        self.idle()
        ps = self.st()["place"]
        self.assertEqual(tuple(ps["roi"]), box)
        self.assertTrue(ps["words"].startswith(want), ps["words"])
        # another care area: Whole
        tab.act_place("set_carearea", ca=cas[1])
        self.idle()
        ps = self.st()["place"]
        self.assertIsNone(ps["roi"])
        self.assertEqual(ps["roi_words"], "")
        self.assertFalse(ps["words"].startswith("ROI "), ps["words"])
        # an ROI again, then another csv (another folder): Whole
        tab.act_place("set_roi", box=box)
        self.idle()
        self.assertEqual(tuple(self.st()["place"]["roi"]), box)
        ps = self.open_place("LOT05_W02", cas[1])
        self.assertIsNone(ps["roi"], ps["words"])
        self.assertFalse(ps["words"].startswith("ROI "), ps["words"])
        tab.act_place("leave")
        self.idle()

    def test_2_no_flip_proposed_by_a_blind_feature_or_an_untold_turn(self):
        """E-523: LOT06_W01 LE1000 (truth turn 90, flip x; a square grid, the profiles cannot tell the turn): the
        four flips at turn 0 are shown but no flip is proposed while the turn is untold, and GLR_TCD_L0 (the
        fixture's feature that cannot tell neighbours apart) is never the check. The user's Turn 90 settles the turn:
        the flips are scored again about it, and a proposal, when made, is the truth's."""
        from semlab.ui.placing_jobs import way_of
        name, ca = "LOT06_W01", "LE1000"
        t = TRUTH["csv"][name]["careareas"][ca]["placement"]
        site = TRUTH["csv"][name]["careareas"][ca]["sites"][0]
        ps = self.open_place(name, ca, site)
        tp = truth_px(name, site)
        self.tab.act_place("pick", row_px=float(tp[0, 1]), col_px=float(tp[0, 0]), index=0)
        self.idle()
        ps = self.st()["place"]
        fs = ps["flip_scores"]
        sys.stderr.write("[placing] E-523 at the pick: turn %s; %s\n" % (ps["turn"], fs and fs["words"]))
        self.assertIsNotNone(fs, ps["words"])
        self.assertNotEqual(fs["check"], "GLR_TCD_L0", fs["words"])
        if ps["turn"] is None or ps["turn"][0] is None:
            self.assertFalse(fs["turn_told"])
            self.assertFalse(fs["told"], fs["words"])
            self.assertIn("the turn is not told", fs["words"])
            self.assertNotIn("pick it", fs["words"])
        # the user settles the turn: the four flips again about it
        self.tab.act_place("turn")
        self.idle()
        ps = self.st()["place"]
        fs = ps["flip_scores"]
        sys.stderr.write("[placing] E-523 after Turn 90: %s\n" % (fs and fs["words"]))
        self.assertIsNotNone(fs, ps["words"])
        self.assertTrue(fs["turn_told"])
        self.assertEqual(float(fs["turn"]) % 180.0, float(t["turn_deg"]) % 180.0)
        self.assertNotEqual(fs["check"], "GLR_TCD_L0", fs["words"])
        if fs["told"]:
            self.assertEqual(fs["best"], way_of(float(t["turn_deg"]), str(t["flip"])), fs["words"])
        self.tab.act_place("leave")
        self.idle()

    def test_2b_turn_zero_ok_settles_an_untold_turn_in_one_press(self):
        """W8-ui-posfeat-rest: with an untold turn, keeping turn 0 took Turn 90 twice. "Turn 0 ok" (always there, beside
        Flip; only its state changes) says the turn on screen is right: the turn is told, the placement is the same,
        the four flips are scored again about it and no flip is proposed by it alone."""
        name, ca = "LOT06_W01", "LE1000"
        site = TRUTH["csv"][name]["careareas"][ca]["sites"][0]
        ps = self.open_place(name, ca, site)
        place = self.tab.place
        btn = place.turn_ok_btn

        def box():
            self.app.root.update_idletasks()
            return (btn.winfo_ismapped(), btn.winfo_x(), btn.winfo_y(), btn.winfo_width(), btn.winfo_height(),
                    place.flip_cb.winfo_x(), place.flip_cb.winfo_width())
        empty = box()
        self.assertTrue(empty[0], "the control is there before any pick")
        self.assertFalse(ps["turn_ok"] and ps["turn_told"], ps["turn_told"])
        tp = truth_px(name, site)
        self.tab.act_place("pick", row_px=float(tp[0, 1]), col_px=float(tp[0, 0]), index=0)
        self.idle()
        ps = self.st()["place"]
        if ps["turn_told"]:
            self.skipTest("the profiles tell the turn on this site: nothing to settle")
        self.assertTrue(ps["turn_ok"], "enabled while the turn is untold")
        self.assertFalse(ps["flip_scores"]["turn_told"])
        picked = box()
        work, turn = dict(ps["work"]), ps["turn"]
        self.assertTrue(self.tab.act_place("turn_ok"))
        self.idle()
        ps = self.st()["place"]
        fs = ps["flip_scores"]
        sys.stderr.write("[placing] Turn 0 ok: %s\n" % (fs and fs["words"]))
        self.assertTrue(ps["turn_told"])
        self.assertFalse(ps["turn_ok"], "nothing left to say once the turn is told")
        self.assertIsNotNone(fs, ps["words"])
        self.assertTrue(fs["turn_told"])
        self.assertNotIn("the turn is not told", fs["words"])
        self.assertEqual(ps["work"], work)                        # nothing turned
        self.assertEqual(ps["turn"], turn)
        self.assertEqual(float(fs["turn"]) % 180.0, float(work["rotation"]) % 180.0)
        self.assertFalse(self.tab.act_place("turn_ok"), "told already")
        after = box()
        self.assertEqual(empty, picked)                           # D-55: the control never moved a thing
        self.assertEqual(picked, after)
        self.tab.act_place("leave")
        self.idle()
        self.assertEqual(self.app.errors, [])

    def test_3_a_typed_pixel_size_wins_and_clears(self):
        """D-56 with the owner's answer (E-527): the pixel size field shows the size in force and where it comes
        from; a typed size is passed to the pin and wins (the stored scale and the words change, the fit said beside
        it, not refused); cleared, the automatic choice is back. Nothing moves."""
        tab = self.tab
        name = "LOT05_W01"
        ca = sorted(TRUTH["csv"][name]["careareas"])[0]
        site = TRUTH["csv"][name]["careareas"][ca]["sites"][0]
        self.open_place(name, ca, site)
        tp = truth_px(name, site)
        tab.act_place("pick", row_px=float(tp[0, 1]), col_px=float(tp[0, 0]), index=0)
        self.idle()
        place = tab.place
        widgets = (place.pixel_entry, place.pixel_src, place.img, place.words, place.scale_entry, place.csv_label)

        def boxes():
            place.frame.update_idletasks() if hasattr(place, "frame") else tab.frame.update_idletasks()
            return [(w.winfo_rootx(), w.winfo_rooty(), w.winfo_width(), w.winfo_height()) for w in widgets]
        before = boxes()
        ps = self.st()["place"]
        k_auto = float(ps["work"]["scale_x"])
        num, src, whole = ps["pixel"]
        sys.stderr.write("[placing] pixel size automatic: field %r %r (%s); scale %.6g; %s\n" % (
            num, src, whole, k_auto, ps["scale_words"]))
        self.assertTrue(src.startswith("nm/px"), src)
        self.assertNotIn("typed", src)
        self.assertTrue(ps["scale_words"], ps["pin_words"])
        self.assertIn(ps["scale_words"], ps["words"])
        nm_auto = float(num)
        # typed 0.8 nm/px: the scale is the typed one's, the fit said beside it
        self.assertTrue(tab.act_place("set_pixel", text="0.8"))
        self.idle()
        ps = self.st()["place"]
        k_typed = float(ps["work"]["scale_x"])
        sys.stderr.write("[placing] typed 0.8 nm/px: scale %.6g (automatic %.6g at %s nm/px); %s\n" % (
            k_typed, k_auto, nm_auto, ps["scale_words"]))
        self.assertAlmostEqual(k_typed / k_auto, nm_auto / 0.8, places=6)
        self.assertEqual(ps["pixel"][1], "nm/px typed")
        self.assertEqual(ps["pixel_field"], "0.8")
        self.assertTrue(ps["scale_words"].startswith("Typed 0.8 nm/px gives "), ps["scale_words"])
        self.assertIn("the fit reads", ps["scale_words"])
        self.assertIn(ps["scale_words"], ps["words"])
        tab.act_place("use")
        self.idle()
        stored = self.app.ws.placement(self.ids[name], ca)
        self.assertAlmostEqual(float(stored.scale_x) / k_typed, 1.0, places=9)
        self.assertEqual(boxes(), before)
        # cleared: the automatic choice again
        self.assertTrue(tab.act_place("set_pixel", text=""))
        self.idle()
        ps = self.st()["place"]
        self.assertIsNone(ps["pixel_typed"])
        self.assertAlmostEqual(float(ps["work"]["scale_x"]) / k_auto, 1.0, places=9)
        self.assertEqual(ps["pixel"][1], src)
        self.assertFalse(ps["scale_words"].startswith("Typed"), ps["scale_words"])
        tab.act_place("use")
        self.idle()
        self.assertAlmostEqual(float(self.app.ws.placement(self.ids[name], ca).scale_x) / k_auto, 1.0, places=9)
        self.assertEqual(boxes(), before)
        # not a number: said, nothing changes
        self.assertFalse(tab.act_place("set_pixel", text="abc"))
        self.assertIn("positive number of nm per pixel", self.st()["place"]["words"])
        tab.act_place("leave")
        self.idle()


if __name__ == "__main__":
    unittest.main()
