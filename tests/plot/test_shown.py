"""W3-plot-drew (E-317): a chart says what its last render showed (`Chart.shown`), so a test asks the
chart instead of reading its canvas for "Too small". Every outcome on the scatter (parity), the die
map, the wafer map and a bar chart, at a size that draws and one that does not, in a cloaked window;
the answer is checked against the canvas items on all nine widget classes."""
import os
import tempfile
import time
import tkinter as tk
import unittest

from semlab.plot import (SHOWN_DATA, SHOWN_EMPTY, SHOWN_ERROR, SHOWN_MESSAGE, SHOWN_NONE, SHOWN_TOO_SMALL,
                         TITLE_CUT, TITLE_LEFT_OUT, TITLE_NONE, TITLE_WHOLE, ScatterChart, Shown,
                         set_auto_scale, set_plot_scale)

from ._background import background
from .test_fit import KINDS, make_chart, text_items
from .test_title_rule import MORE_KINDS, make_more

FOUR = ("parity", "diemap", "wafer", "bars")      # the four the plan names (scatter, die, wafer, bar)
DRAWS = (640, 480)
TOO_SMALL = (150, 110)


def texts(c):
    return [c.itemcget(i, "text") for i in text_items(c)]


def agree(test, c, where):
    """`c.shown` says what the canvas holds: the plot or "Too small", the centre text, the title."""
    s = c.shown
    t = texts(c)
    test.assertFalse(s.pending, where)
    test.assertEqual(s.size, c._size(), where)
    test.assertAlmostEqual(s.k, c.drawn_scale(), 9, where)
    if s.what == SHOWN_DATA:
        test.assertIsNotNone(c._tr, where)
        test.assertNotIn("Too small", t, where)
        test.assertEqual(s.text, "", where)
    elif s.what == SHOWN_TOO_SMALL:
        test.assertIsNone(c._tr, where)
        test.assertIn("Too small", t, where)
        test.assertEqual(s.text, "Too small", where)
    else:
        test.assertIsNone(c._tr, where)
        test.assertNotIn("Too small", t, where)
        if s.text:
            test.assertIn(s.text, t, where)
    full = c._title_full()
    # the title's own item (its kind tag, W5-plot-outside): an axis title cut to "Predicted..." is
    # not the chart title "Predicted_against_..." cut
    t = [c.itemcget(i, "text") for i in text_items(c) if "kind:title" in c.gettags(i)]
    cuts = [x for x in t if x.endswith("...") and full.startswith(x[:-3])]
    if s.title == TITLE_NONE:
        test.assertEqual(c._title_text, "", where)
    elif s.title == TITLE_WHOLE:
        test.assertIn(full, t, where)
    elif s.title == TITLE_CUT:
        test.assertNotIn(full, t, where)
        test.assertTrue(cuts, (where, t))
    else:
        test.assertEqual(s.title, TITLE_LEFT_OUT, where)
        test.assertNotIn(full, t, where)
        test.assertFalse(cuts, (where, t))
    return s


