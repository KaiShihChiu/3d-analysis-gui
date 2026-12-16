"""W6-data-where-tidy (decision D-48; E-427, E-428): one path for the rows condition.

1. `inference_output(..., where=)`: under a condition the output holds the rows of the care area the condition keeps
   (`filter_rows` on the loaded frame), in the order of before; `where=None` is the output of before (the scratch
   comparison against the code before is in the hand-off; here: None and {} give the same frame).
2. Facts (or a plan, or rows, or points) of one condition given with another are refused with ConditionError, a
   ValueError and a DataError, naming both conditions; every row's facts with a condition (the D-44 path) included.

qa's `by_dataset` preset (tools.synth, shared tree; see test_meta_filter): 6 csv, RECIPE A on 5 of the 16 dies and B
on the others in every csv, TOOL one value per csv."""
import unittest

import numpy as np
import pandas as pd

from semlab.data import (ALL_SEM, AlignmentError, ConditionError, DataError, build_die_table, build_model_table,
                         build_predict_table, filter_rows, inference_output, search_alignment, suggest_main_feature)
from semlab.data import inference as I
from semlab.data.rows import WHERE_ATTR
from tests.data.test_few_dies import aligns_for
from tests.data.test_scope_rows import A, CA, KEYS, _Base

B = {"RECIPE": ["B"]}


def _prediction(pt, feats):
    d = pt.df.copy()
    v = pd.to_numeric(d[feats[0]], errors="coerce").to_numpy(dtype=np.float64)
    d["TEM_PRED"] = 20.0 + v + 0.001 * d["XINDEX"].astype(float) + 0.0001 * d["YINDEX"].astype(float)
    d["SEEN"] = np.where(d["XINDEX"].to_numpy() % 2 == 0, "train", "new")
    return d


class InferenceWhereTest(_Base):
    def _out(self, table, tem, feats, aligns, **kw):
        pt = build_predict_table(table.df, feats, aligns, {}, positions="all", tem=tem)
        return pt, _prediction(pt, feats), dict(tem=tem, alignments=aligns, wafer_alignments={},
                                                extra={"MODEL": "m", "LEVEL": "STR"}, carearea=CA, **kw)

    def test_the_output_holds_the_kept_rows(self):
        ws = self.ws
        tem = self.tem()
        whole = ws.load_sem_collection(ALL_SEM, features="union", carearea=CA)
        feats = list(whole.features)
        aligns = aligns_for(whole.df, feats)
        pt, pdf, kw = self._out(whole, tem, feats, aligns)
        plain = inference_output(whole, pdf, **kw)
        # None and {} are the output of before (attrs too)
        for none in ({}, None):
            again = inference_output(whole, pdf, where=none, **kw)
            pd.testing.assert_frame_equal(again, plain, check_exact=True)
            self.assertEqual(again.attrs, plain.attrs)
        # a frame of every row with where=A: the rows of the output the condition keeps (the file's own RECIPE
        # cells, what builder-ui's _kept_rows filtered), in the same order, the same values
        got = inference_output(whole, pdf, where=A, **kw)
        want = filter_rows(plain, A).reset_index(drop=True)
        self.assertGreater(len(want), 0)
        self.assertLess(len(want), len(plain))
        self.assertEqual(list(got.columns), list(want.columns))
        pd.testing.assert_frame_equal(got, want, check_exact=True)
        self.assertEqual(got.attrs[WHERE_ATTR], [["RECIPE", ["A"]]])
        self.assertEqual(got.attrs["rows_not_kept"], len(plain) - len(got))
        self.assertEqual(got.attrs["warnings"], plain.attrs["warnings"])     # other care areas: the same count
        self.assertEqual(got.attrs["columns_by_source"], plain.attrs["columns_by_source"])
        self.assertEqual(sorted(set(got["SOURCE"])), sorted(set(plain["SOURCE"])))
        # the frame read under the condition: the same rows; its predictions are those of the kept rows' tables
        wl = ws.load_sem_collection(ALL_SEM, features="union", carearea=CA, where=A)
        ptw, pdfw, kww = self._out(wl, tem, feats, aligns)
        before = inference_output(wl, pdfw, **kww)            # every row of the care area, the others empty
        gw = inference_output(wl, pdfw, where=A, **kww)
        pd.testing.assert_frame_equal(gw, filter_rows(before, A).reset_index(drop=True), check_exact=True)
        file_cols = [c for c in got.columns if c not in I.APPENDED and c not in ("MODEL", "LEVEL")]
        self.assertEqual(list(gw.columns), list(got.columns))
        pd.testing.assert_frame_equal(gw[file_cols], got[file_cols], check_exact=True)   # the same csv rows
        self.assertTrue(np.isfinite(gw["TEM_PRED"].to_numpy(dtype=float)).any())
        self.assertTrue((gw["SEEN"].isin(["train", "new"])).all())
        # what the progress line counts: the rows written
        said = []
        inference_output(wl, pdfw, where=A, progress=lambda f, m="": said.append(m), **kww)
        self.assertEqual(said[-1], "Inference output: %d rows" % len(gw))
        # refused: rows read under another condition; a column the rows lack
        with self.assertRaises(ConditionError) as cm:
            inference_output(wl, pdfw, where=B, **kww)
        self.assertIsInstance(cm.exception, ValueError)
        self.assertIn("RECIPE = A", str(cm.exception))
        self.assertIn("RECIPE = B", str(cm.exception))
        with self.assertRaises(DataError):
            inference_output(whole, pdf, where={"NOPE": ["x"]}, **kw)
        # a value no row has: an output of no row, with the columns
        none = inference_output(whole, pdf, where={"RECIPE": ["Z"]}, **kw)
        self.assertEqual((len(none), none.attrs["rows_not_kept"]), (0, len(plain)))
        print("\n[where output] RECIPE A at %s: %d of %d rows written, equal to the output of every row filtered "
              "(%d cells); the frame read under A: the same %d rows" % (CA, len(got), len(plain), got.size, len(gw)),
              end="")

    def test_a_member_under_the_condition_with_its_predict_table(self):
        ws = self.ws
        tem = self.tem()
        plan = ws.collection_plan(ALL_SEM, carearea=CA, where=A)
        did, name = plan.sources[2]
        m = ws.load_sem_member(plan, did, where=A)
        feats = list(plan.features)
        aligns = aligns_for(ws.load_sem_collection(ALL_SEM, features="union", carearea=CA, where=A).df, feats)
        pt, pdf, kw = self._out(m, tem, feats, aligns)
        a = inference_output(m, pdf, where=A, **kw)
        b = inference_output(m, pdf, where=A, predict_table=pt, **kw)
        pd.testing.assert_frame_equal(a, b, check_exact=True)
        pd.testing.assert_frame_equal(a, filter_rows(inference_output(m, pdf, **kw), A).reset_index(drop=True),
                                      check_exact=True)
        self.assertEqual(set(a["SOURCE"]), {name})
        self.assertEqual(len(a), len(m.df))


