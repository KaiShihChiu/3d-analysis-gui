"""tkkit.core.fingerprint: one canonical form for equal settings, a digest, and sentences naming each
difference. Pure Python; no window."""
import unittest

from tkkit.core import fingerprint as fp


class CanonicalTest(unittest.TestCase):
    def test_equal_settings_in_other_spellings_are_one(self):
        a = {"smoothing": 0.5, "window": (3, 3), "channels": ["r", "g"], "n": 2.0}
        b = {"n": 2, "channels": ["r", "g"], "window": [3, 3], "smoothing": 0.50}
        self.assertEqual(fp.digest(a), fp.digest(b))
        self.assertTrue(fp.same(a, b))

    def test_rounding_to_significant_digits(self):
        self.assertEqual(fp.digest({"x": 0.1 + 0.2}), fp.digest({"x": 0.3}))
        self.assertNotEqual(fp.digest({"x": 0.3}), fp.digest({"x": 0.31}))
        self.assertEqual(fp.digest({"x": 123456.7}, digits=3), fp.digest({"x": 123000}, digits=3))
        self.assertEqual(fp.canonical({"x": -0.0}), {"x": 0})

    def test_bool_is_not_a_number_and_nan_has_a_name(self):
        self.assertNotEqual(fp.digest({"x": True}), fp.digest({"x": 1}))
        self.assertEqual(fp.canonical([float("nan"), float("inf"), float("-inf")]), ["nan", "inf", "-inf"])

    def test_sets_and_numpy_like_values(self):
        class Scalar(object):
            def item(self):
                return 4

        self.assertEqual(fp.canonical({"s": {3, 1, 2}}), {"s": [1, 2, 3]})
        self.assertEqual(fp.canonical({"v": Scalar()}), {"v": 4})

    def test_an_object_is_refused_with_its_place(self):
        with self.assertRaises(TypeError) as cm:
            fp.digest({"fit": {"model": object()}})
        self.assertIn("settings.fit.model", str(cm.exception))

    def test_the_text_is_ascii_and_stable(self):
        t = fp.canonical_text({"b": u"é", "a": 1})
        self.assertEqual(t, '{"a":1,"b":"' + chr(92) + 'u00e9"}')
        self.assertEqual(len(fp.digest({}, length=8)), 8)


class DifferencesTest(unittest.TestCase):
    def test_equal_settings_have_no_difference(self):
        self.assertEqual(fp.differences({"a": 0.5}, {"a": 0.50}), [])

    def test_each_differing_field_is_named(self):
        made = {"smoothing": 0.5, "fit": {"order": 2, "robust": True}, "channels": ["r", "g"]}
        used = {"smoothing": 0.55, "fit": {"order": 3, "robust": True}, "channels": ["r", "g", "b"], "extra": 1}
        got = fp.differences(made, used, there="when it was made", here="now")
        self.assertIn("smoothing is 0.5 when it was made and 0.55 now", got)
        self.assertIn("fit.order is 2 when it was made and 3 now", got)
        self.assertIn("channels has 2 items when it was made and 3 now", got)
        self.assertIn("extra is 1 now and missing when it was made", got)
        self.assertEqual(len(got), 4)

    def test_a_missing_field_and_a_list_item_are_named(self):
        got = fp.differences({"a": {"k": 1}, "w": [1, 2]}, {"a": {}, "w": [1, 5]})
        self.assertIn("a.k is 1 there and missing here", got)
        self.assertIn("w[1] is 2 there and 5 here", got)

    def test_long_values_are_cut(self):
        got = fp.differences({"s": "x" * 100}, {"s": "y"})
        self.assertLess(len(got[0]), 90)


if __name__ == "__main__":
    unittest.main()
