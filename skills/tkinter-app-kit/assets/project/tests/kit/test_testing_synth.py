"""tools/synth: the same preset and seed give the same bytes; truth.json says everything a test
needs (the relation, the groups, what each awkward file is, every file's hash); `verify` passes on
a fresh folder and names any edit; a folder is extended without touching a file that is already
right; the truth's keys map to a product's keys in one place. No window is made.
"""
import contextlib
import filecmp
import io
import json
import os
import shutil
import tempfile
import time
import unittest

from tkkit.testing import timing
from tools.synth import generate, make_dataset, verify


class SynthCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="tkkit-synth-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def folder(self, name="data"):
        return os.path.join(self.tmp, name)

    def make(self, name="data", seed=1):
        out = self.folder(name)
        return out, generate.make_dataset(out, preset="small", seed=seed)


class GenerateTest(SynthCase):
    def test_the_same_seed_gives_the_same_bytes(self):
        a, truth_a = self.make("a")
        b, truth_b = self.make("b")
        self.assertEqual(truth_a, truth_b)
        files = generate.list_files(a) + ["truth.json"]
        self.assertEqual(generate.list_files(a), generate.list_files(b))
        match, mismatch, errors = filecmp.cmpfiles(a, b, files, shallow=False)
        self.assertEqual((sorted(match), mismatch, errors), (sorted(files), [], []))

    def test_another_seed_gives_other_data_of_the_same_shape(self):
        _, one = self.make("a", seed=1)
        _, two = self.make("b", seed=2)
        self.assertNotEqual(one["relation"]["weights"], two["relation"]["weights"])
        self.assertNotEqual(one["files"]["groups/group_01.csv"]["sha256"],
                            two["files"]["groups/group_01.csv"]["sha256"])
        self.assertEqual(sorted(one["files"]), sorted(two["files"]))
        self.assertEqual(one["totals"]["rows"], two["totals"]["rows"])

    def test_the_truth_says_what_only_the_generator_knows(self):
        out, truth = self.make()
        with open(os.path.join(out, "truth.json"), encoding="utf-8") as fh:
            self.assertEqual(json.load(fh), truth, "what is returned is what is written")
        for part in ("format", "tool", "preset", "seed", "missing", "columns", "relation", "groups", "awkward",
                     "files", "totals"):
            self.assertIn(part, truth)
        self.assertEqual((truth["preset"], truth["seed"], truth["missing"]), ("small", 1, -999))
        cfg = generate.PRESETS["small"]
        rel = truth["relation"]
        self.assertEqual(truth["columns"]["features"], generate.feature_names(cfg["features"]))
        self.assertEqual(len(rel["informative"]), cfg["informative"])
        self.assertEqual(sorted(rel["weights"]), rel["informative"])
        self.assertTrue(all(abs(w) >= 0.5 for w in rel["weights"].values()))
        self.assertIn("target = intercept", rel["formula"])
        (redundant, spec), = rel["redundant"].items()
        self.assertIn(spec["copy_of"], rel["informative"])
        self.assertNotIn(redundant, rel["informative"])
        self.assertEqual(sorted(rel["group_offset"]), sorted(truth["groups"]))
        self.assertEqual(len(truth["groups"]), cfg["groups"])
        self.assertEqual(truth["totals"], {"groups": cfg["groups"], "rows": cfg["groups"] * cfg["rows"],
                                           "labelled": sum(g["n_labelled"] for g in truth["groups"].values()),
                                           "files": len(truth["files"])})
        for name, group in truth["groups"].items():
            for key in ("file", "variant", "delimiter", "header", "extra_columns", "n_rows", "n_labelled",
                        "n_complete_labelled", "offset", "sparse_feature", "missing", "first_id", "last_id"):
                self.assertIn(key, group, name)
            self.assertTrue(0 < group["n_complete_labelled"] <= group["n_labelled"] < group["n_rows"])
        self.assertEqual(sorted(truth["awkward"]), sorted([
            "empty", "header_only", "one_row", "text_in_feature", "duplicate_keys", "all_missing_feature",
            "ragged_rows", "bom_crlf", "not_a_dataset", "nested", "huge"]))
        for name, info in truth["awkward"].items():
            self.assertTrue(info["what"], name)
            self.assertIn(info["file"], truth["files"])
        self.assertEqual(sorted(truth["files"]), generate.list_files(out))
        for rel_path, info in truth["files"].items():
            path = os.path.join(out, *rel_path.split("/"))
            self.assertEqual((info["bytes"], info["sha256"]), (os.path.getsize(path), generate.sha256(path)))

    def test_the_files_do_not_agree_on_their_form(self):
        out, truth = self.make()
        variants = [g["variant"] for _, g in sorted(truth["groups"].items())]
        self.assertEqual(len(set(variants)), len(variants))
        self.assertEqual(sorted(set(g["delimiter"] for g in truth["groups"].values())), [",", ";"])
        second = truth["groups"]["group_02"]
        with open(os.path.join(out, second["file"]), encoding="utf-8") as fh:
            header = fh.readline().rstrip("\n").split(second["delimiter"])
        self.assertEqual(header[0], " Entity_ID", "blanks and mixed case, as real exports have them")
        self.assertTrue(set(second["extra_columns"]) <= set(header))
        names, rows = verify.read_table(os.path.join(out, second["file"]), second["delimiter"], second["header"])
        self.assertIn("entity_id", names)
        self.assertEqual(len(rows), second["n_rows"])

    def test_the_awkward_files_are_what_the_truth_says(self):
        out, truth = self.make()
        aw = truth["awkward"]

        def path(name):
            return os.path.join(out, *aw[name]["file"].split("/"))
        self.assertEqual(os.path.getsize(path("empty")), 0)
        with open(path("bom_crlf"), "rb") as fh:
            raw = fh.read()
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf") and b"\r\n" in raw)
        self.assertEqual(aw["nested"]["file"], "awkward/nested/a/b/deep.csv")
        names, rows = verify.read_table(path("text_in_feature"))
        col = names.index(aw["text_in_feature"]["feature"])
        self.assertEqual([rows[i][col] for i in aw["text_in_feature"]["text_rows"]], aw["text_in_feature"]["texts"])
        names, rows = verify.read_table(path("all_missing_feature"))
        col = names.index(aw["all_missing_feature"]["feature"])
        self.assertEqual(sorted(set(r[col] for r in rows)), ["-999", "-999.0", "-999.00"])
        self.assertTrue(all(verify.is_missing(r[col]) for r in rows))
        self.assertFalse(verify.is_missing("999") or verify.is_missing("n/a"))
        _, rows = verify.read_table(path("huge"))
        self.assertEqual(len(rows), generate.PRESETS["small"]["huge_rows"])

    def test_an_unknown_preset_is_refused(self):
        with self.assertRaises(ValueError) as caught:
            generate.make_dataset(self.folder(), preset="gigantic")
        self.assertIn("small", str(caught.exception))
        self.assertFalse(os.path.exists(self.folder()))

    def test_the_small_preset_is_written_in_under_a_second(self):
        out = self.folder("timed")
        truth, seconds, baselines, samples = timing.median_of(generate.make_dataset, out, preset="small", seed=1)
        self.assertEqual(truth["totals"]["rows"], 600)
        self.assertEqual(len(samples), 3)
        timing.check_budget(self, seconds, 1.0, "the small preset", baselines, key="synth.small")


