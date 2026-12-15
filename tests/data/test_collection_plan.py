"""W3-data-collection-plan (E-251, E-252; D-39): `Workspace.collection_plan` gives what a collection decides on its
whole members, from the collection's facts (no csv row read when they are kept), and `Workspace.load_sem_member`
gives one member's rows as the stacked collection holds them. A changed name map gives a new plan without a new
Workspace (the Names dialog changes it at run time)."""
import os
import shutil
import tempfile
import time
import unittest

import pandas as pd

from semlab.data import (ALL_SEM, CollectionPlan, DataError, NameMap, Workspace, add_local_coords, location_groups,
                         sniff_csv)
from tests.data import synth

KEYS = ["LOTID", "WAFERID", "XINDEX", "YINDEX"]
CATS = ["SOURCE", "LOTID", "WAFERID", "CAREAREA"]


def _plain(df):
    """The frame with its categorical keys as text (a member's categories are its own, the stack's the union)."""
    out = df.copy()
    for c in CATS:
        if c in out.columns:
            out[c] = out[c].astype(str)
    return out


class _Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="semlab_plan_")
        self.data = os.path.join(self.dir, "data")
        self.ws = None

    def tearDown(self):
        if self.ws is not None:
            self.ws.close()
        shutil.rmtree(self.dir, ignore_errors=True)

    def csv(self, name, lot="L1", waf="W1", seed=7, frame=None, careareas=("LE500", "LE1000")):
        sem, tem = synth.make_data(wafers=((lot, waf),), seed=seed, careareas=careareas)
        if frame is not None:
            sem = frame(sem)
        path = os.path.join(self.data, "sem", name + ".csv")
        synth.write_csv(sem, path)
        self.assertEqual(sniff_csv(path).kind, "sem_csv", name)
        return sem, tem

    def open(self):
        self.ws = Workspace(os.path.join(self.dir, "ws"))
        self.ws.scan_source(self.ws.add_source(self.data))
        return self.ws

    def same_as_stack(self, plan, stack):
        """The plan and each member's table against the stacked collection of the same care area."""
        self.assertIsInstance(plan, CollectionPlan)
        self.assertEqual(plan.features, stack.features)
        self.assertEqual(plan.columns, [c for c in stack.df.columns if c not in ("SOURCE", "SOURCEID")])
        self.assertEqual(plan.sources, stack.sources)
        self.assertEqual(plan.warnings, stack.warnings)
        self.assertEqual(plan.roles.to_json(), stack.roles.to_json())
        want = location_groups(add_local_coords(stack.df)[0], stack.features)
        self.assertEqual([(g.key, g.name, g.features, g.n_rows, g.kind, g.layout) for g in plan.groups],
                         [(g.key, g.name, g.features, g.n_rows, g.kind, g.layout) for g in want])
        self.assertEqual({f: g.key for f, g in plan.group_of.items()},
                         {f: g.key for g in want for f in g.features})
        n = 0
        for did, name in plan.sources:
            t = self.ws.load_sem_member(plan, did)
            ref = stack.df.loc[stack.df["SOURCEID"] == did].reset_index(drop=True)
            pd.testing.assert_frame_equal(_plain(t.df), _plain(ref), check_exact=True, obj=name)
            for c in CATS:
                self.assertEqual(str(t.df[c].dtype), "category", c)
            self.assertEqual((t.features, t.sources, t.careareas, t.warnings, t.path),
                             (plan.features, [(did, name)], [plan.carearea], [], ""))
            self.assertEqual(t.files, [plan.files[did]])
            n += len(t.df)
        self.assertEqual(n, len(stack.df))


