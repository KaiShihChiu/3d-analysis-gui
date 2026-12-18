"""Splitter: the sash stands at the user's fraction; a pane's content never moves it; a resize
keeps the fraction; the place is remembered."""
import tkinter as tk
import unittest
from tkinter import ttk

from tests.kit import _a_helper as h
from tkkit import theme
from tkkit.widgets.splitter import Splitter


class Settings(object):
    """A settings object with get and set, as an application's would be."""

    def __init__(self):
        self.data = {}

    def get(self, key):
        return self.data.get(key)

    def set(self, key, value):
        self.data[key] = value


class SplitterTest(h.KitCase):
    ORIENT = "horizontal"

    def build(self, default=(0.3,), panes=2, fill_first=False, settle=True, **kw):
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        self.split = Splitter(self.root, orient=self.ORIENT, default=default, **kw)
        self.panes = []
        for i in range(panes):
            pane = ttk.Frame(self.split)
            self.split.add(pane, weight=1)
            self.panes.append(pane)
        if fill_first:
            self.big(self.panes[0])
        self.split.grid(row=0, column=0, sticky="nsew")
        if settle:
            self.settle(5)
        return self.split

    def big(self, pane):
        w = tk.Frame(pane, width=2000, height=1500)
        w.pack()
        return w

    def at(self, fraction):
        return int(round(fraction * self.split.test_state()["size"]))

    def assert_sash(self, fraction, index=0, what=""):
        st = self.split.test_state()
        self.assertGreater(st["size"], 100)
        self.assertAlmostEqual(st["sash_px"][index], self.at(fraction), delta=1,
                               msg="%s: sash at %s of %s" % (what, st["sash_px"], st["size"]))

    def test_first_layout_puts_the_sash_at_the_default_fraction(self):
        self.build()
        st = self.split.test_state()
        self.assertEqual(st["orient"], self.ORIENT)
        self.assertEqual(st["panes"], 2)
        self.assertEqual(st["fractions"], [0.3])
        self.assertFalse(st["user_moved"])
        self.assert_sash(0.3)

    def test_content_there_before_the_first_layout_does_not_place_the_sash(self):
        self.build(fill_first=True)
        self.assert_sash(0.3, what="a pane filled before the first layout")

    def test_filling_and_emptying_a_pane_never_moves_the_sash(self):
        self.build()
        sash = self.split.test_state()["sash_px"]
        self.assertGreater(sash[0], 0)
        asked = (self.split.winfo_reqwidth(), self.split.winfo_reqheight())
        for pane in self.panes:
            filled = self.big(pane)
            self.settle(5)
            self.assertEqual(self.split.test_state()["sash_px"], sash, "filled")
            self.assertEqual((self.split.winfo_reqwidth(), self.split.winfo_reqheight()), asked,
                             "the splitter asks another size when a pane fills")
            filled.destroy()
            self.settle(5)
            self.assertEqual(self.split.test_state()["sash_px"], sash, "emptied")
        many = [ttk.Label(self.panes[1], text="a line of a details pane that grows " * 4) for _ in range(40)]
        for lab in many:
            lab.pack(anchor="w")
        self.settle(5)
        self.assertEqual(self.split.test_state()["sash_px"], sash, "a pane with many lines")
        self.assertFalse(self.split.test_state()["user_moved"])

    def test_a_resize_keeps_the_fraction(self):
        self.build()
        for size in ((700, 500), (1000, 700), (640, 420)):
            self.root.geometry("%dx%d" % size)
            self.settle(6)
            self.assert_sash(0.3, what="window %dx%d" % size)
        self.assertEqual(self.split.fractions(), [0.3])

    def test_set_fractions_moves_the_sash_and_is_remembered(self):
        store = {}
        self.build(name="main", settings=store)
        self.split.set_fractions([0.6])
        self.settle(4)
        self.assert_sash(0.6)
        st = self.split.test_state()
        self.assertTrue(st["user_moved"])
        self.assertEqual(st["fractions"], [0.6])
        self.assertEqual(store, {"splitters.main": [0.6]})
        self.root.geometry("720x480")
        self.settle(6)
        self.assert_sash(0.6, what="after a resize")
        # a new splitter of that name starts there
        self.split.destroy()
        self.settle()
        self.build(name="main", settings=store)
        self.assert_sash(0.6, what="a new splitter with the same settings")
        self.assertEqual(self.split.fractions(), [0.6])

    def test_settings_object_with_get_and_set(self):
        settings = Settings()
        self.build(name="side", settings=settings)
        self.assertEqual(settings.data, {}, "a default was written as if the user chose it")
        self.split.set_fractions([0.45])
        self.assertEqual(settings.data, {"splitters.side": [0.45]})
        other = Settings()
        other.set("splitters.side", [0.7])
        self.split.destroy()
        self.build(name="side", settings=other)
        self.assert_sash(0.7)

    def test_a_drag_is_remembered(self):
        store = {}
        self.build(name="main", settings=store)
        size = self.split.test_state()["size"]
        start = self.split.test_state()["sash_px"][0]

        def at(offset):
            # a point on the sash line, `offset` pixels along the splitter from where the sash was
            along, across = start + 2 + offset, 60
            return dict(x=along, y=across) if self.ORIENT == "horizontal" else dict(x=across, y=along)
        # a drag: press on the sash, move, release (ttk's own bindings move the sash)
        self.split.event_generate("<ButtonPress-1>", **at(0))
        self.split.event_generate("<B1-Motion>", **at(120))
        self.settle()
        self.assertAlmostEqual(self.split.test_state()["sash_px"][0], start + 120, delta=3,
                               msg="the sash did not follow the drag, or was put back during it")
        self.split.event_generate("<B1-Motion>", **at(200))
        self.split.event_generate("<ButtonRelease-1>", **at(200))
        self.settle()
        st = self.split.test_state()
        self.assertTrue(st["user_moved"])
        self.assertAlmostEqual(st["sash_px"][0], start + 200, delta=3)
        self.assertAlmostEqual(st["fractions"][0], (start + 200) / float(size), delta=0.01)
        self.assertEqual(store["splitters.main"], st["fractions"])
        self.root.geometry("700x500")
        self.settle(6)
        self.assert_sash(st["fractions"][0], what="resized after the drag")

    def test_a_click_that_moves_nothing_is_not_a_choice(self):
        store = {}
        self.build(name="main", settings=store)
        self.split.event_generate("<ButtonPress-1>", x=5, y=5)
        self.split.event_generate("<ButtonRelease-1>", x=5, y=5)
        self.settle()
        self.assertFalse(self.split.test_state()["user_moved"])
        self.assertEqual(store, {})

    def test_a_sash_moved_behind_its_back_is_put_back(self):
        self.build()
        sash = self.split.test_state()["sash_px"]
        self.split.sashpos(0, sash[0] + 150)          # not a drag: no press, no release
        self.settle(6)
        self.assertEqual(self.split.test_state()["sash_px"], sash)

    def test_no_pane_gets_less_than_min_px(self):
        self.build(min_px=80)
        least = theme.P(80)
        size = self.split.test_state()["size"]
        self.split.set_fractions([0.0])
        self.settle(4)
        self.assertEqual(self.split.test_state()["sash_px"], [least])
        self.split.set_fractions([1.0])
        self.settle(4)
        self.assertEqual(self.split.test_state()["sash_px"], [size - least])

    def test_three_panes(self):
        self.build(default=(0.25, 0.75), panes=3)
        self.assert_sash(0.25, 0)
        self.assert_sash(0.75, 1)
        sash = self.split.test_state()["sash_px"]
        filled = self.big(self.panes[1])
        self.settle(5)
        self.assertEqual(self.split.test_state()["sash_px"], sash)
        filled.destroy()
        self.root.geometry("800x600")
        self.settle(6)
        self.assert_sash(0.25, 0, "resized")
        self.assert_sash(0.75, 1, "resized")

    def test_destroy_leaves_no_idle_call(self):
        base = set(self.root.tk.splitlist(self.root.tk.call("after", "info")))
        self.build(settle=False)
        self.split.destroy()
        self.assertEqual(set(self.root.tk.splitlist(self.root.tk.call("after", "info"))) - base, set())


class SplitterVerticalTest(SplitterTest):
    ORIENT = "vertical"


class SplitterAt125Test(SplitterTest):
    SCALE = 1.25


if __name__ == "__main__":
    unittest.main()
