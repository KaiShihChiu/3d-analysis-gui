"""Every form a group's file takes reads to the rows and the missing counts the truth states, and
every awkward file is handled the way the truth says it should be."""
import math
import unittest

from app.data import table as tablemod
from app.data.table import TARGET, read_table
from app.errors import UserError
from tests.data import fixtures


def is_nan(v):
    return v != v


class GroupFormsTest(unittest.TestCase):
    """groups/: canonical, mixed case with blanks and extra columns, semicolons in another order."""

    @classmethod
    def setUpClass(cls):
        cls.truth = fixtures.truth("small")

    def read(self, name):
        info = self.truth["groups"][name]
        return info, read_table(fixtures.path("small", info["file"]), name=name)

    def test_every_form_is_among_the_groups(self):
        variants = set(info["variant"] for info in self.truth["groups"].values())
        self.assertGreaterEqual(len(variants), 3, variants)

    def test_rows_and_names(self):
        cols = self.truth["columns"]
        for name in sorted(self.truth["groups"]):
            with self.subTest(group=name):
                info, t = self.read(name)
                self.assertEqual(t.n_rows, info["n_rows"])
                self.assertEqual(t.rows_read, info["n_rows"])
                self.assertEqual(t.delimiter, info["delimiter"])
                self.assertEqual(t.keys[0], info["first_id"])
                self.assertEqual(t.keys[-1], info["last_id"])
                self.assertEqual(len(set(t.keys)), info["n_rows"])
                self.assertEqual(sorted(t.extra_columns), sorted(info["extra_columns"]))
                mapped = fixtures.names(cols["features"] + [cols["target"]], t.features + [TARGET])
                self.assertEqual(sorted(mapped[f] for f in cols["features"]), t.features)
                for truth_name, ours in mapped.items():
                    self.assertEqual(t.header[ours], info["header"][truth_name])
                    self.assertEqual(len(t.column(ours)), info["n_rows"])
                self.assertEqual(t.header[tablemod.KEY], info["header"][cols["key"]])
                self.assertEqual(sorted(t.category_names), sorted(cols["categories"]))
                self.assertEqual(t.group_values, [name])
                self.assertFalse(t.findings(), "a good file has nothing to report")

    def test_missing_counts(self):
        cols = self.truth["columns"]
        informative = self.truth["relation"]["informative"]
        for name in sorted(self.truth["groups"]):
            with self.subTest(group=name):
                info, t = self.read(name)
                mapped = fixtures.names(cols["features"] + [cols["target"]], t.features + [TARGET])
                for f in cols["features"]:
                    self.assertEqual(t.missing[mapped[f]], info["missing"][f], f)
                    self.assertEqual(sum(1 for v in t.column(mapped[f]) if is_nan(v)), info["missing"][f], f)
                target = t.column(mapped[cols["target"]])
                labelled = [i for i, v in enumerate(target) if not is_nan(v)]
                self.assertEqual(len(labelled), info["n_labelled"])
                self.assertEqual(t.n_rows - t.missing[TARGET], info["n_labelled"])
                complete = [i for i in labelled
                            if not any(is_nan(t.column(mapped[f])[i]) for f in informative)]
                self.assertEqual(len(complete), info["n_complete_labelled"])
                self.assertNotIn(tablemod.MISSING, list(target), "the sentinel is not a value")

    def test_the_relation_holds_in_what_was_read(self):
        """The values are the file's: the truth's relation gives the target back within its noise."""
        rel = self.truth["relation"]
        for name in sorted(self.truth["groups"]):
            with self.subTest(group=name):
                info, t = self.read(name)
                worst = 0.0
                for i in range(t.n_rows):
                    y = t.target[i]
                    xs = [t.columns[f][i] for f in rel["informative"]]
                    if is_nan(y) or any(is_nan(x) for x in xs):
                        continue
                    cat = t.category_names[t.category_codes[i]]
                    model = (rel["intercept"] + info["offset"] + rel["category_effect"][cat]
                             + sum(rel["weights"][f] * x for f, x in zip(rel["informative"], xs)))
                    worst = max(worst, abs(y - model))
                self.assertLess(worst, 6 * rel["noise_sd"])
                self.assertGreater(worst, 0.0)


