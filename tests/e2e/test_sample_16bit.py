"""W12-qa-sample-16bit (inbox E-629): `sample_data/fsw_recipe_16bit` is a kept sample that regenerating reproduces byte for byte.

`tools/make_sample_16bit.py` writes it (preset `fsw_recipe_16bit`, seed 7: what `tests.data.synth.fixture_tree` uses). This test
writes the preset again into a temp folder (about 37 s) and compares every file's sha1 with the kept folder: the same 169 files,
the same bytes (the tiff writer stamps no time: a pixel-array comparison is not needed, the files themselves are equal). It
also holds the kept sample to its description: the same csv and TEM bytes as `sample_data/fsw_recipe` (8-bit), every image a
16-bit tiff (1381 x 831 px, W05 1441 x 881), the truth saying 16 bits. sample_data is not in git: absent, the test is skipped with the
command to write it (a failure under SEMLAB_E2E_STRICT).
"""
import hashlib
import json
import os
import unittest

from tests.e2e import _support as S

KEPT = os.path.join(S.ROOT, "sample_data", "fsw_recipe_16bit") if hasattr(S, "ROOT") else os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "sample_data", "fsw_recipe_16bit")
EIGHT = os.path.join(os.path.dirname(KEPT), "fsw_recipe")


def sha1s(root):
    out = {}
    for dp, _, fs in os.walk(root):
        for f in fs:
            p = os.path.join(dp, f)
            with open(p, "rb") as fh:
                out[os.path.relpath(p, root).replace("\\", "/")] = hashlib.sha1(fh.read()).hexdigest()
    return out


class KeptSample16BitTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not os.path.isdir(KEPT):
            S._skip("sample_data/fsw_recipe_16bit is not there: .venv\\Scripts\\python.exe tools\\make_sample_16bit.py")

    def test_regenerating_gives_the_kept_files_byte_for_byte(self):
        from tools.make_sample_16bit import PRESET, SEED
        from tools.synth import make_fixtures
        out = os.path.join(S.tmpdir("semlab-keep16-"), PRESET)
        make_fixtures(out, preset=PRESET, seed=SEED)
        new, kept = sha1s(out), sha1s(KEPT)
        self.assertEqual(sorted(new), sorted(kept), "the same files")
        self.assertEqual(len(kept), 169)
        self.assertEqual([k for k in kept if kept[k] != new[k]], [], "files whose bytes differ")

    def test_the_kept_sample_is_the_16_bit_twin_of_the_8_bit_one(self):
        from PIL import Image
        with open(os.path.join(KEPT, "truth.json"), encoding="utf-8") as fh:
            truth = json.load(fh)
        self.assertEqual(truth["preset"], "fsw_recipe_16bit")
        self.assertEqual(truth["seed"], 7)
        if os.path.isdir(EIGHT):
            a, b = sha1s(EIGHT), sha1s(os.path.join(KEPT, "fsw_recipe"))
            same = [k for k in a if (k.startswith("csv/") or k.startswith("tem/")) and k in b]
            self.assertEqual(len(same), 9, "8 csv and the TEM file")
            self.assertEqual([k for k in same if a[k] != b[k]], [], "csv and TEM of the 8-bit sample")
            self.assertEqual(sorted(k for k in a if k.startswith("images/")), sorted(k for k in b if k.startswith("images/")))
        imgs = sorted(k for k in sha1s(os.path.join(KEPT, "fsw_recipe")) if k.startswith("images/"))
        self.assertEqual(len(imgs), 159)
        for k in imgs[::20] + imgs[-1:]:
            # 1381 x 831 but LOT11_W05 (case d: another image size, 1441 x 881)
            want = (1441, 881) if "/W05/" in k else (1381, 831)
            with Image.open(os.path.join(KEPT, "fsw_recipe", k)) as im:
                self.assertEqual((im.mode, im.size), ("I;16", want), k)


if __name__ == "__main__":
    unittest.main()
