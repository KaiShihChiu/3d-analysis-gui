"""W3-data-few-dies: load_sem_collection(dies=...) keeps only the rows of the dies with TEM, member by member
before the stack, while the wafer rules (contracts 1.8), the feature list, the care area's features and the
location groups (D-35) are decided on the whole members. The DIE and STR tables built on it equal today's
(STR whole, DIE on the dies with TEM)."""
import os
import shutil
import tempfile
import unittest

import numpy as np
import pandas as pd

from semlab.data import (ALL_SEM, AlignmentSpec, Workspace, WorkspaceError, add_local_coords, build_die_table,
                         build_model_table, load_tem_csv, location_groups, sniff_tem_csv)
from tests.data import synth

KEYS = ["LOTID", "WAFERID", "XINDEX", "YINDEX"]
KEPT = "the location groups read otherwise on the dies with TEM alone"
ALL_ROWS = "every row is read"


def few_tem(tem, per_wafer=3):
    """The TEM rows of the first `per_wafer` dies of each wafer (the owner: a few dies of each csv)."""
    d = tem[KEYS].drop_duplicates()
    d = d.groupby(["LOTID", "WAFERID"], sort=False, observed=True).head(per_wafer)
    return tem.merge(d, on=KEYS).reset_index(drop=True)


def aligns_for(df, features):
    groups = location_groups(add_local_coords(df)[0], features)
    return {g.key: (AlignmentSpec("series", "row", 0, False, 0) if g.kind == "series" and g.layout != "site"
                    else AlignmentSpec(kind="die")) for g in groups}


class _Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="semlab_few_")
        self.data = os.path.join(self.dir, "data")
        self.ws = None

    def tearDown(self):
        if self.ws is not None:
            self.ws.close()
        shutil.rmtree(self.dir, ignore_errors=True)

    def open(self, source=None):
        self.ws = Workspace(os.path.join(self.dir, "ws"))
        self.ws.scan_source(self.ws.add_source(source or self.data))
        return self.ws

    def same_tables(self, tem, carearea=None, n_tem=None):
        """Both loads, both builders; asserts the tables are equal and returns (whole, few)."""
        ws = self.ws
        whole = ws.load_sem_collection(ALL_SEM, carearea=carearea)
        few = ws.load_sem_collection(ALL_SEM, carearea=carearea, dies=tem)
        self.assertEqual(few.features, whole.features)
        self.assertEqual(few.sources, whole.sources)
        self.assertEqual(few.careareas, whole.careareas)
        # the loader's warnings are today's, and the few-dies note comes after them
        self.assertEqual([w for w in few.warnings if KEPT not in w and ALL_ROWS not in w], whole.warnings)
        fell_back = any(ALL_ROWS in w for w in few.warnings)
        feats = list(whole.features)
        aligns = aligns_for(whole.df, feats)
        mw = build_model_table(whole.df, feats, tem, aligns)
        mf = build_model_table(few.df, feats, tem, aligns)
        pd.testing.assert_frame_equal(mf.df, mw.df, check_exact=True)
        self.assertEqual(mf.report["enters"], mw.report["enters"])
        self.assertGreater(int(mf.df[feats].notna().any(axis=1).sum()), 0)
        dw = build_die_table(whole.df, feats, tem, alignments=aligns)
        df_ = build_die_table(few.df, feats, tem, alignments=aligns)
        tk = tem[KEYS].drop_duplicates().astype({"LOTID": str, "WAFERID": str})
        ref = dw.df.merge(tk, on=KEYS).reset_index(drop=True)
        got = df_.df.merge(tk, on=KEYS).reset_index(drop=True)
        pd.testing.assert_frame_equal(got, ref[list(got.columns)], check_exact=True)
        self.assertEqual(df_.report["enters"], dw.report["enters"])
        # the frame holds the dies with TEM (and members kept whole), not more
        on = few.df[KEYS].astype({"LOTID": str, "WAFERID": str}).merge(tk.assign(_t=1), on=KEYS, how="left")["_t"]
        whole_members = {n for w in few.warnings if KEPT in w for n in w.split(":")[0].split(", ")}
        off = few.df.loc[on.isna().to_numpy(), "SOURCE"].astype(str)
        if fell_back:
            self.assertEqual(len(few.df), len(whole.df))
        else:
            self.assertTrue(set(off) <= whole_members, (set(off), whole_members))
        print("\n[few dies] %d of %d rows kept; STR %d rows, DIE %d of %d rows equal; members kept whole: %s%s"
              % (len(few.df), len(whole.df), len(mf.df), len(got), len(dw.df), sorted(whole_members) or "none",
                 "; every row read: %s" % [w for w in few.warnings if ALL_ROWS in w] if fell_back else ""), end="")
        return whole, few


