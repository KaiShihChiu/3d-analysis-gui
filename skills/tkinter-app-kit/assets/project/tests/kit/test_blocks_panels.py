"""The five panels: the box of every probe widget is the same empty, busy, loaded (realistic and
extreme data), in error and empty again, at two scales and two window sizes; and what each does."""
import json
import time
import tkinter as tk
import unittest
from tkinter import ttk

from tests.kit import _a_helper as h
from tkkit import theme
from tkkit.blocks import panels
from tkkit.blocks.panels import (ChartPanel, FilterTablePanel, FormRunPanel, MasterDetailPanel,
                                 Panel, ResultPages, count_words, fold_lines)
from tkkit.plot import ScatterChart, Series
from tkkit.runtime.debounce import Debouncer
from tkkit.widgets.virtualtable import Column

LONG = ("A text far longer than any label, line or column of a panel has room for, so that it must "
        "be cut somewhere and can never be allowed to widen what holds it. ") * 3
COLUMNS = (("name", "Name", 24), ("value", "Value", 10, "e"), ("note", "Note", 30))
FIELDS = (("name", "Name"), ("unit", "Unit", "combo", ("nm", "um")), ("keep", "Keep empty rows", "check"),
          {"key": "path", "label": "A label much longer than its column", "value": "start"})
PAGES = (("summary", "Summary"), ("fit", "Fit"), ("groups", "Residuals by group"),
         ("long", "A page with quite a long title"), ("table", "Table"))


def columns():
    return [Column(*c) for c in COLUMNS]


def after_ids(root):
    return set(root.tk.splitlist(root.tk.call("after", "info")))


class FakeChart(tk.Canvas):
    """A chart that says empty and error itself, as the charts of tkkit.plot do."""

    def __init__(self, parent, **kw):
        tk.Canvas.__init__(self, parent, highlightthickness=0, **kw)
        self.said = []

    def show_message(self, text, kind="info"):
        self.said.append((text, kind))

    def clear_message(self):
        self.said.append(None)


class PlainMessageChart(tk.Canvas):
    """A chart whose message takes no kind."""

    def __init__(self, parent):
        tk.Canvas.__init__(self, parent, highlightthickness=0)
        self.said = []

    def show_message(self, text):
        self.said.append(text)

    def clear_message(self):
        self.said.append(None)


class PanelCase(h.KitCase):
    """A panel filling the test window."""

    def host(self, make):
        panel = make(self.root)
        panel.pack(fill="both", expand=True, padx=theme.S("m"), pady=theme.S("m"))
        self.settle()
        return panel


# ------------------------------------------------------------------------------------ geometry

class Geometry(object):
    """Every panel through empty -> busy -> loaded -> extreme data -> error -> empty: no probe
    widget may change its box, at this window size and scale."""

    def cycle(self, panel, steps):
        probes = panel.probe_widgets()
        self.settle()
        first = h.snapshot(probes)
        where = "%s at %dx%d, scale %s" % (type(panel).__name__, self.SIZE[0], self.SIZE[1], self.SCALE)
        for name in sorted(first):
            b = first[name]
            self.assertTrue(b[4] and b[2] > 1 and b[3] > 1, "%s: probe %r has no box: %s" % (where, name, b))
            self.assertEqual(h.ends_outside(probes[name], self.root), 0,
                             "%s: probe %r ends outside the window: %s" % (where, name, b))
        req = (panel.winfo_reqwidth(), panel.winfo_reqheight())
        self.assertEqual(panel.state_name, "empty")
        for name, step in steps:
            step()
            self.settle()
            self.assert_no_move(first, h.snapshot(probes), "%s: %r moved something" % (where, name))
            self.assertEqual((panel.winfo_reqwidth(), panel.winfo_reqheight()), req,
                             "%s: %r changed what the panel asks for" % (where, name))
            json.dumps(panel.test_state())             # a plain dict in every state
        self.assertEqual(panel.state_name, "empty", "the cycle did not come back to empty")

    def test_filter_table_panel(self):
        panel = self.host(lambda p: FilterTablePanel(p, columns(), title="Measurements", height_rows=8))
        real = [("item %d" % i, i * 1.5, "note %d" % i) for i in range(120)]
        extreme = [(LONG + str(i), i * 1e9, LONG) for i in range(20000)]
        widths = panel.table.column_widths()
        self.cycle(panel, [
            ("busy", lambda: panel.set_state("busy", "Reading 120 rows...")),
            ("loaded", lambda: panel.set_rows(real)),
            ("busy over rows", lambda: panel.set_state("busy", LONG)),
            ("loaded, extreme rows", lambda: panel.set_rows(extreme)),
            ("notice", lambda: panel.notice(LONG, "warn", actions=[("Show", lambda: None)])),
            ("filter", lambda: panel.set_filter("item 7")),
            ("filter without a match", lambda: panel.set_filter("no such text")),
            ("error", lambda: panel.set_state("error", LONG)),
            ("empty", lambda: (panel.clear_notice(), panel.set_filter(""), panel.set_rows([]))),
        ])
        self.assertEqual(panel.table.test_state()["fit_count"], 0, "a fill fitted the columns")
        self.assertEqual(panel.table.column_widths(), widths)

    def test_chart_panel(self):
        panel = self.host(lambda p: ChartPanel(p, title="Trend", caption_lines=2,
                                               options=[("lin", "Linear"), ("log", "Logarithmic")]))
        self.cycle(panel, [
            ("busy", lambda: panel.set_state("busy", "Drawing...")),
            ("loaded", lambda: panel.set_state("loaded")),
            ("caption", lambda: panel.set_caption("12 points, 2 groups")),
            ("long caption", lambda: panel.set_caption(LONG, "warn")),
            ("option", lambda: panel.options.press("log")),
            ("busy over a chart", lambda: panel.set_state("busy", LONG)),
            ("error", lambda: panel.set_state("error", LONG)),
            ("empty", lambda: (panel.set_caption(""), panel.set_state("empty"))),
        ])

    def test_chart_panel_without_a_title_line(self):
        panel = self.host(lambda p: ChartPanel(p, chart=FakeChart, caption_lines=1))
        self.cycle(panel, [
            ("busy", lambda: panel.set_state("busy", LONG)),
            ("loaded", lambda: panel.set_state("loaded")),
            ("error", lambda: panel.set_state("error", LONG)),
            ("empty", lambda: panel.set_state("empty")),
        ])

    def test_form_run_panel(self):
        panel = self.host(lambda p: FormRunPanel(p, title="Fit", fields=FIELDS, readiness_lines=3,
                                                 on_run=lambda values: None))
        self.cycle(panel, [
            ("readiness", lambda: panel.set_readiness([("ok", "Input found"), ("warn", "2 rows have no value")])),
            ("field message", lambda: panel.set_field_message("name", LONG)),
            ("values", lambda: panel.set_values({"name": LONG, "unit": "um", "keep": True})),
            ("busy", panel.run),
            ("progress", lambda: panel.set_progress(0.4, LONG)),
            ("cancel", panel.cancel),
            ("loaded", lambda: panel.set_state("loaded", LONG)),
            ("readiness overflow", lambda: panel.set_readiness([("error", LONG)] * 9)),
            ("error", lambda: panel.set_state("error", LONG)),
            ("empty", lambda: (panel.set_readiness([]), panel.set_field_message("name", ""),
                               panel.set_state("empty"))),
        ])

    def test_master_detail_panel(self):
        panel = self.host(lambda p: MasterDetailPanel(p, title="Items", detail_lines=5, height_rows=8))
        items = [("k%d" % i, "Item %d" % i) for i in range(30)]
        many = [("k%d" % i, LONG + str(i)) for i in range(3000)]
        self.cycle(panel, [
            ("busy", lambda: panel.set_state("busy", "Reading...")),
            ("loaded", lambda: panel.set_items(items)),
            ("select", lambda: (panel.select("k3"), panel.set_detail([("Name", "Item 3"), ("Size", "12")]))),
            ("many items", lambda: panel.set_items(many)),
            ("detail overflow", lambda: panel.set_detail([(LONG, LONG)] * 20)),
            ("filter", lambda: panel.list.set_filter("2999")),
            ("busy over items", lambda: panel.set_state("busy", LONG)),
            ("error", lambda: panel.set_state("error", LONG)),
            ("empty", lambda: (panel.list.set_filter(""), panel.set_items([]))),
        ])
        self.assertAlmostEqual(panel.splitter.test_state()["sash_px"][0],
                               0.4 * panel.splitter.test_state()["size"], delta=2)

    def test_master_detail_panel_vertical(self):
        panel = self.host(lambda p: MasterDetailPanel(p, title="Items", detail_lines=3, height_rows=5,
                                                      orient="vertical", list_variant="checkable",
                                                      fraction=0.6))
        self.cycle(panel, [
            ("loaded", lambda: panel.set_items([("a", LONG), ("b", "B")])),
            ("detail", lambda: panel.set_detail([("One", LONG)] * 7)),
            ("empty", lambda: panel.set_items([])),
        ])

    def test_result_pages(self):
        panel = self.host(lambda p: ResultPages(p, PAGES, summary_lines=2, rows=2))
        for key in panel.page_keys:
            ttk.Label(panel.page(key), text=key).pack(anchor="nw")
        # content far larger than the stack: it must not resize it
        tk.Frame(panel.page("table"), width=4000, height=3000).pack()
        steps = [
            ("busy", lambda: panel.set_state("busy", "Fitting...")),
            ("loaded", lambda: (panel.set_state("loaded"), panel.set_summary(["R2 0.91", "12 groups"]))),
        ]
        steps += [("page %s" % key, lambda k=key: panel.show(k)) for key in panel.page_keys]
        steps += [
            ("press", lambda: panel.segmented.press("fit")),
            ("summary overflow", lambda: panel.set_summary([LONG] * 6, "warn")),
            ("page summary", lambda: panel.set_page_summary("fit", LONG)),
            ("busy over results", lambda: panel.set_state("busy", LONG)),
            ("error", lambda: panel.set_state("error", LONG)),
            ("another page in error", lambda: panel.show("long")),
            ("empty", lambda: (panel.set_summary([]), panel.set_page_summary("fit", None),
                               panel.set_state("empty"))),
        ]
        self.cycle(panel, steps)
        boxes = set(h.box(panel.page(key)) for key in panel.page_keys)
        self.assertEqual(len(boxes), 1, "the pages do not share one area")
        self.assertEqual(boxes.pop(), h.box(panel.stack))


