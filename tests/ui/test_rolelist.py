"""W5-ui-registry (D-44): the role list of the Registry details as a widget, the collection lines and the
per-member change as functions, and the middle cut of a path cell. No App: a background root (D-18)."""
import time
import unittest

from semlab.ui.tabs.registry import MemberRoles, collection_lines, member_change
from semlab.ui.widgets.rolelist import MIXED, RoleList, count_words
from semlab.ui.widgets.virtualtable import VirtualTable

KEYS = [("WAFERXREL", "X position"), ("WAFERYREL", "Y position"), ("XINDEX", "Die X"), ("YINDEX", "Die Y"),
        ("LOTID", "Lot"), ("WAFERID", "Wafer"), ("SITE", "Site")]


def member(name, feats, meta=(), extra_keys=None):
    keys = list(KEYS) if extra_keys is None else list(extra_keys)
    cols = [c for c, _ in keys] + list(feats) + list(meta)
    role_of = dict(keys)
    role_of.update((f, "Feature") for f in feats)
    role_of.update((m, "Metadata") for m in meta)
    return MemberRoles(None, name, cols, role_of, dict((c, c) for c in cols))


class FitTest(unittest.TestCase):
    def test_a_path_is_cut_in_its_middle_and_keeps_the_drive_and_the_last_folders(self):
        p = "C:\\Users\\someone\\data\\projects\\lot_a\\sem\\run_2026\\copy_b"
        s = VirtualTable._fit(p, 12 + 30 * 7, 7.0, "middle")
        self.assertEqual(len(s), 30)
        self.assertTrue(s.startswith("C:\\Users"), s)
        self.assertTrue(s.endswith("run_2026\\copy_b"), s)
        self.assertIn("…", s)
        self.assertEqual(VirtualTable._fit(p, 12 + 30 * 7, 7.0), p[:29] + "…")
        self.assertEqual(VirtualTable._fit("short", 400, 7.0, "middle"), "short")


class CollectionLinesTest(unittest.TestCase):
    def test_one_line_per_column_with_its_count_and_mixed_roles_named_in_the_tip(self):
        a = member("A", ["F1", "F2"], meta=["NOTE"])
        b = member("B", ["F1"], meta=["F2"])
        c = member("C", ["F1", "F3"])
        lines = dict((d["column"], d) for d in collection_lines([(1, a), (2, b), (3, c)]))
        self.assertEqual(lines["F1"]["members"], "3 of 3")
        self.assertEqual(lines["F1"]["role"], "Feature")
        self.assertEqual(lines["F2"]["role"], MIXED)
        self.assertIn("Feature in 1 (A)", lines["F2"]["tip"])
        self.assertIn("Metadata in 1 (B)", lines["F2"]["tip"])
        self.assertIn("not in C", lines["F2"]["tip"])
        self.assertEqual(lines["F3"]["members"], "1 of 3")
        self.assertEqual(lines["XINDEX"]["role"], "Die X")

    def test_a_member_that_would_lose_a_required_role_is_left_as_it_was_and_says_why(self):
        a = member("A", ["F1"])
        # B holds Die X on SITE, and XINDEX is metadata there
        b = member("B", ["F1"], meta=["XINDEX"], extra_keys=[("WAFERXREL", "X position"), ("WAFERYREL", "Y position"),
                                                             ("SITE", "Die X"), ("YINDEX", "Die Y")])
        got_a, why_a = member_change(a, [("XINDEX", "Feature")])
        self.assertIsNone(got_a)
        self.assertEqual(why_a, "it would have no Die X column")
        got_b, why_b = member_change(b, [("XINDEX", "Feature")])
        self.assertEqual(why_b, "")
        self.assertEqual(got_b["XINDEX"], "Feature")
        self.assertEqual(got_b["SITE"], "Die X")
        # nothing changes in a member without the column, or with the role already
        self.assertEqual(member_change(a, [("NOPE", "Feature")]), (None, ""))
        self.assertEqual(member_change(a, [("F1", "Feature")]), (None, ""))
        # a key role moves: the column that held it becomes Metadata
        got, why = member_change(a, [("SITE", "Die X"), ("XINDEX", "Metadata")])
        self.assertEqual((got["SITE"], got["XINDEX"], why), ("Die X", "Metadata", ""))

    def test_count_words(self):
        self.assertEqual(count_words(["Feature", "Feature", "Metadata", "Die X", "Ignore"]),
                         "2 features, 1 metadata, 1 ignored, 1 key column")
        self.assertEqual(count_words(["Feature", MIXED], members=True),
                         "1 feature, 0 metadata, 0 ignored, 0 key columns, 1 mixed")


