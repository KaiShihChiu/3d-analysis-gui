"""EmptyState: it lies over the panel as large as the panel; showing and hiding it moves nothing."""
import unittest
from tkinter import ttk

from tests.kit import _a_helper as h
from tkkit.widgets.card import Card
from tkkit.widgets.emptystate import EmptyState
from tkkit.widgets.tooltip import ELLIPSIS

LONG_DETAIL = "The folder could not be read because the drive it lies on did not answer in time. " * 6


class EmptyStateTest(h.KitCase):
    SIZE = (900, 600)

    def build(self, **kw):
        """A panel (a list and a count line, as when loaded) beside another panel, and a line below."""
        host = ttk.Frame(self.root)
        host.pack(fill="both", expand=True)
        host.columnconfigure(0, weight=1)
        host.columnconfigure(1, weight=1)
        host.rowconfigure(0, weight=1)
        panel = ttk.Frame(host)
        panel.grid(row=0, column=0, sticky="nsew")
        panel.columnconfigure(0, weight=1)
        panel.rowconfigure(0, weight=1)
        rows = ttk.Treeview(panel, height=6)
        rows.grid(row=0, column=0, sticky="nsew")
        count = ttk.Label(panel, text="0 rows")
        count.grid(row=1, column=0, sticky="w")
        other = ttk.Label(host, text="another panel")
        other.grid(row=0, column=1, sticky="nsew")
        below = ttk.Label(host, text="below")
        below.grid(row=1, column=0, columnspan=2, sticky="w")
        empty = EmptyState(panel, **kw)
        self.settle()
        probes = {"host": host, "panel": panel, "rows": rows, "count": count, "other": other, "below": below}
        return empty, panel, probes

    def test_show_and_hide_move_nothing_and_cover_the_panel(self):
        empty, panel, probes = self.build(text="No files yet")
        before, req = h.snapshot(probes), (panel.winfo_reqwidth(), panel.winfo_reqheight())
        self.assertFalse(empty.shown)
        self.assertFalse(empty.test_state()["covers"])
        empty.show()
        self.settle()
        st = empty.test_state()
        self.assertTrue(st["shown"] and st["covers"])
        self.assertEqual(st["text"], "No files yet")
        self.assertEqual(h.box(empty), h.box(panel), "the message is not as large as its panel")
        self.assert_no_move(before, h.snapshot(probes), "show() moved something")
        self.assertEqual((panel.winfo_reqwidth(), panel.winfo_reqheight()), req)
        empty.show("Nothing matches", detail="Try fewer words")      # new words: same geometry
        self.settle()
        self.assertEqual(empty.test_state()["detail"], "Try fewer words")
        self.assert_no_move(before, h.snapshot(probes))
        empty.hide()
        self.settle()
        self.assertFalse(empty.shown)
        self.assertFalse(empty.winfo_ismapped())
        self.assert_no_move(before, h.snapshot(probes), "hide() moved something")
        self.assertEqual((panel.winfo_reqwidth(), panel.winfo_reqheight()), req)

    def test_action_variant_has_a_button(self):
        hits = []
        empty, panel, probes = self.build(text="No files yet", variant="action",
                                          action_text="Add a folder...", action=lambda: hits.append(1))
        before = h.snapshot(probes)
        empty.show()
        self.settle()
        st = empty.test_state()
        self.assertEqual((st["variant"], st["action"], st["kind"]), ("action", "Add a folder...", "muted"))
        self.assertTrue(empty.button.winfo_ismapped())
        self.assert_inside(empty.button, empty, "the button")
        empty.button.invoke()
        self.assertEqual(hits, [1])
        self.assert_no_move(before, h.snapshot(probes))
        plain, _panel, _ = self.build(action_text="ignored without the variant")
        self.assertIsNone(plain.button)
        self.assertIsNone(plain.test_state()["action"])

    def test_error_variant_cuts_a_long_detail(self):
        empty, panel, probes = self.build(text="Could not read the folder", variant="error")
        before = h.snapshot(probes)
        empty.show(detail=LONG_DETAIL)
        self.settle()
        st = empty.test_state()
        self.assertEqual((st["kind"], st["detail"]), ("error", LONG_DETAIL))
        detail = empty.detail_label.test_state()
        self.assertTrue(detail["cut"] and detail["shown_text"].endswith(ELLIPSIS))
        self.assertEqual(detail["tooltip"], LONG_DETAIL)
        self.assert_inside(empty.detail_label, empty, "the detail line")
        self.assert_inside(empty.text_label, empty, "the text")
        self.assertTrue(st["covers"])
        self.assert_no_move(before, h.snapshot(probes), "a long detail moved something")
        empty.show(kind="warn")
        self.assertEqual(empty.test_state()["kind"], "warn")
        with self.assertRaises(ValueError):
            EmptyState(panel, variant="banner")

    def test_over_a_card_body_it_keeps_the_card(self):
        card = Card(self.root, "Files")
        card.pack(fill="both", expand=True)
        ttk.Treeview(card.body, height=5).pack(fill="both", expand=True)
        empty = EmptyState(card.body, "No files yet")
        self.settle()
        probes = {"card": card, "body": card.body, "head": card.head}
        before = h.snapshot(probes)
        empty.show()
        self.settle()
        self.assertEqual(str(empty.cget("style")), "CardBody.TFrame")       # white, as the card
        self.assertEqual(h.box(empty), h.box(card.body))
        self.assertTrue(empty.test_state()["covers"])
        self.assert_no_move(before, h.snapshot(probes))
        empty.hide()
        self.settle()
        self.assert_no_move(before, h.snapshot(probes))


class EmptyStateTest125(EmptyStateTest):
    """The same guarantees at 125 % (120 dpi)."""
    SCALE = 1.25


if __name__ == "__main__":
    unittest.main()
