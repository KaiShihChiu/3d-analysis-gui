"""semlab.data at the owner's scale (decision D-8): 600 positions per die, 50 dies, the `real` preset of
data-formats.md section 4. Every timing is printed; the budgets of contracts 1.5 **Scale** and of the
W2b brief are asserted."""
import os
import time
import unittest

import numpy as np

from semlab.data import (AlignmentSpec, add_local_coords, build_model_table, expand_careareas, feature_points,
                         load_sem_csv, location_groups, position_grid, search_alignment)
from semlab.data.features import gap_tolerance
from tests._timing import check_budget, quiet_baseline
from tests.data import synth

T = time.perf_counter
SEARCH_BUDGET = 0.5
FULL_BUDGET = 2.0
TABLE_BUDGET = 3.0


def _print(text):
    print("\n[scale] " + text, end="")


class _Layouts(object):
    """Built once per process: the two `real` layouts with and without jitter, after add_local_coords."""
    cache = {}

    @classmethod
    def get(cls, layout, jitter=0.005, carearea="LE500", relation=True, seed=7):
        key = (layout, jitter, carearea, relation, seed)
        if key not in cls.cache:
            R = synth.Real(layout, jitter=jitter, relation=relation, seed=seed)
            df, _ = add_local_coords(R.loaded(carearea))
            cls.cache[key] = (R, df)
        return cls.cache[key]


def one_die(points):
    return points.loc[(points["WAFERID"] == "W01") & (points["XINDEX"] == 0) & (points["YINDEX"] == 0)]


class GridShapeTest(unittest.TestCase):
    """contracts 1.3: the gap-based automatic tolerance gives every listed shape, with and without
    jitter, pooled over 50 dies and for one die."""

    def check(self, df, feature, shape, label):
        pts = feature_points(df, feature)
        _, g = position_grid(pts)
        self.assertEqual((g.n_rows, g.n_cols), shape, "%s pooled (tol %.3g, %.3g)" % (label, g.tol_x, g.tol_y))
        _, g1 = position_grid(one_die(pts))
        self.assertEqual((g1.n_rows, g1.n_cols), shape, "%s one die (tol %.3g, %.3g)" % (label, g1.tol_x, g1.tol_y))

    def test_real_shapes(self):
        for layout, shape in (("grid", (30, 20)), ("line", (1, 600))):
            for jitter in (0.005, 0.0):
                _, df = _Layouts.get(layout, jitter)
                label = "%s jitter %g" % (layout, jitter)
                self.check(df, "GLR_FSW_L0", shape, label)
                self.check(df, "EDGE_RGH_L1", (6, 10), label + " group B")
                self.check(df, "OVL_X", (1, 1), label + " group C")

    def test_real_two_care_areas_pooled(self):
        for layout, shape in (("grid", (30, 20)), ("line", (1, 600))):
            _, df = _Layouts.get(layout, 0.005, None)
            _, g = position_grid(feature_points(df, "GLR_FSW_L0"))
            self.assertEqual((g.n_rows, g.n_cols), shape, layout)
        _, df = _Layouts.get("grid", 0.005, None)
        _, g1 = position_grid(one_die(feature_points(df, "GLR_FSW_L0")))
        self.assertEqual((g1.n_rows, g1.n_cols), (30, 20))

    def test_small_shapes(self):
        wafers = tuple(("LOT01", "W%02d" % w) for w in range(1, 3))
        for jitter in (0.005, 0.0):
            sem, _ = synth.make_data(wafers=wafers, radius=45.0, jitter=jitter)
            df, _ = add_local_coords(synth.as_loaded(sem))
            n_dies = len(df[["WAFERID", "XINDEX", "YINDEX"]].drop_duplicates())
            self.assertGreaterEqual(n_dies, 50)
            label = "small jitter %g" % jitter
            self.check(df, "GLR_FSW_L0", (2, 6), label)
            self.check(df, "EDGE_RGH_L1", (4, 1), label)
            self.check(df, "OVL_X", (1, 1), label)

    def test_rule_parts(self):
        # flat axis: jitter only, under 2 % of the other span
        flat = np.random.RandomState(0).uniform(-0.005, 0.005, 100)
        self.assertGreaterEqual(gap_tolerance(flat, 9.0), np.ptp(flat))
        # no split, exact repeats: half the smallest gap
        rep = np.repeat(np.arange(5) * 2.0, 3)
        self.assertAlmostEqual(gap_tolerance(rep, 0.0), 1.0)
        # gap split: geometric mean of the two gaps around the largest ratio
        vals = np.concatenate([np.arange(4) * 1.0 + e for e in (0.0, 0.01)])
        self.assertAlmostEqual(gap_tolerance(vals, 0.0), np.sqrt(0.01 * 0.99), places=6)
        # returned tolerances are those used
        _, df = _Layouts.get("line")
        _, g = position_grid(feature_points(df, "GLR_FSW_L0"))
        self.assertLess(g.tol_x, 0.015)
        self.assertGreater(g.tol_x, 0.002)


