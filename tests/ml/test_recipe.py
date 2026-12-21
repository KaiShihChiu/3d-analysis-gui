"""The image recipe, the model's side (decision D-58; plan item W11-ml-recipe; inbox E-577, E-578), on qa's `fsw_recipe` preset.

Per csv, one job (`csvjob.apply_to_csv`: place, direction, the pooled proof, refine, the per-site gate, the position features)
against the preset's truth (`gate.expected` per site: case b another field of view, case c 28 of 30 lines, case d another image
size, case a a flipped csv, case e a missing Topography image); the per-site gate itself on small synthetic sites (a site with
too few positions, a flat feature, counts, the share found); E-577 (`RefineResult.args`, the polarities on `LinesResult`); the
model record (`recipe.image_recipe_record`, `FinalModel.image_recipes`, the registry's `image_uses`); the check at prediction
(`recipe.check_prediction`, `predict_report(image_check=...)`); the comparison A / B / C (`compare.compare_with_images`) on a
synthetic frame and, with the features read at the refined points by the real pipeline, on the fsw_recipe's TEM rows.

The fixture is made once a process in a temporary folder (about 25 s); `SEMLAB_RECIPE_SEED` (default 11) is its seed.
`SEMLAB_SLOW=1` also runs the false-skip rate over five more seeds (about 40 s each).

Printed: `[recipe csv]`, `[recipe gate truth]`, `[recipe cases]`, `[recipe refused]`, `[recipe cancel]`, `[recipe args]`,
`[recipe record]`, `[recipe check]`, `[recipe compare synthetic]`, `[recipe compare fsw]`, `[recipe false skip]`."""
import os
import shutil
import tempfile
import unittest

import numpy as np
import pandas as pd

from semlab.ml import (Cancelled, CsvJob, CsvSite, ExperimentStore, GateSite, MlError, ModelRegistry, SelectionConfig,
                       TrainedUnder, ValidationConfig, check_prediction, compare_with_images, image_features_of,
                       image_recipe_record, predict_report, record_uses, record_words, rows_to_predict, run_validation,
                       site_gates, variant_features)
from semlab.ml import csvjob as cj
from semlab.ml import gate as gt
from semlab.ml import profiles as pf
from semlab.ml import refine as rf
from semlab.ml.posfeat import RoiBox, RoiSet
from semlab.ml.validate import FinalModel
from tests.ml._budgets import check_budgets, quiet_baseline
from tests.ml.frames import scale_frame, wafers_frame

try:
    from PIL import Image
    from semlab.data import placement as P
    from semlab.data.recipe import FeatureCheck, FingerprintAgreement
    from tools.synth import images as synth_images
    from tools.synth import make_fixtures
except Exception as e:  # noqa: BLE001 - a half-written sibling may raise anything on import
    P = None
    _WHY = "needs semlab.data, Pillow and tools.synth: %s" % e

SEED = int(os.environ.get("SEMLAB_RECIPE_SEED", "11"))
SLOW = bool(os.environ.get("SEMLAB_SLOW"))
CHECK = "GLR_FSW_L0"
ROI_X = (0, 0, 1293, 825)       # one ROI per projection for the whole csv, as a recipe keeps them: the y one starts right of
ROI_Y = (80, 0, 1200, 825)      # the widest anchor box of any site (76 px) and ends inside the narrowest image
SIZE = (1381, 831)              # the size the recipe's ROIs were drawn on (the standard wafer)
# the product's ROI set for the line: the strip across it and the ground under it, the difference of the two
ROISET = RoiSet("LE500", (60.0, 60.0), (RoiBox("strip3", -4.5, -1.5, 4.5, 1.5), RoiBox("dn", -4.5, -11.5, 4.5, -8.5)), "",
                (("strip3", "dn"),))
IMAGE_FEATURE = "IMG_Internal_strip3_minus_dn"
PLAIN_FEATURE = "IMG_Internal_strip3_mean"
_FIX = {}
_RES = {}


def fixture(seed=None):
    """(root, truth['fsw_recipe']) of the preset at `seed`, made once a process per seed."""
    if P is None:
        raise unittest.SkipTest(_WHY)
    seed = SEED if seed is None else int(seed)
    if seed not in _FIX:
        tmp = tempfile.mkdtemp(prefix="semlab-ml-recipe-")
        root = os.path.join(tmp, "fx")
        truth = make_fixtures(root, preset="fsw_recipe", seed=seed)
        _FIX[seed] = (tmp, root, truth["fsw_recipe"])
    return _FIX[seed][1], _FIX[seed][2]


def tearDownModule():
    for seed in list(_FIX):
        shutil.rmtree(_FIX.pop(seed)[0], ignore_errors=True)
    _RES.clear()


def make_job(name, seed=None, sites=None, no_image=(), values=None, **kw):
    """The csv `name`'s job as a recipe makes it (its ROIs, polarities, the 1 nm per pixel size)."""
    root, truth = fixture(seed)
    e = truth["csv"][name]
    df = pd.read_csv(os.path.join(root, *e["path"].split("/")))
    folder = os.path.join(root, *e["image_folder"].split("/"))
    cs = []
    for s in sorted(e["sites"], key=int):
        if sites is not None and int(s) not in sites:
            continue
        se = e["sites"][s]
        srcrow = np.array(se["srcrow"])
        d = df.iloc[srcrow]
        frame = pd.DataFrame({"WAFERXREL": d["WAFERXREL"].to_numpy(float), "WAFERYREL": d["WAFERYREL"].to_numpy(float),
                              "ROW": np.array(se["row"]), "COL": np.array(se["col"])})
        path = os.path.join(folder, synth_images.image_name("internal", int(s)))
        img = None
        if os.path.exists(path) and int(s) not in no_image:
            with Image.open(path) as im:
                img = np.asarray(im).astype(np.float64)[:-synth_images.DATA_BAR_ROWS].astype(np.float32)
        vals = d[CHECK].to_numpy(float) if values is None else values(int(s), d[CHECK].to_numpy(float))
        cs.append(CsvSite(int(s), frame, srcrow, vals, img, {} if img is None else {"Internal": img}))
    unit_nm = 1000.0 if e["unit"] == "um" else 1e6
    args = dict(roi_x=ROI_X, roi_y=ROI_Y, pixel_sizes=[1.0], expect_size=SIZE)
    args.update(kw)
    return CsvJob(name, "LE500", cs, tuple(e["image_size"]), pf.arithmetic_of(P), unit_nm, CHECK, ROISET, ["Internal"],
                  "Internal", **args)


