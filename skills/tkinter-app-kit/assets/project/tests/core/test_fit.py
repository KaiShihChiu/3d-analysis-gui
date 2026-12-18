"""The fit recovers the weights the generator used, within what its noise and the row count allow;
a redundant feature is named and does not break it; too few rows is said in the user's words; the
blocks are plain data a process pool can run."""
import math
import pickle
import random
import unittest

from app.core import fit
from app.data.store import ALL, load_folder
from app.errors import UserError
from tests.data import fixtures
from tkkit.runtime.jobs import JobManager

SIGMAS = 6.0        # how many standard errors a recovered number may be off


class RecoverTruthTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.truth = fixtures.truth("small")
        cls.rel = cls.truth["relation"]
        cls.store = load_folder(fixtures.dataset("small") + "/groups")
        cls.features = cls.store.features
        cls.map = fixtures.names(cls.truth["columns"]["features"] + [cls.truth["columns"]["target"]],
                                 cls.features + ["target"])
        cls.target = cls.map[cls.truth["columns"]["target"]]

    def tolerance(self, feature, n_train):
        """What the truth allows: the noise over the feature's spread and the root of the rows."""
        sd = self.rel["feature_mean_sd"][feature][1]
        return SIGMAS * self.rel["noise_sd"] / (sd * math.sqrt(n_train))

    def check_weights(self, result):
        for f, weight in self.rel["weights"].items():
            self.assertLess(abs(result["weights"][self.map[f]] - weight), self.tolerance(f, result["n_train"]), f)
        self.assertEqual(result["informative"], [self.map[f] for f in self.rel["informative"]])
        for f in self.truth["columns"]["features"]:
            name = self.map[f]
            if f not in self.rel["weights"] and name in result["weights"]:
                self.assertLess(abs(result["weights"][name]), self.tolerance(f, result["n_train"]), f)

    def test_each_group(self):
        for name, info in sorted(self.truth["groups"].items()):
            with self.subTest(group=name):
                result = fit.fit(self.store.scope_tables(name), self.target, self.features)
                self.check_weights(result)
                self.assertEqual(result["n_rows"], info["n_rows"])
                self.assertEqual(result["n_labelled"], info["n_labelled"])
                self.assertLessEqual(result["n_used"], info["n_complete_labelled"])
                self.assertEqual(result["n_train"] + result["n_held"], result["n_used"])
                self.assertEqual(result["used_by_group"], {name: [result["n_used"], info["n_rows"]]})
                tol = SIGMAS * self.rel["noise_sd"] * math.sqrt(3.0 / result["n_train"]) * 2
                for cat, effect in self.rel["category_effect"].items():
                    self.assertLess(abs(result["category_effect"][cat] - effect), tol, cat)
                self.assertLess(abs(result["noise"] - self.rel["noise_sd"]), 0.3 * self.rel["noise_sd"])
                sparse = info["sparse_feature"]
                left = dict((e["feature"], e["reason"]) for e in result["left_out"])
                self.assertEqual(left, {self.map[sparse]: "sparse"} if sparse else {})

    def test_all_groups_and_their_offsets(self):
        result = fit.fit(self.store.scope_tables(ALL), self.target, self.features)
        self.check_weights(result)
        self.assertEqual(sorted(result["group_effect"]), sorted(self.truth["groups"]))
        first = self.store.groups()[0]
        for name, offset in self.rel["group_offset"].items():
            used = result["used_by_group"][name][0]
            tol = SIGMAS * self.rel["noise_sd"] * math.sqrt(2.0 / max(1, min(used, result["used_by_group"][first][0])))
            self.assertLess(abs(result["group_effect"][name] - (offset - self.rel["group_offset"][first])), tol, name)
        self.assertEqual(sum(u for u, _ in result["used_by_group"].values()), result["n_used"])

    def test_the_held_out_score(self):
        result = fit.fit(self.store.scope_tables(ALL), self.target, self.features, validation=0.3)
        self.assertGreater(result["n_held"], 0.15 * result["n_used"])
        self.assertLess(result["n_held"], 0.45 * result["n_used"])
        self.assertGreater(result["r2_held"], 0.95)
        self.assertLess(result["rmse_held"], 1.5 * self.rel["noise_sd"])
        self.assertGreater(result["rmse_held"], 0.5 * self.rel["noise_sd"])
        self.assertEqual(len(result["measured"]), len(result["predicted"]))
        self.assertEqual(len(result["measured"]), result["n_held"], "small data: every held-out row is in the sample")
        rmse = math.sqrt(sum(r * r for r in result["residuals"]) / len(result["residuals"]))
        self.assertAlmostEqual(rmse, result["rmse_held"], places=6)
        again = fit.fit(self.store.scope_tables(ALL), self.target, self.features, validation=0.3)
        self.assertEqual(again["weights"], result["weights"], "the same rows are held out every time")
        other = fit.fit(self.store.scope_tables(ALL), self.target, self.features, validation=0.3, seed=7)
        self.assertNotEqual(other["weights"], result["weights"])

    def test_the_redundant_feature_is_named(self):
        (copy, spec), = self.rel["redundant"].items()
        result = fit.fit(self.store.scope_tables(ALL), self.target, self.features)
        self.assertEqual([(e["feature"], e["copy_of"]) for e in result["redundant"]],
                         [(self.map[copy], self.map[spec["copy_of"]])])
        self.assertGreater(abs(result["redundant"][0]["correlation"]), fit.REDUNDANT_R)
        self.assertNotIn(self.map[copy], result["weights"])
        row = [r for r in result["table"] if r["feature"] == self.map[copy]][0]
        self.assertEqual((row["status"], row["detail"], row["weight"]), ("redundant", self.map[spec["copy_of"]], None))
        self.assertEqual([r["feature"] for r in result["table"]], self.features, "one row per chosen feature")

    def test_the_copy_alone_or_first_does_not_break_it(self):
        (copy, spec), = self.rel["redundant"].items()
        copy, source = self.map[copy], self.map[spec["copy_of"]]
        rest = [f for f in self.features if f not in (copy, source)]
        first = fit.fit(self.store.scope_tables(ALL), self.target, [copy, source] + rest)
        self.assertEqual([(e["feature"], e["copy_of"]) for e in first["redundant"]], [(source, copy)])
        self.assertIn(copy, first["informative"], "the copy carries what its source carried")
        alone = fit.fit(self.store.scope_tables(ALL), self.target, [copy] + rest)
        self.assertEqual(alone["redundant"], [])
        self.assertGreater(alone["r2_held"], 0.9)
        for value in list(first["weights"].values()) + list(alone["weights"].values()):
            self.assertTrue(math.isfinite(value))

    def test_another_target(self):
        (copy, spec), = self.rel["redundant"].items()
        result = fit.fit(self.store.scope_tables(ALL), self.map[copy], self.features)
        self.assertNotIn(self.map[copy], result["chosen"], "the target is not one of its own features")
        self.assertEqual(result["informative"], [self.map[spec["copy_of"]]])
        self.assertLess(abs(result["weights"][self.map[spec["copy_of"]]] - 1.0), 0.05)

    def test_against_a_direct_solve(self):
        import numpy as np
        name = sorted(self.truth["groups"])[0]
        t = self.store.tables[name]
        chosen = [self.map[f] for f in self.rel["informative"]]
        result = fit.fit([t], self.target, chosen, validation=0.0)
        cols = [np.frombuffer(t.columns[f], dtype=float) for f in chosen]
        y = np.frombuffer(t.target, dtype=float)
        ok = np.isfinite(y)
        for c in cols:
            ok &= np.isfinite(c)
        cats = sorted(t.category_names)
        code = np.array([cats.index(t.category_names[c]) for c in t.category_codes])
        design = np.column_stack([np.ones(ok.sum())] + [c[ok] for c in cols]
                                 + [(code[ok] == k).astype(float) for k in range(1, len(cats))])
        direct = np.linalg.lstsq(design, y[ok], rcond=None)[0]
        self.assertAlmostEqual(result["intercept"], direct[0], places=7)
        for j, f in enumerate(chosen):
            self.assertAlmostEqual(result["weights"][f], direct[1 + j], places=8)
        self.assertEqual((result["n_held"], result["r2_held"], result["rmse_held"]), (0, None, None))
        self.assertEqual(result["n_train"], int(ok.sum()))

    def test_blocks_add_up(self):
        tables = self.store.scope_tables(ALL)
        whole = fit.fit(tables, self.target, self.features, validation=0.0)
        seen = []
        cut = fit.fit(tables, self.target, self.features, validation=0.0, block_rows=37,
                      progress=lambda fraction, at: seen.append((fraction, at)))
        self.assertGreater(len(seen), 10)
        self.assertEqual([f for f, _ in seen], sorted(f for f, _ in seen))
        self.assertEqual(seen[-1], (1.0, (len(seen), len(seen))))
        for f in whole["weights"]:
            self.assertAlmostEqual(whole["weights"][f], cut["weights"][f], places=9)
        self.assertEqual(whole["n_used"], cut["n_used"])

    def test_cancel_between_blocks(self):
        done = []
        result = fit.fit(self.store.scope_tables(ALL), self.target, self.features, block_rows=50,
                         progress=lambda fraction, at: done.append(at[0]), cancelled=lambda: len(done) >= 2)
        self.assertIsNone(result)
        self.assertEqual(done, [1, 2], "no block is started after the cancel")


class FewRowsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.truth = fixtures.truth("small")
        cls.store = load_folder(fixtures.dataset("small"))

    def test_one_row(self):
        with self.assertRaises(UserError) as caught:
            fit.fit(self.store.scope_tables("one_row"), "target", self.store.tables["one_row"].features)
        self.assertTrue(caught.exception.what and caught.exception.do)

    def test_fewer_rows_than_weights(self):
        rng = random.Random(3)
        cols = dict(("f%02d" % (k + 1), [rng.gauss(0, 1) for _ in range(9)]) for k in range(8))
        cols["target"] = [rng.gauss(0, 1) for _ in range(9)]
        with self.assertRaises(UserError) as caught:
            fit.fit([fit.Group("few", cols)], "target", sorted(c for c in cols if c != "target"), validation=0.0)
        self.assertIn("Too few rows", caught.exception.what)
        self.assertIn("9", caught.exception.what)

    def test_enough_rows_just(self):
        rng = random.Random(4)
        x = [rng.gauss(0, 1) for _ in range(12)]
        result = fit.fit([fit.Group("just", {"f01": x, "target": [2.0 * v + 1.0 for v in x]})], "target", ["f01"],
                         validation=0.0)
        self.assertAlmostEqual(result["weights"]["f01"], 2.0, places=9)
        self.assertAlmostEqual(result["intercept"], 1.0, places=9)

    def test_no_target_no_feature_no_rows(self):
        nan = float("nan")
        with self.assertRaises(UserError) as caught:
            fit.fit([fit.Group("g", {"f01": [1.0, 2.0, 3.0, 4.0], "target": [nan] * 4})], "target", ["f01"])
        self.assertIn("No row has a value", caught.exception.what)
        with self.assertRaises(UserError):
            fit.fit([fit.Group("g", {"f01": [1.0, 2.0], "target": [1.0, 2.0]})], "target", [])
        with self.assertRaises(UserError):
            fit.fit([], "target", ["f01"])
        with self.assertRaises(UserError):
            fit.fit([fit.Group("g", {"f01": [1.0, 2.0], "target": [1.0, 2.0]})], "target", ["target"])

    def test_features_without_values_are_left_out_and_said(self):
        entry = self.truth["awkward"]["all_missing_feature"]
        t = self.store.tables["all_missing_feature"]
        dead = fixtures.names([entry["feature"]], t.features)[entry["feature"]]
        result = fit.fit([t], "target", [dead] + [fixtures.names(self.truth["relation"]["informative"], t.features)[f]
                                                  for f in self.truth["relation"]["informative"]], validation=0.0)
        self.assertEqual([(e["feature"], e["reason"]) for e in result["left_out"]], [(dead, "no_values")])
        self.assertNotIn(dead, result["weights"])
        with self.assertRaises(UserError) as caught:
            fit.fit([t], "target", [dead])
        self.assertIn("missing", caught.exception.what)

    def test_a_feature_that_never_changes(self):
        rng = random.Random(5)
        x = [rng.gauss(0, 1) for _ in range(40)]
        cols = {"f01": x, "f02": [3.5] * 40, "target": [v + rng.gauss(0, 0.01) for v in x]}
        result = fit.fit([fit.Group("g", cols)], "target", ["f01", "f02"], validation=0.0)
        self.assertEqual([(e["feature"], e["reason"]) for e in result["left_out"]], [("f02", "constant")])
        self.assertAlmostEqual(result["weights"]["f01"], 1.0, places=1)
        with self.assertRaises(UserError):
            fit.fit([fit.Group("g", cols)], "target", ["f02"], validation=0.0)