class Geometry1280Test(Geometry, PanelCase):
    SIZE = (1280, 775)


class Geometry1280ScaledTest(Geometry, PanelCase):
    SIZE = (1280, 775)
    SCALE = 1.25


class Geometry1000Test(Geometry, PanelCase):
    SIZE = (1000, 640)


class Geometry1000ScaledTest(Geometry, PanelCase):
    SIZE = (1000, 640)
    SCALE = 1.25


# ------------------------------------------------------------------------------------ contract

class ContractTest(PanelCase):
    def test_states_variants_and_refusal_of_an_unknown_state(self):
        made = [FilterTablePanel(self.root, columns()), ChartPanel(self.root), FormRunPanel(self.root),
                MasterDetailPanel(self.root), ResultPages(self.root, ["a", "b"])]
        for panel in made:
            name = type(panel).__name__
            self.assertIsInstance(panel, Panel)
            self.assertEqual(panel.STATES, ("empty", "busy", "loaded", "error"), name)
            self.assertTrue(panel.VARIANTS, name)
            self.assertIn("Variants:", type(panel).__doc__, name)
            self.assertEqual(panel.state_name, "empty", name)
            self.assertIs(panel.probe_widgets()["panel"], panel, name)
            for state in panel.STATES:
                panel.set_state(state, "words")
                self.assertEqual(panel.state_name, state, name)
                self.assertEqual(panel.test_state()["state"], state, name)
            with self.assertRaises(ValueError):
                panel.set_state("loading")
            self.assertEqual(panel.state_name, "error", "a refused state changed the panel")
        with self.assertRaises(ValueError):
            FilterTablePanel(self.root, columns(), variant="editable")
        with self.assertRaises(ValueError):
            MasterDetailPanel(self.root, list_variant="tree")
        with self.assertRaises(ValueError):
            ResultPages(self.root, [])
        with self.assertRaises(TypeError):
            ChartPanel(self.root, chart="scatter")

    def test_words(self):
        self.assertEqual(panels.FILTER_MS, 120)
        self.assertEqual(count_words(1250, 1250), "1,250 rows")
        self.assertEqual(count_words(12, 1250), "12 of 1,250 rows")
        self.assertEqual(count_words(1, 1), "1 row")
        self.assertEqual(count_words(0, 0, "file"), "0 files")
        self.assertEqual(fold_lines(["a", "b"], 3), (["a", "b"], 0))
        self.assertEqual(fold_lines(["a", "b", "c", "d"], 3), (["a", "b", "+2 more: c; d"], 2))
        self.assertEqual(fold_lines(["a", "b"], 1), (["+2 more: a; b"], 2))
        self.assertEqual(fold_lines(["a"], 0), ([], 1))


