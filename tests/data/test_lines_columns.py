"""W10-data-column-offsets (inbox E-559): a stored refinement of the kind `lines` keeps, per csv, care area and site, the
column offsets of builder-ml's `LinesFit.columns[i]` (`offsets` per gap left to right, `used`, `words`) and the arguments
the set was made with (`min_match`, `min_amp`, `centre_level`, `smooth_px`, `x_pitch`, `n_under_match`,
`n_under_height`), so that a reopened workspace shows the same words and the Advanced row the values in use. A set stored
without them reads None for each; a workspace of schema 15 opens.

Fixture: qa's `fsw` preset (as test_lines_points)."""
import json
import sqlite3
import types
import unittest

import numpy as np

from semlab.data import LINES_ARGS, Workspace
from tests.data.test_lines_points import CA, SITES, _Fsw

ARGS = dict(min_match=0.55, min_amp=0.25, centre_level=0.2, smooth_px=1.5, x_pitch=7.25, n_under_match=12,
            n_under_height=3)
OFFSETS = {1: [0.0, 0.1 + 0.2, -2.5, 3.0000000000000004, 1e-17], 2: [0.0, 0.0, 0.0]}
WORDS = {1: "5 columns: 2 sit 2.5 px above the others", 2: "3 columns line up"}
USED = {1: True, 2: False}


def _with_columns(res, as_objects=True, in_points=False):
    """`res` (a mapping result of the kind lines) with the columns and the arguments, as ColumnOffsets-like objects
    (attributes offsets, used, words) or mappings, in `lines['columns']` ({site: columns}) or in each point entry."""
    lines = res["lines"]
    cols = {}
    for s in SITES:
        c = dict(offsets=np.array(OFFSETS[s]), used=USED[s], words=WORDS[s], match=np.zeros(len(OFFSETS[s])))
        cols[s] = types.SimpleNamespace(**c) if as_objects else c
    if in_points:
        for p in lines["points"]:
            p["columns"] = cols[p["site"]]
    else:
        lines["columns"] = cols
    lines.update(ARGS)
    return res


def _columns(rp):
    return {s: (c["offsets"], c["used"], c["words"]) for s, c in rp.lines["columns"].items()}


class ColumnsTest(_Fsw):
    def result(self, **kw):
        from tests.data.test_lines_points import _lines
        return _lines(self.e, self.matrix, as_mapping=True, **kw)

    def test_stored_closed_reopened(self):
        """The done-when of E-559: offsets, used, words and the arguments come back equal from a closed workspace; the
        offsets to the last bit; the same through a mapping or an object, in `columns` or in the points' entries."""
        ws = self.ws
        for objs, inpts in ((True, False), (False, False), (True, True)):
            ws.set_refined(self.did, CA, _with_columns(self.result(), objs, inpts), made_by="semlab.ml.refine 1")
            rp = ws.refined_points(self.did, CA, align=False)
            self.assertEqual(set(rp.lines["columns"]), set(SITES))
            for s in SITES:
                c = rp.lines["columns"][s]
                self.assertEqual((c["offsets"], c["used"], c["words"]), (OFFSETS[s], USED[s], WORDS[s]))
            for k, v in ARGS.items():
                self.assertEqual(rp.lines[k], v, k)
            self.assertIsInstance(rp.lines["n_under_match"], int)
        was = _columns(rp)
        was_args = {k: rp.lines[k] for k in LINES_ARGS}
        was_digest = rp.digest
        ws.close()
        type(self).ws = Workspace(self.path)
        ws = self.ws
        now = ws.refined_points(self.did, CA, align=False)
        self.assertEqual(_columns(now), was)
        self.assertEqual({k: now.lines[k] for k in LINES_ARGS}, was_args)
        self.assertEqual(now.digest, was_digest)
        for s in SITES:
            self.assertTrue(np.array_equal(np.array(now.lines["columns"][s]["offsets"]).view(np.uint64),
                                           np.array(OFFSETS[s]).view(np.uint64)))
        fr = ws.refined_lines_site(self.did, 1, CA)
        self.assertEqual(fr.attrs["columns"]["words"], WORDS[1])
        self.assertEqual(fr.attrs["args"], ARGS)
        self.assertEqual(ws.set_refined_point(self.did, CA, "centre").lines["columns"][2]["words"], WORDS[2])

    def test_nan_offset_and_a_site_without_columns(self):
        """An offset NaN reads NaN; a site given no columns reads None, the others theirs."""
        res = _with_columns(self.result())
        res["lines"]["columns"][1].offsets = np.array([np.nan, 1.5])
        del res["lines"]["columns"][2]
        self.ws.set_refined(self.did, CA, res)
        rp = self.ws.refined_points(self.did, CA, align=False)
        o = rp.lines["columns"][1]["offsets"]
        self.assertTrue(np.isnan(o[0]) and o[1] == 1.5)
        self.assertNotIn(2, rp.lines["columns"])
        self.assertIsNone(self.ws.refined_lines_site(self.did, 2, CA).attrs["columns"])

    def test_a_set_stored_without_reads_none(self):
        """A set stored without columns or arguments (as before this item) reads None for each."""
        self.ws.set_refined(self.did, CA, self.result())
        rp = self.ws.refined_points(self.did, CA, align=False)
        self.assertIsNone(rp.lines["columns"])
        for k in LINES_ARGS:
            self.assertIsNone(rp.lines[k], k)
        self.assertIsNone(self.ws.refined_lines_site(self.did, 1, CA).attrs["columns"])

    def test_a_schema_15_workspace_opens(self):
        """A workspace of schema 15 whose lines set holds none of the new keys opens and reads None for each."""
        ws = self.ws
        ws.set_refined(self.did, CA, _with_columns(self.result()))
        ws.close()
        con = sqlite3.connect(self.path + "/semlab.sqlite")
        for sid, lj in con.execute("SELECT id, lines_json FROM refine_set").fetchall():
            raw = json.loads(lj)
            for k in LINES_ARGS + ("columns",):
                raw.pop(k, None)
            con.execute("UPDATE refine_set SET lines_json = ? WHERE id = ?", (json.dumps(raw), sid))
        con.execute("UPDATE meta SET value = '15' WHERE key = 'schema_version'")
        con.commit()
        con.close()
        type(self).ws = Workspace(self.path)
        ws = self.ws
        self.assertEqual(ws._one("SELECT value FROM meta WHERE key = 'schema_version'")[0], "16")
        rp = ws.refined_points(self.did, CA, align=False)
        self.assertEqual(rp.structure, "lines")
        self.assertIsNone(rp.lines["columns"])
        self.assertEqual([rp.lines[k] for k in LINES_ARGS], [None] * len(LINES_ARGS))


if __name__ == "__main__":
    unittest.main()
