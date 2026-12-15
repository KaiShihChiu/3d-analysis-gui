"""Acceptance B11a, B11 and the image half of F4 (docs/spec/acceptance.md; decisions D-15, D-37), at the
level of `semlab.data` and `semlab.ml`, on the `small` fixture's `renamed/images/` (tools/synth/renamed.py:
one standard image folder copied byte for byte as S<site>_TOPO<k>.tif and S<site>_INT.tif). The dialogs
(Image names..., Add from an example) are not driven here: this is the contract under them.

The D-37 line is proposed by qa for main (inbox E-203): renamed images `S012_TOPO2.tif` with the pattern
`S{site}_{channel}` beside built-in `Topography2_Site_12` files give one channel `topo2` (SE) holding both
folders' sites; the preview counts it as one channel; image feature columns are `IMG_topo2_*` for both
folders; `S001_INT.tif` stays channel `INT` unless the pattern names it `internal`.
"""
import os
import unittest

from tests.e2e import _support as S

DATA = "semlab.data"


def scanned(data, root, name, patterns):
    """A workspace with the fixture scanned, the SEM summaries made (the wafer guess of an image folder
    uses the wafers they know, as in B8), the project's image patterns saved and the folder scanned again."""
    ws = data.Workspace(os.path.join(S.tmpdir(), name))
    sid = ws.add_source(root)
    ws.scan_source(sid)
    for dsid in ws.sem_datasets()["id"]:
        try:
            ws.summarise_sem(int(dsid))
        except data.DataError:
            pass
    ws.save_image_patterns(patterns)
    ws.scan_source(sid)
    return ws


def renamed_images(truth):
    r = (truth.get("renamed") or {}).get("images")
    if not r:
        raise unittest.SkipTest("the fixture has no renamed/images (regenerate it with tools.synth)")
    return r


class ImageNamesTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.root, cls.truth = S.fixture("small")

    def test_B11a_the_built_in_rules_read_the_owners_forms(self):
        data = S.need(DATA, "parse_image_name")
        cases = {"Internal_Site_12_.tiff": ("internal", 12), "LOT01_W03_Internal_Site_012_x2.tif": ("internal", 12),
                 "site-12 internal.tiff": ("internal", 12), "Topography3_Site_12.tiff": ("topo3", 12),
                 "W03-Site12-Topography3-001.tif": ("topo3", 12), "topography7_site_5.tif": ("topo7", 5)}
        for name, (ch, site) in cases.items():
            with self.subTest(name=name):
                got = data.parse_image_name(name)
                self.assertIsNotNone(got)
                self.assertEqual((got.channel, int(got.site)), (ch, site))
                self.assertEqual(got.detector, "BSE" if ch == "internal" else "SE")
        for name in ("Site_12.tiff", "Internal_12.tiff"):
            with self.subTest(name=name):
                self.assertIsNone(data.parse_image_name(name))

    def test_B11_renamed_images_unmatched_then_read_by_the_example_and_the_truth(self):
        data = S.need(DATA, "parse_image_name", "suggest_image_pattern", "check_image_pattern", "ImagePattern",
                      "Workspace")
        r = renamed_images(self.truth)
        files = r["files"]
        names = [os.path.basename(f["path"]) for f in files]
        with self.subTest(what="unmatched under the built-in patterns"):
            self.assertEqual([n for n in names if data.parse_image_name(n) is not None], [])
        ex = r["example"]
        sug = data.suggest_image_pattern(ex["name"], site_text=ex["site"], channel_text=ex["channel"])
        topo = [f for f in files if f["channel_text"].startswith("TOPO")]
        with self.subTest(what="Add from an example", template=sug.template):
            miss = [os.path.basename(f["path"]) for f in topo if data.parse_image_name(os.path.basename(f["path"]),
                                                                                      [sug]) is None]
            self.assertEqual(miss, [])
        with self.subTest(what="a template without {site} is refused"):
            why = data.check_image_pattern(data.ImagePattern(r["refused_template"]))
            self.assertTrue(why and "site" in why.lower(), why)
        ws = scanned(data, self.root, "ws_b11", [data.ImagePattern(p["template"]) for p in r["patterns"]])
        try:
            im = ws.images()
            got = {S.rel(p, self.root): (c, int(s), lot, w) for p, c, s, lot, w in
                   zip(im["path"], im["channel"], im["site"], im["LOTID"], im["WAFERID"])}
            wrong = {f["path"]: (got.get(f["path"]), (f["channel"], f["SITE"], f["LOTID"], f["WAFERID"]))
                     for f in files if got.get(f["path"]) != (f["channel"], f["SITE"], f["LOTID"], f["WAFERID"])}
            with self.subTest(what="every renamed file at the truth's site and channel, lot and wafer by folder"):
                self.assertEqual(wrong, {})
        finally:
            ws.close()
        print("\n  %d renamed images unmatched by default; example %s -> %s matches all %d TOPO files" % (
            len(files), ex["name"], sug.template, len(topo)), end="")

    def test_F4_D37_a_project_channel_is_the_built_in_whatever_its_case(self):
        """E-203 (D-37): TOPOk of `S{site}_{channel}` is the built-in topok (SE) for both folders, the preview
        counts one channel per k, IMG_topo2_* columns come from both folders, INT stays INT."""
        data = S.need(DATA, "Workspace", "ImagePattern", "preview_image_patterns")
        ml = S.need("semlab.ml", "extract_image_features", "ImageFeatureConfig", "site_feature_table")
        r = renamed_images(self.truth)
        pats = [data.ImagePattern(p["template"]) for p in r["patterns"]]
        ws = scanned(data, self.root, "ws_d37", pats)
        try:
            im = ws.images(lot=r["LOTID"], wafer=r["WAFERID"])
        finally:
            ws.close()
        im = im.assign(rel=[S.rel(p, self.root) for p in im["path"]])
        ren = im[im["rel"].str.startswith(r["folder"] + "/")]
        std = im[im["rel"].str.startswith(r["standard_folder"] + "/")]
        self.assertEqual(len(ren), r["n_images"])
        self.assertEqual(len(std), r["n_images"])
        with self.subTest(what="one channel topo2 (SE) holding both folders' sites"):
            a = ren[ren["channel"].str.lower() == "topo2"]
            b = std[std["channel"] == "topo2"]
            self.assertEqual(set(a["channel"]), {"topo2"})
            self.assertEqual(set(a["detector"]), {"SE"})
            self.assertEqual(sorted(a["site"].astype(int)), sorted(b["site"].astype(int)))
        with self.subTest(what="INT stays INT"):
            self.assertEqual(set(ren.loc[ren["name"].str.contains("_INT"), "channel"]), {"INT"})
        with self.subTest(what="the preview counts one channel per name"):
            paths = list(ren["path"]) + list(std["path"])
            pv = data.preview_image_patterns(paths, pats + list(data.DEFAULT_IMAGE_PATTERNS))
            chans = sorted(set(pv.loc[pv["pattern"] >= 0, "channel"]))
            self.assertEqual(chans, sorted({"INT", "internal", "topo1", "topo2", "topo3", "topo4"}), chans)
        cols = {}
        for name, part in (("renamed", ren), ("standard", std)):
            res = ml.extract_image_features(list(part["path"]), ml.ImageFeatureConfig())
            feats = getattr(res, "features", res)
            idx = part.rename(columns={"site": "SITE"})[["path", "LOTID", "WAFERID", "SITE", "channel"]]
            cols[name] = sorted(c for c in ml.site_feature_table(feats, idx).columns if c.startswith("IMG_topo2_"))
        with self.subTest(what="IMG_topo2_* from both folders"):
            self.assertTrue(cols["renamed"])
            self.assertEqual(cols["renamed"], cols["standard"])
        print("\n  renamed %d + standard %d images of %s/%s; topo2 sites %d; IMG_topo2_ columns %d in both" % (
            len(ren), len(std), r["LOTID"], r["WAFERID"], len(ren[ren["channel"] == "topo2"]), len(cols["renamed"])),
            end="")


if __name__ == "__main__":
    unittest.main()
