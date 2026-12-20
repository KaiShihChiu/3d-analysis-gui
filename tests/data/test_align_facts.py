"""W3-data-align-facts: the alignment of a collection from its facts (Workspace.collection_facts) and a dies= load
gives what today's path on every row gives: every feature's search (all dies, one die), the pairs, the chance
level and its number of candidates, the suggestions (DIE and STR levels, site averages), the stored spec of the
main feature and the STR and DIE tables built from it. The facts are kept and built again when they do not read."""
import os
import pickle
import shutil
import tempfile
import time
import unittest

import numpy as np
import pandas as pd

from semlab.data import (ALL_SEM, CollectionFacts, Workspace, add_local_coords, alignment_pairs, build_die_table,
                         build_model_table, feature_points, features_in_carearea, load_tem_csv, location_groups,
                         position_grid, resolve_alignments, search_alignment, sniff_tem_csv, suggest_main_feature)
from semlab.data.collfacts import COLLECTION_FACTS_VERSION
from tests.data import synth
from tests.data.test_few_dies import KEYS, few_tem

load_tests = synth.prefetching("per_wafer_edge")       # the trees below are written by child processes at once

FACTS = os.path.join("cache", "tables", "facts")


def summary(res):
    b = res.best
    return {"best": None if b is None else (b.spec.to_json(), b.spec.place_label(), b.r2, b.r2_raw, b.r2_chance,
                                            b.n_pairs, b.n_dies, b.slope, b.intercept),
            "cands": [(c.spec.to_json(), c.r2, c.r2_chance, c.n_pairs, c.n_dies) for c in res.candidates],
            "n": res.n_candidates, "D": res.n_dies_with_tem, "messages": list(res.messages),
            "grid": (res.grid.n_rows, res.grid.n_cols, res.grid.tol_x, res.grid.tol_y, res.grid.origin_x,
                     res.grid.origin_y)}


def specs_json(frame):
    return frame.assign(spec=frame["spec"].map(lambda s: None if s is None else s.to_json()),
                        place=frame["spec"].map(lambda s: None if s is None else s.place_label()))


class _Base(unittest.TestCase):
    """A workspace on a fixture; `whole(ca)` is today's path, `facts(ca, tem)` the new one."""
    dir = None

    @classmethod
    def tearDownClass(cls):
        if cls.ws is not None:
            cls.ws.close()
        shutil.rmtree(cls.dir, ignore_errors=True)

    def whole(self, ca):
        t = self.ws.load_sem_collection(ALL_SEM, features="union", carearea=ca)
        feats = features_in_carearea(t.df, list(t.features))
        df = add_local_coords(t.df)[0]
        return df, feats, location_groups(df, feats)

    def same_alignment(self, tem, ca, what):
        df, feats, groups = self.whole(ca)
        facts = self.ws.collection_facts(ALL_SEM, carearea=ca)
        few = self.ws.load_sem_collection(ALL_SEM, features="union", carearea=ca, dies=tem)
        self.assertEqual(facts.filled, feats)
        self.assertEqual([(g.key, g.name, g.features, g.kind, g.layout, g.notes) for g in facts.groups],
                         [(g.key, g.name, g.features, g.kind, g.layout, g.notes) for g in groups])
        dies = [tuple(d) for d in df[KEYS].drop_duplicates().astype({"LOTID": str, "WAFERID": str})
                .itertuples(index=False)]
        self.assertEqual([tuple(d) for d in facts.dies[KEYS].itertuples(index=False)], dies)
        lines = []
        for f in feats:
            pw, grid_w = position_grid(feature_points(df, f))
            pf, grid_f = facts.feature_grid(few.df, f)
            self.assertIs(grid_f, facts.grid(f))
            rw, rf = search_alignment(pw, tem, grid_w, f), search_alignment(pf, tem, grid_f, f)
            self.assertEqual(summary(rf), summary(rw), (what, f))
            pd.testing.assert_frame_equal(rf.by_die.reset_index(drop=True), rw.by_die.reset_index(drop=True),
                                          check_exact=True)
            if rw.best is None:
                continue
            lines.append("%s %.3f / chance %.3f of %d" % (f, rw.best.r2, rw.best.r2_chance, rw.n_candidates))
            d = rw.by_die.iloc[0]
            die = (str(d.LOTID), str(d.WAFERID), int(d.XINDEX), int(d.YINDEX))
            self.assertEqual(summary(search_alignment(pf, tem, grid_f, f, die=die)),
                             summary(search_alignment(pw, tem, grid_w, f, die=die)))
            pd.testing.assert_frame_equal(alignment_pairs(pf, tem, grid_f, rw.best.spec).reset_index(drop=True),
                                          alignment_pairs(pw, tem, grid_w, rw.best.spec).reset_index(drop=True),
                                          check_exact=True)
        sw = suggest_main_feature(df, feats, tem, top=None)
        sf = suggest_main_feature(few.df, feats, tem, top=None, facts=facts)
        pd.testing.assert_frame_equal(specs_json(sf), specs_json(sw), check_exact=True)
        self.assertEqual(set(sw["level"]) - {""}, {"DIE", "STR"})
        # the main feature the user picks (D-32): its best spec stored and the tables built from it
        for pick in (str(sw["feature"].iloc[0]), feats[-1]):
            g = next(g for g in groups if pick in g.features)
            pw, gw = position_grid(feature_points(df, pick))
            pf, gf = facts.feature_grid(few.df, pick)
            spec = search_alignment(pw, tem, gw, pick).best
            spec_f = search_alignment(pf, tem, gf, pick).best
            if spec is None:
                self.assertIsNone(spec_f)
                continue
            self.assertEqual(spec_f.spec.to_json(), spec.spec.to_json())
            self.assertEqual(spec_f.spec.place_label(), spec.spec.place_label())
            aligns = {k: r.spec for k, r in resolve_alignments(groups, {g.key: (spec.spec, g.features)}, {}).items()}
            mw = build_model_table(df, feats, tem, aligns)
            mf = build_model_table(few.df, feats, tem, aligns)
            pd.testing.assert_frame_equal(mf.df, mw.df, check_exact=True)
            dw = build_die_table(df, feats, tem, alignments=aligns)
            dfew = build_die_table(few.df, feats, tem, alignments=aligns)
            tk = tem[KEYS].drop_duplicates().astype({"LOTID": str, "WAFERID": str})
            pd.testing.assert_frame_equal(dfew.df.merge(tk, on=KEYS).reset_index(drop=True),
                                          dw.df.merge(tk, on=KEYS).reset_index(drop=True), check_exact=True)
        print("\n[align facts] %s: %d of %d rows; %s" % (what, len(few.df), len(df), "; ".join(lines[:3])), end="")
        return facts


