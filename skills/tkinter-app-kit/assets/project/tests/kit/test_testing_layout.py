"""tkkit.testing.layout: a widget that moves between two states is named with the pixels it moved;
a layout that keeps its place passes; children outside their parent, cut texts and changed column
widths are found. Plain tkinter widgets only: the probe needs nothing of the kit.
"""
import collections
import tkinter as tk
import unittest
from tkinter import ttk

from tkkit.testing import harness, layout, watch

WATCH = None
Rect = collections.namedtuple("Rect", "x0 y0 x1 y1")


def setUpModule():
    global WATCH
    WATCH = watch.begin()


def tearDownModule():
    watch.end(WATCH, __name__)


class Panel(object):
    """A notice above a body. `reserve` keeps the notice's room when it is hidden (the stable
    way); without it the notice is taken out of the grid and the body moves up."""

    def __init__(self, root, reserve):
        self.reserve = reserve
        self.frame = tk.Frame(root)
        self.frame.pack(fill="both", expand=True)
        self.frame.columnconfigure(0, weight=1)
        self.frame.rowconfigure(1, weight=1)
        self.notice = tk.Label(self.frame, text="3 rows were left out", anchor="w")
        self.notice.grid(row=0, column=0, sticky="ew")
        # the body asks for a real size: a grid whose content asks for 1 x 1 pixel is not laid
        # out again by Tk when a row empties, and nothing would move
        self.body = tk.Frame(self.frame, background="#dde", width=200, height=120)
        self.body.grid(row=1, column=0, sticky="nsew")
        self.frame.update_idletasks()
        if reserve:
            self.frame.rowconfigure(0, minsize=self.notice.winfo_reqheight())
        self.show_notice(False)

    def show_notice(self, shown):
        if shown:
            self.notice.grid()
        else:
            self.notice.grid_remove()

    def widgets(self):
        return {"panel": self.frame, "panel.notice": self.notice, "panel.body": self.body}


class MoveTest(harness.HeadlessCase):
    SIZE = (640, 400)

    def record_two_states(self, reserve):
        panel = Panel(self.root, reserve)
        probe = layout.LayoutProbe(self.root)
        probe.record("empty", panel.widgets())
        panel.show_notice(True)
        probe.record("loaded", panel.widgets())
        return panel, probe

    def test_a_widget_that_moves_is_named_with_its_pixels_and_the_two_states(self):
        panel, probe = self.record_two_states(reserve=False)
        height = panel.notice.winfo_height()
        self.assertGreater(height, 5)
        rows = probe.diff("empty", "loaded", allow=("panel.notice",))
        self.assertEqual([r["name"] for r in rows], ["panel.body"])
        row = rows[0]
        self.assertEqual(row["kind"], "moved and resized")
        self.assertEqual((row["dx"], row["dy"], row["dw"], row["dh"]), (0, height, 0, -height))
        self.assertEqual((row["from"], row["to"]), ("empty", "loaded"))
        self.assertIn("panel.body: moved +0 px across, +%d px down" % height, row["text"])
        self.assertIn("between 'empty' and 'loaded'", row["text"])
        with self.assertRaises(AssertionError) as caught:
            probe.assert_stable(self, allow=("panel.notice",))
        self.assertIn("panel.body", str(caught.exception))
        self.assertIn("+%d px down" % height, str(caught.exception))

    def test_a_layout_that_keeps_its_place_passes(self):
        _, probe = self.record_two_states(reserve=True)
        self.assertEqual(probe.diff("empty", "loaded", allow=("panel.notice",)), [])
        probe.assert_stable(self, allow=("panel.notice",))
        self.assertIn("0 difference(s), 1 allowed", probe.text(allow=("panel.notice",)))

    def test_a_widget_that_appears_is_a_difference_unless_allowed(self):
        _, probe = self.record_two_states(reserve=True)
        rows = probe.diff("empty", "loaded")
        self.assertEqual([(r["name"], r["kind"]) for r in rows], [("panel.notice", "appeared")])
        back = layout.compare(probe.states["loaded"], probe.states["empty"])
        self.assertEqual([r["kind"] for r in back], ["disappeared"])
        allowed = probe.rows(allow=("panel.*",))
        self.assertTrue(allowed and all(r["allowed"] for r in allowed), "allowed names are still listed")
        self.assertEqual(probe.moves(allow=("panel.*",)), [])

    def test_the_table_of_a_state_marks_what_moved(self):
        _, probe = self.record_two_states(reserve=False)
        first = probe.table("empty")
        self.assertEqual(set(r["status"] for r in first), {"first"})
        rows = dict((r["name"], r) for r in probe.table("loaded", allow=("panel.notice",)))
        self.assertEqual(rows["panel"]["status"], "same")
        self.assertEqual(rows["panel.notice"]["status"], "allowed")
        self.assertEqual(rows["panel.body"]["status"], "moved")
        self.assertIn("px down", rows["panel.body"]["delta"])
        self.assertEqual((rows["panel"]["w"], rows["panel"]["h"]), (640, 400))

    def test_one_state_proves_nothing(self):
        probe = layout.LayoutProbe(self.root)
        probe.record("only", {"root": self.root})
        with self.assertRaises(AssertionError) as caught:
            probe.assert_stable(self)
        self.assertIn("nothing was compared", str(caught.exception))

    def test_a_tolerance_lets_a_pixel_of_rounding_pass(self):
        a = {"x": (10, 10, 100, 50, True)}
        b = {"x": (11, 10, 100, 49, True)}
        self.assertEqual(len(layout.compare(a, b)), 1)
        self.assertEqual(layout.compare(a, b, tolerance=1), [])
        self.assertEqual(layout.compare(a, {"y": (0, 0, 1, 1, True)})[0]["kind"], "missing")


