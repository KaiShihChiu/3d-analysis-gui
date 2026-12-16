"""Acceptance D, a collection of two layouts (qa E-393 / E-407; contracts.md 1.3 "Csv of different layouts in one
collection", 1.5 "Layouts that differ, and merged positions"), at package level on the `real` preset.

real's sem/ (30 x 20, LOT03_W01 28 x 20) and line/ (1 x 600) measure the same feature names on different layouts.
Stacked in one collection they pool into a grid none of them has; the search found a fit there with no word (qa's
mix probe, E-393). As built: the collection's facts warn with features.LAYOUTS_DIFFER naming the csv of each
layout (from truth.json's grids), group A's notes carry the same note, the search on the facts' points gives no
candidate and the note as its message, and the search on points given without facts still runs but says that the
grid merges positions. sem/ alone says nothing and finds truth's grid_row alignment (Row 7 forward +2).
The window side (the Alignment tab showing the note) is builder-ui's; not here."""
import os
import shutil
import unittest

from tests.e2e import _support as S

DATA = "semlab.data"
NAMES = ("ALL_SEM", "Workspace", "add_local_coords", "feature_points", "load_tem_csv", "position_grid",
         "search_alignment", "sniff_tem_csv")
MAIN = "GLR_FSW_L0"
CA = "LE500"


def _layout_parts(note, marker):
    """{(rows, cols): set of csv names} read off the note's "<names> read(s) R x C; ..." parts."""
    body = note.split(marker, 1)[1].lstrip(": ").split(". Together", 1)[0]
    out = {}
    for part in body.split("; "):
        names, _, shape = part.rpartition(" read")
        shape = shape.lstrip("s ").split(" x ")
        out[(int(shape[0]), int(shape[1]))] = set(names.split(", "))
    return out


class _Collection(object):
    """One workspace with the given subfolders of `real` registered, ALL_SEM's facts, grid_row as TEM, and the
    two searches: on the facts' points (the Alignment tab's path) and on a plain position_grid of every row."""

    def __init__(self, data, root, subs):
        self.tmp = S.tmpdir("semlab-layouts-")
        ws = self.ws = data.Workspace(os.path.join(self.tmp, "ws"))
        for s in subs:
            ws.scan_source(ws.add_source(os.path.join(root, s)))
        p = os.path.join(root, "tem", "grid_row.csv")
        tem = data.load_tem_csv(p, data.sniff_tem_csv(p).mapping)
        self.tem = ws.tem_for(ws.create_tem_dataset("grid_row", tem, tem.attrs["structures"]))
        self.facts = ws.collection_facts(data.ALL_SEM, carearea=CA)
        few = ws.load_sem_collection(data.ALL_SEM, carearea=CA, features="union", dies=self.tem, facts=self.facts)
        pts, self.facts_grid = self.facts.feature_grid(few.df, MAIN)
        self.facts_search = data.search_alignment(pts, self.tem, self.facts_grid, MAIN)
        t = ws.load_sem_collection(data.ALL_SEM, carearea=CA)
        df, _ = data.add_local_coords(t.df)
        pts, self.plain_grid = data.position_grid(data.feature_points(df, MAIN))
        self.plain_search = data.search_alignment(pts, self.tem, self.plain_grid, MAIN)

    def group_a(self):
        return [g for g in self.facts.groups if MAIN in g.features][0]

    def close(self):
        self.ws.close()
        shutil.rmtree(self.tmp, ignore_errors=True)


class TwoLayoutsTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.data = S.need(DATA, *NAMES)
        feats = S.need(DATA + ".features", "LAYOUTS_DIFFER", "is_layout_note")
        cls.marker, cls.is_note = feats.LAYOUTS_DIFFER, staticmethod(feats.is_layout_note)
        S.need_call(cls.data.Workspace, "collection_facts")
        cls.root, cls.truth = S.fixture("real")
        cls.mixed = _Collection(cls.data, cls.root, ("sem", "line"))
        cls.one = _Collection(cls.data, cls.root, ("sem",))

    @classmethod
    def tearDownClass(cls):
        for name in ("mixed", "one"):
            if hasattr(cls, name):
                getattr(cls, name).close()

    def _truth_layouts(self):
        want = {}
        for rel, info in self.truth["sem_files"].items():
            want.setdefault(tuple(info["grids"]["A"]), set()).add(os.path.splitext(os.path.basename(rel))[0])
        return want

    def test_D_layouts_the_note_names_both_layouts_csv(self):
        c = self.mixed
        notes = [w for w in c.facts.warnings if self.is_note(w)]
        self.assertEqual(len(notes), 1, c.facts.warnings)
        note = notes[0]
        print("\n  [layouts] %s" % note, end="")
        want = self._truth_layouts()
        self.assertEqual(want, {(30, 20): {"LOT01_W01", "LOT01_W02", "LOT02_W01", "LOT02_W02"},
                                (1, 600): {"LOT04_W01", "LOT04_W02"}, (28, 20): {"LOT03_W01"}})
        self.assertEqual(_layout_parts(note, self.marker), want)            # every csv, under its own grid
        self.assertIn("one grid of %d x %d" % (c.facts_grid.n_rows, c.facts_grid.n_cols), note)
        self.assertNotIn((c.facts_grid.n_rows, c.facts_grid.n_cols), want)  # a grid none of them has
        self.assertEqual([n for n in c.group_a().notes if self.is_note(n)], [note])
        self.assertEqual(c.facts.layout_note(feature=MAIN), note)

    def test_D_layouts_no_candidate_on_the_facts_path(self):
        c = self.mixed
        self.assertIsNone(c.facts_search.best)
        self.assertEqual(c.facts_search.candidates, [])
        self.assertTrue(any(self.is_note(m) for m in c.facts_search.messages), c.facts_search.messages)
        # points without the facts: the search runs on the stack's grid and says it merges positions
        self.assertIsNotNone(c.plain_search.best)
        merged = [m for m in c.plain_search.messages if "merges positions" in m]
        self.assertTrue(merged, c.plain_search.messages)
        print("\n  [layouts] without facts: grid %d x %d, best %s; %s" % (
            c.plain_grid.n_rows, c.plain_grid.n_cols, c.plain_search.best.spec.label(), merged[0][:70]), end="")

    def test_D_layouts_sem_alone_says_nothing_and_finds_row_7(self):
        c = self.one
        exp = self.truth["tem_files"]["grid_row"]["expected"]
        self.assertEqual((exp["axis"], exp["index"], exp["reverse"], exp["offset"]), ("row", 7, False, 2))
        self.assertFalse(any(self.is_note(w) for w in c.facts.warnings), c.facts.warnings)
        self.assertFalse(any(self.is_note(n) for g in c.facts.groups for n in g.notes))
        self.assertEqual(c.facts.layout_note(feature=MAIN), "")
        self.assertEqual((c.facts_grid.n_rows, c.facts_grid.n_cols), (30, 20))
        for path, res in (("facts", c.facts_search), ("plain", c.plain_search)):
            with self.subTest(path=path):
                s = res.best.spec
                self.assertEqual((s.kind, s.axis, s.index, s.reverse, s.offset),
                                 (exp["kind"], exp["axis"], exp["index"], exp["reverse"], exp["offset"]))
                self.assertFalse(any("merges positions" in m for m in res.messages), res.messages)
                print("\n  [layouts] sem/ alone, %s: %s R2 %.4f" % (path, s.label(), res.best.r2), end="")


if __name__ == "__main__":
    unittest.main()
