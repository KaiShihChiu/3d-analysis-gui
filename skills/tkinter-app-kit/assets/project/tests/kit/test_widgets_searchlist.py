"""SearchList: its size never follows its items or their labels, the scrollbar's room is there from
the start, the filter narrows after its debounce, the current and checked items survive a refill,
and the "plain" variant has no boxes."""
import unittest
from tkinter import ttk

from tests.kit import _a_helper as h
from tkkit import theme
from tkkit.widgets.searchlist import BOX_OFF, BOX_ON, DEBOUNCE_MS, SearchList

ITEMS = [("a", "Alpha", "g1"), ("b", "Beta", "g1"), ("c", "Gamma", "g2"), ("d", "Delta", "g2"),
         ("e", "Alphabet", "g3")]


class ListCase(h.KitCase):
    SIZE = (800, 600)

    def build(self, **kw):
        """The list at its asked size with a neighbour right of it and one below it."""
        f = self.frame = ttk.Frame(self.root)
        f.pack(fill="both", expand=True)
        s = self.list = SearchList(f, **kw)
        s.grid(row=0, column=0, sticky="nw")
        self.right = ttk.Label(f, text="right of the list")
        self.right.grid(row=0, column=1, sticky="nw")
        self.below = ttk.Label(f, text="below the list")
        self.below.grid(row=1, column=0, sticky="nw")
        self.settle()
        return s

    def snap(self):
        self.settle()
        s = self.list
        return h.snapshot({"list": s, "entry": s.entry, "tree": s.tree, "vsb": s.vsb,
                           "right": self.right, "below": self.below})


class GeometryTest(ListCase):
    def check(self, **kw):
        s = self.build(**kw)
        empty = self.snap()
        req = s.test_state()["req_size"]
        self.assertTrue(empty["vsb"][4], "the scrollbar's room is there before any item")
        states = [("ten thousand items", [("k%d" % i, "Item %d" % i) for i in range(10000)]),
                  ("long labels", [("k%d" % i, "a label far longer than the list is wide " * 5, "an extra "
                                    "text longer than its column") for i in range(5)]),
                  ("three items", ITEMS[:3]), ("none", [])]
        for name, items in states:
            s.set_items(items)
            self.assert_no_move(empty, self.snap(), name)
            st = s.test_state()
            self.assertEqual(st["req_size"], req, name)
            self.assertEqual(st["total"], len(items))
            self.assertTrue(st["vsb_mapped"], name)
        s.set_items(ITEMS)
        s.set_filter("alp")
        self.assert_no_move(empty, self.snap(), "filtered")
        s.set_filter("nothing has this")
        self.assert_no_move(empty, self.snap(), "nothing matches")

    def test_size_never_follows_the_items(self):
        self.check(height_rows=8, width_chars=24)

    def test_size_never_follows_the_items_checkable_with_extra(self):
        self.check(variant="checkable", height_rows=8, width_chars=24, extra_title="Group", extra_chars=8)

    def test_height_is_height_rows(self):
        s = self.build(height_rows=5)
        five = s.tree.winfo_reqheight()
        s.destroy()
        s = self.build(height_rows=10)
        self.assertEqual(s.tree.winfo_reqheight() - five, 5 * theme.row_h())

    def test_long_label_is_whole_in_the_tooltip(self):
        s = self.build(width_chars=12)
        s.set_items([("long", "a label far longer than twelve characters"), ("short", "tiny")])
        self.settle()

        class Event(object):
            x = 5

        e = Event()
        e.y = s.tree.bbox("long")[1] + 2
        self.assertEqual(s.tooltip.text_at(e), "a label far longer than twelve characters")
        e.y = s.tree.bbox("short")[1] + 2
        self.assertIsNone(s.tooltip.text_at(e))


class GeometryAt125Test(GeometryTest):
    SCALE = 1.25


class FilterTest(ListCase):
    def test_typing_filters_after_the_debounce(self):
        s = self.build()
        s.set_items(ITEMS)
        self.assertTrue(s.test_state()["placeholder"])
        s.entry.insert(0, "alp")
        self.root.update_idletasks()
        st = s.test_state()
        self.assertEqual(st["visible"], ["a", "b", "c", "d", "e"], "not before the debounce")
        self.assertFalse(st["placeholder"], "the hint goes when there is text")
        self.assertTrue(self.wait_for(lambda: s.test_state()["visible"] == ["a", "e"], 3.0))
        self.assertEqual(s.test_state()["filter"], "alp")
        s.entry.delete(0, "end")
        self.assertTrue(self.wait_for(lambda: len(s.test_state()["visible"]) == 5, 3.0))
        self.assertTrue(s.test_state()["placeholder"])
        self.assertGreaterEqual(DEBOUNCE_MS, 100)

    def test_set_filter_is_immediate_and_searches_the_extra(self):
        s = self.build(extra_title="Group")
        s.set_items(ITEMS)
        s.set_filter("G2")
        self.assertEqual(s.visible_keys(), ["c", "d"])
        s.set_filter("")
        self.assertEqual(len(s.visible_keys()), 5)

    def test_destroy_cancels_the_timer(self):
        s = self.build()
        s.set_items(ITEMS)
        s.entry.insert(0, "x")
        s.destroy()
        self.pump(DEBOUNCE_MS + 60)           # the debounce would fire into a destroyed widget

    def test_a_shared_debouncer_knows_a_filter_is_on_its_way(self):
        """With a tab's Debouncer the shell's is_idle() waits for the filter; held and released
        once each, also when set_filter or destroy comes before the timer."""
        from tkkit.runtime.debounce import Debouncer
        held = []
        timers = Debouncer(self.root, on_hold=lambda n: held.append(("hold", n)),
                           on_release=lambda n: held.append(("release", n)))
        s = self.build(timers=timers)
        s.set_items(ITEMS)
        s.entry.insert(0, "alp")
        s.entry.insert("end", "h")
        self.root.update_idletasks()
        self.assertEqual(len(timers.pending()), 1)
        self.assertEqual([kind for kind, _ in held], ["hold"])
        self.assertTrue(self.wait_for(lambda: s.visible_keys() == ["a", "e"], 3.0))
        self.assertEqual([kind for kind, _ in held], ["hold", "release"])
        s.entry.insert("end", "a")
        self.root.update_idletasks()
        s.set_filter("G")
        self.assertEqual(timers.pending(), [], "set_filter left the timer pending")
        s.entry.insert("end", "x")
        self.root.update_idletasks()
        s.destroy()
        self.assertEqual(timers.pending(), [])
        self.assertEqual([kind for kind, _ in held].count("hold"), [kind for kind, _ in held].count("release"))
        self.pump(DEBOUNCE_MS + 60)


