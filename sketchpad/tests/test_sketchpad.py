"""The sketchpad's files: what is drawn is kept, pictured, imaged as a SEM would, and reported.

    python -B -m unittest sketchpad.tests.test_sketchpad
"""
import contextlib
import io
import json
import os
import shutil
import tempfile
import time
import unittest

import numpy as np
from PIL import Image

from sketchpad import render, simulate, store, watch

BOX = {"kind": "rect", "pts": [200, 200, 400, 300], "gray": 4, "fill": True, "text": ""}
PITCH = {"kind": "dim", "pts": [200, 350, 400, 350], "text": "28 nm"}
ROI = {"kind": "roi", "pts": [180, 180, 300, 320], "text": "sidewall"}
BEST = {"kind": "point", "pts": [300, 250], "text": "best point"}
CURVE = {"kind": "pen", "pts": [0, 700, 100, 700, 150, 200, 250, 200, 300, 700, 1200, 700], "gray": 0}


class Base(unittest.TestCase):
    def setUp(self):
        self.base = tempfile.mkdtemp(prefix="sketchpad-")
        self.addCleanup(shutil.rmtree, self.base, True)


class StoreAndRenderTest(Base):
    def test_a_case_comes_back_as_it_was_saved(self):
        case = store.new_case("pads")
        case["sheets"]["XY"] += [BOX, PITCH]
        case["nm_per_grid"] = "10"
        store.save_case(self.base, case)
        back = store.load_case(self.base, case["id"])
        self.assertEqual(back["sheets"]["XY"], [BOX, PITCH])
        self.assertEqual(store.drawn(back), ["XY"])
        self.assertEqual([c["id"] for c in store.list_cases(self.base)], [case["id"]])

    def test_a_sheet_is_a_picture_of_its_shapes(self):
        case = store.new_case("pads")
        case["sheets"]["XY"] += [BOX, PITCH, ROI, BEST]
        img = render.sheet_image(case, "XY")
        self.assertEqual(img.size, (store.SHEET_W, store.SHEET_H + render.CAPTION_H))
        self.assertEqual(img.getpixel((380, 220)), (255, 255, 255), "the filled box in its gray")
        self.assertEqual(img.getpixel((710, 530)), (64, 64, 64), "the sheet's background beside it")
        r, g, b = img.getpixel((300, 250))
        self.assertTrue(r > 180 and g < 90, "the best point is drawn in the marking colour")
        words = render.describe(case, "XY")
        self.assertEqual(len(words), 3)
        self.assertIn("28 nm", words[0])
        self.assertIn("sidewall", words[1])
        self.assertIn("1 square = ", render.caption(dict(case, nm_per_grid="10"), "XY"))
        self.assertIn("scale not given", render.caption(case, "XY"))

    def test_status_follows_what_was_asked_and_answered(self):
        case = store.new_case("pads")
        self.assertEqual(store.status_of(self.base, case), "draft")
        case.update(status="sent", asked_at=time.time() - 5)
        store.save_case(self.base, case)
        self.assertEqual(store.status_of(self.base, case), "sent")
        with open(store.reply_path(self.base, case["id"]), "w", encoding="utf-8") as f:
            f.write("pads of 28 nm pitch")
        self.assertEqual(store.reply_of(self.base, case), ("pads of 28 nm pitch", True))
        self.assertEqual(store.status_of(self.base, case), "answered")
        case.update(status="not right", asked_at=time.time() + 5)
        self.assertEqual(store.status_of(self.base, case), "not right")
        self.assertEqual(store.reply_of(self.base, case), ("pads of 28 nm pitch", False),
                         "the old answer stays readable and is marked as of before")

    def test_the_watch_reports_what_was_sent_and_ends(self):
        self.assertFalse(store.watching(self.base))
        case = store.new_case("pads")
        case["sheets"]["PX"].append(CURVE)
        case["sheets"]["XY"] += [BOX, PITCH]
        case["note"] = "bright pads on a dark ground"
        store.save_case(self.base, case)
        path = store.post(self.base, case, "sent", files=["XY.png"])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(watch.main(["--for", "0", "--base", self.base]), 0)
        text = out.getvalue()
        self.assertIn("SKETCHPAD sent: case %s" % case["id"], text)
        self.assertIn("planes XY, PX", text)
        self.assertIn("bright pads on a dark ground", text)
        self.assertIn("28 nm", text)
        self.assertTrue(store.watching(self.base), "the watch leaves its heartbeat")
        with contextlib.redirect_stdout(io.StringIO()):
            watch.main(["--base", self.base, "--seen", path])
        self.assertEqual(store.pending(self.base), [])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            watch.main(["--for", "0", "--base", self.base])
        self.assertIn("nothing sent", out.getvalue())


