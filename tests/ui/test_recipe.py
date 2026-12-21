"""W11-ui-recipe on the `fsw_recipe` fixture (sample_data/fsw_recipe, truth.json "fsw_recipe": LOT11_W01..W08, one csv a
wafer, W05 of another image size, W02 site 3 and W04 site 2 planted to fail the per-site gate, LOT11_W07 / W08 held out).

Step 5 "Recipe and batch" of the Image features tab: Keep as recipe, the recipe list, the batch (one `apply_to_csv` per csv in
the process pool, stored in the order builder-ml gives), the result table and its skipped sites, Cancel, Run refused again,
and the step bar (numbered, finished steps checked). Own workspace; every window is App(test_mode=True), cloaked (D-18).
The tests are numbered: each leaves what the next one reads.
"""
import json
import os
import sys
import unittest

from tests.ui.fixtures import ROOT
from tests.ui.test_placing import PlacedApp

FSWR = os.path.join(ROOT, "sample_data", "fsw_recipe")
CA = "LE500"
CHECK = "GLR_FSW_L0"
ROI_X = (0, 0, 1293, 825)
ROI_Y = (80, 0, 1200, 825)
SIZES = ("1920x1080", "2048x1152")
NAMES = ["LOT11_W%02d" % i for i in range(1, 9)]
RECIPE = "strip minus ground"


def say(text):
    sys.stderr.write("[recipe] %s\n" % text)


class Ctx(object):
    """A thread job's ctx for a job called in the test thread."""
    def check(self):
        return None

    def progress(self, *a, **k):
        return None


class RecipeApp(PlacedApp):
    SOURCE = FSWR

    def R(self):
        return self.st()["recipe"]

    @property
    def rec(self):
        return self.tab.recipe

    def shot(self, name, busy=False):
        out = os.environ.get("SEMLAB_CAPTURE_DIR")
        if not out:
            return
        from tests.ui.helpers import settle
        from semlab.ui import background as bg
        os.makedirs(out, exist_ok=True)
        for size in SIZES:
            self.app.root.geometry(size)
            if busy:                    # a job is held on purpose: only draw, do not wait for idle
                for _ in range(6):
                    self.app.root.update_idletasks()
                    self.app.root.update()
            else:
                settle(self.app, rounds=1)
            bg.capture(self.app.root).save(os.path.join(out, "%s_%s.png" % (name, size)))

    def compare_boxes(self):
        """{size: {widget: (x, y, w, h)}} of the comparison page's parts at both sizes, and what is cut or scrolls there."""
        from tests.ui.helpers import settle
        c = self.cmp()
        parts = (("setup", c.setup_card), ("pairs", c.pairs_card), ("variants", c.var_card), ("folds", c.fold_card),
                 ("says", c.sentence_card), ("table", c.table), ("chart", c.chart))
        out = {}
        for size in SIZES:
            self.app.root.geometry(size)
            settle(self.app, rounds=1)
            out[size] = {"boxes": dict((n, (w.winfo_rootx(), w.winfo_rooty(), w.winfo_width(), w.winfo_height()))
                                       for n, w in parts),
                         "state": c.page_state()}
        return out

    def wait_run(self, timeout=240):
        import time
        end = time.time() + timeout
        while time.time() < end:
            self.idle(60)
            if not self.R()["running"]:
                return
        self.fail("the batch did not finish: %s" % self.R()["progress"])

    def row(self, name):
        return next(r for r in self.R()["results"] if r[0] == name)


