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

from semlab.data import (ALL_SEM, AlignmentSpec, Workspace, WorkspaceError, add_local_coords, anchor_spec,
                         build_die_table, build_model_table, load_tem_csv, location_groups, position_grid,
                         sniff_tem_csv)
from semlab.data.collfacts import COLLECTION_FACTS_VERSION
from semlab.data.store import DIES_VERSION, FACTS_VERSION, KEYS_VERSION, META_VERSION
from tests.data import synth

load_tests = synth.prefetching("per_wafer", "per_wafer_edge")       # the trees below are written by child processes at once

KEYS = ["LOTID", "WAFERID", "XINDEX", "YINDEX"]
KEPT = "the location groups read otherwise on the dies with TEM alone"
ALL_ROWS = "every row is read"


def few_tem(tem, per_wafer=3, spread=True):
    """The TEM rows of `per_wafer` dies of each wafer (the owner: a few dies of each csv), spread over the wafer's
    dies in (YINDEX, XINDEX) order, so they lie on several die rows and columns; `spread=False`: the first dies
    in file order (on these fixtures one die row: the die pitch across rows cannot be measured on them)."""
    d = tem[KEYS].drop_duplicates()
    if spread:
        d = d.sort_values(["LOTID", "WAFERID", "YINDEX", "XINDEX"], kind="mergesort")
        parts = []
        for _w, g in d.groupby(["LOTID", "WAFERID"], sort=False, observed=True):
            k = min(per_wafer, len(g))
            parts.append(g.iloc[np.unique(np.linspace(0, len(g) - 1, k).round().astype(int))])
        d = pd.concat(parts)
    else:
        d = d.groupby(["LOTID", "WAFERID"], sort=False, observed=True).head(per_wafer)
    return tem.merge(d, on=KEYS).reset_index(drop=True)


def aligns_for(df, features):
    """Row 0 of each series group, anchored on the whole frame's grid as a search stores it (E-140), so the
    builders resolve it by its place in the die on the frame they are given."""
    local = add_local_coords(df)[0]
    out = {}
    for g in location_groups(local, features):
        if g.kind == "series" and g.layout != "site":
            grid = position_grid(local.loc[local[list(g.features)].notna().any(axis=1).to_numpy()])[1]
            out[g.key] = anchor_spec(AlignmentSpec("series", "row", 0, False, 0), grid)
            assert out[g.key].anchor is not None or not grid.has_origin
        else:
            out[g.key] = AlignmentSpec(kind="die")
    return out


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
        """Both loads, both builders; asserts the tables are equal and returns (whole, few). The TEM goes through
        `tem_for` (W5: the collection's wafers, by csv dataset unless the test pinned 'ids')."""
        ws = self.ws
        tem = synth.on_collection(ws, tem)
        self.assertEqual(tem.attrs["unmatched"], [])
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
        # W3-data-member-facts: the second load reads each member's groups and grid from its facts file; it
        # keeps the same rows with the same warnings
        n_facts = len(os.listdir(os.path.join(ws.tables_dir, "facts")))
        again = ws.load_sem_collection(ALL_SEM, carearea=carearea, dies=tem)
        self.assertEqual(len(os.listdir(os.path.join(ws.tables_dir, "facts"))), n_facts)
        same_load(self, again, few)
        print("\n[few dies] %d of %d rows kept; STR %d rows, DIE %d of %d rows equal; members kept whole: %s%s"
              % (len(few.df), len(whole.df), len(mf.df), len(got), len(dw.df), sorted(whole_members) or "none",
                 "; every row read: %s" % [w for w in few.warnings if ALL_ROWS in w] if fell_back else ""), end="")
        return whole, few


def same_load(test, a, b):
    """Two SemTables of a collection load are the same: frame value for value, features, warnings, sources."""
    pd.testing.assert_frame_equal(a.df, b.df, check_exact=True)
    test.assertEqual((a.features, a.warnings, a.sources, a.careareas, a.files),
                     (b.features, b.warnings, b.sources, b.careareas, b.files))


