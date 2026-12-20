"""W3-data-facts-grid: the builders read the local coordinates, the location groups and the grids from the
collection's facts (`build_model_table(..., facts=)`, `build_die_table`, `build_predict_table`), so a
`load_sem_collection(dies=, facts=)` keeps the rows of the dies only, also where the stack of those dies would
read another grid or other groups (a member without TEM that widens the pooled grid, splits a group or fills a
feature off the TEM dies; sample_data's TEM on LOT01 only). The tables equal the tables of every row, value for
value (STR whole, DIE and predict on the kept dies), and nothing is read from `df.attrs`."""
import os
import shutil
import tempfile
import unittest

import numpy as np
import pandas as pd

from semlab.data import (ALL_SEM, DataError, Workspace, WorkspaceError, build_die_table, build_model_table,
                         build_predict_table, load_tem_csv, sniff_tem_csv)
from semlab.data.features import LOCAL_FRAME
from tests.data import synth
from tests.data.test_few_dies import ALL_ROWS, KEPT, KEYS, aligns_for, few_tem

load_tests = synth.prefetching("per_wafer_edge")       # the trees below are written by child processes at once

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SAMPLE = os.path.join(ROOT, "sample_data")


def _plain(df):
    """Categorical keys as text (a few-row frame has the categories of its own rows)."""
    out = df.copy()
    for c in out.columns:
        if isinstance(out[c].dtype, pd.CategoricalDtype):
            out[c] = out[c].astype(str)
    out.attrs.clear()
    return out


def _on(df, tem):
    tk = tem[KEYS].drop_duplicates().astype({"LOTID": str, "WAFERID": str})
    k = df[KEYS].astype({"LOTID": str, "WAFERID": str, "XINDEX": "int64", "YINDEX": "int64"})
    return k.merge(tk.assign(_t=1), on=KEYS, how="left")["_t"].notna().to_numpy()


def same_with_facts(test, ws, tem, carearea=None, features="common", strip=False):
    """Every row with no facts against the dies' rows with the facts: the load and the three builders. Returns
    (whole, few, number of table cells compared). The TEM (in the files' lot and wafer) goes through `tem_for`
    first (W5: the collection's wafers)."""
    tem = synth.on_collection(ws, tem)
    test.assertEqual(tem.attrs["unmatched"], [])
    whole = ws.load_sem_collection(ALL_SEM, features=features, carearea=carearea)
    facts = ws.collection_facts(ALL_SEM, carearea=carearea, features=features)
    few = ws.load_sem_collection(ALL_SEM, features=features, carearea=carearea, dies=tem, facts=facts)
    test.assertEqual(few.features, whole.features)
    test.assertEqual(list(facts.filled), list(whole.features))
    test.assertEqual((few.warnings, few.sources, few.careareas, few.files),
                     (whole.warnings, whole.sources, whole.careareas, whole.files))
    test.assertFalse(any(KEPT in w or ALL_ROWS in w for w in few.warnings), few.warnings)
    # the rows of the dies, nothing else, as every row holds them
    on = _on(whole.df, tem)
    pd.testing.assert_frame_equal(_plain(few.df), _plain(whole.df.loc[on].reset_index(drop=True)), check_exact=True)
    frame = few.df
    if strip:      # part 2: nothing is read from attrs (merge drops them; here they are cleared and merged)
        frame = few.df.copy()
        frame.attrs.clear()
        frame = frame.merge(frame[KEYS].drop_duplicates(), on=KEYS, how="left")
        test.assertNotIn(LOCAL_FRAME, frame.attrs)
    feats = list(whole.features)
    aligns = aligns_for(whole.df, feats)
    n = 0
    mw = build_model_table(whole.df, feats, tem, aligns)
    mf = build_model_table(frame, feats, tem, aligns, facts=facts)
    pd.testing.assert_frame_equal(mf.df, mw.df, check_exact=True)
    test.assertEqual(mf.report, mw.report)
    test.assertGreater(int(mf.df[feats].notna().any(axis=1).sum()), 0)
    n += mw.df.size
    # the facts on every row change nothing
    pd.testing.assert_frame_equal(build_model_table(whole.df, feats, tem, aligns, facts=facts).df, mw.df,
                                  check_exact=True)
    tk = tem[KEYS].drop_duplicates().astype({"LOTID": str, "WAFERID": str})
    for die_features in ("all", "aligned"):
        dw = build_die_table(whole.df, feats, tem, die_features=die_features, alignments=aligns)
        df_ = build_die_table(frame, feats, tem, die_features=die_features, alignments=aligns, facts=facts)
        ref = dw.df.merge(tk, on=KEYS).reset_index(drop=True)
        got = df_.df.merge(tk, on=KEYS).reset_index(drop=True)
        test.assertEqual(len(got), len(df_.df))
        pd.testing.assert_frame_equal(got, ref[list(got.columns)], check_exact=True)
        test.assertEqual((df_.report["enters"], df_.report["groups"], df_.report["warnings"]),
                         (dw.report["enters"], dw.report["groups"], dw.report["warnings"]))
        n += ref.size
    pw = build_predict_table(whole.df, feats, aligns, positions="all", tem=tem)
    pf = build_predict_table(frame, feats, aligns, positions="all", tem=tem, facts=facts)
    ref = pw.df.loc[_on(pw.df, tem)].reset_index(drop=True)
    pd.testing.assert_frame_equal(pf.df, ref, check_exact=True)
    test.assertEqual(pf.report["enters"], pw.report["enters"])
    n += ref.size
    print("\n[facts grid] %d of %d rows read; STR %d rows, DIE %d, predict %d rows equal (%d cells)"
          % (len(few.df), len(whole.df), len(mw.df), len(got), len(ref), n), end="")
    return whole, few, n