# ---------------------------------------------------------------------------------- busy words

class BusyWordsTest(PanelCase):
    """Busy before anything was loaded: the words over the data area are the busy words (the
    caller's, else the panel's own), never "nothing yet" while the work runs. With data on screen
    nothing lies over it. No state moves anything."""

    RUNNING = "The fit is running"

    def words(self, panel):
        """The words over the panel's data area ("" when nothing lies over it) and their kind."""
        if isinstance(panel, ChartPanel):
            st = panel.test_state()
            return st["message"], ("error" if st["message_kind"] == "error" else "muted") if st["message"] else ""
        e = (panel.list_empty if isinstance(panel, MasterDetailPanel) else panel.empty).test_state()
        return (e["text"], e["kind"]) if e["shown"] else ("", "")

    def through(self, panel, own_words, empty_words, load, keeps=False):
        name = type(panel).__name__
        probes = panel.probe_widgets()
        self.settle()
        first, req = h.snapshot(probes), (panel.winfo_reqwidth(), panel.winfo_reqheight())
        self.assertEqual(self.words(panel), (empty_words, "muted"), name)
        for said, shown in ((self.RUNNING, self.RUNNING), (None, own_words), (LONG, LONG)):
            panel.set_state("busy", said)
            self.settle()
            self.assertEqual(self.words(panel), (shown, "muted"),
                             "%s: busy before anything was loaded does not say %r" % (name, shown))
            self.assert_no_move(first, h.snapshot(probes), "%s: the busy words moved something" % name)
            self.assertEqual((panel.winfo_reqwidth(), panel.winfo_reqheight()), req, name)
        load()
        self.settle()
        self.assertEqual(self.words(panel), ("", ""), name)
        panel.set_state("busy", self.RUNNING)
        self.assertEqual(self.words(panel), ("", ""), "%s: busy laid words over what is loaded" % name)
        panel.set_state("error", "Could not do it")
        self.assertEqual(self.words(panel), ("Could not do it", "error"), name)
        panel.set_state("busy", self.RUNNING)                # a retry: the error is not what is said now
        # (`keeps`: a table or a list still holds what it held, and nothing is laid over that)
        self.assertEqual(self.words(panel), ("", "") if keeps else (self.RUNNING, "muted"), name)
        panel.set_state("empty")
        self.settle()
        self.assertEqual(self.words(panel), (empty_words, "muted"), name)
        self.assert_no_move(first, h.snapshot(probes), name)

    def test_the_default_is_a_word_for_work(self):
        self.assertEqual(panels.BUSY_TEXT, "Working...")

    def test_filter_table_panel(self):
        panel = self.host(lambda p: FilterTablePanel(p, columns(), title="Rows", empty_text="No rows yet"))
        self.through(panel, "Loading...", "No rows yet", lambda: panel.set_rows([("a", 1, "n")]), keeps=True)

    def test_chart_panel(self):
        panel = self.host(lambda p: ChartPanel(p, title="Trend", empty_text="Nothing to draw"))
        self.through(panel, panels.BUSY_TEXT, "Nothing to draw", lambda: panel.set_state("loaded"))
        panel.set_state("busy")
        self.assertEqual(panel.test_state()["busy"], panels.BUSY_TEXT, "the title line and the area say the same")
        panel.set_state("loaded")
        panel.set_state("busy")
        self.assertEqual(panel.test_state()["busy"], "Updating...")

    def test_a_chart_that_says_its_own_messages(self):
        panel = self.host(lambda p: ChartPanel(p, title="Trend", chart=FakeChart, empty_text="Nothing to draw"))
        self.through(panel, panels.BUSY_TEXT, "Nothing to draw", lambda: panel.set_state("loaded"))
        panel.set_state("busy", self.RUNNING)
        self.assertEqual(panel.chart.said[-1], (self.RUNNING, "info"))

    def test_master_detail_panel(self):
        panel = self.host(lambda p: MasterDetailPanel(p, title="Items", empty_text="No items yet"))
        self.through(panel, "Loading...", "No items yet", lambda: panel.set_items([("a", "A")]), keeps=True)

    def test_result_pages(self):
        panel = self.host(lambda p: ResultPages(p, PAGES, summary_lines=2, empty_text="No fit yet"))
        self.through(panel, panels.BUSY_TEXT, "No fit yet", lambda: panel.set_state("loaded"))
        panel.set_state("busy")
        self.assertEqual(panel.test_state()["summary_shown"][0], panels.BUSY_TEXT)
        panel.set_state("loaded")
        panel.set_state("busy")
        self.assertEqual(panel.test_state()["summary_shown"][0], "Updating...")


# -------------------------------------------------------------------------------- filter table

