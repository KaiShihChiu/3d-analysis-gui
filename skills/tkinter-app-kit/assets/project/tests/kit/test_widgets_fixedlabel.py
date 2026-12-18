"""FixedLabel: the room it asks for never depends on its text, so data never widens a column; a text
that does not fit ends in an ellipsis and the tooltip holds all of it."""
import unittest
from tkinter import ttk

from tests.kit import _a_helper as h
from tkkit import theme
from tkkit.widgets.card import Card
from tkkit.widgets.fixedlabel import FixedLabel
from tkkit.widgets.tooltip import ELLIPSIS, MORE

LONG = "a_very_long_measurement_file_name_of_2026 with words behind it, " * 8       # 512 characters
PATH = "D:/results/2026/run_0042/long_folder_name/measurement_file_name.csv"
SENTENCE = "12 rows loaded, 3 skipped as empty and 4 more that could not be read at all"


class FixedLabelTest(h.KitCase):
    SIZE = (900, 500)

    def build(self, width_chars=24, sticky="w", parent=None, **kw):
        """left | the label | right, and a line below, in a frame that fills the window."""
        host = ttk.Frame(parent if parent is not None else self.root)
        if parent is None:
            host.pack(fill="both", expand=True)
        else:
            host.grid(row=0, column=0, sticky="nsew")
        left = ttk.Label(host, text="Name")
        left.grid(row=0, column=0, sticky="w")
        label = FixedLabel(host, width_chars, **kw)
        label.grid(row=0, column=1, sticky=sticky)
        right = ttk.Label(host, text="right")
        right.grid(row=0, column=2, sticky="w")
        below = ttk.Label(host, text="below")
        below.grid(row=1, column=0, columnspan=3, sticky="w")
        self.settle()
        return label, {"left": left, "label": label, "right": right, "below": below}

    def req(self, label):
        return label.winfo_reqwidth(), label.winfo_reqheight()

    def assert_lines_fit(self, label, font="body"):
        st = label.test_state()
        drawn = st["shown_text"].split("\n")
        self.assertLessEqual(len(drawn), label.lines)
        for line in drawn:
            self.assertLessEqual(theme.measure(line, font), st["width"],
                                 "the drawn line %r is wider than the label (%d px)" % (line, st["width"]))

    # ------------------------------------------------------------------ the room

    def test_the_asked_size_is_the_same_for_no_text_a_short_one_and_500_characters(self):
        for lines in (1, 2):
            label, probes = self.build(lines=lines)
            req, before = self.req(label), h.snapshot(probes)
            self.assertEqual(req, (int(round(24 * theme.char_w("body"))), lines * theme.line_h("body")))
            self.assertEqual((label.winfo_width(), label.winfo_height()), req)
            for text in ("", "short", LONG, PATH, "W" * 500, None, "two\nlines\nand\nmore"):
                label.set(text)
                self.settle()
                self.assertEqual(self.req(label), req, "set(%r...) changed the asked size" % (text or "")[:16])
                self.assert_no_move(before, h.snapshot(probes), "set(%r...) moved something" % (text or "")[:16])
                self.assert_lines_fit(label)
            label.master.destroy()

    def test_the_right_neighbour_never_moves(self):
        label, probes = self.build()
        at = h.box(probes["right"])
        for text in (LONG, "", "x", PATH * 4):
            label.set(text)
            self.settle()
            self.assertEqual(h.box(probes["right"]), at, "the neighbour moved with the text")

    def test_the_text_given_at_the_start_is_shown(self):
        label, probes = self.build(text=LONG)
        st = label.test_state()
        self.assertEqual(label.text, LONG)
        self.assertTrue(st["cut"])
        self.assertEqual(label.shown_text, st["shown_text"])
        self.assertEqual(str(label.label.cget("text")), st["shown_text"])
        self.assert_lines_fit(label)

    # ------------------------------------------------------------------ the cut

    def test_end_cut_ends_with_an_ellipsis(self):
        label, probes = self.build(where="end")
        label.set(PATH)
        st = label.test_state()
        self.assertTrue(st["cut"])
        self.assertTrue(st["shown_text"].endswith(ELLIPSIS))
        self.assertTrue(PATH.startswith(st["shown_text"][:-1]))
        self.assert_lines_fit(label)

    def test_middle_cut_keeps_both_ends(self):
        label, probes = self.build(where="middle")
        label.set(PATH)
        st = label.test_state()
        self.assertTrue(st["cut"])
        head, mark, tail = st["shown_text"].partition(ELLIPSIS)
        self.assertEqual(mark, ELLIPSIS)
        self.assertTrue(head and tail, "an end was lost: %r" % st["shown_text"])
        self.assertTrue(PATH.startswith(head) and PATH.endswith(tail))
        self.assertTrue(st["shown_text"].endswith(".csv"), "a file name keeps its end")
        self.assert_lines_fit(label)

    def test_words_cut_ends_after_a_whole_word_with_more(self):
        label, probes = self.build(where="words")
        label.set(SENTENCE)
        st = label.test_state()
        self.assertTrue(st["cut"])
        self.assertTrue(st["shown_text"].endswith(MORE))
        kept = st["shown_text"][:-len(MORE)]
        self.assertTrue(SENTENCE.startswith(kept))
        self.assertIn(SENTENCE[len(kept)], " ,;:-", "the cut fell inside a word")
        self.assert_lines_fit(label)

    def test_a_tip_says_more_than_the_text_until_the_next_set(self):
        label, probes = self.build()
        label.set("+3 more", tip="north; south; east")
        self.assertFalse(label.test_state()["cut"])
        self.assertEqual(label.test_state()["tooltip"], "north; south; east")
        label.set("fits")
        self.assertIsNone(label.test_state()["tooltip"], "the tip of the text before stayed")

    def test_the_tooltip_holds_the_whole_text_only_when_it_is_cut(self):
        label, probes = self.build()
        self.assertIsNone(label.test_state()["tooltip"])
        label.set(LONG)
        st = label.test_state()
        self.assertTrue(st["cut"])
        self.assertEqual(st["tooltip"], LONG)
        self.assertEqual(label.tooltip.test_state()["text"], LONG)
        label.set("fits")
        st = label.test_state()
        self.assertFalse(st["cut"])
        self.assertEqual(st["shown_text"], "fits")
        self.assertIsNone(st["tooltip"], "a text shown whole needs no tooltip")
        label.set(LONG)
        label.set("")
        self.assertIsNone(label.test_state()["tooltip"])

    def test_two_lines_wrap_and_the_last_one_is_cut(self):
        label, probes = self.build(lines=2)
        label.set(SENTENCE + ", " + SENTENCE)
        st = label.test_state()
        drawn = st["shown_text"].split("\n")
        self.assertEqual(len(drawn), 2)
        self.assertNotIn(ELLIPSIS, drawn[0])
        self.assertTrue(drawn[1].endswith(ELLIPSIS))
        self.assertTrue(st["text"].startswith(" ".join(drawn)[:-1]))
        self.assertEqual(st["req_height"], 2 * theme.line_h("body"))
        self.assertEqual(st["tooltip"], st["text"])
        self.assert_lines_fit(label)
        label.set("two short lines of text that fit here")
        st = label.test_state()
        self.assertFalse(ELLIPSIS in st["shown_text"])
        self.assertEqual(st["shown_text"].replace("\n", " "), st["text"])

    # ------------------------------------------------------------------ more room

    def test_stretched_it_uses_the_room_it_got_and_still_asks_the_same(self):
        plain, _ = self.build()
        plain.set(LONG)
        short = plain.test_state()
        plain.master.destroy()

        host = ttk.Frame(self.root)
        host.pack(fill="both", expand=True)
        host.columnconfigure(0, weight=1)
        label = FixedLabel(host, 24)
        label.grid(row=0, column=0, sticky="ew")
        right = ttk.Label(host, text="right")
        right.grid(row=0, column=1)
        self.settle()
        req, at = self.req(label), h.box(right)
        self.assertEqual(req, (short["req_width"], short["req_height"]))
        self.assertGreater(label.winfo_width(), 2 * req[0], "sticky='ew' gave no more room")
        label.set(LONG)
        self.settle()
        st = label.test_state()
        self.assertTrue(st["cut"])
        self.assertGreater(len(st["shown_text"]), 2 * len(short["shown_text"]),
                           "the wider label did not use its room")
        self.assert_lines_fit(label)
        self.assertEqual(self.req(label), req)
        self.assertEqual(h.box(right), at)
        mid = "exactly as long as a label of 24 characters can show and then some"
        label.set(mid)
        self.settle()
        self.assertFalse(label.test_state()["cut"], "a text that fits the wider room was cut")

    # ------------------------------------------------------------------ the look

    def test_set_kind_changes_the_style(self):
        label, probes = self.build()
        self.assertEqual(str(label.label.cget("style")), "TLabel")
        for kind in theme.KINDS:
            label.set("a value", kind=kind)
            self.assertEqual(str(label.label.cget("style")), theme.label_style(kind, "bg"))
            self.assertEqual(label.test_state()["kind"], kind)
        label.set("another value")                          # no kind given: the kind stays
        self.assertEqual(label.test_state()["kind"], theme.KINDS[-1])
        label.master.destroy()
        label, probes = self.build(kind="muted")
        self.assertEqual(str(label.label.cget("style")), "Muted.TLabel")

    def test_on_a_card_it_is_white(self):
        card = Card(self.root, "Sources")
        card.pack(fill="x")
        label, probes = self.build(parent=card.body)
        style = ttk.Style(self.root)
        self.assertEqual(str(label.cget("style")), "CardBody.TFrame")
        self.assertEqual(str(label.label.cget("style")), "Card.TLabel")
        self.assertEqual(str(style.lookup("Card.TLabel", "background")), theme.COLOR["panel"])
        self.assertEqual(str(style.lookup("CardBody.TFrame", "background")), theme.COLOR["panel"])
        for kind in theme.KINDS:
            label.set("a value", kind=kind)
            name = str(label.label.cget("style"))
            self.assertEqual(name, theme.label_style(kind, "panel"))
            self.assertTrue(name.startswith("Card"))
            self.assertEqual(str(style.lookup(name, "background")), theme.COLOR["panel"])
        told = FixedLabel(self.root, 10, on="bar")          # the surface can be told
        self.assertEqual(str(told.label.cget("style")), "Bar.TLabel")

    def test_another_font_sizes_the_room_and_is_the_labels_font(self):
        label, probes = self.build(font="bold")
        self.assertEqual(self.req(label), (int(round(24 * theme.char_w("bold"))), theme.line_h("bold")))
        self.assertEqual(str(label.label.cget("font")), theme.FONT["bold"])
        label.set(LONG)
        self.assert_lines_fit(label, font="bold")
        self.assertTrue(label.test_state()["shown_text"].endswith(ELLIPSIS))


class FixedLabelTest125(FixedLabelTest):
    SCALE = 1.25


if __name__ == "__main__":
    unittest.main()