class RecipeBatchTest(RecipeApp):
    def test_1_the_first_csv_is_made_by_hand_and_kept_as_a_recipe(self):
        tab, ws, did = self.tab, self.app.ws, self.ids["LOT11_W01"]
        tab.test_action("select_folders", folders=[self.folder_of("LOT11_W01")])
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
        tab.act_place("set_check", name=CHECK)
        self.idle()
        self.assertTrue(tab.act_place("set_lines_roi", which="x", box=ROI_X))
        self.idle()
        self.assertTrue(tab.act_place("set_lines_roi", which="y", box=ROI_Y))
        self.idle()
        tab.act_place("propose_lines")
        self.idle(300)
        tab.act_place("use")
        self.idle()
        tab.act_place("refine")
        self.idle(600)
        self.assertTrue(tab.act_place("score"))
        self.idle(300)
        self.assertTrue(tab.act_place("accept"))
        self.idle()
        self.assertTrue(ws.placement_accepted(did, CA).accepted)
        # the step bar: three steps finished, checked
        marks = self.st()["steps"]["marks"]
        say("step bar marks %s, shown %s" % (marks, self.st()["steps"]["shown"]))
        self.assertEqual([k for k in ("place", "refine", "proof") if marks[k]], ["place", "refine", "proof"])
        self.assertEqual(self.st()["steps"]["shown"]["place"], "1 Place")
        tab.test_action("set_page", page="posfeat")
        self.idle()
        tab.act_posfeat("set_carearea", ca=CA)
        self.idle()
        pf = self.st()["posfeat"]
        self.assertIsNotNone(pf["mean"], pf["mean_error"])
        ox, oy = pf["mean"]["origin"]
        self.assertTrue(tab.act_posfeat("add_roi", name="strip3", box=(ox - 4, oy - 1, ox + 5, oy + 2)),
                        self.st()["posfeat"]["roi_words"])
        self.assertTrue(tab.act_posfeat("add_roi", name="dn", box=(ox - 4, oy + 8, ox + 5, oy + 11)),
                        self.st()["posfeat"]["roi_words"])
        tab.act_posfeat("reference", name="dn")
        tab.act_posfeat("set_norm", norm="ref_sub")
        self.assertTrue(tab.act_posfeat("keep_rois"))
        self.idle()
        tab.act_posfeat("set_channels", channels=[pf["mean"]["channel"]])
        self.assertTrue(tab.act_posfeat("compute"), self.st()["posfeat"]["why_not"])
        self.idle(300)
        kept = ws.position_features(did, CA)
        self.assertTrue(kept, kept.stale if kept is not None else "none kept")
        self.assertEqual(self.st()["steps"]["marks"]["posfeat"], "✓")
        # step 5: Keep as recipe from this csv
        self.assertTrue(tab.act_step("recipe"))
        self.idle()
        self.assertEqual(self.st()["page"], "recipe")
        self.assertEqual(self.R()["recipes"], [])
        self.assertTrue(self.rec.act_keep(name=RECIPE))
        self.idle()
        R = self.R()
        say("recipes %s; notice %r" % (R["recipes"], R["notice"]))
        self.assertEqual([r[0] for r in R["recipes"]], [RECIPE])
        self.assertEqual(R["selected"], RECIPE)
        self.assertTrue(any("Structure: Lines between bars" in x for x in R["detail"]), R["detail"])
        self.assertTrue(any("Not in the recipe" in x for x in R["detail"]))
        # E-601: the refine was made with automatic smoothing; the recipe keeps it as typed (None), and the polarities
        fp = ws.recipe(RECIPE).fingerprint
        self.assertIsNone(fp["refine"]["smooth_px"], fp["refine"])
        self.assertIn(fp["placing"]["polarity_x"], ("dark", "bright"))
        # Delete is off with its reason: the csv's own table carries the digest
        ok, why = R["buttons"]["delete"]
        self.assertFalse(ok)
        self.assertIn("use the recipe's digest", why)
        self.assertEqual(self.app.errors, [])

    def test_2_keep_is_refused_with_the_stores_words_and_rename_works(self):
        tab = self.tab
        tab.test_action("select_folders", folders=[self.folder_of("LOT11_W02")])
        self.idle()
        self.assertTrue(self.rec.act_keep(name="x"))
        self.idle()
        R = self.R()
        say("keep on a csv with nothing: %s" % R["notice"])
        self.assertIn("keeps no image features", R["notice"])
        self.assertEqual([r[0] for r in R["recipes"]], [RECIPE])
        self.assertTrue(self.rec.act_rename(new="strip less ground"))
        self.idle()
        self.assertEqual(self.R()["selected"], "strip less ground")
        self.assertTrue(self.rec.act_rename(new=RECIPE))
        self.idle()
        self.assertEqual(self.R()["selected"], RECIPE)

    def test_3_the_batch_on_the_whole_set(self):
        rec = self.rec
        self.shot("batch_empty")
        self.assertTrue(rec.act_choose(csv=NAMES))
        self.idle()
        R = self.R()
        self.assertEqual(len(R["chosen"]), 8)
        self.assertEqual(R["buttons"]["run"][0], True, R["buttons"]["run"])
        # the care area's ROI set is the recipe's: nothing to replace, no question
        self.shot("batch_ready")
        import threading
        from unittest import mock
        from semlab.ui import recipe_jobs as _rj
        gate = threading.Event()
        real_store = _rj.store_job

        def held(ctx, *a, **k):          # the first csv waits, so the shot is of a batch under way
            gate.wait(60)
            return real_store(ctx, *a, **k)
        with mock.patch.object(_rj, "store_job", held):
            self.assertTrue(rec.act_run(replace=False))
            self.assertTrue(rec.running)
            self.shot("batch_running", busy=True)
            gate.set()
            self.wait_run()
        R = self.R()
        self.assertEqual(self.app.errors, [])
        for r in R["results"]:
            say("%s: %s, sites %s, score %s chance %s, lines %s of %s, worst %s, %.1f s; %s" % (
                r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7], r[8] or 0.0, r[9][:110]))
        say("progress: %s" % R["progress"])
        by = dict((r[0], r) for r in R["results"])
        self.assertEqual([r[0] for r in R["results"]], NAMES, "the rows are in the order chosen")
        self.assertEqual(by["LOT11_W01"][1], "already holds")
        self.assertEqual(by["LOT11_W05"][1], "refused")
        self.assertIn("another image size", by["LOT11_W05"][9])
        self.assertIn("1441 x 881", by["LOT11_W05"][9])
        for n in NAMES:
            if n not in ("LOT11_W01", "LOT11_W05"):
                self.assertEqual(by[n][1], "done", (n, by[n][9]))
        ws = self.app.ws
        for n in ("LOT11_W02", "LOT11_W04"):
            say("skipped %s: %s" % (n, dict(ws.site_gates(self.ids[n], CA).attrs["skipped"])))
        self.assertEqual(by["LOT11_W02"][2], "3 / 1")
        self.assertEqual(by["LOT11_W04"][2], "3 / 1")
        self.assertEqual(by["LOT11_W03"][2], "4 / 0")
        sk2 = dict(ws.site_gates(self.ids["LOT11_W02"], CA).attrs["skipped"])
        sk4 = dict(ws.site_gates(self.ids["LOT11_W04"], CA).attrs["skipped"])
        self.assertEqual(sorted(sk2), [3])
        self.assertEqual(sorted(sk4), [2])
        self.assertIn("not above chance", sk2[3])
        self.assertIn("placed by the grid", sk4[2])       # W15 round 6: builder-ml's words for a die that lost lines
        # a csv that was run holds the recipe's features
        # (E-601: smoothing automatic, passed as typed, no `> 0` workaround: every csv the batch finished holds it)
        for n in NAMES:
            if by[n][1] == "done":
                h = ws.recipe_holds(RECIPE, self.ids[n])
                self.assertTrue(h.holds, (n, h.words))
        h3 = ws.recipe_holds(RECIPE, self.ids["LOT11_W03"])
        self.assertTrue(h3.holds, h3.words)
        # the row of W02 lists its skipped site with the reason
        self.assertTrue(rec.act_select_result("LOT11_W02"))
        self.assertEqual([s for s, _w in self.R()["skipped"]], [3])
        # the date, the csv name and the digest of the recipe list, and every cell of the result table, are read whole
        from tests.ui.helpers import settle
        for size in SIZES:
            self.app.root.geometry(size)
            settle(self.app, rounds=1)
            self.assertEqual(self.R()["cut_cells"], [], "%s: cut cells" % size)
        by = dict((r[0], r) for r in self.R()["results"])
        self.assertEqual((by["LOT11_W01"][1], by["LOT11_W01"][6], by["LOT11_W01"][5]), ("already holds", None, None))
        # the counts are the csv's rows and the lines of its images, summed over the sites counted: 4 sites of 30 rows (a site
        # holds 30 rows of 20 columns): 120 / 120; W04's site 2 shows 28 lines of its 30, and
        # builder-ml (1d70504) counts the 2 the grid placed as found: 120 / 120
        self.assertEqual((by["LOT11_W03"][6], by["LOT11_W03"][5]), (120, 120))
        self.assertEqual((by["LOT11_W04"][6], by["LOT11_W04"][5]), (120, 120))
        self.shot("batch_done")
        # the recipe is used by the stored tables now: Delete stays off
        self.assertFalse(self.R()["buttons"]["delete"][0])

    def test_4_a_second_run_computes_nothing_again_and_refused_can_be_run_again(self):
        rec = self.rec
        self.assertTrue(rec.act_run(replace=False))
        self.wait_run()
        by = dict((r[0], r) for r in self.R()["results"])
        for n in NAMES:
            want = "refused" if n == "LOT11_W05" else "already holds"
            self.assertEqual(by[n][1], want, (n, by[n][9]))
        self.assertEqual(by["LOT11_W02"][2], "3 / 1")
        self.assertTrue(rec.act_rerun_refused())
        self.wait_run()
        rows = self.R()["results"]
        self.assertEqual([(r[0], r[1]) for r in rows if r[1] == "refused"], [("LOT11_W05", "refused")])
        self.assertEqual(self.app.errors, [])

    def test_5_a_double_click_opens_the_csv_or_the_site_on_the_place_step(self):
        rec, tab = self.rec, self.tab
        self.assertTrue(rec.act_open_result("LOT11_W02"))
        self.idle()
        self.assertEqual(self.st()["step"], "place")
        self.assertEqual(self.st()["place"]["dataset_id"] if "dataset_id" in self.st()["place"] else tab.place.did,
                         self.ids["LOT11_W02"])
        tab.act_step("recipe")
        self.idle()
        self.assertTrue(rec.act_select_result("LOT11_W02"))
        self.assertTrue(rec.act_open_site(site=3))
        self.idle(300)
        for _ in range(30):
            self.idle(60)
            if tab.place.site == 3:
                break
        self.assertEqual(tab.place.did, self.ids["LOT11_W02"])
        self.assertEqual(tab.place.site, 3)
        tab.act_step("recipe")
        self.idle()

    def test_6_cancel_marks_the_rest_cancelled_and_keeps_what_was_stored_whole(self):
        import time
        rec, ws = self.rec, self.app.ws
        # a recipe run on csv with their features cleared, so each one is run
        for n in ("LOT11_W06", "LOT11_W07", "LOT11_W08"):
            ws.clear_position_features(self.ids[n], CA)
        self.assertTrue(rec.act_choose(csv=["LOT11_W06", "LOT11_W07", "LOT11_W08"]))
        self.idle()
        self.assertTrue(rec.act_run(replace=False))
        end = time.time() + 120
        self.assertTrue(rec.running)
        self.assertTrue(rec.act_cancel(), "Cancel is on while the batch runs")
        self.wait_run()
        states = [r[1] for r in self.R()["results"]]
        say("after Cancel: %s" % states)
        self.assertIn("cancelled", states)
        self.assertEqual(self.app.errors, [])
        for r in self.R()["results"]:
            if r[1] == "done":
                self.assertTrue(ws.recipe_holds(RECIPE, self.ids[r[0]]).holds, r[0])
        self.assertEqual(self.R()["buttons"]["run"][0], True)

    # ---------------------------------------------------------------------------------------------- C: the Model tab
    def _features(self, name="LOT11_W03"):
        t = self.app.ws.position_features(self.ids[name], CA)
        return [c for c in t.table.columns if str(c).startswith("IMG_") and c not in ("IMG_DX", "IMG_DY")][:3]

    def test_7_a_model_keeps_the_digest_of_its_image_features_and_csv_that_differ_refuse_the_training(self):
        from semlab.ml import MlError
        from semlab.ui.tabs import model_jobs as mj
        ws = self.app.ws
        rec = self.rec
        self.assertTrue(rec.act_choose(csv=["LOT11_W06", "LOT11_W07", "LOT11_W08"]))
        self.idle()
        self.assertTrue(rec.act_run(replace=False))
        self.wait_run()
        feats = self._features()
        self.assertTrue(feats, "the recipe's csv keep image features")
        ids = [self.ids[n] for n in ("LOT11_W03", "LOT11_W06", "LOT11_W08")]
        record = mj.image_record_job(Ctx(), ws, ids, CA, ["GLR_FSW_L0"] + feats)
        digest = ws.recipe(RECIPE).digest
        self.assertEqual(sorted(record), [CA])
        self.assertEqual(record[CA]["digest"], digest)
        self.assertEqual(record[CA]["recipe"], RECIPE)
        self.assertTrue(record[CA]["fingerprint"])
        self.assertEqual(mj.image_record_job(Ctx(), ws, ids, CA, ["GLR_FSW_L0"]), {}, "no image feature: no record")
        self.assertEqual(mj.image_record_job(Ctx(), ws, ids, CA, ["IMG_DX"]), {}, "a move carries no digest")
        ws.clear_position_features(self.ids["LOT11_W08"], CA)
        with self.assertRaises(MlError) as cm:
            mj.image_record_job(Ctx(), ws, ids, CA, feats)
        say("training refusal: %s" % cm.exception)
        self.assertIn("LOT11_W08", str(cm.exception))
        self.assertIn("refused", str(cm.exception))

    def test_8_the_digest_use_follows_the_model_and_a_used_recipe_is_not_deleted(self):
        from unittest import mock
        from semlab.ui import models_jobs as mjobs
        ws = self.app.ws
        digest = ws.recipe(RECIPE).digest

        class Reg(object):
            """What models_jobs reads of the registry: image_uses (builder-ml's) and rename / delete."""
            def __init__(self):
                self.rows = [("m1 v1", digest, CA)]

            def image_uses(self, name=None, version=None):
                return [r for r in self.rows if name is None or r[0].rsplit(" v", 1)[0] == name]

            def rename(self, name, new):
                self.rows = [("%s v%s" % (new, r[0].rsplit(" v", 1)[1]), r[1], r[2]) for r in self.rows]

            def delete(self, name, version=None):
                self.rows = []
        reg = Reg()
        with mock.patch.object(mjobs, "registry_of", lambda w: reg):
            mjobs._register_uses(ws, reg, "m1", 1)
            self.assertEqual(ws.recipe_users(RECIPE)["models"], ["m1 v1"])
            self.rec.act_reload()
            self.idle()
            self.assertFalse(self.R()["buttons"]["delete"][0], "Delete is off while the recipe is used")
            self.assertEqual(mjobs.rename_job(Ctx(), ws, "m1", "m2"), "m2")
            self.assertEqual(ws.recipe_users(RECIPE)["models"], ["m2 v1"], "a rename moves the registration")
            mjobs.delete_job(Ctx(), ws, "m2", None)
            self.assertEqual(ws.recipe_users(RECIPE)["models"], [], "a deleted model frees the recipe")

    def test_9_a_refusal_at_prediction_names_csv_feature_and_difference_and_offers_the_recipe(self):
        import types
        from semlab.ui import predict_jobs as pj
        ws = self.app.ws
        feats = self._features()
        record = {CA: {"digest": "0123456789abcdef", "fingerprint": "", "recipe": RECIPE}}
        model = types.SimpleNamespace(features=["GLR_FSW_L0"] + feats, image_recipes=record)
        base = types.SimpleNamespace(name="LOT11_W06", sources=[])
        check, ids = pj.image_check_of(ws, model, base, None, self.ids["LOT11_W06"], CA)
        self.assertFalse(check.ok)
        txt = check.refused["LOT11_W06"]
        say("prediction refusal: %s" % txt)
        self.assertIn("LOT11_W06", txt)
        self.assertIn(feats[0], txt)
        self.assertIn("other settings", txt)
        exc = pj.Refused(txt, fix="recipe", csv=[self.ids["LOT11_W06"]], recipe=RECIPE)
        page = self.app.tab("experiments").page
        page._failed(exc, "")
        st = page.page_state()
        self.assertEqual(st["fix"], "recipe")
        self.assertEqual(st["recipe_button"], "Apply recipe %s to these csv" % RECIPE)
        type(self).refusal = exc        # shot at the end of the last test, when an experiment can be chosen
        self.app.select_tab("experiments")
        self.assertTrue(page.act_apply_recipe())
        self.idle(120)
        self.assertEqual(self.st()["step"], "recipe")
        for _ in range(20):
            self.idle(30)
            if self.R()["chosen"]:
                break
        self.assertEqual(self.R()["selected"], RECIPE)
        self.assertEqual(self.R()["chosen"], ["LOT11_W06"])
        # a model with no digest predicts, with the warning in the report
        old = types.SimpleNamespace(features=["GLR_FSW_L0"] + feats, image_recipes={})
        c2, _ = pj.image_check_of(ws, old, base, None, self.ids["LOT11_W06"], CA)
        self.assertTrue(c2.ok)
        self.assertTrue(any("before their settings were kept" in w for w in c2.warnings), c2.warnings)

    # ------------------------------------------------------------------------------- D: Compare with image features
    def wait_compare(self, timeout=300):
        import time
        end = time.time() + timeout
        while time.time() < end:
            self.idle(60)
            if not self.cmp().running:
                return
        self.fail("the comparison did not finish: %s" % self.cmp().progress_words)

    def cmp(self):
        return self.app.tab("model").compare_page

    def test_a_the_comparison_runs_a_b_c_on_the_same_rows_and_keeps_three_experiments(self):
        app, ws = self.app, self.app.ws
        # all 8 csv are in the project; the batch has made the features of every csv but W05 (another image size)
        reg = app.tab("registry")
        self.assertTrue(reg.test_action("create_tem_dataset", name="with_dataset.csv", dataset_name="tem_ds"))
        self.idle()
        tem_id = int(ws.tem_datasets()["id"].iloc[0])
        ws.set_main_feature(tem_id, CHECK, carearea=CA)
        # the csv that have a TEM value and image features, of ONE unit: a collection that mixes the csv of um and of mm reads
        # one position per die (the data layer merges the dies of the wafers; finding, in the handoff), and the features then
        # enter as the die's mean, where the signal is the line. W01, W03 and W06 are um: 3 wafers, 12 dies, LODO
        from semlab.ui.project import collection_key
        cid = ws.create_sem_collection("um wafers", [self.ids[n] for n in ("LOT11_W01", "LOT11_W03", "LOT11_W06")],
                                       wafer_by="dataset")
        app.bus.publish("project", kind="collections")
        self.idle()
        app.set_context(sem_dataset=collection_key(cid), carearea=CA, tem_dataset="tem_ds")
        self.idle(120)
        # qa's truth of the TEM file (column 10, forward, offset 0: the line the TEM values belong to), kept for the project
        from semlab.data import AlignmentSpec
        did = self.ids["LOT11_W01"]
        facts = ws.collection_facts(ws.one_csv_collection(did), carearea=CA)
        grp = [g for g in facts.groups if CHECK in g.features][0]
        self.assertEqual((grp.kind, grp.layout), ("series", "grid"))
        ws.save_project_alignment(grp.key, AlignmentSpec(kind="series", axis="col", index=10, reverse=False, offset=0),
                                  list(grp.features), carearea=CA, feature=CHECK)
        app.bus.publish("alignment", kind="saved")
        self.idle()
        m = app.tab("model")
        app.select_tab("model")
        self.idle(180)
        m.test_action("pool_all")
        self.idle()
        m.act_set_page("images")
        self.idle(120)
        for _ in range(40):
            self.idle(30)
            if self.cmp().page_state()["screen"]:
                break
        c = self.cmp()
        S = c.page_state()
        say("context %s; prep %s; warnings %s" % (app.state.sem_dataset, getattr(m.prep, "name", None), [str(w)[:200] for w in (getattr(m.prep, "warnings", None) or [])][:4]))
        enters = set(m.test_state()["enters"].values())
        self.assertEqual(enters, {"at TEM position"}, "the features enter per row (aligned to the TEM lines), not as the die's mean")
        say("candidates %s; prep %s" % ([f for f, _g in m._candidates()][:12], None if m.prep is None else len(m.prep.features)))
        say("image features %s" % [(f, None if r is None else round(r, 3)) for f, r in S["image_features"]])
        say("screen: busy %s key %s message %r errors %s" % (c.screen_busy, c.screen_key is not None, S["message"], app.errors[-1:]))
        self.assertTrue(S["screen"], "the screen r of the image features was read")
        self.assertFalse(S["buttons"]["compare"][0])
        self.assertIn("validation", S["buttons"]["compare"][1].lower(), "Compare says what is missing")
        empty = self.compare_boxes()
        self.shot("compare_empty")
        c.act_set_scheme("LODO")
        c.act_set_features([CHECK])
        self.idle()
        S = c.page_state()
        self.assertEqual(len(S["pairs"]), 1, S)
        best = max(S["image_features"], key=lambda x: -1 if x[1] is None else x[1])[0]
        self.assertEqual(S["pairs"][0], (CHECK, best), "the default pair: the check feature with the image feature of the highest r")
        self.assertTrue(S["buttons"]["compare"][0], S["buttons"]["compare"])
        self.assertTrue(c.act_compare())
        self.assertTrue(c.running)
        self.assertTrue(c.page_state()["buttons"]["cancel"][0])
        self.shot("compare_running")
        self.wait_compare()
        S = c.page_state()
        say("comparison: n %s; table %s" % (S["n"], [(r[0], round(r[3], 3), round(r[6], 3)) for r in S["table"]]))
        say("sentence: %s" % S["sentence"])
        say("warning: %s" % S["warning"])
        self.assertEqual(self.app.errors, [])
        self.assertEqual([r[0] for r in S["table"]], ["A", "B", "C"])
        self.assertTrue(S["sentence"])
        self.assertTrue(S["warning"], "the ROIs are said to be chosen on this TEM: the warning is in the sentence")
        self.assertEqual(len(S["chart"]["values"]), len(S["chart"]["labels"]))
        self.assertIn("folds improved", S["chart_note"])
        rmse = dict((r[0], r[3]) for r in S["table"])
        say("A %.3f  B %.3f  C %.3f  (RMSE, LODO, n %d rows, %d folds)" % (rmse["A"], rmse["B"], rmse["C"], S["n"], len(S["chart"]["values"])))
        # the setup that carries the signal: the image feature at the line beats the csv's feature, as builder-ml's own table
        # does (qa's perfect reader: csv feature 2.229, image feature 1.873 on the 17 dies of 5 wafers; here 3 um wafers)
        self.assertLess(rmse["B"], rmse["A"] - 0.2, "B (the image feature) must be clearly lower than A")
        self.assertLess(rmse["C"], rmse["A"] - 0.2)
        # nothing changes size or place when the comparison finishes, and nothing the page says is cut or scrolls
        done = self.compare_boxes()
        for size in SIZES:
            self.assertEqual(done[size]["boxes"], empty[size]["boxes"], "%s: a part moved or changed size with the result" % size)
            st = done[size]["state"]
            self.assertEqual(st["cut"], [], "%s: cut words %s" % (size, st["cut"]))
            shown, n_all = st["chart_shown"]
            self.assertEqual(n_all, len(S["chart"]["values"]))
            self.assertGreaterEqual(shown, min(n_all, 10), "%s: the fold chart scrolls at %d of %d" % (size, shown, n_all))
        # the short window (client 1280x775): the chart is drawn (R-74), what it leaves out is said
        from tests.ui.helpers import settle
        self.app.root.geometry("1280x775")
        settle(self.app, rounds=1)
        sh = self.cmp().chart.shown
        st = self.cmp().page_state()
        say("1280x775: chart %s %s left out %s, shown %s of %s; cut %s" % (sh.what, sh.size, sh.left_out, st["chart_shown"][0],
                                                                       st["chart_shown"][1], st["cut"]))
        c = self.cmp()
        say("1280x775 boxes: frame %sx%s %s" % (c.frame.winfo_width(), c.frame.winfo_height(), dict(
            (n, (w.winfo_width(), w.winfo_height())) for n, w in (("setup", c.setup_card), ("pairs", c.pairs_card),
                                                                   ("variants", c.var_card), ("folds", c.fold_card),
                                                                   ("says", c.sentence_card), ("table", c.table)))))
        self.assertEqual(sh.what, "data", "the fold chart says %r at 1280x775" % sh.text)
        self.assertEqual(sh.left_out, ())
        # three experiments, one stored group (E-599): roles A, B, C, the shared facts; no link_pair, the tag stays
        ids = S["exp_ids"]
        store = app.store
        for v in ("A", "B", "C"):
            rec = store.get(int(ids[v]))
            self.assertEqual(rec.data["comparison"]["variant"], v)
            self.assertEqual(rec.data["comparison"]["group"], ids["group"])
            self.assertIn("comparison %s" % ids["group"], rec.tags)
            self.assertIsNone(rec.data.get("pair"), "no link_pair for the image comparison")
        g = store.group_of(int(ids["A"]))
        self.assertFalse(g.legacy)
        self.assertEqual(g.kind, "image comparison")
        self.assertEqual(g.roles, {"A": int(ids["A"]), "B": int(ids["B"]), "C": int(ids["C"])})
        self.assertEqual((g.facts["validation"], g.facts["n"]), ("LODO", S["n"]))
        self.assertEqual(len(g.facts["rows_digest"]), 16)
        self.assertTrue(g.facts["sentence"])
        self.assertEqual(len(store.groups()), 1)
        self.shot("compare_done")
        # the refusal at prediction (test 9), shown on the Predict page of a chosen experiment
        exp = app.tab("experiments")
        app.select_tab("experiments")
        exp.act_reload()
        self.idle()
        exp.act_select(int(ids["A"]))
        self.idle()
        exp.predict_empty.grid_remove()
        exp.page.grid()
        exp.detail_page = "predict"
        exp.pagebar.set("predict")
        exp.mode = "detail"
        exp._show_mode()
        exp.page._failed(type(self).refusal, "")
        self.idle()
        self.shot("prediction_refused")
        # the same numbers as semlab.ml.compare_with_images on the same table, the same config and rows
        self.same_as_ml(S)

    def test_b_a_model_trained_on_an_image_feature_is_refused_a_csv_without_the_recipe_and_predicts_it_after(self):
        """The path no test ran (W11-ui-recipe C): train through the Model tab on the wafers with TEM with an image feature,
        predict the held-out LOT11_W07 through the window: refused (its features are not there), then, after "Apply recipe
        ... to these csv", predicted, the report naming the recipe, the digest and the dies left out."""
        app, ws, m = self.app, self.app.ws, self.app.tab("model")
        best = self.cmp().page_state()["pairs"][0][1]
        app.select_tab("model")
        m.act_set_page("result")
        self.idle()
        m.test_action("set_pool", names=[CHECK, best])
        m.test_action("set_schemes", names=["LODO"])
        m.test_action("set_selection", method="none")
        m.test_action("set_alphas", kind="Default")
        self.idle()
        self.assertTrue(m.test_action("run"), m.test_state()["message"])
        self.idle(300)
        runs = m.test_state()["runs"]
        self.assertTrue(runs, m.test_state()["message"])
        self.assertEqual(app.errors, [])
        # the model keeps the recipe and the digest of its image features
        exp_id = int(app.store.list()["id"].max())
        model = app.store.get(exp_id).model
        digest = ws.recipe(RECIPE).digest
        self.assertEqual(model["image_recipes"][CA]["digest"], digest)
        self.assertEqual(model["image_recipes"][CA]["recipe"], RECIPE)
        say("the model %d keeps recipe %s, digest %s" % (exp_id, RECIPE, digest))
        # a csv of the held-out wafers whose image features are not there
        ws.clear_position_features(self.ids["LOT11_W07"], CA)
        exp = app.tab("experiments")
        app.select_tab("experiments")
        exp.act_reload()
        self.idle()
        exp.act_select(exp_id)
        self.idle()
        self.assertTrue(exp.test_action("predict"))
        self.idle()
        label = next(lab for v, lab in app.context_bar.options("sem_dataset") if "LOT11_W07" in str(lab))
        exp.test_action("set_target", value=label)
        self.idle(180)
        p = exp.test_state()["predict"]
        say("refusal: fix %r; %s" % (p["fix"], p["message"]))
        self.assertEqual(p["fix"], "recipe")
        for word in ("LOT11_W07", best, "image feature"):
            self.assertIn(word, p["message"])
        self.assertEqual(p["recipe_button"], "Apply recipe %s to these csv" % RECIPE)
        self.assertEqual(p["wafers"], [], "nothing is predicted from a refused csv")
        # the button opens step 5 with the recipe and the csv chosen; the batch makes the features; then it predicts
        self.assertTrue(exp.page.act_apply_recipe())
        self.idle()
        rec = app.tab("imgfeat").recipe
        R = rec.page_state()
        self.assertEqual(R["selected"], RECIPE)
        self.assertEqual(R["chosen"], ["LOT11_W07"])
        self.assertTrue(rec.act_run(replace=False))
        self.wait_run()
        self.assertEqual([r[1] for r in self.R()["results"]], ["done"], self.R()["results"])
        app.select_tab("experiments")
        self.idle()
        exp.page.act_predict()
        self.idle(180)
        p = exp.test_state()["predict"]
        say("predicted: fix %r, message %r, wafers %s" % (p["fix"], p["message"], [(w["wafer"], w["kind"], w["n_dies"]) for w in p["wafers"]]))
        say("warnings: %s" % p["warnings"])
        self.assertEqual(p["fix"], "")
        self.assertTrue(p["wafers"], "the csv is predicted")
        text = " ".join(p["warnings"])
        self.assertIn(RECIPE, text)
        self.assertIn(digest, text)
        self.assertEqual(app.errors, [])
        # a csv with a die the per-site gate left out (W04: site 2, "the csv has 30 rows, the image shows 28 lines"): its
        # dies are named in the report and not predicted
        label4 = next(lab for v, lab in app.context_bar.options("sem_dataset") if "LOT11_W04" in str(lab))
        exp.test_action("set_target", value=label4)
        self.idle(180)
        p = exp.test_state()["predict"]
        say("W04: fix %r; warnings %s" % (p["fix"], p["warnings"]))
        self.assertEqual(p["fix"], "")
        self.assertTrue(any("left out" in w and "LOT11_W04" in w for w in p["warnings"]), p["warnings"])

    def test_c_the_five_clean_wafers_through_the_collection_at_lowo_and_a_run_of_the_group_is_deleted(self):
        """E-602: the five wafers W01, W02, W03, W04, W06 mix um and mm csv; the collection keeps one position per line (the
        features enter at the TEM position), 540 rows (510 of builder-ml's table, plus W01 site 2: see below), LOWO, the same numbers as compare_with_images on the same rows; the
        table's warnings (the csv multiplied by 1000) are in the card's fixed room. Then E-599: a run of the group is deleted
        after a question that says what happens to the group."""
        app, ws = self.app, self.app.ws
        from semlab.ui.project import collection_key
        five = ["LOT11_W01", "LOT11_W02", "LOT11_W03", "LOT11_W04", "LOT11_W06"]
        cid = ws.create_sem_collection("five wafers", [self.ids[n] for n in five], wafer_by="dataset")
        app.bus.publish("project", kind="collections")
        self.idle()
        app.set_context(sem_dataset=collection_key(cid), carearea=CA, tem_dataset="tem_ds")
        self.idle(120)
        from semlab.data import AlignmentSpec
        facts = ws.collection_facts(cid, carearea=CA)
        grp = [g for g in facts.groups if CHECK in g.features][0]
        self.assertEqual((grp.kind, grp.layout), ("series", "grid"))
        ws.save_project_alignment(grp.key, AlignmentSpec(kind="series", axis="col", index=10, reverse=False, offset=0),
                                  list(grp.features), carearea=CA, feature=CHECK)
        app.bus.publish("alignment", kind="saved")
        self.idle()
        m = app.tab("model")
        app.select_tab("model")
        self.idle(180)
        m.test_action("pool_all")
        self.idle()
        m.act_set_page("images")
        self.idle(120)
        for _ in range(40):
            self.idle(30)
            if self.cmp().page_state()["screen"]:
                break
        c = self.cmp()
        self.assertEqual(set(m.test_state()["enters"].values()), {"at TEM position"})
        c.act_set_scheme("LOWO")
        c.act_set_features([CHECK])
        self.idle()
        self.assertTrue(c.act_compare())
        self.wait_compare()
        S = c.page_state()
        say("five wafers LOWO: n %s; table %s; table warnings %s" % (S["n"], [(r[0], round(r[3], 3)) for r in S["table"]],
                                                                    [w[:140] for w in S["table_warnings"]]))
        self.assertEqual(self.app.errors, [])
        from tests.ui.helpers import settle
        self.app.root.geometry("1920x1080")           # layout is judged at 1920x1080 (test a leaves the window short)
        settle(self.app, rounds=1)
        S = c.page_state()
        self.rows_by_wafer(S)
        # 540, not builder-ml's 510: its table also leaves out W01 site 2 (its Topography3 image is missing); this recipe reads
        # the Internal channel only, W01 was made by hand (no batch gate), so the site's 30 rows are in. Every other cut is the
        # same: W02 site 3 and W04 site 2 (the batch's gate), W05 (another image size).
        self.assertEqual(S["n"], 540)
        self.assertTrue(any("1000" in w for w in S["table_warnings"]), S["table_warnings"])
        self.assertIn("1000", S["warning_shown"])
        self.assertIn("LOT11_W02, LOT11_W04: written in a unit 1000 times larger", S["table_warnings"][0])
        self.assertEqual([x for x in S["cut"] if x != "warning"], [], S["cut"])   # the warnings' room is six lines, cut after a word
        self.same_as_ml(S, "LOWO")
        # E-599: three runs, one group, LOWO
        ids = S["exp_ids"]
        store = app.store
        g = store.group_of(int(ids["A"]))
        self.assertEqual((g.kind, g.facts["validation"], g.facts["n"]), ("image comparison", "LOWO", 540))
        self.assertEqual(sorted(g.roles), ["A", "B", "C"])
        exp = app.tab("experiments")
        app.select_tab("experiments")
        exp.act_reload()
        self.idle()
        exp.act_select(int(ids["C"]))
        self.idle()
        self.assertIn("image comparison, C of 3 runs", exp.test_state()["detail"])
        self.assertTrue(exp.act_delete(confirm=True, ids=[int(ids["C"])]))
        self.assertIn("is one of the 3 runs of image comparison", exp.question, "asked before, with the group's words")
        self.idle()
        self.assertEqual(exp.test_state()["deleted"], [int(ids["C"])])
        self.assertEqual(sorted(store.group_of(int(ids["A"])).roles), ["A", "B"])
        self.assertTrue(exp.act_delete(confirm=True, ids=[int(ids["B"])]))
        self.assertIn("dissolved", exp.question)
        self.idle()
        self.assertIsNone(store.group_of(int(ids["A"])))
        self.assertEqual(self.app.errors, [])

    def rows_by_wafer(self, S):
        import numpy as np
        import pandas as pd
        from semlab.ui import compare_jobs as cj
        app, m, st = self.app, self.app.tab("model"), self.app.state
        pool = [CHECK, S["pairs"][0][1]]
        tbl, _t = cj._table(Ctx(), app.ws, app.tem_cache, m.prep, st.sem_dataset, st.tem_dataset, m.setup["site_scope"],
                            m._excluded(), m.img_set, pool, "LOWO")
        df = tbl.df
        ok = np.isfinite(pd.to_numeric(df["TEM"], errors="coerce").to_numpy(dtype=float))
        for f in pool:
            ok &= np.isfinite(pd.to_numeric(df[f], errors="coerce").to_numpy(dtype=float))
        sub = df.loc[ok]
        say("prep.warnings %s; few_notes %s" % ([w[:300] for w in m.prep.warnings], [w[:200] for w in m.prep.few_notes]))
        say("rows used by wafer %s; by wafer and site %s" % (dict(sub.groupby("WAFERID", observed=True).size()),
                                                             dict(sub.groupby(["WAFERID", "SITE"], observed=True).size())))

    def same_as_ml(self, S, scheme="LODO"):
        import pandas as pd
        from semlab.ml import ValidationConfig, compare_with_images
        from semlab.ui import compare_jobs as cj
        app, c = self.app, self.cmp()
        m = app.tab("model")
        st = app.state
        pool = [CHECK, S["pairs"][0][1]]
        tbl, _t = cj._table(Ctx(), app.ws, app.tem_cache, m.prep, st.sem_dataset, st.tem_dataset, m.setup["site_scope"],
                            m._excluded(), m.img_set, pool, scheme)
        cfg = m._setup_dict(scheme, "STR")
        cfg["selection"] = {"method": "none", "n_features": None, "keep": [], "prune": False, "nested_rank": True}
        cfg["main_feature"] = None
        ref = compare_with_images(tbl.df, [CHECK], [S["pairs"][0][1]], ValidationConfig.from_dict(cfg),
                                  pairs=[(CHECK, S["pairs"][0][1])], roi_chosen_on_tem=True)
        for mine, theirs in zip(S["table"], ref.table.itertuples(index=False)):
            self.assertEqual(mine[0], theirs.variant)
            self.assertAlmostEqual(mine[3], float(theirs.rmse), places=9)
            self.assertAlmostEqual(mine[6], float(theirs.r2), places=9)
        self.assertEqual(S["n"], ref.n)
        say("ml reference: n %d, RMSE %s" % (ref.n, [round(float(x), 3) for x in ref.table["rmse"]]))


if __name__ == "__main__":
    unittest.main()