class StateTest(ListCase):
    def test_current_and_checked_survive_a_refill(self):
        s = self.build(variant="checkable")
        s.set_items(ITEMS)
        s.set_current("b")
        s.set_checked(["a", "c"])
        s.set_items(ITEMS + [("f", "Zeta")])
        st = s.test_state()
        self.assertEqual((st["current"], st["checked"]), ("b", ["a", "c"]))
        self.assertEqual(s.tree.selection(), ("b",))
        s.set_items([("a", "Alpha"), ("f", "Zeta")])
        st = s.test_state()
        self.assertEqual((st["current"], st["checked"]), (None, ["a"]))
        s.set_checked(["f"])
        s.set_items([("a", "Alpha"), ("f", "Zeta")], keep_state=False)
        self.assertEqual(s.test_state()["checked"], [])

    def test_state_survives_the_filter(self):
        s = self.build(variant="checkable")
        s.set_items(ITEMS)
        s.set_checked(["b", "e"])
        s.set_current("e")
        s.set_filter("alp")
        self.assertEqual(s.checked(), ["b", "e"], "a checked item the filter hides stays checked")
        self.assertEqual(s.current, "e")
        s.set_filter("")
        self.assertEqual(s.test_state()["texts"][1], "%s  Beta" % BOX_ON)

    def test_current_is_told_to_the_owner(self):
        seen = []
        s = self.build(on_current=seen.append)
        s.set_items(ITEMS)
        s.set_current("c")
        self.assertEqual(seen, [], "set_current does not notify unless asked")
        s.set_current("d", notify=True)
        self.assertEqual(seen, ["d"])
        s.tree.selection_set("a")                 # what a click on a row does
        self.assertTrue(self.wait_for(lambda: seen == ["d", "a"], 3.0))
        self.assertEqual(s.current, "a")


class VariantTest(ListCase):
    def test_plain_has_no_boxes(self):
        s = self.build(variant="plain")
        s.set_items(ITEMS)
        self.assertEqual(s.test_state()["texts"], ["Alpha", "Beta", "Gamma", "Delta", "Alphabet"])
        s.set_checked(["a"])
        s.toggle("b")
        self.assertEqual(s.checked(), [])

    def test_checkable_boxes_toggle_range_and_visible(self):
        seen = []
        s = self.build(variant="checkable", on_checked=lambda keys: seen.append(list(keys)))
        s.set_items(ITEMS)
        self.settle()
        self.assertTrue(all(t.startswith(BOX_OFF) for t in s.test_state()["texts"]))
        box = s.tree.bbox("b", "#0")
        s.tree.event_generate("<Button-1>", x=box[0] + theme.P(24), y=box[1] + box[3] // 2)
        self.assertEqual(seen[-1], ["b"])
        self.assertTrue(s.test_state()["texts"][1].startswith(BOX_ON))
        box = s.tree.bbox("d", "#0")
        s.tree.event_generate("<Button-1>", x=box[0] + theme.P(24), y=box[1] + box[3] // 2, state=0x1)
        self.assertEqual(seen[-1], ["b", "c", "d"], "Shift+click checks the range")
        s.tree.event_generate("<Button-1>", x=box[0] + box[2] - theme.P(4), y=box[1] + box[3] // 2)
        self.assertEqual(s.checked(), ["b", "c", "d"], "a click on the label does not toggle the box")
        s.toggle("b")
        self.assertEqual(seen[-1], ["c", "d"])
        s.set_filter("alp")
        s.check_visible(True)
        self.assertEqual(s.checked(), ["a", "c", "d", "e"])
        s.check_visible(False)
        self.assertEqual(s.checked(), ["c", "d"])

    def test_unknown_variant_is_refused(self):
        with self.assertRaises(ValueError):
            SearchList(self.root, variant="tree")


if __name__ == "__main__":
    unittest.main()
