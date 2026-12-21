"""W15-ui-left-hscroll (brief part H): every list or table of a left pane has a horizontal scroll bar under it, shown always,
and its columns are as wide as their longest content.

The left panes (the list is in the hand-back too): Registry (Sources), Features (Features), Alignment (Feature list), Model
(Training dies, Features pool), Images and Image features (Folders), Image features step 5 (Recipes), Models (Models).
Experiments has no left pane (its list runs over the tab's top). A long name is 180 characters under a neutral folder name
("D:\\data\\..."): never a real path. `SEMLAB_CAPTURE_DIR` names a folder for crops at 1920x1080 of the left lists, scrolled.
Own workspace; every window is App(test_mode=True), cloaked (D-18).
"""
import os
import sys
import unittest
from types import SimpleNamespace as NS

from tests.ui.test_placing import PlacedApp

CAP = os.environ.get("SEMLAB_CAPTURE_DIR")


def say(text):
    sys.stderr.write("[hscroll] %s\n" % text)


def long_path(n=180):
    """A neutral 180-character path: nothing of the machine it runs on."""
    parts = ["D:", "data", "lot_archive_2026", "batch_a", "wafer_set_east_chamber", "gate_oxide_split", "review_2026_12"]
    s = "\\".join(parts)
    k = 0
    while len(s) < n - 4:
        k += 1
        s += "\\site_group_%02d" % k
    return s[:n]


LONG = long_path(180)
LONG_NAME = "LOT_" + "WAFER_SPLIT_A" * 12      # a 160-character wafer / feature / model name