class VerifyTest(SynthCase):
    def test_a_fresh_folder_verifies(self):
        out, _ = self.make()
        self.assertEqual(verify.verify(out), [])
        self.assertEqual(verify.verify(out, hashes=False), [])

    def edit(self, out, rel, change):
        path = os.path.join(out, *rel.split("/"))
        with open(path, encoding="utf-8", newline="") as fh:
            text = fh.read()
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(change(text))

    def test_a_changed_value_is_named(self):
        out, truth = self.make()
        group = truth["groups"]["group_01"]

        def spoil(text):
            lines = text.split("\n")
            cells = lines[5].split(",")
            cells[4] = "123456"
            lines[5] = ",".join(cells)
            return "\n".join(lines)
        self.edit(out, group["file"], spoil)
        problems = verify.verify(out)
        self.assertTrue(any(group["file"] in p and "was changed" in p for p in problems), problems)
        semantic = verify.verify(out, hashes=False)
        self.assertTrue(semantic, "an edit that breaks the relation shows without the hashes too")
        self.assertTrue(all(group["file"] in p for p in semantic), semantic)

    def test_a_removed_row_a_missing_file_and_a_stray_file_are_named(self):
        out, truth = self.make()
        group = truth["groups"]["group_03"]
        self.edit(out, group["file"], lambda text: "\n".join(text.split("\n")[:-2]) + "\n")
        os.remove(os.path.join(out, "awkward", "one_row.csv"))
        with open(os.path.join(out, "groups", "left_over.csv"), "w") as fh:
            fh.write("a,b\n1,2\n")
        problems = "\n".join(verify.verify(out, hashes=False))
        self.assertIn("%s: %d rows, the truth says %d" % (group["file"], group["n_rows"] - 1, group["n_rows"]), problems)
        self.assertIn("awkward/one_row.csv: in the truth, not in the folder", problems)
        self.assertIn("groups/left_over.csv: in the folder, not in the truth", problems)

    def test_a_folder_without_truth_is_said(self):
        os.makedirs(self.folder())
        problems = verify.verify(self.folder())
        self.assertEqual(len(problems), 1)
        self.assertIn("truth.json cannot be read", problems[0])

    def test_the_command_lines(self):
        out = self.folder("cli")
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            code = make_dataset.main(["--out", out, "--preset", "small", "--seed", "7"])
        self.assertEqual(code, 0)
        self.assertIn("preset small, seed 7", said.getvalue())
        self.assertIn("3 group file(s) with 600 rows", said.getvalue())
        self.assertIn("verify: OK", said.getvalue())
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            self.assertEqual(verify.main([out]), 0)
        self.assertTrue(said.getvalue().startswith("OK: "))
        self.assertIn("seed 7: 3 group(s), 600 rows", said.getvalue())
        os.remove(os.path.join(out, "awkward", "empty.csv"))
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            self.assertEqual(verify.main([out]), 1)
        self.assertIn("FAIL", said.getvalue())
        self.assertIn("awkward/empty.csv", said.getvalue())
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(verify.main([]), 2)


