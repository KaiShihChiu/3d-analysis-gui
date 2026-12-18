"""Image features at the placed positions (decision D-50 part C, points 1 to 5; plan item W8-ml-position-features;
inbox E-476), on qa's `placed` and `placed_approx` presets and on synthetic images.

The fixtures are qa's generator's, made once a process by tests/ml/test_profiles.py (`placed`) and
tests/ml/test_refine.py (`placed_approx`, with its chain: pin, fit_sites, refine); this module uses theirs through
tests/ml/test_placescore.py's `areas()`. qa's driver: the pad's core level follows GLR_FSW_L0 (core = 0.42 + 0.09 z +
0.06 t + 0.02 e, z = (GLR_FSW_L0 - 40) / 2); the background between pads is flat (0.18 before each file's gain and
offset). The ROIs are drawn from the truth's geometry: `core` a square inside the core, `bg` a square on the
background between four pads.

Printed: `[posfeat driver]`, `[posfeat offset]`, `[posfeat jump]`, `[posfeat approx]`, `[posfeat timing]`;
`[posfeat scale]` (30,000 positions) only with SEMLAB_SLOW=1."""
import multiprocessing
import os
import time
import unittest
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from semlab.ml import Cancelled, MlError
from semlab.ml import posfeat as pf
from tests.ml import test_placescore as tps
from tests.ml import test_refine as tr
from tests.ml._budgets import check_budgets, quiet_baseline

UNIT_NM = {"um": 1e3, "mm": 1e6}
DRIVER, NULL = "GLR_FSW_L0", "GLR_HGT_L0"


def roiset_of(ce, ca="LE500"):
    """The truth's geometry: `core` a square of half width 0.6 x the core radius (0.55 x the pad radius, 0.32 x the
    smaller pitch), `bg` a square of half width 0.08 pitch centred at 0.4 pitch along x and y (between four pads),
    the patch one pitch each way; `bg` the reference, the pair (core, bg)."""
    px, py = (float(v) for v in ce["pitch_nm"])
    h = 0.6 * 0.55 * 0.32 * min(px, py)
    b = 0.08 * min(px, py)
    return pf.RoiSet(ca, (px, py), (pf.RoiBox("core", -h, -h, h, h),
                                    pf.RoiBox("bg", 0.4 * px - b, 0.4 * py - b, 0.4 * px + b, 0.4 * py + b)),
                     reference="bg", pairs=(("core", "bg"),))


def area_job(a, norm="raw", images=None, **kw):
    """A FeatureJob of one `placed` csv and care area at the truth's pixels (refined = placed = truth, all found)."""
    sites = []
    for s in a.sites:
        img = s.image if images is None else images[s.site]
        sites.append(pf.FeatureSite(s.site, np.array(a.rows[s.site]), s.truth_px, s.truth_px, None,
                                    {"internal": img}))
    return pf.FeatureJob(sites, ["internal"], roiset_of(a.ce, a.ca), a.matrix, UNIT_NM[a.e["unit"]], True, norm,
                         **kw)


def csv_rows(a):
    """The csv's rows of the area: SRCROW and the truth's four features."""
    parts = [pd.DataFrame({"SRCROW": a.rows[s.site]}).assign(**{f: a.col(s.site, f) for f in a.feats})
             for s in a.sites]
    return pd.concat(parts, ignore_index=True)


def _r(table, img, feat):
    t = table[(table["image_feature"] == img) & (table["feature"] == feat)]
    return float(t["r"].iloc[0])