def result(name, seed=None):
    """The csv's job result, run once a process (the standard job)."""
    seed = SEED if seed is None else int(seed)
    if (seed, name) not in _RES:
        _RES[(seed, name)] = cj.apply_to_csv(make_job(name, seed))
    return _RES[(seed, name)]


def truth_of(name, seed=None):
    return fixture(seed)[1]["csv"][name]


# ------------------------------------------------------------------------------------------------ the batch piece

class BatchTest(unittest.TestCase):
    def test_a_clean_csv_passes_every_site_and_returns_what_the_caller_stores(self):
        res = result("LOT11_W01")
        self.assertEqual((res.state, res.stage), ("done", "features"), res.reason)
        self.assertEqual(res.sites_done, [1, 2, 3, 4])
        self.assertEqual(res.sites_skipped, {})
        self.assertTrue(res.fit.direction.decided_y and res.fit.direction.decided_x)
        self.assertTrue(res.proof_level2.above and res.proof.above)
        self.assertEqual([g.verdict for g in res.gates], ["passed"] * 4)
        self.assertEqual((res.lines_found, res.lines_asked), (120, 120))
        t = res.features.table
        self.assertEqual(sorted(t["SITE"].unique().tolist()), [1, 2, 3, 4])
        self.assertIn(IMAGE_FEATURE, t.columns)
        # what the store needs: the placement, the refinement with its points and arguments, the gates with their names
        self.assertIsNotNone(res.fit.placement)
        self.assertEqual(len(res.refined.sites), 4)
        for g in res.gates:
            for name in ("site", "verdict", "reason", "score", "chance", "n", "lines_found", "lines_asked", "decided_by"):
                self.assertTrue(hasattr(g, name), name)
        print("\n[recipe csv] LOT11_W01: %s; %s; seconds %s" % (res.reason, res.words[-1],
                                                                 {k: round(v, 2) for k, v in res.seconds.items()}))

    def test_the_gate_agrees_with_the_truth_on_every_site(self):
        """Every site of every csv but the one of another image size: the verdict is the truth's `gate.expected` (pass or
        fail by the plain reader against its own chance); the cases name why."""
        _, truth = fixture()
        lines, wrong = [], []
        for name in sorted(truth["csv"]):
            if name == "LOT11_W05":
                continue
            res = result(name)
            self.assertEqual(res.state, "done", (name, res.reason))
            by = {g.site: g for g in res.gates}
            for s, se in sorted(truth["csv"][name]["sites"].items(), key=lambda kv: int(kv[0])):
                exp = se["gate"]["expected"]
                got = "pass" if by[int(s)].passed else "fail"
                lines.append("%s s%s %s (score %.2f chance %.2f, truth r %.2f)" % (name, s, got, by[int(s)].score,
                                                                                   by[int(s)].chance, se["gate"]["abs_r"]))
                if got != exp:
                    wrong.append((name, s, exp, got, by[int(s)].reason))
        print("\n[recipe gate truth] seed %d: %d sites, %d differ from the truth" % (SEED, len(lines), len(wrong)))
        self.assertEqual(wrong, [])

    def test_the_cases(self):
        """b another field of view and c 28 of 30 lines are skipped with their reasons, the others of their csv keep
        theirs; a (flip y) is told and passes; d (another image size) refuses the csv whole; e (a missing Topography image)
        still passes on the Internal channel."""
        b, c = result("LOT11_W02"), result("LOT11_W04")
        self.assertEqual(sorted(b.sites_skipped), [3])
        self.assertRegex(b.sites_skipped[3], r"the score 0\.\d\d is not above chance 0\.\d\d")
        self.assertEqual(sorted(b.sites_done), [1, 2, 4])
        self.assertEqual(sorted(c.sites_skipped), [2])
        # W15: the two rows without a line are placed by the grid (not measured); the die is skipped because the other dies
        # have none placed by the grid (before W15: "the csv has 30 rows, the image shows 28 lines")
        self.assertIn("this die has 2 rows and 0 columns placed by the grid, the other dies 0 and 0", c.sites_skipped[2])
        self.assertEqual(sorted(c.sites_done), [1, 3, 4])
        for r in (b, c):                                  # the skipped site has no rows, the others all
            self.assertEqual(sorted(r.features.table["SITE"].unique().tolist()), sorted(r.sites_done))
            self.assertEqual(len(r.features.table), 600 * len(r.sites_done), r.name)
        a = result("LOT11_W03")
        self.assertEqual((a.state, a.sites_done), ("done", [1, 2, 3, 4]))
        self.assertEqual(truth_of("LOT11_W03")["flip"], "y")
        self.assertTrue(a.fit.direction.decided_y)
        e = result("LOT11_W01")
        self.assertEqual(e.sites_done, [1, 2, 3, 4])
        self.assertIn("Topography3_Site_2.tiff", str(fixture()[1]["missing_files"]))
        d = result("LOT11_W05")
        self.assertEqual((d.state, d.stage), ("refused", "input"))
        self.assertIn("another image size", d.reason)
        self.assertIn("1441 x 881", d.reason)
        self.assertIn("1381 x 831", d.reason)
        self.assertIsNone(d.features)
        print("[recipe cases] b: %s | c: %s | d: %s" % (b.sites_skipped, c.sites_skipped, d.reason))

    def test_a_csv_that_fails_as_a_whole_returns_the_reason(self):
        # the check feature shuffled among the positions of each site: the pooled proof is not above chance
        def shuffled(site, v):
            return np.random.RandomState(5 + site).permutation(v)
        res = cj.apply_to_csv(make_job("LOT11_W01", sites=[1, 2, 3], values=shuffled))
        self.assertEqual(res.state, "refused")
        self.assertIn(res.stage, ("direction", "proof"))
        self.assertIsNone(res.features)
        self.assertTrue(res.reason)
        print("\n[recipe refused] shuffled check feature: stage %s: %s" % (res.stage, res.reason[:200]))
        # every site without an image: refused at the input, the sites named
        res2 = cj.apply_to_csv(make_job("LOT11_W01", sites=[1, 2], no_image=(1, 2)))
        self.assertEqual((res2.state, res2.stage), ("refused", "input"))
        # a site without an image is skipped with its reason, the others go on
        res3 = cj.apply_to_csv(make_job("LOT11_W01", no_image=(2,)))
        self.assertEqual(res3.state, "done")
        self.assertIn(2, res3.sites_skipped)
        self.assertIn("no image", res3.sites_skipped[2])
        self.assertEqual(sorted(res3.sites_done), [1, 3, 4])
        with self.assertRaises(MlError):
            cj.apply_to_csv(make_job("LOT11_W01", sites=[]))

    def test_progress_and_cancel(self):
        seen = []
        res = cj.apply_to_csv(make_job("LOT11_W01", sites=[1, 2]), progress=lambda f, t: seen.append((f, t)))
        self.assertEqual(res.state, "done")
        fr = [f for f, _t in seen]
        self.assertTrue(fr and all(0.0 <= f <= 1.0 for f in fr))
        self.assertEqual(fr, sorted(fr))
        self.assertEqual(fr[-1], 1.0)
        # cancelled after the first progress call: Cancelled, nothing returned
        calls = []

        def cancel():
            return len(calls) > 0
        with self.assertRaises(Cancelled):
            cj.apply_to_csv(make_job("LOT11_W01", sites=[1, 2]), cancel=cancel, progress=lambda f, t: calls.append(f))
        print("\n[recipe cancel] %d progress calls, last %.2f; cancelled after the first" % (len(fr), fr[-1]))

    def test_e577_polarities_and_arguments_come_back(self):
        res = result("LOT11_W01")
        lines = res.refined.lines
        self.assertEqual((lines.polarity_x, lines.polarity_y), ("dark", "bright"))
        self.assertIsNone(lines.x_pitch)
        self.assertEqual(res.refined.args["centre_by"], "mean")
        self.assertEqual(set(res.refined.args), {"window", "rounds", "centre_by", "strip_half"})
        typed = cj.apply_to_csv(make_job("LOT11_W01", sites=[1], x_pitch=59.0))
        self.assertEqual(typed.refined.lines.x_pitch, 59.0)
        # the kind grid: its own arguments, a plain mapping
        pts = [(40 + 30 * i, 40 + 30 * j) for i in range(4) for j in range(4)]
        img = rf_render((200, 200), pts)
        start = np.array(pts, dtype=float) + 1.0
        job = rf.RefineJob([rf.RefineSite(1, img, start, np.array(pts, dtype=float), np.arange(len(pts)))], (30.0, 30.0))
        r = rf.refine_positions(job)
        self.assertEqual(r.args, {"polarity": "bright", "window": rf.WINDOW, "rounds": rf.ROUNDS,
                                  "min_match": rf.MIN_MATCH})
        self.assertTrue(all(isinstance(v, (int, float, str)) for v in r.args.values()))
        print("[recipe args] lines %s polarities %s/%s; grid %s" % (res.refined.args, lines.polarity_x, lines.polarity_y,
                                                                    r.args))

    def test_timing_of_one_csv(self):
        res = result("LOT11_W01")
        base = [quiet_baseline()]
        job = make_job("LOT11_W01")
        import time
        t0 = time.perf_counter()
        again = cj.apply_to_csv(job)
        dt = time.perf_counter() - t0
        base.append(quiet_baseline())
        self.assertEqual(again.sites_done, res.sites_done)
        np.testing.assert_array_equal(again.features.table[IMAGE_FEATURE].to_numpy(),
                                      res.features.table[IMAGE_FEATURE].to_numpy())     # the same job, the same numbers
        print("\n[recipe timing] one csv of fsw_recipe (4 sites of 600 lines, 1381 x 831 px): %.2f s %s" % (
            dt, {k: round(v, 2) for k, v in again.seconds.items()}))
        check_budgets(self, [(dt, 10.0, "one csv, place to features")], base)


