"""Card: its title, busy words, progress line and notice change no geometry; only the user's fold does."""
import tkinter as tk
import unittest
from tkinter import ttk

from tests.kit import _a_helper as h
from tkkit import theme
from tkkit.widgets.card import Card, card_gap, card_of, grid_card
from tkkit.widgets.tooltip import ELLIPSIS

LONG_TITLE = "Sources: " + "1,204 files in 37 folders; " * 12          # over 300 characters
LONG_WORDS = "Reading every file of the folder again, please wait " * 3


class CardTest(h.KitCase):
    SIZE = (900, 600)

    def build(self, variant="plain", title="Sources", actions=(), stretch=True, **kw):
        """Three cards (left | the card under test, and one below both) with a label in each body."""
        host = ttk.Frame(self.root)
        host.pack(fill="both", expand=True)
        host.columnconfigure(0, weight=1)
        host.columnconfigure(1, weight=1)
        if stretch:
            host.rowconfigure(1, weight=1)
        left = grid_card(Card(host, "Left"), 0, 0, first_row=True)
        card = grid_card(Card(host, title, variant=variant, actions=actions, **kw), 0, 1,
                         first_row=True, first_col=False)
        below = grid_card(Card(host, "Below"), 1, 0, columnspan=2)
        inner = ttk.Label(card.body, text="a value of the section")
        inner.grid(row=0, column=0, sticky="w")
        ttk.Label(left.body, text="left").grid(row=0, column=0)
        ttk.Label(below.body, text="below").grid(row=0, column=0)
        self.settle()
        probes = {"left": left, "card": card, "below": below, "body": card.body, "inner": inner,
                  "left_body": left.body, "below_body": below.body}
        if card.head is not None:
            probes["head"] = card.head
        return card, probes

    def assert_box_inside_card(self, card, name):
        box = card.test_state()[name]
        self.assertIsNotNone(box, "%s is not shown" % name)
        x, y, w, hgt = box
        cw, ch = card.winfo_width(), card.winfo_height()
        self.assertTrue(0 <= x and x + w <= cw and 0 <= y and y + hgt <= ch,
                        "%s %s ends outside the card (%d x %d)" % (name, box, cw, ch))

    # ------------------------------------------------------------------ busy

    def test_busy_and_idle_move_nothing_with_a_title(self):
        card, probes = self.build(actions=[("Add...", lambda: None)])
        before, req = h.snapshot(probes), card.test_state()["req_size"]
        card.busy("Reading the files...")
        self.settle()
        st = card.test_state()
        self.assertTrue(st["busy"])
        self.assertEqual(st["busy_text"], "Reading the files...")
        self.assertEqual(st["req_size"], req)
        self.assert_no_move(before, h.snapshot(probes), "busy() moved something")
        self.assert_box_inside_card(card, "busy_box")
        card.idle()
        self.settle()
        st = card.test_state()
        self.assertFalse(st["busy"])
        self.assertEqual(card.busy_text(), "")
        self.assertIsNone(st["busy_box"])
        self.assertEqual(st["req_size"], req)
        self.assert_no_move(before, h.snapshot(probes), "idle() moved something")

    def test_busy_and_idle_move_nothing_without_a_title(self):
        card, probes = self.build(title="")
        self.assertIsNone(card.head)
        before, req = h.snapshot(probes), card.test_state()["req_size"]
        card.busy()
        self.settle()
        self.assertEqual(card.busy_text(), "Updating...")
        self.assertEqual(card.test_state()["req_size"], req)
        self.assert_no_move(before, h.snapshot(probes), "busy() moved something")
        self.assert_box_inside_card(card, "busy_box")
        card.idle()
        self.settle()
        self.assert_no_move(before, h.snapshot(probes), "idle() moved something")

    # -- nothing lies over a plot: the busy mark keeps off the body unless it is asked there

    @staticmethod
    def boxes_intersect(a, b):
        """Whether two h.box() results share at least one pixel."""
        w = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
        hgt = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
        return w > 0 and hgt > 0

    def build_chart_card(self, title=""):
        """A card whose body is filled by a canvas, standing for a chart."""
        card, probes = self.build(title=title)
        probes["inner"].grid_forget()
        card.body.columnconfigure(0, weight=1)
        card.body.rowconfigure(0, weight=1)
        chart = tk.Canvas(card.body, width=theme.P(200), height=theme.P(120), highlightthickness=0)
        chart.grid(row=0, column=0, sticky="nsew")
        probes["chart"] = chart
        del probes["inner"]
        self.settle()
        return card, probes, chart

    def test_busy_on_a_card_without_a_title_never_lies_over_its_chart(self):
        card, probes, chart = self.build_chart_card()
        self.assertIsNone(card.head)
        before, req = h.snapshot(probes), card.test_state()["req_size"]
        card.busy("Drawing...")
        self.settle()
        st = card.test_state()
        self.assertTrue(st["busy"])
        self.assertEqual(st["busy_where"], "head")
        self.assertEqual(st["busy_text"], "Drawing...")
        self.assertEqual(st["busy_shown"], "", "a card without a title line draws no words")
        self.assertIsNotNone(st["busy_box"], "the busy line is not mapped")
        self.assertFalse(st["busy_over_body"], "the busy mark lies over the body")
        mark = card._busy_mark()
        self.assertTrue(mark.winfo_ismapped())
        self.assertFalse(self.boxes_intersect(h.box(mark), h.box(card.body)))
        self.assertFalse(self.boxes_intersect(h.box(mark), h.box(chart)))
        # in the card's own top padding: above the body, inside the card, as thick as its token
        x, y, w, hgt = st["busy_box"]
        self.assertEqual(hgt, theme.P(theme.SIZE["busy_line"]))
        self.assertLessEqual(y + hgt, card.body.winfo_rooty() - card.winfo_rooty())
        self.assert_box_inside_card(card, "busy_box")
        self.assertEqual(card._busy_line_tip.test_state()["text"], "Drawing...")
        self.assertEqual(st["req_size"], req)
        self.assert_no_move(before, h.snapshot(probes), "busy() moved something")
        card.idle()
        self.settle()
        st = card.test_state()
        self.assertEqual((st["busy"], st["busy_where"], st["busy_box"], st["busy_over_body"]),
                         (False, "", None, False))
        self.assertFalse(mark.winfo_ismapped())
        self.assert_no_move(before, h.snapshot(probes), "idle() moved something")

    def test_busy_lies_over_the_body_only_when_asked(self):
        card, probes, _chart = self.build_chart_card()
        before = h.snapshot(probes)
        card.busy("Drawing...", where="body")
        self.settle()
        st = card.test_state()
        self.assertEqual(st["busy_where"], "body")
        self.assertTrue(st["busy_over_body"])
        self.assertEqual(st["busy_shown"], "Drawing...")
        self.assertTrue(self.boxes_intersect(h.box(card._busy_mark()), h.box(card.body)))
        self.assert_box_inside_card(card, "busy_box")
        self.assert_no_move(before, h.snapshot(probes))
        # asked again without a place: back to the line, off the body
        card.busy("Drawing...")
        self.settle()
        st = card.test_state()
        self.assertEqual((st["busy_where"], st["busy_over_body"]), ("head", False))
        self.assertFalse(card._busy_label.winfo_ismapped())
        card.idle()
        self.settle()
        self.assert_no_move(before, h.snapshot(probes))
        with self.assertRaises(ValueError):
            card.busy("x", where="over the plot")

    def test_busy_words_of_a_titled_card_stand_in_the_title_line(self):
        card, probes, chart = self.build_chart_card(title="Trend")
        before = h.snapshot(probes)
        card.busy("Drawing...")
        self.settle()
        st = card.test_state()
        self.assertEqual((st["busy_where"], st["busy_over_body"]), ("head", False))
        self.assertEqual(st["busy_shown"], "Drawing...")
        mark, head = h.box(card._busy_mark()), h.box(card.head)
        self.assertTrue(head[0] <= mark[0] and mark[0] + mark[2] <= head[0] + head[2]
                        and head[1] <= mark[1] and mark[1] + mark[3] <= head[1] + head[3],
                        "the busy words %s are not inside the title line %s" % (mark, head))
        self.assertFalse(self.boxes_intersect(mark, h.box(chart)))
        self.assert_no_move(before, h.snapshot(probes))
        # a titled card may still be asked to put them over its body
        card.busy("Drawing...", where="body")
        self.settle()
        st = card.test_state()
        self.assertTrue(st["busy_over_body"])
        self.assertEqual(st["title_shown"], "Trend")
        card.idle()
        self.settle()
        self.assertIsNone(card.test_state()["busy_box"])
        self.assert_no_move(before, h.snapshot(probes))

    def test_busy_words_stay_inside_when_the_title_fills_the_line(self):
        card, probes = self.build(actions=[("Add...", lambda: None), ("Remove", lambda: None)])
        card.set_title(LONG_TITLE)
        self.settle()
        before = h.snapshot(probes)
        card.busy(LONG_WORDS)
        self.settle()
        st = card.test_state()
        self.assert_box_inside_card(card, "busy_box")
        self.assertTrue(st["busy_shown"].endswith(ELLIPSIS), "words longer than the line are cut")
        self.assertEqual(st["busy_text"], LONG_WORDS)
        # the words end left of the action buttons
        x, _y, w, _h = st["busy_box"]
        first = card.action_buttons[0]
        self.assertLessEqual(x + w, first.winfo_rootx() - card.winfo_rootx())
        # and start after the title, which is cut with its ellipsis to the room they leave it
        self.assertTrue(st["title_shown"].endswith(ELLIPSIS))
        title_x = card.title_box.winfo_rootx() - card.winfo_rootx()
        self.assertGreaterEqual(x, title_x + theme.measure(st["title_shown"], "bold"),
                                "the busy words lie over the title's text")
        self.assert_no_move(before, h.snapshot(probes))
        card.idle()
        self.settle()
        self.assertGreater(len(card.test_state()["title_shown"]), len(st["title_shown"]),
                           "idle gives the title its whole room back")
        self.assert_no_move(before, h.snapshot(probes))

    def test_short_title_and_words_stand_side_by_side_uncut(self):
        card, probes = self.build(title="Fit")
        card.busy("Fitting...")
        self.settle()
        st = card.test_state()
        self.assertEqual((st["title_shown"], st["busy_shown"]), ("Fit", "Fitting..."))
        self.assertIsNone(st["title_tooltip"])
        title_x = card.title_box.winfo_rootx() - card.winfo_rootx()
        self.assertGreater(st["busy_box"][0], title_x + theme.measure("Fit", "bold"))
        self.assert_box_inside_card(card, "busy_box")

    def test_owners_are_counted(self):
        card, _ = self.build()
        chart = object()
        card.busy("Drawing...", who=chart)
        card.busy("Loading...", who="table")
        self.assertEqual(card.busy_text(), "Loading...")
        card.idle("table")
        self.assertEqual(card.busy_text(), "Drawing...")
        card.idle(chart)
        self.assertFalse(card.test_state()["busy"])
        card.busy("a", who="x")
        card.busy("b", who="y")
        card.idle()
        self.assertEqual(card.busy_text(), "")

    def test_busy_variant_drives_its_reserved_progress_line(self):
        card, probes = self.build(variant="busy")
        probes["progress"] = card.progress_slot
        before = h.snapshot(probes)
        afters = set(self.root.tk.splitlist(self.root.tk.call("after", "info")))
        card.busy("Loading...")
        self.pump(60)
        self.assertEqual(card.test_state()["progress"], "indeterminate")
        self.assert_no_move(before, h.snapshot(probes), "the progress line moved something")
        card.busy("Loading...", fraction=0.5)
        self.settle()
        self.assertEqual(card.test_state()["progress"], "determinate")
        self.assert_no_move(before, h.snapshot(probes))
        card.idle()
        self.settle()
        self.assertEqual(card.test_state()["progress"], "")
        self.assert_no_move(before, h.snapshot(probes))
        left = set(self.root.tk.splitlist(self.root.tk.call("after", "info"))) - afters
        self.assertEqual(left, set(), "idle() left a timer of the bar's animation")

    # ------------------------------------------------------------------ title

    def test_a_long_title_widens_nothing_and_is_cut(self):
        card, probes = self.build(actions=[("Add...", lambda: None)])
        before, req = h.snapshot(probes), card.test_state()["req_size"]
        self.assertEqual(card.test_state()["title_shown"], "Sources")
        card.set_title(LONG_TITLE)
        self.settle()
        st = card.test_state()
        self.assertGreater(len(LONG_TITLE), 300)
        self.assertEqual(st["req_size"], req, "a title changed the card's requested size")
        self.assert_no_move(before, h.snapshot(probes), "a title moved something")
        self.assertEqual(st["title"], LONG_TITLE)
        self.assertTrue(st["title_shown"].endswith(ELLIPSIS))
        self.assertLess(len(st["title_shown"]), len(LONG_TITLE))
        self.assertEqual(st["title_tooltip"], LONG_TITLE)
        self.assert_inside(card.title_box, card.head, "the title's room")
        self.assertLessEqual(theme.measure(st["title_shown"], "bold"), card.title_box.winfo_width())
        card.set_title("Sources")
        self.settle()
        st = card.test_state()
        self.assertEqual((st["title_shown"], st["title_tooltip"]), ("Sources", None))
        self.assert_no_move(before, h.snapshot(probes))

    def test_an_action_added_later_keeps_the_title_line_height(self):
        card, probes = self.build()
        before = h.snapshot(probes)
        card.add_action("Add...", lambda: None)
        self.settle()
        self.assert_no_move(before, h.snapshot(probes), "an action button changed a height")
        self.assertEqual(card.test_state()["actions"], ["Add..."])

    # ------------------------------------------------------------------ notice

    def test_notice_fills_its_reserved_slot_and_moves_nothing(self):
        card, probes = self.build(variant="notice")
        probes["notice_slot"] = card.notice_slot
        hits = []
        before, req = h.snapshot(probes), card.test_state()["req_size"]
        card.notice("3 files could not be read: " + "name.csv, " * 40, "warn",
                    actions=[("Show", lambda: hits.append("show"))])
        self.settle()
        st = card.test_state()
        self.assertEqual(st["req_size"], req)
        self.assert_no_move(before, h.snapshot(probes), "notice() moved something")
        self.assertEqual(st["notice_kind"], "warn")
        self.assertEqual(st["notice_actions"], ["Show"])
        self.assertTrue(st["notice_shown"].endswith(ELLIPSIS))
        self.assert_box_inside_card(card, "notice_box")
        # the strip is exactly the reserved slot
        slot = card.notice_slot
        self.assertEqual(st["notice_box"], (slot.winfo_rootx() - card.winfo_rootx(),
                                            slot.winfo_rooty() - card.winfo_rooty(),
                                            slot.winfo_width(), slot.winfo_height()))
        self.assert_inside(card.notice_buttons[0], slot, "the notice's button")
        card.notice_buttons[0].invoke()
        self.assertEqual(hits, ["show"])
        card.clear_notice()
        self.settle()
        st = card.test_state()
        self.assertEqual((st["notice"], st["notice_kind"], st["notice_actions"]), ("", "", []))
        self.assertIsNone(st["notice_box"])
        self.assert_no_move(before, h.snapshot(probes), "clear_notice() moved something")

    def test_notice_is_an_overlay_in_a_plain_card(self):
        card, probes = self.build(variant="plain")
        before, req = h.snapshot(probes), card.test_state()["req_size"]
        for kind in ("info", "ok", "warn", "error"):
            card.notice("A notice of kind %s" % kind, kind)
            self.settle()
            st = card.test_state()
            self.assertEqual(st["notice_kind"], kind)
            self.assertEqual(st["req_size"], req)
            self.assert_no_move(before, h.snapshot(probes), "notice() moved something")
            self.assert_box_inside_card(card, "notice_box")
            # over the top of the body
            self.assertEqual(st["notice_box"][1], card.body.winfo_rooty() - card.winfo_rooty())
        card.clear_notice()
        self.settle()
        self.assert_no_move(before, h.snapshot(probes))

    # ------------------------------------------------------------------ fold

    def test_fold_and_unfold_come_back_to_the_same_geometry(self):
        card, probes = self.build(variant="collapsible", stretch=False)
        before = h.snapshot(probes)
        full = card.winfo_reqheight()
        card.collapse()
        self.settle()
        self.assertTrue(card.collapsed)
        self.assertFalse(card.body.winfo_ismapped())
        self.assertLess(card.winfo_reqheight(), full)
        card.toggle()
        self.settle()
        self.assertFalse(card.collapsed)
        self.assert_no_move(before, h.snapshot(probes), "unfolding did not restore the geometry")
        # data never folds: the other variants ignore it
        plain = Card(self.root, "Plain")
        plain.collapse()
        self.assertFalse(plain.collapsed)

    # ------------------------------------------------------------------ the surface and the rest

    def test_widgets_under_a_card_are_white_without_being_told(self):
        card, _ = self.build()
        self.assertEqual(str(ttk.Label(card.body, text="x").cget("style")), "Card.TLabel")
        self.assertEqual(str(ttk.Frame(card.body).cget("style")), "CardBody.TFrame")
        self.assertEqual(str(ttk.Checkbutton(card.body).cget("style")), "Card.TCheckbutton")
        self.assertEqual(theme.surface_of(card.body), "panel")
        self.assertEqual(card.winfo_class(), "Card")

    def test_fixed_size_and_helpers(self):
        card, probes = self.build()
        self.assertIs(card_of(probes["inner"]), card)
        self.assertIsNone(card_of(card))
        # the same gap between two cards, across and down
        left, below = probes["left"], probes["below"]
        self.assertEqual(card.winfo_rootx() - (left.winfo_rootx() + left.winfo_width()), card_gap())
        self.assertEqual(below.winfo_rooty() - (left.winfo_rooty() + left.winfo_height()), card_gap())
        fixed = Card(self.root, "Fixed", size=(300, 200))
        ttk.Label(fixed.body, text="x" * 400).grid()
        self.settle()
        self.assertEqual(fixed.test_state()["req_size"], (theme.P(300), theme.P(200)))
        with self.assertRaises(ValueError):
            Card(self.root, "x", variant="floating")
        self.assertEqual(Card.VARIANTS, ("plain", "busy", "notice", "collapsible"))


class CardTest125(CardTest):
    """The same guarantees at 125 % (120 dpi)."""
    SCALE = 1.25


if __name__ == "__main__":
    unittest.main()