class RoleListTest(unittest.TestCase):
    def setUp(self):
        from tests.ui.helpers import background_root
        self.root = background_root("900x500")
        self.changes = []
        self.rl = RoleList(self.root, post=False, on_change=lambda: self.changes.append(1))
        self.rl.pack(fill="both", expand=True)
        lines = [{"column": c, "role": r} for c, r in KEYS]
        lines += [{"column": "F%03d" % i, "role": "Feature"} for i in range(393)]
        self.rl.set_lines(lines)
        self.root.update()

    def tearDown(self):
        self.rl.destroy()
        self.root.destroy()

    def test_several_lines_take_one_role_and_are_marked_until_revert(self):
        rl = self.rl
        self.assertEqual(len(rl.lines), 400)
        self.assertEqual(rl.count_text(), "393 features, 0 metadata, 0 ignored, 7 key columns")
        rl.table.select([10, 11, 12])
        rl._key_role("m")                       # M on the selected lines
        st = rl.page_state()
        self.assertEqual(st["changed"], 3)
        self.assertEqual([d["role"] for d in st["lines"][10:13]], ["Metadata"] * 3)
        self.assertEqual(st["lines"][10]["note"], "was Feature")
        self.assertEqual(st["selected"], ["F003", "F004", "F005"])     # the selection stays
        self.assertIn("(3 changed, not applied)", st["counts"])
        rl._key_role("i")
        self.assertEqual([d["role"] for d in rl.page_state()["lines"][10:13]], ["Ignore"] * 3)
        rl.revert()
        st = rl.page_state()
        self.assertEqual(st["changed"], 0)
        self.assertEqual(st["lines"][10]["note"], "")

    def test_a_key_role_moves_and_the_line_that_lost_it_says_so(self):
        rl = self.rl
        rl.pick_columns(["SITE", "F000"], "Die X")      # a key role goes to the first line only
        st = dict((d["column"], d) for d in rl.page_state()["lines"])
        self.assertEqual(st["SITE"]["role"], "Die X")
        self.assertEqual(st["F000"]["role"], "Feature")
        self.assertEqual(st["XINDEX"]["role"], "Metadata")
        self.assertEqual(st["XINDEX"]["note"], "was Die X; Die X moved to SITE")
        self.assertEqual(rl.missing(), [])
        rl.pick_columns(["SITE"], "Feature")
        self.assertEqual(rl.missing(), ["Die X"])
        rl.pick_columns(["XINDEX"], "Die X")             # set back: those lines say nothing more
        st = dict((d["column"], d) for d in rl.page_state()["lines"])
        self.assertEqual((st["XINDEX"]["note"], st["XINDEX"]["changed"]), ("", False))
        self.assertTrue(st["SITE"]["changed"])

    def test_the_drop_down_opens_in_place_over_the_role_cell(self):
        rl = self.rl
        rl.table.select([20, 21])
        k = 21
        self.assertTrue(rl.open_picker(k))
        self.root.update()
        st = rl.page_state()
        self.assertEqual(st["picker"], "F014")
        x, y, w, h = rl.table.cell_box(k, rl.role_j)
        cb = rl.picker
        self.assertEqual((int(cb.place_info()["x"]), int(cb.place_info()["y"])), (x, y))
        self.assertEqual(str(cb.winfo_parent()), str(rl.table.body))
        rl.pick_in_picker("Metadata")                    # goes to both selected lines
        self.assertIsNone(rl.page_state()["picker"])
        self.assertEqual([d["role"] for d in rl.page_state()["lines"][20:22]], ["Metadata", "Metadata"])
        # a click on the role cell of a line outside the selection selects it alone and opens there
        self.assertTrue(rl._cell_clicked(30, rl.role_j, None))
        self.assertEqual(rl.page_state()["selected"], ["F023"])
        self.assertEqual(rl.page_state()["picker"], "F023")
        self.assertFalse(rl._cell_clicked(30, 0, None))  # the column name: an ordinary click
        self.assertIsNone(rl.page_state()["picker"])

    def test_400_columns_scroll_as_20_do_and_filter(self):
        rl = self.rl
        t = rl.table
        times = []
        for k in range(120):
            t.yview("moveto", (k * 37 % 100) / 100.0)
            times.append(t.repaint())
        times.sort()
        p95 = times[int(len(times) * 0.95)]
        print("\n[RoleList 400 columns] repaint p95=%.2f ms max=%.2f ms" % (p95, times[-1]))
        self.assertLess(p95, 20.0)
        t.set_filter("F01")
        self.assertEqual(t.view_len(), 10)              # F010 to F019
        rl.pick([t.view_row(0)], "Ignore")
        self.assertEqual(rl.lines[t.view_row(0)]["role"], "Ignore")
        t.set_filter("")
        self.assertEqual(t.view_len(), 400)


if __name__ == "__main__":
    unittest.main()
