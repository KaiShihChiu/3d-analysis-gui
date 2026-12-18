"""tkkit.core.batch: items run one after another, each ending in a state with a reason; one failure
does not stop the rest; totals and rendering. Pure Python; no window."""
import pickle
import unittest

from tkkit.core import batch
from tkkit.core.batch import AlreadyHolds, BatchResult, Refused, run_batch


def work(name):
    if name == "held":
        raise AlreadyHolds("the output is already in the workspace")
    if name == "bad":
        raise Refused("the file has no header row")
    if name == "crash":
        raise KeyError("col")
    if name == "plain":
        return None
    return {"numbers": {"points": 10, "area": 2.5}, "skipped": [("site 3", "outside the image")]}


class RunBatchTest(unittest.TestCase):
    def test_one_failure_does_not_stop_the_rest(self):
        r = run_batch(["a", "bad", "crash", "held", "plain", "b"], work)
        self.assertEqual([i.state for i in r.items],
                         ["done", "refused", "refused", "already holds", "done", "done"])
        self.assertEqual(r.items[1].reason, "the file has no header row")
        self.assertTrue(r.items[2].reason.startswith("failed: KeyError"))
        self.assertIn("Traceback", r.items[2].detail)
        self.assertFalse(r.ok)

    def test_cancel_marks_what_was_not_started(self):
        seen = []
        r = run_batch(["a", "b", "c"], work, cancelled=lambda: len(seen) >= 1,
                      progress=lambda i, n, name: seen.append(name))
        self.assertEqual([i.state for i in r.items], ["done", "cancelled", "cancelled"])
        self.assertIn("cancelled", r.items[1].reason)
        self.assertEqual(r.counts()["cancelled"], 2)

    def test_progress_is_told_after_each_item(self):
        calls = []
        run_batch(["a", "bad"], work, progress=lambda i, n, name: calls.append((i, n, name)))
        self.assertEqual(calls, [(1, 2, "a"), (2, 2, "bad")])

    def test_a_keyboard_interrupt_is_not_swallowed(self):
        def stop(name):
            raise KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):
            run_batch(["a"], stop)


class ResultTest(unittest.TestCase):
    def setUp(self):
        self.r = run_batch(["a", "b", "bad", "held"], work)

    def test_counts_totals_and_skipped(self):
        self.assertEqual(self.r.counts(), {"done": 2, "refused": 1, "cancelled": 0, "already holds": 1})
        self.assertEqual(self.r.totals(), {"points": 20, "area": 5.0})
        self.assertEqual(self.r.skipped_count(), 2)

    def test_an_all_held_batch_is_ok_and_an_empty_one_says_so(self):
        r = run_batch(["held"], work)
        self.assertTrue(r.ok)
        self.assertIn("Nothing to do", BatchResult().summary())

    def test_summary_hides_nothing(self):
        s = self.r.summary()
        self.assertIn("2 done", s)
        self.assertIn("1 refused", s)
        self.assertIn("1 already holds", s)
        self.assertIn("2 sub-items skipped", s)

    def test_rows_have_the_columns_and_the_skipped_under_their_item(self):
        rows = self.r.rows()
        self.assertTrue(all(len(x) == len(self.r.columns()) for x in rows))
        self.assertEqual(rows[0][:2], ("a", "done"))
        self.assertEqual(rows[1][:3], ("    site 3", "skipped", "outside the image"))
        self.assertEqual(rows[-1][0], "Total of the done items")
        self.assertEqual(len(self.r.row_states()), len(rows))
        self.assertEqual(len(self.r.rows(with_skipped=False)), len(self.r.items) + 1)

    def test_text_shows_every_item_with_its_reason(self):
        t = self.r.text()
        for word in ("the file has no header row", "already in the workspace", "outside the image", "points 20"):
            self.assertIn(word, t)

    def test_numbers_read_as_a_person_would(self):
        self.assertEqual(batch.format_number(12345), "12,345")
        self.assertEqual(batch.format_number(0.123456), "0.1235")
        self.assertEqual(batch.format_number(3.0), "3")

    def test_a_result_pickles_for_a_process_job(self):
        again = pickle.loads(pickle.dumps(self.r))
        self.assertEqual(again.rows(), self.r.rows())

    def test_a_bad_state_is_refused(self):
        with self.assertRaises(ValueError):
            BatchResult().add("x", "finished")


if __name__ == "__main__":
    unittest.main()
