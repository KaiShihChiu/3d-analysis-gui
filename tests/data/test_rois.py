"""W10-data-rois (D-57, the owner's third round, E-544): the two placing ROIs kept per csv and care area, shared between
csv, proposed and stale-making. Qa's preset `fsw`: three csv (LOT10_W01..W03), images 1381 x 831, care area LE500."""
import os
import shutil
import sqlite3
import tempfile
import unittest

import numpy as np
import pandas as pd

from semlab.data import DataError, Workspace, WorkspaceError
from tests.data import synth
from tests.data import test_lines_points as L
from tests.data.test_pos_features import _roiset

CA = L.CA
SIZE = (1381, 831)
RX = (40, 30, 1300, 790)
RY = (200, 30, 1100, 790)
RX2 = (60, 40, 1200, 700)
RY2 = (220, 50, 1000, 700)
NAMES = ["LOT10_W01", "LOT10_W02", "LOT10_W03"]


class _Three(L._Fsw):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        ds = cls.ws.sem_datasets()
        ids = dict(zip(ds["name"], ds["id"]))
        cls.ids = {n: int(ids[n]) for n in NAMES}
        for i in cls.ids.values():
            cls.ws.summarise_sem(i)

    def setUp(self):
        super().setUp()
        for i in self.ids.values():
            self.ws.clear_rois(i, CA)


class StoreTest(_Three):
    def test_set_read_clear(self):
        """Set, read, replaced not added, the whole image for a projection without a ROI, clear; the size defaults to
        the csv's images (1381 x 831)."""
        ws, d = self.ws, self.did
        self.assertIsNone(ws.rois(d, CA))
        rec = ws.set_rois(d, CA, RX, RY, made_by="the Place page")
        self.assertEqual((rec.roi_x, rec.roi_y, rec.image_size, rec.carearea, rec.made_by, rec.taken_from),
                         (RX, RY, SIZE, CA, "the Place page", ""))
        self.assertTrue(rec.set_at)
        self.assertIn("1381 x 831", rec.words)
        rec2 = ws.set_rois(d, None, None, RY2, image_size=SIZE)                  # None: the only care area
        self.assertEqual((rec2.roi_x, rec2.roi_y), (None, RY2))
        self.assertIn("the whole image", rec2.words)
        self.assertEqual(ws.rois(d).pair(), (None, RY2))
        self.assertTrue(ws.clear_rois(d, CA))
        self.assertFalse(ws.clear_rois(d, CA))
        self.assertIsNone(ws.rois(d, CA))

    def test_bad_rois_are_refused(self):
        ws, d = self.ws, self.did
        for bad in ((10, 10, 10, 50), (50, 10, 40, 50), (-1, 0, 100, 100), (0, 0, 1382, 100), (0, 0, 100, 832),
                    (0, 0, 100.5, 100), (0, 0, 100), "abcd"):
            with self.assertRaises(DataError, msg=str(bad)):
                ws.set_rois(d, CA, bad, RY)
            with self.assertRaises(DataError, msg=str(bad)):
                ws.set_rois(d, CA, RX, bad)
        with self.assertRaises(DataError):
            ws.set_rois(d, CA, RX, RY, image_size=(0, 100))
        self.assertIsNone(ws.rois(d, CA))

    def test_set_close_reopen_and_copy_to_the_other_two(self):
        """The done-when: set, close, reopen gives the same two ROIs; a copy to the other two csv reads equal there
        (also after a reopen), each remembers whose it is; the source is left out of a copy to itself."""
        ws = self.ws
        a, b, c = (self.ids[n] for n in NAMES)
        was = ws.set_rois(a, CA, RX, RY, made_by="test")
        ws.close()
        type(self).ws = Workspace(self.path)
        ws = self.ws
        now = ws.rois(a, CA)
        self.assertEqual((now.roi_x, now.roi_y, now.image_size, now.set_at, now.made_by),
                         (RX, RY, SIZE, was.set_at, "test"))
        got = ws.copy_rois(a, CA, [NAMES[1], c, NAMES[0]])
        self.assertEqual([r.dataset_id for r in got], [b, c])
        for i in (b, c):
            r = ws.rois(i, CA)
            self.assertEqual((r.pair(), r.image_size, r.taken_from), ((RX, RY), SIZE, NAMES[0]), i)
            self.assertIn("taken from csv " + NAMES[0], r.words)
        ws.close()
        type(self).ws = Workspace(self.path)
        ws = self.ws
        for i in (a, b, c):
            self.assertEqual(ws.rois(i, CA).pair(), (RX, RY))
        print("\n[W10 rois] set, closed, reopened and copied to 2 csv: equal on all three (%s)" % ws.rois(c, CA).words)

    def test_copy_is_refused_whole(self):
        ws = self.ws
        a, b = self.ids[NAMES[0]], self.ids[NAMES[1]]
        with self.assertRaises(WorkspaceError):
            ws.copy_rois(a, CA, [NAMES[1]])                  # none kept here
        ws.set_rois(a, CA, RX, RY)
        with self.assertRaises(WorkspaceError):
            ws.copy_rois(a, CA, [NAMES[1], "no such csv"])
        with self.assertRaises(WorkspaceError):
            ws.copy_rois(a, CA, [NAMES[1]], to_carearea="LE999")
        self.assertIsNone(ws.rois(b, CA))                    # nothing written by the refused calls

    def test_a_copy_to_images_of_another_size_says_so(self):
        """The ROIs keep the size they were drawn on; the words of a copy tell the target's images are another size."""
        ws = self.ws
        a, b = self.ids[NAMES[0]], self.ids[NAMES[1]]
        ws.set_rois(a, CA, (10, 10, 900, 600), None, image_size=(1000, 700))
        r = ws.copy_rois(a, CA, [b])[0]
        self.assertEqual(r.image_size, (1000, 700))
        self.assertIn("1381 x 831, not the 1000 x 700", r.words)