class FilterTablePanelTest(PanelCase):
    def rows(self, n=1250):
        return [("special %d" % i if i < 12 else "plain %d" % i, i, "") for i in range(n)]

    def test_typing_reaches_the_table_once_after_the_pause(self):
        seen = []
        panel = self.host(lambda p: FilterTablePanel(p, columns(), title="Rows"))
        panel.set_rows(self.rows())
        set_filter = panel.table.set_filter
        panel.table.set_filter = lambda text: (seen.append(text), set_filter(text))[1]
        for ch in "spec":
            panel.filter_entry.insert("end", ch)
        st = panel.test_state()
        self.assertTrue(st["pending"])
        self.assertEqual((st["filter"], st["table_filter"], seen), ("spec", "", []))
        self.assertTrue(self.wait_for(lambda: panel.table.filter_text == "spec", 3.0))
        self.assertEqual(seen, ["spec"], "the table was filtered once per keystroke")
        st = panel.test_state()
        self.assertFalse(st["pending"])
        self.assertEqual((st["shown"], st["total"], st["count_text"]), (12, 1250, "12 of 1,250 rows"))
        self.assertEqual(panel.count_label.text, "12 of 1,250 rows")

    def test_set_filter_is_immediate_and_the_count_line_follows(self):
        panel = self.host(lambda p: FilterTablePanel(p, columns()))
        self.assertEqual(panel.count_label.text, "0 rows")
        panel.set_rows(self.rows())
        self.assertEqual((panel.state_name, panel.count_label.text), ("loaded", "1,250 rows"))
        panel.filter_entry.insert(0, "plain")                # a keystroke is waiting ...
        panel.set_filter("special 5")                        # ... and is replaced, not added
        st = panel.test_state()
        self.assertEqual((st["pending"], st["table_filter"], st["filter"]), (False, "special 5", "special 5"))
        self.assertEqual(panel.count_label.text, "1 of 1,250 rows")
        self.assertEqual(panel.counts(), (1, 1250))
        panel.set_rows([("special 5", 1, "")])               # the filter stays in force
        self.assertEqual(panel.count_label.text, "1 row")
        panel.set_rows([])
        self.assertEqual((panel.state_name, panel.count_label.text), ("empty", "0 rows"))
        self.pump(200)
        self.assertEqual(panel.table.filter_text, "special 5", "the replaced keystroke still fired")

    def test_states_use_the_title_line_and_the_table_area(self):
        panel = self.host(lambda p: FilterTablePanel(p, columns(), title="Rows", empty_text="Nothing here"))
        st = panel.test_state()
        self.assertTrue(st["empty_shown"])
        self.assertEqual(st["empty_text"], "Nothing here")
        self.assertTrue(panel.empty.test_state()["covers"])
        self.assertEqual(h.box(panel.empty), h.box(panel.area))
        panel.set_state("busy", "Reading...")
        self.settle()
        card = panel.card.test_state()
        self.assertEqual((card["busy_text"], card["busy_where"], card["busy_over_body"]),
                         ("Reading...", "head", False))
        self.assertTrue(panel.empty.shown, "busy before any row hid the empty words")
        panel.set_rows(self.rows(40))
        self.settle()
        self.assertEqual((panel.state_name, panel.empty.shown, panel.card.busy_text()), ("loaded", False, ""))
        panel.set_state("busy")
        self.assertFalse(panel.empty.shown, "busy laid something over the rows")
        panel.set_state("error", "Could not read the file")
        self.settle()
        e = panel.empty.test_state()
        self.assertEqual((e["shown"], e["text"], e["kind"], e["covers"]),
                         (True, "Could not read the file", "error", True))
        self.assertEqual(panel.card.busy_text(), "")
        panel.set_state("busy")                              # a retry: rows are still there
        self.assertFalse(panel.empty.shown)
        panel.notice("3 rows could not be read", "warn")
        self.assertEqual(panel.test_state()["notice"], "3 rows could not be read")
        panel.clear_notice()
        self.assertEqual(panel.test_state()["notice"], "")

    def test_a_fill_never_fits_and_fit_columns_is_the_callers(self):
        got = []
        panel = self.host(lambda p: FilterTablePanel(p, columns(), variant="sortable",
                                                     on_select=got.append, on_activate=got.append))
        self.assertEqual(panel.table.variant, "sortable")
        self.assertIs(panel.table.on_select.__self__, got)
        widths = panel.table.column_widths()
        for n in (3, 400, 0, 50):
            panel.set_rows([(LONG, i, LONG) for i in range(n)])
        self.assertEqual(panel.table.fit_count, 0)
        self.assertEqual(panel.table.column_widths(), widths)
        panel.fit_columns()
        self.assertEqual(panel.table.fit_count, 1)

    def test_other_columns_come_with_their_rows(self):
        panel = self.host(lambda p: FilterTablePanel(p, columns(), title="Rows", variant="sortable"))
        panel.set_rows(self.rows(40))
        panel.table.sort_by("value", ascending=False)
        probes = panel.probe_widgets()
        self.settle()
        first = h.snapshot(probes)
        panel.set_table([Column("k", "K", 8), Column("v", "V", 12)], [("a", 1), ("b", 2)])
        self.settle()
        st = panel.table.test_state()
        self.assertEqual((st["columns"], st["visible"], st["sort"]), (["k", "v"], [["a", "1"], ["b", "2"]], None))
        self.assertEqual((panel.state_name, panel.test_state()["count_text"]), ("loaded", "2 rows"))
        self.assert_no_move(first, h.snapshot(probes), "other columns moved something")
        panel.set_table(columns(), [])                       # wider columns, and no row for them
        self.assertEqual((panel.state_name, panel.table.test_state()["visible"]), ("empty", []))

    def test_destroy_leaves_no_timer(self):
        before = after_ids(self.root)
        panel = self.host(lambda p: FilterTablePanel(p, columns()))
        panel.set_rows(self.rows(50))
        panel.filter_entry.insert(0, "sp")
        self.assertTrue(panel.test_state()["pending"])
        panel.destroy()
        self.settle()
        self.assertEqual(after_ids(self.root) - before, set())

    def test_a_shared_debouncer_holds_and_releases(self):
        held, released = [], []
        timers = Debouncer(self.root, on_hold=held.append, on_release=released.append)
        panel = self.host(lambda p: FilterTablePanel(p, columns(), timers=timers))
        other = FilterTablePanel(self.root, columns(), timers=timers)
        panel.set_rows(self.rows(50))
        panel.filter_entry.insert(0, "special 1")
        other.filter_entry.insert(0, "x")
        self.assertEqual(len(held), 2, "two panels on one debouncer share a timer name")
        self.assertEqual(timers.flush(), 2)
        self.assertEqual(sorted(released), sorted(held))
        self.assertEqual(panel.table.filter_text, "special 1")
        panel.filter_entry.insert("end", "0")
        other.filter_entry.insert("end", "y")
        panel.destroy()
        self.assertEqual(len(timers.pending()), 1, "destroy cancelled another panel's timer")
        other.destroy()
        self.assertEqual(timers.pending(), [])
        self.assertEqual(sorted(released), sorted(held))

    def test_test_state_does_not_grow_with_the_rows(self):
        panel = self.host(lambda p: FilterTablePanel(p, columns(), title="Rows"))
        panel.set_rows([("name %d" % i, i, "note") for i in range(60000)])
        self.settle()
        t0 = time.perf_counter()
        for _ in range(200):
            st = panel.test_state()
        per_call = (time.perf_counter() - t0) * 1000.0 / 200
        self.assertEqual(st["total"], 60000)
        h.budget(self, per_call, 2.0, "FilterTablePanel.test_state() with 60,000 rows")


# --------------------------------------------------------------------------------------- chart