def rf_render(size, pts):
    from tests.ml.test_refine import _render
    return _render(size, pts, 6.0)


# ------------------------------------------------------------------------------------------------ the gate on small sites

def gate_site(site=1, n=200, truth=True, seed=0, counts=(30, 30, 20, 20), found=None, flat=False):
    """A site of n lines on a noisy image whose gray level at line i follows the feature (truth) or not."""
    rng = np.random.RandomState(seed)
    img = rng.normal(100.0, 2.0, (400, 400)).astype(np.float32)
    pts = np.column_stack([np.full(n, 200.0), 10.0 + 1.8 * np.arange(n)])
    vals = rng.normal(size=n)
    if flat:
        vals = np.full(n, 3.0)
    for (x, y), v in zip(pts, vals):
        iy = int(round(y))
        if truth and iy < 396:
            img[iy - 1:iy + 2, 196:205] += 6.0 * v
    return GateSite(site, img, pts, vals, found, counts)


class GateTest(unittest.TestCase):
    def test_a_site_that_follows_the_feature_passes_and_one_that_does_not_is_skipped(self):
        a, b = site_gates([gate_site(1, n=200, truth=True), gate_site(2, n=200, truth=False)])
        self.assertEqual((a.verdict, b.verdict), ("passed", "skipped"))
        self.assertGreater(a.score, 0.5)
        self.assertGreater(a.score, a.chance)
        self.assertIn("is above chance", a.reason)
        self.assertRegex(b.reason, r"the score 0\.\d\d is not above chance 0\.\d\d")
        self.assertGreater(b.chance, 0.05)
        self.assertEqual((a.n, a.lines_asked, a.lines_found, a.decided_by), (200, 30, 30, "gate"))

    def test_the_counts_are_checked(self):
        g = site_gates([gate_site(1, counts=(30, 28, 20, 20)), gate_site(2, counts=(30, 30, 20, 19)),
                        gate_site(3, counts=(30, 28, 20, 19))])
        self.assertIn("the csv has 30 rows, the image shows 28 lines", g[0].reason)
        self.assertIn("the csv has 20 columns, the image shows 19 gaps", g[1].reason)
        self.assertIn("rows", g[2].reason)
        self.assertIn("columns", g[2].reason)
        self.assertEqual([x.verdict for x in g], ["skipped"] * 3)
        self.assertEqual((g[0].lines_asked, g[0].lines_found), (30, 28))
        self.assertTrue(site_gates([gate_site(1, counts=None)])[0].passed)           # no counts given: not checked

    def test_a_site_with_too_few_positions_is_said_not_passed_silently(self):
        for n in (4, gt.MIN_N - 1):
            g = site_gates([gate_site(1, n=n, truth=True)])[0]
            self.assertEqual(g.verdict, "skipped", n)
            self.assertEqual(g.small, "few")
            self.assertIn("too few for a score to mean anything", g.reason)
            self.assertIn("%d position" % n, g.reason)
        g = site_gates([gate_site(1, n=20, truth=True, seed=3)])[0]                # judged, with a note
        self.assertEqual(g.small, "rough")
        if g.passed:
            self.assertIn("the score is rough", g.reason)

    def test_the_share_found_and_a_flat_feature(self):
        found = np.ones(200, dtype=bool)
        found[:40] = False
        g = site_gates([gate_site(1, n=200, found=found)])[0]
        self.assertEqual(g.verdict, "skipped")
        self.assertIn("found 160 of the 200 positions", g.reason)
        self.assertAlmostEqual(g.found_share, 0.8)
        f = site_gates([gate_site(1, flat=True)])[0]
        self.assertEqual(f.verdict, "skipped")
        self.assertIn("flat", f.reason)

    def test_the_chance_is_the_sites_own_and_the_seed_makes_it_repeat(self):
        s = gate_site(1, n=200, truth=False)
        a, b = site_gates([s], seed=4)[0], site_gates([s], seed=4)[0]
        self.assertEqual((a.score, a.chance), (b.score, b.chance))
        small = site_gates([gate_site(1, n=30, truth=False)])[0]
        big = site_gates([gate_site(1, n=600, truth=False)])[0]
        self.assertGreater(small.chance, 1.5 * big.chance)             # a site's own n: few positions, a high chance
        print("\n[recipe gate chance] 99th percentile of |r| over 1000 shuffles: n 30 %.3f, n 600 %.3f" % (
            small.chance, big.chance))

    def test_cancel(self):
        with self.assertRaises(Cancelled):
            site_gates([gate_site(1), gate_site(2)], cancel=lambda: True)