class RoiSetTest(unittest.TestCase):
    def test_problems_name_every_refusal(self):
        ok = pf.RoiSet("LE500", (24.0, 32.0), (pf.RoiBox("core", -2, -2, 2, 2), pf.RoiBox("bg", 8, 10, 11, 14)),
                       "bg", (("core", "bg"),))
        self.assertEqual(ok.problems(), [])
        self.assertIs(ok.check(), ok)
        cases = {
            "cannot be used in a feature name": [pf.RoiBox("core_1", -1, -1, 1, 1)],
            "letter, then": [pf.RoiBox("1a", -1, -1, 1, 1)],
            "(no '_'": [pf.RoiBox("a b", -1, -1, 1, 1)],
            "Two ROIs are named": [pf.RoiBox("Core", -1, -1, 1, 1), pf.RoiBox("core", -2, -2, 2, 2)],
            "is empty": [pf.RoiBox("top", 1, -1, 1, 1)],
            "reaches outside the patch": [pf.RoiBox("wide", -13, -1, 1, 1)],
            "whole-image statistic": [pf.RoiBox("grad", -1, -1, 1, 1)],
            "not a number": [pf.RoiBox("n", float("nan"), -1, 1, 1)],
        }
        for words, rois in cases.items():
            p = pf.RoiSet("LE500", (24.0, 32.0), rois).problems()
            self.assertTrue(any(words in x for x in p), (words, p))
            with self.assertRaises(MlError):
                pf.RoiSet("LE500", (24.0, 32.0), rois).check()
        box = (pf.RoiBox("a", -1, -1, 1, 1), pf.RoiBox("b", 2, 2, 3, 3))
        for kw, words in (({"reference": "c"}, "reference ROI 'c'"), ({"pairs": (("a", "c"),)}, "not in the set"),
                          ({"pairs": (("a", "a"),)}, "one ROI twice"),
                          ({"pairs": (("a", "b"), ("a", "b"))}, "given twice")):
            p = pf.RoiSet("LE500", (24.0, 32.0), box, **kw).problems()
            self.assertTrue(any(words in x for x in p), (kw, p))
        self.assertTrue(pf.RoiSet("", (24.0, 32.0), box).problems())
        self.assertTrue(pf.RoiSet("LE500", (0.0, 32.0), box).problems())
        self.assertTrue(pf.RoiSet("LE500", (24.0, 32.0), ()).problems())
        # the patch's edge itself is inside
        self.assertEqual(pf.RoiSet("LE500", (24.0, 32.0), (pf.RoiBox("e", -12, -16, 12, 16),)).problems(), [])

    def test_dict_digest_and_pixels(self):
        rs = roiset_of({"pitch_nm": [24.0, 32.0]})
        back = pf.RoiSet.from_dict(rs.to_dict())
        self.assertEqual(back, rs)
        self.assertEqual(back.digest(), rs.digest())
        moved = pf.RoiSet.from_dict(dict(rs.to_dict(), rois=[dict(rs.to_dict()["rois"][0], x0=-2.0),
                                                             rs.to_dict()["rois"][1]]))
        self.assertNotEqual(moved.digest(), rs.digest())
        # a box 4 nm along the csv's x by 2 nm along its y, 1 to 5 nm right and 3 to 5 nm up of the centre
        box = pf.RoiSet("LE500", (24.0, 32.0), (pf.RoiBox("w", 1, 3, 5, 5),))
        # 1 nm/px, csv in um: 1000 px per um; no turn: columns along x, rows down for y up
        p0 = box.to_pixels([[1000.0, 0.0], [0.0, -1000.0]], 1e3)[0]
        self.assertEqual((p0.width_px, p0.height_px), (4, 2))
        self.assertEqual(p0.centre_px, (3.0, -4.0))
        self.assertTrue(p0.aligned)
        # 0.5 nm/px, csv in mm, turned 90 and flipped x (qa's LOT06_W01 matrix: 2e6 px per mm)
        m = np.array([[0.0, -2e6], [-2e6, 0.0]])
        p1 = box.to_pixels(m, 1e6)[0]
        self.assertEqual((p1.width_px, p1.height_px), (4, 8))
        np.testing.assert_allclose(p1.centre_px, (-8.0, -6.0))
        back = pf.roi_from_pixels("w", p1.span_px, m, 1e6)
        np.testing.assert_allclose([back.x0, back.y0, back.x1, back.y1], [1, 3, 5, 5], atol=1e-12)
        tilt = box.to_pixels([[707.1, 707.1], [707.1, -707.1]], 1e3)[0]
        self.assertFalse(tilt.aligned)
        self.assertIn("bounding box", tilt.words)
        with self.assertRaises(MlError):
            box.to_pixels([[1.0, 0.0], [0.0, 0.0]], 1e3)
        with self.assertRaises(MlError):
            box.to_pixels([[1.0, 0.0], [0.0, 1.0]], 0.0)


def _synthetic(n_sites=3, size=(80, 60), seed=0):
    """Sites of a 4 x 3 grid at 16 px pitch on noise; the csv in um at 1 nm/px (1000 px per um)."""
    rng = np.random.RandomState(seed)
    cc, rr = np.meshgrid(np.arange(4), np.arange(3))
    pts = np.column_stack([12.0 + 16 * cc.ravel(), 12.0 + 16 * rr.ravel()])
    sites = []
    for k in range(n_sites):
        img = rng.normal(100.0, 5.0, (size[1], size[0]))
        sites.append((k + 1, img, pts.copy(), np.arange(12) + 100 * k))
    return sites


_EYE = [[1000.0, 0.0], [0.0, -1000.0]]
_SET = pf.RoiSet("LE500", (16.0, 16.0), (pf.RoiBox("core", -2.5, -2.5, 2.5, 2.5),
                                         pf.RoiBox("bg", 4.0, 4.0, 7.0, 7.0)), "bg", (("core", "bg"),))


