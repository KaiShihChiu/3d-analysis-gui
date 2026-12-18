"""ellipsize and wrap_lines never give a text wider than its room; a Tooltip makes no window in the
background, lets go of its own bindings only, and leaves nothing pending."""
import random
import tkinter as tk
import unittest
from tkinter import ttk

from tests.kit import _a_helper as h
from tkkit import theme
from tkkit.widgets import tooltip
from tkkit.widgets.tooltip import ELLIPSIS, MORE, Tooltip, ellipsize, unbind_one, wrap_lines

LETTERS = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
MARKS = "    .,;:-_/\\()WMil\u00e9\u00fc\u4e2d"
WORDS = ("rows", "loaded", "skipped", "as", "empty", "of", "the", "folder", "a", "result", "12",
         "3,204", "files;", "read", "again", "not", "measured", "in", "time")


def random_texts(count, seed):
    rnd = random.Random(seed)
    for _ in range(count):
        n = rnd.randint(0, 80)
        width = 0 if rnd.random() < 0.1 else rnd.randint(1, 320)
        yield "".join(rnd.choice(LETTERS + MARKS) for _ in range(n)), width


def random_sentences(count, seed):
    rnd = random.Random(seed)
    for _ in range(count):
        yield (" ".join(rnd.choice(WORDS) for _ in range(rnd.randint(1, 60))),
               rnd.randint(80, 400), rnd.choice((1, 2, 3, 5)))


