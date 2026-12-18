"""SteppedPanel and BatchPanel: the main object's box holds across steps and states, and a batch's
form and table keep theirs from the empty form to the thousands of rows."""
import json
import unittest
from tkinter import ttk

from tests.kit import _a_helper as h
from tkkit import theme
from tkkit.blocks.stepped import BatchPanel, SteppedPanel
from tkkit.core import batch
from tkkit.core.batch import BatchResult
from tkkit.testing.layout import LayoutProbe, assert_rows_visible
from tkkit.widgets.imageview import ImageView

STEPS = [("load", "Load"), ("find", "Find"), ("check", "Check"), ("write", "Write")]
LONG = "A message far longer than any room it is given, cut where the room ends. " * 3


def image():
    return [[float((x * y) % 17) for x in range(60)] for y in range(40)]


def result(n=12):
    r = BatchResult()
    for i in range(n):
        state = (batch.DONE, batch.REFUSED, batch.HELD)[i % 3]
        r.add("item %d %s" % (i, LONG[:30]), state, "" if state == batch.DONE else "a reason",
              {"n": i} if state == batch.DONE else None, [("sub", "why")] if i % 4 == 0 else None)
    return r


class Stepped(h.KitCase):
    SIZE = (1000, 700)

    def make(self, variant="side", main=True, **kw):
        self.pressed, self.backs = [], []
        panel = SteppedPanel(self.root, STEPS, variant=variant,
                             main=(lambda area: ImageView(area, size=(160, 100))) if main else None,
                             room=(220, 70), main_size=(240, 170), on_step=self.pressed.append,
                             on_back=self.backs.append, **kw)
        panel.place(x=theme.P(10), y=theme.P(10))
        for key, label in STEPS:
            for i in range(1 + STEPS.index((key, label))):
                ttk.Button(panel.page(key), text="%s %d" % (label, i)).grid(row=i, column=0)
        self.settle()
        return panel

    def test_the_main_object_does_not_move_from_one_step_to_the_next(self):
        for variant in SteppedPanel.VARIANTS:
            panel = self.make(variant)
            probe = LayoutProbe(self.root)
            widgets = panel.probe_widgets()
            self.assertIn("main", widgets)
            probe.record("load", widgets)
            panel.main.set_image(image())
            for key in ("find", "check", "write", "load"):
                panel.show(key)
                self.settle()
                probe.record("show " + key, widgets)
            panel.finish("load", "image.tif, 60 x 40")
            panel.finish("find", LONG)
            panel.show("check")
            panel.say(LONG)
            self.settle()
            probe.record("two done", widgets)
            panel.set_step_state("write", "disabled", "Check the points first")
            self.settle()
            probe.record("write disabled", widgets)
            probe.assert_stable(self)
            self.assertEqual(panel.test_state()["current"], "check")
            panel.destroy()

    def test_the_bar_the_pane_and_the_keyboard_agree(self):
        panel = self.make()
        x0, x1 = panel.bar.step_box("find")
        panel.bar.canvas.event_generate("<Button-1>", x=(x0 + x1) // 2, y=panel.bar.winfo_height() // 2)
        self.settle()
        self.assertEqual(self.pressed, ["find"])
        self.assertEqual(panel.pane.current, "find", "a press of the bar raises the page")
        panel.bar.set_current("find")
        panel.finish("load", "image.tif")
        panel.pane.slots[0].label.event_generate("<Button-1>", x=3, y=3)
        self.settle()
        self.assertEqual(self.backs, ["load"])
        self.assertEqual((panel.bar.current, panel.pane.current), ("load", "load"))
        self.assertEqual(panel.test_state()["bar"]["states"]["load"], "current")

    def test_a_disabled_step_cannot_be_shown_and_says_why(self):
        panel = self.make()
        panel.set_step_state("write", "disabled", "Check the points first")
        with self.assertRaises(ValueError) as ctx:
            panel.show("write")
        self.assertIn("Check the points first", str(ctx.exception))
        x0, x1 = panel.bar.step_box("write")
        self.assertIn("Check the points first", panel.bar.tip_at((x0 + x1) // 2))
        self.assertEqual(panel.current, "load")

    def test_a_finished_step_can_be_opened_again(self):
        panel = self.make()
        panel.finish("load", "image.tif")
        panel.show("find")
        self.assertEqual(panel.bar.step_state("load"), "done")
        self.assertIn("load", panel.pane.test_state()["summaries"])
        panel.reopen("load")
        self.assertEqual(panel.bar.step_state("load"), "available")
        self.assertNotIn("load", panel.pane.test_state()["summaries"])

    def test_the_states_are_the_main_objects_and_geometry_holds(self):
        for variant in SteppedPanel.VARIANTS:
            panel = self.make(variant)
            probe = LayoutProbe(self.root)
            widgets = panel.probe_widgets()
            panel.set_state("empty")
            probe.record("empty", widgets)
            panel.set_state("busy", "Finding " + LONG)
            self.settle()
            self.assertEqual(panel.test_state()["note"][:7], "Finding")
            probe.record("busy", widgets)
            panel.main.set_image(image())
            panel.set_state("loaded")
            self.settle()
            self.assertEqual(panel.test_state()["main_state"], "loaded")
            probe.record("loaded", widgets)
            panel.set_state("error", "Could not read: " + LONG)
            self.settle()
            probe.record("error", widgets)
            panel.set_state("empty")
            self.settle()
            self.assertEqual(panel.test_state()["note"], "")
            probe.record("empty again", widgets)
            probe.assert_stable(self)
            with self.assertRaises(ValueError):
                panel.set_state("lost")
            panel.destroy()

    def test_a_main_object_without_states_gets_an_empty_state_over_it(self):
        panel = self.make(main=False)
        self.assertIsNone(panel.main)
        self.assertTrue(panel.empty.shown)
        panel.set_state("loaded")
        self.assertFalse(panel.empty.shown)
        panel.set_state("error", LONG)
        self.assertTrue(panel.empty.shown)
        panel.set_state("busy", "Finding")
        self.assertTrue(panel.empty.shown, "busy before anything is loaded says its words over the area")
        panel.set_data(True)
        self.assertFalse(panel.empty.shown)

    def test_the_area_asks_for_its_own_size_and_variants_are_checked(self):
        panel = self.make()
        w, hgt = panel.area.winfo_width(), panel.area.winfo_height()
        self.assertGreaterEqual(w, theme.P(240) - 1)
        self.assertGreaterEqual(hgt, theme.P(170) - 1)
        with self.assertRaises(ValueError):
            SteppedPanel(self.root, STEPS, variant="inside")
        with self.assertRaises(TypeError):
            SteppedPanel(self.root, STEPS, main="a widget")

    def test_side_has_the_pane_left_of_the_area_and_below_has_it_under(self):
        side = self.make("side")
        self.assertLess(side.side.winfo_x() + side.side.winfo_width(), side.area.winfo_x() + 1)
        side.destroy()
        below = self.make("below")
        self.assertLessEqual(below.area.winfo_y() + below.area.winfo_height(), below.side.winfo_y() + 1)

    def test_test_state_is_json_able(self):
        panel = self.make()
        panel.main.set_image(image())
        panel.finish("load", LONG)
        json.dumps(panel.test_state())


class Batch(h.KitCase):
    SIZE = (1000, 800)

    def make(self, variant="detail"):
        self.runs, self.cancels, self.reruns, self.opened = [], [], [], []
        panel = BatchPanel(self.root, "Batch", fields=[("folder", "Folder")], variant=variant,
                           on_run=self.runs.append, on_cancel=lambda: self.cancels.append(1),
                           on_rerun=self.reruns.append, on_open=self.opened.append, height_rows=5, detail_rows=2)
        panel.place(x=theme.P(10), y=theme.P(10))
        self.settle()
        return panel

    def test_run_cancel_and_the_result_follow_the_form_and_the_table_together(self):
        panel = self.make()
        panel.set_readiness([("ok", "The folder is there")])
        self.assertTrue(panel.run())
        self.assertEqual(self.runs, [{"folder": ""}])
        st = panel.test_state()
        self.assertEqual(st["state"], "busy")
        self.assertTrue(st["form"]["cancel_enabled"])
        self.assertFalse(st["form"]["run_enabled"])
        self.assertTrue(st["table"]["summary"].startswith("Running"))
        self.assertTrue(panel.set_progress(0.4, "4 of 10"))
        self.assertEqual(panel.test_state()["table"]["summary"], "4 of 10")
        self.assertTrue(panel.cancel())
        self.assertEqual(self.cancels, [1])
        self.assertFalse(panel.run(), "no second run while one runs")
        r = result()
        panel.set_result(r, 8.4)
        self.settle()
        st = panel.test_state()
        self.assertEqual((st["state"], st["form"]["state"], st["table"]["state"]), ("loaded",) * 3)
        self.assertTrue(st["form"]["run_enabled"])
        self.assertFalse(st["form"]["cancel_enabled"])
        self.assertIn("12 items", st["table"]["summary"])
        self.assertFalse(panel.form.result_slot.winfo_ismapped(), "the summary is said once, in the table")
        self.assertEqual(st["table"]["summary_kind"], "info", "an ordinary result is in the normal text colour")
        self.assertTrue(st["table"]["rerun_enabled"])
        panel.table.rerun_button.invoke()
        self.assertEqual(self.reruns, [panel.table.refused_names()])

    def test_run_needs_a_ready_form(self):
        panel = self.make()
        panel.set_readiness([("error", "Choose a folder")])
        self.assertFalse(panel.run())
        self.assertEqual(self.runs, [])
        self.assertFalse(panel.test_state()["form"]["run_enabled"])

    def test_nothing_moves_through_the_states_with_any_number_of_items(self):
        for variant in BatchPanel.VARIANTS:
            panel = self.make(variant)
            probe = LayoutProbe(self.root)
            widgets = panel.probe_widgets()
            self.assertGreater(len(widgets), 15)
            probe.record("empty", widgets)
            panel.set_readiness([("warn", LONG), ("ok", LONG)])
            panel.form.set_values({"folder": LONG})
            panel.run()
            panel.set_progress(0.5, "5 of 10 " + LONG)
            self.settle()
            probe.record("busy", widgets)
            panel.set_result(result(5000), 12.0)
            self.settle()
            probe.record("loaded 5000", widgets)
            panel.table.choose(result(5000).items[0].name)
            self.settle()
            probe.record("chosen", widgets)
            panel.set_state("error", "Could not run: " + LONG)
            self.settle()
            probe.record("error", widgets)
            panel.set_result(result(3), 0.2)
            self.settle()
            probe.record("loaded 3", widgets)
            panel.set_state("empty")
            self.settle()
            probe.record("empty again", widgets)
            probe.assert_stable(self)
            with self.assertRaises(ValueError):
                panel.set_state("lost")
            panel.destroy()

    def test_a_bad_variant_is_refused_and_the_options_reach_the_table(self):
        with self.assertRaises(ValueError):
            BatchPanel(self.root, variant="huge")
        wide = BatchPanel(self.root, "B")
        narrow = BatchPanel(self.root, "B", table_options={"item_chars": 9}, form_options={"label_chars": 7})
        wide.place(x=0, y=0)
        narrow.place(x=0, y=theme.P(400))
        self.settle()
        self.assertLess(narrow.table.table.test_state()["widths"]["item"],
                        wide.table.table.test_state()["widths"]["item"])

    def test_test_state_is_json_able(self):
        panel = self.make()
        panel.set_result(result(), 1.0)
        json.dumps(panel.test_state())


if __name__ == "__main__":
    unittest.main()


def texts_shown(widget):
    """The texts of the mapped labels and canvases under `widget`, one per widget."""
    out, todo = [], [widget]
    while todo:
        w = todo.pop()
        todo.extend(w.winfo_children())
        if not w.winfo_ismapped():
            continue
        try:
            out.append(str(w.cget("text")))
        except Exception:
            pass
    return out


class BatchFloor(h.KitCase):
    """The incident: the batch table showed 0 of 3000 rows while every no-cut and no-shift test
    passed. A table that holds rows must show a floor of them in the smallest window."""

    SIZE = (1280, 775)
    SCALE = 1.2
    ROWS = 8
    TAKEN = 190            # what a window keeps for its menu, context bar, tab header, padding and status bar

    def panel(self, variant="detail", **kw):
        p = BatchPanel(self.root, "", fields=[("items", "Items")], variant=variant, height_rows=8, detail_rows=4,
                       **kw)
        p.place(x=0, y=0, width=self.SIZE[0], height=self.SIZE[1] - theme.P(self.TAKEN))
        p.set_result(result(3000), 11.0)
        self.settle()
        return p

    def test_the_items_show_their_floor_of_rows_in_this_window(self):
        for variant in BatchPanel.VARIANTS:
            p = self.panel(variant)
            shown = assert_rows_visible(self, p.table, self.ROWS, "the items of %s" % variant)
            self.assertGreaterEqual(shown, self.ROWS)
            st = p.table.table.test_state()
            self.assertGreaterEqual(st["body_size"][1] // p.table.table.row_h, self.ROWS)
            p.destroy()

    def test_the_items_never_lie_under_the_sub_items(self):
        p = self.panel("detail")
        body = p.table.table.body
        self.assertLessEqual(body.winfo_rooty() + body.winfo_height(), p.table.caption.winfo_rooty() + 1)
        p.destroy()

    def test_no_horizontal_bar_and_the_reason_column_takes_the_slack(self):
        p = self.panel("detail")
        for t in (p.table.table, p.table.detail):
            self.assertFalse(t.test_state()["hsb_mapped"])
        table = p.table.table
        widths = table.test_state()["widths"]
        self.assertLessEqual(sum(widths.values()), table.body.winfo_width())
        self.assertGreaterEqual(sum(widths.values()), table.body.winfo_width() - theme.P(8))
        p.destroy()

    def test_the_result_is_said_once_in_the_normal_text_colour(self):
        p = self.panel("detail")
        line = p.table.summary.text
        self.assertIn("3000 items", line)
        self.assertEqual(sum(1 for t in texts_shown(p) if t == line), 1)
        self.assertEqual(p.table.test_state()["summary_kind"], "info")
        p.destroy()

    def test_the_form_is_one_row(self):
        p = self.panel("detail")
        self.assertLessEqual(p.form.winfo_height(), theme.P(70))
        for name in ("run", "cancel", "progress", "readiness"):
            box = p.form.probe_widgets()[name]
            self.assertTrue(box.winfo_ismapped(), name)
            self.assertLess(box.winfo_rooty(), p.form.winfo_rooty() + p.form.winfo_height(), name)
        p.destroy()


class BatchFloorFullHd(BatchFloor):
    SIZE = (1920, 1080)
    SCALE = 1.2
    ROWS = 12              # more rows at a bigger window: the items take the height the rest leaves

    def test_the_items_take_the_extra_height(self):
        p = self.panel("detail")
        shown, _total = rows_shown(p.table)
        self.assertGreaterEqual(shown, 12)
        detail = p.table.detail.test_state()
        self.assertEqual(detail["body_size"][1] // p.table.detail.row_h, 4, "the sub-items keep their room")
        p.destroy()


def rows_shown(table):
    from tkkit.testing.layout import rows_visible
    return rows_visible(table)
