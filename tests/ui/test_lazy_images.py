"""W12-ui-lazy-images (inbox E-615) on qa's presets `fsw_recipe` (8-bit) and `fsw_recipe_16bit`.

1. The images the UI builds for builder-ml's jobs are functions (`semlab.ui.siteimage.FileImage`): the thread job that builds
   the request reads no image; the steps read them, one at a time (a weakref count), and the result equals the array path.
2. The bit depth sentences reach the window as plain sentences: the batch table's reason (a recipe kept on 8-bit put on a
   16-bit csv), the prediction check (an 8-bit model on 16-bit rows, a model that does not say its depth), a csv that mixes
   depths (the keep check, the position features' store).
3. The viewer's image facts say the depth ("2000 x 2000 px, 16-bit").
No window but the one App of the last test (cloaked, D-18); every other test is a thread job called in the test thread.
"""
import gc
import json
import os
import pickle
import sys
import unittest
import weakref
from dataclasses import replace
from types import SimpleNamespace
from unittest import mock

from tests.data import test_depth as td
from tests.data.test_recipe import CA, _roiset

CHECK = "GLR_FSW_L0"
CROP = 6


def say(text):
    sys.stderr.write("[lazy images] %s\n" % text)


class Ctx(object):
    """A thread job's ctx for a job called in the test thread."""
    def check(self):
        return None

    def progress(self, *a, **k):
        return None


class _Two(td._TwoDepths):
    """8 and 16-bit workspaces of the `fsw_recipe` presets (tests/data/test_depth's), the 8-bit recipe copied into the
    16-bit workspace (the store has one depth of images per csv: two trees of one name cannot share a workspace)."""

    @classmethod
    def tearDownClass(cls):
        for ws, _, _, _ in cls.w.values():
            try:
                ws.close()
            except Exception:  # noqa: BLE001 - closed by a test that opened the App
                pass
        import shutil
        shutil.rmtree(cls.dir, ignore_errors=True)

    def keep(self, bits, name):
        self.on(bits)
        self.prepare("LOT11_W01")
        return self.ws.keep_recipe(name, self.ids["LOT11_W01"], CA)

    def copy_recipe_to_16(self, r):
        """The recipe `r` (kept in the 8-bit workspace) as a row of the 16-bit workspace's store."""
        from semlab.data.recipe import canonical
        ws16, ids16 = self.w[16][0], self.w[16][1]
        with ws16._write() as con:
            con.execute("INSERT INTO image_recipe(name, carearea, digest, fingerprint_json, payload_json, made_from, "
                        "made_from_id, made_at, made_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (r.name, r.carearea, r.digest, canonical(r.fingerprint), json.dumps(r.payload), r.made_from,
                         int(ids16[r.made_from]), r.made_at, r.made_by))
        return ws16.recipe(r.name)