class AwkwardFilesTest(unittest.TestCase):
    """awkward/: each file is read, or refused in the user's words, as the truth says."""

    @classmethod
    def setUpClass(cls):
        cls.truth = fixtures.truth("small")

    def read(self, entry):
        return read_table(fixtures.path("small", entry["file"]))

    def test_every_awkward_file_has_an_expectation_here(self):
        known = set(n[len("check_"):] for n in dir(self) if n.startswith("check_"))
        self.assertEqual(sorted(set(self.truth["awkward"]) - known), [],
                         "the generator writes awkward files this suite does not look at")

    def test_every_awkward_file(self):
        for name in sorted(self.truth["awkward"]):
            entry = self.truth["awkward"][name]
            with self.subTest(file=entry["file"]):
                if not entry["valid"]:
                    with self.assertRaises(UserError) as caught:
                        self.read(entry)
                    err = caught.exception
                    self.assertTrue(err.what and err.do, "a refusal says what is wrong and what to do")
                    self.assertNotIn("Traceback", str(err))
                    self.assertNotIn("\\", str(err), "no path of this machine in a refusal")
                    getattr(self, "check_" + name)(entry, None, err)
                else:
                    t = self.read(entry)
                    self.assertEqual(t.rows_read, entry["n_rows"])
                    getattr(self, "check_" + name)(entry, t, None)

    def check_empty(self, entry, t, err):
        self.assertIn("empty", err.what)

    def check_header_only(self, entry, t, err):
        self.assertIn("no row", err.what)

    def check_not_a_dataset(self, entry, t, err):
        self.assertIn("not a table", err.what)
        self.assertIn("name, qty, price", err.what, "the refusal shows the header it found")

    def check_one_row(self, entry, t, err):
        self.assertEqual(t.n_rows, 1)

    def check_text_in_feature(self, entry, t, err):
        name = fixtures.names([entry["feature"]], t.features)[entry["feature"]]
        self.assertEqual(t.n_rows, entry["n_rows"], "the other cells of those rows are good: the rows stay")
        self.assertEqual(t.text_cells, {name: (len(entry["text_rows"]), entry["text_rows"])})
        for row in entry["text_rows"]:
            self.assertTrue(is_nan(t.columns[name][row]), "a text cell is a missing value")
        good = [i for i in range(t.n_rows) if i not in entry["text_rows"]]
        self.assertEqual(t.missing[name], sum(1 for i in good if is_nan(t.columns[name][i]))
                         + len(entry["text_rows"]))

    def check_duplicate_keys(self, entry, t, err):
        self.assertEqual(t.duplicates, entry["duplicated"])
        self.assertEqual(t.n_rows, entry["n_unique_keys"])
        self.assertEqual(len(set(t.keys)), entry["n_unique_keys"])
        self.assertEqual(t.duplicate_rows, entry["n_rows"] - entry["n_unique_keys"])
        first = read_table(fixtures.path("small", self.truth["groups"]["group_01"]["file"]))
        for i, key in enumerate(t.keys):
            j = first.keys.index(key)
            for f in t.features:
                a, b = t.columns[f][i], first.columns[f][j]
                self.assertTrue(a == b or (is_nan(a) and is_nan(b)), "the first row of a key is the one kept")

    def check_all_missing_feature(self, entry, t, err):
        name = fixtures.names([entry["feature"]], t.features)[entry["feature"]]
        self.assertEqual(t.no_values, [name])
        self.assertEqual(t.missing[name], entry["n_rows"])
        self.assertTrue(all(is_nan(v) for v in t.columns[name]), "all three spellings are the sentinel")
        self.assertEqual(t.text_cells, {})

    def check_ragged_rows(self, entry, t, err):
        self.assertEqual(t.short_rows, (len(entry["short_rows"]), entry["short_rows"]))
        self.assertEqual(t.long_rows, (len(entry["long_rows"]), entry["long_rows"]))
        self.assertEqual(t.n_rows, entry["n_rows"] - len(entry["short_rows"]) - len(entry["long_rows"]))
        self.assertEqual(t.line_of(entry["short_rows"][0]), entry["short_rows"][0] + 2)

    def check_bom_crlf(self, entry, t, err):
        self.assertEqual(t.n_rows, entry["n_rows"])
        self.assertEqual(t.header[tablemod.KEY], self.truth["columns"]["key"])
        self.assertEqual(t.text_cells, {}, "a CR at a line's end is not text in the last column")
        self.assertFalse(any(k.endswith("\r") for k in t.keys))

    def check_nested(self, entry, t, err):
        self.assertEqual(t.n_rows, entry["n_rows"])

    def check_huge(self, entry, t, err):
        self.assertEqual(t.n_rows, entry["n_rows"])
        self.assertEqual(t.features, sorted(fixtures.names(entry["features"], t.features).values()))
        self.assertEqual(t.missing[TARGET], 0)


