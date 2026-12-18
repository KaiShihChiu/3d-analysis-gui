"""VirtualTable: its geometry never follows the data, a fill never fits a column, only the rows on
screen are drawn (a million rows repaint inside a frame), sort and filter are right and run as
jobs when the table is large, and each variant does what it says and no more."""
import random
import statistics
import time
import unittest
from tkinter import ttk

from tests.kit import _a_helper as h
from tkkit import theme
from tkkit.widgets.tooltip import ELLIPSIS
from tkkit.widgets.virtualtable import (NO_MATCH_TEXT, SORT_ROW_CELLS, SYNC_CELLS, SYNC_ROWS, Column, ColumnSource,
                                        VirtualTable, compute_view, format_value, rows_as_tsv)

MILLION = 1000000


class MillionRows(object):
    """A row source of a million rows that holds none of them."""

    def __len__(self):
        return MILLION

    def __getitem__(self, i):
        return (i, "name %07d" % i, i * 0.5)


def columns():
    return [Column("n", "N", 8, anchor="e"), Column("name", "Name", 16), Column("value", "Value", 10, anchor="e")]


class TableCase(h.KitCase):
    SIZE = (900, 640)

    def build(self, variant="plain", cols=None, **kw):
        """The table at its asked size (no weight, no stretch) with a neighbour right of it and one
        below it: if the table asked for another size, they would move."""
        f = self.frame = ttk.Frame(self.root)
        f.pack(fill="both", expand=True)
        t = self.table = VirtualTable(f, cols or columns(), variant=variant, **kw)
        t.grid(row=0, column=0, sticky="nw")
        self.right = ttk.Label(f, text="right of the table")
        self.right.grid(row=0, column=1, sticky="nw")
        self.below = ttk.Label(f, text="below the table")
        self.below.grid(row=1, column=0, sticky="nw")
        self.settle()
        return t

    def probe(self):
        t = self.table
        return {"table": t, "header": t.header, "body": t.body, "vsb": t.vsb, "hsb": t.hsb,
                "right": self.right, "below": self.below}

    def snap(self):
        self.settle()
        return h.snapshot(self.probe())

    def click_body(self, view_pos, state=0, times=1):
        """A click (times=2: a double click, which Tk makes of two presses at one place)."""
        t = self.table
        y = int((view_pos - t.top + 0.5) * t.row_h)
        for _ in range(times):
            t.body.event_generate("<ButtonPress-1>", x=theme.P(20), y=y, state=state)
            t.body.event_generate("<ButtonRelease-1>", x=theme.P(20), y=y, state=state)
        self.settle()

    def click_head(self, key):
        t = self.table
        x = 0
        for col in t.columns:
            if col.key == key:
                x += col.width // 2
                break
            x += col.width
        t.header.event_generate("<ButtonPress-1>", x=x, y=theme.P(8))
        t.header.event_generate("<ButtonRelease-1>", x=x, y=theme.P(8))
        self.settle()


class GeometryTest(TableCase):
    """Empty -> a million rows -> three rows -> an error text: nothing of the table moves."""

    def test_nothing_moves_whatever_the_rows(self):
        t = self.build(height_rows=10)
        empty = self.snap()
        req = t.test_state()["req_size"]
        self.assertTrue(all(box[4] for box in empty.values()), "every part is mapped from the start: %s" % empty)
        self.assertEqual(empty["body"][3], 10 * t.row_h + 2 * theme.P(theme.SIZE["border"]))
        states = [("a million rows", lambda: t.set_rows(MillionRows())),
                  ("three rows", lambda: t.set_rows([(1, "a", 1.0), (2, "b", 2.0), (3, "c", 3.0)])),
                  ("wide rows", lambda: t.set_rows([(1, "a text far wider than its column " * 6, 1.0)])),
                  ("an error", lambda: (t.set_rows(()), t.set_empty_text(
                      "Could not read the file: it holds no table, and this message is long " * 3))),
                  ("busy", lambda: t.set_busy("Loading...")),
                  ("fitted", lambda: (t.set_rows(MillionRows()), t.fit_columns()))]
        for name, change in states:
            change()
            self.assert_no_move(empty, self.snap(), name)
            st = t.test_state()
            self.assertEqual(st["req_size"], req, name)
            self.assertTrue(st["vsb_mapped"] and st["hsb_mapped"], name)

    def test_scrollbar_room_is_reserved_before_any_row(self):
        t = self.build()
        st = t.test_state()
        self.assertTrue(st["vsb_mapped"] and st["hsb_mapped"])
        width0 = st["body_size"][0]
        t.set_rows(MillionRows())
        self.settle()
        self.assertEqual(t.test_state()["body_size"][0], width0, "the canvas keeps its width when rows arrive")

    def test_height_is_height_rows_not_the_row_count(self):
        t = self.build(height_rows=6)
        self.assertEqual(t.body.winfo_reqheight(), 6 * t.row_h + 2 * theme.P(theme.SIZE["border"]))
        t.set_rows([(i, "r", 0.0) for i in range(500)])
        self.settle()
        self.assertEqual(t.body.winfo_reqheight(), 6 * t.row_h + 2 * theme.P(theme.SIZE["border"]))

    def test_messages_are_drawn_not_gridded(self):
        t = self.build()
        self.assertEqual(t.test_state()["empty_text"], "No rows")
        t.set_empty_text("Could not read the file")
        self.assertEqual(t.test_state()["empty_text"], "Could not read the file")
        t.set_rows([(1, "a", 1.0)])
        self.assertEqual(t.test_state()["empty_text"], "")
        t.set_busy("Loading...")
        self.assertEqual(t.test_state()["busy"], "Loading...")
        self.assertEqual(sorted(str(w) for w in t.grid_slaves()),
                         sorted(str(w) for w in (t.header, t.body, t.vsb, t.hsb)))