class LeftHscrollTest(PlacedApp):
    def shot(self, name, widget, win=None):
        """A crop of `widget` out of the whole window at 1920x1080 (never a whole page: no path of the machine on it)."""
        if not CAP:
            return
        from semlab.ui import background as bg
        from tests.ui.helpers import settle
        win = win or self.app.root
        self.app.root.geometry("1920x1080")
        self.assertTrue(settle(self.app, rounds=1))
        img = bg.capture(win)
        box = bg.widget_box(win, widget)
        os.makedirs(CAP, exist_ok=True)
        img.crop(box).save(os.path.join(CAP, "%s.png" % name))

    def show(self, tab):
        self.app.select_tab(tab)
        self.assertTrue(self.app.wait_idle(120))
        self.app.root.update_idletasks()
        return self.app.tab(tab)

    def check_tree(self, label, tree, widest, width_before=None):
        """The bar is there and mapped, the columns are wider than the pane, Shift + wheel scrolls, the pane keeps its width."""
        from semlab.ui.widgets import hscroll
        self.app.root.update_idletasks()
        st = hscroll.bar_state(tree)
        say("%s: bar %s, columns %d px in a %d px viewport, view %s, bar %d px high" % (
            label, st["mapped"], st["total"], st["viewport"], tuple(round(v, 2) for v in st["view"]), st["bar_h"]))
        self.assertTrue(st["mapped"], "%s: the bar is not shown" % label)
        self.assertGreater(st["bar_h"], 4)
        self.assertGreater(st["total"], st["viewport"], "%s: the columns are not wider than the pane" % label)
        self.assertLess(st["view"][1], 1.0, "%s: the bar has nothing to scroll" % label)
        if width_before is not None:
            self.assertEqual(st["viewport"], width_before, "%s: the pane changed its width" % label)
        # the longest text is whole in its column
        from tkinter import font as tkfont
        need = tkfont.nametofont("TkDefaultFont").measure(widest)
        self.assertGreaterEqual(int(tree.column("#0", "width")), need, "%s: the first column is cut" % label)
        # Shift + wheel
        hscroll._wheel(tree, NS(delta=-120))
        self.app.root.update_idletasks()
        self.assertGreater(tree.xview()[0], 0.0, "%s: shift + wheel did not scroll" % label)
        tree.xview_moveto(0.0)

    def check_table(self, label, table, widest_title=None):
        self.app.root.update_idletasks()
        w = int(table.body.winfo_width())
        total = sum(c.width for c in table.columns)
        say("%s: table bar %s, columns %d px in a %d px body, view %s" % (label, table.hsb.winfo_ismapped(), total, w,
                                                                       tuple(round(v, 2) for v in table.hsb.get())))
        self.assertTrue(table.hsb.winfo_ismapped(), "%s: the bar is not shown" % label)
        self.assertGreater(table.hsb.winfo_height(), 4)
        self.assertGreater(total, w, "%s: the columns are not wider than the pane" % label)
        self.assertLess(table.hsb.get()[1], 1.0)
        table._hwheel(NS(delta=-120)) if hasattr(table, "_hwheel") else None
        self.app.root.update_idletasks()

    # ------------------------------------------------------------------------------------------------ Registry
    def test_1_registry_sources_scroll_over_a_long_path(self):
        reg = self.show("registry")
        t = reg.sources
        before = t.winfo_width()
        reg._fill_sources([{"id": 9001, "path": LONG, "n_files": 12}, {"id": 9002, "path": "D:\\data\\short", "n_files": 3}])
        self.app.root.update_idletasks()
        self.assertEqual(len(LONG), 180)
        self.assertIn(LONG, reg.source_texts(), "the path is whole in the list")
        self.check_tree("Registry Sources", t, LONG, width_before=before)
        t.xview_moveto(1.0)
        self.app.root.update_idletasks()
        self.shot("left_registry_sources_scrolled", reg.cards["sources"])
        t.xview_moveto(0.0)
        self.assertEqual(self.app.errors, [])

    # ------------------------------------------------------------------------------------------------ Folders
    def test_2_folders_of_images_and_image_features(self):
        for tabname in ("images", "imgfeat"):
            tab = self.show(tabname)
            pane = tab.folders if hasattr(tab, "folders") else tab.pane
            t = pane.ftree
            ov = pane.overview
            self.assertIsNotNone(ov, tabname)
            before = t.winfo_width()
            long_ov = dict(ov)
            long_ov["folders"] = [dict(r) for r in ov["folders"]]
            long_ov["folders"][0]["label"] = LONG_NAME
            pane.overview_done(long_ov)
            self.app.root.update_idletasks()
            self.check_tree("%s Folders" % tabname, t, LONG_NAME, width_before=before)
            t.xview_moveto(1.0)
            self.app.root.update_idletasks()
            self.shot("left_%s_folders_scrolled" % tabname, pane.card)
            t.xview_moveto(0.0)
            pane.overview_done(ov)
        self.assertEqual(self.app.errors, [])

    # ------------------------------------------------------------------------------------------------ Feature lists
    def test_3_feature_lists_of_features_alignment_and_model(self):
        items = [("F%d" % i, "FEATURE_%d" % i, "G1") for i in range(30)] + [("long", LONG_NAME, "G2")]
        for tabname, attr in (("features", "flist"), ("alignment", "flist"), ("model", "pool_list")):
            tab = self.show(tabname)
            sl = getattr(tab, attr)
            before = sl.tree.winfo_width()
            sl.set_items(items, keep_state=False)
            self.app.root.update_idletasks()
            self.check_tree("%s %s" % (tabname, attr), sl.tree, ("%s  %s" % ("\u2610", LONG_NAME)) if sl.checkable else LONG_NAME,
                            width_before=before)
            sl.tree.xview_moveto(1.0)
            self.app.root.update_idletasks()
            self.shot("left_%s_list_scrolled" % tabname, sl)
            sl.tree.xview_moveto(0.0)
        self.assertEqual(self.app.errors, [])

    # ------------------------------------------------------------------------------------------------ Model: Training dies
    def test_4_model_training_dies_names_are_whole(self):
        tab = self.show("model")
        tab.act_show_training_wafers(True)
        self.app.root.update_idletasks()
        t = tab.train_tree
        before = t.winfo_width()
        facts = dict(tab.facts or {})
        facts["per_wafer"] = [{"wafer": ("LOT07", "W01"), "source": LONG_NAME, "dies_tem": 4, "aligned": True,
                               "rows_die": 40, "rows_str": 80},
                              {"wafer": ("LOT07", "W02"), "source": "short.csv", "dies_tem": 3, "aligned": True,
                               "rows_die": 30, "rows_str": 60}]
        tab.facts = facts
        tab._fill_train()
        self.app.root.update_idletasks()
        from semlab.ui.widgets import hscroll
        st = hscroll.bar_state(t)
        say("Model Training dies: bar %s, columns %d px in a %d px viewport" % (st["mapped"], st["total"], st["viewport"]))
        self.assertTrue(st["mapped"])
        self.assertEqual(st["viewport"], before)
        self.assertEqual(str(t.set("0", "csv")), LONG_NAME, "the csv name is whole")
        self.assertGreater(int(t.column("csv", "width")), 800)
        self.assertGreater(st["total"], st["viewport"])
        self.assertLess(st["view"][1], 1.0)
        t.xview_moveto(1.0)
        self.app.root.update_idletasks()
        self.shot("left_model_training_dies_scrolled", t.master)
        t.xview_moveto(0.0)
        self.assertEqual(self.app.errors, [])

    # ------------------------------------------------------------------------------------------------ Models and recipes
    def test_5_models_list_and_recipes_table(self):
        from unittest import mock
        tab = self.show("models")
        rows = [{"name": LONG_NAME, "shown": 1, "stage": "draft", "rmse": 0.123456},
                {"name": "short", "shown": 2, "stage": "draft", "rmse": 0.2}]
        with mock.patch.object(tab, "_read"):
            tab._listed(rows)
        self.app.root.update_idletasks()
        self.check_table("Models list", tab.list_table)
        self.assertGreater(tab.list_table.columns[0].width, 800)
        self.shot("left_models_list", tab.cards["list"])
        # a short list keeps the columns it was built with (nothing moves for a short name)
        with mock.patch.object(tab, "_read"):
            tab._listed([{"name": "a", "shown": 1, "stage": "draft", "rmse": 0.2}])
        self.assertGreaterEqual(tab.list_table.columns[0].width, 40)
        self.assertEqual(self.app.errors, [])

    def test_6_recipes_table_of_the_recipe_step(self):
        from unittest import mock
        tab = self.show("imgfeat")
        self.assertTrue(tab.act_step("recipe"))
        self.assertTrue(self.app.wait_idle(120))
        rec = tab.recipe
        rows = [{"name": LONG_NAME, "at": "2026-12-21T10:00", "from": "LOT10_W01", "digest": "abcdef0123456789",
                 "n_uses": 1, "n_tables": 2}]
        with mock.patch.object(rec, "_ask_detail"), mock.patch.object(rec, "_enable"):
            rec._recipes_done(rows)
        self.app.root.update_idletasks()
        self.check_table("Recipes", rec.table)
        self.assertGreater(rec.table.columns[0].width, 800)
        self.shot("left_recipes_table", rec.list_card)
        self.assertEqual(self.app.errors, [])


if __name__ == "__main__":
    unittest.main()
