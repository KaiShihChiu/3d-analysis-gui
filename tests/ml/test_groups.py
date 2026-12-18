import os
import shutil
import sqlite3
import tempfile
import unittest

from semlab.ml import ExperimentStore, MlError, ValidationConfig, rows_digest, run_validation
from tests.ml.frames import FEATURES, group_a_frame


class GroupTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = run_validation(group_a_frame(), FEATURES, ValidationConfig(scheme="LOWO"))

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="semlab_ml_grp_")
        self.db = os.path.join(self.root, "semlab.sqlite")
        self.s = ExperimentStore(self.db, self.root)

    def tearDown(self):
        self.s.close()
        shutil.rmtree(self.root, ignore_errors=True)

    def _run(self, name, data=None, tags=()):
        return self.s.save(name, self.result, data or {}, tags=tags)

    def _three(self):
        return {r: self._run("run " + r) for r in "ABC"}

    def test_save_read_three(self):
        ids = self._three()
        digest = rows_digest(["a", "b", "c"])
        gid = self.s.save_group("fsw image", "image comparison", ids, validation="LOWO", n=510,
                                rows_digest=digest, sentence="B is lower.", facts={"target": "TEM"})
        g = self.s.group(gid)
        self.assertEqual((g.id, g.kind, g.name, g.legacy), (gid, "image comparison", "fsw image", False))
        self.assertEqual(g.roles, ids)
        self.assertEqual(g.ids, [ids["A"], ids["B"], ids["C"]])
        self.assertEqual((g.facts["validation"], g.facts["n"], g.facts["rows_digest"], g.facts["sentence"],
                          g.facts["target"]), ("LOWO", 510, digest, "B is lower.", "TEM"))
        self.assertEqual(self.s.group(g.key).id, gid)
        for i in ids.values():
            self.assertEqual(self.s.group_of(i).id, gid)
        self.assertEqual([x.id for x in self.s.groups()], [gid])
        self.assertNotEqual(rows_digest(["a", "b"]), rows_digest(["ab"]))
        self.assertEqual(rows_digest(["a", "b"]), rows_digest(["a", "b"]))
        # reopened: the group is in the file
        self.s.close()
        s2 = ExperimentStore(self.db, self.root)
        self.assertEqual(s2.group(gid).roles, ids)
        s2.close()
        print("\n[group] %s of %d runs, roles %s, facts %s" % (g.kind, len(g.ids), sorted(g.roles), g.facts))

    def test_refusals(self):
        ids = self._three()
        with self.assertRaises(MlError):
            self.s.save_group("x", "k", {"A": ids["A"]})
        with self.assertRaises(MlError):
            self.s.save_group("x", "k", {"A": ids["A"], "B": ids["A"]})
        with self.assertRaises(MlError):
            self.s.save_group("x", "k", {"A": ids["A"], "B": 999})
        gid = self.s.save_group("x", "k", {"A": ids["A"], "B": ids["B"]})
        with self.assertRaises(MlError):        # a run in one group only; nothing half-written
            self.s.save_group("y", "k", {"A": ids["C"], "B": ids["B"]})
        self.assertEqual([g.id for g in self.s.groups()], [gid])
        self.assertIsNone(self.s.group_of(ids["C"]))
        with self.assertRaises(MlError):
            self.s.group(gid + 1)

    def test_delete_a_run_of_a_group(self):
        ids = self._three()
        gid = self.s.save_group("g", "image comparison", ids, validation="LODO")
        eff = self.s.delete_effect(ids["B"])
        self.assertEqual((eff.group_id, eff.role, eff.dissolved, eff.left), (gid, "B", False, [ids["A"], ids["C"]]))
        self.assertEqual(len(self.s.list()), 3)           # a preview deletes nothing
        done = self.s.delete(ids["B"])
        self.assertEqual((done.group_id, done.dissolved, done.left), (gid, False, [ids["A"], ids["C"]]))
        g = self.s.group(gid)
        self.assertEqual(g.roles, {"A": ids["A"], "C": ids["C"]})
        eff2 = self.s.delete_effect(ids["A"])
        self.assertTrue(eff2.dissolved)
        self.assertIn("dissolved", eff2.words)
        self.assertIn(str(ids["C"]), eff2.words)
        done2 = self.s.delete(ids["A"])
        self.assertTrue(done2.dissolved)
        with self.assertRaises(MlError):
            self.s.group(gid)
        self.assertEqual(self.s.groups(), [])
        self.assertIsNone(self.s.group_of(ids["C"]))
        self.assertEqual(list(self.s.list()["id"]), [ids["C"]])     # the lone run is an ordinary run
        con = sqlite3.connect(self.db)
        self.assertEqual(con.execute("SELECT COUNT(*) FROM experiment_group_member").fetchone()[0], 0)
        con.close()
        self.assertIsNone(self.s.delete(ids["C"]))        # a run in no group: no effect
        print("\n[group delete] %s" % done2.words)

    def test_delete_group_keeps_runs(self):
        ids = self._three()
        gid = self.s.save_group("g", "k", ids)
        self.s.delete_group(gid)
        self.assertEqual(len(self.s.list()), 3)
        self.assertEqual(self.s.groups(), [])
        with self.assertRaises(MlError):
            self.s.delete_group(gid)

    def test_legacy_ui_tags_read_as_a_group(self):
        group = "fsw image 20261218-101500"
        ids = {}
        for v in "ABC":
            d = {"comparison": {"group": group, "variant": v, "variants": ["A", "B", "C"], "scheme": "LOWO",
                                "features": ["f"], "n": 510}}
            ids[v] = self._run("old " + v, d, tags=["comparison", "comparison %s" % group])
        self.s.link_pair(ids["A"], ids["B"])              # the UI also paired A and B
        lone = self._run("lone")
        gs = self.s.groups()
        self.assertEqual(len(gs), 1)                      # the pair is not a second group
        g = gs[0]
        self.assertTrue(g.legacy)
        self.assertIsNone(g.id)
        self.assertEqual((g.kind, g.name, g.roles), ("image comparison", group, ids))
        self.assertEqual((g.facts["validation"], g.facts["n"]), ("LOWO", 510))
        self.assertEqual(self.s.group_of(ids["C"]).key, g.key)
        self.assertEqual(self.s.group(g.key).ids, g.ids)
        self.assertIsNone(self.s.group_of(lone))
        eff = self.s.delete_effect(ids["C"])
        self.assertFalse(eff.dissolved)
        self.s.delete(ids["C"])
        self.assertEqual(self.s.group_of(ids["A"]).roles, {"A": ids["A"], "B": ids["B"]})
        self.s.delete(ids["B"])
        self.assertIsNone(self.s.group_of(ids["A"]))      # one run left: no group is read
        # a tag-only run (no data["comparison"]) is read with role "?"
        t1 = self._run("t1", tags=["comparison gg"])
        t2 = self._run("t2", tags=["comparison gg"])
        g = self.s.group_of(t1)
        self.assertEqual((g.ids, [m["role"] for m in g.members]), ([t1, t2], ["?", "?"]))

    def test_legacy_pair_alone(self):
        a = self._run("str")
        b = self._run("die")
        self.s.link_pair(a, b)
        g = self.s.group_of(a)
        self.assertEqual((g.kind, g.legacy, sorted(g.ids)), ("level pair", True, [a, b]))
        self.assertEqual(self.s.group_of(b).key, g.key)

    def test_old_store_opens_unchanged(self):
        old = os.path.join(self.root, "old.sqlite")
        # the database of a store before groups: its three tables only, one run row
        s0 = ExperimentStore(old, self.root)
        i = s0.save("before", self.result, {})
        s0.close()
        con = sqlite3.connect(old)
        con.execute("DROP TABLE experiment_group")
        con.execute("DROP TABLE experiment_group_member")
        con.commit()
        con.close()
        s1 = ExperimentStore(old, self.root)
        self.assertEqual(list(s1.list()["id"]), [i])
        self.assertEqual(s1.groups(), [])
        self.assertIsNone(s1.group_of(i))
        self.assertEqual(s1.get(i).name, "before")
        j = s1.save("after", self.result, {})
        gid = s1.save_group("g", "k", {"A": i, "B": j})
        self.assertEqual(s1.group(gid).ids, [i, j])
        s1.close()


if __name__ == "__main__":
    unittest.main()