class SimulateTest(Base):
    def _case(self, **sem):
        case = store.new_case("pads")
        case["nm_per_grid"] = "50"                      # one sheet unit is 1 nm
        case["sheets"]["XY"] += [dict(BOX), dict(PITCH), dict(ROI), dict(BEST)]
        case["sem"] = dict({"blur_nm": 0, "edge": 0, "noise": 0}, **sem)
        return case

    def test_only_the_structure_is_imaged_and_with_no_effect_it_is_the_drawing(self):
        img = simulate.simulate(self._case())
        self.assertEqual(img.shape, (store.SHEET_H, store.SHEET_W))
        self.assertEqual(sorted(set(img.ravel().tolist())), [64, 255], "the ground and the box: no mark, no grid")
        self.assertEqual((int(img[250, 300]), int(img[100, 100])), (255, 64))

    def test_blur_softens_a_boundary_by_the_scale(self):
        sharp = simulate.simulate(self._case())
        soft = simulate.simulate(self._case(blur_nm=10))
        self.assertEqual(int(sharp[250, 196]), 64)
        self.assertTrue(64 < int(soft[250, 196]) < 255, "four nm outside the box is part bright")
        half = dict(self._case(blur_nm=10), nm_per_grid="100")           # the same nm is fewer pixels
        self.assertLess(int(simulate.simulate(half)[250, 190]), int(soft[250, 190]))
        self.assertEqual(simulate.nm_per_unit(self._case()), (1.0, True))
        self.assertEqual(simulate.nm_per_unit(dict(self._case(), nm_per_grid="")), (0.2, False))

    def test_edge_glow_brightens_the_rim_and_not_the_flat_parts(self):
        dark = dict(BOX, gray=2)
        case = self._case(blur_nm=3, edge=0.5)
        case["sheets"]["XY"][0] = dark
        plain = dict(case, sem=dict(case["sem"], edge=0))
        with_rim, without = simulate.simulate(case), simulate.simulate(plain)
        self.assertGreater(int(with_rim[250, 200]) - int(without[250, 200]), 60, "the rim of the box")
        self.assertEqual(int(with_rim[250, 300]), int(without[250, 300]), "the middle of the box")
        self.assertEqual(int(with_rim[100, 100]), int(without[100, 100]), "the ground")

    def test_noise_has_the_asked_spread_and_the_same_seed_gives_the_same_picture(self):
        case = self._case(noise=0.05)
        img = simulate.simulate(case)
        self.assertTrue(np.array_equal(img, simulate.simulate(case)))
        self.assertFalse(np.array_equal(img, simulate.simulate(case, seed=1)))
        self.assertAlmostEqual(float(img[400:800, 0:1200].std()), 0.05 * 255, delta=1.0)

    def test_settings_keep_inside_their_limits_and_read_what_was_typed(self):
        got = simulate.settings({"sem": {"blur_nm": "3.5", "edge": "abc", "noise": 9}})
        self.assertEqual(got, {"blur_nm": 3.5, "edge": simulate.DEFAULTS["edge"], "noise": 1.0})
        self.assertEqual(simulate.settings({}), simulate.DEFAULTS)

    def test_the_projections_are_taken_over_the_region_named_profile_or_the_whole_sheet(self):
        case = self._case()
        self.assertEqual(simulate.band(case)[4], "the whole sheet", "a feature's region is not the band")
        case["sheets"]["XY"][2] = dict(ROI, text="Profile band")
        self.assertEqual(simulate.band(case)[:4], (180, 180, 300, 320))
        along_x, along_y = simulate.projections(case, simulate.simulate(case))
        self.assertTrue(np.isnan(along_x[100]) and np.isnan(along_y[400]))
        self.assertAlmostEqual(along_y[250], (20 * 64 + 100 * 255) / 120.0, places=6)
        self.assertAlmostEqual(along_x[250], (39 * 64 + 101 * 255) / 140.0, places=6,
                               msg="rows 200 to 300 of the box, both ends drawn")
        case["sheets"]["XY"].remove(case["sheets"]["XY"][2])
        self.assertEqual(simulate.band(case), (0, 0, store.SHEET_W, store.SHEET_H, "the whole sheet"))
        picture = simulate.picture(case)
        self.assertEqual(picture.size, (store.SHEET_W + simulate.STRIP,
                                        store.SHEET_H + simulate.STRIP + simulate.CAPTION_H))
        self.assertIn("1 nm per pixel", simulate.words(case))


if __name__ == "__main__":
    unittest.main()
