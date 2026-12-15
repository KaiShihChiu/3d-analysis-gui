"""Card (D-24) and the die label form (D-23)."""
import unittest

from tests.ui.helpers import background_root


class DieLabelTest(unittest.TestCase):
    def test_the_ui_writes_a_die_as_semlab_data_does(self):
        from semlab.data.tem import format_die_label
        from semlab.ui.project import die_label, xy_label
        for x, y in ((3, -1), (0, 0), (-12, 7)):
            self.assertEqual(xy_label(x, y), format_die_label(x, y))
        self.assertEqual(die_label(("LOT01", "W01", 3, -1)), "LOT01 / W01 (3, -1)")
        self.assertEqual(die_label((3, -1)), "(3, -1)")


class CardTest(unittest.TestCase):
    def setUp(self):
        from semlab.ui import theme
        self.root = background_root("400x300")
        theme.apply(self.root)

    def tearDown(self):
        self.root.destroy()

    def test_children_take_the_cards_white_and_the_title_is_bold(self):
        from tkinter import ttk
        from semlab.ui.widgets.card import Card
        called = []
        c = Card(self.root, "Sources", actions=[("Add", lambda: called.append(1))])
        c.pack(fill="both", expand=True)
        plain = ttk.Label(c.body, text="x")
        frame = ttk.Frame(c.body)
        check = ttk.Checkbutton(frame, text="y")
        muted = ttk.Label(frame, text="z", style="Muted.TLabel")
        inner = Card(c.body, "Inner")
        outside = ttk.Label(self.root, text="o")
        self.root.update_idletasks()
        c.paint()
        self.assertEqual(str(c.cget("style")), "Card.TFrame")
        self.assertEqual(str(plain.cget("style")), "Card.TLabel")
        self.assertEqual(str(frame.cget("style")), "CardBody.TFrame")
        self.assertEqual(str(check.cget("style")), "Card.TCheckbutton")
        self.assertEqual(str(muted.cget("style")), "CardMuted.TLabel")
        self.assertEqual(str(inner.cget("style")), "Card.TFrame")       # a nested card keeps its border
        self.assertEqual(str(outside.cget("style")), "")
        self.assertEqual(str(c.title_label.cget("font")), "TkHeadingFont")
        c.actions.winfo_children()[0].invoke()
        self.assertEqual(called, [1])


if __name__ == "__main__":
    unittest.main()