class ProposalTest(_Three):
    def test_a_csv_with_none_is_proposed_anothers_by_name_and_takes_it_on_a_call(self):
        ws = self.ws
        a, b, c = (self.ids[n] for n in NAMES)
        p = ws.propose_rois(b, CA)
        self.assertEqual((p.state, p.proposed, p.record), ("none", False, None))
        ws.set_rois(a, CA, RX, RY, made_by="test")
        p = ws.propose_rois(b, CA)
        self.assertEqual((p.state, p.proposed, p.from_name, p.from_dataset_id), ("proposed", True, NAMES[0], a))
        self.assertEqual(p.record.pair(), (RX, RY))
        self.assertIn(NAMES[0], p.words)
        self.assertIn("not kept for this csv until taken", p.words)
        self.assertIsNone(ws.rois(b, CA))                    # a proposal is not stored
        self.assertIsNone(ws.rois(b, CA))
        t = ws.take_rois(b, CA, made_by="the Place page")
        self.assertEqual((t.pair(), t.taken_from, t.image_size, t.made_by), ((RX, RY), NAMES[0], SIZE, "the Place page"))
        self.assertEqual(ws.rois(b, CA).pair(), (RX, RY))
        own = ws.propose_rois(b, CA)                         # it has its own now: nothing proposed
        self.assertEqual((own.state, own.proposed, own.from_name), ("own", False, ""))
        with self.assertRaises(WorkspaceError):
            ws.take_rois(b, CA)
        # the newest of several is proposed
        ws.set_rois(c, CA, RX2, RY2)
        ws.clear_rois(b, CA)
        p = ws.propose_rois(b, CA)
        self.assertEqual((p.from_name, p.record.pair()), (NAMES[2], (RX2, RY2)))
        ws.set_rois(a, CA, RX, RY)                           # now csv 1's is the newest
        self.assertEqual(ws.propose_rois(b, CA).from_name, NAMES[0])
        # the csv that holds the ROIs is not proposed its own (it has them) and another csv's care area is not mixed in
        self.assertEqual(ws.propose_rois(a, CA).state, "own")
        print("\n[W10 rois] proposal: %s" % ws.propose_rois(b, CA).words)

    def test_images_of_another_size_are_proposed_nothing_and_the_words_say_so(self):
        ws = self.ws
        a, b = self.ids[NAMES[0]], self.ids[NAMES[1]]
        ws.set_rois(a, CA, (10, 10, 900, 600), (10, 10, 900, 600), image_size=(1000, 700))
        p = ws.propose_rois(b, CA)                           # b's images are 1381 x 831
        self.assertEqual((p.state, p.proposed, p.record, p.from_name), ("other size", False, None, ""))
        self.assertEqual(p.others, [(NAMES[0], (1000, 700))])
        self.assertIn("1381 x 831", p.words)
        self.assertIn("1000 x 700", p.words)
        self.assertIn("another size", p.words)
        with self.assertRaises(WorkspaceError) as cm:
            ws.take_rois(b, CA)
        self.assertIn("another size", str(cm.exception))
        self.assertIsNone(ws.rois(b, CA))
        # a csv whose images are 1000 x 700 is proposed them, 1381 x 831 ones are not (the size read or given)
        q = ws.propose_rois(b, CA, image_size=(1000, 700))
        self.assertEqual((q.state, q.from_name), ("proposed", NAMES[0]))
        self.assertEqual(ws.take_rois(b, CA, image_size=(1000, 700)).image_size, (1000, 700))
        print("\n[W10 rois] another size: %s" % p.words)

    def test_the_other_size_wins_nothing_over_a_same_size_one(self):
        """With both on file, the newest of the SAME size is proposed, not a newer one of another size."""
        ws = self.ws
        a, b, c = (self.ids[n] for n in NAMES)
        ws.set_rois(a, CA, RX, RY)
        ws.set_rois(c, CA, (10, 10, 900, 600), None, image_size=(1000, 700))
        p = ws.propose_rois(b, CA)
        self.assertEqual((p.state, p.from_name), ("proposed", NAMES[0]))


