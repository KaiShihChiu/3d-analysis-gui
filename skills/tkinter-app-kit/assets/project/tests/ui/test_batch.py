# tkkit-example: file
"""The Batch tab: a simulated batch as a background job, Cancel that keeps what was done, the refused
items run again, and a table that stays the same size for 24 items and for 3,000.

Every window here is the real application on an unseen root (tests/ui/support.py)."""
import time

from app.ui import words
from app.ui.jobs import batching
from tests.ui import support
from tkkit.core import batch
from tkkit.testing import harness
from tkkit.testing.layout import LayoutProbe, assert_rows_visible, rows_visible

SUMMARY_24 = "24 items: 18 done, 3 refused, 3 already holds; 18 sub-items skipped"


class BatchTabTest(support.AppCase):

    def open_tab(self, **kw):
        shell = self.open_app(**kw)
        shell.select("batch")
        self.settle(shell)
        return shell, shell.tab("batch")

    def run_to_the_end(self, shell, tab, **kw):
        tab.test_action("run", pause_ms=0, **kw)
        self.wait(shell, lambda: tab.test_state()["run"] in ("done", "cancelled", "error"), what="the batch")
        self.settle(shell)
        return tab.test_state()

    def test_it_is_the_fourth_tab_and_starts_ready_and_empty(self):
        shell, tab = self.open_tab()
        self.assertEqual(shell.names()[-1], "batch")
        st = tab.test_state()
        self.assertEqual((st["run"], st["panel"], st["items"]), ("idle", "empty", 0))
        self.assertEqual(st["message"], words.EMPTY_BATCH)
        self.assertTrue(st["run_enabled"])
        self.assertFalse(st["cancel_enabled"])
        self.assertIn("24 items will run", st["readiness_text"][0])

    def test_a_run_gives_every_end_of_every_item_and_the_summary_says_them(self):
        shell, tab = self.open_tab()
        st = self.run_to_the_end(shell, tab)
        self.assertEqual(st["run"], "done")
        self.assertTrue(st["summary"].startswith(SUMMARY_24), st["summary"])
        self.assertEqual(dict(st["counts"]), {batch.DONE: 18, batch.REFUSED: 3, batch.CANCELLED: 0, batch.HELD: 3})
        self.assertEqual(st["items"], 24)
        self.assertTrue(st["rerun_enabled"])
        self.assertEqual(st["summary_kind"], "info")
        rows = tab.panel.table.table.test_state()["visible"]
        self.assertEqual({r[1] for r in rows}, {"done", "refused", "already holds"})

    def test_the_simulation_is_the_same_every_time(self):
        names = batching.item_names(24)
        self.assertEqual([batching.outcome_of(n) for n in names[:8]],
                         ["done", "done", "done", "refused", "done", "already holds", "done", "done"])
        with self.assertRaises(Exception) as ctx:
            batching.item_names("many")
        self.assertIn("whole number", str(ctx.exception))

    def test_running_shows_progress_and_cancel_keeps_what_was_not_started_as_cancelled(self):
        shell, tab = self.open_tab()
        tab.test_action("run", hold=True)
        self.wait(shell, lambda: tab.test_state()["run"] == "running", what="the run")
        st = tab.test_state()
        self.assertEqual((st["panel"], st["run_enabled"], st["cancel_enabled"]), ("busy", False, True))
        self.assertEqual(st["message"], words.BATCH_RUNNING)
        tab.test_action("cancel")
        self.wait(shell, lambda: tab.test_state()["run"] == "cancelled", what="the cancel")
        self.settle(shell)
        st = tab.test_state()
        self.assertEqual((st["panel"], st["items"]), ("loaded", 24))
        self.assertEqual(dict(st["counts"])[batch.CANCELLED], 24, "nothing was started: every item says so")
        self.assertEqual(st["summary_kind"], "info")
        self.assertTrue(st["run_enabled"])
        self.assertFalse(st["cancel_enabled"])

    def test_cancel_in_the_middle_keeps_the_items_that_were_done(self):
        shell, tab = self.open_tab()
        tab.test_action("set", items="300")
        tab.test_action("run", pause_ms=10)
        self.wait(shell, lambda: tab.test_state()["progress"] not in ("", None), what="some progress")
        tab.test_action("cancel")
        self.wait(shell, lambda: tab.test_state()["run"] == "cancelled", what="the cancel")
        self.settle(shell)
        st = tab.test_state()
        counts = dict(st["counts"])
        self.assertEqual(st["items"], 300)
        self.assertGreater(counts[batch.CANCELLED], 0)
        self.assertGreater(counts[batch.DONE] + counts[batch.REFUSED] + counts[batch.HELD], 0,
                           "what ran before the cancel stays in the table")

    def test_an_item_chosen_shows_what_it_skipped_and_a_double_click_opens_it(self):
        shell, tab = self.open_tab()
        self.run_to_the_end(shell, tab)
        tab.test_action("choose", name="wafer-01")
        self.settle(shell)
        st = tab.test_state()
        self.assertEqual(st["chosen"], "wafer-01")
        self.assertEqual(len(st["detail"]), 3)
        self.assertEqual(st["detail"][0], ("point 1", "outside the image"))
        self.assertTrue(st["caption"].startswith("wafer-01: skipped 3 sub-items"))
        tab.test_action("open", name="wafer-04")
        self.assertEqual(tab.test_state()["opened"], "wafer-04")
        self.assertIn("wafer-04", shell.status_bar.test_state()["message"])

    def test_the_refused_run_again_replace_their_rows_and_nothing_else(self):
        shell, tab = self.open_tab()
        self.run_to_the_end(shell, tab)
        before = [(it.name, it.state) for it in tab.panel.table.result.items]
        tab.test_action("rerun")
        self.wait(shell, lambda: tab.test_state()["run"] == "done" and tab.test_state()["refused"] == 0,
                  what="the second run")
        self.settle(shell)
        st = tab.test_state()
        self.assertTrue(st["summary"].startswith("24 items: 21 done, 3 already holds; 21 sub-items skipped"), st["summary"])
        self.assertEqual(st["items"], 24)
        self.assertEqual(st["summary_kind"], "info")
        self.assertFalse(st["rerun_enabled"])
        after = [(it.name, it.state) for it in tab.panel.table.result.items]
        changed = [(a[0], a[1], b[1]) for a, b in zip(before, after) if a != b]
        self.assertEqual(changed, [("wafer-04", "refused", "done"), ("wafer-11", "refused", "done"),
                                   ("wafer-18", "refused", "done")])

    def test_a_number_that_cannot_run_is_said_before_run_and_run_stays_off(self):
        shell, tab = self.open_tab()
        for text, said in (("0", "nothing to run"), ("many", "whole number"), ("99999", "too many")):
            tab.test_action("set", items=text)
            self.settle(shell)
            st = tab.test_state()
            self.assertFalse(st["ready"], text)
            self.assertFalse(st["run_enabled"], text)
            self.assertIn(said, st["readiness_text"][0], text)
        tab.test_action("set", items="24")
        self.assertTrue(tab.test_state()["run_enabled"])

    def test_a_failed_batch_is_an_error_where_the_table_would_be(self):
        shell, tab = self.open_tab()
        st = self.run_to_the_end(shell, tab, fail=True)
        self.assertEqual((st["run"], st["panel"], st["items"]), ("error", "error", 0))
        self.assertTrue(st["message"].startswith("The workspace cannot be written"))
        self.assertEqual(st["summary_kind"], "error")
        self.assertTrue(st["run_enabled"], "the person may run again")

    def test_a_hidden_tab_does_not_draw_and_a_run_ends_while_it_is_hidden(self):
        shell, tab = self.open_tab()
        tab.test_action("run", hold=True)
        self.wait(shell, lambda: tab.test_state()["run"] == "running", what="the run")
        shell.select("data")
        harness.pump(shell.root, support.SETTLE_MS)
        draws = tab.draw_count
        tab.test_action("release")
        self.wait(shell, lambda: tab.test_state()["run"] == "done", what="the end of the run")
        self.assertEqual(tab.draw_count, draws, "a hidden tab drew")
        shell.select("batch")
        self.settle(shell)
        self.assertEqual(tab.test_state()["panel"], "loaded")
        self.assertTrue(tab.test_state()["summary"].startswith(SUMMARY_24))

    def test_closing_while_a_batch_runs_leaves_no_job(self):
        shell, tab = self.open_tab()
        tab.test_action("run", hold=True)
        self.wait(shell, lambda: tab.test_state()["run"] == "running", what="the run")
        jobs = shell.jobs
        shell.close()
        jobs.shutdown(wait=True)
        self.assertEqual(jobs.active_jobs(), [])

    def test_the_box_of_nothing_moves_from_empty_to_3000_items(self):
        shell, tab = self.open_tab()
        probe = LayoutProbe(shell.root)
        widgets = tab.probe_widgets()
        probe.record("empty", widgets)
        tab.test_action("run", hold=True)
        self.wait(shell, lambda: tab.test_state()["run"] == "running", what="the run")
        probe.record("running", widgets)
        tab.test_action("release")
        self.wait(shell, lambda: tab.test_state()["run"] == "done", what="the run")
        self.settle(shell)
        probe.record("24 items", widgets)
        tab.test_action("choose", name="wafer-01")
        self.settle(shell)
        probe.record("chosen", widgets)
        tab.test_action("set", items="3000")
        t0 = time.perf_counter()
        self.run_to_the_end(shell, tab)
        self.assertEqual(tab.test_state()["items"], 3000)
        probe.record("3000 items", widgets)
        self.run_to_the_end(shell, tab, fail=True)
        probe.record("error", widgets)
        probe.assert_stable(self)
        self.assertLess(time.perf_counter() - t0, 60.0)


