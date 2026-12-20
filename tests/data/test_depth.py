"""W12-data-depth (E-606, D-58, D-60): the fingerprint of an image feature table carries the pixel mode of the images
(`depth`: {channel: '8-bit' | '16-bit'}), so a recipe or a model made on 8-bit images does not "agree" with tables of
16-bit ones (the values are about 165 times larger: RMSE 1.79 -> 1572 on qa's seed 11).

Fixtures: qa's `fsw_recipe` (8-bit) and `fsw_recipe_16bit` (the same lines and truth, 16-bit tiff), each in a workspace of
its own (two trees in one workspace leave the image folders unlinked); a recipe kept on one is a record that the other
workspace's calls take (`recipe_fits(record, id)`). Refusals about mixed depths: a copy of one csv and its images with
files rewritten as 16-bit. The old-record rule: a fingerprint without `depth` is "bit depth unknown" and agrees with
either; its digest is the one it always had (OLD_DIGEST: the digest the code before W12 gave the same settings)."""
import json
import os
import shutil
import tempfile
import unittest

import numpy as np
import pandas as pd

from semlab.data import DataError, Workspace, fingerprint_depth, fingerprint_differences, fingerprint_digest
from semlab.data import fingerprints_agree
from semlab.data.recipe import depth_word, strip_depth
from tests.data import synth
from tests.data.test_recipe import CA, NAMES, SITES, _Recipe, _roiset

load_tests = synth.prefetching("fsw_recipe", "fsw_recipe_16bit")       # the trees below are written by child processes at once

# the digest of the fingerprint of LOT11_W01 `prepare("LOT11_W01")` of test_recipe, made by the code before W12 (a scratch
# copy of HEAD e244820, run under .venv): the fingerprint without `depth` is that text, so its digest is that
OLD_DIGEST = "81449a4801319e2b"


def _to_16bit(path):
    """Rewrite an 8-bit image file as a 16-bit tiff of the same name (gray x 257)."""
    from PIL import Image
    with Image.open(path) as im:
        a = np.asarray(im).astype(np.uint16) * 257
    Image.fromarray(a.astype(np.uint16)).save(path, format="TIFF")


class _TwoDepths(_Recipe):
    """One workspace per depth (8 and 16 bit), each with the 8 csv of the preset; `on(bits)` points the helpers of
    test_recipe (`prepare`, `fp`, ...) at one."""

    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix="semlab_depth_")
        cls.w = {}
        for bits, preset in ((8, "fsw_recipe"), (16, "fsw_recipe_16bit")):
            root, p = synth.fixture_tree(preset)
            ws = Workspace(os.path.join(cls.dir, "ws%d" % bits))
            ws.scan_source(ws.add_source(os.path.join(root, "fsw_recipe")))
            ds = ws.sem_datasets()
            ids = dict(zip(ds["name"], (int(x) for x in ds["id"])))
            ids = {n: ids[n] for n in NAMES}
            for i in ids.values():
                ws.summarise_sem(i)
            cls.w[bits] = (ws, ids, p["fsw_recipe"], root)
        cls.on(8)

    @classmethod
    def on(cls, bits):
        cls.ws, cls.ids, cls.p, cls.root = cls.w[bits]
        cls.bits = bits

    @classmethod
    def tearDownClass(cls):
        for ws, _, _, _ in cls.w.values():
            ws.close()
        shutil.rmtree(cls.dir, ignore_errors=True)

    def setUp(self):
        for bits in (8, 16):
            self.on(bits)
            for n in NAMES:
                self.wipe(n)
            for r in list(self.ws.recipes()["name"]):
                self.ws.delete_recipe(r)
            for row in self.ws.digest_uses().itertuples():
                self.ws.unregister_digest_use(row.digest, row.used_by)
        self.on(8)


