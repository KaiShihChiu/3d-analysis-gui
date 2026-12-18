"""Slot: a text of any length or a child appears and disappears without moving a neighbour or
changing the size the slot asks for; a text wider than the slot is cut and kept in the tooltip."""
import unittest
from tkinter import ttk

from tests.kit import _a_helper as h
from tkkit import theme
from tkkit.widgets.slot import Slot
from tkkit.widgets.tooltip import ELLIPSIS

LONG = "3 rows of the file could not be read and were left out of the result; " * 8     # 560 characters
NO_SPACE = "measurement_file_name_without_any_space_" * 10
TEXTS = ("ok", LONG, "two words", "first\nsecond\nthird\nfourth\nfifth", NO_SPACE, "")


class SlotTest(h.KitCase):
    SIZE = (900, 500)

    def build(self, lines=1, width_chars=30, style=None, **kw):
        """above / the slot | right / below, in a frame that fills the window."""
        host = ttk.Frame(self.root, **({"style": style} if style else {}))
        host.pack(fill="both", expand=True)
        above = ttk.Label(host, text="above")
        above.grid(row=0, column=0, sticky="w")
        slot = Slot(host, lines=lines, width_chars=width_chars, **kw)
        if width_chars:
            slot.grid(row=1, column=0, sticky="w")
        else:
            host.columnconfigure(0, weight=1)       # no width asked: the layout gives it
            slot.grid(row=1, column=0, sticky="ew")
        right = ttk.Label(host, text="right")
        right.grid(row=1, column=1, sticky="w")
        below = ttk.Label(host, text="below")
        below.grid(row=2, column=0, sticky="w")
        self.settle()
        return slot, {"above": above, "slot": slot, "right": right, "below": below}

    def req(self, slot):
        return slot.winfo_reqwidth(), slot.winfo_reqheight()

    def assert_lines_fit(self, slot, room=None):
        st = slot.test_state()
        room = st["width"] if room is None else room
        drawn = st["shown_text"].split("\n")
        self.assertLessEqual(len(drawn), st["lines"], "more lines drawn than the slot has")
        for line in drawn:
            self.assertLessEqual(theme.measure(line, "body"), room,
                                 "the drawn line %r is wider than the slot (%d px)" % (line, room))

    # ------------------------------------------------------------------ nothing moves

    def shows_and_clears_without_a_move(self, lines, width_chars):
        slot, probes = self.build(lines=lines, width_chars=width_chars)
        before, req = h.snapshot(probes), self.req(slot)
        self.assertEqual(req[1], lines * theme.line_h("body"))
        if width_chars:
            self.assertEqual(req[0], int(round(width_chars * theme.char_w("body"))))
            self.assertEqual(slot.winfo_width(), req[0])
        else:
            self.assertGreater(slot.winfo_width(), theme.P(300), "sticky='ew' gave the slot no room")
        self.assertEqual(slot.winfo_height(), req[1])
        for kind, text in zip(("info", "warn", "error", "ok", "muted", "busy"), TEXTS):
            slot.show(text, kind=kind)
            self.settle()
            self.assert_no_move(before, h.snapshot(probes), "show(%r...) moved something" % text[:20])
            self.assertEqual(self.req(slot), req, "show(%r...) changed the asked size" % text[:20])
            self.assert_lines_fit(slot)
            slot.clear()
            self.settle()
            self.assert_no_move(before, h.snapshot(probes), "clear() moved something")
            self.assertEqual(self.req(slot), req)
            self.assertFalse(slot.test_state()["shown"])
        child = ttk.Progressbar(slot, mode="determinate", maximum=100, value=40)
        slot.show(child)
        self.settle()
        self.assert_no_move(before, h.snapshot(probes), "show(child) moved something")
        self.assertEqual(self.req(slot), req, "a child changed the asked size")
        slot.clear()
        self.settle()
        self.assert_no_move(before, h.snapshot(probes), "clear() of a child moved something")
        self.assertEqual(self.req(slot), req)

    def test_one_line_of_a_given_width_moves_nothing(self):
        self.shows_and_clears_without_a_move(1, 30)

    def test_three_lines_of_a_given_width_move_nothing(self):
        self.shows_and_clears_without_a_move(3, 30)

    def test_one_line_stretched_by_the_layout_moves_nothing(self):
        self.shows_and_clears_without_a_move(1, None)

    def test_three_lines_stretched_by_the_layout_move_nothing(self):
        self.shows_and_clears_without_a_move(3, None)

    # ------------------------------------------------------------------ the text

    def test_a_long_text_is_cut_with_an_ellipsis_and_the_tooltip_holds_all_of_it(self):
        slot, probes = self.build(lines=1, width_chars=30)
        slot.show(LONG, kind="warn")
        self.settle()
        st = slot.test_state()
        self.assertTrue(st["shown"] and st["cut"])
        self.assertEqual(st["text"], LONG)
        self.assertEqual(slot.text, LONG)
        self.assertTrue(st["shown_text"].endswith(ELLIPSIS))
        self.assertTrue(LONG.startswith(st["shown_text"][:-1]))
        self.assertEqual(str(slot.label.cget("text")), st["shown_text"])
        self.assertEqual(slot.tooltip.test_state()["text"], LONG)
        self.assert_lines_fit(slot)

    def test_a_tail_stays_whole_and_the_text_before_it_is_what_is_cut(self):
        slot, probes = self.build(lines=1, width_chars=30)
        before, req = h.snapshot(probes), self.req(slot)
        tail = "   (click for all)"
        slot.show(LONG, kind="warn", tail=tail)
        self.settle()
        st = slot.test_state()
        self.assertEqual((st["text"], slot.text), (LONG + tail, LONG + tail), "the whole text holds the tail")
        self.assertTrue(st["cut"])
        self.assertTrue(st["shown_text"].endswith(ELLIPSIS + tail), st["shown_text"])
        self.assertTrue(LONG.startswith(st["shown_text"][:-len(ELLIPSIS + tail)].rstrip()))
        self.assertEqual(slot.tooltip.test_state()["text"], LONG + tail, "the whole of it is in the tooltip")
        self.assert_lines_fit(slot)
        self.assert_no_move(before, h.snapshot(probes))
        self.assertEqual(self.req(slot), req)
        slot.show("2 notes", tail=tail)                      # it fits: nothing is cut, no tooltip
        st = slot.test_state()
        self.assertEqual((st["shown_text"], st["cut"]), ("2 notes" + tail, False))
        self.assertIsNone(slot.tooltip.test_state()["text"])
        slot.show(LONG, tail=LONG)                           # a tail that has no room is cut like any text
        self.assert_lines_fit(slot)
        self.assertTrue(slot.test_state()["shown_text"].endswith(ELLIPSIS))
        slot.show("plain")                                   # the next text has no tail
        self.assertEqual(slot.test_state()["text"], "plain")

    def test_a_tip_says_more_than_the_text_until_the_next_show(self):
        slot, probes = self.build(lines=1, width_chars=30)
        before = h.snapshot(probes)
        slot.show("+3 more", "muted", tip="north; south; east")
        self.settle()
        self.assertFalse(slot.test_state()["cut"])
        self.assertEqual(slot.tooltip.test_state()["text"], "north; south; east")
        self.root.geometry("700x500")                     # a new fit keeps the owner's tip
        self.settle()
        self.assertEqual(slot.tooltip.test_state()["text"], "north; south; east")
        self.root.geometry("%dx%d" % self.SIZE)
        self.settle()
        self.assert_no_move(before, h.snapshot(probes))
        slot.show("12 rows loaded")
        self.assertIsNone(slot.tooltip.test_state()["text"], "the tip of the text before stayed")
        slot.show("+3 more", tip="north; south; east")
        slot.clear()
        self.assertIsNone(slot.tooltip.test_state()["text"])

    def test_a_short_text_is_not_cut_and_has_no_tooltip(self):
        slot, probes = self.build(lines=1, width_chars=30)
        slot.show(LONG)
        slot.show("12 rows loaded")
        self.settle()
        st = slot.test_state()
        self.assertFalse(st["cut"])
        self.assertEqual(st["shown_text"], "12 rows loaded")
        self.assertIsNone(slot.tooltip.test_state()["text"], "a text shown whole needs no tooltip")
        slot.show(LONG)
        slot.clear()
        self.assertIsNone(slot.tooltip.test_state()["text"], "an empty slot kept a tooltip")
        self.assertEqual(slot.test_state()["shown_text"], "")

    def test_three_lines_wrap_and_only_the_last_is_cut(self):
        slot, probes = self.build(lines=3, width_chars=30)
        slot.show(LONG)
        self.settle()
        drawn = slot.test_state()["shown_text"].split("\n")
        self.assertEqual(len(drawn), 3)
        self.assertTrue(drawn[-1].endswith(ELLIPSIS))
        self.assertNotIn(ELLIPSIS, drawn[0] + drawn[1])
        self.assertTrue(LONG.startswith(" ".join(drawn)[:-1]))
        self.assertEqual(slot.tooltip.test_state()["text"], LONG)
        self.assert_lines_fit(slot)
        slot.show("fits in two lines of thirty characters each")
        self.settle()
        st = slot.test_state()
        self.assertFalse(ELLIPSIS in st["shown_text"])
        self.assertEqual(st["shown_text"].replace("\n", " "), st["text"])

    def test_the_drawn_text_never_exceeds_the_slot_whatever_the_width(self):
        for lines in (1, 3):
            for width_chars in (6, 17, 30, 61):
                slot, probes = self.build(lines=lines, width_chars=width_chars)
                for text in TEXTS + ("a " + NO_SPACE + " b c", "W" * 200, "i" * 200):
                    slot.show(text)
                    self.settle(1)
                    self.assert_lines_fit(slot)
                slot.master.destroy()

    def test_a_stretched_slot_fits_its_text_again_when_its_width_changes(self):
        holder = ttk.Frame(self.root, width=theme.P(200), height=theme.P(60))
        holder.pack(anchor="nw")
        holder.grid_propagate(False)
        holder.columnconfigure(0, weight=1)
        slot = Slot(holder, lines=1)
        slot.grid(row=0, column=0, sticky="ew")
        slot.show(LONG)
        self.settle()
        narrow = slot.test_state()
        self.assertEqual(narrow["width"], theme.P(200))
        self.assert_lines_fit(slot)
        holder.configure(width=theme.P(600))
        self.settle()
        wide = slot.test_state()
        self.assertEqual(wide["width"], theme.P(600))
        self.assertGreater(len(wide["shown_text"]), len(narrow["shown_text"]))
        self.assert_lines_fit(slot)
        self.assertEqual((wide["req_width"], wide["req_height"]),
                         (narrow["req_width"], narrow["req_height"]))
        holder.configure(width=theme.P(120))
        self.settle()
        self.assert_lines_fit(slot)

    def test_pad_keeps_the_text_inside_the_padded_room(self):
        padx, pady = theme.S("m"), theme.S("xs")
        slot, probes = self.build(lines=1, width_chars=30, pad=(padx, pady))
        self.assertEqual(self.req(slot), (int(round(30 * theme.char_w("body"))) + 2 * padx,
                                          theme.line_h("body") + 2 * pady))
        slot.show(LONG)
        self.settle()
        self.assert_lines_fit(slot, room=slot.winfo_width() - 2 * padx)

    def test_kind_changes_the_style_on_the_window_and_on_a_card(self):
        for style, on in ((None, "bg"), ("Panel.TFrame", "panel"), ("Bar.TFrame", "bar")):
            slot, probes = self.build(style=style)
            self.assertEqual(str(slot.cget("style")), theme.frame_style(on))
            for kind in theme.KINDS:
                slot.show("a message", kind=kind)
                self.assertEqual(str(slot.label.cget("style")), theme.label_style(kind, on))
                self.assertEqual(slot.test_state()["kind"], kind)
            slot.master.destroy()
        slot, probes = self.build()
        slot.show("failed", kind="error")
        self.assertEqual(str(slot.label.cget("style")), "Error.TLabel")
        slot.show("fine")
        self.assertEqual(str(slot.label.cget("style")), "TLabel")

    # ------------------------------------------------------------------ a child

    def test_a_child_covers_the_slot_and_clear_removes_it(self):
        slot, probes = self.build(lines=1, width_chars=30)
        slot.show("a text first")
        child = ttk.Progressbar(slot, mode="determinate", maximum=100, value=40)
        slot.show(child)
        self.settle()
        st = slot.test_state()
        self.assertTrue(st["shown"] and st["child"])
        self.assertEqual(st["text"], "", "the text must go when a child comes")
        self.assertEqual(st["shown_text"], "")
        self.assertEqual(h.box(child), h.box(slot), "the child does not cover the slot")
        other = ttk.Frame(slot)
        slot.show(other)                                    # another child: the first one goes
        self.settle()
        self.assertFalse(child.winfo_ismapped())
        self.assertEqual(h.box(other), h.box(slot))
        slot.clear()
        self.settle()
        self.assertFalse(other.winfo_ismapped(), "clear() left the child on the slot")
        st = slot.test_state()
        self.assertFalse(st["shown"] or st["child"])
        slot.show(child)
        slot.show("a text again")                           # a text: the child goes
        self.settle()
        self.assertFalse(child.winfo_ismapped())
        self.assertEqual(slot.test_state()["shown_text"], "a text again")
        child.destroy()
        slot.show(other)
        other.destroy()
        slot.clear()                                        # a child destroyed by its owner: no error

    def test_height_px_gives_the_room_of_a_button(self):
        probe = ttk.Button(self.root, text="Try again")
        room = probe.winfo_reqheight()                      # what a button asks at this scale
        probe.destroy()
        self.assertGreater(room, theme.line_h("body"))
        slot, probes = self.build(lines=1, width_chars=30, height_px=room)
        before = h.snapshot(probes)
        self.assertEqual(slot.winfo_reqheight(), room)
        self.assertEqual(slot.winfo_height(), room)
        button = ttk.Button(slot, text="Try again")
        slot.show(button)
        self.settle()
        self.assertEqual(h.box(button), h.box(slot))
        self.assertEqual(button.winfo_height(), button.winfo_reqheight(), "the button is squeezed")
        self.assert_no_move(before, h.snapshot(probes))
        slot.clear()
        slot.show("a text in the same room")
        self.settle()
        self.assert_no_move(before, h.snapshot(probes))
        low = Slot(slot.master, lines=2, height_px=1)       # never lower than its lines
        self.assertEqual(low.winfo_reqheight(), 2 * theme.line_h("body"))


class SlotTest125(SlotTest):
    SCALE = 1.25


if __name__ == "__main__":
    unittest.main()
