"""W14-data-rows-level2 (B): the stored refined set keeps, per site, the level-2 points the refinement started from
(pixels, the order of the refined points). A set stored before this change (schema 16) reads back with NaN there and is
otherwise unchanged: same digest, not stale, the same arrays. Fixtures: `placed_approx` (grid sets, test_refined's
result maker) and `fsw` (the kind lines, test_lines_points' result maker)."""
import copy
import os
import shutil
import sqlite3
import tempfile
import unittest

import numpy as np

from semlab.data import Workspace
from semlab.data import refined as R
from semlab.data import store as S
from tests.data import test_lines_points as LP
from tests.data import test_refined as TR

CA = "LE500"
SITES = [1, 2, 3]


def _with_level2(res, shift=(1.5, -2.25)):
    """`res` (a mapping result) with each site's level-2 points: the csv's own pixels moved by `shift`, NaN at the last
    position (a position with no level-2 point), so the point set is not the refined one."""
    out = copy.deepcopy(res)
    for s in out["sites"]:
        l2 = np.asarray(s["refined_px"], dtype=float) - np.asarray(s["move_px"], dtype=float) + np.array(shift)
        l2[-1] = np.nan
        s["level2_px"] = l2
    return out


def _bits(a):
    return np.ascontiguousarray(a, dtype=np.float64).view(np.uint64)


class GridLevel2Test(TR._Approx):
    def test_level2_kept_per_site_to_the_last_bit(self):
        res = _with_level2(TR._result(self.e, CA, SITES))
        self.ws.set_refined(self.did, CA, res)
        rp = self.ws.refined_points(self.did, CA, channel=TR.CHANNEL, align=False)
        self.assertEqual(sorted(rp.sites), SITES)
        for s in res["sites"]:
            got = rp.sites[s["site"]]
            self.assertEqual(got.level2_px.shape, (len(s["keys"]), 2))
            self.assertTrue(np.array_equal(_bits(got.level2_px), _bits(s["level2_px"])), s["site"])   # NaN too
            self.assertTrue(np.array_equal(got.srcrow, s["keys"]))        # the order of the refined points
            self.assertTrue(np.array_equal(_bits(got.refined_px), _bits(s["refined_px"])))
        # aligned to the site's rows: each position's level-2 point is the one stored for its SRCROW
        al = self.ws.refined_points(self.did, CA, channel=TR.CHANNEL)
        for s in res["sites"]:
            pos = self.ws.site_positions(self.did, s["site"], carearea=CA)
            got = al.sites[s["site"]]
            by_key = dict(zip(s["keys"].tolist(), s["level2_px"]))
            for i, key in enumerate(pos["SRCROW"].tolist()):
                want = by_key.get(key, (np.nan, np.nan))
                self.assertTrue(np.array_equal(_bits(got.level2_px[i]), _bits(np.array(want))), (s["site"], key))
        # the page's fall-back read: only some sites
        one = self.ws.refined_points(self.did, CA, channel=TR.CHANNEL, sites=[2], align=False)
        self.assertEqual(list(one.sites), [2])
        self.assertTrue(np.array_equal(_bits(one.sites[2].level2_px), _bits(res["sites"][1]["level2_px"])))

    def test_a_result_without_level2_reads_nan_and_the_digest_ignores_it(self):
        plain = TR._result(self.e, CA, SITES)
        a = self.ws.set_refined(self.did, CA, plain)
        for r in a.sites.values():
            self.assertEqual(r.level2_px.shape, (len(r.srcrow), 2))
            self.assertTrue(np.isnan(r.level2_px).all())
        with_l2 = self.ws.set_refined(self.did, CA, _with_level2(plain))
        self.assertEqual(with_l2.digest, a.digest)           # not part of the digest: nothing that read the set goes stale
        self.assertFalse(np.isnan(with_l2.sites[1].level2_px[:-1]).any())
        # as builder-ml's object (attributes): the same
        res = _with_level2(plain)
        obj = TR._as_object(res)
        for s, m in zip(obj.sites, res["sites"]):
            s.level2_px = m["level2_px"]
        got = self.ws.set_refined(self.did, CA, obj)
        self.assertTrue(np.array_equal(_bits(got.sites[3].level2_px), _bits(res["sites"][2]["level2_px"])))

    def test_wrong_shape_is_refused_naming_the_site(self):
        res = TR._result(self.e, CA, SITES)
        res["sites"][1]["level2_px"] = np.zeros((3, 2))
        with self.assertRaises(Exception) as c:
            self.ws.set_refined(self.did, CA, res)
        self.assertIn("Site 2", str(c.exception))
        self.assertIn("level2_px", str(c.exception))

    def test_size_stored(self):
        res = _with_level2(TR._result(self.e, CA, SITES))
        self.ws.set_refined(self.did, CA, res)
        n_pos, size = self.ws._one("SELECT SUM(n), SUM(length(level2_px)) FROM refine_site")
        self.assertEqual(int(size), 16 * int(n_pos))          # n x 2 float64 per site, nothing else
        self.assertEqual(90 * 2280 * 16, 3283200)
        print("\n[W14 level2] stored %d bytes for %d positions (16 each): 90 sites x 2,280 lines = %d bytes (%.2f MiB)"
              % (size, n_pos, 90 * 2280 * 16, 90 * 2280 * 16 / 1048576.0), end="")