class StatisticsTest(unittest.TestCase):
    def test_values_against_the_box_pixels_and_the_reasons(self):
        """Each statistic equals numpy on the box's pixels (5 x 5 at the rounded centre); off the image, a NaN
        pixel, a channel missing, a refined point not found: NaN with its reason counted per feature."""
        sites = _synthetic()
        fs = []
        for site, img, pts, keys in sites:
            ref = pts + np.array([0.3, -0.4])
            found = np.ones(12, dtype=bool)
            if site == 2:
                found[5] = False                       # not found: NaN under refined_only
                ref[0] = [1.0, 1.0]                    # the core box leaves the image
                img[int(ref[3, 1]), int(ref[3, 0])] = np.nan
            fs.append(pf.FeatureSite(site, keys, pts, ref, found,
                                     {"internal": img} if site != 3 else {"internal": img, "topo1": img}))
        job = pf.FeatureJob(fs, ["internal", "topo1"], _SET, _EYE, 1e3, True, "raw")
        got = pf.position_features(job)
        self.assertEqual(got.columns, pf.feature_names(["internal", "topo1"], _SET, "raw"))
        self.assertEqual(got.columns[:5], ["IMG_internal_core_%s" % s for s in pf.STATS])
        self.assertEqual(got.columns[10:12], ["IMG_internal_core_minus_bg", "IMG_internal_core_over_bg"])
        self.assertEqual(list(got.table.columns[:2]), ["SRCROW", "SITE"])
        self.assertEqual(len(got.table), 36)
        site1 = sites[0]
        c = np.floor(site1[2][4] + np.array([0.3, -0.4]) - 2 + 0.5).astype(int)
        box = site1[1][c[1]:c[1] + 5, c[0]:c[0] + 5].ravel()
        row = got.table.iloc[4]
        np.testing.assert_allclose([row["IMG_internal_core_mean"], row["IMG_internal_core_std"],
                                    row["IMG_internal_core_median"], row["IMG_internal_core_p10"],
                                    row["IMG_internal_core_p90"]],
                                   [box.mean(), box.std(), np.median(box), np.percentile(box, 10),
                                    np.percentile(box, 90)], rtol=0, atol=1e-12)
        self.assertAlmostEqual(row["IMG_internal_core_minus_bg"],
                               row["IMG_internal_core_mean"] - row["IMG_internal_bg_mean"], places=12)
        self.assertAlmostEqual(row["IMG_internal_core_over_bg"],
                               row["IMG_internal_core_mean"] / row["IMG_internal_bg_mean"], places=12)
        t = got.table.set_index("SRCROW")
        self.assertTrue(np.isnan(t.loc[105, "IMG_internal_core_mean"]))          # not found
        self.assertTrue(np.isnan(t.loc[100, "IMG_internal_core_mean"]))          # off the image
        self.assertTrue(np.isnan(t.loc[103, "IMG_internal_core_mean"]))          # a NaN pixel
        self.assertTrue(np.isnan(t.loc[1, "IMG_topo1_core_mean"]))               # no topo1 image on site 1
        self.assertFalse(np.isnan(t.loc[201, "IMG_topo1_core_mean"]))
        m = got.missing
        self.assertEqual(int(m.loc["IMG_internal_core_mean", "not_found"]), 1)
        self.assertEqual(int(m.loc["IMG_internal_core_mean", "off_image"]), 1)
        self.assertEqual(int(m.loc["IMG_internal_core_mean", "nan_pixels"]), 1)
        self.assertEqual(int(m.loc["IMG_topo1_core_mean", "no_image"]), 23)       # site 1 (12) and site 2 (11 read)
        # the bg box (5.5 px right and up of the point) leaves the image at (1, 1) too
        self.assertEqual(int(m.loc["IMG_internal_bg_mean", "off_image"]), 1)
        self.assertEqual(int(m.loc["IMG_internal_bg_mean", "nan_pixels"]), 0)
        self.assertEqual(int(m.loc["IMG_internal_core_minus_bg", "off_image"]), 1)
        self.assertEqual(got.reasons["not_found"], 4)                            # 2 channels x 2 ROIs
        self.assertEqual(int(m.to_numpy().sum()), int(got.table[got.columns].isna().sum().sum()))
        self.assertEqual(list(got.centre[12:18]), ["refined"] * 5 + [""])
        self.assertEqual((got.n_refined, got.n_placed), (35, 0))
        self.assertTrue(any("not found" in w for w in got.words))
        # refined_only False: the position not found is read at its placed point
        job2 = pf.FeatureJob(fs, ["internal"], _SET, _EYE, 1e3, True, "raw", refined_only=False)
        got2 = pf.position_features(job2)
        self.assertEqual(got2.centre[17], "placed")
        self.assertFalse(np.isnan(got2.table.iloc[17]["IMG_internal_core_mean"]))
        self.assertEqual(int(got2.missing.loc["IMG_internal_core_mean", "not_found"]), 0)

    def test_refusals(self):
        site, img, pts, keys = _synthetic(1)[0]
        fs = [pf.FeatureSite(site, keys, pts, pts, None, {"internal": img})]

        class Proof(object):
            accepted = False
            words = "No placement score accepted for care area LE500."

        for acc, words in ((False, "accept the placement score"), (None, "no proof"), (Proof(), "No placement")):
            with self.assertRaises(MlError) as cm:
                pf.position_features(pf.FeatureJob(fs, ["internal"], _SET, _EYE, 1e3, acc))
            self.assertIn("D-51", str(cm.exception))
            self.assertIn(words, str(cm.exception))
        Proof.accepted = True
        self.assertEqual(len(pf.position_features(pf.FeatureJob(fs, ["internal"], _SET, _EYE, 1e3, Proof())).table), 12)
        bad = [
            pf.FeatureJob(fs, ["internal"], _SET, _EYE, 1e3, True, "image"),
            pf.FeatureJob(fs, ["internal"], pf.RoiSet("LE500", (16.0, 16.0), _SET.rois), _EYE, 1e3, True, "ref_sub"),
            pf.FeatureJob(fs, ["internal"], pf.RoiSet("LE500", (16.0, 16.0), _SET.rois), _EYE, 1e3, True, "ratio"),
            pf.FeatureJob(fs, ["in_ternal"], _SET, _EYE, 1e3, True),
            pf.FeatureJob(fs, ["internal", "Internal"], _SET, _EYE, 1e3, True),
            pf.FeatureJob([pf.FeatureSite(site, keys, pts, None, None, {"internal": img})], ["internal"], _SET, _EYE,
                          1e3, True),
            pf.FeatureJob([pf.FeatureSite(site, keys, pts[:5], pts, None, {"internal": img})], ["internal"], _SET,
                          _EYE, 1e3, True),
        ]
        for job in bad:
            with self.assertRaises(MlError):
                pf.position_features(job)
        # without refined points but placed allowed: read at the placed points
        got = pf.position_features(pf.FeatureJob([pf.FeatureSite(site, keys, pts, None, None, {"internal": img})],
                                                 ["internal"], _SET, _EYE, 1e3, True, refined_only=False))
        self.assertEqual(got.n_placed, 12)