class EllipsizeTest(h.KitCase):
    SIZE = (400, 300)

    def never_wider(self, where):
        zero = fitted = cut = 0
        for text, width in random_texts(200, seed=7):
            out = ellipsize(text, "body", width, where=where)
            if width == 0:
                zero += 1
                self.assertEqual(out, text, "width 0 (not known yet) must give the text itself")
            elif theme.measure(text, "body") <= width:
                fitted += 1
                self.assertEqual(out, text, "a text that fits was changed")
            else:
                cut += 1
                self.assertIn(ELLIPSIS, out)
                self.assertNotEqual(out, text)
                self.assertTrue(theme.measure(out, "body") <= width or out == ELLIPSIS,
                                "%r cut to %d px (%s) is %d px wide: %r" % (
                                    text, width, where, theme.measure(out, "body"), out))
        self.assertGreater(cut, 50, "the sample cut too few texts to show anything")
        self.assertGreater(fitted, 10)

    def test_end_never_returns_a_text_wider_than_the_width(self):
        self.never_wider("end")

    def test_middle_never_returns_a_text_wider_than_the_width(self):
        self.never_wider("middle")

    def test_words_never_returns_a_text_wider_than_the_width(self):
        self.never_wider("words")

    def test_other_fonts_are_measured_in_their_own_font(self):
        text = "Measurement results of the whole folder"
        for font in ("small", "bold", "title", "mono"):
            width = theme.measure(text, font) // 2
            out = ellipsize(text, font, width)
            self.assertLessEqual(theme.measure(out, font), width, font)
            self.assertTrue(out.endswith(ELLIPSIS))
            # a named font ("TkkitBold") is the same as its key
            self.assertEqual(ellipsize(text, theme.FONT[font], width), out)

    def test_returns_the_text_itself_when_it_fits_or_the_width_is_not_known(self):
        text = "a short text"
        wide = theme.measure(text, "body")
        for where in ("end", "middle", "words"):
            self.assertEqual(ellipsize(text, "body", wide, where), text)
            self.assertEqual(ellipsize(text, "body", wide + 100, where), text)
            self.assertEqual(ellipsize(text, "body", 0, where), text)
            self.assertEqual(ellipsize(text, "body", -5, where), text)
            self.assertEqual(ellipsize("", "body", 50, where), "")
            self.assertEqual(ellipsize(None, "body", 50, where), "")

    def test_the_three_shapes_of_a_cut(self):
        path = "D:/results/2026/run_0042/measurement_file_name.csv"
        width = theme.measure(path, "body") // 2
        end = ellipsize(path, "body", width, "end")
        self.assertTrue(end.endswith(ELLIPSIS))
        self.assertTrue(path.startswith(end[:-1]))
        middle = ellipsize(path, "body", width, "middle")
        head, _, tail = middle.partition(ELLIPSIS)
        self.assertTrue(head and tail, "the middle cut lost an end: %r" % middle)
        self.assertTrue(path.startswith(head) and path.endswith(tail))
        self.assertGreater(len(tail), len(head), "the file name's end should keep the larger part")
        sentence = "12 rows loaded, 3 skipped as empty and 4 more that could not be read at all"
        words = ellipsize(sentence, "body", theme.measure(sentence, "body") // 2, "words")
        self.assertTrue(words.endswith(MORE))
        kept = words[:-len(MORE)]
        self.assertTrue(sentence.startswith(kept))
        self.assertIn(sentence[len(kept)], " ,;:-", "the cut fell inside a word: %r" % words)
        # no whole word fits: the cut falls back to the end shape
        tiny = ellipsize(sentence, "body", theme.measure("12 r", "body"), "words")
        self.assertTrue(tiny.endswith(ELLIPSIS))
        self.assertFalse(tiny.endswith(MORE))


class EllipsizeTest125(EllipsizeTest):
    SCALE = 1.25


class WrapLinesTest(h.KitCase):
    SIZE = (400, 300)

    def test_at_most_the_lines_asked_each_within_the_width_and_they_join_back(self):
        cut = whole = 0
        for text, width, lines in random_sentences(200, seed=11):
            out = wrap_lines(text, "body", width, lines)
            self.assertLessEqual(len(out), lines)
            self.assertGreaterEqual(len(out), 1)
            for line in out:
                self.assertLessEqual(theme.measure(line, "body"), width,
                                     "line %r of %r is wider than %d px" % (line, text, width))
            joined = " ".join(out)
            if joined == text:
                whole += 1
                continue
            cut += 1
            self.assertTrue(joined.endswith(ELLIPSIS), "a text was shortened without an ellipsis")
            self.assertTrue(text.startswith(joined[:-1]),
                            "the lines %r are not the start of %r" % (out, text))
            for line in out[:-1]:
                self.assertNotIn(ELLIPSIS, line, "only the last line is cut")
        self.assertGreater(cut, 30)
        self.assertGreater(whole, 30)

    def test_one_line_is_ellipsize_and_a_line_break_becomes_a_space(self):
        text = "first line\nsecond line of the same text"
        width = theme.measure(text, "body") // 2
        self.assertEqual(wrap_lines(text, "body", width, 1), [ellipsize(text.replace("\n", " "), "body", width)])
        self.assertEqual(wrap_lines(text, "body", 0, 3), [text.replace("\n", " ")])
        self.assertEqual(wrap_lines("", "body", 100, 3), [""])
        self.assertEqual(wrap_lines(None, "body", 100, 3), [""])

    def test_a_word_wider_than_the_room_is_cut_in_whatever_line_it_stands(self):
        long_word = "measurement_file_name_without_any_space_" * 4
        width = theme.P(120)
        for text in (long_word + " and then some words", "a " + long_word + " b c d e f",
                     long_word + " " + long_word + " " + long_word):
            for lines in (2, 3):
                out = wrap_lines(text, "body", width, lines)
                self.assertLessEqual(len(out), lines)
                for line in out:
                    self.assertLessEqual(theme.measure(line, "body"), width,
                                         "line %r is wider than the room" % line)
                self.assertIn(ELLIPSIS, "".join(out))

    def test_paragraphs_never_make_more_lines_and_what_is_lost_shows_an_ellipsis(self):
        width = theme.P(60)
        text = "one\ntwo three four five six seven eight nine ten eleven twelve"
        for lines in (2, 3, 4):
            out = wrap_lines(text, "body", width, lines)
            self.assertEqual(len(out), lines)
            self.assertEqual(out[0], "one")
            self.assertTrue(out[-1].endswith(ELLIPSIS), "the lost end shows no ellipsis: %r" % out)
            for line in out:
                self.assertLessEqual(theme.measure(line, "body"), width)
        self.assertEqual(wrap_lines("a\nb", "body", width, 2), ["a", "b"])
        self.assertEqual(wrap_lines("a\nb", "body", width, 5), ["a", "b"])
        three = wrap_lines("a\nb\nc", "body", width, 2)
        self.assertEqual(three, ["a", "b c"])

    def test_the_last_line_can_be_cut_in_the_middle_or_after_a_word(self):
        text = "a list of the files read: " + "D:/results/2026/run_0042/measurement_file_name.csv"
        out = wrap_lines(text, "body", theme.P(140), 2, where="middle")
        self.assertEqual(len(out), 2)
        self.assertIn(ELLIPSIS, out[-1])
        self.assertTrue(out[-1].endswith(".csv"))
        out = wrap_lines("12 rows loaded, 3 skipped as empty and 4 more that could not be read at all, "
                         "which is more than before", "body", theme.P(140), 2, where="words")
        self.assertTrue(out[-1].endswith(MORE))


class WrapLinesTest125(WrapLinesTest):
    SCALE = 1.25


class TooltipTest(h.KitCase):
    SIZE = (400, 300)

    def setUp(self):
        super(TooltipTest, self).setUp()
        # the rest of the pointer is read when a tip is armed: a short one keeps the tests short
        rest, tooltip.DELAY_MS = tooltip.DELAY_MS, 80
        self.addCleanup(setattr, tooltip, "DELAY_MS", rest)

    def build(self, text="the whole text"):
        label = ttk.Label(self.root, text="cut\u2026")
        label.pack(anchor="w")
        self.settle()
        return label, Tooltip(label, text)

    def toplevels(self, widget):
        found = []
        stack = [self.root]
        while stack:
            w = stack.pop()
            kids = w.winfo_children()
            found.extend(k for k in kids if isinstance(k, tk.Toplevel))
            stack.extend(kids)
        return found

    def pending(self):
        return self.root.tk.splitlist(self.root.tk.call("after", "info"))

    def test_in_a_background_window_it_makes_no_window_yet_says_what_it_would_show(self):
        label, tip = self.build()
        self.assertEqual(tip.test_state(), {"text": "the whole text", "shown": False, "window": False})
        tip.show(10, 10)
        self.settle()
        self.assertEqual(tip.test_state(), {"text": "the whole text", "shown": True, "window": False})
        self.assertEqual(self.toplevels(self.root), [], "a tooltip window was made in the background")
        tip.hide()
        self.assertFalse(tip.test_state()["shown"])
        tip.show(0, 0, text="another text")
        self.assertEqual(tip.test_state()["text"], "another text")
        self.assertTrue(tip.test_state()["shown"])
        self.assertEqual(self.toplevels(self.root), [])

    def test_the_tip_comes_after_a_rest_of_the_pointer_and_goes_when_it_leaves(self):
        label, tip = self.build()
        label.event_generate("<Motion>", x=2, y=2)
        self.root.update()
        self.assertFalse(tip.test_state()["shown"], "the tip came without a rest")
        self.assertIn(tip._after, self.pending())
        self.assertTrue(self.wait_for(lambda: tip.test_state()["shown"], 3.0))
        self.assertEqual(tip.test_state()["text"], "the whole text")
        self.assertFalse(tip.test_state()["window"])
        label.event_generate("<Leave>")
        self.root.update()
        self.assertFalse(tip.test_state()["shown"])
        label.event_generate("<Motion>", x=3, y=2)
        self.root.update()
        waiting = tip._after
        self.assertIn(waiting, self.pending())
        label.event_generate("<ButtonPress>", button=1, x=3, y=2)
        self.root.update()
        self.assertNotIn(waiting, self.pending(), "a press must drop the waiting tip")
        self.pump(tooltip.DELAY_MS + 100)
        self.assertFalse(tip.test_state()["shown"])

    def test_a_function_tooltip_gets_the_event(self):
        seen = []

        def text_of(event):
            seen.append(event)
            return None if event.x < 5 else "column %d" % (event.x // 10)

        label, tip = self.build(text_of)
        label.event_generate("<Motion>", x=27, y=3)
        self.root.update()
        self.assertEqual(len(seen), 1)
        self.assertEqual((seen[0].x, seen[0].y), (27, 3))
        self.assertIs(seen[0].widget, label)
        self.assertTrue(self.wait_for(lambda: tip.test_state()["shown"], 3.0))
        self.assertEqual(tip.test_state()["text"], "column 2")
        label.event_generate("<Motion>", x=2, y=3)             # a place without a text
        self.root.update()
        self.assertFalse(tip.test_state()["shown"])
        self.assertIsNone(tip.test_state()["text"])
        self.assertIsNone(tip._after)

    def test_set_empty_removes_the_tip(self):
        label, tip = self.build()
        tip.show(5, 5)
        self.assertTrue(tip.test_state()["shown"])
        tip.set("")
        self.assertEqual(tip.test_state(), {"text": None, "shown": False, "window": False})
        label.event_generate("<Motion>", x=2, y=2)
        self.root.update()
        self.assertIsNone(tip._after, "an empty tip waits for nothing")
        self.pump(tooltip.DELAY_MS + 100)
        self.assertFalse(tip.test_state()["shown"])
        tip.set("back again")
        label.event_generate("<Motion>", x=4, y=2)
        self.root.update()
        waiting = tip._after
        self.assertIn(waiting, self.pending())
        tip.set(None)                                          # while it waits
        self.assertNotIn(waiting, self.pending())
        self.assertIsNone(tip.test_state()["text"])

    def test_destroy_removes_its_own_bindings_only_and_leaves_no_after_callback(self):
        label = ttk.Label(self.root, text="cut\u2026")
        label.pack(anchor="w")
        others = []
        label.bind("<Motion>", lambda e: others.append("before"), add="+")
        tip = Tooltip(label, "the whole text")
        label.bind("<Motion>", lambda e: others.append("after"), add="+")
        self.settle()
        own = dict(tip._binds)
        self.assertEqual(sorted(own), ["<ButtonPress>", "<Leave>", "<Motion>"])
        for seq, fid in own.items():
            self.assertIn(fid, label.bind(seq))
        label.event_generate("<Motion>", x=2, y=2)
        self.root.update()
        self.assertEqual(others, ["before", "after"])
        waiting = tip._after
        self.assertIn(waiting, self.pending())

        tip.destroy()
        for seq, fid in own.items():
            self.assertNotIn(fid, label.bind(seq), "%s still holds the tooltip's command" % seq)
        self.assertNotIn(waiting, self.pending(), "destroy() left its after callback")
        self.assertEqual(tip.test_state()["shown"], False)
        del others[:]
        label.event_generate("<Motion>", x=6, y=2)
        self.root.update()
        self.assertEqual(others, ["before", "after"], "destroy() took away another module's bindings")
        self.assertIsNone(tip._after)
        self.pump(tooltip.DELAY_MS + 100)
        self.assertFalse(tip.test_state()["shown"])
        tip.destroy()                                          # twice is harmless

    def test_unbind_one_keeps_the_other_bindings(self):
        label = ttk.Label(self.root, text="x")
        label.pack()
        seen = []
        first = label.bind("<Enter>", lambda e: seen.append(1), add="+")
        second = label.bind("<Enter>", lambda e: seen.append(2), add="+")
        third = label.bind("<Enter>", lambda e: seen.append(3), add="+")
        unbind_one(label, "<Enter>", second)
        label.event_generate("<Enter>")
        self.root.update()
        self.assertEqual(seen, [1, 3])
        self.assertNotIn(second, label.bind("<Enter>"))
        unbind_one(label, "<Enter>", first)
        unbind_one(label, "<Enter>", third)
        self.assertEqual(label.bind("<Enter>").strip(), "")
        label.destroy()
        unbind_one(label, "<Enter>", third)                    # a widget that is gone: no error

    def test_a_widget_destroyed_while_its_tip_waits_raises_nothing(self):
        label, tip = self.build()
        label.event_generate("<Motion>", x=2, y=2)
        self.root.update()
        self.assertIsNotNone(tip._after)
        label.destroy()
        self.pump(tooltip.DELAY_MS + 150)       # the waiting callback runs; KitCase fails on an error
        self.assertFalse(tip.test_state()["shown"])
        self.assertEqual(self.toplevels(self.root), [])
        tip.destroy()

    def test_a_tooltip_changes_no_geometry(self):
        label, tip = self.build()
        before = h.snapshot({"label": label})
        req = (label.winfo_reqwidth(), label.winfo_reqheight())
        tip.show(5, 5)
        self.settle()
        tip.set("another, much longer text " * 20)
        tip.show(5, 5)
        self.settle()
        self.assert_no_move(before, h.snapshot({"label": label}))
        self.assertEqual((label.winfo_reqwidth(), label.winfo_reqheight()), req)


if __name__ == "__main__":
    unittest.main()
