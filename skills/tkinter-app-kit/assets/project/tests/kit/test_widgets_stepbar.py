"""StepBar and StepPane: a bar of fixed size whatever the states, a keyboard that skips what is
disabled, a pane that raises one step in a room that never changes."""
import itertools
import json
import unittest
from tkinter import ttk

from tests.kit import _a_helper as h
from tkkit import theme
from tkkit.testing.layout import LayoutProbe
from tkkit.widgets.stepbar import STATES, StepBar, StepPane

STEPS = [("find", "Find the peaks"), ("check", "Check them"), ("place", "Place the rows"),
         ("write", "Write the result")]
LONG = "A step with a name far longer than the room a label has in the bar"


class StepBarTest(h.KitCase):
    SIZE = (900, 300)

    def make(self, steps=STEPS, **kw):
        self.pressed = []
        bar = StepBar(self.root, steps, on_step=self.pressed.append, **kw)
        bar.place(x=theme.P(10), y=theme.P(10))
        self.settle()
        return bar

    def test_the_first_step_is_current_and_the_rest_are_available(self):
        bar = self.make()
        self.assertEqual(bar.current, "find")
        self.assertEqual(list(bar.states().values()), ["current", "available", "available", "available"])
        self.assertEqual(bar.step_keys, [k for k, _ in STEPS])

    def test_every_state_is_told_by_more_than_a_colour(self):
        bar = self.make()
        bar.set_step_state("find", "done")
        bar.set_step_state("check", "current")
        bar.set_step_state("write", "disabled", "Place the rows first")
        texts = [bar.canvas.itemcget(i, "text") for i in bar.canvas.find_all() if bar.canvas.type(i) == "text"]
        self.assertIn("✓", texts, "a done step shows a check mark")
        self.assertIn("2", texts)
        self.assertEqual(sorted(STATES), ["available", "current", "disabled", "done"])
        fonts = {bar.canvas.itemcget(i, "font") for i in bar.canvas.find_all() if bar.canvas.type(i) == "text"}
        self.assertGreater(len(fonts), 1, "the current step is bold")

    def test_the_size_is_the_same_in_every_state(self):
        bar = self.make()
        first = bar.test_state()["req_size"]
        place = h.snapshot({"bar": bar})
        for states in ({"find": "done", "check": "current"}, {"check": "done", "place": "current"},
                       {"place": "disabled", "write": "disabled"}, {"find": "available"}):
            for key, state in states.items():
                bar.set_step_state(key, state, "Do the step before first" if state == "disabled" else "")
            self.settle()
            self.assertEqual(bar.test_state()["req_size"], first, states)
            self.assert_no_move(place, h.snapshot({"bar": bar}), str(states))
        bar.set_step_state("write", "disabled", LONG * 3)
        self.settle()
        self.assertEqual(bar.test_state()["req_size"], first, "a long reason resizes nothing")

    def test_the_size_follows_the_steps_not_their_labels(self):
        a = self.make(steps=[("a", "A"), ("b", "B"), ("c", "C")], label_chars=14)
        other = StepBar(self.root, [("a", LONG), ("b", LONG), ("c", LONG)], label_chars=14)
        self.settle()
        self.assertEqual(a.test_state()["req_size"][1], other.test_state()["req_size"][1])
        self.assertLessEqual(other.test_state()["req_size"][0],
                             a.test_state()["req_size"][0] + 3 * theme.P(theme.SIZE["step_label_chars"] * 9))
        other.destroy()

    def test_a_disabled_step_says_why_and_cannot_be_pressed(self):
        bar = self.make()
        bar.set_step_state("place", "disabled", "Check the peaks first")
        self.assertEqual(bar.reason("place"), "Check the peaks first")
        self.assertEqual(bar.reason("find"), "")
        x0, x1 = bar.step_box("place")
        self.assertIn("Check the peaks first", bar.tip_at((x0 + x1) // 2))
        self.assertFalse(bar.press("place"))
        bar.canvas.event_generate("<Button-1>", x=(x0 + x1) // 2, y=bar.winfo_height() // 2)
        self.settle()
        self.assertEqual(self.pressed, [])
        self.assertEqual(bar.test_state()["reasons"], {"place": "Check the peaks first"})
        bar.set_step_state("place", "available")
        self.assertEqual(bar.reason("place"), "", "the reason goes with the state")

    def test_a_disabled_step_needs_its_reason(self):
        bar = self.make()
        with self.assertRaises(ValueError):
            bar.set_step_state("place", "disabled")
        with self.assertRaises(ValueError):
            bar.set_step_state("place", "disabled", "   ")
        with self.assertRaises(ValueError):
            bar.set_step_state("place", "sleeping")
        with self.assertRaises(KeyError):
            bar.step_state("nowhere")
        bar.set_step_state("place", "disabled", "Check first")
        with self.assertRaises(ValueError):
            bar.set_current("place")
        with self.assertRaises(ValueError):
            StepBar(self.root, STEPS, variant="vertical")
        with self.assertRaises(ValueError):
            StepBar(self.root, [("a", "A"), ("a", "B")])

    def test_a_click_calls_the_command_for_an_available_or_a_done_step_only(self):
        bar = self.make()
        bar.set_step_state("find", "done")
        bar.set_step_state("check", "current")
        y = bar.winfo_height() // 2
        for key, expect in (("find", ["find"]), ("check", ["find"]), ("place", ["find", "place"])):
            x0, x1 = bar.step_box(key)
            bar.canvas.event_generate("<Button-1>", x=(x0 + x1) // 2, y=y)
            self.settle()
            self.assertEqual(self.pressed, expect, key)
        self.assertEqual(bar.current, "check", "the bar never moves on its own: the owner says so")
        self.assertEqual(bar.test_state()["presses"], 2)

    def key(self, bar, name):
        """A key to the bar: through Tk when this window has the keyboard (a key event goes to the
        window that has the focus, and a background window may have none), else through the
        handler the key is bound to; either way the binding itself is asserted."""
        sequence = "<%s>" % name
        self.assertTrue(bar.canvas.bind(sequence), "%s is not bound" % sequence)
        if bar.canvas.focus_get() is bar.canvas:
            bar.canvas.event_generate(sequence)
        else:
            move = {"Left": -1, "Right": 1, "Home": "first", "End": "last"}
            if name in move:
                bar.move_focus(move[name])
            else:
                bar.press_focused()
        self.settle()

    def test_the_keyboard_moves_over_the_steps_that_are_not_disabled(self):
        bar = self.make()
        bar.set_step_state("place", "disabled", "Check first")
        bar.canvas.focus_set()
        self.settle()
        self.assertEqual(bar.focused, "find")
        for name, expect in (("Right", "check"), ("Right", "write"), ("Right", "write"),
                             ("Left", "check"), ("Home", "find"), ("End", "write")):
            self.key(bar, name)
            self.assertEqual(bar.focused, expect, name)
        self.key(bar, "Home")
        self.key(bar, "Right")
        self.key(bar, "Return")
        self.assertEqual(self.pressed, ["check"])
        self.key(bar, "space")
        self.assertEqual(self.pressed, ["check", "check"])
        self.key(bar, "KP_Enter")
        self.assertEqual(len(self.pressed), 3)

    def test_labels_that_do_not_fit_are_cut_and_whole_in_the_tooltip(self):
        bar = self.make(steps=[("a", LONG), ("b", "Short"), ("c", LONG)], label_chars=12)
        st = bar.test_state()
        self.assertEqual(st["cut"], ["a", "c"])
        x0, x1 = bar.step_box("a")
        self.assertIn(LONG, bar.tip_at(x0 + 2))
        self.assertIsNone(bar.tip_at(bar.step_box("b")[0] + 2), "a label that is whole needs no tip")
        self.assertEqual(st["labels"][0], LONG)

    def test_compact_has_circles_only_and_the_label_is_in_the_tooltip(self):
        bar = self.make(variant="compact")
        wide = self.make(variant="labelled")
        self.assertLess(bar.test_state()["req_size"][0], wide.test_state()["req_size"][0])
        self.assertEqual(bar.test_state()["cut"], [])
        self.assertIn("Check them", bar.tip_at(sum(bar.step_box("check")) // 2))
        wide.destroy()

    def test_given_less_width_than_it_asks_for_the_labels_are_cut_and_the_circles_stay(self):
        bar = self.make()
        asked = bar.test_state()["req_size"]
        bar.place_configure(width=asked[0] // 2)
        self.settle()
        st = bar.test_state()
        self.assertTrue(st["cut"] or all(not s for s in st["shown"]), st)
        for key in st["keys"]:
            x0, x1 = bar.step_box(key)
            self.assertLessEqual(x1, st["size"][0] + 1, key)

    def test_test_state_is_json_able_and_cheap(self):
        bar = self.make()
        json.dumps(bar.test_state())
        import time
        t0 = time.perf_counter()
        for _ in range(20):
            bar.test_state()
        self.assertLess((time.perf_counter() - t0) / 20.0, 0.002)

    def test_at_125_percent_the_bar_is_larger_and_still_fits_itself(self):
        small = self.make()
        asked = small.test_state()["req_size"]
        small.destroy()
        self.root.destroy()
        self.root = h.make_root(self.SIZE, 1.25)
        self.callback_errors.uninstall()
        from tkkit.runtime import errors
        self.callback_errors = errors.record(self.root)
        big = self.make()
        self.assertGreater(big.test_state()["req_size"][0], asked[0])
        self.assertEqual(big.test_state()["cut"], [])


class StepBarConnectorTest(h.KitCase):
    """Every step has a cell of the same width, so every connector has the same length whatever the
    states, and no label (the bold current one is the widest) reaches a connector."""
    SIZE = (900, 300)
    LABELS = [("a", "Choose images"), ("b", "Place sites"), ("c", "Measure"), ("d", "Check")]
    OTHERS = ("done", "available", "disabled")

    def drawn(self, bar):
        c = bar.canvas
        links = sorted((min(c.coords(i)[0::2]), max(c.coords(i)[0::2])) for i in c.find_all() if c.type(i) == "line")
        texts = [c.bbox(i) for i in c.find_all() if c.type(i) == "text" and c.itemcget(i, "text")]
        return links, texts

    def check(self, bar, what):
        links, texts = self.drawn(bar)
        self.assertEqual(len(links), len(self.LABELS) - 1, what)
        lengths = [x1 - x0 for x0, x1 in links]
        self.assertLessEqual(max(lengths) - min(lengths), 1, "%s: connector lengths %s" % (what, lengths))
        pitch = [links[i + 1][0] - links[i][0] for i in range(len(links) - 1)]
        self.assertLessEqual(max(pitch) - min(pitch), 1, "%s: the cells are not equal: %s" % (what, pitch))
        cells = [bar.step_box(k) for k, _ in self.LABELS]
        widths = [x1 - x0 for x0, x1 in cells]
        self.assertLessEqual(max(widths) - min(widths), 1, "%s: cell widths %s" % (what, widths))
        for x0, x1 in links:
            for box in texts:
                self.assertFalse(box[0] < x1 and box[2] > x0, "%s: a label (%s) reaches the connector %s" % (
                    what, box, (x0, x1)))

    def test_connectors_are_equal_and_untouched_in_every_combination_of_states(self):
        bar = StepBar(self.root, self.LABELS)
        bar.place(x=theme.P(10), y=theme.P(10))
        self.settle()
        n = 0
        for current in range(len(self.LABELS)):
            others = [k for i, (k, _) in enumerate(self.LABELS) if i != current]
            for combo in itertools.product(self.OTHERS, repeat=len(others)):
                for key, state in zip(others, combo):
                    bar.set_step_state(key, state, "Do the step before first" if state == "disabled" else "")
                bar.set_step_state(self.LABELS[current][0], "current")
                self.check(bar, "current %s, others %s" % (self.LABELS[current][0], combo))
                n += 1
        self.assertEqual(n, 4 * 3 ** 3)

    def test_equal_when_the_labels_are_cut_and_for_circles_only(self):
        for kw in ({"label_chars": 6}, {"variant": "compact"}):
            bar = StepBar(self.root, self.LABELS, **kw)
            bar.place(x=theme.P(10), y=theme.P(60))
            self.settle()
            for key, _ in self.LABELS:
                bar.set_step_state(key, "current")
                self.check(bar, "%s, current %s" % (kw, key))
            bar.destroy()

    def test_equal_when_the_bar_is_given_less_width(self):
        bar = StepBar(self.root, self.LABELS)
        bar.place(x=theme.P(10), y=theme.P(10))
        self.settle()
        bar.place_configure(width=bar.test_state()["req_size"][0] * 2 // 3)
        self.settle()
        for key, _ in self.LABELS:
            bar.set_step_state(key, "current")
            self.check(bar, "narrow, current %s" % key)


class StepBarConnectorAt125Test(StepBarConnectorTest):
    SCALE = 1.25


class StepBarConnectorAt150Test(StepBarConnectorTest):
    SCALE = 1.5


class StepPaneTest(h.KitCase):
    SIZE = (900, 600)

    def setUp(self):
        super(StepPaneTest, self).setUp()
        self.backs = []
        self.frame = ttk.Frame(self.root)
        self.frame.place(x=theme.P(10), y=theme.P(10))
        self.before = ttk.Label(self.frame, text="above the pane")
        self.before.grid(row=0, column=0, sticky="w")
        self.pane = StepPane(self.frame, STEPS, room=(260, 90), on_back=self.backs.append)
        self.pane.grid(row=1, column=0, sticky="nw")
        self.after = ttk.Label(self.frame, text="below the pane")
        self.after.grid(row=2, column=0, sticky="w")
        self.buttons = {}
        for key, label in STEPS:
            page = self.pane.page(key)
            self.buttons[key] = [ttk.Button(page, text="%s %d" % (label, i)) for i in range(1 + len(key))]
            for i, b in enumerate(self.buttons[key]):
                b.grid(row=i // 2, column=i % 2)
        self.settle()

    def test_one_page_is_up_at_a_time_and_the_heading_names_it(self):
        self.assertEqual(self.pane.current, "find")
        self.assertEqual(self.pane.test_state()["heading"], "1. Find the peaks")
        self.pane.show("place")
        self.assertEqual(self.pane.current, "place")
        self.assertEqual(self.pane.test_state()["heading"], "3. Place the rows")
        with self.assertRaises(KeyError):
            self.pane.show("nowhere")

    def test_switching_steps_moves_nothing_outside_the_pane(self):
        probe = LayoutProbe(self.root)
        outside = {"before": self.before, "after": self.after, "frame": self.frame}
        inside = dict(self.pane.probe_widgets())
        probe.record("find", dict(outside, **inside))
        for key, _label in STEPS[1:] + STEPS[:1]:
            self.pane.show(key)
            self.settle()
            probe.record(key, dict(outside, **inside))
        probe.assert_stable(self)
        self.assertEqual(self.pane.test_state()["req_size"], self.pane.test_state()["req_size"])

    def test_summaries_and_their_lengths_move_nothing(self):
        probe = LayoutProbe(self.root)
        widgets = dict(self.pane.probe_widgets(), before=self.before, after=self.after)
        probe.record("none", widgets)
        self.pane.set_summary("find", "14 peaks found")
        self.pane.set_summary("check", LONG * 4, "warn")
        self.settle()
        probe.record("some", widgets)
        self.pane.set_summary("place", "x")
        self.pane.clear_summary("find")
        self.settle()
        probe.record("others", widgets)
        probe.assert_stable(self)
        st = self.pane.test_state()
        self.assertEqual(sorted(st["summaries"]), ["check", "place"])
        self.assertIn("2. Check them", st["lines"][1])

    def test_a_click_on_a_finished_steps_line_goes_back_and_an_empty_line_does_not(self):
        self.pane.set_summary("find", "14 peaks found")
        y = self.pane.slots[0].winfo_height() // 2
        self.pane.slots[0].label.event_generate("<Button-1>", x=3, y=y)
        self.pane.slots[1].label.event_generate("<Button-1>", x=3, y=y)
        self.settle()
        self.assertEqual(self.backs, ["find"])
        self.assertTrue(self.pane.go_back("find"))
        self.assertFalse(self.pane.go_back("check"))
        self.assertEqual(self.pane.test_state()["clicks"], 2)

    def test_the_room_is_the_same_whatever_a_page_holds(self):
        room = self.pane.stack.winfo_width(), self.pane.stack.winfo_height()
        self.assertEqual(room, (theme.P(260), theme.P(90)))
        for key, _ in STEPS:
            self.pane.show(key)
            for i in range(30):
                ttk.Button(self.pane.page(key), text="more %d" % i).grid(row=10 + i, column=0)
        self.settle()
        self.assertEqual((self.pane.stack.winfo_width(), self.pane.stack.winfo_height()), room)

    def test_the_pane_and_the_bar_agree_when_an_owner_joins_them(self):
        bar = StepBar(self.root, STEPS, on_step=lambda key: (bar.set_current(key), self.pane.show(key)))
        bar.place(x=theme.P(400), y=theme.P(10))
        self.settle()
        x0, x1 = bar.step_box("check")
        bar.canvas.event_generate("<Button-1>", x=(x0 + x1) // 2, y=bar.winfo_height() // 2)
        self.settle()
        self.assertEqual((bar.current, self.pane.current), ("check", "check"))

    def test_test_state_is_json_able(self):
        self.pane.set_summary("find", "14 peaks found")
        json.dumps(self.pane.test_state())

    def test_a_pane_needs_a_step_and_distinct_keys(self):
        with self.assertRaises(ValueError):
            StepPane(self.frame, [])
        with self.assertRaises(ValueError):
            StepPane(self.frame, [("a", "A"), ("a", "B")])


if __name__ == "__main__":
    unittest.main()