class OlderSetTest(TR._Approx):
    def test_a_set_stored_before_reads_back_with_nan_and_is_otherwise_unchanged(self):
        """A workspace of schema 16 (refine_site without the column): reopened it adds the column, the stored set has the
        same digest, is not stale, holds the same arrays; level2_px is NaN. Its used state and IMG_ moves are as before."""
        self.ws.set_refined(self.did, CA, _with_level2(TR._result(self.e, CA, SITES)))
        before = self.ws.refined_points(self.did, CA, channel=TR.CHANNEL, align=False)
        d = tempfile.mkdtemp(prefix="semlab_level2_old_")
        try:
            path = os.path.join(d, "ws")
            ws = Workspace(path)
            ws.scan_source(ws.add_source(os.path.join(self.root, "placed_approx")))
            ids = dict(zip(ws.sem_datasets()["name"], (int(x) for x in ws.sem_datasets()["id"])))
            did = ids[TR.CSV]
            ws.summarise_sem(did)
            for ca, ce in self.e["careareas"].items():
                ws.set_placement(did, ca, TR._placement(ce))
                for site in ce["sites"]:
                    if str(site) in self.e["site_shift_px"]:
                        ws.set_site_offset(did, site, self.e["site_shift_px"][str(site)], carearea=ca)
            ws.set_refined(did, CA, _with_level2(TR._result(self.e, CA, SITES)))
            ws.close()
            # make it the schema-16 workspace: the table as it was, without the column
            con = sqlite3.connect(os.path.join(path, "semlab.sqlite"))
            con.execute("PRAGMA foreign_keys=OFF")
            cols = [r[1] for r in con.execute("PRAGMA table_info(refine_site)").fetchall()]
            keep = [c for c in cols if c != "level2_px"]
            sql = [r[0] for r in con.execute("SELECT sql FROM sqlite_master WHERE name = 'refine_site'")][0]
            con.execute("ALTER TABLE refine_site RENAME TO refine_site_new")
            con.execute(sql.replace(", level2_px BLOB NOT NULL DEFAULT x''", "").replace("refine_site_new", "refine_site"))
            con.execute("INSERT INTO refine_site(%s) SELECT %s FROM refine_site_new" % (", ".join(keep), ", ".join(keep)))
            con.execute("DROP TABLE refine_site_new")
            con.execute("UPDATE meta SET value = '16' WHERE key = 'schema_version'")
            con.commit()
            self.assertNotIn("level2_px", [r[1] for r in con.execute("PRAGMA table_info(refine_site)").fetchall()])
            con.close()
            old = Workspace(path)
            try:
                self.assertEqual(old._one("SELECT value FROM meta WHERE key = 'schema_version'")[0], S.SCHEMA_VERSION)
                self.assertIn("level2_px", [r[1] for r in old._query("PRAGMA table_info(refine_site)")])
                after = old.refined_points(did, CA, channel=TR.CHANNEL, align=False)
                self.assertEqual((after.digest, after.stale, after.version, after.used, after.refused),
                                 (before.digest, "", R.REFINED_VERSION, before.used, before.refused))
                self.assertEqual(R.REFINED_VERSION, "1")                      # no version of the layout was bumped
                self.assertEqual(sorted(after.sites), SITES)
                for s in SITES:
                    a, b = after.sites[s], before.sites[s]
                    self.assertEqual(a.stale, "")
                    for name in ("srcrow", "refined_px", "move_px", "move_units", "match", "found"):
                        self.assertTrue(np.array_equal(_bits(getattr(a, name)) if name not in ("srcrow", "found")
                                                       else getattr(a, name),
                                                       _bits(getattr(b, name)) if name not in ("srcrow", "found")
                                                       else getattr(b, name)), (s, name))
                    self.assertEqual(a.level2_px.shape, (len(a.srcrow), 2))
                    self.assertTrue(np.isnan(a.level2_px).all(), s)           # none kept before: NaN, never guessed
                    self.assertFalse(np.isnan(b.level2_px[:-1]).any())
                aligned = old.refined_points(did, CA, channel=TR.CHANNEL)
                self.assertTrue(all(np.isnan(r.level2_px).all() for r in aligned.sites.values()))
                # storing again on the migrated workspace keeps the points
                again = old.set_refined(did, CA, _with_level2(TR._result(self.e, CA, SITES)))
                self.assertFalse(np.isnan(again.sites[1].level2_px[:-1]).any())
                self.assertEqual(again.digest, before.digest)
            finally:
                old.close()
        finally:
            shutil.rmtree(d, ignore_errors=True)


class LinesLevel2Test(LP._Fsw):
    def test_a_lines_set_keeps_them_too(self):
        res = LP._lines(self.e, self.matrix, "peak", as_mapping=True)
        for s in res["sites"]:
            s["level2_px"] = np.asarray(s["refined_px"], dtype=float) + 0.125
        self.ws.set_refined(self.did, LP.CA, res)
        rp = self.ws.refined_points(self.did, LP.CA, channel=LP.CHANNEL, align=False)
        self.assertEqual(rp.structure, "lines")
        for s in res["sites"]:
            self.assertTrue(np.array_equal(_bits(rp.sites[s["site"]].level2_px), _bits(s["level2_px"])), s["site"])
        self.ws.set_refined_point(self.did, LP.CA, "centre")          # switching the point rewrites no array
        rp2 = self.ws.refined_points(self.did, LP.CA, channel=LP.CHANNEL, align=False)
        for s in res["sites"]:
            self.assertTrue(np.array_equal(_bits(rp2.sites[s["site"]].level2_px), _bits(s["level2_px"])), s["site"])


if __name__ == "__main__":
    unittest.main()
