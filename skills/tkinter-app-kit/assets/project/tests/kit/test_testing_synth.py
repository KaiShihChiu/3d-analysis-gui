"""The helpers of tools/synth that do not depend on the example's columns: key mapping, reading a
table, the missing sentinel, hashing and listing files. Hand-written tiny files, no generator run,
so this file stays valid when a project replaces the example's data format. What tests the
example's own dataset (its truth, its awkward files, `verify`, `--extend`) is
tests/data/test_example_dataset.py. No window is made.
"""
import os
import shutil
import tempfile
import unittest

from tools.synth import generate, verify


class MapKeysTest(unittest.TestCase):
    def test_spelling_does_not_matter(self):
        got = verify.map_keys(["id", "m1", "m2", "result"], [" ID", "M1 ", "m2", "Result ", "operator"])
        self.assertEqual(got, {"id": " ID", "m1": "M1 ", "m2": "m2", "result": "Result "})

    def test_names_that_differ_by_more_than_spelling_are_given_once(self):
        got = verify.map_keys(["id", "result"], ["Entity", "Measured result"],
                              aliases={"id": "Entity", "result": "Measured result"})
        self.assertEqual(got, {"id": "Entity", "result": "Measured result"})

    def test_one_error_names_everything_that_does_not_map(self):
        with self.assertRaises(KeyError) as caught:
            verify.map_keys(["id", "m1", "m9", "result"], ["id", "M1", "m 1", "value"],
                            aliases={"result": "outcome"})
        text = str(caught.exception)
        self.assertTrue(text.startswith("the truth's keys do not map"), "readable as it is: %r" % text)
        self.assertIn("no match for m9, result (alias 'outcome' is not a key of the product)", text)
        self.assertIn("several for m1 ('M1', 'm 1')", text)
        self.assertIn("the product has 'id', 'M1', 'm 1', 'value'", text)


class FileHelpersTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="tkkit-synth-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def put(self, rel, data):
        path = os.path.join(self.tmp, *rel.split("/"))
        folder = os.path.dirname(path)
        if not os.path.isdir(folder):
            os.makedirs(folder)
        with open(path, "wb") as fh:
            fh.write(data)
        return path

    def test_a_bom_crlf_semicolon_file_is_read(self):
        path = self.put("a.csv", b"\xef\xbb\xbf Key ;Value\r\n1;2\r\n3;4\r\n")
        names, rows = verify.read_table(path, ";")
        self.assertEqual(names, [" Key ", "Value"])
        self.assertEqual(rows, [["1", "2"], ["3", "4"]])

    def test_an_empty_file_has_no_names_and_no_rows(self):
        self.assertEqual(verify.read_table(self.put("e.csv", b"")), ([], []))

    def test_a_header_mapping_gives_canonical_names_and_keeps_other_columns(self):
        path = self.put("m.csv", b"Key,Other\n1,2\n")
        names, _ = verify.read_table(path, header={"id": "Key"})
        self.assertEqual(names, ["id", "Other"])

    def test_the_missing_sentinel_however_it_is_written(self):
        for text in ("-999", "-999.0", "-999.00"):
            self.assertTrue(verify.is_missing(text), text)
        self.assertTrue(verify.is_missing("-1", missing=-1))
        for text in ("999", "n/a", "", "-998"):
            self.assertFalse(verify.is_missing(text), text)

    def test_hash_and_listing_leave_truth_json_out_and_use_slashes(self):
        path = self.put("one.csv", b"a\n")
        self.put("sub/deep/two.csv", b"b\n")
        self.put("truth.json", b"{}")
        self.assertEqual(generate.list_files(self.tmp), ["one.csv", "sub/deep/two.csv"])
        self.assertEqual(generate.sha256(path), "87428fc522803d31065e7bce3cf03fe475096631e5e07bbd7a0fde60c4cf25c7")


if __name__ == "__main__":
    unittest.main()