class ExtendTest(SynthCase):
    def stamps(self, out):
        return dict((rel, os.stat(os.path.join(out, *rel.split("/"))).st_mtime_ns)
                    for rel in generate.list_files(out))

    def test_a_folder_that_is_right_is_not_touched(self):
        out, truth = self.make()
        before = self.stamps(out)
        time.sleep(0.05)
        got = generate.extend_dataset(out)
        self.assertEqual((got["added"], got["changed"], got["extra"]), ([], [], []))
        self.assertEqual(got["same"], sorted(truth["files"]))
        self.assertEqual((got["preset"], got["seed"]), ("small", 1))
        self.assertEqual(self.stamps(out), before, "no data file was rewritten, not even with the same bytes")
        self.assertEqual(verify.verify(out), [])
        self.assertEqual(sorted(os.listdir(self.tmp)), ["data"], "the scratch folder is gone")

    def test_what_is_missing_is_added_and_the_rest_stays(self):
        out, truth = self.make()
        gone = ["awkward/ragged_rows.csv", "awkward/nested/a/b/deep.csv"]
        for rel in gone:
            os.remove(os.path.join(out, *rel.split("/")))
        shutil.rmtree(os.path.join(out, "awkward", "nested"))
        before = self.stamps(out)
        time.sleep(0.05)
        got = generate.extend_dataset(out)
        self.assertEqual(got["added"], sorted(gone))
        self.assertTrue(got["written"])
        after = self.stamps(out)
        for rel, stamp in before.items():
            self.assertEqual(after[rel], stamp, rel)
        self.assertEqual(verify.verify(out), [])

    def test_a_changed_file_stops_the_extension_before_anything_is_written(self):
        out, truth = self.make()
        os.remove(os.path.join(out, "awkward", "one_row.csv"))
        with open(os.path.join(out, "groups", "group_01.csv"), "a", encoding="utf-8", newline="") as fh:
            fh.write("E9999999,group_01,A\n")
        with open(os.path.join(out, "notes.txt"), "w") as fh:
            fh.write("mine")
        got = generate.extend_dataset(out)
        self.assertEqual(got["changed"], ["groups/group_01.csv"])
        self.assertEqual(got["added"], ["awkward/one_row.csv"])
        self.assertEqual(got["extra"], ["notes.txt"])
        self.assertFalse(got["written"])
        self.assertFalse(os.path.exists(os.path.join(out, "awkward", "one_row.csv")),
                         "half an extension would leave a folder with no truth")
        swapped = generate.extend_dataset(out, replace_changed=True)
        self.assertTrue(swapped["written"])
        self.assertTrue(os.path.exists(os.path.join(out, "notes.txt")), "a file of the person is left alone")
        os.remove(os.path.join(out, "notes.txt"))
        self.assertEqual(verify.verify(out), [])

    def test_nothing_to_extend_is_said(self):
        with self.assertRaises(ValueError) as caught:
            generate.extend_dataset(self.folder("nowhere"))
        self.assertIn("nothing to extend", str(caught.exception))

    def test_the_command_line(self):
        out, _ = self.make()
        os.remove(os.path.join(out, "awkward", "one_row.csv"))
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            code = make_dataset.main(["--out", out, "--extend"])
        self.assertEqual(code, 0)
        self.assertIn("1 added, 0 changed", said.getvalue())
        self.assertIn("added    awkward/one_row.csv", said.getvalue())
        self.assertIn("verify: OK", said.getvalue())
        with open(os.path.join(out, "awkward", "one_row.csv"), "a") as fh:
            fh.write("x\n")
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            code = make_dataset.main(["--out", out, "--extend"])
        self.assertEqual(code, 1)
        self.assertIn("NOTHING WRITTEN", said.getvalue())
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(make_dataset.main(["--out", self.folder("none"), "--extend"]), 2)


