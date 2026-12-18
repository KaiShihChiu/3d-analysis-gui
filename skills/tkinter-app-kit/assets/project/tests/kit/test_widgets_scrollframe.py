"""ScrollFrame: the bar's room is always there (no <Configure> loop), the scroll region follows what
opens inside, an emptied column goes back down, and its neighbours never move."""
import unittest
from tkinter import ttk

from tests.kit import _a_helper as h
from tkkit import theme
from tkkit.widgets.scrollframe import ScrollFrame

WORDS = "a setting that needs a sentence to be explained to whoever reads it "


class ScrollFrameTest(h.KitCase):
    SIZE = (900, 600)

    def build(self, height=200, stretch=False, on=None, style=None):
        """above / the column | right / below. Not stretched, the view is `height` high."""
        host = ttk.Frame(self.root, **({"style": style} if style else {}))
        host.pack(fill="both", expand=True)
        host.columnconfigure(0, weight=1)
        if stretch:
            host.rowconfigure(1, weight=1)
        above = ttk.Label(host, text="above")
        above.grid(row=0, column=0, sticky="w")
        column = ScrollFrame(host, height=height, on=on)
        column.grid(row=1, column=0, sticky="nsew" if stretch else "ew")
        right = ttk.Label(host, text="right")
        right.grid(row=1, column=1, sticky="n")
        below = ttk.Label(host, text="below")
        below.grid(row=2, column=0, sticky="w")
        self.settle()
        probes = {"above": above, "column": column, "right": right, "below": below,
                  "view": column.canvas, "bar": column.vsb}
        return column, probes

    def block(self, column, px, manager="pack", row=0):
        """A child of the column `px` high (px at 96 dpi)."""
        child = ttk.Frame(column.inner, width=theme.P(40), height=theme.P(px))
        if manager == "pack":
            child.pack(fill="x")
        else:
            child.grid(row=row, column=0, sticky="ew")
        return child

    def wrapped(self, column, text):
        """A label that wraps to the column's width, as a hand-made column would have it."""
        label = ttk.Label(column.inner, text=text, justify="left")
        label.pack(fill="x", anchor="w")
        column.inner.bind("<Configure>",
                          lambda e: label.configure(wraplength=max(1, e.width - theme.S("m"))),
                          add="+")
        return label

    # ------------------------------------------------------------------ P-MOV-9: no loop

    def test_bar_room_is_there_before_any_content_and_the_inner_width_never_depends_on_content(self):
        column, probes = self.build(height=200)
        st = column.test_state()
        self.assertTrue(st["bar_mapped"], "the bar's column must be there before any content")
        self.assertGreaterEqual(st["bar_width"], theme.P(theme.SIZE["scrollbar"]))
        self.assertFalse(st["scrollable"])
        self.assertEqual(st["variant"], "fits")
        width_empty = st["inner_size"][0]
        self.assertEqual(width_empty, st["view_size"][0])
        before = h.snapshot(probes)

        self.block(column, 60)
        self.settle()
        st = column.test_state()
        self.assertFalse(st["scrollable"])
        self.assertEqual(st["inner_size"][0], width_empty, "content that fits changed the width")

        for _ in range(9):                                  # 600 px in a 200 px view: three times
            self.block(column, 60)
        self.settle()
        st = column.test_state()
        self.assertTrue(st["scrollable"])
        self.assertEqual(st["variant"], "scrolls")
        self.assertTrue(st["bar_mapped"])
        self.assertEqual(st["inner_size"][0], width_empty, "content that scrolls changed the width")
        self.assertEqual(st["view_size"][0], width_empty)
        self.assert_no_move(before, h.snapshot(probes), "content moved the column or the bar")

    def settles_with_view(self, delta):
        """Wrapped text whose height is the view's height plus `delta` pixels: the count of
        <Configure> handled must stop."""
        column, probes = self.build(height=200)
        self.wrapped(column, WORDS * 40)
        self.settle(6)
        need = column.test_state()["inner_req_height"]
        self.assertGreater(need, theme.line_h("body") * 2, "the text did not wrap")
        column.canvas.configure(height=need + delta)        # the view right around the content
        self.pump(150)
        first = column.test_state()
        self.pump(150)
        second = column.test_state()
        self.assertEqual(second["configure_count"], first["configure_count"],
                         "<Configure> of the inner frame keeps coming: a loop")
        self.assertEqual(second["refits"], first["refits"], "refit keeps running: a loop")
        self.assertLess(second["configure_count"], 40)
        self.assertEqual(second["view_size"][1], need + delta)
        self.assertEqual(second["inner_size"][0], second["view_size"][0])
        self.assertEqual(second["inner_req_height"], need, "the text wrapped differently")
        self.assertEqual(second["scrollable"], delta < 0)
        self.assertTrue(second["bar_mapped"])
        return column

    def test_configure_count_settles_with_content_just_under_the_view(self):
        self.settles_with_view(+1)

    def test_configure_count_settles_with_content_equal_to_the_view(self):
        self.settles_with_view(0)

    def test_configure_count_settles_with_content_just_over_the_view(self):
        self.settles_with_view(-1)

    def test_configure_count_settles_while_the_view_height_follows_the_window(self):
        column, probes = self.build(height=200, stretch=True)
        self.wrapped(column, WORDS * 120)
        self.pump(150)
        first = column.test_state()
        self.pump(150)
        second = column.test_state()
        self.assertEqual(second["configure_count"], first["configure_count"])
        self.assertEqual(second["refits"], first["refits"])
        self.assertEqual(second["inner_size"][0], second["view_size"][0])

    # ------------------------------------------------------------------ P-MOV-11: what opens inside

    def count_configures(self, widget):
        seen = []
        widget.bind("<Configure>", lambda e: seen.append(1) if e.widget is widget else None, add="+")
        return seen

    def test_a_watched_child_that_grows_refits_without_a_configure_of_the_column(self):
        column, probes = self.build(height=200)
        child = column.watch(self.block(column, 20))
        self.settle()
        self.assertFalse(column.test_state()["scrollable"])
        outer = self.count_configures(column)
        self.settle()
        del outer[:]
        refits = column.test_state()["refits"]
        before = h.snapshot(probes)

        child.configure(height=theme.P(400))
        self.settle(6)
        st = column.test_state()
        self.assertTrue(st["scrollable"])
        self.assertGreater(st["refits"], refits)
        self.assertGreaterEqual(st["region_height"], theme.P(400), "the scroll region does not cover it")
        self.assertEqual(st["region_height"], st["inner_req_height"])
        self.assertEqual(outer, [], "the column itself got a <Configure>")
        self.assert_no_move(before, h.snapshot(probes), "a child that grew moved something")

    def test_a_part_that_opens_inside_a_child_reaches_the_scroll_region_unwatched(self):
        column, probes = self.build(height=200)
        section = ttk.Frame(column.inner)
        section.pack(fill="x")
        ttk.Label(section, text="a section").grid(row=0, column=0, sticky="w")
        detail = ttk.Frame(section, width=theme.P(40), height=theme.P(400))
        self.settle()
        self.assertFalse(column.test_state()["scrollable"])

        detail.grid(row=1, column=0, sticky="w")            # the part opens
        self.settle(6)
        st = column.test_state()
        self.assertTrue(st["scrollable"])
        self.assertGreaterEqual(st["region_height"], theme.P(400))
        self.assertEqual(st["region_height"], st["inner_req_height"])

        detail.grid_remove()                                # and folds again
        self.settle(6)
        st = column.test_state()
        self.assertFalse(st["scrollable"])
        self.assertEqual(st["region_height"], st["view_size"][1])
        self.assertEqual(st["top"], 0.0)

    def test_refit_by_hand_is_coalesced(self):
        column, probes = self.build(height=200)
        self.block(column, 60)
        self.settle()
        refits = column.test_state()["refits"]
        for _ in range(50):
            column.schedule_refit()
        self.settle()
        self.assertEqual(column.test_state()["refits"], refits + 1, "50 requests ran more than once")
        column.refit()
        self.assertEqual(column.test_state()["refits"], refits + 2)

    # ------------------------------------------------------------------ P-MOV-12: emptied

    def emptied(self, manager, how):
        column, probes = self.build(height=200)
        before = h.snapshot(probes)
        blocks = [self.block(column, 60, manager, row) for row in range(10)]
        self.settle(6)
        st = column.test_state()
        self.assertGreaterEqual(st["inner_req_height"], theme.P(600))
        self.assertTrue(st["scrollable"])
        column.yview("moveto", 1.0)
        self.settle()
        self.assertGreater(column.test_state()["top"], 0.0)

        for child in blocks:
            if how == "destroy":
                child.destroy()
            elif manager == "pack":
                child.pack_forget()
            else:
                child.grid_remove()
        self.settle(6)
        st = column.test_state()
        self.assertLessEqual(st["inner_req_height"], 2, "the emptied column kept its old height")
        self.assertFalse(st["scrollable"])
        self.assertEqual(st["region_height"], st["view_size"][1])
        self.assertEqual(st["top"], 0.0)
        self.assert_no_move(before, h.snapshot(probes), "filling and emptying moved something")

        again = self.block(column, 60, manager, 0)          # and it fills again the same way
        self.settle(6)
        self.assertGreaterEqual(column.test_state()["inner_req_height"], theme.P(60))
        self.assertTrue(again.winfo_ismapped())

    def test_removing_every_packed_child_brings_the_inner_height_down(self):
        self.emptied("pack", "forget")

    def test_removing_every_gridded_child_brings_the_inner_height_down(self):
        self.emptied("grid", "forget")

    def test_destroying_every_child_brings_the_inner_height_down(self):
        self.emptied("pack", "destroy")
        self.emptied("grid", "destroy")

    # ------------------------------------------------------------------ neighbours

    def test_neighbours_do_not_move_when_the_content_changes(self):
        for stretch in (False, True):
            column, probes = self.build(height=200, stretch=stretch)
            before = h.snapshot(probes)
            req = (column.winfo_reqwidth(), column.winfo_reqheight())
            label = self.wrapped(column, WORDS * 3)
            self.settle(6)
            self.assert_no_move(before, h.snapshot(probes), "content that fits moved something")
            label.configure(text=WORDS * 120)
            self.settle(6)
            self.assertTrue(column.test_state()["scrollable"])
            self.assert_no_move(before, h.snapshot(probes), "content that scrolls moved something")
            label.configure(text="")
            self.settle(6)
            self.assertFalse(column.test_state()["scrollable"])
            self.assert_no_move(before, h.snapshot(probes), "content that went moved something")
            self.assertEqual((column.winfo_reqwidth(), column.winfo_reqheight()), req)
            column.master.destroy()

    def test_the_column_takes_the_colour_of_what_it_stands_on(self):
        column, probes = self.build()
        self.assertEqual(str(column.canvas.cget("background")), theme.COLOR["bg"])
        self.assertEqual(str(column.inner.cget("style")), "TFrame")
        column.master.destroy()
        column, probes = self.build(style="Panel.TFrame")
        self.assertEqual(str(column.canvas.cget("background")), theme.COLOR["panel"])
        self.assertEqual(str(column.inner.cget("style")), "CardBody.TFrame")

    # ------------------------------------------------------------------ scrolling

    def test_the_wheel_scrolls_only_content_taller_than_the_view(self):
        column, probes = self.build(height=200)
        first = self.block(column, 60)
        column.bind_wheel(first)
        self.settle()
        column.canvas.event_generate("<MouseWheel>", delta=-120)
        self.settle()
        self.assertEqual(column.test_state()["top"], 0.0, "content that fits scrolled")

        for _ in range(19):
            self.block(column, 60)
        self.settle(6)
        column.canvas.event_generate("<MouseWheel>", delta=-120)
        self.settle()
        down = column.test_state()["top"]
        self.assertGreater(down, 0.0, "the wheel over the view did not scroll")
        first.event_generate("<MouseWheel>", delta=-120)    # a child given to bind_wheel
        self.settle()
        further = column.test_state()["top"]
        self.assertGreater(further, down, "the wheel over a child did not scroll")
        first.event_generate("<MouseWheel>", delta=120)
        self.settle()
        self.assertLess(column.test_state()["top"], further)

    def test_yview_moves_only_content_taller_than_the_view(self):
        column, probes = self.build(height=200)
        self.block(column, 60)
        self.settle()
        column.yview("moveto", 0.5)
        self.settle()
        self.assertEqual(column.test_state()["top"], 0.0)
        self.assertEqual(tuple(column.yview()), (0.0, 1.0))
        for _ in range(19):
            self.block(column, 60)
        self.settle(6)
        column.yview("moveto", 0.5)
        self.settle()
        top = column.test_state()["top"]
        self.assertGreater(top, 0.3)
        self.assertLess(top, 0.7)
        first, last = column.vsb.get()
        self.assertAlmostEqual(first, top, places=3)
        self.assertLess(last - first, 1.0)

    def test_see_brings_a_child_into_the_view(self):
        column, probes = self.build(height=200)
        blocks = [self.block(column, 60) for _ in range(20)]
        self.settle(6)

        def in_view(child):
            top = column.canvas.winfo_rooty()
            return (child.winfo_rooty() >= top - 1 and child.winfo_rooty() + child.winfo_height()
                    <= top + column.canvas.winfo_height() + 1)

        self.assertFalse(in_view(blocks[-1]))
        column.see(blocks[-1])
        self.settle()
        self.assertTrue(in_view(blocks[-1]), "see() did not bring the last child into view")
        column.see(blocks[0])
        self.settle()
        self.assertTrue(in_view(blocks[0]), "see() did not bring the first child back")
        self.assertEqual(column.test_state()["top"], 0.0)

    # ------------------------------------------------------------------ lifetime

    def test_destroy_cancels_the_pending_refit_and_keeps_the_watched_widgets_bindings(self):
        column, probes = self.build(height=200)
        outside = ttk.Frame(column.master, width=theme.P(40), height=theme.P(20))
        outside.grid(row=3, column=0, sticky="w")
        seen = self.count_configures(outside)              # a binding of somebody else
        column.watch(outside)
        self.settle()
        del seen[:]
        column.schedule_refit()
        pending = column._pending
        self.assertIsNotNone(pending)
        self.assertIn(pending, self.root.tk.splitlist(self.root.tk.call("after", "info")))
        column.destroy()
        self.assertNotIn(pending, self.root.tk.splitlist(self.root.tk.call("after", "info")))
        outside.configure(height=theme.P(30))
        self.pump(60)                                      # a late callback would raise here
        self.assertEqual(len(seen), 1, "destroy() took away another module's <Configure> binding")


class ScrollFrameTest125(ScrollFrameTest):
    SCALE = 1.25


if __name__ == "__main__":
    unittest.main()