class DepthDigestTest(_TwoDepths):
    def test_the_fixtures_are_the_depths_they_say(self):
        """R-21: the two presets' image files are 8-bit ('L') and 16-bit ('I;16'), read through the header only."""
        from semlab.data.images import image_mode
        for bits, mode in ((8, "L"), (16, "I;16")):
            self.on(bits)
            rows = self.ws._site_image_rows(self.ids["LOT11_W01"], [1, 2])
            self.assertTrue(rows[1] and rows[2])
            self.assertEqual({image_mode(p) for _, p in rows[1] + rows[2]}, {mode})
        self.assertEqual((depth_word("L"), depth_word("I;16"), depth_word("I;16B"), depth_word("F"), depth_word("RGB")),
                         ("8-bit", "16-bit", "16-bit", "32-bit float", "RGB"))

    def test_the_digest_differs_for_8_against_16_bit_and_is_stable_for_one_depth(self):
        """The same settings on csv of each depth: the depth is in the fingerprint, the digests differ, the words say
        it; the same depth on two csv, and a second read, give one digest; nothing else differs (E-606's done_when)."""
        d = {}
        for bits in (8, 16):
            self.on(bits)
            self.prepare("LOT11_W01")
            self.prepare("LOT11_W02", offset=(-30, 12), site_offsets={2: (3.0, -2.0)}, direction=True, r=0.7)
            a, b = self.fp("LOT11_W01"), self.fp("LOT11_W02")
            self.assertEqual(a.digest, b.digest, bits)
            self.assertEqual(self.fp("LOT11_W01").digest, a.digest)
            self.assertEqual(fingerprint_depth(a.fingerprint), "%d-bit" % bits)
            self.assertTrue(a.made_under_these and b.made_under_these)
            self.assertEqual(a.differences, [])
            self.assertEqual(self.ws.position_feature_sets()["fingerprint"].tolist()[:1], [a.digest])
            d[bits] = a
        self.assertNotEqual(d[8].digest, d[16].digest)
        self.assertEqual(strip_depth(d[8].fingerprint), strip_depth(d[16].fingerprint))
        self.assertEqual(fingerprint_digest(strip_depth(d[8].fingerprint)), fingerprint_digest(strip_depth(d[16].fingerprint)))
        words = fingerprint_differences(d[8].fingerprint, d[16].fingerprint, "in the recipe", "on the csv")
        self.assertEqual(words, ["the images are 8-bit in the recipe and 16-bit on the csv"])
        self.assertEqual(fingerprint_differences(d[16].fingerprint, d[8].fingerprint, "in the model", "on csv X"),
                         ["the images are 16-bit in the model and 8-bit on csv X"])
        self.assertFalse(fingerprints_agree(d[8].fingerprint, d[16].fingerprint))

    def test_the_settings_without_a_table_say_the_depth_of_the_refined_channel(self):
        """No features kept: no channels read, the refined channel's depth is the fingerprint's."""
        for bits in (8, 16):
            self.on(bits)
            self.prepare("LOT11_W03", features=False)
            self.assertEqual(fingerprint_depth(self.fp("LOT11_W03").fingerprint), "%d-bit" % bits)

    def test_the_old_digest_is_kept_for_a_fingerprint_without_depth(self):
        """Old against new on the fixture: the new fingerprint minus `depth` is the one the code before W12 made, with the
        digest it gave (OLD_DIGEST, from a scratch copy of the old code)."""
        self.prepare("LOT11_W01")
        fp = self.fp("LOT11_W01").fingerprint
        self.assertEqual(sorted(fp), ["carearea", "channel", "features", "pixel_mode", "placing", "refine",
                                      "structure", "version"])
        self.assertEqual(fingerprint_digest(strip_depth(fp)), OLD_DIGEST)
        self.assertNotEqual(fingerprint_digest(fp), OLD_DIGEST)


