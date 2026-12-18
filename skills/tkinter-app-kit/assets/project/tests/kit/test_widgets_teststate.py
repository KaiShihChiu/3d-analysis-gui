"""test_state() is read by a harness after every step: one that walks every row makes each step of
a table of a million rows take seconds and its record megabytes (problem P-LAT-10). For every widget:
test_state() is a dict that json can write, costs under 2 ms (5 ms for the table), and does not grow
with what the widget holds."""
import importlib
import inspect
import json
import pkgutil
import statistics
import time
import unittest
from tkinter import ttk

import tkkit.widgets
from tests.kit import _a_helper as h
from tests.kit.test_widgets_jobindicator import FakeJobs
from tkkit.widgets import searchlist as searchlist_mod
from tkkit.widgets import toast as toast_mod
from tkkit.widgets import virtualtable as table_mod
from tkkit.widgets.card import Card
from tkkit.widgets.contextbar import ContextBar, Field
from tkkit.widgets.emptystate import EmptyState
from tkkit.widgets.fixedlabel import FixedLabel
from tkkit.widgets.formrow import FormRow
from tkkit.widgets.jobindicator import JobIndicator, JobPopover
from tkkit.widgets.progressslot import ProgressSlot
from tkkit.widgets.scrollframe import ScrollFrame
from tkkit.widgets.searchlist import SearchList
from tkkit.widgets.segmented import Segmented
from tkkit.widgets.slot import Slot
from tkkit.widgets.splitter import Splitter
from tkkit.widgets.statusbar import StatusBar
from tkkit.widgets.toast import Toast
from tkkit.core import batch
from tkkit.core.batch import BatchResult
from tkkit.plot._num import numpy_or_none
from tkkit.widgets.batchtable import BatchTable
from tkkit.widgets.imageview import ImageView
from tkkit.widgets.stepbar import StepBar, StepPane
from tkkit.widgets.tooltip import Tooltip
from tkkit.widgets.virtualtable import Column, VirtualTable

MILLION = 1000000
CALLS = 20
LIMIT_MS = 2.0
TABLE_LIMIT_MS = 5.0
LONG = "A long text that no slot of a narrow bar can hold whole, with its numbers 12,345 at the end"

# every class of tkkit.widgets that has test_state, and the test here that measures it
COVERED = {"Card": "test_card", "Slot": "test_slot", "FixedLabel": "test_fixed_label",
           "Segmented": "test_segmented", "VirtualTable": "test_table_of_a_million_rows_all_selected",
           "SearchList": "test_search_list_of_five_thousand_items", "StatusBar": "test_status_bar",
           "Toast": "test_toast", "JobIndicator": "test_job_indicator_with_two_hundred_jobs",
           "JobPopover": "test_job_popover_with_two_hundred_jobs", "ContextBar": "test_context_bar",
           "Splitter": "test_splitter", "FormRow": "test_form_row", "ProgressSlot": "test_progress_slot",
           "EmptyState": "test_empty_state", "ScrollFrame": "test_scroll_frame", "Tooltip": "test_tooltip",
           "StepBar": "test_step_bar", "StepPane": "test_step_pane",
           "ImageView": "test_image_view_of_four_million_pixels_and_5000_points",
           "BatchTable": "test_batch_table_of_20000_items"}


class ManyRows(object):
    """A row source of `n` rows that holds none of them."""

    def __init__(self, n):
        self._n = n

    def __len__(self):
        return self._n

    def __getitem__(self, i):
        return (i, "name %07d" % i, i * 0.5)


def columns():
    return [Column("n", "N", 8, anchor="e"), Column("name", "Name", 16), Column("value", "Value", 10, anchor="e")]


class TestStateCase(h.KitCase):
    SIZE = (1000, 700)

    def measure(self, widget, what, limit_ms=LIMIT_MS):
        """The widget's state, checked: a dict, written by json, the median of CALLS calls within
        the limit. Returns (state, length of its json text)."""
        state = widget.test_state()
        self.assertIsInstance(state, dict, what)
        try:
            text = json.dumps(state)
        except (TypeError, ValueError) as exc:
            self.fail("test_state() of %s is not json: %s" % (what, exc))
        times = []
        for _ in range(CALLS):
            t0 = time.perf_counter()
            widget.test_state()
            times.append((time.perf_counter() - t0) * 1000.0)
        h.budget(self, statistics.median(times), limit_ms, "test_state() of %s, median of %d" % (what, CALLS))
        return state, len(text)


