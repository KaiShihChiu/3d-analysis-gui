"""FormRow: a message of any length moves nothing; the label column is the same in every row."""
import unittest
from tkinter import ttk

from tests.kit import _a_helper as h
from tkkit import theme
from tkkit.widgets.card import Card
from tkkit.widgets.formrow import FormRow
from tkkit.widgets.tooltip import ELLIPSIS

LONG_MESSAGE = "This value cannot be used because it is not a number between 0 and 100, " * 4


class FormRowTest(h.KitCase):
    SIZE = (900, 500)

    def form(self, message="right", parent=None):
        host = parent if parent is not None else ttk.Frame(self.root)
        if parent is None:
            host.pack(anchor="nw")
        first = FormRow(host, "Name", message=message)
        second = FormRow(host, "A label much longer than its fourteen characters", kind="combo",
                         values=("nm", "um", "mm"), message=message)
        third = FormRow(host, "Keep", kind="check", message=message)
        below = ttk.Button(host, text="Run")
        for r, w in enumerate((first, second, third, below)):
            w.grid(row=r, column=0, sticky="w")
        self.settle()
        probes = {"first": first, "second": second, "third": third, "below": below,
                  "first.control": first.control, "second.control": second.control,
                  "third.control": third.control, "first.slot": first.message_slot,
                  "second.slot": second.message_slot, "host": host}
        return (first, second, third), probes

    def check_messages_move_nothing(self, message):
        rows, probes = self.form(message)
        first, second, _third = rows
        before = h.snapshot(probes)
        req = [r.test_state()["req_size"] for r in rows]
        first.set_message(LONG_MESSAGE)
        second.set_message("Pick a unit", "warn")
        self.settle()
        self.assert_no_move(before, h.snapshot(probes), "a message moved something (%s)" % message)
        self.assertEqual([r.test_state()["req_size"] for r in rows], req)
        st = first.test_state()
        self.assertEqual((st["message"], st["message_kind"]), (LONG_MESSAGE, "error"))
        self.assertTrue(st["message_shown"].endswith(ELLIPSIS), "a long message is cut")
        self.assertEqual(first.message_slot.tooltip.test_state()["text"], LONG_MESSAGE)
        self.assertEqual(second.test_state()["message_shown"], "Pick a unit")
        self.assertEqual(second.test_state()["message_kind"], "warn")
        self.assert_inside(first.message_slot, first, "the message slot")
        first.clear_message()
        second.set_message("")
        self.settle()
        self.assert_no_move(before, h.snapshot(probes), "clearing a message moved something")
        self.assertEqual((first.test_state()["message"], first.test_state()["message_kind"]), ("", ""))
        self.assertEqual(second.test_state()["message_kind"], "")

    def test_messages_at_the_right_move_nothing(self):
        self.check_messages_move_nothing("right")

    def test_messages_below_move_nothing(self):
        self.check_messages_move_nothing("below")

    def test_label_columns_line_up_and_long_labels_are_cut(self):
        rows, _ = self.form()
        first, second, third = rows
        xs = set(r.control.winfo_rootx() for r in rows)
        self.assertEqual(len(xs), 1, "the controls of three rows start at different x: %s" % sorted(xs))
        self.assertEqual(first.label.winfo_width(), second.label.winfo_width())
        st = second.test_state()
        self.assertTrue(st["label_shown"].endswith(ELLIPSIS))
        self.assertEqual(st["label"], "A label much longer than its fourteen characters")
        self.assertEqual(first.test_state()["label_shown"], "Name")
        self.assertEqual(first.message_slot.winfo_rootx(), second.message_slot.winfo_rootx() -
                         (second.control.winfo_width() - first.control.winfo_width()))
        self.assertEqual(third.test_state()["message_place"], "right")

    def test_a_row_given_less_width_cuts_its_message_not_itself(self):
        host = ttk.Frame(self.root, width=theme.P(300), height=theme.P(200))
        host.grid_propagate(False)
        host.columnconfigure(0, weight=1)
        host.place(x=0, y=0)
        row = FormRow(host, "Name")
        row.grid(row=0, column=0, sticky="ew")
        self.settle()
        self.assertLess(host.winfo_width(), row.winfo_reqwidth(), "the form is narrower than the row asks")
        row.set_message(LONG_MESSAGE)
        self.settle()
        self.assert_inside(row, host, "the row")
        self.assert_inside(row.control, row, "the control")
        self.assert_inside(row.message_slot, row, "the message slot")
        self.assertGreater(row.message_slot.winfo_width(), 1)
        self.assertTrue(row.test_state()["message_shown"].endswith(ELLIPSIS))

    def test_each_kind_gets_and_sets_its_value(self):
        changes = []
        host = ttk.Frame(self.root)
        host.pack(anchor="nw")
        entry = FormRow(host, "Name", on_change=changes.append)
        combo = FormRow(host, "Unit", kind="combo", values=("nm", "um"))
        check = FormRow(host, "Keep", kind="check", on_change=changes.append)
        custom = FormRow(host, "Count", kind="custom",
                         control=lambda row: ttk.Spinbox(row, from_=0, to=10, width=6))
        beside = ttk.Scale(host, from_=0, to=1)
        given = FormRow(host, "Level", kind="custom", control=beside)
        for r, w in enumerate((entry, combo, check, custom, given)):
            w.grid(row=r, column=0, sticky="w")
        self.settle()
        entry.set("abc")
        self.assertEqual((entry.get(), changes), ("abc", []))          # set() is silent
        entry.control.insert("end", "d")                                # what typing does
        self.assertEqual((entry.get(), changes), ("abcd", ["abcd"]))
        combo.set("um")
        self.assertEqual(combo.get(), "um")
        combo.set_values(("a", "b", "c"))
        self.assertEqual(tuple(combo.control.cget("values")), ("a", "b", "c"))
        self.assertIs(check.get(), False)
        check.control.invoke()
        self.assertIs(check.get(), True)
        self.assertEqual(changes[-1], True)
        custom.set(7)
        self.assertEqual(str(custom.get()), "7")
        given.set(0.5)
        self.assertAlmostEqual(float(given.get()), 0.5)
        self.assert_inside(beside, given, "a control made beside its row")
        self.assertTrue(beside.winfo_ismapped())
        entry.set_enabled(False)
        self.assertFalse(entry.test_state()["enabled"])
        self.assertTrue(entry.control.instate(["disabled"]))
        combo.set_enabled(False)
        combo.set_enabled(True)
        self.assertTrue(combo.control.instate(["readonly"]))
        self.assertEqual(entry.test_state()["kind"], "entry")
        with self.assertRaises(ValueError):
            FormRow(host, "x", kind="slider")
        with self.assertRaises(ValueError):
            FormRow(host, "x", kind="custom")

    def test_rows_on_a_card_are_white(self):
        card = Card(self.root, "Options")
        card.pack(anchor="nw")
        rows, probes = self.form(parent=card.body)
        self.assertEqual(str(rows[0].cget("style")), "CardBody.TFrame")
        self.assertEqual(str(rows[2].control.cget("style")), "Card.TCheckbutton")
        before = h.snapshot(dict(probes, card=card))
        rows[0].set_message(LONG_MESSAGE)
        self.settle()
        self.assert_no_move(before, h.snapshot(dict(probes, card=card)), "a message resized its card")


class FormRowTest125(FormRowTest):
    """The same guarantees at 125 % (120 dpi)."""
    SCALE = 1.25


if __name__ == "__main__":
    unittest.main()