class LazyJobTest(_Two):
    def test_1_the_request_holds_functions_and_reads_no_image(self):
        from semlab.ml.lazyimg import image_of
        from semlab.ui import recipe_jobs as rj
        from semlab.ui.siteimage import FileImage
        r16 = self.keep(16, "kept on 16-bit")
        self.prepare("LOT11_W02", features=False)
        ws, did = self.ws, self.ids["LOT11_W02"]
        ws.clear_rois(did, CA)
        reads = []
        with mock.patch.object(FileImage, "__call__", lambda self: reads.append(self.path)), \
                mock.patch.object(ws, "read_channel", side_effect=AssertionError("an image was read at build")):
            prep = rj.prepare_job(Ctx(), ws, r16.name, did, CROP, True)
        self.assertNotIn("refused", prep, prep.get("refused"))
        self.assertEqual(reads, [], "the thread job that builds the request read an image")
        job = prep["job"]
        self.assertEqual(len(job.sites), 4)
        for s in job.sites:
            self.assertIsInstance(s.image, FileImage)
            self.assertTrue(all(isinstance(v, FileImage) for v in s.images.values()))
            self.assertEqual(image_of(s.image).shape, (831 - CROP, 1381))      # the file's rows less the data bar
        self.assertEqual(tuple(job.image_size), (1381, 831))
        # the request pickles into the pool as paths: a few kilobytes, not four 4.6 MB arrays
        n = len(pickle.dumps(job))
        arrays = [replace(s, image=image_of(s.image), images=dict((k, image_of(v)) for k, v in s.images.items()))
                  for s in job.sites]
        n_arrays = len(pickle.dumps(replace(job, sites=arrays)))
        say("pickled request %d bytes, on arrays %d bytes" % (n, n_arrays))
        self.assertLess(n * 20, n_arrays)
        again = pickle.loads(pickle.dumps(job))
        self.assertEqual(image_of(again.sites[0].image).tolist(), image_of(job.sites[0].image).tolist())

    def test_2_a_batch_holds_one_image_at_a_time_and_gives_the_array_path_result(self):
        import numpy as np
        import pandas as pd
        from semlab.ml import apply_to_csv
        from semlab.ml.lazyimg import image_of
        from semlab.ui import recipe_jobs as rj
        from semlab.ui.siteimage import FileImage
        r16 = self.keep(16, "kept on 16-bit")
        self.prepare("LOT11_W02", features=False)
        ws, did = self.ws, self.ids["LOT11_W02"]
        ws.clear_rois(did, CA)
        job = rj.prepare_job(Ctx(), ws, r16.name, did, CROP, True)["job"]
        refs, alive_at_read = [], []
        real = FileImage.__call__

        def counted(self):
            gc.collect()
            alive_at_read.append(sum(1 for r in refs if r() is not None))
            a = real(self)
            refs.append(weakref.ref(a))
            return a
        with mock.patch.object(FileImage, "__call__", counted):
            lazy = apply_to_csv(job)
        gc.collect()
        left = sum(1 for r in refs if r() is not None)
        say("reads %d, images alive at a read at most %d, alive after the job %d, state %s (%s)" % (
            len(refs), max(alive_at_read), left, lazy.state, lazy.reason))
        self.assertEqual(lazy.state, "done", lazy.reason)
        self.assertGreaterEqual(len(refs), 4 * 3, "each site is read by the lines, the refine and the gate steps")
        # at most the previous site's image is still bound while the next is read (refine_lines' and position_features'
        # loop variable `img`: two at a time at the most, 4 sites here, 90 at the owner's): never every site's
        self.assertLessEqual(max(alive_at_read), 1, "images pile up while the steps read the next ones")
        self.assertEqual(left, 0, "a site image stays referenced after the job")
        # the same job on arrays (read up front, as before E-615)
        arrays = [replace(s, image=image_of(s.image), images=dict((k, image_of(v)) for k, v in s.images.items()))
                  for s in job.sites]
        eager = apply_to_csv(replace(job, sites=arrays))
        self.assertEqual(eager.state, lazy.state)
        self.assertEqual([(g.site, g.verdict, g.reason) for g in eager.gates], [(g.site, g.verdict, g.reason) for g in lazy.gates])
        np.testing.assert_array_equal(np.array([g.score for g in eager.gates], dtype=float),
                                      np.array([g.score for g in lazy.gates], dtype=float))
        self.assertEqual(eager.sites_done, lazy.sites_done)
        self.assertEqual(eager.reason, lazy.reason)
        pd.testing.assert_frame_equal(eager.features.table.reset_index(drop=True), lazy.features.table.reset_index(drop=True))
        self.assertEqual(float(eager.proof.score), float(lazy.proof.score))

    def test_3_the_placing_and_feature_jobs_pass_functions_where_builder_ml_takes_them(self):
        import numpy as np
        from semlab.ml.lazyimg import image_of
        from semlab.ui import placing_jobs as pj
        from semlab.ui import posfeat_jobs as fj
        from semlab.ui.siteimage import FileImage
        self.on(16)
        self.prepare("LOT11_W02")
        ws, did = self.ws, self.ids["LOT11_W02"]
        placement = ws.placement(did, CA)
        sites = [1, 2, 3, 4]
        want = dict((s, ws.read_channel(s, "internal", dataset_id=did, crop_bottom=CROP)) for s in sites)
        # the arrays stay for what takes arrays (the fit's profiles, the grid refine); functions for the rest
        got = pj._site_inputs(Ctx(), ws, did, CA, sites, "internal", CROP)
        self.assertTrue(all(isinstance(a, np.ndarray) for _s, a, _p in got))
        got = pj._site_inputs(Ctx(), ws, did, CA, sites, "internal", CROP, lazy=True)
        self.assertTrue(all(isinstance(a, FileImage) for _s, a, _p in got))
        for s, a, _p in got:
            np.testing.assert_array_equal(image_of(a), want[s])
        lj = pj.lines_build_job(Ctx(), ws, did, CA, sites, "internal", CROP, (1381, 831), (40, 30, 1300, 790),
                                (200, 30, 1100, 790), "dark", "bright", (None, None), CHECK, None)
        self.assertTrue(all(isinstance(s.image, FileImage) for s in lj.sites))
        np.testing.assert_array_equal(image_of(lj.sites[1].image), want[2])
        score = pj.score_placed_job(Ctx(), ws, did, CA, "internal", CROP, placement, (1381, 831), {}, sites, (24.0, 24.0), CHECK)
        self.assertTrue(all(isinstance(s.image, FileImage) for s in score.sites))
        omap = pj.map_build_job(Ctx(), ws, did, CA, "internal", CROP, placement, (1381, 831), {}, sites, (24.0, 24.0), CHECK, {})
        self.assertTrue(all(isinstance(s.image, FileImage) for s in omap.sites))
        grids = {}
        for s in sites:
            pos = ws.site_positions(did, s, carearea=CA)
            grids[s] = np.asarray(pj.placed(pos, placement, (1381, 831), None), dtype=np.float64)
        line = dict(strip_half=4.0, point="peak", centre_by="mean")
        rl = pj.refine_build_job(Ctx(), ws, did, CA, "internal", CROP, placement, (1381, 831), {}, grids, (24.0, 24.0),
                                 "bright", None, lines=line)
        self.assertEqual(len(rl.sites), 4)
        self.assertTrue(all(isinstance(s.image, FileImage) for s in rl.sites), "the lines kind takes functions")
        rg = pj.refine_build_job(Ctx(), ws, did, CA, "internal", CROP, placement, (1381, 831), {}, grids, (24.0, 24.0),
                                 "bright", None)
        self.assertTrue(all(isinstance(s.image, np.ndarray) for s in rg.sites), "the grid kind needs arrays (refine.py)")
        accepted = ws.placement_accepted(did, CA)
        if accepted.accepted:
            req = fj.feature_build_job(Ctx(), ws, did, CA, ["internal"], "raw", CROP, "t")
            for s in req["job"].sites:
                self.assertTrue(all(isinstance(v, FileImage) for v in s.images.values()))
                np.testing.assert_array_equal(image_of(s.images["internal"]), want[s.site])
        else:
            say("feature_build_job not checked: the proof of the fixture is not accepted (%s)" % accepted.words)

    def test_4_a_channel_the_site_lacks_is_no_image_and_a_second_file_is_said(self):
        from semlab.ui.siteimage import SiteImages
        self.on(16)
        files = SiteImages(self.ws, self.ids["LOT11_W02"], CROP)
        with self.assertRaises(Exception) as cm:
            files.get(1, "topo9")
        self.assertIn("no image of channel topo9", str(cm.exception))