class CheapStateTests(TestStateCase):

    # ------------------------------------------------------------------ the two that hold rows

    def table(self, n):
        frame = ttk.Frame(self.root)
        frame.pack(fill="both", expand=True)
        t = VirtualTable(frame, columns(), variant="selectable", height_rows=12)
        t.grid(row=0, column=0, sticky="nw")
        t.set_rows(ManyRows(n))
        self.settle()
        t.select_all()
        self.settle()
        return t

    def test_table_of_a_million_rows_all_selected(self):
        t = self.table(MILLION)
        t0 = time.perf_counter()
        st = t.test_state()
        first_ms = (time.perf_counter() - t0) * 1000.0
        self.assertEqual((st["total"], st["shown"], st["selection_count"]), (MILLION, MILLION, MILLION))
        self.assertEqual(st["selection"], list(range(table_mod.SELECTION_SHOWN)),
                         "the first selected rows, not a list of a million")
        self.assertLessEqual(len(st["visible"]), 13, "the rows on screen")
        h.budget(self, first_ms, 50.0, "the first test_state() of a table of 1,000,000 selected rows")
        self.measure(t, "a table of 1,000,000 rows, all selected", TABLE_LIMIT_MS)

    def test_the_tables_state_is_as_long_for_a_hundred_rows_as_for_a_million(self):
        small = len(json.dumps(self.table(100).test_state()))
        big = len(json.dumps(self.table(MILLION).test_state()))
        self.assertLess(big, 2 * small, "%d characters for 100 rows, %d for 1,000,000" % (small, big))
        self.assertLess(big, 20000)

    def test_a_selection_by_hand_is_whole_when_small_and_capped_when_large(self):
        t = self.table(MILLION)
        t.select([7, 3, 500000])
        st = t.test_state()
        self.assertEqual((st["selection"], st["selection_count"]), ([3, 7, 500000], 3))
        t.select(range(0, 5000, 5))
        st = t.test_state()
        self.assertEqual(st["selection_count"], 1000)
        self.assertEqual(len(st["selection"]), table_mod.SELECTION_SHOWN)
        self.assertEqual(st["selection"], sorted(st["selection"]))
        self.assertTrue(all(r % 5 == 0 and 0 <= r < 5000 for r in st["selection"]))
        self.assertEqual(len(t.selection()), 1000, "the whole selection is a method of its own")
        t.clear_selection()
        st = t.test_state()
        self.assertEqual((st["selection"], st["selection_count"]), ([], 0))

    def search_list(self, n):
        frame = ttk.Frame(self.root)
        frame.pack(fill="both", expand=True)
        s = SearchList(frame, variant="checkable", height_rows=12, width_chars=28)
        s.grid(row=0, column=0, sticky="nw")
        s.set_items([("k%05d" % i, "Item %05d" % i) for i in range(n)])
        s.set_checked(["k%05d" % i for i in range(n)])
        self.settle()
        return s

    def test_search_list_of_five_thousand_items(self):
        s = self.search_list(5000)
        st, _size = self.measure(s, "a list of 5,000 items, all checked")
        cap = searchlist_mod.STATE_SHOWN
        self.assertEqual((st["total"], st["visible_count"], st["checked_count"]), (5000, 5000, 5000))
        self.assertEqual(st["visible"], ["k%05d" % i for i in range(cap)], "the first keys shown")
        self.assertEqual(len(st["texts"]), cap)
        self.assertTrue(st["texts"][0].endswith("Item 00000"))
        self.assertEqual(len(st["checked"]), cap)
        self.assertEqual(st["checked"], sorted(st["checked"]), "in the items' order")
        self.assertEqual((len(s.visible_keys()), len(s.checked())), (5000, 5000),
                         "the whole lists are methods of their own")

    def test_the_lists_state_is_as_long_for_a_hundred_items_as_for_five_thousand(self):
        small = len(json.dumps(self.search_list(100).test_state()))
        big = len(json.dumps(self.search_list(5000).test_state()))
        self.assertLess(big, 2 * small, "%d characters for 100 items, %d for 5,000" % (small, big))

    def test_the_lists_counts_follow_the_filter_and_the_checks(self):
        s = self.search_list(300)
        s.set_filter("Item 0029")
        st = s.test_state()
        self.assertEqual((st["visible_count"], st["visible"]), (10, ["k%05d" % i for i in range(290, 300)]))
        self.assertEqual(st["checked_count"], 300, "the filter does not uncheck")
        s.set_checked(["k00002", "k00001"])
        st = s.test_state()
        self.assertEqual((st["checked"], st["checked_count"]), (["k00001", "k00002"], 2))
        s.set_items([("a", "A")])
        st = s.test_state()
        self.assertEqual((st["visible_count"], st["checked_count"], st["checked"]), (0, 0, []),
                         "the filter still stands; the checked keys went with their items")

    # ------------------------------------------------------------------ the jobs

    def test_job_indicator_with_two_hundred_jobs(self):
        jobs = FakeJobs()
        ind = JobIndicator(self.root, jobs)
        ind.pack(anchor="w")
        jobs.set_count(200)
        ind.refresh()
        self.settle()
        st, size = self.measure(ind, "a job indicator with 200 jobs")
        self.assertEqual(st["active"], 200)
        self.assertLess(size, 400)

    def test_job_popover_with_two_hundred_jobs(self):
        jobs = FakeJobs()
        content = ttk.Frame(self.root)
        content.pack(fill="both", expand=True)
        pop = JobPopover(self.root, jobs, bottom_offset=lambda: 30, rows=6)
        jobs.set_count(200)
        pop.show()
        pop.refresh()
        self.settle()
        st, _size = self.measure(pop, "a job popover with 200 jobs")
        self.assertEqual(len(st["rows"]), 6, "the rows it has room for, not one per job")
        pop.hide()

    def test_status_bar(self):
        jobs = FakeJobs()
        bar = StatusBar(self.root, jobs, on_jobs=lambda: None, on_details=lambda title, lines: None)
        bar.pack(fill="x", side="bottom")
        jobs.set_count(200)
        bar.set_message(LONG, kind="error", details=["line %d" % i for i in range(5000)], title="Details")
        before = toast_mod.set_lifetimes(600000, 600000)
        self.addCleanup(toast_mod.set_lifetimes, *before)
        bar.note("2 results saved", kind="ok", action_text="Open", action=lambda: None)
        bar.indicator.refresh()
        self.settle()
        st, size = self.measure(bar, "a status bar with 200 jobs and 5,000 lines of details")
        self.assertEqual(st["jobs"]["active"], 200)
        self.assertEqual(st["details"], 5000, "a count, not the lines")
        self.assertLess(size, 2000)

    # ------------------------------------------------------------------ the others

    def test_card(self):
        card = Card(self.root, LONG)
        card.pack(fill="x")
        ttk.Label(card.body, text="a value of the section").grid(row=0, column=0)
        card.busy("Loading")
        card.notice(LONG, kind="warn")
        self.settle()
        self.measure(card, "a card, busy, with a notice")

    def test_slot(self):
        slot = Slot(self.root, lines=1, width_chars=30)
        slot.pack(anchor="w")
        slot.show(LONG, kind="warn")
        self.settle()
        self.measure(slot, "a slot")

    def test_fixed_label(self):
        label = FixedLabel(self.root, 20, text=LONG)
        label.pack(anchor="w")
        self.settle()
        self.measure(label, "a fixed label")

    def test_segmented(self):
        seg = Segmented(self.root, [("v%d" % i, "Page %d" % i) for i in range(12)])
        seg.pack(fill="x")
        self.settle()
        self.measure(seg, "a segmented control of 12")

    def test_step_bar(self):
        keys = [("s%d" % i, "Step %d %s" % (i, LONG)) for i in range(12)]
        bar = StepBar(self.root, keys)
        bar.pack(anchor="w")
        bar.set_step_state("s3", "disabled", LONG)
        self.settle()
        self.measure(bar, "a step bar of 12 steps")

    def test_step_pane(self):
        keys = [("s%d" % i, "Step %d" % i) for i in range(12)]
        pane = StepPane(self.root, keys)
        pane.pack(anchor="w")
        for key, _label in keys:
            pane.set_summary(key, LONG)
        self.settle()
        self.measure(pane, "a step pane of 12 steps")

    def test_image_view_of_four_million_pixels_and_5000_points(self):
        if numpy_or_none() is None:
            self.skipTest("numpy is not installed: the sample is a 160 x 160 list (see the pure tests)")
        import numpy
        view = ImageView(self.root, variant="profiles")
        view.pack(anchor="w")
        view.set_image(numpy.random.RandomState(0).rand(2000, 2000).astype(numpy.float32))
        view.set_points([(float(i % 2000), float((i * 7) % 2000)) for i in range(5000)])
        self.settle()
        state, size = self.measure(view, "an image view of 2,000 x 2,000 with 5,000 points")
        self.assertLess(size, 2000, "the state does not list the points")

    def test_batch_table_of_20000_items(self):
        result = BatchResult()
        for i in range(20000):
            result.add("item %d %s" % (i, LONG[:20]), batch.DONE if i % 5 else batch.REFUSED, LONG[:30],
                       {"n": i}, [("sub", "why")] if i % 3 == 0 else None)
        t = BatchTable(self.root)
        t.pack(anchor="w")
        t.set_result(result, 3.0)
        t.choose("item 0 " + LONG[:20])
        self.settle()
        state, size = self.measure(t, "a batch table of 20,000 items", TABLE_LIMIT_MS)
        self.assertLess(size, 6000)

    def test_toast(self):
        slot = Slot(self.root, lines=1, width_chars=30)
        slot.pack(anchor="w")
        toast = Toast(slot)
        toast.show(LONG, "info", "Open", lambda: None, ms=600000)
        self.settle()
        self.measure(toast, "a toast")
        toast.destroy()

    def test_context_bar(self):
        bar = ContextBar(self.root, [Field("dataset", "Dataset", width_chars=26),
                                     Field("group", "Group", width_chars=14),
                                     ("find", "Find", "text", 12)], hint=LONG)
        bar.pack(fill="x")
        bar.set_options("dataset", [(i, "Run %d" % i) for i in range(2000)])
        bar.set("dataset", 1999)
        bar.set_options("group", ["A", "B", LONG])
        bar.set("group", LONG)
        self.settle()
        st, size = self.measure(bar, "a context bar with a choice of 2,000")
        self.assertEqual(st["values"]["dataset"], 1999)
        self.assertLess(size, 2000, "the chosen labels, not the options")

    def test_splitter(self):
        split = Splitter(self.root, orient="horizontal", default=(0.3, 0.6))
        split.pack(fill="both", expand=True)
        for _ in range(3):
            split.add(ttk.Frame(split), weight=1)
        self.settle()
        self.measure(split, "a splitter of three panes")

    def test_form_row(self):
        row = FormRow(self.root, "Name")
        row.pack(anchor="w")
        row.set_message(LONG)
        self.settle()
        self.measure(row, "a form row with a message")

    def test_progress_slot(self):
        slot = ProgressSlot(self.root)
        slot.pack(anchor="w")
        slot.start("Loading")
        slot.set(0.4)
        self.settle()
        self.measure(slot, "a progress slot")
        slot.stop()

    def test_empty_state(self):
        panel = ttk.Frame(self.root)
        panel.pack(fill="both", expand=True)
        ttk.Label(panel, text="rows").grid(row=0, column=0)
        empty = EmptyState(panel, text="No files yet", detail=LONG)
        empty.show()
        self.settle()
        self.measure(empty, "an empty state")

    def test_scroll_frame(self):
        frame = ScrollFrame(self.root, height=200)
        frame.pack(fill="x")
        for i in range(300):
            ttk.Label(frame.inner, text="line %d" % i).grid(row=i, column=0, sticky="w")
        self.settle()
        _st, size = self.measure(frame, "a scroll frame of 300 lines")
        self.assertLess(size, 1000)

    def test_tooltip(self):
        label = ttk.Label(self.root, text="hover")
        label.pack()
        tip = Tooltip(label, LONG)
        self.settle()
        self.measure(tip, "a tooltip")
        tip.destroy()


class EveryWidgetIsMeasuredTests(unittest.TestCase):
    def test_every_class_with_test_state_has_its_test_here(self):
        found = set()
        for info in pkgutil.iter_modules(tkkit.widgets.__path__):
            module = importlib.import_module("tkkit.widgets." + info.name)
            for name, cls in inspect.getmembers(module, inspect.isclass):
                if (cls.__module__ == module.__name__ and not name.startswith("_")
                        and "test_state" in vars(cls)):
                    found.add(name)
        self.assertEqual(sorted(found - set(COVERED)), [],
                         "a widget with test_state() that no test here measures: add it to COVERED")
        for name, method in sorted(COVERED.items()):
            self.assertTrue(hasattr(CheapStateTests, method), "%s: no test %s" % (name, method))


if __name__ == "__main__":
    unittest.main()
