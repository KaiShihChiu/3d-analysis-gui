"""Acceptance D: alignment (docs/spec/acceptance.md), on GLR_FSW_L0, care area LE500, pooled over every
die with TEM, on the `small` and the `real` fixtures."""
import os
import unittest

import numpy as np

from tests.e2e import _support as S
from tools.synth import verify

DATA = "semlab.data"
NAMES = ("load_sem_csv", "expand_careareas", "add_local_coords", "feature_points", "position_grid",
         "sniff_tem_csv", "load_tem_csv", "search_alignment", "AlignmentSpec")
REUSE = NAMES + ("Workspace", "location_groups", "resolve_alignments", "build_model_table")
# the care area every frame of this file is filtered to (S.sem_frame's default); the workspace's alignment
# methods take it as part of their key (decision D-27), and with two care areas in the csv `None` raises
CA = "LE500"


def cases(data, presets=("small", "real")):
    """(preset, name, info, df, tem) for every TEM file of the presets, with its own SEM frame. A file that
    names its csv in a Dataset column (real's grid_row_by_csv, no lot or wafer column) is matched through a
    collection only (Workspace.tem_for): it is shown by E27's tests, not by a search on a bare frame."""
    for preset in presets:
        root, truth = S.fixture(preset)
        for name, info in sorted(truth["tem_files"].items()):
            if info.get("dataset_column"):
                continue
            df, _ = S.sem_frame(data, root, truth, files=S.sem_files_of(truth, name))
            yield preset, name, info, df, S.tem_values(data, root, truth, name)


class AlignmentTest(unittest.TestCase):

    def test_D1_pooled_search_finds_truth_for_each_tem_file(self):
        data = S.need(DATA, *NAMES)
        for preset, name, info, df, tem in cases(data):
            with self.subTest(preset=preset, file=name):
                res = S.search(data, df, tem)
                self.assertIsNotNone(res.best, res.messages)
                self.assertTrue(S.same_spec(res.best.spec, info["expected"]),
                                "%s: best %s, expected %s" % (name, res.best.spec, info["expected"]))
                print("\n  %-6s %-18s %-32s R2 %.3f  n %5d  of %4d candidates" % (
                    preset, name, res.best.spec.label(), res.best.r2, res.best.n_pairs,
                    getattr(res, "n_candidates", -1)), end="")

    def test_D2_best_above_0_8_wrong_series_below_0_5(self):
        data = S.need(DATA, *NAMES)
        for preset, name, info, df, tem in cases(data):
            with self.subTest(preset=preset, file=name):
                res = S.search(data, df, tem)
                self.assertGreater(res.best.r2, 0.8)
                e = info["expected"]
                self.assertAlmostEqual(res.best.r2, info["check"]["best_r2"], delta=0.02,
                                       msg="the product's R2 differs from qa's numpy check")
                if e["kind"] == "die":
                    continue
                wrong = [c.r2 for c in res.candidates if not (c.spec.axis == e["axis"] and c.spec.index == e["index"])]
                if wrong:
                    self.assertLess(max(wrong), 0.5)

    def test_D3_single_die_search_agrees_for_10_of_12(self):
        data = S.need(DATA, *NAMES)
        for preset, name in (("small", "tem_forward"), ("real", "grid_row")):
            root, truth = S.fixture(preset)
            df, _ = S.sem_frame(data, root, truth, files=S.sem_files_of(truth, name))
            tem = S.tem_values(data, root, truth, name)
            expected = truth["tem_files"][name]["expected"]
            lot, wafer = truth["wafers"][0]
            pooled = S.search(data, df, tem)
            agree, differ = 0, []
            for x, y in truth["geometry"]["tem_dies"]:
                res = S.search(data, df, tem, die=(lot, wafer, x, y))
                if res.best is not None and S.same_spec(res.best.spec, expected):
                    agree += 1
                else:
                    differ.append((x, y))
            self.assertGreaterEqual(agree, 10, "dies whose own best differs: %s" % differ)
            by_die = pooled.by_die[(pooled.by_die.LOTID == lot) & (pooled.by_die.WAFERID == wafer)]
            flagged = {(int(r.XINDEX), int(r.YINDEX)) for r in by_die.itertuples()
                       if not r.agrees and getattr(r, "determined", True)}
            self.assertTrue(flagged <= set(differ), "flagged %s, own best differs %s" % (flagged, differ))
            print("\n  %s %s %s/%s: %d of 12 dies agree on their own; disagreeing %s" % (
                preset, name, lot, wafer, agree, differ), end="")

    def test_D4_negative_slope_sign_hides_the_truth(self):
        data = S.need(DATA, *NAMES)
        root, truth = S.fixture("small")
        df, _ = S.sem_frame(data, root, truth)
        tem = S.tem_values(data, root, truth, "tem_forward")
        expected = truth["tem_files"]["tem_forward"]["expected"]
        res = S.search(data, df, tem, slope_sign=-1)
        self.assertFalse(any(S.same_spec(c.spec, expected) for c in res.candidates))
        self.assertTrue(all(c.slope < 0 for c in res.candidates))

    def test_D5_alignment_stored_and_kept_after_reopen(self):
        """Contract level: the pairs that label the diagram, and the stored alignment surviving a reopen
        of the workspace. The tab itself waits for the App test hook (contracts.md 4, wave 3)."""
        data = S.need(DATA, *(NAMES + ("Workspace", "alignment_pairs", "location_groups")))
        root, truth = S.fixture("small")
        df, features = S.sem_frame(data, root, truth)
        tem = S.tem_values(data, root, truth, "tem_forward")
        res = S.search(data, df, tem)
        lot, wafer = truth["wafers"][0]
        x, y = truth["geometry"]["tem_dies"][0]
        points, grid = data.position_grid(data.feature_points(df, "GLR_FSW_L0"))
        pairs = data.alignment_pairs(points, tem, grid, res.best.spec, die=(lot, wafer, x, y))
        self.assertEqual(list(pairs["STRUCTURE"]), ["T1", "T2", "T3", "T4", "T5", "T6"])
        self.assertEqual(list(pairs["ROW"]), [0] * 6)
        self.assertEqual(list(pairs["COL"]), list(range(6)))
        path = os.path.join(S.tmpdir(), "ws")
        ws = data.Workspace(path)
        try:
            ws.scan_source(ws.add_source(os.path.join(root, "sem")))
            sem_id = int(ws.sem_datasets()["id"].iloc[0])
            tem_id = ws.create_tem_dataset("tem_forward", tem, ["T%d" % i for i in range(1, 7)], origin="file")
            group = S.group_a(data, df, features)
            ws.save_alignment(tem_id, sem_id, group.key, res.best.spec,
                              score={"r2": float(res.best.r2), "n_pairs": int(res.best.n_pairs)}, source="user",
                              carearea=CA)
        finally:
            ws.close()
        ws = data.Workspace(path)
        try:
            defaults, overrides = ws.alignments(tem_id, sem_id, carearea=CA)
        finally:
            ws.close()
        self.assertEqual(defaults.get(group.key), res.best.spec)
        self.assertEqual(overrides, {})