class RulesTest(_Base):
    def csv(self, name, lot="L1", waf="W1", seed=7, radius=25.0, frame=None):
        sem, tem = synth.make_data(wafers=((lot, waf),), radius=radius, seed=seed)
        if frame is not None:
            sem = frame(sem)
        synth.write_csv(sem, os.path.join(self.data, "sem", name + ".csv"))
        return sem, tem

    def test_wafer_rules_decided_on_the_whole_member(self):
        _, t_a = self.csv("A", "L1", "W1", seed=1)
        self.csv("B", "L1", "W1", seed=2)                                         # overlaps A: left out
        _, t_c = self.csv("C", "L1", "W2", seed=3, frame=lambda s: s[s["XINDEX"] < 0])
        _, t_d = self.csv("D", "L1", "W2", seed=4, frame=lambda s: s[s["XINDEX"] >= 0])   # split with C
        _, t_e = self.csv("E", "", "", seed=5)                                     # takes the name E
        ws = self.open()
        t_e = t_e.assign(LOTID="", WAFERID="E")
        # TEM on dies of C only, none of D: D's rows are all left out, the split is still named
        tem = pd.concat([few_tem(t_a), few_tem(t_c), few_tem(t_e)], ignore_index=True)
        whole, few = self.same_tables(tem)
        joined = " | ".join(whole.warnings)
        self.assertIn("in both A and B", joined)
        self.assertIn("split over C and D", joined)
        self.assertIn("E has no lot or wafer", joined)
        self.assertEqual(set(few.df["SOURCE"].astype(str)), {"A", "C", "E"})
        self.assertEqual(few.sources, whole.sources)      # D is read, it has no die with TEM

    def test_a_feature_filled_only_off_the_tem_dies(self):
        _, t_a = self.csv("A", "L1", "W1", seed=1)
        tem_b = {}

        def holes(s):
            _, t = synth.make_data(wafers=(("L1", "W2"),), seed=2)
            tem_b["t"] = few_tem(t)
            d = tem_b["t"][KEYS].drop_duplicates()
            on = s[KEYS].merge(d.assign(_t=1), on=KEYS, how="left")["_t"].notna().to_numpy()
            s = s.copy()
            s.loc[on, "EDGE_RGH_L1"] = -999.0
            return s
        self.csv("B", "L1", "W2", seed=2, frame=holes)
        ws = self.open()
        tem = pd.concat([few_tem(t_a), tem_b["t"]], ignore_index=True)
        whole, few = self.same_tables(tem)
        self.assertIn("EDGE_RGH_L1", few.features)
        # B is kept whole (here the 3 kept dies of A then read another grid as well, so every row is read)
        self.assertTrue(any(w.startswith("B: " + KEPT) or ALL_ROWS in w for w in few.warnings), few.warnings)
        self.assertEqual(int((few.df["SOURCE"].astype(str) == "B").sum()),
                         int((whole.df["SOURCE"].astype(str) == "B").sum()))
        # B alone with A left out of the dies: B's own check keeps it whole
        only_b = ws.load_sem_collection(ALL_SEM, dies=tem_b["t"])
        self.assertTrue(any(w.startswith("B: " + KEPT) for w in only_b.warnings), only_b.warnings)
        self.assertEqual(set(only_b.df["SOURCE"].astype(str)), {"B"})

    def test_a_member_without_tem_that_splits_a_group(self):
        _, t_a = self.csv("A", "L1", "W1", seed=1)
        _, t_b = self.csv("B", "L1", "W2", seed=2)

        def half(s):   # EDGE_LWR_L1 at every other position of group B: a group of its own in C
            s = s.copy()
            rows = np.flatnonzero((s["EDGE_LWR_L1"] != -999.0).to_numpy())
            s.iloc[rows[::2], s.columns.get_loc("EDGE_LWR_L1")] = -999.0
            return s
        self.csv("C", "L1", "W3", seed=3, frame=half)
        ws = self.open()
        tem = pd.concat([few_tem(t_a), few_tem(t_b)], ignore_index=True)
        whole = ws.load_sem_collection(ALL_SEM)
        few = ws.load_sem_collection(ALL_SEM, dies=tem)
        self.assertIn(ALL_ROWS, few.warnings[-1])
        self.assertEqual(few.warnings[:-1], whole.warnings)
        pd.testing.assert_frame_equal(few.df, whole.df)
        g = [x.features for x in location_groups(add_local_coords(whole.df)[0], whole.features)]
        self.assertIn(["EDGE_LWR_L1"], g)

    def test_union_and_common_and_bad_input(self):
        _, t_a = self.csv("A", "L1", "W1", seed=1)
        _, t_b = self.csv("B", "L1", "W2", seed=2, frame=lambda s: s.drop(columns=["OVL_Y"]))
        ws = self.open()
        tem = pd.concat([few_tem(t_a), few_tem(t_b)], ignore_index=True)
        for features in ("common", "union"):
            whole = ws.load_sem_collection(ALL_SEM, features=features)
            few = ws.load_sem_collection(ALL_SEM, features=features, dies=tem)
            self.assertEqual((few.features, few.warnings), (whole.features, whole.warnings))
            self.assertEqual(("OVL_Y" in few.features), features == "union")
        with self.assertRaises(WorkspaceError):
            ws.load_sem_collection(ALL_SEM, dies=tem[["LOTID", "XINDEX"]])
        with self.assertRaises(WorkspaceError):
            ws.load_sem_collection(ALL_SEM, dies=tem.assign(WAFERID="nowhere"))