class DepthWordsTest(_Two):
    def test_1_a_recipe_kept_on_8_bit_is_refused_on_a_16_bit_csv_in_the_plan_and_the_prepare(self):
        from semlab.ui import recipe_jobs as rj
        r8 = self.copy_recipe_to_16(self.keep(8, "kept on 8-bit"))
        self.on(16)
        did = self.ids["LOT11_W02"]
        plan = rj.plan_job(Ctx(), self.ws, r8.name, [did], False)
        row = plan["rows"][0]
        say("plan row: %s" % row)
        self.assertEqual((row["kind"], row["stage"]), ("refused", "input"))
        self.assertIn("The images of csv LOT11_W02 are 16-bit, the recipe 'kept on 8-bit' was made on 8-bit images", row["words"])
        prep = rj.prepare_job(Ctx(), self.ws, r8.name, did, CROP, True)
        self.assertEqual(prep["refused"], row["words"])
        self.assertNotIn("Traceback", prep["refused"])
        self.assertIsNone(self.ws.rois(did, CA), "nothing was written")

    def test_2_the_prediction_check_refuses_another_depth_and_warns_for_an_unknown_one(self):
        from semlab.data import fingerprint_text
        from semlab.ml.recipe import TrainedUnder, image_recipe_record
        from semlab.ui import predict_jobs as pj
        feats = self.columns(_roiset(), ["internal"])
        recs, fps = {}, {}
        for bits in (8, 16):
            self.on(bits)
            self.prepare("LOT11_W01")
            did = self.ids["LOT11_W01"]
            fn = self.fp("LOT11_W01")
            ag = self.ws.fingerprint_agreement([did], CA, feats)
            fps[bits] = fn
            recs[bits] = image_recipe_record(feats, [TrainedUnder(CA, ag, fingerprint_text(fn.fingerprint), "",
                                                                  pixel_mode=ag.pixel_mode)])
        self.on(16)
        did = self.ids["LOT11_W01"]
        base = SimpleNamespace(name="LOT11_W01", sources=[(did, "LOT11_W01")])

        def model(rec):
            return SimpleNamespace(features=feats, image_recipes=rec)
        # the 16-bit model predicts the 16-bit csv
        check, ids = pj.image_check_of(self.ws, model(recs[16]), base, None, did, CA)
        self.assertEqual((check.ok, check.predict, check.refused), (True, ["LOT11_W01"], {}))
        # the 8-bit model: refused, in the store's sentence
        check, ids = pj.image_check_of(self.ws, model(recs[8]), base, None, did, CA)
        self.assertFalse(check.ok)
        say("8-bit model on 16-bit rows: %s" % check.refused["LOT11_W01"])
        self.assertIn("8-bit in the model and 16-bit on csv LOT11_W01", check.refused["LOT11_W01"])
        self.assertNotIn("Traceback", check.refused["LOT11_W01"])
        # a model whose digest lacks the depth (made before W12) but whose record says 8-bit: builder-ml's sentence
        from semlab.data.recipe import strip_depth
        from semlab.data import fingerprint_digest
        old = strip_depth(fps[8].fingerprint)
        rec = {CA: dict(recs[8][CA], digest=fingerprint_digest(old), fingerprint=fingerprint_text(old))}
        check, ids = pj.image_check_of(self.ws, model(rec), base, None, did, CA)
        self.assertFalse(check.ok)
        say("8-bit record, digest without depth: %s" % check.refused["LOT11_W01"])
        self.assertIn("pixel mode", check.refused["LOT11_W01"])
        self.assertIn("make the model again", check.refused["LOT11_W01"])
        # a model that does not say its depth: predicted, one "Bit depth unknown" warning
        rec = {CA: dict((k, v) for k, v in recs[16][CA].items() if k != "pixel_mode")}
        check, ids = pj.image_check_of(self.ws, model(rec), base, None, did, CA)
        self.assertTrue(check.ok, check.refused)
        say("model without depth: %s" % check.warnings)
        self.assertTrue(any(w.startswith("Bit depth unknown") for w in check.warnings), check.warnings)