class OwnFilesTest(unittest.TestCase):
    """Forms the generator does not write, in files of this suite's own."""

    @classmethod
    def setUpClass(cls):
        cls.folder = fixtures.scratch("table")

    def write(self, name, text):
        return fixtures.write(self.folder, name, text)

    def test_long_headers_and_tabs(self):
        p = self.write("long.csv", "Entity\tGroup name\tKind\tFeature 01 (unit)\tFeature 2 (unit)\tMeasured target\n"
                                   "a\tg\tK1\t1.5\t-999.00\t3\n"
                                   "b\tg\tK2\t2.5\t4\t-999.0\n")
        t = read_table(p)
        self.assertEqual(t.delimiter, "\t")
        self.assertEqual(t.features, ["f01", "f02"])
        self.assertEqual(list(t.columns["f01"]), [1.5, 2.5])
        self.assertTrue(is_nan(t.columns["f02"][0]))
        self.assertEqual(t.missing, {"f01": 0, "f02": 1, TARGET: 1})
        self.assertEqual(t.category_names, ["K1", "K2"])
        self.assertEqual(list(t.category_codes), [0, 1])

    def test_blank_cells_and_not_finite_numbers_are_missing_and_not_text(self):
        p = self.write("blank.csv", "entity_id,f01,target\na,,1\nb, ,2\nc,nan,3\nd,inf,4\ne,5,6\n")
        t = read_table(p)
        self.assertEqual(t.missing["f01"], 4)
        self.assertEqual(t.text_cells, {})
        self.assertTrue(all(math.isfinite(v) or is_nan(v) for v in t.columns["f01"]))

    def test_blank_lines_are_not_rows(self):
        p = self.write("lines.csv", "\nentity_id,f01\n\na,1\n\nb,2\n\n")
        t = read_table(p)
        self.assertEqual((t.n_rows, t.rows_read, t.keys), (2, 2, ["a", "b"]))

    def test_no_target_and_no_category_column(self):
        t = read_table(self.write("bare.csv", "id;f3\nx;1\ny;2\n"))
        self.assertEqual(t.missing[TARGET], 2)
        self.assertEqual(len(t.target), 2)
        self.assertEqual(list(t.category_codes), [0, 0])

    def test_more_rows_than_one_slice(self):
        n = tablemod.CHUNK_ROWS * 3 + 7
        body = "".join("k%d,%d,%s\n" % (i, i, "-999" if i % 5 == 0 else str(i * 0.5)) for i in range(n))
        t = read_table(self.write("slices.csv", "entity_id,f01,target\n" + body))
        self.assertEqual(t.n_rows, n)
        self.assertEqual(t.columns["f01"][n - 1], float(n - 1))
        self.assertEqual(t.missing[TARGET], len(range(0, n, 5)))

    def test_a_repeated_key_in_a_later_slice(self):
        n = tablemod.CHUNK_ROWS + 10
        body = "".join("k%d,%d\n" % (i, i) for i in range(n)) + "k3,99\n"
        t = read_table(self.write("late.csv", "entity_id,f01\n" + body))
        self.assertEqual(t.duplicates, {"k3": 2})
        self.assertEqual(t.n_rows, n)
        self.assertEqual(t.columns["f01"][3], 3.0)

    def test_a_missing_file_is_a_user_error(self):
        with self.assertRaises(UserError):
            read_table(self.folder + "/absent.csv")

    def test_every_row_ragged_is_refused(self):
        with self.assertRaises(UserError) as caught:
            read_table(self.write("allbad.csv", "entity_id,f01,target\na,1\nb,2\n"))
        self.assertIn("wrong number of fields", caught.exception.what)

    def test_check_stops_the_read(self):
        class Stop(Exception):
            pass

        calls = []

        def check():
            calls.append(1)
            if len(calls) > 2:
                raise Stop()

        n = tablemod.CHUNK_ROWS * 6
        p = self.write("stop.csv", "entity_id,f01\n" + "".join("k%d,%d\n" % (i, i) for i in range(n)))
        with self.assertRaises(Stop):
            read_table(p, check=check)
        self.assertEqual(len(calls), 3, "the read stopped at the slice where it was told to")

    def test_role_of(self):
        for header, role in ((" Entity_ID", "key"), ("GROUP ", "group"), ("Kind", "category"),
                             ("Target ", "target"), ("F07 ", "f07"), ("Feature 12 (unit)", "f12"),
                             ("f3", "f03"), ("batch_code", None), ("note", None), ("", None)):
            self.assertEqual(tablemod.role_of(header), role, header)


if __name__ == "__main__":
    unittest.main()