class MapKeysTest(unittest.TestCase):
    def test_spelling_does_not_matter(self):
        got = verify.map_keys(["entity_id", "f01", "f02", "target"],
                              [" Entity_ID", "F01 ", "f02", "Target ", "operator"])
        self.assertEqual(got, {"entity_id": " Entity_ID", "f01": "F01 ", "f02": "f02", "target": "Target "})

    def test_names_that_differ_by_more_than_spelling_are_given_once(self):
        got = verify.map_keys(["entity_id", "target"], ["Entity", "Measured target"],
                              aliases={"entity_id": "Entity", "target": "Measured target"})
        self.assertEqual(got, {"entity_id": "Entity", "target": "Measured target"})

    def test_one_error_names_everything_that_does_not_map(self):
        with self.assertRaises(KeyError) as caught:
            verify.map_keys(["entity_id", "f01", "f09", "target"], ["entity_id", "F01", "f 01", "value"],
                            aliases={"target": "result"})
        text = str(caught.exception)
        self.assertTrue(text.startswith("the truth's keys do not map"), "readable as it is: %r" % text)
        self.assertIn("no match for f09, target (alias 'result' is not a key of the product)", text)
        self.assertIn("several for f01 ('F01', 'f 01')", text)
        self.assertIn("the product has 'entity_id', 'F01', 'f 01', 'value'", text)

    def test_it_maps_a_generated_file_to_its_truth(self):
        tmp = tempfile.mkdtemp(prefix="tkkit-synth-")
        self.addCleanup(shutil.rmtree, tmp, True)
        truth = generate.make_dataset(tmp, preset="small", seed=3)
        cols = truth["columns"]
        wanted = [cols["key"], cols["group"], cols["category"], cols["target"]] + cols["features"]
        group = truth["groups"]["group_02"]              # mixed case with blanks
        names, _ = verify.read_table(os.path.join(tmp, group["file"]), group["delimiter"])
        mapping = verify.map_keys(wanted, names)
        self.assertEqual(dict((k, v) for k, v in mapping.items()), dict((k, group["header"][k]) for k in wanted))


if __name__ == "__main__":
    unittest.main()