class DepthRecipeTest(_TwoDepths):
    def keep(self, bits, name="W01 recipe"):
        self.on(bits)
        self.prepare("LOT11_W01")
        return self.ws.keep_recipe(name, self.ids["LOT11_W01"], CA)

    def test_a_recipe_does_not_fit_the_other_depth_and_nothing_is_written(self):
        """A recipe kept on 8-bit fits the other 8-bit csv and is refused on a 16-bit one (and the reverse), in the
        sentence; `apply_recipe` raises it and writes nothing."""
        for want, other in ((8, 16), (16, 8)):
            r = self.keep(want)
            self.assertEqual(fingerprint_depth(r.fingerprint), "%d-bit" % want)
            self.on(want)
            self.prepare("LOT11_W02", features=False)
            fit = self.ws.recipe_fits(r, self.ids["LOT11_W02"])
            self.assertEqual((fit.ok, fit.kind), (True, "ok"), want)
            self.on(other)
            did = self.ids["LOT11_W02"]
            self.prepare("LOT11_W02", features=False)
            self.ws.clear_rois(did, CA)
            fit = self.ws.recipe_fits(r, did)
            self.assertEqual((fit.ok, fit.kind), (False, "bit depth"), want)
            self.assertIn("The images of csv LOT11_W02 are %d-bit, the recipe 'W01 recipe' was made on %d-bit images"
                          % (other, want), fit.words)
            roiset_before = self.ws.roi_set(CA)
            with self.assertRaises(DataError) as cm:
                self.ws.apply_recipe(r, did)
            self.assertEqual(str(cm.exception), fit.words)
            self.assertIsNone(self.ws.rois(did, CA))
            self.assertEqual(self.ws.roi_set(CA), roiset_before)
            self.setUp()

    def test_a_16bit_recipe_fits_16bit_csv_and_holds_after_a_batch(self):
        """The 16-bit recipe is put on another 16-bit csv; the features that csv then keeps carry the recipe's digest
        (`recipe_holds`), and an 8-bit csv's features of the same settings do not hold it, in words."""
        r = self.keep(16)
        did = self.ids["LOT11_W02"]
        self.prepare("LOT11_W02", features=False)
        self.ws.clear_rois(did, CA)
        self.assertEqual(self.ws.recipe_holds(r, did).kind, "none")
        got = self.ws.apply_recipe(r, did)
        self.assertTrue(got.rois_set)
        self.assertEqual(got.arguments["pixel_mode"], "16-bit")
        self.prepare("LOT11_W02")                  # the batch job's output under the recipe's arguments
        h = self.ws.recipe_holds(r, did)
        self.assertEqual((h.holds, h.kind), (True, "ok"), h.words)
        self.assertEqual(self.fp("LOT11_W02").digest, r.digest)
        self.on(8)
        self.prepare("LOT11_W02")
        h = self.ws.recipe_holds(r, self.ids["LOT11_W02"])
        self.assertEqual((h.holds, h.kind), (False, "other"))
        self.assertIn("the images are 16-bit in the recipe and 8-bit on the csv", h.words)

    def test_keep_recipe_refused_for_nothing_new_and_two_depths_are_two_recipes(self):
        """The same settings on 8 and 16-bit are two recipes (two digests), each in its own store here."""
        r8, r16 = self.keep(8), self.keep(16)
        self.assertNotEqual(r8.digest, r16.digest)
        self.assertEqual(strip_depth(r8.fingerprint), strip_depth(r16.fingerprint))


