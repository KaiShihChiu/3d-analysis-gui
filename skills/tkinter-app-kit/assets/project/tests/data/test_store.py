"""A folder is scanned to its deepest csv, loaded into groups, and read by scope and by page; the
huge file is read in a job that reports its progress and stops when asked."""
import os
import unittest

from app.data import scan
from app.data.store import ALL, Store, load_folder
from app.data.table import TARGET, read_table
from app.errors import UserError
from tests.data import fixtures
from tkkit.runtime.jobs import JobManager


def read_job(ctx, path):
    """What a thread job of the application does with one file."""
    return read_table(path, check=ctx.check, progress=lambda fraction, rows: ctx.progress(fraction, str(rows)))


class ScanTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = fixtures.dataset("small")
        cls.truth = fixtures.truth("small")

    def test_finds_every_csv_however_deep(self):
        found = scan.find_csv(self.folder)
        self.assertEqual(found, sorted(self.truth["files"]))
        self.assertIn(self.truth["awkward"]["nested"]["file"], found)
        self.assertEqual(found, sorted(found))
        self.assertFalse(any(p.endswith(".json") for p in found))

    def test_progress_and_stop(self):
        seen = []
        scan.find_csv(self.folder, progress=lambda n, where: seen.append((n, where)))
        self.assertEqual(seen[-1][0] if seen else 0, max(n for n, _ in seen))
        self.assertEqual(max(n for n, _ in seen), len(self.truth["files"]))

        class Stop(Exception):
            pass

        calls = []

        def check():
            calls.append(1)
            if len(calls) == 2:
                raise Stop()

        with self.assertRaises(Stop):
            scan.find_csv(self.folder, check=check)

    def test_a_folder_that_is_not_there(self):
        with self.assertRaises(UserError) as caught:
            scan.find_csv(os.path.join(self.folder, "no-such-folder"))
        self.assertTrue(caught.exception.do)
        with self.assertRaises(UserError):
            scan.find_csv("")

    def test_group_names_are_unique_and_short(self):
        names = scan.group_names(["a/x.csv", "b/x.csv", "b/y.csv", "c/d/z.csv", "x.csv"])
        self.assertEqual(len(set(names.values())), 5)
        self.assertEqual(names["b/y.csv"], "y")
        self.assertEqual(names["c/d/z.csv"], "z")
        self.assertEqual(names["a/x.csv"], "a/x")
        self.assertEqual(names["x.csv"], "x")


class StoreTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = fixtures.dataset("small")
        cls.truth = fixtures.truth("small")
        cls.store = load_folder(cls.folder)

    def test_groups_and_refused_files(self):
        valid = [e for e in self.truth["awkward"].values() if e["valid"]]
        refused = sorted(e["file"] for e in self.truth["awkward"].values() if not e["valid"])
        self.assertEqual(sorted(rel for rel, _ in self.store.refused), refused)
        self.assertEqual(len(self.store), len(self.truth["groups"]) + len(valid))
        for name in self.truth["groups"]:
            self.assertIn(name, self.store.groups())
        for _, err in self.store.refused:
            self.assertIsInstance(err, UserError)
        self.assertEqual(len(set(self.store.groups())), len(self.store))

    def test_rows_by_scope(self):
        cols = self.truth["columns"]
        for name, info in self.truth["groups"].items():
            rows = self.store.rows(name)
            self.assertEqual(len(rows), info["n_rows"])
            self.assertEqual(self.store.n_rows(name), info["n_rows"])
            mapped = fixtures.names(cols["features"] + [cols["target"], cols["group"], cols["category"]],
                                    rows.names, aliases={cols["key"]: "key"})
            self.assertEqual(rows[0][rows.names.index("key")], info["first_id"])
            self.assertEqual(rows[-1][rows.names.index("key")], info["last_id"])
            self.assertEqual(rows[0][rows.names.index(mapped[cols["group"]])], name)
            missing = self.store.missing(name)
            for f in cols["features"]:
                self.assertEqual(missing[mapped[f]], info["missing"][f])
            self.assertEqual(info["n_rows"] - missing[mapped[cols["target"]]], info["n_labelled"])
        every = self.store.rows(ALL)
        self.assertEqual(len(every), sum(t.n_rows for t in self.store.tables.values()))
        self.assertEqual(self.store.n_rows(ALL), len(every))
        self.assertIs(self.store.rows(ALL), every, "the rows of a scope are made once")
        self.assertEqual(len(self.store.rows("no such group")), 0)

    def test_rows_of_every_group_join_in_order(self):
        every = self.store.rows(ALL)
        at = 0
        for name in self.store.groups():
            own = self.store.rows(name)
            if len(own):
                key = own.names.index("key")
                self.assertEqual(every[at][0], name)
                self.assertEqual(every[at][1], own[0][key])
                self.assertEqual(every[at + len(own) - 1][1], own[len(own) - 1][key])
            at += len(own)
        self.assertEqual(at, len(every))
        with self.assertRaises(IndexError):
            every[len(every)]

    def test_a_feature_a_group_does_not_hold_is_missing_there(self):
        huge = self.truth["awkward"]["huge"]
        every = self.store.rows(ALL)
        absent = [f for f in self.store.features if f not in self.store.tables["huge"].features]
        self.assertTrue(absent)
        values = every.numbers(absent[0])
        self.assertEqual(len(values), len(every))
        start = sum(self.store.tables[n].n_rows for n in self.store.groups()[:self.store.groups().index("huge")])
        self.assertTrue(all(v != v for v in values[start:start + huge["n_rows"]]))
        self.assertEqual(self.store.missing(ALL)[absent[0]],
                         sum(t.missing.get(absent[0], t.n_rows) for t in self.store.tables.values()))

    def test_a_page_of_rows(self):
        name = sorted(self.truth["groups"])[0]
        rows = self.store.rows(name)
        page = self.store.page(name, 10, 25)
        self.assertEqual(len(page), 25)
        self.assertEqual(len(page[0]), len(rows[10]))
        for a, b in zip(page[0], rows[10]):
            self.assertTrue(a == b or (a != a and b != b), "a page holds the rows themselves")
        self.assertEqual(len(page[0]), len(rows.names))
        self.assertEqual(len(self.store.page(name, len(rows) - 3, 25)), 3, "the last page is short")
        self.assertEqual(self.store.page(name, len(rows) + 5, 25), [])
        target = rows.names.index(TARGET)
        for j, col_name in enumerate(rows.names):
            column = rows.column(j)
            self.assertEqual(len(column), len(rows))
            a, b = column[12], rows[12][j]
            self.assertTrue(a == b or (a != a and b != b), col_name)
        self.assertGreater(target, 0)

    def test_codes_of_groups_and_categories(self):
        every = self.store.rows(ALL)
        codes, names = every.group_codes()
        self.assertEqual(len(codes), len(every))
        self.assertEqual(names, self.store.groups())
        cats, cat_names = every.category_codes()
        self.assertEqual(len(cats), len(every))
        for i in (0, len(every) // 2, len(every) - 1):
            self.assertEqual(cat_names[cats[i]], every[i][2])
            self.assertEqual(names[codes[i]], every[i][0])

    def test_progress_names_the_files(self):
        seen = []
        load_folder(self.folder, progress=lambda fraction, what: seen.append((fraction, what)))
        fractions = [f for f, _ in seen if f is not None]
        self.assertEqual(fractions, sorted(fractions))
        self.assertEqual(fractions[-1], 1.0)
        self.assertEqual(seen[0][1][0], "scan", "the scan reports first, without a fraction")
        self.assertIsNone(seen[0][0])
        self.assertEqual(seen[-1][1][:3], ("read", len(self.truth["files"]), len(self.truth["files"])))
        self.assertIn("huge", [what[3] for _, what in seen if what[0] == "read"])

    def test_folders_that_cannot_be_loaded(self):
        empty = fixtures.scratch("empty")
        with self.assertRaises(UserError) as caught:
            load_folder(empty)
        self.assertIn("no csv", caught.exception.what)
        only_bad = fixtures.scratch("bad")
        fixtures.write(only_bad, "a.csv", "name,qty\nbolt,3\n")
        fixtures.write(only_bad, "b.csv", "")
        with self.assertRaises(UserError) as caught:
            load_folder(only_bad)
        self.assertIn("None of the 2", caught.exception.what)
        self.assertTrue(caught.exception.do)

    def test_an_empty_store(self):
        store = Store()
        self.assertEqual((len(store), store.groups(), store.n_rows(), len(store.rows(ALL))), (0, [], 0, 0))
        self.assertEqual(store.page(ALL, 0, 10), [])


class HugeFileInAJobTest(unittest.TestCase):
    """The huge file is read off the calling thread, says how far it is, and stops when cancelled.
    Whether the window stays quick meanwhile is measured in tests/ui/test_latency.py."""

    @classmethod
    def setUpClass(cls):
        cls.truth = fixtures.truth("small")
        cls.path = fixtures.path("small", cls.truth["awkward"]["huge"]["file"])

    def setUp(self):
        self.jobs = JobManager(None, workers=2)
        self.addCleanup(self.jobs.shutdown, True)

    def test_read_in_a_thread_job_with_progress(self):
        got, progress = [], []
        job = self.jobs.submit(read_job, self.path, key="load", on_done=got.append,
                               on_progress=lambda fraction, text: progress.append(fraction))
        self.assertEqual(got, [], "submit returns before the file is read")
        self.assertTrue(fixtures.run_jobs(self.jobs, lambda: not job.active), "the read did not end")
        self.assertEqual(job.state, "done", job.error)
        self.assertEqual(got[0].n_rows, self.truth["awkward"]["huge"]["n_rows"])
        self.assertTrue(progress, "a read of several slices reports progress")
        self.assertEqual(progress, sorted(progress))

    def test_cancel_stops_the_read_and_a_newer_read_wins(self):
        got, cancelled = [], []
        first = self.jobs.submit(read_job, self.path, key="load", on_done=lambda t: got.append(("first", t)),
                                 on_cancel=lambda: cancelled.append("first"))
        second = self.jobs.submit(read_job, self.path, key="load", on_done=lambda t: got.append(("second", t)))
        self.assertTrue(fixtures.run_jobs(self.jobs, lambda: not second.active))
        self.assertEqual([who for who, _ in got], ["second"], "the superseded read calls nothing back")
        self.assertTrue(first.superseded)
        self.assertEqual(cancelled, [], "a superseded job was not cancelled by the user")
        third = self.jobs.submit(read_job, self.path, key="load", on_done=lambda t: got.append(("third", t)),
                                 on_cancel=lambda: cancelled.append("third"))
        third.cancel()
        self.assertTrue(fixtures.run_jobs(self.jobs, lambda: self.jobs.idle()))
        self.assertEqual(cancelled, ["third"])
        self.assertEqual([who for who, _ in got], ["second"])


if __name__ == "__main__":
    unittest.main()