class TableAndChartTest(harness.HeadlessCase):
    SIZE = (640, 400)

    def test_column_widths_that_change_with_the_data_are_reported(self):
        table = ttk.Treeview(self.root, columns=("name", "value"), show="headings")
        table.column("name", width=120, stretch=False)
        table.column("value", width=80, stretch=False)
        table.pack(fill="both", expand=True)
        probe = layout.LayoutProbe(self.root)
        probe.record("empty", {"table": table})
        self.assertEqual(probe.column_widths(table), [120, 80])
        table.column("name", width=260)             # what a fit-to-content on every fill does
        probe.record("loaded", {"table": table})
        rows = probe.diff("empty", "loaded")
        self.assertEqual([(r["name"], r["kind"]) for r in rows], [("table.columns", "columns")])
        self.assertEqual((rows[0]["before"], rows[0]["after"]), ([120, 80], [260, 80]))
        self.assertIn("column widths changed [120, 80] -> [260, 80]", rows[0]["text"])

    def test_column_widths_are_read_from_other_kinds_of_table(self):
        class WithMethod(object):
            def column_widths(self):
                return (50, 70.0)

        class WithState(object):
            def test_state(self):
                return {"column_widths": [10, 20, 30]}

        class Column(object):
            def __init__(self, width):
                self.width = width

        class WithColumns(object):
            columns = [Column(40), Column(60)]
        self.assertEqual(layout.column_widths(WithMethod()), [50, 70])
        self.assertEqual(layout.column_widths(WithState()), [10, 20, 30])
        self.assertEqual(layout.column_widths(WithColumns()), [40, 60])
        self.assertIsNone(layout.column_widths(tk.Frame(self.root)))

    def test_the_kit_s_table_gives_its_widths_by_column_and_a_widened_one_fails(self):
        from tkkit.widgets.virtualtable import Column, VirtualTable
        table = VirtualTable(self.root, [Column("name", "Name", 12), Column("value", "Value", 8)], height_rows=4)
        table.pack(fill="both", expand=True)
        probe = layout.LayoutProbe(self.root)
        first = probe.record("empty", {"table": table})
        widths = table.column_widths()
        self.assertEqual(sorted(widths), ["name", "value"])
        self.assertEqual(first["columns"], {"table": widths}, "a table's widths are in the record")
        self.assertEqual(probe.column_widths(table), widths)
        table.set_rows([("a name", 1.5)] * 3)
        probe.record("loaded", {"table": table})
        self.assertEqual(probe.diff("empty", "loaded"), [], "a fill changes no width")
        table.columns[1].width += 60                    # what a fit to the content on a fill does
        table.widths_changed()
        probe.record("fitted", {"table": table})
        rows = probe.diff("empty", "fitted")
        self.assertEqual([(r["name"], r["kind"]) for r in rows], [("table.columns", "columns")])
        self.assertEqual((rows[0]["before"], rows[0]["after"]),
                         (widths, dict(widths, value=widths["value"] + 60)))
        self.assertIn("column widths changed: value %d -> %d" % (widths["value"], widths["value"] + 60),
                      rows[0]["text"])
        with self.assertRaises(AssertionError) as caught:
            probe.assert_stable(self)
        self.assertIn("table.columns", str(caught.exception))
        moved = [r for r in probe.table("fitted") if r["status"] == "moved"]
        self.assertEqual([r["name"] for r in moved], ["table.columns"])

    def test_columns_that_come_and_go_are_content_and_the_ones_that_stay_are_compared(self):
        a = {"boxes": {}, "columns": {"t": {"name": 100, "value": 60}}}
        b = {"boxes": {}, "columns": {"t": {"name": 100, "f01": 80, "f02": 80}}}
        self.assertEqual(layout.compare(a, b), [])
        c = {"boxes": {}, "columns": {"t": {"name": 140, "f01": 80}}}
        rows = layout.compare(a, c)
        self.assertEqual(len(rows), 1)
        self.assertIn("column widths changed: name 100 -> 140", rows[0]["text"])

    def test_a_table_that_cannot_be_read_is_said_and_never_passed_over(self):
        class Broken(object):
            def column_widths(self):
                raise KeyError("no such column")

        class Words(object):
            def column_widths(self):
                return {"name": "wide"}
        probe = layout.LayoutProbe(self.root)
        for table, why in ((Broken(), "KeyError"), (Words(), "wide")):
            with self.assertRaises(layout.ProbeError) as caught:
                probe.record("empty", {"frame": tk.Frame(self.root), "table": table})
            self.assertIn("column widths", str(caught.exception))
            self.assertIn(why, str(caught.exception))
        self.assertEqual(list(probe.states), [], "a state that could not be read is not recorded")

    def test_a_chart_s_plot_rectangle_is_recorded_beside_its_widget(self):
        class Lay(object):
            plot = Rect(40, 10, 300, 200)

        class Chart(tk.Canvas):
            lay = Lay()

            def layout(self):
                return self.lay
        chart = Chart(self.root, highlightthickness=0)
        chart.pack(fill="both", expand=True)
        probe = layout.LayoutProbe(self.root)
        first = probe.record("no legend", {"chart": chart})
        self.assertEqual(first["boxes"]["chart"], (0, 0, 640, 400, True))
        self.assertEqual(first["boxes"]["chart.plot"], (40, 10, 260, 190, True))
        moved = Lay()
        moved.plot = Rect(40, 10, 240, 200)         # a legend took 60 px of the plot
        chart.lay = moved
        probe.record("with legend", {"chart": chart})
        rows = probe.diff("no legend", "with legend")
        self.assertEqual([(r["name"], r["kind"], r["dw"]) for r in rows], [("chart.plot", "resized", -60)])

    def test_rectangles_are_taken_as_they_are(self):
        snap = layout.snapshot({"plain": (5, 6, 70, 80), "corners": Rect(10, 20, 110, 70)})
        self.assertEqual(snap["plain"], (5, 6, 70, 80, True))
        self.assertEqual(snap["corners"], (10, 20, 100, 50, True))