class NormTest(unittest.TestCase):
    def test_the_arithmetic_of_each_norm(self):
        """ref_sub: v - L (L = the image's median of the reference ROI's mean), std and differences as read, ratio
        (a - L) / (b - L), none over the reference itself; ref_scale: divided by S (the median of the reference's
        pixel spread); ratio: only mean_a / mean_b. Two routes (R-203): each from the raw table by hand."""
        sites = _synthetic()
        fs = [pf.FeatureSite(s, k, p, p, None, {"internal": i}) for s, i, p, k in sites]
        rs = pf.RoiSet("LE500", (16.0, 16.0), _SET.rois + (pf.RoiBox("top", -2.0, 3.0, 2.0, 6.0),), "bg",
                       (("core", "bg"), ("core", "top")))
        raw = pf.position_features(pf.FeatureJob(fs, ["internal"], rs, _EYE, 1e3, True, "raw")).table
        sub = pf.position_features(pf.FeatureJob(fs, ["internal"], rs, _EYE, 1e3, True, "ref_sub"))
        scl = pf.position_features(pf.FeatureJob(fs, ["internal"], rs, _EYE, 1e3, True, "ref_scale"))
        rat = pf.position_features(pf.FeatureJob(fs, ["internal"], rs, _EYE, 1e3, True, "ratio"))
        self.assertNotIn("IMG_internal_core_over_bg", sub.columns)
        self.assertIn("IMG_internal_core_over_top", sub.columns)
        self.assertEqual(rat.columns, ["IMG_internal_core_over_bg", "IMG_internal_core_over_top"])
        diff = 0.0
        for site in (1, 2, 3):
            r = raw[raw["SITE"] == site]
            L = float(np.median(r["IMG_internal_bg_mean"]))
            S = float(np.median(r["IMG_internal_bg_std"]))
            s1 = sub.table[sub.table["SITE"] == site]
            s2 = scl.table[scl.table["SITE"] == site]
            s3 = rat.table[rat.table["SITE"] == site]
            for roi in ("core", "bg", "top"):
                for st in ("mean", "median", "p10", "p90"):
                    c = "IMG_internal_%s_%s" % (roi, st)
                    diff = max(diff, np.abs(s1[c].to_numpy() - (r[c].to_numpy() - L)).max(),
                               np.abs(s2[c].to_numpy() - (r[c].to_numpy() - L) / S).max())
                c = "IMG_internal_%s_std" % roi
                diff = max(diff, np.abs(s1[c].to_numpy() - r[c].to_numpy()).max(),
                           np.abs(s2[c].to_numpy() - r[c].to_numpy() / S).max())
            c = "IMG_internal_core_minus_bg"
            diff = max(diff, np.abs(s2[c].to_numpy() - r[c].to_numpy() / S).max())
            want = (r["IMG_internal_core_mean"] - L) / (r["IMG_internal_top_mean"] - L)
            diff = max(diff, np.abs(s1["IMG_internal_core_over_top"].to_numpy() - want.to_numpy()).max())
            want = r["IMG_internal_core_mean"] / r["IMG_internal_bg_mean"]
            diff = max(diff, np.abs(s3["IMG_internal_core_over_bg"].to_numpy() - want.to_numpy()).max())
        self.assertLess(diff, 1e-9)
        self.assertIn("median over the image's positions of the reference ROI 'bg'", sub.arithmetic)
        self.assertEqual(sub.signature["reference"], "bg")
        self.assertEqual(sub.signature["roiset_digest"], rs.digest())

    def test_zero_denominator_and_no_reference(self):
        img = np.zeros((60, 80))
        cc, rr = np.meshgrid(np.arange(4), np.arange(3))
        pts = np.column_stack([12.0 + 16 * cc.ravel(), 12.0 + 16 * rr.ravel()])
        img2 = np.full((60, 80), 5.0)
        img2[:, 60:] = np.nan                          # the reference box of the last column holds NaN
        fs = [pf.FeatureSite(1, np.arange(12), pts, pts, None, {"internal": img})]
        got = pf.position_features(pf.FeatureJob(fs, ["internal"], _SET, _EYE, 1e3, True, "raw"))
        self.assertEqual(int(got.missing.loc["IMG_internal_core_over_bg", "zero_denominator"]), 12)
        self.assertTrue(got.table["IMG_internal_core_over_bg"].isna().all())
        self.assertFalse(got.table["IMG_internal_core_minus_bg"].isna().any())
        fs = [pf.FeatureSite(1, np.arange(12), pts, pts, None, {"internal": img2})]
        got = pf.position_features(pf.FeatureJob(fs, ["internal"], _SET, _EYE, 1e3, True, "ref_scale"))
        # the spread of a flat reference is 0: every value of the image is refused, said as no_reference
        self.assertTrue(got.table[got.columns].isna().all().all())
        self.assertGreater(int(got.missing["no_reference"].sum()), 0)


class JumpTest(unittest.TestCase):
    def test_share_between_sites(self):
        rng = np.random.RandomState(1)
        site = np.repeat([1, 2, 3, 4], 50)
        jump = np.repeat([0.0, 5.0, -3.0, 2.0], 50) + rng.normal(0, 1, 200)
        still = rng.normal(0, 1, 200)
        t = pd.DataFrame({"SRCROW": np.arange(200), "SITE": site, "J": jump, "S": still, "F": 1.0})
        t.loc[3, "S"] = np.nan
        got = pf.jump_table(t).set_index("feature")
        g = pd.Series(jump).groupby(site).mean()
        want = float((50 * (g - jump.mean()) ** 2).sum() / ((jump - jump.mean()) ** 2).sum())
        self.assertAlmostEqual(got.loc["J", "share"], want, places=12)
        self.assertTrue(bool(got.loc["J", "jumps"]))
        self.assertFalse(bool(got.loc["S", "jumps"]))
        self.assertLess(got.loc["S", "share"], 0.1)
        self.assertAlmostEqual(got.loc["S", "expected"], 3.0 / 198.0, places=12)
        self.assertEqual((int(got.loc["S", "n"]), int(got.loc["S", "n_sites"])), (199, 4))
        self.assertTrue(np.isnan(got.loc["F", "share"]))         # flat: no share (R-81)


