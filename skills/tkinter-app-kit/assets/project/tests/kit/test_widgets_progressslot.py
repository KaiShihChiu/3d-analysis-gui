"""ProgressSlot: the bar's room exists from the start; start, set and stop move nothing."""
import unittest
from tkinter import ttk

from tests.kit import _a_helper as h
from tkkit import theme
from tkkit.widgets.progressslot import ProgressSlot, bar_height
from tkkit.widgets.tooltip import ELLIPSIS


class ProgressSlotTest(h.KitCase):
    SIZE = (900, 400)

    def build(self, variant, **kw):
        host = ttk.Frame(self.root)
        host.pack(anchor="nw")
        above = ttk.Label(host, text="above")
        above.grid(row=0, column=0, sticky="w")
        slot = ProgressSlot(host, variant=variant, **kw)
        slot.grid(row=1, column=0, sticky="w")
        beside = ttk.Button(host, text="Cancel")
        beside.grid(row=1, column=1, sticky="w")
        below = ttk.Label(host, text="below")
        below.grid(row=2, column=0, sticky="w")
        self.settle()
        return slot, {"host": host, "above": above, "slot": slot, "beside": beside, "below": below}

    def afters(self):
        return set(self.root.tk.splitlist(self.root.tk.call("after", "info")))

    def check_variant(self, variant):
        slot, probes = self.build(variant)
        before, req = h.snapshot(probes), slot.test_state()["req_size"]
        timers = self.afters()
        st = slot.test_state()
        self.assertEqual((st["active"], st["mode"], st["fraction"], st["bar_shown"]), (False, "", None, False))

        slot.start("Reading the files...")
        self.pump(80)
        st = slot.test_state()
        self.assertEqual((st["active"], st["mode"], st["fraction"]), (True, "indeterminate", None))
        self.assertEqual(st["bar_shown"], variant != "text")
        self.assertEqual(st["text"], "Reading the files...")
        self.assertEqual(st["req_size"], req)
        self.assert_no_move(before, h.snapshot(probes), "start() moved something (%s)" % variant)

        slot.set(0.4, "40 of 100 files, and a remark far too long for the room the words have here")
        self.settle()
        st = slot.test_state()
        self.assertEqual((st["mode"], st["fraction"]), ("determinate", 0.4))
        if variant != "bar":
            self.assertTrue(st["text_shown"].endswith(ELLIPSIS), "long words are cut")
            self.assert_inside(slot.label, slot, "the words")
        if variant != "text":
            self.assertAlmostEqual(float(slot.bar.cget("value")), 0.4)
            self.assert_inside(slot.bar, slot, "the bar")
        self.assertEqual(st["req_size"], req)
        self.assert_no_move(before, h.snapshot(probes), "set() moved something (%s)" % variant)

        slot.set(7.0)                                   # clamped; the words stay
        self.assertEqual(slot.test_state()["fraction"], 1.0)
        slot.set(None)                                  # not known again: to and fro
        self.assertEqual(slot.test_state()["mode"], "indeterminate")
        self.pump(60)

        slot.stop("Done")
        self.settle()
        st = slot.test_state()
        self.assertEqual((st["active"], st["mode"], st["fraction"], st["bar_shown"]), (False, "", None, False))
        self.assertEqual(st["text"], "Done")
        self.assertEqual(st["req_size"], req)
        self.assert_no_move(before, h.snapshot(probes), "stop() moved something (%s)" % variant)
        self.assertEqual(self.afters() - timers, set(), "stop() left a timer of the animation")
        self.assertFalse(slot.active)

    def test_bar(self):
        self.check_variant("bar")

    def test_text(self):
        self.check_variant("text")

    def test_bar_and_text(self):
        self.check_variant("bar+text")

    def test_sizes_come_from_tokens(self):
        bar, _ = self.build("bar")
        self.assertEqual(bar.test_state()["req_size"],
                         (theme.P(theme.SIZE["progress_w"] * 2), max(theme.line_h("body"), bar_height())))
        # a clam bar keeps 3 px on each side for its trough: lower than that it shows no fill
        self.assertEqual(bar_height(), theme.P(theme.SIZE["progress_h"]) + 6)
        bar.set(0.5)
        self.settle()
        self.assertEqual(bar.bar.winfo_height(), bar_height())
        short = ProgressSlot(self.root, variant="bar", length=80)
        self.assertEqual(short.winfo_reqwidth(), theme.P(80))
        both = ProgressSlot(self.root, variant="bar+text", length=80, text_chars=10)
        self.assertGreater(both.winfo_reqwidth(), theme.P(80) + int(9 * theme.char_w("body")))
        with self.assertRaises(ValueError):
            ProgressSlot(self.root, variant="ring")

    def test_destroy_while_running_leaves_no_timer(self):
        slot, _ = self.build("bar+text")
        timers = self.afters()
        slot.start("Working...")
        self.pump(60)
        self.assertNotEqual(self.afters() - timers, set(), "the animation runs on a timer")
        slot.destroy()
        self.settle()
        self.assertEqual(self.afters() - timers, set())


class ProgressSlotTest125(ProgressSlotTest):
    """The same guarantees at 125 % (120 dpi)."""
    SCALE = 1.25


if __name__ == "__main__":
    unittest.main()