class FitTest(harness.HeadlessCase):
    SIZE = (640, 400)

    def test_a_child_outside_its_parent_is_found(self):
        box = tk.Frame(self.root, width=200, height=100)
        box.grid_propagate(False)           # a fixed room whose content asks for more
        box.pack(anchor="nw")
        inner = tk.Frame(box, width=320, height=60, background="#c66")
        inner.grid(row=0, column=0, sticky="nw")
        good = tk.Frame(self.root, width=200, height=100)
        good.pack(anchor="nw")
        tk.Frame(good, width=120, height=40).pack(anchor="nw")
        probe = layout.LayoutProbe(self.root)
        rows = probe.overflow({"box": box, "box.inner": inner, "good": good})
        self.assertEqual(len(rows), 1, rows)
        self.assertEqual((rows[0]["name"], rows[0]["parent"]), ("box.inner", "box"))
        self.assertEqual(rows[0]["by"], (120, 0))
        self.assertIn("ends outside box", rows[0]["text"])
        self.assertIn("by 120 px right", rows[0]["text"])

    def test_an_overlay_placed_on_purpose_is_not_overflow(self):
        box = tk.Frame(self.root, width=200, height=100)
        box.pack(anchor="nw")
        toast = tk.Label(box, text="a notice laid over the corner on purpose")
        toast.place(x=150, y=80)
        self.assertEqual(layout.LayoutProbe(self.root).overflow({"box": box}), [])

    def test_a_text_cut_by_its_room_is_found(self):
        row = tk.Frame(self.root, width=90, height=30)
        row.pack_propagate(False)
        row.pack(anchor="nw")
        cut = tk.Label(row, text="a file name far too long for ninety pixels.csv", anchor="w")
        cut.pack(fill="x")
        whole = tk.Label(self.root, text="short")
        whole.pack(anchor="nw")
        probe = layout.LayoutProbe(self.root)
        self.assertFalse(probe.text_fits(cut))
        self.assertTrue(probe.text_fits(whole))
        need, room = layout.text_room(cut)
        self.assertGreater(need, room)
        rows = probe.cut_texts({"row": row, "whole": whole})
        self.assertEqual(len(rows), 1, rows)
        self.assertTrue(rows[0]["text"].startswith("a file name far too long"))
        self.assertEqual((rows[0]["need"], rows[0]["room"]), (need, room))

    def test_a_label_that_is_not_on_the_window_is_not_judged(self):
        hidden = tk.Label(self.root, text="never packed")
        self.assertTrue(layout.text_fits(hidden))
        self.assertEqual(layout.box(hidden)[4], False)