class FixtureDriverTest(unittest.TestCase):
    def test_core_follows_the_driver_and_background_does_not(self):
        """qa's `placed`, every csv and care area at the truth's pixels: the core ROI's mean correlates with
        GLR_FSW_L0 at 0.70 or more pooled within sites, above the table's chance; the background ROI's mean, and
        every background statistic, stays under that chance; the null feature GLR_HGT_L0 is not above it with the
        core."""
        lines = []
        for a in tps.areas()[0]:
            res = pf.position_features(area_job(a))
            ct = pf.correlation_table(pf.CorrelationJob(res.table, csv_rows(a), a.feats))
            core = _r(ct.table, "IMG_internal_core_mean", DRIVER)
            bg = _r(ct.table, "IMG_internal_bg_mean", DRIVER)
            self.assertGreaterEqual(core, 0.70, (a.name, a.ca, ct.words))
            self.assertGreater(core, ct.chance_csv)
            t = ct.table
            bgs = t[t["image_feature"].str.startswith("IMG_internal_bg_")]
            self.assertLess(float(bgs["r"].abs().max()), ct.chance_csv, (a.name, a.ca))
            self.assertFalse(bool(bgs["above"].any()))
            self.assertLess(abs(_r(t, "IMG_internal_core_mean", NULL)), ct.chance_csv)
            self.assertEqual(int(ct.table["n"].max()), len(res.table))
            lines.append("%s %s: core_mean r %+.3f, bg_mean %+.3f (largest |r| of bg %.3f), table chance %.3f, cell "
                         "chance %.3f" % (a.name, a.ca, core, bg, float(bgs["r"].abs().max()), ct.chance_csv,
                                          float(t[(t.image_feature == "IMG_internal_core_mean")
                                                  & (t.feature == DRIVER)]["chance"].iloc[0])))
        print("\n[posfeat driver] " + "\n[posfeat driver] ".join(lines))
        print("[posfeat driver] " + ct.words[0])


class OffsetInjectionTest(unittest.TestCase):
    def test_reference_removes_an_injected_brightness_offset(self):
        """Per site a brightness offset of 0, +80 %, -50 %, +120 % of the image's 1-99 % range added: under
        'ref_sub' every feature equals the one without it (1e-9 of the range); under 'raw' the core mean jumps (its
        between-image share 0.5 or more, said in the words) and under 'ref_sub' it does not move."""
        lines = []
        for a in tps.areas()[0]:
            imgs = {}
            for s, frac in zip(a.sites, (0.0, 0.80, -0.50, 1.20)):
                img = s.image.astype(np.float64)
                rng_ = float(np.percentile(img, 99) - np.percentile(img, 1))
                imgs[s.site] = img + frac * rng_
            base_raw = pf.position_features(area_job(a, "raw"))
            base = pf.position_features(area_job(a, "ref_sub"))
            hit = pf.position_features(area_job(a, "ref_sub", imgs))
            raw = pf.position_features(area_job(a, "raw", imgs))
            span = float(np.percentile(a.sites[0].image, 99) - np.percentile(a.sites[0].image, 1))
            d = np.nanmax(np.abs(hit.table[hit.columns].to_numpy() - base.table[base.columns].to_numpy()))
            self.assertLess(d, 1e-9 * span, (a.name, a.ca))
            np.testing.assert_array_equal(np.isnan(hit.table[hit.columns].to_numpy()),
                                          np.isnan(base.table[base.columns].to_numpy()))
            j_raw = raw.jump.set_index("feature").loc["IMG_internal_core_mean"]
            j_sub = hit.jump.set_index("feature").loc["IMG_internal_core_mean"]
            j_0 = base_raw.jump.set_index("feature").loc["IMG_internal_core_mean"]
            self.assertGreaterEqual(j_raw["share"], 0.5, (a.name, a.ca))
            self.assertTrue(bool(j_raw["jumps"]))
            self.assertTrue(any("follow the image" in w for w in raw.words))
            self.assertLess(j_sub["share"], 0.5)
            lines.append("%s %s: core_mean between-image share raw %.2f (injected) / %.2f (qa's own gains), ref_sub "
                         "%.2f, expected by chance %.3f; max |ref_sub injected - ref_sub| %.1e of the range"
                         % (a.name, a.ca, j_raw["share"], j_0["share"], j_sub["share"], j_sub["expected"], d / span))
        print("\n[posfeat offset] " + "\n[posfeat offset] ".join(lines))

    def test_jump_on_qas_own_gains(self):
        """qa's files each have their own gain and offset: the core mean's between-image share under each norm
        (printed); 'ref_sub' takes out the offset, so over the care areas it is lower than 'raw' on the whole."""
        raw_s, sub_s, lines = [], [], []
        for a in tps.areas()[0]:
            got = {}
            for norm in ("raw", "ref_sub", "ref_scale", "ratio"):
                j = pf.position_features(area_job(a, norm)).jump.set_index("feature")["share"]
                got[norm] = j
            raw_s.append(got["raw"]["IMG_internal_core_mean"])
            sub_s.append(got["ref_sub"]["IMG_internal_core_mean"])
            lines.append("%s %s: core_mean raw %.2f, ref_sub %.2f, ref_scale %.2f; core_over_bg raw %.2f, ratio %.2f; "
                         "core_minus_bg %.2f" % (a.name, a.ca, got["raw"]["IMG_internal_core_mean"],
                                                 got["ref_sub"]["IMG_internal_core_mean"],
                                                 got["ref_scale"]["IMG_internal_core_mean"],
                                                 got["raw"]["IMG_internal_core_over_bg"],
                                                 got["ratio"]["IMG_internal_core_over_bg"],
                                                 got["raw"]["IMG_internal_core_minus_bg"]))
        self.assertLess(float(np.mean(sub_s)), float(np.mean(raw_s)))
        print("\n[posfeat jump] between-image share of variance (4 sites, expected by chance about 0.03)\n"
              "[posfeat jump] " + "\n[posfeat jump] ".join(lines))