class DepthPredictionTest(_TwoDepths):
    def test_a_model_of_one_depth_is_refused_on_tables_of_the_other(self):
        """`features_ready` with the digest and fingerprint of a model made on 8-bit images against 16-bit tables:
        'other fingerprint', the sentence in the words and in `differences`; found through a kept table with the digest
        too (the model's fingerprint not handed over)."""
        self.on(8)
        self.prepare("LOT11_W01")
        fp8 = self.fp("LOT11_W01")
        self.on(16)
        self.prepare("LOT11_W01")
        cols = self.columns(_roiset(), ["internal"])
        got = self.ws.features_ready(self.ids["LOT11_W01"], CA, cols, fp8.digest, fingerprint=fp8.fingerprint)
        self.assertEqual((got.ok, got.kind), (False, "other fingerprint"))
        self.assertEqual(got.differences, ["the images are 8-bit in the model and 16-bit on csv LOT11_W01"])
        self.assertIn("the images are 8-bit in the model and 16-bit on csv LOT11_W01", got.words)
        same = self.ws.features_ready(self.ids["LOT11_W01"], CA, cols, self.fp("LOT11_W01").digest)
        self.assertEqual((same.ok, same.kind), (True, "ok"))
        self.assertNotIn("unknown", same.words)

    def test_the_join_with_check_prediction_of_builder_ml(self):
        """The names builder-ml reads: the model's record `image_recipes[ca]["pixel_mode"]` (through `image_recipe_record`
        and `TrainedUnder(..., pixel_mode=)` from the store's `fingerprint_agreement(...).pixel_mode`) and each csv's
        `features_ready(...).pixel_mode`; a model of one depth and a csv of the other is refused, a model of the csv's depth
        is predicted. Read-only use of semlab.ml."""
        from semlab.ml.recipe import TrainedUnder, check_prediction, image_recipe_record
        from semlab.data import fingerprint_text
        feats = self.columns(_roiset(), ["internal"])
        recs, fps = {}, {}
        for bits in (8, 16):
            self.on(bits)
            self.prepare("LOT11_W01")
            fn = self.fp("LOT11_W01")
            ag = self.ws.fingerprint_agreement([self.ids["LOT11_W01"]], CA, feats)
            self.assertEqual((fn.pixel_mode, ag.pixel_mode), ("%d-bit" % bits, "%d-bit" % bits))
            fps[bits] = fn
            recs[bits] = image_recipe_record(feats, [TrainedUnder(CA, ag, fingerprint_text(fn.fingerprint), "",
                                                                  pixel_mode=ag.pixel_mode)])
            self.assertEqual(recs[bits][CA]["pixel_mode"], "%d-bit" % bits)
        self.on(16)
        did = self.ids["LOT11_W01"]
        fr = self.ws.features_ready(did, CA, feats, fps[16].digest)
        self.assertEqual((fr.ok, fr.pixel_mode), (True, "16-bit"))
        model = lambda bits: {"features": feats, "image_recipes": recs[bits]}     # noqa: E731
        got = check_prediction(model(16), {"LOT11_W01": fr})
        self.assertEqual((got.ok, got.predict, got.refused), (True, ["LOT11_W01"], {}))
        # an 8-bit model, its digest asked of the 16-bit csv: the store refuses (other settings)
        fr8 = self.ws.features_ready(did, CA, feats, fps[8].digest, fingerprint=fps[8].fingerprint)
        got = check_prediction(model(8), {"LOT11_W01": fr8})
        self.assertFalse(got.ok)
        self.assertIn("the images are 8-bit in the model and 16-bit on csv LOT11_W01", got.refused["LOT11_W01"])
        # an 8-bit model made before W12 kept its fingerprint (digest without depth) but trained with the mode told:
        # the store lets the csv pass (bit depth unknown on the digest), builder-ml's check refuses on the mode
        old = strip_depth(fps[8].fingerprint)
        rec = {CA: dict(recs[8][CA], digest=fingerprint_digest(old), fingerprint=fingerprint_text(old))}
        fr = self.ws.features_ready(did, CA, feats, fingerprint_digest(old), fingerprint=old)
        self.assertEqual((fr.ok, fr.pixel_mode), (True, "16-bit"))
        got = check_prediction({"features": feats, "image_recipes": rec}, {"LOT11_W01": fr})
        self.assertFalse(got.ok)
        self.assertIn("pixel mode 8-bit", got.refused["LOT11_W01"])
        self.assertIn("pixel mode 16-bit", got.refused["LOT11_W01"])

    def test_the_csv_trained_on_agree_only_at_one_depth(self):
        """`fingerprint_agreement`: the 8-bit csv of one workspace against the 16-bit ones: a kept 16-bit csv beside a
        8-bit one in the same workspace is made by rewriting the table's own fingerprint (the store has one depth
        of images per csv); the sentence names who differs."""
        self.on(16)
        for n in ("LOT11_W01", "LOT11_W02"):
            self.prepare(n)
        ids = [self.ids["LOT11_W01"], self.ids["LOT11_W02"]]
        ok = self.ws.fingerprint_agreement(ids, CA)
        self.assertTrue(ok.ok, ok.words)
        fp8 = json.loads(self.ws._one("SELECT fingerprint_json FROM position_feature WHERE dataset_id = ?",
                                      (ids[1],))[0])
        fp8["pixel_mode"] = "8-bit"
        from semlab.data.recipe import canonical
        with self.ws._write() as con:
            con.execute("UPDATE position_feature SET fingerprint_json = ?, fingerprint_digest = ? WHERE dataset_id = ?",
                        (canonical(fp8), fingerprint_digest(fp8), ids[1]))
        a = self.ws.fingerprint_agreement(ids, CA)
        self.assertFalse(a.ok)
        self.assertIn("csv LOT11_W02 was made under other settings than csv LOT11_W01: the images are 16-bit on "
                      "LOT11_W01 and 8-bit on LOT11_W02", a.words)