class OneWaferLineTest(unittest.TestCase):
    """W6-data-sample (GAP_RULE 2): one wafer of the 600-line (25 dies, 0.015 apart, jitter 0.005) reads 1 x 600
    alone, in each care area and in both. Its boundary ratio is 1.18 to 1.83 in one care area (under the weak 2),
    its medians 20 times apart; the split is taken because its clusters are positions."""

    def shapes(self, df, label):
        feats = list(synth.FEATURES)
        for ca in ("LE500", "LE1000", None):
            part = df if ca is None else expand_careareas(df, feats, mode="filter", carearea=ca)[0]
            local, _ = add_local_coords(part)
            _, g = position_grid(feature_points(local, "GLR_FSW_L0"))
            self.assertEqual((g.n_rows, g.n_cols), (1, 600), "%s %s (tol %.3g)" % (label, ca, g.tol_x))
            self.assertLess(g.tol_x, 0.005)
            if ca is not None:
                a = [x for x in location_groups(local, feats) if "GLR_FSW_L0" in x.features][0]
                self.assertEqual((a.positions_per_die, a.kind, a.layout), (600, "series", "line"), (label, ca))

    def test_each_wafer_of_the_line(self):
        R = synth.Real("line")
        df = synth.as_loaded(R.sem)
        for w, part in df.groupby("WAFERID", observed=True):
            self.assertEqual(len(part[["XINDEX", "YINDEX"]].drop_duplicates()), 25)
            self.shapes(part, "Real line wafer %s" % w)

    def test_sample_data_line_csv_alone(self):
        folder = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                              "sample_data", "line")
        for name in ("LOT04_W01.csv", "LOT04_W02.csv"):     # qa's C2 case is LOT04_W02, both care areas
            t = load_sem_csv(os.path.join(folder, name))
            self.shapes(t.df, name)

    def test_jitter_only_axes_do_not_split(self):
        # the new branch on axes with no true split: a column of k points a die, x jitter only (not flat: the
        # other span is given as 0). Fixed seeds; over 200 seeds a study split none of them (scratch line_mc.log)
        for n_dies, k in ((5, 4), (25, 4), (25, 10), (200, 10)):
            for seed in range(40):
                rng = np.random.RandomState(seed)
                v = rng.uniform(-0.005, 0.005, n_dies * k)
                codes = np.repeat(np.arange(n_dies), k)
                tol = gap_tolerance(v, 0.0, (codes, n_dies))
                self.assertGreaterEqual(tol, np.ptp(v), (n_dies, k, seed))