class ApproximateTest(unittest.TestCase):
    def test_refined_points_and_not_found(self):
        """`placed_approx` through the product's chain: at the refined points (refined only) the core mean follows
        the driver at 0.70 or more; every position not found is NaN with 'not_found' counted for each of its
        cells; with refined_only False they are read at their level-2 point and said 'placed'."""
        root, truth = tr.fixture()
        lines = []
        for c in tr.chains():
            df = pd.read_csv(os.path.join(root, *c.e["path"].split("/")))
            ce = c.e["careareas"][c.ca]
            fs = [pf.FeatureSite(x.site, r.keys, r.level2_px, r.refined_px, r.found, {"internal": x.image})
                  for x, r in zip(c.sites, c.result.sites)]
            rs = roiset_of(ce, c.ca)
            job = pf.FeatureJob(fs, ["internal"], rs, c.pin.placement.matrix(), UNIT_NM[c.e["unit"]], True)
            got = pf.position_features(job)
            n_nf = int(sum(int((~np.asarray(r.found)).sum()) for r in c.result.sites))
            self.assertEqual(got.reasons["not_found"], n_nf * 2)                # 2 ROIs x 1 channel
            self.assertEqual(int(got.missing.loc["IMG_internal_core_mean", "not_found"]), n_nf)
            self.assertEqual(got.n_refined, len(got.table) - n_nf)
            rows = df.reset_index().rename(columns={"index": "SRCROW"})[["SRCROW", DRIVER, NULL]]
            ct = pf.correlation_table(pf.CorrelationJob(got.table, rows, [DRIVER, NULL]))
            core = _r(ct.table, "IMG_internal_core_mean", DRIVER)
            self.assertGreaterEqual(core, 0.70, (c.name, c.ca))
            loose = pf.position_features(pf.FeatureJob(fs, ["internal"], rs, c.pin.placement.matrix(),
                                                       UNIT_NM[c.e["unit"]], True, refined_only=False))
            placed = int((loose.centre == "placed").sum())
            self.assertEqual(loose.reasons["not_found"], 0)
            self.assertEqual(placed + int((loose.centre == "").sum()), n_nf)
            lines.append("%s %s: %d positions, %d not found (left out; %d read at level 2 when allowed), core_mean r "
                         "%+.3f, chance %.3f" % (c.name, c.ca, len(got.table), n_nf, placed, core, ct.chance_csv))
        print("\n[posfeat approx] " + "\n[posfeat approx] ".join(lines))


