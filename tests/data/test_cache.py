import os
import shutil
import tempfile
import time
import unittest

import numpy as np
import pandas as pd

from semlab.data import load_sem_cached, load_sem_csv
from semlab.data.cache import table_cache_path
from tests._timing import check_budget, quiet_baseline
from tests.data import synth


class CacheTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="semlab_cache_")
        self.cache = os.path.join(self.dir, "cache", "tables")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_hit_miss_and_invalidation(self):
        sem, _ = synth.make_data()
        p = synth.write_csv(sem, os.path.join(self.dir, "sem.csv"))
        t1 = load_sem_cached(p, self.cache)
        target = table_cache_path(self.cache, p)
        self.assertTrue(os.path.isfile(target))
        t2 = load_sem_cached(p, self.cache)
        pd.testing.assert_frame_equal(t1.df, t2.df)
        self.assertEqual(t1.features, t2.features)
        self.assertEqual([f for f in os.listdir(self.cache) if f.endswith(".tmp")], [])
        # a changed file is a new key
        sem2 = sem.iloc[:-5]
        time.sleep(0.01)
        synth.write_csv(sem2, p)
        os.utime(p, None)
        t3 = load_sem_cached(p, self.cache)
        self.assertEqual(len(t3.df), len(sem2))
        # a damaged cache file is re-parsed
        with open(table_cache_path(self.cache, p), "wb") as fh:
            fh.write(b"garbage")
        t4 = load_sem_cached(p, self.cache)
        self.assertEqual(len(t4.df), len(sem2))


class SpeedTest(unittest.TestCase):
    """200,000 rows by 40 columns: under 5 s from the csv, under 1 s from the cache (printed; asserted
    only with SEMLAB_ASSERT_SPEED=1 so a slow machine does not fail the suite)."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="semlab_speed_")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_200k_rows(self):
        rng = np.random.RandomState(0)
        n_block, n_feat = 2000, 30
        block = pd.DataFrame({
            "LOTID": "LOT01", "WAFERID": "W01", "SITE": rng.randint(1, 200, n_block),
            "XINDEX": rng.randint(-4, 5, n_block), "YINDEX": rng.randint(-4, 5, n_block),
            "RELATIVEID": rng.randint(1, 20, n_block), "CAREAREA": "LE500",
            "WAFERXREL": rng.uniform(-45, 45, n_block).round(4), "WAFERYREL": rng.uniform(-45, 45, n_block).round(4),
            "WAFERRADIUS": rng.uniform(0, 45, n_block).round(4)})
        for k in range(n_feat):
            v = rng.normal(40, 3, n_block).round(4)
            v[rng.rand(n_block) < 0.6] = -999
            block["F%02d" % k] = v
        self.assertEqual(block.shape[1], 40)
        p = os.path.join(self.dir, "big.csv")
        body = block.to_csv(index=False, header=False)
        with open(p, "w", newline="") as fh:
            fh.write(",".join(block.columns) + "\n")
            for _ in range(100):
                fh.write(body)
        cache = os.path.join(self.dir, "tables")
        asserted = os.environ.get("SEMLAB_ASSERT_SPEED") == "1"
        base = [quiet_baseline()] if asserted else []    # the load readings only when the limits are asserted
        t0 = time.perf_counter()
        t = load_sem_cached(p, cache)
        t_csv = time.perf_counter() - t0
        t0 = time.perf_counter()
        t2 = load_sem_cached(p, cache)
        t_cache = time.perf_counter() - t0
        if asserted:
            base.append(quiet_baseline())
        print("\n[speed] 200,000 rows x 40 columns: csv %.2f s, cache %.2f s" % (t_csv, t_cache))
        self.assertEqual(len(t.df), 200000)
        self.assertEqual(len(t2.df), 200000)
        self.assertEqual(len(t.features), n_feat)
        self.assertGreater(t.df["F00"].isna().mean(), 0.5)
        if asserted:
            check_budget(self, t_csv, 5.0, "[speed] csv of 200,000 rows x 40 columns", base)
            check_budget(self, t_cache, 1.0, "[speed] the same from the table cache", base)


if __name__ == "__main__":
    unittest.main()
