"""Random simulated data, tested on a seed the author did not look at. The author's seed (1) always
passes: the code was shaped by it. Rerun on others:

    APP_SEED=48151623 python -m unittest tests.data.test_seeded
    python -m tools.synth.seeds 5            # five seeds nobody looked at, to copy

This is the pattern for every test that builds its data from tools/synth: take the seed from
`seeds.env_seed`, assert against the truth (never against the application's own output), and put
`seeds.said(SEED)` in the failure message so a red run names how to reproduce it. No window.
"""
import os
import shutil
import tempfile
import unittest

from tools.synth import generate, seeds, verify

SEED = seeds.env_seed(default=1)


class SeededDatasetTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="seeded-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.folder = os.path.join(self.tmp, "data")
        self.truth = generate.make_dataset(self.folder, preset="small", seed=SEED)

    def test_the_folder_is_what_its_truth_says(self):
        self.assertEqual(verify.verify(self.folder), [], seeds.said(SEED))

    def test_the_group_rows_add_up_to_the_truth_total(self):
        rows = sum(info["n_rows"] for info in self.truth["groups"].values())
        self.assertEqual(rows, self.truth["totals"]["rows"], seeds.said(SEED))


class SeedsTest(unittest.TestCase):
    def test_the_variable_is_read_and_a_bad_value_is_named(self):
        old = os.environ.get(seeds.ENV)
        self.addCleanup(lambda: os.environ.__setitem__(seeds.ENV, old) if old is not None
                        else os.environ.pop(seeds.ENV, None))
        os.environ.pop(seeds.ENV, None)
        self.assertEqual(seeds.env_seed(7), 7)
        os.environ[seeds.ENV] = "99"
        self.assertEqual(seeds.env_seed(7), 99)
        os.environ[seeds.ENV] = "x"
        with self.assertRaises(ValueError) as cm:
            seeds.env_seed(7)
        self.assertIn(seeds.ENV, str(cm.exception))

    def test_unseen_seeds_are_not_the_authors(self):
        got = seeds.unseen(50)
        self.assertEqual(len(set(got)), 50)
        self.assertFalse(set(got) & set(seeds.AUTHOR_SEEDS))


if __name__ == "__main__":
    unittest.main()