class MixedDepthTest(unittest.TestCase):
    """One csv and its images copied into a scratch tree (the shared fixture tree is read only), one site's image 16-bit."""

    @classmethod
    def setUpClass(cls):
        import tempfile
        from tests.data import synth
        cls.root, p = synth.fixture_tree("fsw_recipe")
        cls.p = p["fsw_recipe"]
        cls.dir = tempfile.mkdtemp(prefix="semlab_lazy_mixed_")

    @classmethod
    def tearDownClass(cls):
        import shutil
        shutil.rmtree(cls.dir, ignore_errors=True)

    def setUp(self):
        import shutil
        from semlab.data import Workspace
        from tests.data.test_recipe import _Recipe
        tree = os.path.join(self.dir, "fsw_recipe")
        shutil.rmtree(tree, ignore_errors=True)
        os.makedirs(os.path.join(tree, "csv"))
        shutil.copy(os.path.join(self.root, "fsw_recipe", "csv", "LOT11_W01.csv"), os.path.join(tree, "csv"))
        shutil.copytree(os.path.join(self.root, "fsw_recipe", "images", "LOT11", "W01"),
                        os.path.join(tree, "images", "LOT11", "W01"))
        self.ws = Workspace(os.path.join(self.dir, "ws"))
        self.addCleanup(shutil.rmtree, os.path.join(self.dir, "ws"), True)
        self.addCleanup(self.ws.close)
        self.ws.scan_source(self.ws.add_source(tree))
        ds = self.ws.sem_datasets()
        self.did = int(ds["id"][list(ds["name"]).index("LOT11_W01")])
        self.ws.summarise_sem(self.did)
        self.r = _Recipe()
        self.r.ws, self.r.p, self.r.ids = self.ws, self.p, {"LOT11_W01": self.did}

    def test_a_csv_that_mixes_depths_is_said_in_a_sentence_by_the_keep_check_the_batch_and_the_store(self):
        import numpy as np
        from PIL import Image
        from semlab.data import DataError
        from semlab.ui import recipe_jobs as rj
        self.r.prepare("LOT11_W01")
        r = self.ws.keep_recipe("eight", self.did, CA)
        ok = rj.keep_check_job(Ctx(), self.ws, self.did, CA)
        self.assertTrue(ok["ok"], ok)
        files = self.ws.images(dataset_id=self.did)
        path = str(files.loc[(files["site"] == 3) & (files["channel"].str.lower() == "internal"), "path"].iloc[0])
        with Image.open(path) as im:
            a = np.asarray(im).astype(np.uint16) * 257
        Image.fromarray(a).save(path, format="TIFF")
        with self.assertRaises(DataError) as cm:
            rj.keep_check_job(Ctx(), self.ws, self.did, CA)
        say("keep check on a mixed csv: %s" % cm.exception)
        msg = str(cm.exception)
        self.assertIn("(site 3) (16-bit)", msg)
        self.assertIn("(8-bit)", msg)
        self.assertEqual(len(msg.splitlines()), 1)
        prep = rj.prepare_job(Ctx(), self.ws, r.name, self.did, CROP, True)
        say("the batch on a mixed csv: %s" % prep.get("refused"))
        self.assertIn("refused", prep)
        self.assertIn("16-bit", prep["refused"])
        self.assertNotIn("Traceback", prep["refused"])
        plan = rj.plan_job(Ctx(), self.ws, r.name, [self.did], False)
        self.assertEqual(plan["rows"][0]["kind"], "refused")
        self.assertIn("16-bit", plan["rows"][0]["words"])