# ------------------------------------------------------------------------------------------------ the model record

def agreement(ok=True, digest="d1d2d3d4d5d6d7d8", words=""):
    return FingerprintAgreement(ok, digest if ok else "", {}, words or "All 3 csv hold their image features under one "
                                                                     "digest (%s)." % digest)


class RecordTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if P is None:
            raise unittest.SkipTest(_WHY)
        cls.df = wafers_frame((4, 3, 3, 2, 3, 3), structures=20, seed=2, wafer_effect=0.5)
        cls.df["IMG_Internal_strip_mean"] = cls.df["GLR_FSW_L0"] + 0.05 * np.arange(len(cls.df)) % 1.0
        cls.feats = ["GLR_FSW_L0", "IMG_Internal_strip_mean"]
        cls.cfg = ValidationConfig(scheme="LOWO", selection=SelectionConfig(method="none"))
        cls.under = [TrainedUnder("LE500", agreement(), "fp-text-of-d1d2", "my recipe")]

    def test_the_record_and_its_refusal(self):
        self.assertEqual(image_features_of(self.feats), ["IMG_Internal_strip_mean"])
        self.assertEqual(image_recipe_record(["GLR_FSW_L0"], []), {})                  # no image feature: nothing kept
        rec = image_recipe_record(self.feats, self.under)
        self.assertEqual(rec, {"LE500": {"digest": "d1d2d3d4d5d6d7d8", "fingerprint": "fp-text-of-d1d2",
                                         "recipe": "my recipe"}})
        self.assertEqual(record_uses(rec), [("d1d2d3d4d5d6d7d8", "LE500")])
        bad = [TrainedUnder("LE500", agreement(False, words="csv LOT11_W03 was made under other settings than csv "
                                                           "LOT11_W01: the ROI 'strip' (9 x 3 nm) is there only."), "x")]
        with self.assertRaises(MlError) as ctx:
            image_recipe_record(self.feats, bad)
        self.assertIn("refused", str(ctx.exception))
        self.assertIn("LOT11_W03", str(ctx.exception))                                  # the csv that differs is named
        self.assertIn("LE500", str(ctx.exception))
        with self.assertRaises(MlError):
            image_recipe_record(self.feats, [])                                          # nothing says how they were made
        print("\n[recipe record] refusal: %s" % str(ctx.exception)[:220])

    def test_the_final_model_keeps_it_through_the_store_and_the_registry(self):
        rec = image_recipe_record(self.feats, self.under)
        res = run_validation(self.df, self.feats, self.cfg, image_recipes=rec)
        self.assertEqual(res.final_model.image_recipes, rec)
        self.assertEqual(FinalModel.from_dict(res.final_model.to_dict()).image_recipes, rec)
        old = res.final_model.to_dict()
        old.pop("image_recipes")                                                       # a model trained before this wave
        self.assertEqual(FinalModel.from_dict(old).image_recipes, {})
        root = tempfile.mkdtemp(prefix="semlab-ml-recipe-reg-")
        try:
            db = os.path.join(root, "ml.sqlite")
            store = ExperimentStore(db, root)
            exp = store.save("with image features", res, {"carearea": "LE500"})
            self.assertEqual(store.get(exp).model["image_recipes"], rec)
            reg = ModelRegistry(db, root)
            mv = reg.register(exp, "recipe model", stage="in_use")
            self.assertEqual(mv.image_recipes, rec)
            self.assertEqual(reg.final_model("recipe model").image_recipes, rec)
            self.assertEqual(reg.image_uses(), [("recipe model v1", "d1d2d3d4d5d6d7d8", "LE500")])
            self.assertEqual(reg.image_uses("recipe model", 2), [])
            # a model with no image feature carries none
            res0 = run_validation(self.df, ["GLR_FSW_L0"], self.cfg)
            self.assertEqual(res0.final_model.image_recipes, {})
            reg.register(store.save("plain", res0, {}), "plain model")
            self.assertEqual(len(reg.image_uses()), 1)
            reg.close()
            store.close()
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_a_model_trained_before_this_wave_says_so(self):
        res = run_validation(self.df, self.feats, self.cfg)                              # no record given
        self.assertEqual(res.final_model.image_recipes, {})
        w = record_words(res.final_model)
        self.assertIn("trained before", w)
        self.assertIn("cannot be checked", w)
        self.assertIn("no image features", record_words(run_validation(self.df, ["GLR_FSW_L0"], self.cfg).final_model))
        named = record_words(run_validation(self.df, self.feats, self.cfg,
                                            image_recipes=image_recipe_record(self.feats, self.under)).final_model)
        self.assertIn('recipe "my recipe" (digest d1d2d3d4d5d6d7d8) in care area LE500', named)
        unnamed = image_recipe_record(self.feats, [TrainedUnder("LE500", agreement(), "fp")])
        self.assertIn("no named recipe", record_words({"features": self.feats, "image_recipes": unnamed}))