class ProcessJobTest(unittest.TestCase):
    """The blocks cross to a process pool and back, and the sums solved there are the fit."""

    @classmethod
    def setUpClass(cls):
        cls.store = load_folder(fixtures.dataset("small") + "/groups")

    def test_blocks_are_plain_data(self):
        plan, blocks = fit.plan_fit(self.store.scope_tables(ALL), "target", self.store.features, block_rows=90)
        self.assertEqual(plan["n_blocks"], len(blocks))
        self.assertGreater(len(blocks), 5)
        there = pickle.loads(pickle.dumps(blocks[1], protocol=pickle.HIGHEST_PROTOCOL))
        a, b = fit.fit_block(blocks[1]), fit.fit_block(there)
        self.assertEqual(a["used"], b["used"])
        self.assertTrue((a["train"]["xtx"] == b["train"]["xtx"]).all())
        back = pickle.loads(pickle.dumps(a, protocol=pickle.HIGHEST_PROTOCOL))
        self.assertEqual(back["train"]["n"], a["train"]["n"])
        for fn in (fit.fit_block, fit.fit_solve):
            self.assertIs(pickle.loads(pickle.dumps(fn)), fn, "a top-level function")

    def test_in_a_process_pool(self):
        tables = self.store.scope_tables(ALL)
        here = fit.fit(tables, "target", self.store.features, block_rows=90)
        plan, blocks = fit.plan_fit(tables, "target", self.store.features, block_rows=90)
        jobs = JobManager(None, processes=2)
        self.addCleanup(jobs.shutdown, True)
        got, progress, errors = [], [], []
        job = jobs.map(fit.fit_block, blocks, key="fit", on_done=got.append,
                       on_progress=lambda fraction, text: progress.append(text),
                       on_error=lambda exc, text: errors.append(text))
        self.assertTrue(fixtures.run_jobs(jobs, lambda: not job.active, timeout=120), "the map did not end")
        self.assertEqual(errors, [])
        self.assertTrue(progress and progress[-1].endswith("of %d" % len(blocks)), progress[-3:])
        solved = []
        last = jobs.submit(fit.fit_solve, plan, got[0], kind="process", on_done=solved.append,
                           on_error=lambda exc, text: errors.append(text))
        self.assertTrue(fixtures.run_jobs(jobs, lambda: not last.active, timeout=120))
        self.assertEqual(errors, [])
        self.assertEqual(solved[0]["informative"], here["informative"])
        for f, w in here["weights"].items():
            self.assertAlmostEqual(solved[0]["weights"][f], w, places=10)

    def test_a_user_error_crosses_the_process_boundary(self):
        err = pickle.loads(pickle.dumps(UserError("Too few rows", "Choose more")))
        self.assertEqual((err.what, err.do, str(err)), ("Too few rows", "Choose more", "Too few rows. Choose more."))
        plan, blocks = fit.plan_fit(load_folder(fixtures.dataset("small")).scope_tables("one_row"), "target",
                                    self.store.features)
        jobs = JobManager(None, processes=1)
        self.addCleanup(jobs.shutdown, True)
        caught = []
        job = jobs.submit(fit.fit_solve, plan, [fit.fit_block(b) for b in blocks], kind="process",
                          on_error=lambda exc, text: caught.append(exc))
        self.assertTrue(fixtures.run_jobs(jobs, lambda: not job.active, timeout=120))
        self.assertEqual(len(caught), 1)
        self.assertIsInstance(caught[0], UserError)
        self.assertTrue(caught[0].do)


if __name__ == "__main__":
    unittest.main()