class GeometryAt125Test(GeometryTest):
    SCALE = 1.25


class ColumnWidthTest(TableCase):
    """Columns are sized once; a fill never fits; fit_columns() is the application's explicit call."""

    def test_fill_never_fits(self):
        t = self.build()
        widths = t.column_widths()
        char = theme.char_w("body")
        pad = theme.P(theme.SIZE["cell_pad"])
        self.assertEqual(widths["name"], int(round(16 * char)) + 2 * pad)
        for rows in ([(1, "short", 1.0)], [(1, "a name much longer than sixteen characters", 2.0)] * 50,
                     [(i, "name %07d of a row among twenty thousand" % i, i * 0.5) for i in range(20000)]):
            t.set_rows(rows)
            t.refresh()
            t.set_filter("1")
            t.sort_by("n", False)
            t.set_filter("")
            t.sort_by(None)
            self.settle()
            self.assertEqual(t.column_widths(), widths)
        self.assertEqual(t.test_state()["fit_count"], 0)

    def test_fit_columns_is_explicit_and_counted(self):
        t = self.build()
        t.set_rows([(1, "a name much longer than sixteen characters", 2.0)] * 5)
        before = t.column_widths()
        t.fit_columns()
        after = t.column_widths()
        self.assertEqual(t.test_state()["fit_count"], 1)
        self.assertGreater(after["name"], before["name"])
        self.assertEqual(t.cell_text(0, "name"), "a name much longer than sixteen characters")
        t.set_rows([(1, "x", 2.0)])
        self.assertEqual(t.column_widths(), after, "the next fill keeps the fitted widths")
        self.assertEqual(t.test_state()["fit_count"], 1)

    def test_tuple_columns_and_set_columns(self):
        t = self.build(cols=[("a", "A", 6), ("b", "B", 6)])
        self.assertEqual(t.test_state()["columns"], ["a", "b"])
        size = self.snap()
        t.set_columns([Column("x", "X", 30), Column("y", "Y", 30), Column("z", "Z", 30)])
        t.set_rows([(1, 2, 3)])
        self.assertEqual(t.test_state()["columns"], ["x", "y", "z"])
        self.assert_no_move(size, self.snap(), "other columns keep the table's size")
        self.assertEqual(t.test_state()["visible"], [["1", "2", "3"]])

    def test_header_drag_changes_one_width(self):
        t = self.build()
        before = t.column_widths()
        x = before["n"]                                    # the border right of the first column
        t.header.event_generate("<ButtonPress-1>", x=x, y=theme.P(8))
        t.header.event_generate("<B1-Motion>", x=x + theme.P(40), y=theme.P(8))
        t.header.event_generate("<ButtonRelease-1>", x=x + theme.P(40), y=theme.P(8))
        after = t.column_widths()
        self.assertEqual(after["n"], before["n"] + theme.P(40))
        self.assertEqual(after["name"], before["name"])
        self.assertIsNone(t.sort, "a drag of a border is not a click on the header")