# ------------------------------------------------------------------------------------------------ the check at prediction

class PredictionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if P is None:
            raise unittest.SkipTest(_WHY)
        cls.df = wafers_frame((4, 3, 3, 2, 3, 3), structures=20, seed=2, wafer_effect=0.5)
        cls.df["IMG_Internal_strip_mean"] = cls.df["GLR_FSW_L0"] + 0.05 * np.arange(len(cls.df)) % 1.0
        cls.feats = ["GLR_FSW_L0", "IMG_Internal_strip_mean"]
        cfg = ValidationConfig(scheme="LOWO", selection=SelectionConfig(method="none"))
        cls.rec = image_recipe_record(cls.feats, [TrainedUnder("LE500", agreement(), "fp", "my recipe")])
        cls.model = run_validation(cls.df, cls.feats, cfg, image_recipes=cls.rec).final_model
        cls.old = run_validation(cls.df, cls.feats, cfg).final_model
        cls.plain = run_validation(cls.df, ["GLR_FSW_L0"], cfg).final_model

    @staticmethod
    def ok(left=None):
        return FeatureCheck(True, "ok", "The image features of csv X were made under the model's settings.", 1, "LE500",
                            left_out=dict(left or {}))

    def test_a_csv_is_predicted_whole_or_not_at_all(self):
        other = FeatureCheck(False, "other fingerprint", "The image features of csv LOT11_W03 were made under other settings "
                             "(aaaa) than the model's (d1d2): the ROI 'strip3' (9 x 3 nm) is there only.", 3, "LE500",
                             ["the ROI 'strip3' (9 x 3 nm) is there only"])
        none = FeatureCheck(False, "no features", "Csv LOT11_W07 keeps no image feature IMG_Internal_strip_mean in care "
                            "area LE500 (it keeps 0 others).", 7, "LE500", missing=["IMG_Internal_strip_mean"])
        stale = FeatureCheck(False, "stale", "The image features of csv LOT11_W08 no longer hold: the images changed.", 8,
                             "LE500")
        c = check_prediction(self.model, {"LOT11_W01": self.ok(), "LOT11_W03": other, "LOT11_W07": none,
                                          "LOT11_W08": stale})
        self.assertFalse(c.ok)
        self.assertEqual(c.predict, ["LOT11_W01"])
        self.assertEqual(sorted(c.refused), ["LOT11_W03", "LOT11_W07", "LOT11_W08"])
        self.assertIn("Csv LOT11_W03 is not predicted", c.refused["LOT11_W03"])
        self.assertIn("IMG_Internal_strip_mean", c.refused["LOT11_W03"])                  # the feature
        self.assertIn("the ROI 'strip3' (9 x 3 nm) is there only", c.refused["LOT11_W03"])      # what differs
        self.assertIn("keeps no image feature", c.refused["LOT11_W07"])
        self.assertIn("images changed", c.refused["LOT11_W08"])
        self.assertIn("nothing is predicted from a mix", " ".join(c.words))
        self.assertIn('recipe "my recipe" (digest d1d2d3d4d5d6d7d8)', c.named)
        self.assertEqual((c.recipe, c.digest), ("my recipe", "d1d2d3d4d5d6d7d8"))
        self.assertEqual(len(c.warnings), 1)                                              # the bit depth is not recorded yet
        self.assertIn("Bit depth unknown", c.warnings[0])
        # a csv nobody asked the store about is refused (nothing was checked)
        none_ = check_prediction(self.model, {"LOT11_W01": FeatureCheck(False, "", "", 1, "LE500")})
        self.assertEqual(none_.predict, [])
        print("\n[recipe check] %s" % " | ".join(c.words))

    def test_a_model_without_a_digest_predicts_with_a_warning_in_the_report(self):
        unchecked = FeatureCheck(True, "unchecked", "The model carries no fingerprint: whether the image features of csv X "
                                 "were made under the same settings cannot be checked.", 1, "LE500")
        c = check_prediction(self.old, {"LOT11_W01": unchecked})
        self.assertTrue(c.ok)
        self.assertEqual(c.predict, ["LOT11_W01"])
        self.assertEqual(len(c.warnings), 1)
        self.assertIn("trained before", c.warnings[0])
        rep = predict_report(self.old, self.df, image_check=c)
        self.assertIn(c.warnings[0], rep["warnings"])
        self.assertEqual(rep["image"]["recipe"], "")
        self.assertIn("trained before", rep["image"]["named"])
        # the report of a model that has a digest names it, and a plain prediction has no `image` key
        good = check_prediction(self.model, {"LOT11_W01": self.ok()})
        rep2 = predict_report(self.model, self.df, image_check=good)
        self.assertEqual(rep2["image"]["digest"], "d1d2d3d4d5d6d7d8")
        self.assertIn("my recipe", rep2["image"]["named"])
        self.assertNotIn("image", predict_report(self.model, self.df))
        # a model with a digest and an answer that never used it proves nothing: refused
        weak = check_prediction(self.model, {"LOT11_W01": unchecked})
        self.assertEqual(weak.predict, [])
        self.assertIn("digest", weak.refused["LOT11_W01"])

    def test_e607_a_csv_of_another_bit_depth_is_refused(self):
        # the field builder-data writes: image_recipes[carearea]["pixel_mode"] on the record, "pixel_mode" on the csv's answer
        rec16 = image_recipe_record(self.feats, [TrainedUnder("LE500", agreement(), "fp", "my recipe", "I;16")])
        self.assertEqual(rec16["LE500"]["pixel_mode"], "i;16")
        self.assertNotIn("pixel_mode", self.rec["LE500"])                                  # unknown is not written
        cfg = ValidationConfig(scheme="LOWO", selection=SelectionConfig(method="none"))
        m16 = run_validation(self.df, self.feats, cfg, image_recipes=rec16).final_model
        self.assertEqual(m16.image_recipes, rec16)
        self.assertEqual(FinalModel.from_dict(m16.to_dict()).image_recipes, rec16)

        def answer(mode):
            a = {"ok": True, "kind": "ok", "words": "ok", "left_out": {}}
            if mode is not None:
                a["pixel_mode"] = mode
            return a
        c = check_prediction(m16, {"A": answer("I;16"), "B": answer("L"), "C": answer(None), "D": answer(" i;16 ")})
        self.assertEqual(sorted(c.predict), ["A", "C", "D"])
        self.assertEqual(sorted(c.refused), ["B"])
        self.assertIn("another bit depth", c.refused["B"])
        self.assertIn("pixel mode l", c.refused["B"])
        self.assertIn("i;16", c.refused["B"])
        self.assertIn("Csv B is not predicted", c.refused["B"])
        self.assertEqual(len(c.warnings), 1)                                               # C: the csv's mode is unknown
        self.assertIn("Bit depth unknown", c.warnings[0])
        self.assertIn("C", c.warnings[0].split("csv ")[1])
        self.assertIn("nothing is predicted from a mix", " ".join(c.words))
        # the matching csv alone: no warning at all
        same = check_prediction(m16, {"A": answer("I;16")})
        self.assertTrue(same.ok)
        self.assertEqual(same.warnings, [])
        # an old record (no mode) against a csv that says its mode: predicted, said unknown
        old = check_prediction(self.model, {"A": answer("L")})
        self.assertEqual(old.predict, ["A"])
        self.assertIn("Bit depth unknown", old.warnings[0])
        print("\n[E-607] %s" % c.refused["B"])

    def test_a_model_without_image_features_needs_no_check(self):
        c = check_prediction(self.plain, {"A": FeatureCheck(False, "no features", "x", 1, "LE500"), "B": self.ok()})
        self.assertTrue(c.ok)
        self.assertEqual(c.predict, ["A", "B"])
        self.assertFalse(c.needs_image)

    def test_the_dies_the_gate_left_out_are_listed_and_not_predicted(self):
        c = check_prediction(self.model, {"LOT11_W02": self.ok({3: "the score 0.02 is not above chance 0.10"}),
                                          "LOT11_W01": self.ok()},
                             die_of_site={"LOT11_W02": {3: "die (0, 0)"}})
        self.assertEqual(c.left_out, {"LOT11_W02": {3: "the score 0.02 is not above chance 0.10"}})
        self.assertIn("die (0, 0)", c.left_out_words[0])
        self.assertIn("not above chance 0.10", c.left_out_words[0])
        rep = predict_report(self.model, self.df, image_check=c)
        self.assertEqual(rep["image"]["left_out"]["LOT11_W02"][3], "the score 0.02 is not above chance 0.10")
        self.assertTrue(any("left out by the per-site gate" in w for w in rep["warnings"]))
        keep = rows_to_predict(c, ["LOT11_W01", "LOT11_W02", "LOT11_W02", "LOT11_W09"], [3, 3, 1, 1])
        self.assertEqual(keep.tolist(), [True, False, True, False])