class ChartPanelTest(PanelCase):
    def test_no_options_means_no_row_ever(self):
        panel = self.host(lambda p: ChartPanel(p, title="Trend"))
        self.assertIsNone(panel.options)
        self.assertIsNone(panel.option)
        self.assertNotIn("options", panel.probe_widgets())
        kids = len(panel.card.body.winfo_children())
        for state in panel.STATES:
            panel.set_state(state)
        panel.set_option("x")                                # nothing to select: no error, no row
        self.assertEqual(len(panel.card.body.winfo_children()), kids)
        self.assertIsNone(panel.options)

    def test_a_plain_canvas_gets_an_empty_state_over_the_chart_area(self):
        panel = self.host(lambda p: ChartPanel(p, title="Trend", empty_text="Nothing to draw"))
        self.assertIsInstance(panel.chart, tk.Canvas)
        self.assertEqual(panel.chart.cget("background"), theme.COLOR["panel"])
        st = panel.test_state()
        self.assertEqual((st["variant"], st["own_message"], st["message"]), ("canvas", False, "Nothing to draw"))
        self.assertTrue(panel.empty.test_state()["covers"])
        self.assertEqual(h.box(panel.empty), h.box(panel.area))
        self.assertEqual(h.box(panel.chart), h.box(panel.area))
        panel.set_state("busy")
        self.settle()
        st = panel.test_state()
        self.assertEqual((st["busy"], st["busy_over_body"]), (panels.BUSY_TEXT, False))
        panel.set_state("loaded")
        self.assertFalse(panel.empty.shown)
        self.assertEqual(panel.test_state()["message"], "")
        panel.set_state("busy")
        self.assertFalse(panel.empty.shown, "busy laid something over the chart")
        self.assertEqual(panel.test_state()["busy"], "Updating...")
        panel.set_state("error", "Could not fit")
        e = panel.empty.test_state()
        self.assertEqual((e["shown"], e["text"], e["kind"]), (True, "Could not fit", "error"))
        panel.set_state("busy")                              # a retry after an error: nothing to show yet
        self.assertEqual(panel.empty.test_state()["kind"], "muted")
        self.assertEqual(panel.test_state()["message"], panels.BUSY_TEXT, "the work is said, not that there is none")

    def test_a_chart_with_messages_of_its_own_is_told(self):
        panel = self.host(lambda p: ChartPanel(p, title="Trend", chart=FakeChart))
        chart = panel.chart
        self.assertIsInstance(chart, FakeChart)
        self.assertIs(chart.master, panel.area)
        self.assertIsNone(panel.empty)
        self.assertEqual(chart.said, [("No data yet", "info")])
        panel.set_state("loaded")
        panel.set_state("busy", "Drawing...")
        panel.set_state("error", "Could not fit")
        panel.set_state("empty")
        self.assertEqual(chart.said[1:], [None, None, ("Could not fit", "error"), ("No data yet", "info")])
        st = panel.test_state()
        self.assertEqual((st["variant"], st["own_message"], st["message_kind"]), ("factory", True, "info"))

    def plot_through_the_states(self, panel):
        """The chart's plot rectangle, in whole pixels: empty, loading, loaded, in error."""
        chart, seen = panel.chart, []

        def see(what):
            self.settle()
            seen.append((what, tuple(int(round(v)) for v in chart.layout().plot)))

        see("empty")
        panel.set_state("busy", "Reading...")
        see("loading")
        chart.set_data(series=[Series("a group with a long name %d" % i,
                                      [1000000.0 * k for k in range(40)],
                                      [-123456.789 * (i + 1) * k for k in range(40)]) for i in range(9)])
        chart.set_titles(title="Measured against predicted", x="Predicted value", y="Measured value",
                         caption="n = 360; nine groups")
        panel.set_state("loaded")
        see("loaded")
        panel.set_state("error", "Could not fit: the matrix is singular")
        see("in error")
        return seen

    def test_a_chart_of_the_kit_keeps_its_plot_rectangle_through_every_state(self):
        panel = self.host(lambda p: ChartPanel(p, title="Trend", chart=ScatterChart))
        self.assertIsNotNone(panel.chart.reserved(), "a chart in a ChartPanel keeps its bands")
        seen = self.plot_through_the_states(panel)
        first = seen[0][1]
        self.assertTrue(first[2] - first[0] > 50 and first[3] - first[1] > 50, seen)
        for what, rect in seen[1:]:
            self.assertEqual(rect, first, "the plot moved, %s: %s" % (what, seen))

    def test_what_the_factory_reserved_is_kept(self):
        panel = self.host(lambda p: ChartPanel(
            p, chart=lambda parent: ScatterChart(parent, reserve={"legend": "bottom", "legend_lines": 2,
                                                                  "y_tick_chars": 12})))
        kept = panel.chart.reserved()
        self.assertEqual((kept["legend"], kept["legend_lines"], kept["y_tick_chars"]), ("bottom", 2, 12))
        seen = self.plot_through_the_states(panel)
        self.assertEqual(set(rect for _what, rect in seen), {seen[0][1]}, seen)

    def test_a_message_without_a_kind_and_a_factory_function(self):
        panel = self.host(lambda p: ChartPanel(p, chart=lambda parent: PlainMessageChart(parent)))
        panel.set_state("error", "Could not fit")
        panel.set_state("loaded")
        self.assertEqual(panel.chart.said, ["No data yet", "Could not fit", None])

    def test_options_and_caption(self):
        got = []
        panel = self.host(lambda p: ChartPanel(p, title="Trend", caption_lines=2, on_option=got.append,
                                               options=[("lin", "Linear"), ("log", "Logarithmic")]))
        self.assertEqual((panel.options.variant, panel.option), ("row", "lin"))
        panel.options.press("log")
        self.assertEqual((got, panel.option), (["log"], "log"))
        panel.set_option("lin")                              # silent
        self.assertEqual((got, panel.option), (["log"], "lin"))
        slot = panel.caption_slot
        self.assertEqual(slot.lines, 2)
        req = slot.winfo_reqheight()
        panel.set_caption(LONG)
        self.settle()
        st = slot.test_state()
        self.assertEqual((st["text"], st["kind"], st["cut"]), (LONG, "muted", True))
        self.assertEqual(slot.tooltip.test_state()["text"], LONG)
        self.assertEqual(slot.winfo_reqheight(), req)
        panel.set_caption("")
        self.assertFalse(slot.test_state()["shown"])
        bare = ChartPanel(self.root, caption_lines=0)
        bare.set_caption("ignored")
        self.assertIsNone(bare.caption_slot)
        self.assertNotIn("caption", bare.probe_widgets())

    def real_chart(self, title):
        """A chart of tkkit.plot in a panel: the busy mark never meets the plot, and the chart's
        own layout rules hold in every state."""
        try:
            from tkkit.plot import ScatterChart, rules
        except ImportError as exc:
            self.skipTest("tkkit.plot does not import here: %s" % (exc,))
        panel = self.host(lambda p: ChartPanel(p, title=title, chart=ScatterChart, caption_lines=2,
                                               options=[("all", "All"), ("mean", "Means")]))
        chart, card = panel.chart, panel.card
        self.assertTrue(panel.test_state()["own_message"])
        self.assertIsNone(panel.empty)
        chart.set_titles(title="Thickness", x="Position", y="Value")
        chart.set_data(x=[float(i) for i in range(40)], y=[(i * 7) % 13 + 0.5 for i in range(40)],
                       groups=["a" if i % 2 else "b" for i in range(40)])
        probes = panel.probe_widgets()
        self.settle()
        first = h.snapshot(probes)
        for state, text in (("empty", None), ("busy", "Updating the chart..."), ("loaded", None),
                            ("busy", LONG), ("error", LONG), ("empty", None)):
            panel.set_state(state, text)
            self.settle()
            what = "%s with title %r" % (state, title)
            self.assertEqual(rules.check_chart(chart), [], what)
            self.assert_no_move(first, h.snapshot(probes), what)
            st = card.test_state()
            if state != "busy":
                self.assertFalse(st["busy"], what)
                continue
            plot = chart.layout().plot
            self.assertTrue(plot.x1 - plot.x0 > 10 and plot.y1 - plot.y0 > 10, "no plot to protect")
            mark = st["busy_box"]
            self.assertIsNotNone(mark, "%s: no busy mark is shown" % what)
            self.assertFalse(st["busy_over_body"], what)
            dx, dy = chart.winfo_rootx() - card.winfo_rootx(), chart.winfo_rooty() - card.winfo_rooty()
            wide = min(mark[0] + mark[2], plot.x1 + dx) - max(mark[0], plot.x0 + dx)
            high = min(mark[1] + mark[3], plot.y1 + dy) - max(mark[1], plot.y0 + dy)
            self.assertFalse(wide > 0 and high > 0, "%s: the busy mark %s lies over the plot" % (what, mark))
            self.assertEqual(st["busy_where"], "head", what)

    def test_a_real_chart_is_never_under_the_busy_words(self):
        self.real_chart("Trend")

    def test_a_real_chart_without_a_title_line_is_never_under_the_busy_line(self):
        self.real_chart("")