class SearchScaleTest(unittest.TestCase):
    """contracts 1.5 **Scale**: the seven TEM cases of `real` give their expected spec within budget."""

    def run_case(self, layout, case, budget):
        R, df = _Layouts.get(layout)
        pts, grid = position_grid(feature_points(df, "GLR_FSW_L0"))
        tem, expected = R.case(case)
        search_alignment(pts, tem.iloc[:50], grid)  # warm numpy paths once
        base = [quiet_baseline()]
        t0 = T()
        res = search_alignment(pts, tem, grid, "GLR_FSW_L0")
        dt = T() - t0
        base.append(quiet_baseline())
        spec = res.best.spec
        _print("search %-18s %d TEM values, %d dies, %4d candidates: %.3f s, best %s (R2 %.3f)"
               % (case, len(tem), res.n_dies_with_tem, res.n_candidates, dt, spec.label(), res.best.r2))
        self.assertEqual((spec.kind, spec.axis, spec.index, spec.reverse, spec.offset), expected, case)
        self._budget = (dt, budget, "[scale] search %s" % case, base)
        return res

    def check_time(self):
        """The budget of the last run_case, checked as each test's last step: a miss on a loaded machine skips
        the test (tests/_timing.py), after every check of the test has run."""
        dt, budget, what, base = self._budget
        check_budget(self, dt, budget, what, base)

    def test_grid_row(self):
        res = self.run_case("grid", "grid_row", SEARCH_BUDGET)
        self.assertGreater(res.n_candidates, 500)
        self.assertEqual(len(res.by_die), 24)
        self.assertGreater(res.by_die["agrees"].mean(), 0.75)
        self.check_time()

    def test_grid_row_reversed(self):
        self.run_case("grid", "grid_row_reversed", SEARCH_BUDGET)
        self.check_time()

    def test_grid_col(self):
        self.run_case("grid", "grid_col", SEARCH_BUDGET)
        self.check_time()

    def test_grid_long(self):
        self.run_case("grid", "grid_long", SEARCH_BUDGET)
        self.check_time()

    def test_grid_row_full(self):
        res = self.run_case("grid", "grid_row_full", SEARCH_BUDGET)
        self.assertEqual(res.best.n_pairs, 480)
        self.check_time()

    def test_grid_row_2dies(self):
        """D-13, the owner's present case: one die on each of two wafers, row 7 whole."""
        res = self.run_case("grid", "grid_row_2dies", SEARCH_BUDGET)
        _print("grid_row_2dies: best %s R2 %.3f, chance level %.3f (%d pairs, %d candidates)"
               % (res.best.spec.label(), res.best.r2, res.best.r2_chance, res.best.n_pairs, res.n_candidates))
        self.assertEqual(res.n_dies_with_tem, 2)
        self.assertGreater(res.best.r2, res.best.r2_chance)
        self.assertFalse(any("not above what chance gives" in m for m in res.messages))
        self.check_time()

    def test_line_part(self):
        res = self.run_case("line", "line_part", SEARCH_BUDGET)
        self.assertGreater(res.n_candidates, 1000)
        self.check_time()

    def test_line_full(self):
        res = self.run_case("line", "line_full", FULL_BUDGET)
        self.assertEqual(res.n_dies_with_tem, 50)
        self.assertEqual(res.best.n_pairs, 30000)
        self.check_time()

    def test_line_full_every_partial_offset(self):
        R, df = _Layouts.get("line")
        pts, grid = position_grid(feature_points(df, "GLR_FSW_L0"))
        tem, _ = R.case("line_full")
        base = [quiet_baseline()]
        t0 = T()
        res = search_alignment(pts, tem, grid, allow_partial=True)
        dt = T() - t0
        base.append(quiet_baseline())
        _print("search line_full allow_partial 30000 TEM values, 50 dies, %d candidates: %.3f s, best %s"
               % (res.n_candidates, dt, res.best.spec.label()))
        self.assertEqual(res.best.spec, AlignmentSpec("series", "row", 0, False, 0))
        self.assertGreater(res.n_candidates, 2000)
        check_budget(self, dt, FULL_BUDGET, "[scale] search line_full allow_partial", base)

    def test_per_die(self):
        res = self.run_case("grid", "per_die", SEARCH_BUDGET)
        self.assertEqual(res.n_candidates, 1)
        self.check_time()

    def test_by_die_equals_search_on_one_die(self):
        R, df = _Layouts.get("grid")
        pts, grid = position_grid(feature_points(df, "GLR_FSW_L0"))
        tem, _ = R.case("grid_col")
        res = search_alignment(pts, tem, grid)
        for i in (0, 7, 19):
            row = res.by_die.iloc[i]
            one = search_alignment(pts, tem, grid, die=(row["LOTID"], row["WAFERID"], int(row["XINDEX"]),
                                                        int(row["YINDEX"])))
            s = one.best.spec
            self.assertEqual((s.axis, s.index, s.reverse, s.offset),
                             (row["axis"], row["index"], bool(row["reverse"]), row["offset"]))
            self.assertAlmostEqual(one.best.r2, row["r2"], places=9)
            self.assertEqual(one.best.n_pairs, row["n_pairs"])

    def test_many_candidates_few_pairs_message(self):
        R, df = _Layouts.get("grid")
        pts, grid = position_grid(feature_points(df, "GLR_FSW_L0"))
        tem, _ = R.case("grid_row")
        tem = tem.loc[tem["ORD"] < 4]
        key = tem.iloc[0]
        res = search_alignment(pts, tem, grid, die=(key["LOTID"], key["WAFERID"], int(key["XINDEX"]),
                                                    int(key["YINDEX"])))
        self.assertGreater(res.n_candidates, 100)
        self.assertTrue(any("rests on 4 pairs" in m for m in res.messages), res.messages)


class DegreesOfFreedomTest(unittest.TestCase):
    """Brief item 3: how high the best *wrong* candidate scores at k pairs per die when TEM has no
    relation to SEM (grid layout, 24 dies; and one die). Printed for the handoff; asserted only loosely."""

    def test_best_wrong_r2(self):
        R, df = _Layouts.get("grid", relation=False)
        pts, grid = position_grid(feature_points(df, "GLR_FSW_L0"))
        dies = R.tem_dies()
        pooled = {}
        for k in (3, 4, 6, 12, 24):
            tem = R._long(dies, [R.position(r, 11) for r in range(3, 3 + k)])  # column 11 (30 rows)
            res = search_alignment(pts, tem, grid)
            key = tem.iloc[0]
            one = search_alignment(pts, tem, grid, die=(key["LOTID"], key["WAFERID"], int(key["XINDEX"]),
                                                        int(key["YINDEX"])))
            pooled[k] = res.best.r2
            _print("no relation, k=%2d pairs per die: best wrong R2 %.3f over 24 dies (%d candidates), "
                   "%.3f for one die" % (k, res.best.r2, res.n_candidates, one.best.r2))
        self.assertLess(max(pooled.values()), 0.5)