# ------------------------------------------------------------------------------------------------ the comparison

def synthetic(noise_csv=1.2, noise_img=0.1, seed=3, wafers=(5, 4, 5, 4, 5, 4, 5)):
    df = wafers_frame(wafers, structures=20, seed=seed, wafer_effect=0.8)
    rng = np.random.RandomState(seed + 100)
    base = df["GLR_FSW_L0"].to_numpy()
    df["CSVF"] = base + rng.normal(0.0, noise_csv, len(df))
    df["IMG_good"] = base + rng.normal(0.0, noise_img, len(df))
    df["IMG_same"] = base + rng.normal(0.0, noise_csv, len(df))
    df["IMG_noise"] = rng.normal(size=len(df))
    return df


class CompareTest(unittest.TestCase):
    cfg = ValidationConfig(scheme="LOWO", selection=SelectionConfig(method="none"))

    def test_a_clearly_better_image_feature_exceeds_the_spread(self):
        df = synthetic()
        c = compare_with_images(df, ["CSVF"], ["IMG_good"], self.cfg)
        self.assertEqual(c.features, {"A": ["CSVF"], "B": ["IMG_good"], "C": ["CSVF", "IMG_good"]})
        self.assertEqual(list(c.table["variant"]), ["A", "B", "C"])
        self.assertLess(c.table["rmse"][1], c.table["rmse"][0])
        self.assertEqual(c.n_folds, 7)
        self.assertGreaterEqual(c.tests["improved"][0], 6)
        self.assertTrue(c.tests["exceeds"][0])
        self.assertIn("the difference exceeds the folds' spread", c.verdicts["B"])
        self.assertIn("the image features give the lower error", c.verdicts["B"])
        self.assertIn("of 7 folds have a lower RMSE", c.verdicts["B"])
        for col in ("rmse_lo", "rmse_hi", "r2_lo", "r2_hi"):                            # intervals, from the validation's own
            self.assertTrue(c.table[col].notna().all(), col)
        np.testing.assert_allclose(c.folds["diff_B"], c.folds["rmse_B"] - c.folds["rmse_A"])
        self.assertEqual(c.tem_warning, "")
        print("\n[recipe compare synthetic] A %.3f B %.3f C %.3f; %s" % (c.table["rmse"][0], c.table["rmse"][1],
                                                                       c.table["rmse"][2], c.verdicts["B"][-160:]))

    def test_an_equal_feature_shows_no_difference_and_noise_is_worse(self):
        df = synthetic()
        s = compare_with_images(df, ["CSVF"], ["IMG_same"], self.cfg, add=False)
        self.assertEqual(list(s.table["variant"]), ["A", "B"])
        self.assertFalse(s.tests["exceeds"][0])
        self.assertIn("no difference is shown", s.verdicts["B"])
        n = compare_with_images(df, ["CSVF"], ["IMG_noise"], self.cfg)
        self.assertTrue(n.tests["exceeds"][0])
        self.assertIn("the image features give the higher error", n.verdicts["B"])

    def test_the_same_rows_one_n_said(self):
        df = synthetic()
        gone = np.arange(0, len(df), 7)
        df.loc[df.index[gone], "IMG_good"] = np.nan                                      # image features not read there
        c = compare_with_images(df, ["CSVF"], ["IMG_good"], self.cfg)
        self.assertEqual(c.n, len(df) - len(gone))
        self.assertEqual(c.n_dropped, len(gone))
        self.assertEqual({int(r.n_rows) for r in c.results.values()}, {c.n})
        self.assertEqual(list(c.table["n"]), [c.n] * 3)
        self.assertIn("the same %d rows" % c.n, c.words[0])
        self.assertIn("%d of the %d rows with a TEM value lack one" % (len(gone), len(df)), c.words[0])
        # the same folds: the same groups in the same order for every variant
        groups = [list(r.folds["group"]) for r in c.results.values()]
        self.assertEqual(groups[0], groups[1])
        self.assertEqual(groups[0], groups[2])

    def test_under_five_folds_it_cannot_be_told(self):
        df = synthetic(wafers=(5, 4, 5, 4))
        c = compare_with_images(df, ["CSVF"], ["IMG_good"], self.cfg)
        self.assertEqual(c.n_folds, 4)
        self.assertIsNone(c.tests["exceeds"][0])
        self.assertIn("cannot be told", c.verdicts["B"])
        self.assertNotIn("exceeds the folds", c.verdicts["B"])

    def test_lodo_and_the_tem_warning_and_pairs(self):
        df = synthetic()
        c = compare_with_images(df, ["CSVF", "GLR_BSW_L0"], ["IMG_good"], ValidationConfig(
            scheme="LODO", selection=SelectionConfig(method="none")), roi_chosen_on_tem=True)
        self.assertEqual(c.scheme, "LODO")
        self.assertGreater(c.n_folds, 7)
        self.assertEqual(c.features["B"], ["IMG_good", "GLR_BSW_L0"])                    # only the paired one is replaced
        self.assertEqual(c.features["C"], ["CSVF", "GLR_BSW_L0", "IMG_good"])
        self.assertIn("chosen on a TEM screen over the wafers validated on", c.tem_warning)
        self.assertIn(c.tem_warning, c.sentence)
        self.assertEqual(variant_features(["a", "b"], ["x", "y"], [("b", "x")]), {
            "A": ["a", "b"], "B": ["a", "x"], "C": ["a", "b", "x", "y"]})
        with self.assertRaises(MlError):
            variant_features(["a"], ["x"], [("zzz", "x")])
        with self.assertRaises(MlError):
            compare_with_images(df, ["CSVF"], ["NOPE"], self.cfg)

    def test_the_rule_is_said(self):
        c = compare_with_images(synthetic(), ["CSVF"], ["IMG_good"], self.cfg)
        self.assertIn("95 % interval of the mean per-fold RMSE difference", c.sentence)
        self.assertIn("under 5 folds it is not told", c.sentence)

    def test_cancel(self):
        with self.assertRaises(Cancelled):
            compare_with_images(synthetic(), ["CSVF"], ["IMG_good"], self.cfg, cancel=lambda: True)