class DepthBatchTableTest(_Two):
    """The batch table of the Image features tab, step 5: the refusal of a recipe kept on 8-bit on 16-bit csv, whole in the
    reason line (its tooltip when cut), nothing on stderr, no error recorded."""

    def test_a_recipe_of_8_bit_on_16_bit_csv_is_refused_in_the_batch_table(self):
        r8 = self.copy_recipe_to_16(self.keep(8, "kept on 8-bit"))
        self.keep(16, "kept on 16-bit")
        self.ws.close()
        tmp_home = os.path.join(self.dir, "home")
        old = os.environ.get("SEMLAB_HOME")
        os.environ["SEMLAB_HOME"] = tmp_home
        from semlab.ui.app import App
        app = App(workspace=os.path.join(self.dir, "ws16"), test_mode=True)
        try:
            self.assertTrue(app.wait_idle(60))
            tab = app.tab("imgfeat")
            app.select_tab("imgfeat")
            self.assertTrue(app.wait_idle(60))
            tab.test_action("reload")
            self.assertTrue(tab.act_step("recipe"))
            self.assertTrue(app.wait_idle(60))
            rec = tab.recipe
            self.assertTrue(rec.act_select_recipe("kept on 8-bit"), rec.page_state()["recipes"])
            self.assertTrue(rec.act_choose(csv=["LOT11_W02", "LOT11_W03"]))
            self.assertTrue(app.wait_idle(60))
            self.assertTrue(rec.act_run(replace=False))
            import time
            end = time.time() + 120
            while time.time() < end and rec.page_state()["running"]:
                app.wait_idle(5)
            R = rec.page_state()
            self.assertFalse(R["running"], R["progress"])
            for r in R["results"]:
                say("%s: %s, %s" % (r[0], r[1], r[9]))
            self.assertEqual([r[1] for r in R["results"]], ["refused", "refused"])
            for r in R["results"]:
                self.assertIn("are 16-bit, the recipe 'kept on 8-bit' was made on 8-bit images", r[9])
                self.assertNotIn("Traceback", r[9])
            self.assertTrue(rec.act_select_result("LOT11_W02"))
            label = rec.reason_label
            self.assertIn("16-bit", label.whole_text)
            # shown whole, or cut with the whole in its tooltip
            if label.is_cut():
                self.assertEqual(label.tip.text_of(None), label.whole_text)
            else:
                self.assertIsNone(label.tip.text_of(None))
            say("reason label cut: %s" % label.is_cut())
            self.assertIn("another scale", label.whole_text)
            from tests.ui.helpers import settle
            for size in ("1920x1080", "2048x1152"):
                app.root.geometry(size)
                settle(app, rounds=1)
                self.assertEqual(rec.page_state()["cut_cells"], [], size)
            self.assertEqual(app.errors, [])
        finally:
            app.close()
            app.jobs.shutdown(wait=True)
            if old is None:
                os.environ.pop("SEMLAB_HOME", None)
            else:
                os.environ["SEMLAB_HOME"] = old