class StaleTest(_Three):
    def test_a_change_makes_what_was_read_with_it_stale_with_words(self):
        """Refined points of the kind lines and the image features read at them: stale when a ROI is changed or cleared,
        said; hold again when the same ROIs are put back; a grid set is not touched; a set found with none drawn goes
        stale when one is."""
        ws, d = self.ws, self.did
        ws.set_rois(d, CA, RX, RY)
        ws.set_refined(d, CA, self.result())
        rs = _roiset()
        ws.set_roi_set(CA, rs)
        keys = np.array(self.e["sites"]["1"]["srcrow"], dtype=np.int64)
        name = "IMG_internal_core_mean"
        table = pd.DataFrame({"SRCROW": keys, "SITE": 1, name: np.linspace(0.0, 1.0, len(keys))})
        sig = {"roiset_digest": rs.digest(), "channels": [L.CHANNEL], "norm": "raw"}
        self.assertTrue(ws.set_position_features(d, CA, table, signature=sig, refined=True, made_by="test"))
        self.assertEqual(ws.refined_points(d, CA).stale, "")
        self.assertIn(name, ws.load_sem(d).features)
        sig0 = ws._refined_used(d)[0]
        ws.set_rois(d, CA, RX2, RY)                                        # the x projection's ROI moves
        rp = ws.refined_points(d, CA)
        self.assertIn("the placing ROIs of care area %s changed after the points were found" % CA, rp.stale)
        self.assertIn("x projection (40, 30, 1300, 790), now (60, 40, 1200, 700)", rp.stale)
        self.assertNotIn("y projection", rp.stale)
        self.assertNotEqual(ws._refined_used(d)[0], sig0)                  # the table key moves with it
        t = ws.position_features(d, CA)
        self.assertFalse(t)
        self.assertIn("placing ROIs", t.stale)
        self.assertNotIn(name, ws.load_sem(d).features)
        ws.set_rois(d, CA, RX, RY)                                         # put back: everything holds again
        self.assertEqual(ws.refined_points(d, CA).stale, "")
        self.assertTrue(ws.position_features(d, CA), ws.position_features(d, CA).stale)
        self.assertIn(name, ws.load_sem(d).features)
        self.assertEqual(ws._refined_used(d)[0], sig0)
        self.assertTrue(ws.clear_rois(d, CA))                              # cleared: stale, said
        self.assertIn("now the whole image", ws.refined_points(d, CA).stale)
        ws.set_rois(d, CA, RX, RY)
        # a set found with none kept (the whole image) goes stale when one is drawn, and the job's own ROIs win
        ws.clear_rois(d, CA)
        ws.set_refined(d, CA, self.result())
        self.assertEqual(ws.refined_points(d, CA).stale, "")
        ws.set_rois(d, CA, RX, None)
        self.assertIn("x projection the whole image, now (40, 30, 1300, 790)", ws.refined_points(d, CA).stale)
        res = self.result(as_mapping=True)
        res["lines"] = dict(res["lines"], roi_x=list(RX), roi_y=None)       # the job says what it read with
        ws.set_refined(d, CA, res)
        self.assertEqual(ws.refined_points(d, CA).stale, "")
        ws.set_rois(d, CA, RX, RY)
        self.assertIn("y projection the whole image, now (200, 30, 1100, 790)", ws.refined_points(d, CA).stale)
        # a set of the kind grid does not read ROIs
        ws.set_refined(d, CA, L._grid(self.e, self.matrix))
        ws.set_rois(d, CA, RX2, RY2)
        self.assertEqual(ws.refined_points(d, CA).stale, "")
        print("\n[W10 rois] stale: %s" % ("the placing ROIs of care area %s changed ..." % CA))

    def test_copy_and_take_make_the_target_stale_too(self):
        """What a csv's results were read with is that csv's own ROIs: a copy over them is a change."""
        ws = self.ws
        a, d = self.ids[NAMES[1]], self.did
        ws.set_rois(a, CA, RX2, RY2)
        ws.set_rois(d, CA, RX, RY)
        ws.set_refined(d, CA, self.result())
        ws.copy_rois(a, CA, [NAMES[0]])
        self.assertIn("changed after the points were found", ws.refined_points(d, CA).stale)
        ws.set_rois(d, CA, RX, RY)
        self.assertEqual(ws.refined_points(d, CA).stale, "")


