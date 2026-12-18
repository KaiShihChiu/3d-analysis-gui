"""ContextBar: controls of fixed widths; data never changes what the bar asks or where an item
stands; a narrow bar flows its items to a second row and nothing ends outside it."""
import unittest
from tkinter import ttk

from tests.kit import _a_helper as h
from tkkit.widgets.contextbar import ContextBar, Field

LONG = "a label " + "that goes on and on " * 10          # about 200 characters


class ContextBarTest(h.KitCase):

    def build(self, hint="No data yet - add a folder"):
        self.changes = []
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(1, weight=1)
        self.bar = ContextBar(self.root, [Field("dataset", "Dataset", width_chars=26),
                                          Field("group", "Group", width_chars=14),
                                          ("find", "Find", "text", 12)],
                              on_change=lambda key, value: self.changes.append((key, value)), hint=hint)
        self.bar.grid(row=0, column=0, sticky="ew")
        self.below = ttk.Frame(self.root)
        self.below.grid(row=1, column=0, sticky="nsew")
        self.inside = ttk.Label(self.below, text="the tabs")
        self.inside.pack(anchor="nw")
        self.settle()
        widgets = {"bar": self.bar, "below": self.below, "inside": self.inside,
                   "hint": self.bar.hint_slot}
        for key in self.bar.item_keys():
            widgets[key] = self.bar.control(key)
        return widgets

    def test_data_changes_no_size_and_moves_nothing(self):
        self.assertGreater(len(LONG), 190)
        widgets = self.build()
        before = h.snapshot(widgets)
        req = self.bar.test_state()["req_size"]
        self.assertEqual(self.bar.test_state()["rows"], 1)
        steps = [
            ("short options", lambda: self.bar.set_options("dataset", [(1, "Run 1"), (2, "Run 2")])),
            ("a value", lambda: self.bar.set("dataset", 1)),
            ("long options", lambda: self.bar.set_options("dataset", [(1, LONG), (2, LONG + " 2")])),
            ("a long value", lambda: self.bar.set("dataset", 2)),
            ("plain options", lambda: self.bar.set_options("group", ["A", "B", LONG])),
            ("a long plain value", lambda: self.bar.set("group", LONG)),
            ("a long text", lambda: self.bar.set("find", LONG)),
            ("a long hint", lambda: self.bar.set_hint(LONG, "warn")),
            ("no hint", lambda: self.bar.set_hint("")),
            ("disabled", lambda: self.bar.set_enabled("group", False)),
            ("no options", lambda: self.bar.set_options("dataset", [])),
        ]
        for name, step in steps:
            step()
            self.settle()
            self.assertEqual(self.bar.test_state()["req_size"], req, name)
            self.assert_no_move(before, h.snapshot(widgets), name)

    def test_long_label_is_cut_with_an_ellipsis_and_whole_in_the_tooltip(self):
        self.build()
        self.bar.set_options("dataset", [(1, "Run 1"), (2, LONG)])
        self.bar.set("dataset", 2)
        self.settle()
        st = self.bar.test_state()
        self.assertEqual(st["labels"]["dataset"], LONG)
        self.assertTrue(st["labels_shown"]["dataset"].endswith("…"), st["labels_shown"]["dataset"])
        self.assertLess(len(st["labels_shown"]["dataset"]), 40)
        self.assertEqual(self.bar.tip("dataset"), LONG)
        self.bar.set("dataset", 1)
        self.assertEqual(self.bar.test_state()["labels_shown"]["dataset"], "Run 1")
        self.assertIsNone(self.bar.tip("dataset"))

    def test_pick_calls_on_change_with_the_value(self):
        self.build()
        self.bar.set_options("dataset", [(11, "Run 1"), (22, "Run 2"), (33, LONG)])
        self.assertEqual(self.changes, [])
        self.bar.pick("dataset", "Run 2")
        self.assertEqual(self.changes, [("dataset", 22)])
        self.assertEqual(self.bar.get("dataset"), 22)
        self.assertEqual(self.bar.test_state()["labels"]["dataset"], "Run 2")
        self.bar.pick("dataset", LONG)
        self.assertEqual(self.changes[-1], ("dataset", 33))
        self.assertEqual(self.bar.values(), {"dataset": 33, "group": None, "find": None})
        with self.assertRaises(KeyError):
            self.bar.pick("dataset", "not offered")
        # set() is silent unless asked
        self.bar.set("dataset", 11)
        self.assertEqual(len(self.changes), 2)
        self.bar.set("dataset", 22, notify=True)
        self.assertEqual(self.changes[-1], ("dataset", 22))

    def test_a_pick_in_the_box_itself_is_a_pick(self):
        self.build()
        self.bar.set_options("group", [("a", "Group A"), ("b", "Group B")])
        box = self.bar.control("group")
        box.current(1)
        box.event_generate("<<ComboboxSelected>>")
        self.settle()
        self.assertEqual(self.changes, [("group", "b")])

    def test_a_choice_without_options_is_disabled(self):
        self.build()
        st = self.bar.test_state()
        self.assertEqual(st["enabled"], {"dataset": False, "group": False, "find": True})
        self.assertEqual(str(self.bar.control("dataset").cget("state")), "disabled")
        self.bar.set_options("dataset", [(1, "Run 1")])
        self.assertTrue(self.bar.test_state()["enabled"]["dataset"])
        self.assertEqual(str(self.bar.control("dataset").cget("state")), "readonly")
        self.bar.set_enabled("dataset", False)
        self.assertFalse(self.bar.test_state()["enabled"]["dataset"])
        self.bar.set_enabled("dataset", True)
        self.assertTrue(self.bar.test_state()["enabled"]["dataset"])
        self.bar.set_options("dataset", [])
        self.assertFalse(self.bar.test_state()["enabled"]["dataset"])
        self.assertEqual(self.bar.options("dataset"), [])

    def test_a_value_set_before_its_options_shows_once_offered(self):
        self.build()
        self.bar.set("dataset", 7)
        self.assertEqual(self.bar.test_state()["labels"]["dataset"], "")
        self.bar.set_options("dataset", [(6, "Six"), (7, "Seven")])
        self.assertEqual(self.bar.test_state()["labels"]["dataset"], "Seven")
        self.assertEqual(self.bar.get("dataset"), 7)

    def test_a_text_field_commits_once_per_change(self):
        # a key event goes to the window's focus, which a background window never has: `commit` is
        # what Return does, and leaving the field (FocusOut, sent to the widget itself) does it too
        self.build()
        entry = self.bar.control("find")
        entry.insert(0, "abc")
        self.assertEqual(self.changes, [])
        self.bar.commit("find")
        self.assertEqual(self.changes, [("find", "abc")])
        self.assertEqual(self.bar.get("find"), "abc")
        self.bar.commit("find")                     # nothing new: no second call
        self.assertEqual(len(self.changes), 1)
        entry.insert("end", "d")
        entry.event_generate("<FocusOut>")
        self.settle()
        self.assertEqual(self.changes[-1], ("find", "abcd"))
        self.assertEqual(len(self.changes), 2)
        self.bar.pick("find", "xyz")
        self.assertEqual(self.changes[-1], ("find", "xyz"))

    def test_hint_takes_the_width_left_and_is_cut(self):
        self.build()
        st = self.bar.test_state()
        self.assertEqual(st["hint"], "No data yet - add a folder")
        self.assertEqual(st["hint_shown"], "No data yet - add a folder")
        self.bar.set_hint(LONG)
        self.settle()
        st = self.bar.test_state()
        self.assertEqual(st["hint"], LONG)
        self.assertTrue(st["hint_shown"].endswith("…"))
        self.assert_inside(self.bar.hint_slot, self.bar, "the hint")
        last = self.bar.control("find")
        self.assertGreater(self.bar.hint_slot.winfo_x(), last.winfo_x() + last.winfo_width())

    def test_a_narrow_bar_flows_to_a_second_row_and_nothing_ends_outside(self):
        widgets = self.build()
        self.bar.set_options("dataset", [(1, LONG)])
        self.bar.set("dataset", 1)
        self.settle()
        wide = h.snapshot(widgets)
        one_row_h = self.bar.winfo_height()
        self.root.geometry("%dx500" % int(self.bar.control("dataset").winfo_reqwidth() * 1.9))
        self.settle(6)
        st = self.bar.test_state()
        self.assertGreaterEqual(st["rows"], 2)
        self.assertGreater(self.bar.winfo_height(), one_row_h)
        for key in self.bar.item_keys():
            self.assert_inside(self.bar.control(key), self.bar, key)
        self.assert_inside(self.bar, self.root, "the bar")
        # in the flowed state too, data moves nothing
        flowed = h.snapshot(widgets)
        self.bar.set_options("group", [("g", LONG)])
        self.bar.set("group", "g")
        self.bar.set_hint(LONG)
        self.settle()
        self.assert_no_move(flowed, h.snapshot(widgets), "data in the flowed bar")
        # and the width alone brings the one row back, where it was
        self.root.geometry("%dx%d" % self.SIZE)
        self.settle(6)
        self.assertEqual(self.bar.test_state()["rows"], 1)
        self.bar.set_options("group", [])
        self.bar.set_hint("No data yet - add a folder")
        self.settle()
        self.assert_no_move(wide, h.snapshot(widgets), "wide again")

    def test_add_item_keeps_the_order(self):
        self.build()
        extra = ttk.Button(self.bar, text="All rows")
        self.bar.add_item("rows", "Rows", extra, after="dataset")
        self.settle()
        self.assertEqual(self.bar.item_keys(), ["dataset", "rows", "group", "find"])
        self.assertEqual(self.bar.test_state()["fields"], ["dataset", "rows", "group", "find"])
        xs = [self.bar.control(k).winfo_x() for k in self.bar.item_keys()]
        self.assertEqual(xs, sorted(xs))
        self.assertIs(self.bar.control("rows"), extra)
        self.assertTrue(extra.winfo_ismapped())
        self.assert_inside(extra, self.bar, "the added control")
        last = ttk.Checkbutton(self.bar, text="Live")
        self.bar.add_item("live", None, last)
        self.assertEqual(self.bar.item_keys()[-1], "live")
        self.assertNotIn("rows", self.bar.values())
        with self.assertRaises(ValueError):
            self.bar.add_item("rows", "Rows", ttk.Button(self.bar, text="again"))

    def test_no_two_items_overlap(self):
        self.build()
        self.settle()
        boxes = []
        for key in self.bar.item_keys():
            w = self.bar.control(key)
            boxes.append((w.winfo_x(), w.winfo_x() + w.winfo_width(), key))
        boxes.sort()
        for (a0, a1, ka), (b0, b1, kb) in zip(boxes, boxes[1:]):
            self.assertLessEqual(a1, b0, "%s runs into %s" % (ka, kb))


class ContextBarAt125Test(ContextBarTest):
    SCALE = 1.25


if __name__ == "__main__":
    unittest.main()
