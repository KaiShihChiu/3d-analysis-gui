"""W6-data-sample part 3: a collection whose csv read different grids says so and gives no alignment on their stack.

sample_data's sem/ (30 x 20 grid csv, LOT03_W01 28 x 20) with line/ (1 x 600) under the same feature names stack
into one grid of 31 x 2 that no csv has; the search found Column 0 reversed +4 there (qa's mix probe) with no word.
Now group A's notes and the collection's facts warnings name the csv of each grid, the search on the facts' points
refuses with that note, and the search on points given without facts says that the grid merges positions. sem/
alone says nothing new and finds Row 7 forward +2 as before."""
import os
import shutil
import tempfile
import unittest

from semlab.data import (ALL_SEM, Workspace, add_local_coords, feature_points, load_tem_csv, location_groups,
                         position_grid, search_alignment, sniff_tem_csv)
from semlab.data.features import LAYOUTS_DIFFER, is_layout_note

SAMPLE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "sample_data")
MAIN = "GLR_FSW_L0"
CA = "LE500"
GRID_CSV = ["LOT01_W01", "LOT01_W02", "LOT02_W01", "LOT02_W02"]
LINE_CSV = ["LOT04_W01", "LOT04_W02"]


class _Collection(object):
    def __init__(self, subs):
        self.tmp = tempfile.mkdtemp(prefix="semlab_layouts_")
        ws = self.ws = Workspace(os.path.join(self.tmp, "ws"))
        for s in subs:
            ws.scan_source(ws.add_source(os.path.join(SAMPLE, s)))
        p = os.path.join(SAMPLE, "tem", "grid_row.csv")
        tem = load_tem_csv(p, sniff_tem_csv(p).mapping)
        self.tem = ws.tem_for(ws.create_tem_dataset("grid_row", tem, tem.attrs["structures"]))
        self.facts = ws.collection_facts(ALL_SEM, carearea=CA)
        few = ws.load_sem_collection(ALL_SEM, carearea=CA, features="union", dies=self.tem, facts=self.facts)
        pts, grid = self.facts.feature_grid(few.df, MAIN)
        self.facts_grid = grid
        self.facts_search = search_alignment(pts, self.tem, grid, MAIN)
        t = ws.load_sem_collection(ALL_SEM, carearea=CA)
        df, _ = add_local_coords(t.df)
        self.groups = location_groups(df, t.features)
        pts, self.plain_grid = position_grid(feature_points(df, MAIN))
        self.plain_search = search_alignment(pts, self.tem, self.plain_grid, MAIN)

    def close(self):
        self.ws.close()
        shutil.rmtree(self.tmp, ignore_errors=True)


class TwoLayoutsTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.mixed = _Collection(("sem", "line"))
        cls.one = _Collection(("sem",))

    @classmethod
    def tearDownClass(cls):
        cls.mixed.close()
        cls.one.close()

    def test_the_note_names_the_csv_of_each_grid(self):
        c = self.mixed
        self.assertEqual(len(c.tem[["LOTID", "WAFERID", "XINDEX", "YINDEX"]].drop_duplicates()), 24)
        notes = [w for w in c.facts.warnings if is_layout_note(w)]
        self.assertEqual(len(notes), 1, c.facts.warnings)
        note = notes[0]
        self.assertIn(LAYOUTS_DIFFER, note)
        self.assertIn("%s read 30 x 20" % ", ".join(GRID_CSV), note)
        self.assertIn("%s read 1 x 600" % ", ".join(LINE_CSV), note)
        self.assertIn("LOT03_W01 reads 28 x 20", note)
        self.assertIn("one grid of %d x %d" % (c.facts_grid.n_rows, c.facts_grid.n_cols), note)
        self.assertTrue(note.startswith("GLR_FSW_L0, GLR_BSW_L0, GLR_TCD_L0"), note)
        a = [g for g in c.groups if MAIN in g.features][0]
        self.assertEqual([n for n in a.notes if is_layout_note(n)], [note])     # the stack's groups say it too
        others = [g for g in c.groups if MAIN not in g.features]
        self.assertTrue(others and not any(is_layout_note(n) for g in others for n in g.notes))
        print("\n[layouts] %s" % note, end="")

    def test_the_search_refuses_on_the_facts_and_warns_without_them(self):
        c = self.mixed
        self.assertIsNone(c.facts_search.best)
        self.assertEqual(c.facts_search.candidates, [])
        self.assertTrue(any(is_layout_note(m) for m in c.facts_search.messages), c.facts_search.messages)
        # points given without the collection's facts: the search runs, and says the grid merges positions
        self.assertIsNotNone(c.plain_search.best)
        self.assertTrue(any("merges positions" in m for m in c.plain_search.messages), c.plain_search.messages)
        print("\n[layouts] without facts: grid %d x %d, best %s, said: %s" % (
            c.plain_grid.n_rows, c.plain_grid.n_cols, c.plain_search.best.spec.label(),
            [m for m in c.plain_search.messages if "merges" in m][0][:60]), end="")

    def test_one_layout_says_nothing_new(self):
        c = self.one
        self.assertFalse(any(is_layout_note(w) for w in c.facts.warnings), c.facts.warnings)
        self.assertFalse(any(is_layout_note(n) for g in c.groups for n in g.notes))
        for res in (c.facts_search, c.plain_search):
            s = res.best.spec
            self.assertEqual((s.kind, s.axis, s.index, s.reverse, s.offset), ("series", "row", 7, False, 2))
            self.assertFalse(any("merges positions" in m for m in res.messages), res.messages)
        self.assertEqual((c.facts_grid.n_rows, c.facts_grid.n_cols), (30, 20))


if __name__ == "__main__":
    unittest.main()