class OldWorkspaceTest(_Three):
    def test_schema_14_opens(self):
        """A workspace of schema 14 (no lines_roi table, a lines set without the ROIs it was read with) opens at 15: the
        set reads as before, not stale; ROIs can be kept and make it stale from then on."""
        ws, d = self.ws, self.did
        ws.set_refined(d, CA, self.result())
        was = ws.refined_points(d, CA, align=False)
        ws.close()
        con = sqlite3.connect(self.path + "/semlab.sqlite")
        con.execute("PRAGMA foreign_keys=OFF")
        con.execute("DROP TABLE lines_roi")
        import json
        row = con.execute("SELECT id, lines_json FROM refine_set").fetchone()
        raw = json.loads(row[1])
        raw.pop("rois")
        con.execute("UPDATE refine_set SET lines_json = ? WHERE id = ?", (json.dumps(raw), row[0]))
        con.execute("UPDATE meta SET value = '14' WHERE key = 'schema_version'")
        con.commit()
        con.close()
        type(self).ws = Workspace(self.path)
        ws = self.ws
        self.assertEqual(ws._one("SELECT value FROM meta WHERE key = 'schema_version'")[0], "17")
        now = ws.refined_points(d, CA, align=False)
        self.assertEqual((now.digest, now.stale, now.point, now.structure), (was.digest, "", "peak", "lines"))
        self.assertIsNone(ws.rois(d, CA))
        self.assertEqual(ws.propose_rois(self.ids[NAMES[1]], CA).state, "none")
        ws.set_rois(d, CA, RX, RY)
        self.assertEqual(ws.refined_points(d, CA).stale, "")               # a set from before knows no ROIs: not touched
        ws.copy_rois(d, CA, [NAMES[1], NAMES[2]])
        self.assertEqual(ws.rois(self.ids[NAMES[2]], CA).pair(), (RX, RY))
        print("\n[W10 rois] schema 14 workspace: opens at 15, lines set unchanged, ROIs kept and copied after")


if __name__ == "__main__":
    unittest.main()