class FswCompareTest(unittest.TestCase):
    """A, B and C under LOWO and LODO on the fsw_recipe's TEM rows, the image features read at the refined points by the real
    pipeline (not at the truth), beside qa's perfect reader (truth `reference.perfect_reader`: GL LOWO 2.229 / LODO 2.089, image
    LOWO 1.873 / LODO 1.732, on the 510 rows of 5 wafers and 17 dies)."""

    @classmethod
    def table(cls):
        if "table" not in _RES:
            _, truth = fixture()
            tem = truth["tem"]["by_csv"]
            rows = []
            case_dies = {("LOT11_W02", 3), ("LOT11_W04", 2), ("LOT11_W01", 2)}
            for name in sorted(truth["csv"]):
                e = truth["csv"][name]
                if name not in tem or e["held_out"] or name == "LOT11_W05":
                    continue
                ft = result(name).features.table
                key = {(int(s), int(r)): i for i, (s, r) in enumerate(zip(ft["SITE"], ft["SRCROW"]))}
                pos = tem[name]["positions"]
                for i in range(len(pos["tem"])):
                    s, r = int(pos["site"][i]), int(pos["srcrow"][i])
                    if (name, s) in case_dies or (s, r) not in key:
                        continue
                    k = key[(s, r)]
                    die = e["sites"][str(s)]["die"]
                    rows.append({"LOTID": "LOT11", "WAFERID": name, "XINDEX": die[0], "YINDEX": die[1], "SITE": s,
                                 "TEM": pos["tem"][i], "GL": pos["gl"][i], "IMG_true": pos["image_true"][i],
                                 IMAGE_FEATURE: ft[IMAGE_FEATURE].iloc[k], PLAIN_FEATURE: ft[PLAIN_FEATURE].iloc[k]})
            _RES["table"] = pd.DataFrame(rows)
        return _RES["table"]

    def test_the_real_pipeline_beside_the_perfect_reader(self):
        _, truth = fixture()
        ref = truth["reference"]["perfect_reader"]
        df = self.table()
        self.assertEqual(len(df), truth["reference"]["n_rows"])
        lines = []
        for scheme in ("LOWO", "LODO"):
            cfg = ValidationConfig(scheme=scheme, selection=SelectionConfig(method="none"))
            real = compare_with_images(df, ["GL"], [IMAGE_FEATURE], cfg)
            perfect = compare_with_images(df, ["GL"], ["IMG_true"], cfg)
            plain = compare_with_images(df, ["GL"], [PLAIN_FEATURE], cfg)
            qa_gl, qa_img = ref["gl"][scheme]["rmse"], ref["image_true"][scheme]["rmse"]
            r, p = real.table["rmse"].tolist(), perfect.table["rmse"].tolist()
            # A is the csv's feature read as qa reads it, B the perfect reader on our folds: both within a few percent of
            # qa's own (qa standardises and uses its own alpha grid)
            self.assertLess(abs(r[0] - qa_gl) / qa_gl, 0.02, (scheme, r[0], qa_gl))
            self.assertLess(abs(p[1] - qa_img) / qa_img, 0.02, (scheme, p[1], qa_img))
            # the real pipeline (a strip and the ground under it, their difference) is as good as the perfect reader's
            # and clearly better than the csv's own feature
            self.assertLess(r[1], r[0])
            self.assertLess(r[1], 1.05 * qa_img)
            self.assertTrue(real.tests["exceeds"][0], real.verdicts["B"])
            # the plain strip mean (no ground taken out) follows the line's gain and trend, not its signal: worse than A
            self.assertGreater(plain.table["rmse"][1], plain.table["rmse"][0])
            lines.append("%s n %d, %d folds: A %.3f (qa %.3f) | B %.3f [%.3f, %.3f] | C %.3f | perfect reader B %.3f (qa %.3f) | "
                         "plain strip mean B %.3f | B-A per fold mean %+.3f, %d of %d folds lower, %s" % (
                             scheme, real.n, real.n_folds, r[0], qa_gl, r[1], real.table["rmse_lo"][1],
                             real.table["rmse_hi"][1], r[2], p[1], qa_img, plain.table["rmse"][1],
                             real.tests["mean_diff"][0], real.tests["improved"][0], real.n_folds,
                             "exceeds the spread" if real.tests["exceeds"][0] else "within the spread"))
        print("\n[recipe compare fsw] " + "\n[recipe compare fsw] ".join(lines))