# ---------------------------------------------------------------------------------- form + run

class FormRunPanelTest(PanelCase):
    def make(self, **kw):
        self.ran, self.cancelled = [], []
        kw.setdefault("on_run", self.ran.append)
        kw.setdefault("on_cancel", lambda: self.cancelled.append(1))
        return self.host(lambda p: FormRunPanel(p, title="Fit", fields=FIELDS, **kw))

    def buttons(self, panel):
        st = panel.test_state()
        return st["run_enabled"], st["cancel_enabled"]

    def test_both_buttons_exist_from_the_start_and_are_only_enabled_or_disabled(self):
        panel = self.make()
        made = (panel.run_button, panel.cancel_button)
        self.assertEqual(str(panel.run_button.cget("style")), "Accent.TButton")
        self.assertTrue(all(b.winfo_ismapped() for b in made))
        self.assertEqual(self.buttons(panel), (True, False))          # nothing against a run
        panel.set_readiness([("ok", "Input found"), ("error", "No output folder")])
        self.assertEqual((panel.ready, self.buttons(panel)), (False, (False, False)))
        panel.run_button.invoke()                                     # a disabled button does nothing
        self.assertFalse(panel.run())
        self.assertEqual((self.ran, panel.state_name), ([], "empty"))
        panel.set_readiness([("ok", "Input found"), ("warn", "2 rows have no value")])
        self.assertEqual((panel.ready, self.buttons(panel)), (True, (True, False)))
        panel.run_button.invoke()
        self.assertEqual((panel.state_name, self.buttons(panel)), ("busy", (False, True)))
        panel.set_state("loaded", "Done in 2 s")
        self.assertEqual(self.buttons(panel), (True, False))
        panel.set_state("error", "The fit failed")
        self.assertEqual(self.buttons(panel), (True, False))
        self.assertEqual((panel.run_button, panel.cancel_button), made)
        self.assertEqual(sorted(str(w) for w in panel.buttons.winfo_children()), sorted(str(b) for b in made))

    def test_run_passes_the_values_and_cancel_asks_once(self):
        panel = self.make()
        panel.set_values({"name": "first", "unit": "um", "keep": True})
        self.assertTrue(panel.run())
        self.assertEqual(self.ran, [{"name": "first", "unit": "um", "keep": True, "path": "start"}])
        st = panel.test_state()
        self.assertEqual((st["state"], st["progress_active"], st["progress_text"], st["result"]),
                         ("busy", True, "Running...", ""))
        self.assertFalse(panel.rows["name"].test_state()["enabled"], "a field can be edited during the run")
        self.assertFalse(panel.run(), "a second run started while one runs")
        self.assertEqual(len(self.ran), 1)
        self.assertTrue(panel.set_progress(0.25, "5 of 20"))
        st = panel.test_state()
        self.assertEqual((st["progress_fraction"], st["progress_text"]), (0.25, "5 of 20"))
        panel.cancel_button.invoke()
        self.assertEqual((self.cancelled, self.buttons(panel)), ([1], (False, False)))
        self.assertFalse(panel.cancel())
        self.assertEqual(self.cancelled, [1], "cancel was asked twice")
        self.assertFalse(panel.set_progress(0.5, "10 of 20"), "progress after the cancel was shown")
        self.assertEqual(panel.test_state()["progress_text"], "Cancelling...")
        panel.set_state("empty", "Cancelled")
        st = panel.test_state()
        self.assertEqual((st["progress_active"], st["result"], st["result_kind"], st["cancelling"]),
                         (False, "Cancelled", "muted", False))
        self.assertTrue(panel.rows["name"].test_state()["enabled"])
        self.assertFalse(panel.set_progress(0.9, "late"), "a late report started the bar again")
        self.assertFalse(panel.progress.active)
        self.assertFalse(panel.cancel(), "cancel with nothing running asked the owner")

    def test_results(self):
        panel = self.make()
        panel.run()
        panel.set_state("loaded", "Fitted 12 groups")
        st = panel.test_state()
        self.assertEqual((st["result"], st["result_kind"], st["progress_active"]), ("Fitted 12 groups", "ok", False))
        self.assertEqual(panel.result_slot.test_state()["kind"], "ok")
        panel.run()
        self.assertEqual(panel.test_state()["result"], "", "the last result stayed during the next run")
        panel.set_state("error", LONG)
        self.settle()
        slot = panel.result_slot.test_state()
        self.assertEqual((slot["text"], slot["kind"], slot["cut"]), (LONG, "error", True))
        panel.set_result("Saved", "ok")
        self.assertEqual(panel.test_state()["result"], "Saved")

    def test_a_run_that_cannot_start_is_an_error(self):
        def refuse(values):
            raise RuntimeError("no worker")
        panel = self.make(on_run=refuse)
        with self.assertRaises(RuntimeError):
            panel.run()
        st = panel.test_state()
        self.assertEqual((st["state"], st["result"], st["result_kind"]),
                         ("error", "Could not start: no worker", "error"))
        self.assertEqual(self.buttons(panel), (True, False))

    def test_readiness_has_a_fixed_number_of_lines(self):
        panel = self.make(readiness_lines=3)
        self.assertEqual(len(panel.readiness_slots), 3)
        panel.set_readiness([("ok", "Input found"), ("warn", "2 rows have no value")])
        st = panel.test_state()
        self.assertEqual(st["readiness_shown"], ["✓ Input found", "! 2 rows have no value", ""])
        self.assertEqual([s.test_state()["kind"] for s in panel.readiness_slots[:2]], ["ok", "warn"])
        items = [("ok", "one"), ("ok", "two"), ("warn", "three"), ("error", "four"), ("ok", "five")]
        panel.set_readiness(items)
        self.settle()
        st = panel.test_state()
        self.assertEqual(st["readiness"], items)
        self.assertEqual(st["readiness_more"], 3)
        self.assertEqual(st["readiness_shown"], ["✓ one", "✓ two", "+3 more: ! three; × four; ✓ five"])
        self.assertEqual(panel.readiness_slots[2].test_state()["kind"], "error",
                         "the folded line hides that one of its lines is an error")
        self.assertFalse(panel.ready)
        self.assertEqual(len(panel.readiness.winfo_children()), 3)
        panel.set_readiness([("error", LONG)] * 5)
        self.settle()
        last = panel.readiness_slots[2]
        self.assertTrue(last.test_state()["cut"])
        self.assertEqual(last.tooltip.test_state()["text"], last.text)
        self.assertTrue(last.text.startswith("+3 more: "))
        panel.set_readiness([])
        self.assertEqual(panel.test_state()["readiness_shown"], ["", "", ""])
        self.assertTrue(panel.ready)

    def test_fields_values_and_messages(self):
        changed = []
        panel = self.make(on_change=lambda key, value: changed.append((key, value)))
        self.assertEqual(panel.field_keys, ["name", "unit", "keep", "path"])
        self.assertEqual([panel.rows[k].kind for k in panel.field_keys], ["entry", "combo", "check", "entry"])
        self.assertEqual(panel.values(), {"name": "", "unit": "", "keep": False, "path": "start"})
        panel.set_values({"name": "n", "keep": True})
        self.assertEqual(changed, [], "set_values called on_change")
        panel.rows["name"].control.insert("end", "x")
        self.assertEqual(changed, [("name", "nx")])
        panel.set_field_message("name", "A name is needed")
        panel.set_field_message("unit", "Not sure", "warn")
        self.assertEqual(panel.test_state()["messages"], {"name": "A name is needed", "unit": "Not sure"})
        self.assertEqual(panel.rows["unit"].test_state()["message_kind"], "warn")
        panel.set_field_message("name", "")
        self.assertEqual(panel.test_state()["messages"], {"unit": "Not sure"})
        widths = set(panel.rows[k].label.winfo_reqwidth() for k in panel.field_keys)
        self.assertEqual(len(widths), 1, "the label column is ragged")
        with self.assertRaises(ValueError):
            FormRunPanel(self.root, fields=[("a", "A"), ("a", "Again")])