class CutTest(TableCase):
    """A cell's text never passes its column: it ends in an ellipsis and stays inside."""

    def test_cut_cells_end_with_an_ellipsis_inside_the_column(self):
        texts = ["W" * 40, "i" * 200, "MMMM wide and narrow iiii " * 4, "0123456789" * 8,
                 "C:/data/2026/measurements/run 14/result_table_final.csv"]
        t = self.build(cols=[Column("end", "End", 9), Column("mid", "Middle", 14, cut="middle")])
        t.set_rows([(s, s) for s in texts] + [("fits", "fits")])
        pad = theme.P(theme.SIZE["cell_pad"])
        for i, s in enumerate(texts):
            for key in ("end", "mid"):
                shown = t.cell_text(i, key)
                room = t.column_widths()[key] - 2 * pad
                self.assertIn(ELLIPSIS, shown, (key, s))
                self.assertLessEqual(theme.measure(shown, "body"), room, (key, shown))
            self.assertTrue(t.cell_text(i, "end").endswith(ELLIPSIS))
            mid = t.cell_text(i, "mid")
            head, tail = mid.split(ELLIPSIS)
            self.assertTrue(s.startswith(head) and s.endswith(tail), mid)
        self.assertEqual(t.cell_text(len(texts), "end"), "fits")
        self.assertEqual(t.test_state()["visible"][0], [t.cell_text(0, "end"), t.cell_text(0, "mid")])

    def test_header_title_is_cut_and_its_tip_holds_it(self):
        t = self.build(cols=[Column("a", "A title far longer than its column", 6),
                             Column("b", "B", 6, tip="what B counts")])

        class Event(object):
            y = 2

        e = Event()
        e.x = theme.P(10)
        self.assertEqual(t.head_tip(e), "A title far longer than its column")
        e.x = t.column_widths()["a"] + theme.P(10)
        self.assertEqual(t.head_tip(e), "B: what B counts")

    def test_format_value(self):
        self.assertEqual([format_value(v) for v in (None, float("nan"), 1.5, 3, "x", 1234567.891)],
                         ["", "", "1.5", "3", "x", "1.23457e+06"])


