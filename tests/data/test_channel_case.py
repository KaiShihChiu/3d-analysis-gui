"""Decision D-37: an image channel name is one name whatever its case (contracts 1.7).

A name equal, case ignored, to a built-in name ('internal', 'topo<N>') takes the built-in's spelling; any
other name keeps the first spelling registered. 'INT' is not 'internal'; words differing by more than case
stay two channels."""
import os
import shutil
import sqlite3
import tempfile
import unittest

from semlab.data import (DEFAULT_IMAGE_PATTERNS, ImagePattern, Workspace, fold_channel, parse_image_name,
                         preview_image_patterns)
from tests.data import synth

WORD = ImagePattern("S{site}_{channel}")   # keeps the file's word as the channel (qa's renamed images)


def _files(root):
    """Built-in names in std/ (topo1, internal), renamed ones in ren/ (TOPO1, INT), a project word in two
    spellings (Tilt in a/, walked first; TILT in b/) and a word differing by more than case (Tilts)."""
    names = {"std": ["Topography1_Site_%d_.tif" % s for s in (1, 2, 3)] + ["Internal_Site_1_.tif"],
             "ren": ["S%03d_TOPO1.tif" % s for s in (11, 12)] + ["S011_INT.tif"],
             "a": ["S001_Tilt.tif", "S002_Tilt.tif"],
             "b": ["S003_TILT.tif", "S004_Tilts.tif"]}
    paths = []
    for folder, files in sorted(names.items()):
        for f in files:
            p = os.path.join(root, folder, f)
            synth.tiny_tiff(p)
            paths.append(p)
    return paths


class FoldTest(unittest.TestCase):
    def test_parse(self):
        got = parse_image_name("S012_TOPO1.tif", [WORD])
        self.assertEqual((got.channel, got.site, got.detector), ("topo1", 12, "SE"))
        got = parse_image_name("S012_Internal.tif", [WORD])
        self.assertEqual((got.channel, got.detector), ("internal", "BSE"))
        self.assertEqual(parse_image_name("S012_INTERNAL.tif", [WORD]).channel, "internal")
        # INT is another word: the user names it in the pattern's Channel name box
        got = parse_image_name("S001_INT.tif", [WORD])
        self.assertEqual((got.channel, got.detector), ("INT", ""))
        self.assertEqual(parse_image_name("S001_INT.tif", [ImagePattern("S{site}_INT", "internal")]).channel,
                         "internal")
        # a pattern's own detector is kept
        self.assertEqual(parse_image_name("S1_TOPO2.tif", [ImagePattern("S{site}_{channel}", "", False, "BSE")]
                                          ).detector, "BSE")
        # a project word: the first registered spelling, then the patterns' channel names
        self.assertEqual(parse_image_name("S3_TILT.tif", [WORD], channels=["Tilt"]).channel, "Tilt")
        self.assertEqual(parse_image_name("S3_TILT.tif", [ImagePattern("X{site}", "Tilt"), WORD]).channel, "Tilt")
        self.assertEqual(parse_image_name("S3_TILT.tif", [WORD]).channel, "TILT")
        self.assertEqual(parse_image_name("S3_Tilts.tif", [WORD], channels=["Tilt"]).channel, "Tilts")
        # the public helper
        self.assertEqual(fold_channel("TOPO1"), "topo1")
        self.assertEqual(fold_channel("Topo12", ["TOPO12"]), "topo12")
        self.assertEqual(fold_channel("TOPO01"), "TOPO01")   # not a built-in name ('topo1' is)
        self.assertEqual(fold_channel("TILT", ["Tilt", "TILT"]), "Tilt")
        self.assertEqual(fold_channel("INT"), "INT")

    def test_preview_counts_one_channel(self):
        d = tempfile.mkdtemp(prefix="semlab_case_")
        try:
            paths = _files(d)
            pv = preview_image_patterns(paths, [WORD] + list(DEFAULT_IMAGE_PATTERNS))
            counts = pv[pv["pattern"] >= 0].groupby("channel", observed=True)["site"].nunique().to_dict()
            self.assertEqual(counts, {"topo1": 5, "internal": 1, "INT": 1, "Tilt": 3, "Tilts": 1})
            # the workspace's spelling comes first
            pv = preview_image_patterns(paths, [WORD], channels=["TILT"])
            self.assertEqual(sorted(set(pv["channel"]) - {""}), ["INT", "TILT", "Tilts", "topo1"])
        finally:
            shutil.rmtree(d, ignore_errors=True)


class WorkspaceFoldTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="semlab_case_")
        self.data = os.path.join(self.dir, "data")
        _files(self.data)
        self.ws = Workspace(os.path.join(self.dir, "ws"))

    def tearDown(self):
        self.ws.close()
        shutil.rmtree(self.dir, ignore_errors=True)

    def channels(self):
        imgs = self.ws.images()
        return {ch: sorted(int(s) for s in g["site"]) for ch, g in imgs.groupby("channel", observed=True)}

    def check_one_spelling(self):
        self.assertEqual(self.channels(), {"topo1": [1, 2, 3, 11, 12], "internal": [1], "INT": [11],
                                           "Tilt": [1, 2, 3], "Tilts": [4]})
        imgs = self.ws.images()
        self.assertEqual(set(imgs.loc[imgs["channel"] == "topo1", "detector"]), {"SE"})
        self.assertEqual(set(imgs.loc[imgs["channel"] == "Tilt", "detector"]), {""})

    def test_pattern_then_save(self):
        ws = self.ws
        ws.scan_source(ws.add_source(self.data))
        self.assertEqual(self.channels(), {"topo1": [1, 2, 3], "internal": [1]})
        ws.save_image_patterns([WORD])
        self.check_one_spelling()
        self.assertEqual(len(ws.images(channel="TOPO1")), 5)   # the filter ignores case too
        s = ws.save_image_patterns([WORD])
        self.assertEqual(s.n_changed, 0)

    def test_pattern_then_scan(self):
        ws = self.ws
        sid = ws.add_source(self.data)
        ws.save_image_patterns([WORD])
        ws.scan_source(sid)
        self.check_one_spelling()
        # a file added later in the other spelling takes the registered one
        synth.tiny_tiff(os.path.join(self.data, "c", "S009_tilt.tif"))
        synth.tiny_tiff(os.path.join(self.data, "c", "S013_Topo1.tif"))
        ws.scan_source(sid)
        ch = self.channels()
        self.assertEqual((ch["Tilt"], ch["topo1"]), ([1, 2, 3, 9], [1, 2, 3, 11, 12, 13]))

    def test_workspace_with_both_spellings(self):
        """A workspace written before D-37 holds TOPO1 beside topo1 and Tilt beside TILT; a re-read of the
        names (Save of the patterns, or a rescan with no file changed) leaves one spelling each."""
        ws = self.ws
        sid = ws.add_source(self.data)
        ws.save_image_patterns([WORD])
        ws.scan_source(sid)
        db = os.path.join(self.dir, "ws", "semlab.sqlite")
        for reread in ("save", "scan"):
            ws.close()
            con = sqlite3.connect(db, isolation_level=None)
            # as the old code stored them: the file's word, no detector
            con.execute("UPDATE image SET channel = 'TOPO1', detector = '' WHERE file_id IN "
                        "(SELECT id FROM file WHERE name LIKE 'S%TOPO1.tif')")
            con.execute("UPDATE image SET channel = 'TILT' WHERE file_id IN (SELECT id FROM file WHERE name = "
                        "'S003_TILT.tif')")
            con.close()
            ws = self.ws = Workspace(os.path.join(self.dir, "ws"))
            self.assertIn("TOPO1", self.channels())
            self.assertIn("TILT", self.channels())
            if reread == "save":
                s = ws.save_image_patterns(ws.image_patterns())
                self.assertEqual(s.n_changed, 3)   # two TOPO1 rows, one TILT row
            else:
                s = ws.scan_source(sid)
                self.assertEqual((s.n_new, s.n_changed), (0, 0))   # no file read again; the rows are folded
            self.check_one_spelling()
            self.assertEqual(ws._conn().execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()[0],
                             "17")   # W8 pos features (D-50 C), W6 (D-48), W7 (D-49), W8 (D-50), W8 placement (D-50 step 2), D-53, D-51 proof


if __name__ == "__main__":
    unittest.main()