class RealTest(_Base):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix="semlab_alignfacts_")
        data = os.path.join(cls.dir, "data")
        tems = []
        for i, r in enumerate(synth.project_csvs()):
            synth.write_csv(r.sem, os.path.join(data, "sem", "P%d.csv" % i))
            tems.append(r.case("grid_row")[0])
        cls.ws = Workspace(os.path.join(cls.dir, "ws"))
        cls.ws.scan_source(cls.ws.add_source(data))
        cls.tem = synth.on_collection(cls.ws, pd.concat(tems, ignore_index=True))   # W5: the collection's wafers

    def test_same_alignment_all_and_few_dies(self):
        self.same_alignment(self.tem, "LE500", "real LE500 grid_row")
        self.same_alignment(few_tem(self.tem), "LE500", "real LE500, 3 dies a wafer")

    def test_chance_level_on_unrelated_tem(self):
        """R-2: TEM unrelated to SEM (values shuffled over every die and structure): the facts give today's
        result, and the best of the candidates stays under the chance level for that many candidates."""
        tem = self.tem.copy()
        tem["TEM"] = np.random.RandomState(5).permutation(tem["TEM"].to_numpy())
        df, feats, _ = self.whole("LE500")
        facts = self.ws.collection_facts(ALL_SEM, carearea="LE500")
        few = self.ws.load_sem_collection(ALL_SEM, features="union", carearea="LE500", dies=tem)
        pw, gw = position_grid(feature_points(df, "GLR_FSW_L0"))
        pf, gf = facts.feature_grid(few.df, "GLR_FSW_L0")
        rw, rf = search_alignment(pw, tem, gw, "GLR_FSW_L0"), search_alignment(pf, tem, gf, "GLR_FSW_L0")
        self.assertEqual(summary(rf), summary(rw))
        self.assertEqual(rf.best.r2_chance, rw.best.r2_chance)
        self.assertEqual(rf.n_candidates, rw.n_candidates)
        self.assertLess(rf.best.r2, rf.best.r2_chance)
        # by_die: alpha 0.05 per die lets about one in twenty through (R-20); the seed is fixed and the
        # binomial bound for 60 dies at a 0.001 failure chance is 9 (contract-statistics/scripts/chance_bound.py)
        self.assertEqual(len(rf.by_die), 60)
        self.assertLessEqual(int(rf.by_die["determined"].sum()), 9)
        print("\n[align facts] shuffled TEM: best R2 %.3f under chance %.3f of %d candidates; %d of %d dies "
              "determined" % (rf.best.r2, rf.best.r2_chance, rf.n_candidates, int(rf.by_die["determined"].sum()),
                              len(rf.by_die)), end="")

    def test_facts_are_kept_and_built_again(self):
        ws = self.ws
        facts = ws.collection_facts(ALL_SEM, carearea="LE500")
        self.assertIsInstance(facts, CollectionFacts)
        path = os.path.join(ws.root, FACTS, facts.key + ".pkl")
        self.assertTrue(os.path.isfile(path))
        size = os.path.getsize(path)
        t = time.perf_counter()
        again = ws.collection_facts(ALL_SEM, carearea="LE500")
        warm = time.perf_counter() - t
        self.assertEqual(again.key, facts.key)
        self.assertEqual(ws.collection_facts(ALL_SEM, carearea="LE500", features="common").key == facts.key, False)
        for bad in (b"not a pickle", None):
            if bad is None:
                with open(path, "rb") as fh:
                    obj = pickle.load(fh)
                obj.version = "0"
                with open(path, "wb") as fh:
                    pickle.dump(obj, fh)
            else:
                with open(path, "wb") as fh:
                    fh.write(bad)
            rebuilt = ws.collection_facts(ALL_SEM, carearea="LE500")
            self.assertEqual(rebuilt.version, COLLECTION_FACTS_VERSION)
            with open(path, "rb") as fh:
                self.assertEqual(pickle.load(fh).version, COLLECTION_FACTS_VERSION)
            self.assertEqual([g.features for g in rebuilt.groups], [g.features for g in facts.groups])
        print("\n[align facts] facts file %.0f KB for %d rows, %d features, %d groups; warm read %.3f s"
              % (size / 1024.0, facts.n_rows, len(facts.filled), len(facts.groups), warm), end="")

    def test_die_rows(self):
        """collection_die_rows: the rows of a die as the whole collection holds them, from its member only."""
        ws = self.ws
        whole = ws.load_sem_collection(ALL_SEM, features="union", carearea="LE500")
        dies = whole.df[KEYS].drop_duplicates().iloc[[0, 7, -1]]
        got = ws.collection_die_rows(ALL_SEM, dies, carearea="LE500")
        on = whole.df[KEYS].astype({"LOTID": str, "WAFERID": str}).merge(
            dies.astype({"LOTID": str, "WAFERID": str}).assign(_t=1), on=KEYS, how="left")["_t"].notna().to_numpy()
        ref = whole.df.loc[on].reset_index(drop=True)
        self.assertEqual(list(got.columns), list(ref.columns))
        cat = ["SOURCE", "LOTID", "WAFERID", "CAREAREA"]
        pd.testing.assert_frame_equal(got.astype({c: str for c in cat}), ref.astype({c: str for c in cat}),
                                      check_exact=True)
        facts = ws.collection_facts(ALL_SEM, carearea="LE500")
        pw = position_grid(feature_points(add_local_coords(whole.df)[0], "GLR_FSW_L0"))[0]
        pf = facts.feature_grid(got, "GLR_FSW_L0")[0]
        pd.testing.assert_frame_equal(pf.astype({c: str for c in ("LOTID", "WAFERID", "CAREAREA")}),
                                      pw.loc[pw.set_index(KEYS).index.isin(pf.set_index(KEYS).index)]
                                      .reset_index(drop=True).astype({c: str for c in ("LOTID", "WAFERID", "CAREAREA")}),
                                      check_exact=True)
        self.assertEqual(len(ws.collection_die_rows(ALL_SEM, dies.assign(XINDEX=99), carearea="LE500")), 0)


class PerWaferEdgeTest(_Base):
    """qa's per_wafer_edge preset (two care areas, site averages, a code column on every row)."""

    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix="semlab_alignfacts_")
        root, truth = synth.fixture_tree("per_wafer_edge")       # shared, read only
        parts = []
        for key in truth["wafer_order"]:
            e = truth["wafers"][key]
            if not e["tem_file"]:
                continue
            path = os.path.join(root, e["tem_file"])
            m = sniff_tem_csv(path).mapping
            m.default_lot, m.default_wafer = key.split("|")
            parts.append(load_tem_csv(path, m))
        cls.ws = Workspace(synth.workspace_copy("per_wafer_edge", os.path.join(cls.dir, "ws")))   # a copy of the shared one
        cls.tem = synth.on_collection(cls.ws, pd.concat(parts, ignore_index=True))   # W5: the collection's wafers

    def test_both_care_areas(self):
        for ca in ("500", "1000"):
            facts = self.same_alignment(few_tem(self.tem, 4), ca, "per_wafer_edge %s, 4 dies a wafer" % ca)
            self.assertIn("site", [g.layout for g in facts.groups])


if __name__ == "__main__":
    unittest.main()
