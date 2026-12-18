"""words: counts, labelled values, numeric order, joined lists, whole-set notes said once
(problems P-TXT-4 and P-TXT-5)."""
import os
import sys
import unittest

from tkkit.widgets import words
from tkkit.widgets.words import OnceNotes, blank, count, join_more, labelled, numeric_order


class CountTests(unittest.TestCase):
    def test_singular_plural_and_separators(self):
        self.assertEqual(count(1, "row"), "1 row")
        self.assertEqual(count(0, "row"), "0 rows")
        self.assertEqual(count(2, "row"), "2 rows")
        self.assertEqual(count(1250, "row"), "1,250 rows")
        self.assertEqual(count(1000000, "row"), "1,000,000 rows")

    def test_a_plural_that_takes_no_s(self):
        self.assertEqual(count(1, "entry", "entries"), "1 entry")
        self.assertEqual(count(3, "entry", "entries"), "3 entries")


class BlankAndLabelTests(unittest.TestCase):
    def test_a_missing_value_is_never_shown_as_nothing(self):
        for value in (None, "", "   ", float("nan")):
            self.assertEqual(blank(value), "(blank)")
        self.assertEqual(blank(None, "-"), "-")

    def test_values_read_as_text(self):
        self.assertEqual(blank(500), "500")
        self.assertEqual(blank(500.0), "500", "a whole float reads without .0")
        self.assertEqual(blank(2.5), "2.5")
        self.assertEqual(blank("LE500"), "LE500")
        self.assertEqual(blank(0), "0", "zero is a value, not a blank")
        self.assertEqual(blank(False), "False")

    def test_a_value_never_stands_alone_outside_its_box(self):
        self.assertEqual(labelled("Category", 500), "Category 500")
        self.assertEqual(labelled("Category", "LE500"), "Category LE500")
        self.assertEqual(labelled("Category", None), "Category (blank)")
        self.assertEqual(labelled("Category", ""), "Category (blank)")


class NumericOrderTests(unittest.TestCase):
    def test_labels_that_are_numbers_sort_by_value(self):
        self.assertEqual(numeric_order(["10", "2", "1", "100", "20"]), ["1", "2", "10", "20", "100"])
        self.assertEqual(sorted(["10", "2", "1"]), ["1", "10", "2"], "what a text sort would have given")

    def test_numbers_then_texts_then_blanks(self):
        got = numeric_order(["b", None, "10", "A", 2, "", "c", 1.5])
        self.assertEqual(got, [1.5, 2, "10", "A", "b", "c", None, ""])

    def test_one_and_its_other_spellings_stand_together_in_the_order_given(self):
        got = numeric_order(["2", "01", 1, "1.0", "0"])
        self.assertEqual(got, ["0", "01", 1, "1.0", "2"])

    def test_it_returns_a_new_list_of_the_same_objects(self):
        values = ["3", "1", "2"]
        got = numeric_order(values)
        self.assertEqual(values, ["3", "1", "2"])
        self.assertTrue(all(any(g is v for v in values) for g in got))

    def test_nan_and_booleans_are_not_numbers(self):
        got = numeric_order([float("nan"), 1, "x"])
        self.assertEqual(got[:2], [1, "x"])
        self.assertNotEqual(got[2], got[2], "NaN is a blank: last")
        got = numeric_order([True, "2", 1])
        self.assertEqual(got[:2], [1, "2"])
        self.assertIs(got[2], True)


class JoinMoreTests(unittest.TestCase):
    def test_short_lists_are_whole(self):
        self.assertEqual(join_more([]), "")
        self.assertEqual(join_more(["a"]), "a")
        self.assertEqual(join_more(["a", "b", "c"]), "a, b, c")

    def test_longer_lists_say_how_many_more(self):
        self.assertEqual(join_more(["a", "b", "c", "d", "e"]), "a, b, c +2 more")
        self.assertEqual(join_more(range(10), limit=2), "0, 1 +8 more")
        self.assertEqual(join_more(["a", "b", "c"], limit=1, sep="; "), "a +2 more")

    def test_a_blank_item_is_named(self):
        self.assertEqual(join_more(["a", None]), "a, (blank)")


class StatusTests(unittest.TestCase):
    def test_a_neutral_sentence_is_info(self):
        self.assertEqual(words.status("4 images in wafer_07"), ("4 images in wafer_07", "info"))
        self.assertEqual(words.status("4 images", "", None, "  "), ("4 images", "info"))

    def test_problems_are_in_the_text_and_make_it_a_warning(self):
        self.assertEqual(words.status("4 images in wafer_07", "2 files not read", "1 empty"),
                         ("4 images in wafer_07; 2 files not read; 1 empty", "warn"))


class OnceNotesTests(unittest.TestCase):
    def test_a_note_of_a_whole_set_is_said_once(self):
        notes = OnceNotes()
        said = [notes.say("set 1", ["Column NOTE holds text"]) for _row in range(600)]
        self.assertEqual(said.count(True), 1, "once for the set, not once per row")
        self.assertTrue(said[0])
        self.assertTrue(notes.seen("set 1"))
        self.assertFalse(notes.seen("set 2"))

    def test_other_keys_and_changed_notes_are_said(self):
        notes = OnceNotes()
        self.assertTrue(notes.say("a", ["one"]))
        self.assertTrue(notes.say("b", ["one"]), "another set says its own")
        self.assertTrue(notes.say("a", ["one", "two"]), "the notes changed")
        self.assertFalse(notes.say("a", ["one", "two"]))
        self.assertFalse(notes.say("a", ["one"]), "the earlier notes were said already")

    def test_one_text_and_no_notes(self):
        notes = OnceNotes()
        self.assertTrue(notes.say("a", "a single text"))
        self.assertFalse(notes.say("a", ["a single text"]), "one text is one note")
        self.assertFalse(notes.say("b", []), "no notes: nothing to say")
        self.assertFalse(notes.say("b", None))
        self.assertFalse(notes.seen("b"))

    def test_reset(self):
        notes = OnceNotes()
        notes.say("a", ["one"])
        notes.say("b", ["one"])
        notes.reset("a")
        self.assertTrue(notes.say("a", ["one"]))
        self.assertFalse(notes.say("b", ["one"]))
        notes.reset()
        self.assertTrue(notes.say("b", ["one"]))


class ImportTests(unittest.TestCase):
    def test_the_module_needs_no_tkinter(self):
        import subprocess
        code = ("import sys; from tkkit.widgets import words; "
                "print('tkinter' in sys.modules, words.count(2, 'row'))")
        more = {"creationflags": 0x08000000} if sys.platform == "win32" else {}    # no console window
        out = subprocess.run([sys.executable, "-B", "-c", code], stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, universal_newlines=True, timeout=60,
                             cwd=os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                             **more)
        self.assertEqual(out.stdout.strip(), "False 2 rows", out.stderr)

    def test_public_names(self):
        for name in words.__all__:
            self.assertTrue(hasattr(words, name), name)


if __name__ == "__main__":
    unittest.main()