class TableScaleTest(unittest.TestCase):
    """Brief item 4: the 66,000-row line frame and the 30,000-row modelling table."""

    def test_frame_steps_and_table(self):
        R = synth.Real("line")
        full = R.loaded(None)
        self.assertGreater(len(full), 65000)
        t0 = T()
        df, _ = add_local_coords(full)
        t_local = T() - t0
        t0 = T()
        groups = location_groups(df, synth.FEATURES)
        t_groups = T() - t0
        t0 = T()
        pv, names = expand_careareas(df, synth.FEATURES, "pivot")
        t_pivot = T() - t0
        self.assertEqual(len(names), 24)
        self.assertEqual([g.positions_per_die for g in groups], [600, 60, 1])
        f, feats = expand_careareas(df, synth.FEATURES, "filter", "LE500")
        tem, _ = R.case("line_full")
        base = [quiet_baseline()]
        t0 = T()
        mt = build_model_table(f, feats, tem, {groups[0].key: AlignmentSpec()})
        t_table = T() - t0
        base.append(quiet_baseline())
        _print("%d rows: add_local_coords %.3f s, location_groups %.3f s, expand_careareas pivot %.3f s; "
               "build_model_table %d rows %.3f s" % (len(full), t_local, t_groups, t_pivot, len(mt.df), t_table))
        self.assertEqual(len(mt.df), 30000)
        self.assertFalse(mt.df["GLR_FSW_L0"].isna().any())
        # the table holds the cell value of the structure's position
        r = mt.df.iloc[12345]
        die = f.loc[(f["WAFERID"] == r["WAFERID"]) & (f["XINDEX"] == r["XINDEX"]) & (f["YINDEX"] == r["YINDEX"])
                    & (f["RELATIVEID"] == int(r["ORD"]) + 1)]
        self.assertAlmostEqual(die["GLR_FSW_L0"].iloc[0], r["GLR_FSW_L0"])
        # last: a miss on a loaded machine skips the test, after every check above has run
        check_budget(self, t_table, TABLE_BUDGET, "[scale] build_model_table, 30,000 rows", base)


class SiteTest(unittest.TestCase):
    """Brief item 5 (decision D-7): one SITE per die now, two per die still right."""

    def table(self, sites):
        sem, tem = synth.make_data(wafers=(("LOT01", "W01"),), sites=sites)
        df, feats = expand_careareas(synth.as_loaded(sem), synth.FEATURES, "filter", "LE500")
        df, _ = add_local_coords(df)
        A, B, C = location_groups(df, feats)
        aligns = {A.key: AlignmentSpec(), B.key: AlignmentSpec(kind="die"), C.key: AlignmentSpec(kind="die")}
        return df, build_model_table(df, feats, tem, aligns)

    def test_one_site_per_die(self):
        df, mt = self.table("die")
        die_site = df.groupby(["XINDEX", "YINDEX"])["SITE"].agg(["min", "max"])
        self.assertTrue((die_site["min"] == die_site["max"]).all())
        m = mt.df.merge(die_site.reset_index(), on=["XINDEX", "YINDEX"])
        self.assertTrue((m["SITE"] == m["min"]).all())
        self.assertEqual(mt.report["site_conflicts"], 0)

    def test_two_sites_per_die(self):
        df, mt = self.table("multi")
        row0 = df.loc[df["GLR_FSW_L0"].notna() & (df["RELATIVEID"] <= 6)].groupby(["XINDEX", "YINDEX"])["SITE"].first()
        m = mt.df.merge(row0.rename("s0").reset_index(), on=["XINDEX", "YINDEX"])
        self.assertTrue((m["SITE"] == m["s0"]).all())
        # groups B and C lie in the die's second site: every row conflicts
        self.assertEqual(mt.report["site_conflicts"], len(mt.df))
        # row 1 of group A also lies in the second site: no conflict with B and C there
        sem, tem = synth.make_data(wafers=(("LOT01", "W01"),), sites="multi")
        df1, feats = expand_careareas(synth.as_loaded(sem), synth.FEATURES, "filter", "LE500")
        df1, _ = add_local_coords(df1)
        A, B, C = location_groups(df1, feats)
        mt2 = build_model_table(df1, feats, tem, {A.key: AlignmentSpec("series", "row", 1), B.key: AlignmentSpec(kind="die")})
        self.assertEqual(mt2.report["site_conflicts"], 0)


if __name__ == "__main__":
    unittest.main()