class ViewerDepthTest(unittest.TestCase):
    def test_the_image_facts_say_the_depth(self):
        import tempfile
        import numpy as np
        from PIL import Image
        from semlab.ui import images_jobs as ij
        with tempfile.TemporaryDirectory() as d:
            p16, p8 = os.path.join(d, "a16.tiff"), os.path.join(d, "a8.tiff")
            Image.fromarray((np.arange(60 * 80).reshape(60, 80) * 3).astype(np.uint16)).save(p16, format="TIFF")
            Image.fromarray((np.arange(60 * 80).reshape(60, 80) % 255).astype(np.uint8)).save(p8, format="TIFF")
            l16, l8 = ij.view_load_job(Ctx(), p16), ij.view_load_job(Ctx(), p8)
            self.assertEqual(l16["depth"], "16-bit")
            self.assertEqual(l8["depth"], "8-bit")
            self.assertTrue(ij.contrast_words(l16).startswith("80 x 60 px, 16-bit; contrast from every pixel"))
            self.assertTrue(ij.contrast_words(l8).startswith("80 x 60 px, 8-bit; contrast"))
            self.assertTrue(ij.contrast_words(dict(l16, depth="")).startswith("80 x 60 px; contrast"))
            self.assertTrue(ij.contrast_words(dict(l16, step=2)).startswith("80 x 60 px, 16-bit; contrast from every 2-th"))


if __name__ == "__main__":
    unittest.main()
