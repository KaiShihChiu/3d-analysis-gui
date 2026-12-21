"""W15-ui-more-hscroll (brief part L): the tables outside the left panes have the horizontal bar too: the Registry's Collections,
the Image features pages' right-side trees (sites, positions, ROIs), the Images tab's saved sets and the trees of the dialogs
(Names, Image names, Assign to csv). Always shown (its room kept), columns as wide as their content, the pane's own width
unchanged, Shift and the wheel scrolls. A long text is 180 characters under a neutral folder name, never a real path.
`SEMLAB_CAPTURE_DIR` names a folder for crops at 1920x1080.  Own workspace; every window is App(test_mode=True), cloaked (D-18).
"""
import os
import sys
import unittest
from types import SimpleNamespace as NS

from tests.ui import test_left_hscroll as lh
from tests.ui.test_left_hscroll import LONG, LONG_NAME
from tests.ui.test_placing import PlacedApp


def say(text):
    sys.stderr.write("[hscroll L] %s\n" % text)


MEMBERS = ", ".join("lot_%02d_wafer_split_%s.csv" % (k, "abc"[k % 3]) for k in range(1, 15))


class MoreHscrollTest(PlacedApp):
    shot = lh.LeftHscrollTest.shot
    show = lh.LeftHscrollTest.show

    def check_bar(self, label, tree, long_text=None, width_before=None, col="#0"):
        """The bar is built and (when the tree is on screen) shown; a long text makes the columns wider than the viewport."""
        from semlab.ui.widgets import hscroll
        self.app.root.update_idletasks()
        st = hscroll.bar_state(tree)
        say("%s: bar %s, mapped %s, columns %d px in a %d px viewport, view %s" % (
            label, st["bar"], st["mapped"], st["total"], st["viewport"], tuple(round(v, 2) for v in st["view"])))
        self.assertTrue(st["bar"], "%s: no bar" % label)
        self.assertTrue(st["mapped"], "%s: the bar is not shown" % label)
        self.assertGreater(st["bar_h"], 4)
        if width_before is not None:
            self.assertEqual(st["viewport"], width_before, "%s: the pane changed its width" % label)
        return st

    def test_1_registry_collections(self):
        reg = self.show("registry")
        t = reg.colls
        old = reg.data
        before = t.winfo_width()
        colls = [{"id": 9001, "name": "long_set", "builtin": False, "member_names": [MEMBERS], "members": [1, 2, 3],
                  "wafer_by": "dataset", "n_wafers": 12, "n_dies": 4800},
                 {"id": 9002, "name": "short", "builtin": False, "member_names": ["a.csv"], "members": [1],
                  "wafer_by": "dataset", "n_wafers": 1, "n_dies": 40}]
        try:
            reg.data = dict(old or {}, collections=colls)
            reg._fill_collections()
            self.app.root.update_idletasks()
            self.assertEqual(t.set("9001", "members"), MEMBERS, "the member list is whole in the table")
            self.assertGreater(int(t.column("members", "width")), 700)
            st = self.check_bar("Registry Collections", t, width_before=before)
            self.assertGreater(st["total"], st["viewport"])
            self.assertLess(st["view"][1], 1.0)
            from semlab.ui.widgets import hscroll
            hscroll._wheel(t, NS(delta=-120))
            self.app.root.update_idletasks()
            self.assertGreater(t.xview()[0], 0.0, "shift + wheel did not scroll")
            t.xview_moveto(1.0)
            self.app.root.update_idletasks()
            self.shot("collections_scrolled", reg.cards["collections"])
            t.xview_moveto(0.0)
            wide = t.winfo_width()
            # the table is as tall as its rows still (two rows), the host follows
            self.assertGreaterEqual(reg.colls_host.winfo_reqheight(), t.winfo_reqheight())
            # one row: the same, and the bar stays
            reg.data = dict(old or {}, collections=colls[1:])
            reg._fill_collections()
            self.app.root.update_idletasks()
            self.check_bar("Registry Collections, one short row", t, width_before=wide)
        finally:
            reg.data = old
            reg._fill_collections()
        self.assertEqual(self.app.errors, [])

    def test_2_tem_row_has_no_table(self):
        reg = self.show("registry")
        from tkinter import ttk

        def trees(w):
            out = [w] if isinstance(w, ttk.Treeview) else []
            for c in w.winfo_children():
                out += trees(c)
            return out
        found = trees(reg.cards["tem"])
        say("TEM datasets card: %d trees" % len(found))
        self.assertEqual(found, [], "the TEM datasets row holds a combo box and buttons, no table")

    def test_3_image_features_trees(self):
        from semlab.ui.widgets import hscroll
        tab = self.show("imgfeat")
        self.assertTrue(tab.act_step("place"))
        self.assertTrue(self.app.wait_idle(120))
        pl = tab.place
        for step, label, tree, texts in (
                ("place", "Place sites", pl.sites_tree, [(LONG_NAME, ("+1.0, +2.0", "3/3", "3/3", "0.5", "well"))]),
                ("refine", "Place positions", pl.pos_tree,
                 [(LONG_NAME, ("12, 7", "", "", "", "", "", "0.9", "level 2", "", ""))])):
            # Refine stands shut until a placement is stored: its pane is shown by hand (the page is built either way)
            pl.side_page = "refine" if step == "refine" else "sites"
            pl._show_side()
            self.assertTrue(self.app.wait_idle(120))
            self.app.root.update_idletasks()
            before = tree.winfo_width()
            hscroll.reset(tree)
            hscroll.fit_items(tree, texts, grow="sits" if "sites" in label else "found")
            tree.insert("", "end", iid="long", text=texts[0][0], values=texts[0][1])
            self.app.root.update_idletasks()
            st = hscroll.bar_state(tree)
            say("%s: bar %s mapped %s columns %d viewport %d" % (label, st["bar"], st["mapped"], st["total"], st["viewport"]))
            self.assertTrue(st["bar"] and st["mapped"], "%s: the bar is not shown" % label)
            self.assertGreater(int(tree.column("#0", "width")), 1000, "%s: the first column is cut" % label)
            self.assertEqual(tree.winfo_width(), before, "%s: the pane changed its width" % label)
            hscroll._wheel(tree, NS(delta=-120))
            self.app.root.update_idletasks()
            self.assertGreater(tree.xview()[0], 0.0, "%s: shift + wheel did not scroll" % label)
            if step == "refine":
                tree.xview_moveto(0.55)
                self.app.root.update_idletasks()
                self.shot("imgfeat_positions_tree_scrolled", pl.pos_host)
            tree.xview_moveto(0.0)
            tree.delete("long")
            hscroll.reset(tree)
            hscroll.fit_items(tree, [("1", ("0", "0", "0", "0", "0", "0", "0", "0", "0", "0")[:len(tree.cget("columns"))])])
        pl.side_page = "sites"
        pl._show_side()
        tab.act_set_page("posfeat")
        self.assertTrue(self.app.wait_idle(120))
        pf = tab.posfeat
        tree = pf.roi_tree
        before = tree.winfo_width()
        hscroll.reset(tree)
        hscroll.fit_items(tree, [(LONG_NAME, ("+1.0..+2.0", "+1.0..+2.0", "3.0 x 4.0", "yes"))])
        tree.insert("", "end", iid="long", text=LONG_NAME, values=("+1.0..+2.0", "+1.0..+2.0", "3.0 x 4.0", "yes"))
        self.app.root.update_idletasks()
        st = self.check_bar("Position features ROIs", tree, width_before=before)
        self.assertGreater(st["total"], st["viewport"])
        tree.xview_moveto(1.0)
        self.app.root.update_idletasks()
        self.shot("imgfeat_roi_tree_scrolled", pf.roi_host)
        tree.xview_moveto(0.0)
        tree.delete("long")
        hscroll.reset(tree)
        self.assertEqual(self.app.errors, [])

    def test_4_images_saved_sets(self):
        from semlab.ui.widgets import hscroll
        tab = self.show("images")
        t = tab.set_tree
        sets = [{"id": 1, "name": LONG_NAME, "created_at": "2026-12-21T10:00:00", "n_images": 4, "n_columns": 9,
                 "n_failed": 0, "settings": LONG}]
        tab._sets_done(sets, None)
        self.app.root.update_idletasks()
        st = hscroll.bar_state(t)
        say("Images saved sets: bar %s columns %d viewport %d" % (st["bar"], st["total"], st["viewport"]))
        self.assertTrue(st["bar"])
        self.assertEqual(t.set("1", "settings"), LONG)
        self.assertGreater(int(t.column("settings", "width")), 1000)
        tab._sets_done([], None)
        self.assertEqual(self.app.errors, [])


if __name__ == "__main__":
    unittest.main()