class RulesTest(_Base):
    """The rules of lot + wafer ids (a wafer held twice, an empty lot and wafer): ALL_SEM pinned to 'ids' (W5)."""

    def open(self, source=None):
        return synth.by_ids(super().open(source))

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
        t_c = t_c.loc[t_c["XINDEX"] < 0]                                          # C's dies (D holds the rest)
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

    def test_a_member_without_tem_moves_the_pooled_grid(self):
        """W3-data-align-facts: every member reads its own grid on its kept dies, and the kept stack's grid has as
        many columns as the largest member's (6), so the size stand-in of W3-data-member-facts passed it; but C,
        with no die with TEM, holds group A's columns 0.4 to the right, and the whole collection's grid has 12.
        The exact check (the collection's facts) reads every row; the tables equal the whole collection's."""
        from semlab.data import feature_points, sniff_csv
        _, t_a = self.csv("A", "L1", "W1", seed=1)
        _, t_b = self.csv("B", "L1", "W2", seed=2)
        self.csv("C", "L1", "W3", seed=3, frame=lambda s: s.assign(WAFERXREL=s["WAFERXREL"] + 0.4))
        for n in ("A", "B", "C"):
            self.assertEqual(sniff_csv(os.path.join(self.data, "sem", n + ".csv")).kind, "sem_csv")
        ws = self.open()
        tem = pd.concat([few_tem(t_a), few_tem(t_b)], ignore_index=True)
        whole = ws.load_sem_collection(ALL_SEM)

        def shape(df):
            g = position_grid(feature_points(add_local_coords(df)[0], "GLR_FSW_L0"))[1]
            return g.n_rows, g.n_cols
        self.assertEqual(shape(whole.df), (2, 12))       # the pooled grid: A and B's columns, and C's between
        kept = whole.df.loc[whole.df["SOURCE"].astype(str) != "C"]
        on = kept[KEYS].astype({"LOTID": str, "WAFERID": str}).merge(
            tem[KEYS].drop_duplicates().assign(_t=1), on=KEYS, how="left")["_t"].notna().to_numpy()
        self.assertEqual(shape(kept.loc[on]), (2, 6))    # what the stack of the kept dies reads
        for n in ("A", "B", "C"):                        # each member alone: 6 columns (the stand-in's size)
            self.assertEqual(shape(whole.df.loc[whole.df["SOURCE"].astype(str) == n]), (2, 6))
        whole_, few = self.same_tables(tem)
        self.assertIn(ALL_ROWS, few.warnings[-1])
        self.assertEqual(len(few.df), len(whole.df))

    def test_dies_on_one_die_row(self):
        """W3-data-align-facts: the first 3 dies of each wafer lie on one die row, where the die pitch across rows
        cannot be measured: the kept stack's grid has the same cells, but its die-relative coordinates were
        off by a die, so an alignment stored by its place in the die (an anchor) found no row there. Shipped
        in W3-data-few-dies, the STR table's aligned features were empty; W3-data-align-facts read every row.
        W3-data-collection-plan (decision on E-260): the kept rows carry the collection's die pitch and shift
        (df.attrs, features.LOCAL_FRAME), so they stay few and the tables equal the whole collection's."""
        from semlab.data.features import LOCAL_FRAME, known_local_frame
        _, t_a = self.csv("A", "L1", "W1", seed=1)
        _, t_b = self.csv("B", "L1", "W2", seed=2)
        ws = self.open()
        # die row -1 (on row 0 an unmeasured pitch costs nothing: pitch x index is 0 there)
        tem = pd.concat([few_tem(t.loc[t["YINDEX"] == -1], spread=False) for t in (t_a, t_b)], ignore_index=True)
        self.assertEqual(int(tem["YINDEX"].nunique()), 1)
        self.assertEqual(len(tem[KEYS].drop_duplicates()), 6)
        whole, few = self.same_tables(tem)
        self.assertFalse(any(ALL_ROWS in w for w in few.warnings), few.warnings)
        self.assertLess(len(few.df), len(whole.df) // 4)
        self.assertEqual(int(few.df["YINDEX"].nunique()), 1)
        feats = list(whole.features)
        mf = build_model_table(few.df, feats, tem, aligns_for(whole.df, feats))
        self.assertEqual(int(mf.df["GLR_FSW_L0"].notna().sum()), len(mf.df))
        # the frame's local numbers are the whole collection's; a frame without attrs is read as before
        facts = ws.collection_facts(ALL_SEM)
        self.assertEqual(known_local_frame(few.df)[:2], (facts.pitch.pitch_x, facts.pitch.pitch_y))
        self.assertNotIn(LOCAL_FRAME, whole.df.attrs)
        lw = add_local_coords(whole.df)[0]
        on = whole.df[KEYS].astype({"LOTID": str, "WAFERID": str}).merge(
            tem[KEYS].drop_duplicates().assign(_t=1), on=KEYS, how="left")["_t"].notna().to_numpy()
        lf = add_local_coords(few.df)[0]
        np.testing.assert_array_equal(lf[["XLOCAL", "YLOCAL"]].to_numpy(), lw.loc[on, ["XLOCAL", "YLOCAL"]].to_numpy())
        plain = few.df.copy()
        plain.attrs.clear()
        self.assertEqual(add_local_coords(plain)[1].pitch_y, 0.0)     # one die row alone: no pitch across rows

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

    def test_facts_files_are_rebuilt_without_an_error(self):
        """W3-data-member-facts: a facts file that does not read, or of another version, is built again; a csv
        that changes gets new facts (its table key changes); the result is the same each time."""
        import pickle
        tems = []
        for i, r in enumerate(synth.project_csvs()):
            synth.write_csv(r.sem, os.path.join(self.data, "sem", "P%d.csv" % i))
            tems.append(few_tem(r.case("grid_row")[0]))
        tem_file = pd.concat(tems, ignore_index=True)
        ws = self.open()
        tem = synth.on_collection(ws, tem_file)      # W5: the collection's wafers (by csv dataset)
        first = ws.load_sem_collection(ALL_SEM, carearea="LE500", dies=tem)
        folder = os.path.join(ws.tables_dir, "facts")
        names = sorted(os.listdir(folder))
        # per member: its summary, its whole facts, its keys (W3-data-status-time), its meta counts
        # (W5-data-meta-filter) and its dies (W6-data-scope-rows); and the collection's facts (W3-data-align-facts)
        self.assertEqual(len(names), 16, names)
        self.assertEqual(len([n for n in names if n.endswith(".dies.pkl")]), 3, names)
        self.assertEqual(len([n for n in names if n.startswith("collection.")]), 1, names)
        self.assertEqual(len([n for n in names if n.endswith(".keys.pkl")]), 3, names)
        self.assertEqual(len([n for n in names if n.endswith(".meta.pkl")]), 3, names)
        for k, name in enumerate(names):
            path = os.path.join(folder, name)
            if k % 2:
                with open(path, "wb") as fh:
                    fh.write(b"not a pickle")
            else:
                with open(path, "rb") as fh:
                    obj = pickle.load(fh)
                obj.version = "0"                        # a file of an older format
                with open(path, "wb") as fh:
                    pickle.dump(obj, fh)
        same_load(self, ws.load_sem_collection(ALL_SEM, carearea="LE500", dies=tem), first)
        # a load writes a keys file only where there is none; tem_coverage, which reads them, builds them again
        cov = ws.tem_coverage(ws.create_tem_dataset("TEM", tem_file, sorted(tem["STRUCTURE"].unique())),
                              carearea="LE500")
        self.assertEqual(int(cov["n_matched"].sum()), len(tem[KEYS].drop_duplicates()))
        # and meta_values, which reads the meta files, builds them again (W5-data-meta-filter)
        self.assertEqual(int(ws.meta_values("WAFERID_CSV", carearea="LE500")["n_rows"].sum()),
                         len(ws.load_sem_collection(ALL_SEM, carearea="LE500").df))
        # and the dies files' reader (tem_coverage(where=) on a metadata column, W6-data-scope-rows) builds them again
        for did in ws.sem_datasets()["id"]:
            ws._member_dies(int(did))
        self.assertEqual(sorted(os.listdir(folder)), names)
        for name in names:                              # every file was written again, readable
            with open(os.path.join(folder, name), "rb") as fh:
                self.assertEqual(pickle.load(fh).version, COLLECTION_FACTS_VERSION if name.startswith("collection.")
                                 else KEYS_VERSION if name.endswith(".keys.pkl")
                                 else META_VERSION if name.endswith(".meta.pkl")
                                 else DIES_VERSION if name.endswith(".dies.pkl") else FACTS_VERSION)
        # a csv that changes: new table key, new facts, the new rows
        path = os.path.join(self.data, "sem", "P0.csv")
        sem = synth.project_csvs()[0].sem
        sem = sem.loc[sem["XINDEX"] >= 0].reset_index(drop=True)
        synth.write_csv(sem, path)
        st = os.stat(path)
        os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 10 ** 9))
        ws.scan_source(int(ws.sources()["id"].iloc[0]))
        changed = ws.load_sem_collection(ALL_SEM, carearea="LE500", dies=tem)
        self.assertEqual(len(os.listdir(folder)), 22)   # the changed member's five and the collection's new one
        _clear_facts(folder)
        same_load(self, changed, ws.load_sem_collection(ALL_SEM, carearea="LE500", dies=tem))


def _clear_facts(folder):
    for name in os.listdir(folder):
        os.remove(os.path.join(folder, name))


class PerWaferTest(_Base):
    def _fixture(self, preset):
        root, truth = synth.fixture_tree(preset)                 # shared, read only
        parts = []
        for key in truth["wafer_order"]:
            e = truth["wafers"][key]
            if not e["tem_file"]:
                continue
            path = os.path.join(root, e["tem_file"])
            m = sniff_tem_csv(path).mapping
            m.default_lot, m.default_wafer = key.split("|")
            parts.append(few_tem(load_tem_csv(path, m), 4))
        self.ws = Workspace(synth.workspace_copy(preset, os.path.join(self.dir, "ws")))    # a copy of the shared, scanned one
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