class PlanTest(_Base):
    def test_plan_and_members_equal_the_stack(self):
        self.csv("A", "L1", "W1", seed=1)
        self.csv("B", "L1", "W1", seed=2)                                           # overlaps A: left out
        self.csv("C", "L1", "W2", seed=3, frame=lambda s: s[s["XINDEX"] < 0])
        self.csv("D", "L1", "W2", seed=4, frame=lambda s: s[s["XINDEX"] >= 0].drop(columns=["GLR_BSW_L0"]))  # split
        self.csv("E", "", "", seed=5)                                               # takes the name E
        self.csv("F", "L2", "W1", seed=6, careareas=("LE500",))                     # no row in LE1000
        ws = self.open()
        ids = {n: int(i) for n, i in zip(ws.sem_datasets()["name"], ws.sem_datasets()["id"])}
        with self.assertRaises(DataError):                                          # two care areas: say which
            ws.collection_plan(ALL_SEM)
        # W5: by csv dataset (the default) every member is its wafer, nothing is left out
        for ca in ("LE500", "LE1000"):
            plan = ws.collection_plan(ALL_SEM, carearea=ca)
            stack = ws.load_sem_collection(ALL_SEM, features="union", carearea=ca)
            self.same_as_stack(plan, stack)
            self.assertEqual(plan.wafer_by, "dataset")
            self.assertEqual(plan.drop_wafers, {i: set() for i in plan.drop_wafers})
            self.assertEqual(set(stack.df["WAFERID"].astype(str)), {n for _, n in plan.sources})
            self.assertEqual(len(ws.load_sem_member(plan, ids["B"]).df),
                             int((stack.df["SOURCE"].astype(str) == "B").sum()))
            self.assertIn("WAFERID_CSV", plan.meta)
        synth.by_ids(ws)
        for ca in ("LE500", "LE1000"):
            plan = ws.collection_plan(ALL_SEM, carearea=ca)
            stack = ws.load_sem_collection(ALL_SEM, features="union", carearea=ca)
            self.same_as_stack(plan, stack)
            self.assertEqual(plan.wafer_by, "ids")
            self.assertEqual(plan.drop_wafers[ids["B"]], {("L1", "W1")})
            self.assertEqual(plan.drop_wafers[ids["A"]], set())
            self.assertIsNone(ws.load_sem_member(plan, ids["B"]))                  # no row left
            self.assertIn("GLR_BSW_L0", plan.features)                            # D lacks it: NaN there
            self.assertTrue(ws.load_sem_member(plan, ids["D"]).df["GLR_BSW_L0"].isna().all())
            self.assertFalse(ws.load_sem_member(plan, ids["C"]).df["GLR_BSW_L0"].isna().all())
            self.assertEqual(plan.n_members, 6)
            self.assertEqual(plan.carearea, ca)
            self.assertEqual(plan.facts.key, ws.collection_facts(ALL_SEM, carearea=ca).key)   # one structure
        self.assertNotIn((ids["F"], "F"), ws.collection_plan(ALL_SEM, carearea="LE1000").sources)

    def test_warm_plan_reads_no_csv(self):
        for i, r in enumerate(synth.project_csvs()):
            synth.write_csv(r.sem, os.path.join(self.data, "sem", "P%d.csv" % i))
        ws = self.open()
        t0 = time.perf_counter()
        cold = ws.collection_plan(ALL_SEM, carearea="LE500")
        t_cold = time.perf_counter() - t0

        def refuse(*a, **k):
            raise AssertionError("a warm plan read a member's table")
        ws._load_sem_keyed = refuse
        t0 = time.perf_counter()
        warm = ws.collection_plan(ALL_SEM, carearea="LE500")
        t_warm = time.perf_counter() - t0
        del ws._load_sem_keyed
        self.assertEqual([(g.key, g.features, g.n_rows) for g in warm.groups],
                         [(g.key, g.features, g.n_rows) for g in cold.groups])
        self.assertEqual((warm.features, warm.sources, warm.files, warm.drop_wafers),
                         (cold.features, cold.sources, cold.files, cold.drop_wafers))
        self.same_as_stack(warm, ws.load_sem_collection(ALL_SEM, features="union", carearea="LE500"))
        print("\n[plan] 3 csv of %d rows: cold %.2f s, warm %.3f s (no table read)"
              % (sum(len(r.sem) for r in synth.project_csvs()), t_cold, t_warm), end="")

    def test_a_changed_name_map_gives_a_new_plan(self):
        """The Names dialog changes the map while the app runs: the plan, the members' facts and the collection's
        facts are named through each member's table key, which holds the name map."""
        self.csv("A", "L1", "W1", seed=1, careareas=("LE500",))
        self.csv("B", "L1", "W2", seed=2, careareas=("LE500",))
        ws = self.open()
        before = ws.collection_plan(ALL_SEM)
        self.assertIn("GLR_FSW_L0", before.features)
        ws.save_name_map(NameMap(feature_aliases={"GLR_FSW_L0": "MAIN_FSW"}))
        after = ws.collection_plan(ALL_SEM)
        self.assertNotEqual(after.facts.key, before.facts.key)
        self.assertIn("MAIN_FSW", after.features)
        self.assertNotIn("GLR_FSW_L0", after.features)
        self.assertTrue(any("MAIN_FSW" in g.features for g in after.groups))
        self.assertIn("MAIN_FSW", ws.collection_facts(ALL_SEM).filled)
        t = ws.load_sem_member(after, after.sources[0][0])
        self.assertIn("MAIN_FSW", t.df.columns)
        self.same_as_stack(after, ws.load_sem_collection(ALL_SEM, features="union"))
        ws.save_name_map(NameMap())                                                # back: the first plan again
        again = ws.collection_plan(ALL_SEM)
        self.assertEqual(again.facts.key, before.facts.key)
        self.assertEqual(again.features, before.features)


if __name__ == "__main__":
    unittest.main()