class OldRecordTest(_TwoDepths):
    """A fingerprint kept before W12 has no depth: unknown, agrees with either, says so, keeps its digest."""

    def old(self, name, bits):
        """Rewrite csv `name`'s kept table as the code before W12 kept it (no depth, its digest)."""
        self.on(bits)
        self.prepare(name)
        did = self.ids[name]
        fp = json.loads(self.ws._one("SELECT fingerprint_json FROM position_feature WHERE dataset_id = ?", (did,))[0])
        old = strip_depth(fp)
        from semlab.data.recipe import canonical
        with self.ws._write() as con:
            con.execute("UPDATE position_feature SET fingerprint_json = ?, fingerprint_digest = ? WHERE dataset_id = ?",
                        (canonical(old), fingerprint_digest(old), did))
        return old

    def test_a_table_without_depth_agrees_with_either_and_says_unknown(self):
        for bits in (8, 16):
            old = self.old("LOT11_W01", bits)
            fn = self.fp("LOT11_W01")
            self.assertEqual(fn.table_fingerprint, old)
            self.assertEqual(fn.table_digest, fingerprint_digest(old))
            self.assertNotEqual(fn.digest, fn.table_digest)         # the settings now know the depth
            self.assertTrue(fn.made_under_these, (bits, fn.words))
            self.assertEqual(fn.differences, [])
            self.assertIn("Bit depth unknown", fn.words)
            self.setUp()

    def test_an_old_recipe_fits_either_depth_and_holds_a_new_table(self):
        self.old("LOT11_W01", 8)
        did = self.ids["LOT11_W01"]
        self.prepare("LOT11_W01")
        r8 = self.ws.keep_recipe("new", did, CA)
        # the recipe as the old code kept it
        old_fp = strip_depth(r8.fingerprint)
        from dataclasses import replace
        old_rec = replace(r8, fingerprint=old_fp, digest=fingerprint_digest(old_fp))
        for bits in (8, 16):
            self.on(bits)
            fit = self.ws.recipe_fits(old_rec, self.ids["LOT11_W02"])
            self.assertEqual((fit.ok, fit.kind), (True, "ok"), bits)
        self.on(8)
        self.prepare("LOT11_W02")
        h = self.ws.recipe_holds(old_rec, self.ids["LOT11_W02"])
        self.assertEqual((h.holds, h.kind), (True, "ok"), h.words)
        self.assertEqual(h.differences, [])
        # other settings are still told, with the unknown depth said
        self.prepare("LOT11_W02", min_match=0.6)
        h = self.ws.recipe_holds(old_rec, self.ids["LOT11_W02"])
        self.assertEqual((h.holds, h.kind), (False, "other"))
        self.assertTrue(any("least match" in x for x in h.differences))
        self.assertTrue(any(x.startswith("bit depth unknown in the recipe") for x in h.differences), h.differences)
        self.assertEqual(fingerprint_differences(old_fp, r8.fingerprint, "a", "b"), [])

    def test_an_old_model_is_ready_on_tables_of_either_depth_with_the_depth_said(self):
        """A model's digest from before W12 (with or without its fingerprint at hand) against a table that knows its
        depth: ok, 'Bit depth unknown'; a table of the old kind against a model that knows it, the same."""
        for bits in (8, 16):
            self.on(bits)
            self.prepare("LOT11_W01")
            fp = self.fp("LOT11_W01").fingerprint
            old = strip_depth(fp)
            cols = self.columns(_roiset(), ["internal"])
            for given in (old, None):
                got = self.ws.features_ready(self.ids["LOT11_W01"], CA, cols, fingerprint_digest(old), fingerprint=given)
                self.assertEqual((got.ok, got.kind), (True, "ok"), (bits, given is None, got.words))
                self.assertIn("Bit depth unknown: the model was made before", got.words)
            self.old("LOT11_W01", bits)
            got = self.ws.features_ready(self.ids["LOT11_W01"], CA, cols, fingerprint_digest(fp), fingerprint=fp)
            self.assertEqual((got.ok, got.kind), (True, "ok"), got.words)
            self.assertIn("Bit depth unknown: the image features were kept before", got.words)
            self.setUp()

    def test_agreement_of_old_and_new_tables(self):
        """An old table (unknown) beside two that know: agrees with both when they agree; when the known ones are of two
        depths the difference is named whatever the order."""
        self.on(8)
        self.old("LOT11_W01", 8)
        self.prepare("LOT11_W02")
        self.prepare("LOT11_W03")
        ids = [self.ids[n] for n in ("LOT11_W01", "LOT11_W02", "LOT11_W03")]
        a = self.ws.fingerprint_agreement(ids, CA)
        self.assertTrue(a.ok, a.words)
        self.assertIn("Bit depth unknown for csv LOT11_W01", a.words)
        fp = json.loads(self.ws._one("SELECT fingerprint_json FROM position_feature WHERE dataset_id = ?", (ids[2],))[0])
        fp["pixel_mode"] = "16-bit"
        from semlab.data.recipe import canonical
        with self.ws._write() as con:
            con.execute("UPDATE position_feature SET fingerprint_json = ?, fingerprint_digest = ? WHERE dataset_id = ?",
                        (canonical(fp), fingerprint_digest(fp), ids[2]))
        for order in (ids, ids[::-1]):
            a = self.ws.fingerprint_agreement(order, CA)
            self.assertFalse(a.ok)
            self.assertIn("the images are", a.words)

    def test_a_store_of_the_previous_schema_reads_the_same(self):
        """No schema or version moves: the store's schema is the one of W11 (16) and a table's stored fingerprint without
        `depth` (every one kept before) reads as unknown; the rows of the other fixtures' kept tables are untouched."""
        from semlab.data import store as S
        self.assertEqual(S.SCHEMA_VERSION, "17")
        self.assertEqual(strip_depth({"pixel_mode": "8-bit", "x": 1}), {"x": 1})
        self.old("LOT11_W01", 8)
        t = self.ws.position_features(self.ids["LOT11_W01"], CA)
        self.assertTrue(t)
        self.assertEqual(t.fingerprint.get("version"), 1)
        self.assertNotIn("pixel_mode", t.fingerprint)


