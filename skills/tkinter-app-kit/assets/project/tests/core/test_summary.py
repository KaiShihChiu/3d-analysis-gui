"""Count, missing, mean and spread per feature agree with the truth, and the cases with too few
values say so instead of dividing by zero."""
import math
import unittest
from array import array

from app.core import summary
from app.data.table import TARGET, read_table
from tests.data import fixtures


class SummaryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.truth = fixtures.truth("small")

    def test_groups_against_the_truth(self):
        cols = self.truth["columns"]
        dist = self.truth["relation"]["feature_mean_sd"]
        redundant = set(self.truth["relation"]["redundant"])
        for name, info in sorted(self.truth["groups"].items()):
            t = read_table(fixtures.path("small", info["file"]))
            mapped = fixtures.names(cols["features"] + [cols["target"]], t.features + [TARGET])
            result = summary.summarise(dict((f, t.column(f)) for f in t.features + [TARGET]))
            for f in cols["features"]:
                s = result[mapped[f]]
                with self.subTest(group=name, feature=f):
                    self.assertEqual(s["missing"], info["missing"][f])
                    self.assertEqual(s["count"], info["n_rows"] - info["missing"][f])
                    if f in redundant:
                        continue                    # a copy of another feature: the truth gives no spread of its own
                    mean, sd = dist[f]
                    self.assertLess(abs(s["mean"] - mean), 6 * sd / math.sqrt(s["count"]))
                    self.assertLess(abs(s["spread"] - sd), 6 * sd / math.sqrt(2.0 * (s["count"] - 1)))
                    self.assertLessEqual(s["low"], s["mean"])
                    self.assertLessEqual(s["mean"], s["high"])
            self.assertEqual(result[mapped[cols["target"]]]["count"], info["n_labelled"])

    def test_one_value_has_no_spread(self):
        entry = self.truth["awkward"]["one_row"]
        t = read_table(fixtures.path("small", entry["file"]))
        for f in t.features:
            s = summary.summarise_values(t.columns[f])
            if s["count"] == 1:
                self.assertIsNone(s["spread"], "the spread needs two values")
                self.assertEqual(s["mean"], t.columns[f][0])
            else:
                self.assertEqual((s["count"], s["mean"], s["spread"]), (0, None, None))

    def test_no_value_at_all(self):
        entry = self.truth["awkward"]["all_missing_feature"]
        t = read_table(fixtures.path("small", entry["file"]))
        name = fixtures.names([entry["feature"]], t.features)[entry["feature"]]
        s = summary.summarise_values(t.columns[name])
        self.assertEqual(s, {"count": 0, "missing": entry["n_rows"], "mean": None, "spread": None,
                             "low": None, "high": None})

    def test_any_sequence_and_nothing(self):
        self.assertEqual(summary.summarise_values([])["count"], 0)
        self.assertEqual(summary.summarise_values(array("d"))["count"], 0)
        s = summary.summarise_values([1.0, float("nan"), 3.0, float("inf")])
        self.assertEqual((s["count"], s["missing"], s["mean"]), (2, 2, 2.0))
        self.assertAlmostEqual(s["spread"], math.sqrt(2.0))
        self.assertFalse(any(v != v for v in s.values() if isinstance(v, float)), "no NaN in a summary")

    def test_check_is_called_between_columns(self):
        calls = []
        summary.summarise({"a": [1.0], "b": [2.0], "c": [3.0]}, check=lambda: calls.append(1))
        self.assertEqual(len(calls), 3)


if __name__ == "__main__":
    unittest.main()