class _Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="semlab_facts_grid_")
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

    def csv(self, name, lot="L1", waf="W1", seed=7, frame=None):
        sem, tem = synth.make_data(wafers=((lot, waf),), seed=seed)
        if frame is not None:
            sem = frame(sem)
        synth.write_csv(sem, os.path.join(self.data, "sem", name + ".csv"))
        return sem, tem

    def guarded(self, tem, carearea=None, features="common"):
        """What the load without facts does on these dies (the fall-back the facts remove)."""
        tem = synth.on_collection(self.ws, tem)
        few = self.ws.load_sem_collection(ALL_SEM, features=features, carearea=carearea, dies=tem)
        return [w for w in few.warnings if KEPT in w or ALL_ROWS in w], len(few.df)


class EveryRowCasesTest(_Base):
    """The cases a `dies=` load without facts reads every row of (or keeps a member whole)."""

    def test_a_member_without_tem_moves_the_pooled_grid(self):
        _, t_a = self.csv("A", "L1", "W1", seed=1)
        _, t_b = self.csv("B", "L1", "W2", seed=2)
        self.csv("C", "L1", "W3", seed=3, frame=lambda s: s.assign(WAFERXREL=s["WAFERXREL"] + 0.4))
        ws = self.open()
        tem = pd.concat([few_tem(t_a), few_tem(t_b)], ignore_index=True)
        self.assertEqual(int(tem.groupby(["LOTID", "WAFERID"])["YINDEX"].nunique().min()), 3)   # spread dies
        notes, n = self.guarded(tem)
        self.assertTrue(any(ALL_ROWS in w for w in notes), notes)
        whole, few, _ = same_with_facts(self, ws, tem)
        self.assertEqual(n, len(whole.df))
        self.assertLess(len(few.df), len(whole.df) // 4)
        self.assertNotIn("C", set(few.df["SOURCE"].astype(str)))

    def test_a_member_without_tem_that_splits_a_group(self):
        _, t_a = self.csv("A", "L1", "W1", seed=1)
        _, t_b = self.csv("B", "L1", "W2", seed=2)

        def half(s):
            s = s.copy()
            rows = np.flatnonzero((s["EDGE_LWR_L1"] != -999.0).to_numpy())
            s.iloc[rows[::2], s.columns.get_loc("EDGE_LWR_L1")] = -999.0
            return s
        self.csv("C", "L1", "W3", seed=3, frame=half)
        ws = self.open()
        tem = pd.concat([few_tem(t_a), few_tem(t_b)], ignore_index=True)
        notes, _ = self.guarded(tem)
        self.assertTrue(any(ALL_ROWS in w for w in notes), notes)
        whole, few, _ = same_with_facts(self, ws, tem)
        self.assertLess(len(few.df), len(whole.df) // 4)

    def test_a_feature_filled_only_off_the_tem_dies(self):
        _, t_a = self.csv("A", "L1", "W1", seed=1)
        got = {}

        def holes(s):
            _, t = synth.make_data(wafers=(("L1", "W2"),), seed=2)
            got["t"] = few_tem(t)
            on = s[KEYS].merge(got["t"][KEYS].drop_duplicates().assign(_t=1), on=KEYS, how="left")["_t"]
            s = s.copy()
            s.loc[on.notna().to_numpy(), "EDGE_RGH_L1"] = -999.0
            return s
        self.csv("B", "L1", "W2", seed=2, frame=holes)
        ws = self.open()
        tem = pd.concat([few_tem(t_a), got["t"]], ignore_index=True)
        notes, _ = self.guarded(tem)
        self.assertTrue(notes)
        whole, few, _ = same_with_facts(self, ws, tem)
        self.assertIn("EDGE_RGH_L1", few.features)
        self.assertLess(len(few.df), len(whole.df) // 4)

    def test_wafer_rules_and_the_union(self):
        _, t_a = self.csv("A", "L1", "W1", seed=1)
        self.csv("B", "L1", "W1", seed=2)                                         # overlaps A: left out
        _, t_c = self.csv("C", "L1", "W2", seed=3, frame=lambda s: s[s["XINDEX"] < 0])
        self.csv("D", "L1", "W2", seed=4, frame=lambda s: s[s["XINDEX"] >= 0].drop(columns=["OVL_Y"]))
        _, t_e = self.csv("E", "", "", seed=5)
        ws = synth.by_ids(self.open())          # the rules of lot + wafer ids (W5)
        t_c = t_c.loc[t_c["XINDEX"] < 0]
        tem = pd.concat([few_tem(t_a), few_tem(t_c), few_tem(t_e.assign(LOTID="", WAFERID="E"))], ignore_index=True)
        for features in ("common", "union"):
            whole, few, _ = same_with_facts(self, ws, tem, features=features)
            self.assertEqual(set(few.df["SOURCE"].astype(str)), {"A", "C", "E"})

    def test_dies_on_one_die_row_without_attrs(self):
        """Part 2: the builders with facts read nothing from df.attrs; the frame is cleared and merged."""
        _, t_a = self.csv("A", "L1", "W1", seed=1)
        _, t_b = self.csv("B", "L1", "W2", seed=2)
        ws = self.open()
        tem = pd.concat([few_tem(t.loc[t["YINDEX"] == -1], spread=False) for t in (t_a, t_b)], ignore_index=True)
        self.assertEqual(int(tem["YINDEX"].nunique()), 1)
        self.assertEqual(len(tem[KEYS].drop_duplicates()), 6)
        same_with_facts(self, ws, tem, strip=True)

    def test_facts_of_another_state_are_refused(self):
        _, t_a = self.csv("A", "L1", "W1", seed=1)
        self.csv("B", "L1", "W2", seed=2)
        ws = self.open()
        tem = synth.on_collection(ws, few_tem(t_a))
        facts = ws.collection_facts(ALL_SEM, features="union")
        with self.assertRaises(WorkspaceError):
            ws.load_sem_collection(ALL_SEM, features="common", dies=tem, facts=facts)
        with self.assertRaises(WorkspaceError):
            ws.load_sem_collection(ALL_SEM, features="union", dies=tem, facts="facts")
        # without dies the facts are not read: every row, as before
        a = ws.load_sem_collection(ALL_SEM, features="union", facts=facts)
        b = ws.load_sem_collection(ALL_SEM, features="union")
        pd.testing.assert_frame_equal(a.df, b.df)
        few = ws.load_sem_collection(ALL_SEM, features="union", dies=tem, facts=facts)
        other = few.df.assign(SOURCEID=np.int64(999))
        with self.assertRaises(DataError):
            build_model_table(other, few.features, tem, aligns_for(b.df, b.features), facts=facts)
        with self.assertRaises(DataError):
            build_die_table(few.df, few.features, tem, facts=object())


class SampleDataTest(_Base):
    def test_sample_data_tem_on_lot01(self):
        """sample_data's grid_row TEM is on LOT01 only: its dies read group A as 30 x 20, the collection 32 x 25."""
        # pinned on lot + wafer ids: grid_row's raw LOT01/W01 keys meet the frame's under ids (by csv dataset the
        # frame's wafers are LOT01_W01 ...; the TEM reaches them through tem_for, test_wafer_by covers that)
        ws = synth.by_ids(self.open(SAMPLE))
        p = os.path.join(SAMPLE, "tem", "grid_row.csv")
        tem = load_tem_csv(p, sniff_tem_csv(p).mapping)
        self.assertEqual(set(tem["LOTID"].astype(str)), {"LOT01"})
        notes, _ = self.guarded(tem, carearea="LE500", features="union")
        self.assertTrue(any(ALL_ROWS in w for w in notes), notes)
        whole, few, _ = same_with_facts(self, ws, tem, carearea="LE500", features="union")
        self.assertLess(len(few.df), len(whole.df) // 2)


class PerWaferEdgeTest(_Base):
    def test_per_wafer_edge_both_care_areas(self):
        root, truth = synth.fixture_tree("per_wafer_edge")       # shared, read only
        parts = []
        for key in truth["wafer_order"]:
            e = truth["wafers"][key]
            if not e["tem_file"]:
                continue
            path = os.path.join(root, e["tem_file"])
            m = sniff_tem_csv(path).mapping
            m.default_lot, m.default_wafer = key.split("|")
            parts.append(few_tem(load_tem_csv(path, m), 4))
        tem = pd.concat(parts, ignore_index=True)
        ws = self.ws = Workspace(synth.workspace_copy("per_wafer_edge", os.path.join(self.dir, "ws")))   # a copy of the shared one
        for ca in ("500", "1000"):
            whole, few, _ = same_with_facts(self, ws, tem, carearea=ca, features="union")
            self.assertLess(len(few.df), len(whole.df) // 4)


if __name__ == "__main__":
    unittest.main()