# ------------------------------------------------------------------------------------------------ 30,000 rows (R-4)

class ScaleTest(unittest.TestCase):
    def test_the_gate_and_the_comparison_at_30000_rows(self):
        import time
        rng = np.random.RandomState(2)
        img = rng.normal(100.0, 2.0, (2048, 2048)).astype(np.float32)
        n = 30000
        pts = np.column_stack([rng.uniform(20, 2000, n), rng.uniform(20, 2000, n)])
        vals = rng.normal(size=n)
        base = [quiet_baseline()]
        t0 = time.perf_counter()
        g = site_gates([GateSite(1, img, pts, vals, None, (30, 30, 20, 20))])[0]
        t_gate = time.perf_counter() - t0
        self.assertEqual(g.n, n)
        self.assertEqual(g.verdict, "skipped")                      # noise: its score is below its own chance
        self.assertLess(g.chance, 0.03)                              # and the chance of 30,000 positions is small
        df = scale_frame(n_features=4, n_wafers=2, dies_per_wafer=25)
        r = np.random.RandomState(1)
        df["CSVF"] = df["GLR_FSW_L0"] + r.normal(0.0, 1.2, len(df))
        df["IMG_good"] = df["GLR_FSW_L0"] + r.normal(0.0, 0.1, len(df))
        cfg = ValidationConfig(scheme="LODO", selection=SelectionConfig(method="none"))
        t0 = time.perf_counter()
        c = compare_with_images(df, ["CSVF"], ["IMG_good"], cfg)
        t_cmp = time.perf_counter() - t0
        base.append(quiet_baseline())
        self.assertEqual((c.n, c.n_folds), (30000, 50))
        self.assertTrue(c.tests["exceeds"][0])
        print("\n[recipe scale] gate of one site of 30,000 positions on 2048 px: %.2f s; A/B/C under LODO, 30,000 rows, 50 dies: "
              "%.2f s" % (t_gate, t_cmp))
        check_budgets(self, [(t_gate, 6.0, "gate, 30,000 positions"), (t_cmp, 10.0, "A, B, C on 30,000 rows under LODO")], base)


# ------------------------------------------------------------------------------------------------ the false-skip rate

@unittest.skipUnless(SLOW, "five more fixtures, about 40 s each (SEMLAB_SLOW=1)")
class FalseSkipTest(unittest.TestCase):
    SEEDS = (3, 23, 31, 47, 59)

    def test_clean_sites_over_seeds(self):
        n_clean = n_false_skip = n_false_pass = 0
        worst = 99.0
        for seed in self.SEEDS:
            _, truth = fixture(seed)
            for name in sorted(truth["csv"]):
                if name == "LOT11_W05":
                    continue
                res = result(name, seed)
                for g in res.gates:
                    exp = truth["csv"][name]["sites"][str(g.site)]["gate"]["expected"]
                    if exp == "pass":
                        n_clean += 1
                        n_false_skip += int(not g.passed)
                        worst = min(worst, g.score / g.chance)
                    else:
                        n_false_pass += int(g.passed)
            shutil.rmtree(_FIX.pop(seed)[0], ignore_errors=True)
            for k in [k for k in _RES if k[0] == seed]:
                _RES.pop(k)
        print("\n[recipe false skip] seeds %s: %d clean sites, %d falsely skipped, %d planted failures passed; least "
              "score over chance %.2f" % (self.SEEDS, n_clean, n_false_skip, n_false_pass, worst))
        self.assertEqual(n_false_skip, 0)
        self.assertEqual(n_false_pass, 0)


if __name__ == "__main__":
    unittest.main()
