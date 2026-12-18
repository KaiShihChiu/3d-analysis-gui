"""Segmented: rows measured one by one against the parent's width; no button ever ends outside."""
import unittest
from tkinter import ttk

from tests.kit import _a_helper as h
from tkkit import theme
from tkkit.widgets.segmented import ASK_MAX, Segmented
from tkkit.widgets.tooltip import ELLIPSIS

OPTIONS = [("summary", "Summary"), ("table", "Table"), ("chart", "Chart"),
           ("residuals", "Residuals"), ("notes", "Notes")]
LONG_LABEL = "A very long page name that no row of a narrow card can hold whole"


class SegmentedTest(h.KitCase):
    SIZE = (1000, 500)

    def host(self, width):
        """A parent of a fixed pixel width with the control in its first row and a label below."""
        frame = ttk.Frame(self.root, width=width, height=theme.P(300))
        frame.grid_propagate(False)
        frame.columnconfigure(0, weight=1)
        frame.place(x=theme.P(10), y=theme.P(10))
        return frame

    def put(self, frame, options=OPTIONS, **kw):
        seg = Segmented(frame, options, **kw)
        seg.grid(row=0, column=0, sticky="ew")
        below = ttk.Label(frame, text="what stands below")
        below.grid(row=1, column=0, sticky="w")
        self.settle()
        return seg, below

    def natural(self, options=OPTIONS):
        """The widths the buttons ask for with their whole labels, and the gap between two."""
        probe = Segmented(self.root, options)
        widths = probe.test_state()["natural"]
        probe.destroy()
        return widths, theme.P(theme.SIZE["border"])

    def assert_all_inside(self, seg, frame):
        self.assert_inside(seg, frame, "the control")
        for value in seg.test_state()["options"]:
            b = seg.button(value)
            self.assertTrue(b.winfo_ismapped(), "button %r is not mapped" % (value,))
            self.assert_inside(b, seg, "button %r" % (value,))
            self.assertGreaterEqual(b.winfo_x(), 0)
        self.assertEqual(seg.test_state()["overflow"], 0)

    # ------------------------------------------------------------------ variant "row"

    def test_row_with_room_shows_every_label_whole(self):
        frame = self.host(theme.P(800))
        seg, _ = self.put(frame)
        st = seg.test_state()
        self.assertEqual(st["rows"], [[label for _, label in OPTIONS]])
        self.assertEqual(st["cut"], [])
        self.assert_all_inside(seg, frame)
        xs = [seg.button(v).winfo_x() for v, _ in OPTIONS]
        self.assertEqual(xs, sorted(xs))

    def test_row_far_too_narrow_keeps_every_button_inside(self):
        widths, gap = self.natural()
        frame = self.host(sum(widths) // 3)
        seg, _ = self.put(frame)
        st = seg.test_state()
        self.assertEqual(st["n_rows"], 1)
        self.assert_all_inside(seg, frame)
        self.assertTrue(st["cut"], "labels that do not fit are cut")
        drawn = dict(zip(st["options"], st["rows"][0]))
        for value in st["cut"]:
            self.assertTrue(drawn[value].endswith(ELLIPSIS), drawn[value])
        last = seg.button(OPTIONS[-1][0])
        self.assertLessEqual(last.winfo_x() + last.winfo_width(), seg.winfo_width())
        # widened again, the labels are whole again
        frame.configure(width=sum(widths) + gap * len(widths) + theme.P(40))
        self.settle()
        self.assertEqual(seg.test_state()["cut"], [])
        self.assert_all_inside(seg, frame)

    def test_many_options_never_ask_for_more_than_the_cap(self):
        many = [("p%d" % i, "Page number %d" % i) for i in range(12)]
        frame = ttk.Frame(self.root)            # a parent that takes the size of its content
        frame.place(x=0, y=0)
        seg = Segmented(frame, many)
        seg.grid(row=0, column=0, sticky="ew")
        self.settle()
        self.assertLessEqual(seg.winfo_reqwidth(), theme.P(ASK_MAX))
        self.assertLessEqual(frame.winfo_width(), theme.P(ASK_MAX))
        self.assert_all_inside(seg, frame)

    # ------------------------------------------------------------------ variant "wrap"

    def test_wrap_a_long_label_in_row_two_leaves_row_one_alone(self):
        widths, gap = self.natural()
        width = sum(widths[:3]) + 2 * gap + theme.P(6)          # room for three, not four
        frame = self.host(width)
        seg, _ = self.put(frame, variant="wrap")
        st = seg.test_state()
        self.assertEqual(st["rows"][0], ["Summary", "Table", "Chart"])
        self.assertGreaterEqual(st["n_rows"], 2)
        self.assert_all_inside(seg, frame)
        row1 = [(seg.button(v).winfo_x(), seg.button(v).winfo_y(), seg.button(v).winfo_width())
                for v in ("summary", "table", "chart")]
        longer = list(OPTIONS)
        longer[3] = ("residuals", LONG_LABEL)
        seg.set_options(longer)
        self.settle()
        st = seg.test_state()
        self.assertEqual(st["rows"][0], ["Summary", "Table", "Chart"])
        self.assertEqual([(seg.button(v).winfo_x(), seg.button(v).winfo_y(), seg.button(v).winfo_width())
                          for v in ("summary", "table", "chart")], row1,
                         "a long label in row 2 moved or widened row 1")
        self.assertIn("residuals", st["cut"])
        self.assertEqual(seg.winfo_width(), width, "the control took more than its parent gives")
        self.assert_all_inside(seg, frame)
        long_button = seg.button("residuals")
        self.assertLessEqual(long_button.winfo_width(), seg.winfo_width())

    def test_wrap_with_reserved_rows_has_one_height_at_any_width(self):
        widths, gap = self.natural()
        frame = self.host(sum(widths) + gap * len(widths) + theme.P(40))
        seg, below = self.put(frame, variant="wrap", rows=2)
        self.assertEqual(seg.test_state()["n_rows"], 1)
        height, below_y = seg.winfo_height(), below.winfo_y()
        frame.configure(width=sum(widths[:3]) + 2 * gap + theme.P(6))
        self.settle()
        self.assertEqual(seg.test_state()["n_rows"], 2)
        self.assertEqual((seg.winfo_height(), below.winfo_y()), (height, below_y),
                         "wrapping moved what stands below")
        self.assert_all_inside(seg, frame)
        # narrower than two rows of whole labels: still two rows, labels cut, nothing outside
        frame.configure(width=widths[0] + theme.P(10))
        self.settle()
        st = seg.test_state()
        self.assertEqual(st["n_rows"], 2)
        self.assertTrue(st["cut"])
        self.assertEqual((seg.winfo_height(), below.winfo_y()), (height, below_y))
        self.assert_all_inside(seg, frame)

    def test_wrap_without_reserved_rows_follows_the_width_only(self):
        widths, gap = self.natural()
        wide = sum(widths) + gap * len(widths) + theme.P(40)
        frame = self.host(wide)
        seg, below = self.put(frame, variant="wrap")
        one_row = (seg.winfo_height(), below.winfo_y())
        frame.configure(width=sum(widths[:2]) + gap + theme.P(6))
        self.settle()
        self.assertGreaterEqual(seg.test_state()["n_rows"], 3)
        self.assertGreater(seg.winfo_height(), one_row[0])
        self.assert_all_inside(seg, frame)
        seg.press("notes")                      # a pick changes no height
        tall = (seg.winfo_height(), below.winfo_y())
        self.settle()
        self.assertEqual((seg.winfo_height(), below.winfo_y()), tall)
        frame.configure(width=wide)
        self.settle()
        self.assertEqual((seg.winfo_height(), below.winfo_y()), one_row)

    # ------------------------------------------------------------------ selection

    def test_pick_semantics(self):
        picked = []
        frame = self.host(theme.P(800))
        seg, _ = self.put(frame, on_change=picked.append)
        self.assertEqual(seg.value, "summary")
        seg.set("chart")
        self.assertEqual((seg.value, picked), ("chart", []))          # set() is silent
        self.assertTrue(seg.press("table"))
        self.assertEqual((seg.value, picked), ("table", ["table"]))
        self.assertFalse(seg.press("table"))                           # already selected
        seg.button("notes").invoke()                                   # a real click
        self.assertEqual(picked, ["table", "notes"])
        seg.set_enabled("chart", False)
        self.assertFalse(seg.press("chart"))
        self.assertEqual(seg.test_state()["disabled"], ["chart"])
        self.assertEqual(seg.value, "notes")
        seg.set_enabled("chart", True)
        self.assertTrue(seg.press("chart"))
        self.assertEqual(str(seg.button("chart").cget("style")), "SegOn.TButton")
        self.assertEqual(str(seg.button("notes").cget("style")), "Seg.TButton")
        seg.set(None)
        self.assertIsNone(seg.value)
        with self.assertRaises(ValueError):
            seg.set("nowhere")
        with self.assertRaises(ValueError):
            Segmented(frame, OPTIONS, variant="grid")

    def test_a_pick_moves_no_button_and_options_may_be_strings(self):
        frame = self.host(theme.P(500))
        seg, below = self.put(frame, options=["One", "Two", "Three"], value="Two")
        self.assertEqual(seg.value, "Two")
        probes = dict((v, seg.button(v)) for v in ("One", "Two", "Three"))
        probes.update(seg=seg, below=below)
        before, req = h.snapshot(probes), seg.test_state()["req_size"]
        seg.press("Three")
        self.settle()
        self.assert_no_move(before, h.snapshot(probes), "a pick moved a button")
        self.assertEqual(seg.test_state()["req_size"], req)
        seg.set_options(["One", "Two"])
        self.settle()
        self.assertEqual(seg.test_state()["options"], ["One", "Two"])
        self.assertEqual(seg.value, "One")       # "Three" is gone: the first is selected


class SegmentedTest125(SegmentedTest):
    """The same guarantees at 125 % (120 dpi)."""
    SCALE = 1.25


if __name__ == "__main__":
    unittest.main()