@support.per_case("check_walk", "The batch states of the walk have the same geometry")
class BatchLayoutTest(support.AppCase):

    def check_walk(self, size, dpi):
        shell = self.open_app(size, dpi)
        probe = LayoutProbe(shell.root)
        steps = [s for s in support.walk_steps.STEPS if s.get("tab") == "batch" or s.get("call") is not None
                 and getattr(s["call"], "__name__", "").startswith("batch.")]
        self.assertGreaterEqual(len([s for s in steps if s.get("state")]), 8)
        for tab, state in support.tour(self, shell, steps):
            tab_obj = shell.tab(tab)
            self.assertEqual(tab, "batch")
            probe.record(state, tab_obj.probe_widgets())
        probe.assert_stable(self)


class BatchRowsTest(support.AppCase):
    """The incident: the items table showed 0 of 3000 rows at 1280 x 775 while every no-cut and
    no-shift test passed. The main object of the tab shows its floor of rows in every window."""

    def check_rows(self, size, dpi, floor):
        shell = self.open_app(size, dpi)
        shell.select("batch")
        self.settle(shell)
        tab = shell.tab("batch")
        tab.test_action("set", items="3000")
        tab.test_action("run", pause_ms=0)
        self.wait(shell, lambda: tab.test_state()["run"] == "done", what="the batch")
        self.settle(shell)
        self.assertEqual(tab.test_state()["items"], 3000)
        table = tab.panel.table
        shown = assert_rows_visible(self, table, floor, "the items table at %dx%d, %d dpi" % (size + (dpi,)))
        body = table.table.body
        self.assertLessEqual(body.winfo_rooty() + body.winfo_height(), table.caption.winfo_rooty() + 1,
                             "the items lie over the sub-item caption")
        self.assertFalse(table.table.test_state()["hsb_mapped"])
        line = table.summary.text
        mapped = [w for w in support.walk.window_texts(shell.root) if w == line]
        self.assertEqual(len(mapped), 1, "the summary line is said once: %r" % (line,))
        self.assertEqual(table.test_state()["summary_kind"], "info")
        self.assertGreaterEqual(table.detail.test_state()["body_size"][1] // table.detail.row_h, 2)
        print("batch rows visible at %dx%d, %d dpi: %d of %d" % (size + (dpi, shown, rows_visible(table)[1])))

    def test_at_1280_x_775_eight_rows_at_the_least(self):
        for dpi in support.DPIS:
            self.check_rows((1280, 775), dpi, 8)

    def test_at_1920_x_1080_twelve_rows_at_the_least(self):
        for dpi in support.DPIS:
            self.check_rows((1920, 1080), dpi, 12)


class WalkShowsNoPrivatePathTest(support.AppCase):
    def test_no_text_or_state_of_the_walk_holds_a_path_of_the_machines_user(self):
        shell = self.open_app((1280, 775), 100)
        found = []
        for tab, state in support.tour(self, shell):
            for text in support.walk.private_paths(shell, shell.root):
                found.append("%s / %s: %s" % (tab, state, text))
        self.assertEqual(found, [])

    def test_the_scan_finds_a_path_when_one_is_shown(self):
        from tkinter import ttk
        shell = self.open_app((1280, 775), 100)
        label = ttk.Label(shell.root, text="The folder C:" + chr(92) + "Users" + chr(92) + "someone does not exist")
        label.place(x=0, y=0)
        self.assertEqual(len(support.walk.private_paths(shell, shell.root)), 1)
        label.destroy()