# ------------------------------------------------------------------------------ master + detail

class MasterDetailPanelTest(PanelCase):
    ITEMS = [("k%d" % i, "Item %d" % i) for i in range(20)]

    def test_selection_tells_the_owner_and_the_detail_has_fixed_rows(self):
        got = []
        panel = self.host(lambda p: MasterDetailPanel(p, title="Items", detail_lines=3, on_select=got.append))
        st = panel.test_state()
        self.assertEqual((st["state"], st["list_empty"], st["detail_empty"]), ("empty", True, True))
        self.assertEqual(panel.detail_empty.test_state()["text"], "Select an item")
        self.assertTrue(panel.detail_empty.test_state()["covers"])
        panel.set_items(self.ITEMS)
        self.assertEqual((panel.state_name, panel.list_empty.shown, panel.detail_empty.shown),
                         ("loaded", False, True))
        panel.select("k2")
        self.settle()
        self.assertEqual((got, panel.current), (["k2"], "k2"))
        panel.set_detail([("Name", "Item 2"), ("Size", 12)])
        st = panel.test_state()
        self.assertFalse(st["detail_empty"])
        self.assertEqual(st["detail_shown"], [("Name", "Item 2"), ("Size", "12"), ("", "")])
        self.assertEqual(len(panel.detail_labels), 3)
        panel.set_detail([("a", 1), ("b", 2), ("c", 3), ("d", None), ("e", 5)])
        st = panel.test_state()
        self.assertEqual(st["detail_more"], 3)
        self.assertEqual(st["detail_shown"], [("a", "1"), ("b", "2"), ("+3 more", "c: 3; d: ; e: 5")])
        self.assertEqual(len(st["detail"]), 5)
        long_path = "/data/" + "a_very_long_folder_name/" * 12 + "file.csv"
        panel.set_detail([("Path", long_path)])
        self.settle()
        value = panel.detail_values[0].test_state()
        self.assertTrue(value["cut"])
        self.assertTrue(value["shown_text"].endswith("file.csv"), "a path is not cut in the middle")
        self.assertEqual(value["tooltip"], long_path)
        self.assertEqual(panel.detail_labels[0].test_state()["kind"], "muted")
        panel.select(None)
        self.assertEqual(got, ["k2", None])
        st = panel.test_state()
        self.assertEqual((st["detail_empty"], st["detail"], st["detail_shown"][0]), (True, [], ("", "")))

    def test_the_detail_goes_with_its_item_and_with_the_states(self):
        panel = self.host(lambda p: MasterDetailPanel(p, title="Items"))
        panel.set_items(self.ITEMS)
        panel.select("k5", notify=False)
        panel.set_detail([("Name", "Item 5")])
        panel.set_items(self.ITEMS[:10])                     # k5 is still there: its detail stays
        self.assertEqual((panel.current, panel.detail_empty.shown), ("k5", False))
        panel.set_state("busy", "Reading...")
        self.settle()
        card = panel.list_card.test_state()
        self.assertEqual((card["busy_text"], card["busy_over_body"]), ("Reading...", False))
        self.assertFalse(panel.list_empty.shown)
        self.assertFalse(panel.detail_empty.shown, "busy cleared the detail")
        panel.set_items(self.ITEMS[:3])                      # k5 is gone
        self.assertEqual((panel.current, panel.detail_empty.shown), (None, True))
        panel.select("k1", notify=False)
        panel.set_detail([("Name", "Item 1")])
        panel.set_state("error", "Could not read the folder")
        e = panel.list_empty.test_state()
        self.assertEqual((e["shown"], e["text"], e["kind"]), (True, "Could not read the folder", "error"))
        self.assertTrue(panel.detail_empty.shown)
        panel.set_items([])
        self.assertEqual((panel.state_name, panel.list_empty.test_state()["kind"]), ("empty", "muted"))
        self.assertEqual(panel.list_empty.test_state()["text"], "No items yet")

    def test_the_sash_keeps_the_fraction_and_is_remembered(self):
        settings = {}
        panel = self.host(lambda p: MasterDetailPanel(p, title="Items", fraction=0.3, name="items",
                                                      settings=settings, list_variant="checkable"))
        self.assertEqual((panel.variant, panel.list.variant), ("checkable", "checkable"))
        split = panel.splitter.test_state()
        self.assertEqual((split["orient"], split["panes"], split["fractions"]), ("horizontal", 2, [0.3]))
        self.assertAlmostEqual(split["sash_px"][0], 0.3 * split["size"], delta=2)
        panel.set_items([("k%d" % i, LONG) for i in range(500)])
        panel.set_detail([(LONG, LONG)] * 9)
        self.settle()
        self.assertEqual(panel.splitter.test_state()["sash_px"], split["sash_px"], "the content moved the sash")
        panel.splitter.set_fractions([0.55])
        self.settle()
        self.assertEqual(settings, {"splitters.items": [0.55]})
        self.assertEqual(panel.test_state()["fractions"], [0.55])
        panel.destroy()
        again = self.host(lambda p: MasterDetailPanel(p, name="items", settings=settings))
        st = again.splitter.test_state()
        self.assertAlmostEqual(st["sash_px"][0], 0.55 * st["size"], delta=2)