class ProjectReuseTest(unittest.TestCase):
    """D6 to D9 at the level of the contract calls (the tab's wording waits for the App test hook)."""

    @classmethod
    def setUpClass(cls):
        cls.root, cls.truth = S.fixture("real")

    def project(self, data):
        """A workspace with the real fixture scanned, TEM datasets made, and the project's alignment of
        group A stored from the search of grid_row.csv on LOT01's two csv (LOT01_W01, LOT01_W02)."""
        path = os.path.join(S.tmpdir(), "ws")
        ws = data.Workspace(path)
        ids = {}
        try:
            for sub in ("sem", "line"):                        # real's grid csv and its line csv (W6)
                ws.scan_source(ws.add_source(os.path.join(self.root, sub)))
            sem = ws.sem_datasets()
            ids["sem"] = {n: int(i) for n, i in zip(sem["name"], sem["id"])}
            ids["tem"] = {}
            for name in ("grid_row", "grid_row_lot02", "grid_row_lot03", "line_part"):
                v = S.tem_values(data, self.root, self.truth, name)
                ids["tem"][name] = ws.create_tem_dataset(name, v, self.truth["tem_files"][name]["structures"],
                                                         origin="file")
            df, features = S.sem_frame(data, self.root, self.truth, files=S.former_files(self.truth, "LOT01_grid"))
            res = S.search(data, df, S.tem_values(data, self.root, self.truth, "grid_row"))
            group = S.group_a(data, df, features)
            ws.save_project_alignment(group.key, res.best.spec, group.features,
                                      score={"r2": float(res.best.r2)}, source="user", carearea=CA)
        finally:
            ws.close()
        return path, ids, res.best.spec

    def resolved(self, data, ws, ids, sem_rel, tem_name):
        df, features = S.sem_frame(data, self.root, self.truth, files=[sem_rel])
        name = os.path.basename(sem_rel)[:-4]
        pair, _ = ws.alignments(ids["tem"][tem_name], ids["sem"][name], carearea=CA)
        groups = data.location_groups(df, features)
        return (data.resolve_alignments(groups, ws.project_alignments(carearea=CA), pair),
                S.group_a(data, df, features), pair)

    def test_D6_project_alignment_is_the_default(self):
        data = S.need(DATA, *(REUSE + ("ResolvedAlignment",)))
        path, ids, spec = self.project(data)
        self.assertTrue(S.same_spec(spec, self.truth["project"]["group_a"]["spec"]))
        ws = data.Workspace(path)
        try:
            got = [self.resolved(data, ws, ids, r, "grid_row_lot02") for r in S.former_files(self.truth, "LOT02_grid")]
        finally:
            ws.close()
        for res, group, pair in got:                     # LOT02_W01 and LOT02_W02, each its own csv
            self.assertEqual(pair, {})
            self.assertEqual(res[group.key].origin, "project")
            self.assertEqual(res[group.key].spec, spec)
        res, group, _ = got[0]
        df, features = S.sem_frame(data, self.root, self.truth, files=S.former_files(self.truth, "LOT02_grid"))
        tem = S.tem_values(data, self.root, self.truth, "grid_row_lot02")
        mt = data.build_model_table(df, features, tem, {k: r.spec for k, r in res.items()})
        info = self.truth["tem_files"]["grid_row_lot02"]
        self.assertEqual(len(mt.df), info["model_rows"])
        self.assertEqual(int(mt.df["GLR_FSW_L0"].notna().sum()), info["model_rows_with_sem"])
        search = S.search(data, df, tem)
        inherited = [c for c in search.candidates if c.spec == spec][0]
        print("\n  LOT02_W01, LOT02_W02 inherit %s (origin project): R2 %.3f on LOT02, %d table rows" % (
            spec.label(), inherited.r2, len(mt.df)), end="")
        self.assertGreater(inherited.r2, 0.8)
        self.assertAlmostEqual(inherited.r2, self.truth["former"]["LOT02_grid"]["inherited_r2"], delta=0.02)

    def test_D7_local_alignment_is_a_choice_and_stays_local(self):
        data = S.need(DATA, *REUSE)
        path, ids, spec = self.project(data)
        other = data.AlignmentSpec(kind="series", axis="row", index=7, reverse=False, offset=3)
        ws = data.Workspace(path)
        try:
            _, group, _ = self.resolved(data, ws, ids, "sem/LOT02_W01.csv", "grid_row_lot02")
            ws.save_alignment(ids["tem"]["grid_row_lot02"], ids["sem"]["LOT02_W01"], group.key, other,
                              carearea=CA)
        finally:
            ws.close()
        ws = data.Workspace(path)                                  # survives reopening
        try:
            res02, _, _ = self.resolved(data, ws, ids, "sem/LOT02_W01.csv", "grid_row_lot02")
            res02b, _, pair02b = self.resolved(data, ws, ids, "sem/LOT02_W02.csv", "grid_row_lot02")
            res01, _, pair01 = self.resolved(data, ws, ids, "sem/LOT01_W01.csv", "grid_row")
            project = ws.project_alignments(carearea=CA)
        finally:
            ws.close()
        self.assertEqual((res02[group.key].origin, res02[group.key].spec), ("pair", other))
        # local to its csv: the other csv of the same lot keeps the project's
        self.assertEqual(pair02b, {})
        self.assertEqual((res02b[group.key].origin, res02b[group.key].spec), ("project", spec))
        self.assertEqual(pair01, {})
        self.assertEqual((res01[group.key].origin, res01[group.key].spec), ("project", spec))
        self.assertEqual(project[group.key][0], spec)
        ws = data.Workspace(path)
        try:
            ws.delete_alignment(ids["tem"]["grid_row_lot02"], ids["sem"]["LOT02_W01"], group.key, carearea=CA)
        finally:
            ws.close()
        ws = data.Workspace(path)
        try:
            back, _, _ = self.resolved(data, ws, ids, "sem/LOT02_W01.csv", "grid_row_lot02")
        finally:
            ws.close()
        self.assertEqual((back[group.key].origin, back[group.key].spec), ("project", spec))

    def test_D8_reuse_is_checked_not_assumed(self):
        data = S.need(DATA, *REUSE)
        path, ids, spec = self.project(data)
        ws = data.Workspace(path)
        try:
            res03, group, _ = self.resolved(data, ws, ids, "sem/LOT03_W01.csv", "grid_row_lot03")
            res_line, group_line, _ = self.resolved(data, ws, ids, "line/LOT04_W01.csv", "line_part")
        finally:
            ws.close()
        self.assertEqual((res03[group.key].origin, res03[group.key].spec), ("project", spec))
        df, features = S.sem_frame(data, self.root, self.truth, files=["sem/LOT03_W01.csv"])
        tem = S.tem_values(data, self.root, self.truth, "grid_row_lot03")
        search = S.search(data, df, tem)
        own = self.truth["sem_files"]["sem/LOT03_W01.csv"]
        inherited = [c for c in search.candidates if c.spec == spec]
        inherited_r2 = inherited[0].r2 if inherited else float("nan")
        print("\n  LOT03_W01 (28 rows): inherited %s R2 %.3f, own best %s R2 %.3f" % (
            spec.label(), inherited_r2, search.best.spec.label(), search.best.r2), end="")
        self.assertTrue(S.same_spec(search.best.spec, own["own_best"]))
        self.assertFalse(inherited_r2 >= 0.5)
        # the line csv has no row 7: TEM rows are kept, group A's features empty, one warning
        dfl, fl = S.sem_frame(data, self.root, self.truth, files=S.former_files(self.truth, "LOT01_line"))
        teml = S.tem_values(data, self.root, self.truth, "line_part")
        mt = data.build_model_table(dfl, fl, teml, {k: r.spec for k, r in res_line.items()})
        self.assertEqual(len(mt.df), self.truth["tem_files"]["line_part"]["n_values"])
        self.assertEqual(int(mt.df["GLR_FSW_L0"].notna().sum()), 0)
        warn = [w for w in mt.report["warnings"] if "7" in w]
        self.assertEqual(len(warn), 1, mt.report["warnings"])
        print("\n  LOT04 (line) with row 7: %d rows kept, warning: %s" % (len(mt.df), warn[0]), end="")

    def test_D9_fixed_series(self):
        data = S.need(DATA, *(NAMES + ("AlignmentError",)))
        df, _ = S.sem_frame(data, self.root, self.truth, files=S.former_files(self.truth, "LOT01_grid"))
        tem = S.tem_values(data, self.root, self.truth, "grid_row_reversed")
        res = S.search(data, df, tem, only=("row", 7))
        expected = self.truth["tem_files"]["grid_row_reversed"]["expected"]
        # acceptance.md D9 says offset +3; the file holds columns 2..17 reversed, so +2 (truth.json)
        self.assertTrue(S.same_spec(res.best.spec, expected), "%s, expected %s" % (res.best.spec, expected))
        self.assertTrue(all(c.spec.axis == "row" and c.spec.index == 7 for c in res.candidates))
        self.assertEqual(res.n_candidates, 2 * (20 - 16 + 1))
        with self.assertRaises(data.AlignmentError):
            S.search(data, df, tem, only=("row", 30))

    def test_D10_chance_level(self):
        data = S.need(DATA, *NAMES)
        df, _ = S.sem_frame(data, self.root, self.truth, files=S.former_files(self.truth, "LOT01_grid"))
        tem = S.tem_values(data, self.root, self.truth, "grid_row")
        true = S.search(data, df, tem)
        self.assertGreater(true.best.r2, true.best.r2_chance)
        shuffled = tem.copy()
        shuffled["TEM"] = np.random.RandomState(5).permutation(shuffled["TEM"].values)
        res = S.search(data, df, shuffled)
        print("\n  true: R2 %.3f vs chance %.3f; shuffled: best R2 %.3f vs chance %.3f" % (
            true.best.r2, true.best.r2_chance, res.best.r2, res.best.r2_chance), end="")
        self.assertLess(res.best.r2, res.best.r2_chance)
        self.assertTrue(any("chance" in m for m in res.messages), res.messages)
        lot, wafer = self.truth["wafers"][0]
        x, y = self.truth["geometry"]["tem_dies"][0]
        one = tem[(tem.LOTID == lot) & (tem.WAFERID == wafer) & (tem.XINDEX == x) & (tem.YINDEX == y)
                  & (tem.ORD < 6)]
        res1 = S.search(data, df, one)
        print("\n  one die, 6 pairs: best R2 %.3f vs chance %.3f" % (res1.best.r2, res1.best.r2_chance), end="")
        self.assertGreater(res1.best.r2, 0.9)
        self.assertLess(res1.best.r2, res1.best.r2_chance)
        self.assertFalse(bool(res1.by_die["determined"].iloc[0]))

    def test_D13_rows_only_columns_only(self):
        """D13 at the level of the contract calls (contracts 1.5 point 10, D-43): `only=("row", None)` finds
        Auto's row with the same score and lists rows only; `("col", None)` lists no row; the choice is
        stored per TEM dataset and care area and survives reopening; the main-feature suggestion keeps to it.
        The Series box of the tab waits for the window test (W5-qa-by-dataset part 3). Expected from qa's
        numpy (truth.json grid_row): the best is row 7; on columns alone every candidate is far below it."""
        data = S.need(DATA, *(NAMES + ("Workspace", "suggest_main_feature")))
        S.need_call(data.Workspace, "set_alignment_series")
        S.need_call(data.Workspace, "alignment_series")
        df, features = S.sem_frame(data, self.root, self.truth, files=S.former_files(self.truth, "LOT01_grid"))
        tem = S.tem_values(data, self.root, self.truth, "grid_row")
        expected = self.truth["tem_files"]["grid_row"]["expected"]
        auto = S.search(data, df, tem)
        rows = S.search(data, df, tem, only=("row", None))
        cols = S.search(data, df, tem, only=("col", None))
        self.assertTrue(S.same_spec(auto.best.spec, expected))
        self.assertEqual(rows.best.spec, auto.best.spec)
        self.assertAlmostEqual(rows.best.r2, auto.best.r2, delta=1e-12)
        self.assertTrue(all(c.spec.axis == "row" for c in rows.candidates))
        self.assertEqual(rows.n_candidates, sum(1 for c in auto.candidates if c.spec.axis == "row"))
        self.assertTrue(cols.candidates, cols.messages)
        self.assertFalse([c for c in cols.candidates if c.spec.axis == "row"])
        self.assertEqual(cols.n_candidates, sum(1 for c in auto.candidates if c.spec.axis == "col"))
        self.assertLess(cols.best.r2, 0.5)
        # qa's numpy over columns alone gives the same best column
        layout = self.truth["sem_files"]["sem/LOT01_W01.csv"]["layout"]
        raw = verify.read_sem([os.path.join(self.root, r) for r in S.former_files(self.truth, "LOT01_grid")])
        cells = verify.group_a_cells(raw, "GLR_FSW_L0", CA, layout)
        info = self.truth["tem_files"]["grid_row"]
        vt = verify.read_tem(os.path.join(self.root, info["path"]), info, info["default_lot"], info["default_wafer"])
        vcol = [c for c in verify.candidates(cells, vt) if c["spec"]["axis"] == "col"][0]
        self.assertAlmostEqual(cols.best.r2, vcol["r2"], delta=0.02)
        print("\n  grid_row: Auto %s R2 %.4f (%d candidates); rows only %s R2 %.4f (%d); columns only %s R2 %.3f "
              "(%d; numpy %.3f)" % (auto.best.spec.label(), auto.best.r2, auto.n_candidates, rows.best.spec.label(),
                                    rows.best.r2, rows.n_candidates, cols.best.spec.label(), cols.best.r2,
                                    cols.n_candidates, vcol["r2"]), end="")
        # the choice is stored with the TEM dataset and the care area, and survives reopening
        path = os.path.join(S.tmpdir(), "ws")
        ws = data.Workspace(path)
        try:
            ws.scan_source(ws.add_source(os.path.join(self.root, "sem")))
            tid = ws.create_tem_dataset("grid_row", tem, info["structures"], origin="file")
            self.assertIsNone(ws.alignment_series(tid, carearea=CA))
            ws.set_alignment_series(tid, CA, ("col", None))
        finally:
            ws.close()
        ws = data.Workspace(path)
        try:
            self.assertEqual(ws.alignment_series(tid, carearea=CA), ("col", None))
            self.assertIsNone(ws.alignment_series(tid, carearea="LE1000"))
            stored = ws.alignment_series(tid, carearea=CA)
        finally:
            ws.close()
        # the suggestion of a main feature passes it: no row series among the specs it lists
        sug = data.suggest_main_feature(df, features, tem, top=None, only=stored)
        specs = [s for s in sug["spec"] if s is not None]
        self.assertTrue(specs)
        self.assertFalse([s for s in specs if getattr(s, "kind", "") == "series" and s.axis == "row"],
                         sug[["feature", "spec"]].to_string())
        sug_rows = data.suggest_main_feature(df, features, tem, top=None, only=("row", None))
        self.assertEqual(str(sug_rows["feature"].iloc[0]), "GLR_FSW_L0")
        self.assertEqual(sug_rows["spec"].iloc[0], auto.best.spec)


if __name__ == "__main__":
    unittest.main()