if __name__ == "__main__":
    unittest.main()


class RowsVisibleTest(harness.HeadlessCase):
    """A table squeezed to no rows moves nothing and cuts no text; only a count of its rows says so."""

    def table(self, rows, room):
        from tkkit.widgets.virtualtable import Column, VirtualTable
        frame = ttk.Frame(self.root)
        frame.place(x=0, y=0, width=400, height=room)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        t = VirtualTable(frame, [Column("a", "A", 8)], rows=[(str(i),) for i in range(rows)], height_rows=10)
        t.grid(row=0, column=0, sticky="nsew")
        harness.pump(self.root, 40)
        return t

    def test_it_counts_the_rows_on_screen_and_what_the_table_holds(self):
        shown, total = layout.rows_visible(self.table(50, 400))
        self.assertEqual(total, 50)
        self.assertGreaterEqual(shown, 5)

    def test_it_passes_a_table_that_shows_its_floor_and_fails_one_squeezed_to_nothing(self):
        layout.assert_rows_visible(self, self.table(50, 400), 5)
        squeezed = self.table(50, 52)                 # the header and a sliver: the rows have no room
        with self.assertRaises(AssertionError) as caught:
            layout.assert_rows_visible(self, squeezed, 5, "the table")
        self.assertIn("of its 50 rows", str(caught.exception))

    def test_a_table_of_fewer_rows_must_show_them_all(self):
        layout.assert_rows_visible(self, self.table(3, 400), 8)
        with self.assertRaises(AssertionError):
            layout.assert_rows_visible(self, self.table(3, 52), 8)