class CorrelationTest(unittest.TestCase):
    def _frames(self, seed=0, sites=4, n=30):
        rng = np.random.RandomState(seed)
        site = np.repeat(np.arange(1, sites + 1), n)
        x = rng.normal(0, 1, len(site))
        feats = pd.DataFrame({"SRCROW": np.arange(len(site)) + 10, "SITE": site,
                              "IMG_a": x + 0.5 * rng.normal(0, 1, len(site)) + site * 3.0,
                              "IMG_b": rng.normal(0, 1, len(site))})
        csv = pd.DataFrame({"SRCROW": np.arange(len(site)) + 10, "F": x, "G": rng.normal(0, 1, len(site)),
                            "H": np.where(site == 2, 1.0, rng.normal(0, 1, len(site)))})
        return feats, csv.sample(frac=1.0, random_state=1)        # the csv's own row order does not matter

    def test_pooled_r_two_routes_and_flat_sites(self):
        """r pooled within sites equals the sum of per-site standardised products over sqrt of both counts, by
        hand (max difference 1e-12); a site where H is flat adds nothing to its counts (R-228)."""
        feats, csv = self._frames()
        got = pf.correlation_table(pf.CorrelationJob(feats, csv, ["F", "G", "H"], shuffles=100))
        c = csv.set_index("SRCROW").loc[feats["SRCROW"]]
        diff = 0.0
        for img in ("IMG_a", "IMG_b"):
            for f in ("F", "G", "H"):
                sab, na, nb = 0.0, 0, 0
                for s in range(1, 5):
                    m = (feats["SITE"] == s).to_numpy()
                    a = feats.loc[m, img].to_numpy()
                    b = c[f].to_numpy()[m]
                    if b.std() < 1e-12:
                        continue
                    sab += float(((a - a.mean()) / a.std()) @ ((b - b.mean()) / b.std()))
                    na += len(a)
                    nb += len(b)
                diff = max(diff, abs(_r(got.table, img, f) - sab / np.sqrt(na * nb)))
        self.assertLess(diff, 1e-12)
        h = got.table[(got.table["image_feature"] == "IMG_a") & (got.table["feature"] == "H")].iloc[0]
        self.assertEqual((int(h["n"]), int(h["n_sites"])), (90, 3))
        self.assertGreater(_r(got.table, "IMG_a", "F"), 0.8)
        self.assertTrue(bool(got.table[(got.table.image_feature == "IMG_a") & (got.table.feature == "F")]
                             ["above"].iloc[0]))
        self.assertLess(got.chance_csv, 0.3)
        self.assertGreaterEqual(got.chance_csv, float(got.table["chance"].max()) - 1e-12)
        al = pf.correlation_table(pf.CorrelationJob(feats, csv, ["F"], pool="all", shuffles=50))
        self.assertLess(_r(al.table, "IMG_a", "F"), _r(got.table, "IMG_a", "F"))   # the site offsets of IMG_a
        self.assertEqual(al.pool, "all")
        # a search over one cell against many: the table's chance rises with its size (R-226)
        many = feats.copy()
        rng = np.random.RandomState(5)
        for k in range(30):
            many["IMG_n%d" % k] = rng.normal(0, 1, len(many))
        big = pf.correlation_table(pf.CorrelationJob(many, csv, ["F", "G"], shuffles=200))
        self.assertGreater(big.chance_csv, got.chance_csv)

    def test_tem_never_on_validated_rows(self):
        """TEM is correlated only on rows outside the validation mask; without the mask it is refused; the result
        says how many rows were used and left out."""
        feats, csv = self._frames(sites=4, n=30)
        rng = np.random.RandomState(3)
        tem = pd.Series(feats["IMG_b"].to_numpy() * 2.0 + rng.normal(0, 0.5, len(feats)),
                        index=feats["SRCROW"].to_numpy())
        tem.iloc[::4] = np.nan                                     # not aligned
        val = np.zeros(len(feats), dtype=bool)
        val[1::4] = True                                           # validated: left out
        with self.assertRaises(MlError):
            pf.correlation_table(pf.CorrelationJob(feats, csv, ["F"], tem=tem))
        got = pf.correlation_table(pf.CorrelationJob(feats, csv, ["F"], tem=tem, tem_validated=val, shuffles=100))
        self.assertEqual((got.tem_rows, got.tem_left_out), (60, 30))
        self.assertIn("60 aligned rows; 30 aligned rows a model is validated on are left out", got.rule)
        self.assertIn(got.rule, got.words[1])
        t = got.table[got.table["against"] == "TEM"]
        self.assertEqual(int(t[t["image_feature"] == "IMG_b"]["n"].iloc[0]), 60)
        self.assertGreater(_r(got.table, "IMG_b", "TEM"), 0.8)
        self.assertTrue(np.isfinite(got.chance_tem))
        # the validated rows' TEM never reaches r: changing them changes nothing
        tem2 = tem.copy()
        tem2.iloc[1::4] = 1e6
        got2 = pf.correlation_table(pf.CorrelationJob(feats, csv, ["F"], tem=tem2, tem_validated=val, shuffles=100))
        self.assertEqual(_r(got2.table, "IMG_b", "TEM"), _r(got.table, "IMG_b", "TEM"))
        with self.assertRaises(MlError):
            pf.correlation_table(pf.CorrelationJob(feats, csv, ["F"], tem=tem, tem_validated=val[:5]))
        dup = pd.concat([csv, csv.iloc[:1]])
        with self.assertRaises(MlError):
            pf.correlation_table(pf.CorrelationJob(feats, dup, ["F"]))
        with self.assertRaises(MlError):
            pf.correlation_table(pf.CorrelationJob(feats, csv, ["Z"]))


class JobTest(unittest.TestCase):
    def test_progress_cancel_and_a_spawned_worker(self):
        """Progress after each image (site x channel), ending at 1; cancel asked before each image stops with
        Cancelled; the same table through a spawned process."""
        os.environ["OPENBLAS_NUM_THREADS"] = "1"
        sites = _synthetic(3)
        fs = [pf.FeatureSite(s, k, p, p, None, {"internal": i, "topo1": i * 2}) for s, i, p, k in sites]
        job = pf.FeatureJob(fs, ["internal", "topo1"], _SET, _EYE, 1e3, True, "ref_sub")
        seen = []
        got = pf.position_features(job, progress=lambda f, t: seen.append((f, t)))
        self.assertEqual(len(seen), 6)
        self.assertEqual(seen[-1], (1.0, "site 3, topo1"))
        asked = []

        def cancel():
            asked.append(1)
            return len(asked) > 2

        with self.assertRaises(Cancelled):
            pf.position_features(job, cancel=cancel)
        self.assertEqual(len(asked), 3)
        with self.assertRaises(Cancelled):
            pf.correlation_table(pf.CorrelationJob(got.table, pd.DataFrame({"SRCROW": got.table["SRCROW"],
                                                                            "F": 1.0}), ["F"]), cancel=lambda: True)
        with ProcessPoolExecutor(max_workers=1, mp_context=multiprocessing.get_context("spawn")) as ex:
            there = ex.submit(pf.position_features, job).result(timeout=300)
        pd.testing.assert_frame_equal(there.table, got.table)
        self.assertEqual(there.signature, got.signature)


def _scale_sites(n_sites, size, pitch, cols, rows, channels, seed, shared=True):
    """`n_sites` sites of cols x rows positions at `pitch` px on `size` px images, one image per channel (shared
    among the sites when `shared`: the cost is per image read, not per image made)."""
    rng = np.random.RandomState(seed)
    cc, rr = np.meshgrid(np.arange(cols), np.arange(rows))
    pts = np.column_stack([pitch[0] * (cc.ravel() + 1.0) + 0.3, pitch[1] * (rr.ravel() + 1.0) - 0.4])
    imgs = {ch: rng.normal(100, 10, (size, size)).astype(np.float32) for ch in channels}
    out = []
    for s in range(n_sites):
        if not shared:
            imgs = {ch: rng.normal(100, 10, (size, size)).astype(np.float32) for ch in channels}
        out.append(pf.FeatureSite(s + 1, np.arange(len(pts)) + s * len(pts), pts, pts, None, dict(imgs)))
    return out


_CHANNELS = ["internal", "topo1", "topo2", "topo3", "topo4"]