class FactsAndConditionAgreeTest(_Base):
    def test_every_rows_facts_with_a_condition_are_refused(self):
        ws = self.ws
        tem = self.tem()
        whole = ws.collection_facts(ALL_SEM, carearea=CA, features="union")
        fa = ws.collection_facts(ALL_SEM, carearea=CA, features="union", where=A)
        few = ws.load_sem_collection(ALL_SEM, features="union", carearea=CA, dies=tem, facts=fa, where=A)
        plain = ws.load_sem_collection(ALL_SEM, features="union", carearea=CA, dies=tem, facts=whole)
        feats = list(fa.filled)
        aligns = aligns_for(ws.load_sem_collection(ALL_SEM, features="union", carearea=CA, where=A).df, feats)
        pick = few.df[KEYS].drop_duplicates().iloc[[0]]
        calls = {
            "load_sem_collection": lambda f, w: ws.load_sem_collection(ALL_SEM, features="union", carearea=CA, dies=tem,
                                                                       facts=f, where=w),
            "collection_die_rows": lambda f, w: ws.collection_die_rows(ALL_SEM, pick, carearea=CA, features="union",
                                                                       facts=f, where=w),
            "build_model_table": lambda f, w: build_model_table(few.df, feats, tem, aligns, facts=f, where=w),
            "build_die_table": lambda f, w: build_die_table(few.df, feats, tem, alignments=aligns, facts=f, where=w),
            "build_predict_table": lambda f, w: build_predict_table(few.df, feats, aligns, positions="all", tem=tem,
                                                                    facts=f, where=w),
            "suggest_main_feature": lambda f, w: suggest_main_feature(few.df, feats, tem, facts=f, where=w),
        }
        n = 0
        for what, call in calls.items():
            for facts, where, said in ((whole, A, ("every row", "RECIPE = A")), (fa, None, ("RECIPE = A", "every row")),
                                       (fa, B, ("RECIPE = A", "RECIPE = B")), (whole, B, ("every row", "RECIPE = B"))):
                with self.assertRaises(ConditionError, msg=what) as cm:
                    call(facts, where)
                self.assertIsInstance(cm.exception, ValueError)
                self.assertIsInstance(cm.exception, DataError)
                for s in said:
                    self.assertIn(s, str(cm.exception), what)
                n += 1
            call(fa, A)                                               # the same condition: taken
            call(fa, {"RECIPE": "A"})                                 # spelled otherwise, the same rows
        # no condition with every row's facts: as before (None and {})
        ws.load_sem_collection(ALL_SEM, features="union", carearea=CA, dies=tem, facts=whole, where={})
        build_model_table(plain.df, feats, tem, aligns_for(plain.df, feats), facts=whole)
        # a plan of every row takes no condition
        plan = ws.collection_plan(ALL_SEM, carearea=CA)
        with self.assertRaises(ConditionError):
            ws.load_sem_member(plan, plan.sources[0][0], where=A)
        # rows read under a condition on every row's facts' grid, and those points searched under it
        with self.assertRaises(ConditionError):
            whole.feature_grid(few.df, feats[0])
        pts, grid = whole.feature_grid(plain.df, feats[0])
        self.assertEqual(pts.attrs[WHERE_ATTR], [])
        search_alignment(pts, tem, grid, feats[0], where={})
        search_alignment(pts, tem, grid, feats[0])
        with self.assertRaises(AlignmentError) as cm:
            search_alignment(pts, tem, grid, feats[0], where=A)
        self.assertIsInstance(cm.exception, ConditionError)
        self.assertIsInstance(cm.exception, ValueError)
        print("\n[where agree] %d calls of %d functions refused (every row's facts with RECIPE A, A's facts with "
              "none or B, every row's with B), each naming both; the same condition taken" % (n, len(calls)), end="")


if __name__ == "__main__":
    unittest.main()