class MixedDepthTest(unittest.TestCase):
    """One csv and its images copied into a scratch tree, files rewritten as 16-bit."""

    @classmethod
    def setUpClass(cls):
        cls.root, p = synth.fixture_tree("fsw_recipe")
        cls.p = p["fsw_recipe"]
        cls.dir = tempfile.mkdtemp(prefix="semlab_depth_mixed_")
        cls.tree = os.path.join(cls.dir, "fsw_recipe")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir, ignore_errors=True)

    def setUp(self):
        shutil.rmtree(self.tree, ignore_errors=True)
        os.makedirs(os.path.join(self.tree, "csv"))
        shutil.copy(os.path.join(self.root, "fsw_recipe", "csv", "LOT11_W01.csv"), os.path.join(self.tree, "csv"))
        shutil.copytree(os.path.join(self.root, "fsw_recipe", "images", "LOT11", "W01"),
                        os.path.join(self.tree, "images", "LOT11", "W01"))
        self.ws = Workspace(os.path.join(self.dir, "ws"))
        self.addCleanup(shutil.rmtree, os.path.join(self.dir, "ws"), True)
        self.addCleanup(self.ws.close)
        self.ws.scan_source(self.ws.add_source(self.tree))
        ds = self.ws.sem_datasets()
        self.did = int(ds["id"][list(ds["name"]).index("LOT11_W01")])
        self.ws.summarise_sem(self.did)
        self.r = _Recipe()
        self.r.ws, self.r.p, self.r.ids = self.ws, self.p, {"LOT11_W01": self.did}

    def files(self, channel_prefix=None, site=None):
        out = []
        for s, rows in sorted(self.ws._site_image_rows(self.did, SITES).items()):
            for c, path in rows:
                if (channel_prefix is None or c.lower().startswith(channel_prefix)) and (site is None or s == site):
                    out.append(path)
        return out

    def test_the_sites_of_a_wafer_differ_in_depth(self):
        """One site's image 16-bit, the others 8-bit: the features are refused, naming both files; so is the fingerprint."""
        (path,) = self.files("internal", 3)
        _to_16bit(path)
        self.r.prepare("LOT11_W01", features=False)
        with self.assertRaises(DataError) as cm:
            self.r.fp("LOT11_W01")
        msg = str(cm.exception)
        self.assertIn("Internal_Site_1_.tiff (site 1) (8-bit) and Internal_Site_3_.tiff (site 3) (16-bit) differ", msg)
        with self.assertRaises(DataError) as cm:
            self.r.prepare("LOT11_W01")
        self.assertIn("Internal_Site_3_.tiff", str(cm.exception))
        self.assertIsNone(self.ws.position_features(self.did, CA))

    def test_the_channels_of_a_site_differ_in_depth(self):
        """Every internal image 16-bit, the topography ones 8-bit, both channels read: refused, naming a file of each;
        the internal channel alone is 16-bit."""
        for p in self.files("internal"):
            _to_16bit(p)
        self.r.prepare("LOT11_W01", chans=("internal",))
        self.assertEqual(fingerprint_depth(self.r.fp("LOT11_W01").fingerprint), "16-bit")
        with self.assertRaises(DataError) as cm:
            self.r.prepare("LOT11_W01", chans=("internal", "topo1"))
        self.assertIn("(16-bit) and", str(cm.exception).replace("Internal", "Internal"))
        self.assertIn("(8-bit) differ", str(cm.exception))

    def test_sumex_carries_the_depth_of_its_four_sources_and_refuses_a_mix(self):
        """sumExternal: all sources 16-bit gives '16-bit' (the derived file is float32, never the answer); one source of one
        site 8-bit refuses, naming that file."""
        for p in self.files():
            _to_16bit(p)
        self.r.prepare("LOT11_W01", chans=("sumExternal",))
        self.assertEqual(fingerprint_depth(self.r.fp("LOT11_W01").fingerprint),
                         "16-bit")
        self.r.wipe("LOT11_W01")
        s3 = [p for p in self.files(None, 3) if "opo" in os.path.basename(p).lower()]
        self.assertEqual(len(s3), 4, s3)
        shutil.copy(os.path.join(self.root, "fsw_recipe", "images", "LOT11", "W01", os.path.basename(s3[1])), s3[1])
        with self.assertRaises(DataError) as cm:
            self.r.prepare("LOT11_W01", chans=("sumExternal",))
        self.assertIn(os.path.basename(s3[1]), str(cm.exception))
        self.assertIn("(8-bit)", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