class RealTest(_Base):
    def test_real_three_csv(self):
        tems = []
        for i, r in enumerate(synth.project_csvs()):
            synth.write_csv(r.sem, os.path.join(self.data, "sem", "P%d.csv" % i))
            tem, _spec = r.case("grid_row")
            tems.append(few_tem(tem))
        self.open()
        self.same_tables(pd.concat(tems, ignore_index=True), carearea="LE500")


class PerWaferTest(_Base):
    def _fixture(self, preset):
        from tools.synth import make_fixtures
        root = os.path.join(self.dir, preset)
        truth = make_fixtures(root, preset=preset, seed=7)
        parts = []
        for key in truth["wafer_order"]:
            e = truth["wafers"][key]
            if not e["tem_file"]:
                continue
            path = os.path.join(root, e["tem_file"])
            m = sniff_tem_csv(path).mapping
            m.default_lot, m.default_wafer = key.split("|")
            parts.append(few_tem(load_tem_csv(path, m), 4))
        self.open(os.path.join(root, "sem"))
        return pd.concat(parts, ignore_index=True)

    def test_per_wafer(self):
        tem = self._fixture("per_wafer")
        for ca in ("500", "1000"):
            self.same_tables(tem, carearea=ca)

    def test_per_wafer_edge(self):
        tem = self._fixture("per_wafer_edge")
        for ca in ("500", "1000"):
            self.same_tables(tem, carearea=ca)


if __name__ == "__main__":
    unittest.main()