class MillionRowsTest(TableCase):
    """Only the rows on screen exist as canvas items, so a million rows repaint like a hundred."""

    def test_only_visible_rows_are_drawn(self):
        t = self.build(height_rows=12)
        items_empty = t.test_state()["body_items"]
        t.set_rows(MillionRows())
        self.settle()
        st = t.test_state()
        on_screen = st["rows_box"][3] // t.row_h          # whole rows: half a row is not drawn
        self.assertEqual(st["body_items"], items_empty, "the item pool does not grow with the rows")
        self.assertEqual(on_screen, 12)
        self.assertEqual(st["body_items"], on_screen * (1 + len(t.columns)) + 1)
        self.assertEqual(len(st["visible"]), on_screen)
        self.assertEqual(st["visible"][0], ["0", "name 0000000", "0"])
        self.assertEqual((st["shown"], st["total"]), (MILLION, MILLION))

    def test_scroll_to_the_end_shows_the_last_row(self):
        t = self.build(height_rows=12)
        t.set_rows(MillionRows())
        self.settle()
        t.set_top(MILLION)
        self.settle()
        st = t.test_state()
        self.assertEqual(st["top"], MILLION - 12)
        self.assertEqual(st["visible"][11][0], str(MILLION - 1))
        t.yview("moveto", "0.5")
        self.settle()
        self.assertEqual(t.test_state()["visible"][0][0], str(MILLION // 2))

    def test_repaint_of_a_million_rows_is_inside_a_frame(self):
        t = self.build(height_rows=20)
        t.set_rows(MillionRows())
        self.settle()
        rnd = random.Random(7)
        times = []
        for _ in range(30):
            t.set_top(rnd.randrange(MILLION))
            times.append(t.repaint())           # every visible cell changes: the worst repaint
        self.settle()
        median = statistics.median(times)
        self.assertEqual(t.test_state()["last_repaint_ms"], t.last_repaint_ms)
        h.budget(self, median, 16.0, "VirtualTable repaint of 1,000,000 rows, 20 visible, median of 30")


class SortFilterTest(TableCase):
    def small(self):
        return [(3, "c", 0.3), (None, "x", 0.0), (1, "a", 0.1), (float("nan"), "y", 0.0), (2, "b", 0.2)]

    def test_small_sort_is_synchronous_and_puts_missing_last(self):
        t = self.build(variant="sortable")
        t.set_rows(self.small())
        t.sort_by("n", ascending=False)
        st = t.test_state()                      # no pump: it is done already
        self.assertEqual(st["sort"], ("n", False))
        self.assertEqual([r[1] for r in st["visible"]], ["c", "b", "a", "x", "y"])
        t.sort_by("n", ascending=True)
        self.assertEqual([r[1] for r in t.test_state()["visible"]], ["a", "b", "c", "x", "y"])
        t.sort_by("name", ascending=False)
        self.assertEqual([r[1] for r in t.test_state()["visible"]], ["y", "x", "c", "b", "a"])
        t.sort_by(None)
        self.assertEqual([r[1] for r in t.test_state()["visible"]], ["c", "x", "a", "y", "b"])

    def test_filter_shrinks_the_view_and_tells_the_owner(self):
        seen = []
        t = self.build(on_view=lambda shown, total: seen.append((shown, total)))
        t.set_rows([(i, "name %d" % i, i * 1.0) for i in range(100)])
        self.assertEqual(seen[-1], (100, 100))
        t.set_filter("NAME 1")
        self.assertEqual(t.counts(), (11, 100))
        self.assertEqual(seen[-1], (11, 100))
        self.assertEqual(t.filter_text, "NAME 1")
        self.assertEqual(t.test_state()["visible"][0][1], "name 1")
        t.set_filter("no such text")
        st = t.test_state()
        self.assertEqual((st["shown"], st["empty_text"]), (0, NO_MATCH_TEXT))
        self.assertEqual(seen[-1], (0, 100))
        t.set_filter("")
        self.assertEqual(t.counts(), (100, 100))
        self.assertEqual(t.test_state()["empty_text"], "")

    def test_filter_and_sort_survive_a_fill(self):
        t = self.build(variant="sortable")
        t.set_rows([(i, "name %d" % i, 0.0) for i in range(50)])
        t.set_filter("name 4")
        t.sort_by("n", False)
        t.set_rows([(i, "name %d" % i, 0.0) for i in range(60)])
        st = t.test_state()
        self.assertEqual((st["filter"], st["sort"]), ("name 4", ("n", False)))
        self.assertEqual([r[0] for r in st["visible"]][:3], ["49", "48", "47"])

    def test_compute_view_tracks_a_row(self):
        rows = [(5, "e"), (1, "a"), (3, "c")]
        view, pos = compute_view(rows, "", (0, True), [format_value, format_value], track=0)
        self.assertEqual((list(view), pos), ([1, 2, 0], 2))
        view, pos = compute_view(rows, "c", None, [format_value, format_value], track=0)
        self.assertEqual((list(view), pos), ([2], None))


class JobSortTest(TableCase):
    """Above SYNC_ROWS a sort or a filter runs as a job; the old rows stay; the newest request wins."""

    def setUp(self):
        super(JobSortTest, self).setUp()
        from tkkit.runtime.jobs import JobManager
        self.jobs = JobManager(None, workers=2)
        self.addCleanup(self.jobs.shutdown, True)
        n = SYNC_ROWS + 10000
        self.n = n
        self.source = ColumnSource([list(range(n)), ["name %d" % i for i in range(n)], [i * 0.5 for i in range(n)]])

    def test_large_sort_runs_as_a_job_and_shows_the_busy_word(self):
        seen = []
        t = self.build(variant="sortable", jobs=self.jobs, on_view=lambda s, n: seen.append((s, n)))
        t.set_rows(self.source)
        self.settle()
        calls = len(seen)
        t.sort_by("n", ascending=False)
        st = t.test_state()
        self.assertEqual(st["busy"], "Sorting...")
        self.assertEqual(st["visible"][0][0], "0", "the old rows stay on screen while the job runs")
        self.assertEqual(len(seen), calls)
        self.assertTrue(self.wait_for(lambda: t.test_state()["busy"] == "", 20.0, jobs=self.jobs))
        st = t.test_state()
        self.assertEqual(st["visible"][0][0], str(self.n - 1))
        self.assertEqual(len(seen), calls + 1)

    def test_latest_request_wins(self):
        seen = []
        t = self.build(variant="sortable", jobs=self.jobs, on_view=lambda s, n: seen.append((s, n)))
        t.set_rows(self.source)
        self.settle()
        calls = len(seen)
        t.sort_by("n", ascending=True)
        t.sort_by("value", ascending=False)
        t.sort_by("n", ascending=False)
        self.assertTrue(self.wait_for(lambda: t.test_state()["busy"] == "" and not self.jobs.active_jobs(),
                                      20.0, jobs=self.jobs))
        self.pump(50)
        self.jobs.poll(8.0)
        self.assertEqual(t.test_state()["visible"][0][0], str(self.n - 1))
        self.assertEqual(len(seen), calls + 1, "only the newest of three requests was applied")

    def test_large_filter_runs_as_a_job(self):
        t = self.build(jobs=self.jobs)
        t.set_rows(self.source)
        t.set_filter("name 2999")
        self.assertEqual(t.test_state()["busy"], "Filtering...")
        self.assertEqual(t.counts(), (self.n, self.n))
        self.assertTrue(self.wait_for(lambda: t.test_state()["busy"] == "", 30.0, jobs=self.jobs))
        self.assertEqual(t.counts(), (11, self.n))
        t.set_filter("")
        self.assertEqual(t.counts(), (self.n, self.n))

    def test_destroy_cancels_its_job(self):
        t = self.build(variant="sortable", jobs=self.jobs)
        t.set_rows(self.source)
        t.sort_by("name", ascending=True)
        t.destroy()
        self.assertTrue(self.wait_for(lambda: not self.jobs.active_jobs(), 20.0, jobs=self.jobs))
        self.pump(30)                              # no callback reaches the destroyed table


WIDE = 34


def wide_columns(n=WIDE):
    return [Column("name", "Name", 12)] + [Column("f%02d" % j, "f%02d" % j, 8, anchor="e") for j in range(1, n)]


def wide_rows(rows, n=WIDE):
    """Names, whole numbers and fractions: the texts a filter is slowest on."""
    return [tuple(("row_%05d" % i) if j == 0 else (i * j if j % 3 == 0 else i * 0.37 + j) for j in range(n))
            for i in range(rows)]


class CellLimitTest(TableCase):
    """What runs on the calling thread is decided by the cells it has to read (rows x columns for a
    filter or a copy, a few cells' worth a row for a sort), never by the rows alone: 19,999 rows of
    34 columns are 680,000 cells."""

    def setUp(self):
        super(CellLimitTest, self).setUp()
        from tkkit.runtime.jobs import JobManager
        self.jobs = JobManager(None, workers=2)
        self.addCleanup(self.jobs.shutdown, True)

    def idle(self, t):
        self.assertTrue(self.wait_for(lambda: t.test_state()["busy"] == "" and not self.jobs.active_jobs(),
                                      30.0, jobs=self.jobs))

    def test_19999_rows_of_34_columns_are_filtered_sorted_and_copied_as_jobs(self):
        copied = []
        t = self.build(variant="selectable", cols=wide_columns(), jobs=self.jobs)
        t.to_clipboard = copied.append
        n = 19999
        t.set_rows(wide_rows(n))
        self.settle()
        t0 = time.perf_counter()
        t.set_filter("row_1999")
        took = (time.perf_counter() - t0) * 1000.0
        self.assertEqual(t.test_state()["busy"], "Filtering...", "680,000 cells were searched on the Tk thread")
        self.assertEqual(t.counts(), (n, n), "the old rows stay until the job is done")
        self.idle(t)
        self.assertEqual(t.counts(), (9, n))               # row_19990 to row_19998
        t.set_filter("")
        t.sort_by("f01", ascending=False)
        self.assertEqual(t.test_state()["busy"], "Sorting...")
        self.idle(t)
        self.assertEqual(t.test_state()["visible"][0][0], "row_19998")
        t.select_all()
        t.copy_selection()
        self.assertEqual(t.test_state()["busy"], "Copying 19,999 rows...")
        self.idle(t)
        self.assertEqual(copied[-1].count("\n"), n + 1)
        h.budget(self, took, 16.0, "set_filter on 19,999 rows of 34 columns, until the call returns")

    def test_the_limit_is_in_cells_and_each_table_has_its_own(self):
        t = self.build(variant="sortable", cols=wide_columns(), jobs=self.jobs)
        self.assertEqual(t.sync_cells, SYNC_CELLS)
        n = SYNC_CELLS // WIDE
        t.set_rows(wide_rows(n))
        t.set_filter("row_0001")
        self.assertEqual((t.test_state()["busy"], t.counts()), ("", (10, n)), "at the limit: done in the call")
        t.set_filter("")
        t.set_rows(wide_rows(n + 1))
        t.set_filter("row_0001")
        self.assertEqual((t.test_state()["busy"], t.counts()), ("Filtering...", (n + 1, n + 1)))
        self.idle(t)
        self.assertEqual(t.counts(), (10, n + 1))
        t.set_filter("")
        t.sort_by("f01", ascending=False)                  # a row sorted is SORT_ROW_CELLS cells
        self.assertEqual(t.test_state()["busy"], "", "%d rows are sorted in the call" % (n + 1))
        self.assertEqual(t.test_state()["visible"][0][0], "row_%05d" % n)
        t.sync_cells = 10                                   # this table: everything as a job
        t.sort_by("f01", ascending=True)
        self.assertEqual(t.test_state()["busy"], "Sorting...")
        self.idle(t)
        self.assertEqual(t.test_state()["visible"][0][0], "row_00000")
        t.sync_cells = 40 * SYNC_CELLS                      # ... or all of it in the call
        t.set_filter("row_0002")
        self.assertEqual((t.test_state()["busy"], t.counts()), ("", (10, n + 1)))

    def test_a_table_can_be_made_with_its_limit(self):
        t = self.build(cols=columns(), jobs=self.jobs, sync_cells=5)
        self.assertEqual(t.sync_cells, 5)
        t.set_rows([(1, "a", 1.0), (2, "b", 2.0)])
        t.set_filter("a")
        self.assertEqual(t.test_state()["busy"], "Filtering...")
        self.idle(t)
        self.assertEqual(t.counts(), (1, 2))

    def test_what_is_done_in_the_call_at_the_limit_is_inside_a_frame(self):
        t = self.build(variant="sortable", cols=wide_columns(), jobs=self.jobs)
        t.set_rows(wide_rows(SYNC_CELLS // WIDE))
        self.settle()
        filters, sorts = [], []
        for i in range(7):
            t0 = time.perf_counter()
            t.set_filter("no row holds this %d" % i)        # every cell is read
            filters.append((time.perf_counter() - t0) * 1000.0)
            self.assertEqual((t.test_state()["busy"], t.counts()[0]), ("", 0))
        t.set_filter("")
        narrow = self.narrow = VirtualTable(self.frame, columns(), variant="sortable", jobs=self.jobs)
        narrow.grid(row=2, column=0, sticky="nw")
        n = SYNC_CELLS // SORT_ROW_CELLS
        narrow.set_rows([((i * 7919) % n, "name %d" % i, i * 0.5) for i in range(n)])
        self.settle()
        for i in range(7):
            t0 = time.perf_counter()
            narrow.sort_by("n", ascending=bool(i % 2))
            sorts.append((time.perf_counter() - t0) * 1000.0)
            self.assertEqual(narrow.test_state()["busy"], "")
        print("\n  in the call at %d cells: filter %s ms, sort of %d rows %s ms" % (
            SYNC_CELLS, ", ".join("%.1f" % v for v in filters), n, ", ".join("%.1f" % v for v in sorts)), end="")
        h.budget(self, max(statistics.median(filters), statistics.median(sorts)), 16.0,
                 "a filter of %d cells or a sort of %d rows with its repaint, median of 7" % (SYNC_CELLS, n))


class ColumnsAndRowsTest(TableCase):
    """Other columns come with other rows: one call takes both, and `set_columns` alone never
    paints rows against columns they do not have."""

    def rows5(self, n=40):
        return [(i, "name %d" % i, i * 0.5, "x%d" % i, -i) for i in range(n)]

    def cols5(self):
        return columns() + [Column("x", "X", 6), Column("neg", "Neg", 6, anchor="e")]

    def test_set_table_replaces_columns_and_rows_together(self):
        seen = []
        t = self.build(variant="selectable", cols=self.cols5(), on_view=lambda s, n: seen.append((s, n)))
        t.set_rows(self.rows5())
        t.sort_by("neg", ascending=True)
        t.set_filter("name 3")
        t.select([30, 31])
        t.set_top(4)
        size = self.snap()
        calls = len(seen)
        t.set_table([Column("k", "K", 6), Column("v", "V", 30)], [(1, "a"), (2, "b")])
        st = t.test_state()
        self.assertEqual(st["columns"], ["k", "v"])
        self.assertEqual((st["sort"], st["top"], st["selection"], st["current"]), (None, 0, [], None))
        # the filter is the owner's field: it stays and is applied to the new rows, as in set_rows
        self.assertEqual((st["filter"], st["shown"], st["total"], st["empty_text"]), ("name 3", 0, 2, NO_MATCH_TEXT))
        self.assertEqual(seen[calls:], [(0, 2)], "the owner is told once")
        self.assert_no_move(size, self.snap(), "other columns and rows keep the table's size")
        t.set_filter("")
        self.assertEqual(t.test_state()["visible"], [["1", "a"], ["2", "b"]])
        t.set_table(self.cols5(), self.rows5(3))            # wider again
        self.assertEqual(t.test_state()["visible"][2], ["2", "name 2", "1", "x2", "-2"])

    def test_set_columns_alone_keeps_rows_that_fit_and_empties_rows_that_do_not(self):
        t = self.build(cols=columns())
        t.set_rows([(1, "a", 1.0), (2, "b", 2.0)])
        t.set_columns([Column("n", "N", 8), Column("name", "Name", 16)])
        self.assertEqual(t.test_state()["visible"], [["1", "a"], ["2", "b"]], "rows of three cells fit two columns")
        t.set_columns(self.cols5())                         # rows of three cells, five columns
        st = t.test_state()
        self.assertEqual((st["columns"], st["total"], st["visible"]), (["n", "name", "value", "x", "neg"], 0, []))
        self.assertEqual(st["empty_text"], "No rows")
        t.set_rows(self.rows5(2))
        self.assertEqual(t.test_state()["visible"][1], ["1", "name 1", "0.5", "x1", "-1"])

    def test_a_job_of_the_old_rows_does_not_reach_the_new_table(self):
        from tkkit.runtime.jobs import JobManager
        jobs = JobManager(None, workers=2)
        self.addCleanup(jobs.shutdown, True)
        t = self.build(variant="sortable", cols=columns(), jobs=jobs)
        n = SYNC_ROWS + 10000
        t.set_rows(ColumnSource([list(range(n)), ["name %d" % i for i in range(n)], [i * 0.5 for i in range(n)]]))
        t.sort_by("n", ascending=False)
        self.assertEqual(t.test_state()["busy"], "Sorting...")
        t.set_table([Column("k", "K", 6), Column("v", "V", 30)], [(1, "a"), (2, "b")])
        self.assertEqual(t.test_state()["busy"], "")
        self.assertTrue(self.wait_for(lambda: not jobs.active_jobs(), 20.0, jobs=jobs))
        self.pump(50)
        jobs.poll(8.0)
        self.assertEqual(t.test_state()["visible"], [["1", "a"], ["2", "b"]])


class WholeRowsTest(TableCase):
    """A table stretched to a height that is no whole number of rows shows whole rows only: the
    last one ends above the horizontal bar, and the header ends where the rows end."""

    SIZE = (900, 640)
    EXTRA = 0.5                    # of a row: what the table gets beyond twelve rows

    def stretched(self, cols=None, **kw):
        f = self.frame = ttk.Frame(self.root)
        f.pack(fill="both", expand=True)
        self.holder = ttk.Frame(f)
        self.holder.grid(row=0, column=0, sticky="nw")
        self.holder.columnconfigure(0, weight=1)
        self.holder.rowconfigure(0, weight=1)
        t = self.table = VirtualTable(self.holder, cols or columns(), height_rows=12, **kw)
        t.grid(row=0, column=0, sticky="nsew")
        self.root.update_idletasks()
        self.holder.configure(width=theme.P(520), height=t.winfo_reqheight() + int(self.EXTRA * t.row_h))
        self.holder.grid_propagate(False)
        self.settle()
        return t

    def root_box(self, widget):
        return (widget.winfo_rootx(), widget.winfo_rooty(), widget.winfo_rootx() + widget.winfo_width(),
                widget.winfo_rooty() + widget.winfo_height())

    def row_box(self, t, pos):
        """The box of the row at view position `pos` on the screen, from its first and last cell."""
        row = t.view_row(pos)
        first, last = t.cell_box(row, 0), t.cell_box(row, len(t.columns) - 1)
        self.assertIsNotNone(first, "row %d is not on screen" % pos)
        x, y = t.body.winfo_rootx(), t.body.winfo_rooty()
        return (x + first[0], y + first[1], x + last[0] + last[2], y + first[1] + first[3])

    def test_the_last_row_shown_is_whole_and_ends_above_the_bar(self):
        t = self.stretched()
        t.set_rows(MillionRows())
        self.settle()
        st = t.test_state()
        ring = theme.P(theme.SIZE["border"])
        inner = st["body_size"][1] - 2 * ring
        self.assertNotEqual(inner % t.row_h, 0, "the premise: the body is no whole number of rows high")
        full = inner // t.row_h
        self.assertEqual(len(st["visible"]), full, "a row that does not fit whole is not drawn")
        self.assertEqual(st["body_items"], full * (1 + len(t.columns)) + 1)
        body, bar = self.root_box(t.body), self.root_box(t.hsb)
        last = self.row_box(t, t.top + full - 1)
        self.assertLessEqual(last[3], body[3] - ring, "the last row ends inside the rows' area")
        self.assertLessEqual(last[3], bar[1], "the last row ends above the horizontal bar")
        self.assertEqual(last[3] - last[1], t.row_h)
        self.assertEqual(self.row_box(t, t.top)[1], body[1] + ring, "the first row starts under the ring")
        self.assertIsNone(t.cell_box(t.view_row(t.top + full), 0), "the next row is not on screen")
        area = t.rows_box()
        self.assertEqual(area, (ring, ring, st["body_size"][0] - 2 * ring, full * t.row_h))
        for item in t.body.find_all():
            if t.body.type(item) == "text" and t.body.itemcget(item, "text") and item != t._msg_id:
                self.assertLessEqual(t.body.bbox(item)[3], full * t.row_h, t.body.itemcget(item, "text"))

    def test_the_end_of_the_rows_is_reached_with_the_last_row_whole(self):
        t = self.stretched(variant="selectable")
        t.set_rows(MillionRows())
        self.settle()
        full = len(t.test_state()["visible"])
        t.set_top(MILLION)
        self.settle()
        st = t.test_state()
        self.assertEqual(st["top"], MILLION - full)
        self.assertEqual(st["visible"][-1][0], str(MILLION - 1))
        last = self.row_box(t, MILLION - 1)
        self.assertLessEqual(last[3], self.root_box(t.hsb)[1])
        # a click under the last whole row is on no row
        self.table.body.event_generate("<ButtonPress-1>", x=theme.P(20), y=last[3] - t.body.winfo_rooty() + 2)
        self.settle()
        self.assertEqual(t.selection(), [])
        t.move_cursor("end")
        self.settle()
        self.assertEqual(t.selection(), [MILLION - 1])
        self.assertIsNotNone(t.cell_box(MILLION - 1, 0), "the cursor row is whole on screen")

    def test_the_header_ends_where_the_rows_end(self):
        t = self.stretched(cols=wide_columns())
        t.set_rows(wide_rows(60))
        self.settle()
        ring = theme.P(theme.SIZE["border"])
        head, body, bar, side = (self.root_box(w) for w in (t.header, t.body, t.hsb, t.vsb))
        self.assertEqual((head[0], head[2]), (body[0] + ring, body[2] - ring),
                         "the header starts and ends with the rows' area")
        self.assertLessEqual(head[2], side[0], "the header ends left of the vertical bar's column")
        self.assertEqual(head[3], body[1], "the header sits on the rows' area")
        row = self.row_box(t, t.top)
        xs = t._col_x()
        self.assertEqual(row[0], head[0], "the first cell starts where the first title's column starts")
        self.assertEqual(t.body.winfo_rootx() + t.cell_box(t.view_row(0), 3)[0], head[0] + xs[3],
                         "a column's cells stand under its title")
        t.xview("moveto", 1.0)                              # the far right: titles and cells in step
        self.settle()
        self.assertEqual(t.header.xview(), t.body.xview())
        self.assertEqual(t.body.winfo_rootx() + t.cell_box(t.view_row(0), WIDE - 1)[0],
                         head[0] + xs[WIDE - 1] - int(t.header.canvasx(0)))
        self.assertEqual(int(t.header.canvasx(t.header.winfo_width())), xs[-1], "the last column ends with the header")


class WholeRowsAt125Test(WholeRowsTest):
    SCALE = 1.25
    EXTRA = 0.7


class VariantTest(TableCase):
    def rows(self):
        return [(i, "name %d" % i, i * 0.5) for i in range(40)]

    def test_plain_ignores_header_and_row_clicks(self):
        t = self.build(variant="plain")
        t.set_rows(self.rows())
        self.settle()
        self.click_head("n")
        self.assertFalse(t.click_header("n"))
        self.assertIsNone(t.sort)
        self.click_body(2)
        t.select([3])
        t.select_all()
        self.assertEqual(t.test_state()["selection"], [])
        t.move_cursor(5)
        self.settle()
        self.assertEqual(t.top, 5, "the arrow keys scroll a table without selection")

    def test_sortable_sorts_on_a_header_click_and_selects_nothing(self):
        t = self.build(variant="sortable")
        t.set_rows(self.rows())
        self.settle()
        self.click_head("n")
        self.assertEqual(t.sort, ("n", True))
        self.click_head("n")
        self.assertEqual(t.sort, ("n", False))
        self.assertEqual(t.test_state()["visible"][0][0], "39")
        self.click_head("name")
        self.assertEqual(t.sort, ("name", True))
        self.click_body(2)
        self.assertEqual(t.test_state()["selection"], [])

    def test_selectable_selects_copies_and_activates(self):
        picked, activated, copied = [], [], []
        t = self.build(variant="selectable", on_activate=activated.append)
        t.on_select = lambda: picked.append(t.selection())
        t.to_clipboard = copied.append
        t.set_rows(self.rows())
        self.settle()
        self.click_body(2)
        self.assertEqual((t.selection(), t.current()), ([2], 2))
        self.click_body(4, state=0x0004)                 # Ctrl
        self.assertEqual(t.selection(), [2, 4])
        self.click_body(6, state=0x0001)                 # Shift: from the anchor
        self.assertEqual(t.selection(), [4, 5, 6])
        self.assertEqual(picked[-1], [4, 5, 6])
        t.move_cursor(1)
        self.assertEqual(t.selection(), [7])
        t.move_cursor(2, extend=True)
        self.assertEqual(t.selection(), [7, 8, 9])
        t.move_cursor("end")
        self.settle()
        self.assertEqual((t.selection(), t.is_selected(39)), ([39], True))
        self.assertGreater(t.top, 0, "the cursor row is scrolled into view")
        t.move_cursor("home")
        t.select([1, 3])
        t.copy_selection()
        self.assertEqual(copied[-1], "N\tName\tValue\n1\tname 1\t0.5\n3\tname 3\t1.5\n")
        t.select_all()
        self.assertEqual(len(t.selection()), 40)
        t.clear_selection()
        self.assertEqual(t.selection(), [])
        self.settle()
        self.click_body(1, times=2)
        self.assertEqual(activated, [1])
        self.click_head("n")
        self.click_head("n")
        self.assertEqual(t.sort, ("n", False))
        self.assertEqual(rows_as_tsv([(1, "a\tb", 2.0)], range(1), None, t.columns), "N\tName\tValue\n1\ta b\t2\n")

    def test_selection_follows_the_rows_through_a_sort(self):
        t = self.build(variant="selectable")
        t.set_rows(self.rows())
        self.settle()
        t.select([5])
        t.sort_by("n", ascending=False)
        self.settle()
        self.assertEqual((t.selection(), t.current()), ([5], 5))
        box = t.cell_box(5, 0)
        self.assertIsNotNone(box, "the selected row is kept in view")
        self.assertEqual(t.cell_at(box[0] + 2, box[1] + 2), (5, 0))

    def test_unknown_variant_is_refused(self):
        with self.assertRaises(ValueError):
            VirtualTable(self.root, columns(), variant="editable")


if __name__ == "__main__":
    unittest.main()