class ShownTest(unittest.TestCase):
    """One cloaked root (D-18); each chart is placed at an exact size in it and resized there, so
    every size change goes through `<Configure>` and the resize debounce as on screen."""

    @classmethod
    def setUpClass(cls):
        cls.root = tk.Tk()
        try:
            cls.mode = background(cls.root, "760x560")
        except unittest.SkipTest:
            cls.root.destroy()
            raise

    @classmethod
    def tearDownClass(cls):
        cls.root.update_idletasks()
        cls.root.destroy()

    def setUp(self):
        set_plot_scale(1.0)
        set_auto_scale(True)

    def tearDown(self):
        set_plot_scale(1.0)
        set_auto_scale(True)

    def settle(self, c, timeout=3.0):
        """Run Tk until no render of `c` is pending (the debounce is 30 ms)."""
        end = time.perf_counter() + timeout
        while True:
            self.root.update()
            if not c.shown.pending or time.perf_counter() > end:
                break
            time.sleep(0.005)
        self.assertFalse(c.shown.pending, "a render still pending after %.1f s" % timeout)

    def chart(self, kind, size):
        c = (make_chart if kind in KINDS else make_more)(kind, self.root, *size)
        self.addCleanup(c.destroy)
        c.place(x=0, y=0, width=size[0], height=size[1])
        self.settle(c)
        self.assertEqual(c._size(), size)
        return c

    def resize(self, c, size):
        c.place_configure(width=size[0], height=size[1])
        self.settle(c)
        self.assertEqual(c._size(), size)

    # ------------------------------------------------------------------------------ the outcomes

    def test_the_four_draw_and_say_too_small_across_a_resize(self):
        for kind in FOUR:
            with self.subTest(kind=kind):
                c = self.chart(kind, DRAWS)
                s = agree(self, c, kind)
                self.assertEqual((s.what, s.text, s.title, s.size), (SHOWN_DATA, "", TITLE_WHOLE, DRAWS))
                self.resize(c, TOO_SMALL)
                s = agree(self, c, kind + " small")
                self.assertEqual((s.what, s.text, s.size), (SHOWN_TOO_SMALL, "Too small", TOO_SMALL))
                self.assertIn(s.title, (TITLE_CUT, TITLE_LEFT_OUT))
                self.resize(c, DRAWS)
                self.assertEqual(agree(self, c, kind + " back").what, SHOWN_DATA)

    def test_empty_message_and_error_on_the_four(self):
        for kind in FOUR:
            for size in (DRAWS, TOO_SMALL):
                where = "%s %s" % (kind, size)
                with self.subTest(where=where):
                    c = self.chart(kind, size)
                    c.clear()
                    s = agree(self, c, where)
                    self.assertEqual((s.what, s.text), (SHOWN_EMPTY, "No data"))
                    c.set_empty_message("Pick a feature on the left")
                    self.assertEqual(agree(self, c, where).text, "Pick a feature on the left")
                    c.set_empty_message("")
                    self.assertEqual(agree(self, c, where)[:2], (SHOWN_EMPTY, ""))
                    c.show_message("Training...")
                    self.assertEqual(agree(self, c, where)[:2], (SHOWN_MESSAGE, "Training..."))
                    c.show_message("Could not fit: no valid values", "error")
                    self.assertEqual(agree(self, c, where)[:2], (SHOWN_ERROR, "Could not fit: no valid values"))
                    c.destroy()

    def test_every_class_agrees_with_its_canvas(self):
        """All nine widget classes, at the size that draws, a narrow one and the small one."""
        got = {}
        for kind in KINDS + MORE_KINDS:
            c = self.chart(kind, DRAWS)
            for size in (DRAWS, (240, 200), TOO_SMALL):
                self.resize(c, size)
                got[(kind, size)] = agree(self, c, "%s %s" % (kind, size)).what
            self.assertEqual(got[(kind, DRAWS)], SHOWN_DATA, kind)
            c.destroy()
        print("\n  shown: %s" % sorted({(k[0], v) for k, v in got.items() if k[1] == TOO_SMALL}), end="")

    def test_the_title_states(self):
        c = self.chart("parity", DRAWS)
        c.set_title("")
        self.assertEqual(agree(self, c, "none").title, TITLE_NONE)
        c.set_title("Predicted against TEM")
        self.assertEqual(agree(self, c, "whole").title, TITLE_WHOLE)
        c.set_title("Predicted against TEM for every die of every wafer in the validation folds of LOWO")
        self.assertEqual(agree(self, c, "cut").title, TITLE_CUT)
        self.resize(c, (240, 200))                        # one word wider than the room: left out
        c.set_title("Predicted_against_TEM_for_every_die_of_every_wafer")
        self.assertEqual(agree(self, c, "left out").title, TITLE_LEFT_OUT)
        c.set_title("Predicted against TEM for every die")
        self.assertEqual(agree(self, c, "cut at 240").title, TITLE_CUT)

    # ------------------------------------------------------------------------ when it is set

    def test_before_the_first_render(self):
        c = ScatterChart(self.root, width=300, height=200)
        self.addCleanup(c.destroy)
        s = c.shown
        self.assertIsInstance(s, Shown)
        self.assertEqual((s.what, s.text, s.title, s.size, s.pending), (SHOWN_NONE, "", TITLE_NONE, (0, 0), True))
        c.place(x=0, y=0, width=300, height=200)
        self.settle(c)
        self.assertEqual(agree(self, c, "first")[:2], (SHOWN_EMPTY, "No data"))

    def test_a_batch_defers_it(self):
        c = self.chart("parity", DRAWS)
        with c.batch():
            c.clear()
            c.set_title("Nothing yet")
            s = c.shown
            self.assertTrue(s.pending)
            self.assertEqual(s.what, SHOWN_DATA)          # the last render's: the canvas still shows it
        s = agree(self, c, "after the batch")
        self.assertEqual((s.what, s.title, s.pending), (SHOWN_EMPTY, TITLE_WHOLE, False))

    def test_set_scale(self):
        c = self.chart("diemap", DRAWS)
        k0 = c.shown.k
        c.set_scale(2.0)
        self.assertTrue(c.shown.pending)                  # through the resize debounce
        self.assertEqual(c.shown.k, k0)
        self.settle(c)
        s = agree(self, c, "set_scale 2.0")
        self.assertEqual(s.what, SHOWN_DATA)
        self.assertGreater(s.k, k0)
        self.resize(c, TOO_SMALL)
        c.set_scale(1.0)
        self.settle(c)
        self.assertEqual(agree(self, c, "small at 1.0").what, SHOWN_TOO_SMALL)

    def test_a_tab_switch_that_renders(self):
        """Hidden (`place_forget`, as a notebook hides a tab), the chart's factor changes: it renders
        when shown again, and `pending` says so meanwhile."""
        c = self.chart("bars", DRAWS)
        k0 = c.shown.k
        c.place_forget()
        self.root.update()
        c.set_scale(1.5)
        self.assertTrue(c.shown.pending)
        self.assertEqual(c.shown.k, k0)
        c.place(x=0, y=0, width=DRAWS[0], height=DRAWS[1])
        self.settle(c)
        s = agree(self, c, "shown again")
        self.assertEqual(s.what, SHOWN_DATA)
        self.assertNotEqual(s.k, k0)

    def test_an_export_leaves_it(self):
        c = self.chart("wafer", TOO_SMALL)
        before = c.shown
        with tempfile.TemporaryDirectory() as d:
            c.export_png(os.path.join(d, "w.png"), scale=1)
        self.assertEqual(c.shown, before)

    def test_it_is_read_only(self):
        c = self.chart("parity", DRAWS)
        with self.assertRaises(AttributeError):
            c.shown = None
        with self.assertRaises(AttributeError):
            c.shown.what = SHOWN_TOO_SMALL


if __name__ == "__main__":
    unittest.main()