# -------------------------------------------------------------------------------- result pages

class ResultPagesTest(PanelCase):
    def top_of(self, panel):
        """The mapped widget on top of the stack (Tk lists children lowest first)."""
        return [w for w in panel.stack.winfo_children() if w.winfo_ismapped()][-1]

    def test_a_switch_raises_a_page_that_was_placed_from_the_start(self):
        got = []
        panel = self.host(lambda p: ResultPages(p, PAGES, on_page=got.append))
        panel.set_state("loaded")
        self.settle()
        self.assertEqual((panel.current, panel.segmented.value), ("summary", "summary"))
        self.assertEqual(panel.segmented.variant, "wrap")
        self.assertIs(self.top_of(panel), panel.page("summary"))
        for key in panel.page_keys:
            page = panel.page(key)
            self.assertEqual(page.winfo_manager(), "place")
            self.assertTrue(page.winfo_ismapped(), "page %r is not mapped under the shown one" % key)
        panel.show("fit")
        self.settle()
        self.assertEqual((panel.current, panel.segmented.value, got), ("fit", "fit", []))
        self.assertIs(self.top_of(panel), panel.page("fit"))
        self.assertTrue(panel.segmented.press("table"))
        self.settle()
        self.assertEqual((panel.current, got), ("table", ["table"]))
        self.assertIs(self.top_of(panel), panel.page("table"))
        self.assertTrue(all(panel.page(k).winfo_ismapped() for k in panel.page_keys))
        with self.assertRaises(KeyError):
            panel.show("nowhere")
        self.assertEqual(panel.current, "table")

    def test_the_words_stay_over_the_stack_when_a_page_is_raised(self):
        panel = self.host(lambda p: ResultPages(p, PAGES, empty_text="Run a fit first"))
        st = panel.test_state()
        self.assertEqual((st["empty_shown"], st["empty_text"]), (True, "Run a fit first"))
        self.assertIs(self.top_of(panel), panel.empty)
        panel.show("groups")
        self.assertIs(self.top_of(panel), panel.empty, "a page was raised over the empty words")
        self.assertEqual(h.box(panel.empty), h.box(panel.stack))
        panel.set_state("loaded")
        self.assertFalse(panel.empty.shown)
        self.assertIs(self.top_of(panel), panel.page("groups"))
        panel.set_state("error", "The fit failed")
        panel.show("fit")
        self.settle()
        self.assertIs(self.top_of(panel), panel.empty)
        self.assertEqual(panel.empty.test_state()["kind"], "error")

    def test_summary_lines_are_fixed_and_follow_the_page(self):
        panel = self.host(lambda p: ResultPages(p, PAGES, summary_lines=2))
        panel.set_state("loaded")
        self.assertEqual(len(panel.summary_slots), 2)
        panel.set_summary("One line")
        self.assertEqual(panel.test_state()["summary_shown"], ["One line", ""])
        panel.set_summary(["a", "b", "c", "d"], "warn")
        st = panel.test_state()
        self.assertEqual((st["summary_shown"], st["summary_more"]), (["a", "+3 more: b; c; d"], 3))
        self.assertEqual(panel.summary_slots[1].test_state()["kind"], "warn")
        panel.set_page_summary("fit", ["Slope 1.02", "Offset 0.3"], "ok")
        self.assertEqual(panel.test_state()["summary_shown"][0], "a", "another page's summary is shown")
        panel.show("fit")
        st = panel.test_state()
        self.assertEqual((st["summary"], st["summary_shown"], st["summary_more"]),
                         (["Slope 1.02", "Offset 0.3"], ["Slope 1.02", "Offset 0.3"], 0))
        self.assertEqual(panel.summary_slots[0].test_state()["kind"], "ok")
        panel.set_state("busy", "Fitting again...")
        self.assertEqual(panel.test_state()["summary_shown"], ["Fitting again...", "Offset 0.3"])
        self.assertEqual(panel.summary_slots[0].test_state()["kind"], "busy")
        self.assertFalse(panel.empty.shown, "busy laid something over the results")
        panel.set_state("loaded")
        self.assertEqual(panel.test_state()["summary_shown"], ["Slope 1.02", "Offset 0.3"])
        panel.set_page_summary("fit", None)
        self.assertEqual(panel.test_state()["summary_shown"][0], "a")
        with self.assertRaises(KeyError):
            panel.set_page_summary("nowhere", "x")
        bare = ResultPages(self.root, ["one", "two"], summary_lines=0)
        bare.set_summary(["a", "b"])
        bare.set_state("busy")
        self.assertEqual((bare.summary_slots, bare.test_state()["summary_more"]), ([], 2))


if __name__ == "__main__":
    unittest.main()