def _scale_set(pitch_nm):
    px, py = pitch_nm
    return pf.RoiSet("LE500", (px, py), (
        pf.RoiBox("core", -0.15 * px, -0.15 * py, 0.15 * px, 0.15 * py),     # 19 x 27 px at 64 x 90
        pf.RoiBox("bg", 0.3 * px, 0.3 * py, 0.45 * px, 0.45 * py),           # 10 x 14
        pf.RoiBox("left", -0.45 * px, -0.1 * py, -0.3 * px, 0.1 * py),       # 10 x 18
        pf.RoiBox("top", -0.1 * px, 0.3 * py, 0.1 * px, 0.45 * py)), "bg",   # 13 x 14
        (("core", "bg"), ("left", "top")))


class TimingTest(unittest.TestCase):
    def test_8_sites_of_600_five_channels_four_rois(self):
        """The full-scale case: 8 sites x 600 positions (30 x 20 at 64 x 90 px) on 2048 px images, 5 channels, 4
        ROIs of 10 x 14 to 19 x 27 px, 2 pairs, 'ref_sub' (no ratio over the reference): 115 features (40
        images). The features in under 2 s (measured 0.69 s), the correlation table of the 115 against 40 csv
        features (200 shuffles) in under 1 s (0.36 s); each step printed."""
        os.environ["OPENBLAS_NUM_THREADS"] = "1"
        os.environ["OMP_NUM_THREADS"] = "1"
        os.environ["MKL_NUM_THREADS"] = "1"
        fs = _scale_sites(8, 2048, (64.0, 90.0), 30, 20, _CHANNELS, 4, shared=False)
        rs = _scale_set((64.0, 90.0))
        job = pf.FeatureJob(fs, _CHANNELS, rs, _EYE, 1e3, True, "ref_sub")
        rng = np.random.RandomState(6)
        base = [quiet_baseline()]
        t0 = time.perf_counter()
        got = pf.position_features(job)
        t_feat = time.perf_counter() - t0
        csv = pd.DataFrame(rng.normal(0, 1, (len(got.table), 40)), columns=["GLR_%d" % i for i in range(40)])
        csv.insert(0, "SRCROW", got.table["SRCROW"].to_numpy())
        t0 = time.perf_counter()
        ct = pf.correlation_table(pf.CorrelationJob(got.table, csv, list(csv.columns[1:])))
        t_corr = time.perf_counter() - t0
        base.append(quiet_baseline())
        self.assertEqual(len(got.columns), 115)
        self.assertEqual(len(ct.table), 115 * 40)
        self.assertEqual(got.reasons["off_image"], 0)
        s = got.seconds
        print("\n[posfeat timing] 8 sites x 600 positions, 2048 px, 5 channels x 4 ROIs (+2 pairs) = 115 features, "
              "40 images: %.2f s (budget 2 s): centres %.3f, read %.2f (%.1f ms an image), norm %.3f, jump %.3f; "
              "correlations 115 x 40 x 200 shuffles %.2f s (budget 1 s), chance %.3f"
              % (t_feat, s["centres"], s["read"], 1e3 * s["read"] / 40, s["norm"], s["jump"], t_corr, ct.chance_csv))
        print("[posfeat timing] " + "; ".join(r.words for r in got.rois_px))
        check_budgets(self, [(t_feat, 2.0, "the features of 8 sites x 600 x 5 channels x 4 ROIs"),
                             (t_corr, 1.0, "the correlation table of 115 x 40 features")], base)

    @unittest.skipUnless(os.environ.get("SEMLAB_SLOW"), "30,000 positions only with SEMLAB_SLOW=1")
    def test_30000_positions(self):
        """R-4: 50 sites x 600 positions (1024 px, 32 x 45 px pitch), 5 channels, 4 ROIs: the features and the
        correlation table against 40 csv features, with the driver planted in one csv feature (times printed;
        budgets 20 s and 10 s)."""
        os.environ["OPENBLAS_NUM_THREADS"] = "1"
        fs = _scale_sites(50, 1024, (32.0, 45.0), 30, 20, _CHANNELS, 7, shared=True)
        rs = _scale_set((32.0, 45.0))
        base = [quiet_baseline()]
        t0 = time.perf_counter()
        got = pf.position_features(pf.FeatureJob(fs, _CHANNELS, rs, _EYE, 1e3, True, "ref_sub"))
        t_feat = time.perf_counter() - t0
        rng = np.random.RandomState(8)
        csv = pd.DataFrame(rng.normal(0, 1, (len(got.table), 40)), columns=["GLR_%d" % i for i in range(40)])
        csv["GLR_0"] = got.table["IMG_internal_core_mean"].to_numpy() + rng.normal(0, 0.5, len(csv))
        csv.insert(0, "SRCROW", got.table["SRCROW"].to_numpy())
        t0 = time.perf_counter()
        ct = pf.correlation_table(pf.CorrelationJob(got.table, csv, list(csv.columns[1:])))
        t_corr = time.perf_counter() - t0
        base.append(quiet_baseline())
        self.assertEqual(len(got.table), 30000)
        self.assertTrue(bool(ct.table[(ct.table.image_feature == "IMG_internal_core_mean")
                                      & (ct.table.feature == "GLR_0")]["above"].iloc[0]))
        print("\n[posfeat scale] 30,000 positions (50 sites x 600, 1024 px), 5 channels x 4 ROIs: features %.2f s "
              "(read %.2f), correlations 115 x 40 %.2f s, chance %.3f" % (t_feat, got.seconds["read"], t_corr,
                                                                        ct.chance_csv))
        check_budgets(self, [(t_feat, 20.0, "the features of 30,000 positions"),
                             (t_corr, 10.0, "the correlation table of 30,000 positions")], base)


if __name__ == "__main__":
    unittest.main()
