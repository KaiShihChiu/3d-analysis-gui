"""Acceptance E22 to E25 (proposed by qa, W3-qa-catchup) at the level of the packages: `semlab.data` and
`semlab.ml` driven directly, no window.

- E22 feature or column of the file (decision D-33; contracts 1.2) and E23 alignment anchors (contracts
  1.5, "A stored alignment names the same structures on any SEM data of its care area") and E24 the
  output's ROW / COL per csv (contracts 1.6, E-155) run on `per_wafer_edge`: per_wafer's data with
  LAYER_CODE (digits), STAMP (a timestamp), OPERATOR (numbers on the first 600 rows, words after), five
  ERR cells in GLR_BSW_L0 of LOT01_W03, two more grid rows at the low end of LOT01_W01 (so the
  collection's row numbers are two above every other member's own) and LOT03_W02 without the TEM row.
- E25 auto selection prunes backwards (decisions D-34, D-38; contracts 2.3) runs on `per_wafer` itself.

Each test says in its docstring how it would have failed before the fix (checked by qa with the role's
switch off: `prune=False`, a spec with `anchor=None`, or the frame's own numbers).
"""
import os
import unittest
from dataclasses import replace

import numpy as np
import pandas as pd

from tests.e2e import _support as S
from tests.e2e import test_e_per_wafer as PW

CA = "500"
FSW = "GLR_FSW_L0"
_ST = {}


def edge():
    """The shared per_wafer_edge project (as PerWafer), with the alignments found on the collection."""
    data = S.need(PW.DATA, *(PW.DATA_NAMES + ("resolve_spec", "expand_careareas", "inference_output",
                                              "write_inference_csv")))
    if "edge" not in _ST:
        p = PW.PerWafer(data, preset="per_wafer_edge")
        df, _ = p.frames[CA]
        p.feats = list(p.truth["features"])            # the designed features (LAYER_CODE is the load's)
        points, grid = data.position_grid(data.feature_points(df, FSW))
        p.coll = data.search_alignment(points, p.tem, grid, feature=FSW)
        lot, wafer = p.cwafer(p.truth["shifted_wafer"])      # D-45: the wafer as the collection names it
        tw = p.tem[(p.tem["LOTID"].astype(str) == lot) & (p.tem["WAFERID"].astype(str) == wafer)]
        p.coll_shifted = data.search_alignment(points, tw, grid, feature=FSW)
        p.shifted_key = (lot, wafer)
        p.al, p.wal = specs(p, df)
        _ST["edge"] = p
    return _ST["edge"]


def fsw_group(p, df):
    return [g for g in p.data.location_groups(df, p.feats) if FSW in g.features][0]


def specs(p, df, spec=None):
    """(alignments, wafer_alignments) of the collection's search, keyed by the structure group of `df`.
    The group's key is taken from each frame: the ERR cells split GLR_BSW_L0 off the group in the ERR csv,
    so the key differs between the collection and some members (reported to builder-data under E22)."""
    k = fsw_group(p, df).key
    return {k: spec or p.coll.best.spec}, {p.shifted_key: {k: p.coll_shifted.best.spec}}


def member(p, name):
    """(SemTable of one csv alone, its frame of care area 500 with local coordinates). Read the product's way
    (contracts 1.8, "One csv picked alone is a collection of one"): `load_sem_dataset`, whose WAFERID is the
    csv's name as in "All SEM csv" (the file's own cell in WAFERID_CSV)."""
    data = p.data
    t = p.ws.load_sem_dataset(p.sem_ids[name], carearea=CA)
    df, _ = data.add_local_coords(t.df)
    return t, df


def tem_of(p, name):
    """The TEM rows (tem_for on "All SEM csv") of the csv `name`, and its truth.json wafer key."""
    lot, wafer = p.wafer_of_source[name]
    tw = p.tem[(p.tem["LOTID"].astype(str) == lot) & (p.tem["WAFERID"].astype(str) == wafer)]
    return tw, [k for k, e in p.truth["wafers"].items() if os.path.basename(e["sem"])[:-4] == name][0]


def edge_model(p):
    if "model" not in _ST:
        ml = S.need(PW.ML, *PW.ML_NAMES)
        df, _ = p.frames[CA]
        mt = p.data.build_model_table(df, p.feats, p.tem, p.al, p.wal)
        res = ml.run_validation(mt.df, mt.features, PW.config(ml))
        _ST["model"] = (mt, res)
    return _ST["model"]


def predicted(p, df, al, wal):
    ml = S.need(PW.ML, *PW.ML_NAMES)
    _, res = edge_model(p)
    pt = p.data.build_predict_table(df, p.feats, al, wal, positions="series", tem=p.tem)
    out = pt.df.copy()
    if len(out):
        out["TEM_PRED"] = ml.predict(res.final_model, out)
    else:
        out["TEM_PRED"] = pd.Series([], dtype=float)
    return out, pt


def read_text(path):
    return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")


def raw_rows(p, rel):
    raw = pd.read_csv(os.path.join(p.root, rel), dtype=str, keep_default_na=False)
    return raw[raw["CAREAREA"] == p.truth["sem_files"][rel]["carearea_spelling"][CA]].reset_index(drop=True)


class FeatureOrColumnTest(unittest.TestCase):
    """E22: a column is a feature when at least half of its filled cells in the whole file read as numbers;
    text cells of a feature are missing with one warning; a role set by hand is never changed by the load;
    every column that is not a feature with values comes back in the output with the file's text (D-33)."""

    def test_E22_the_load_decides_the_roles_over_the_whole_file(self):
        """Before D-33 (a 50-row sample decided, then "any text cell makes the column meta") NOTE was a
        feature, OPERATOR (numbers in its first 600 rows) a feature, and GLR_BSW_L0 of LOT01_W03 (ERR in
        data row 4) a column of the file: three subtests fail."""
        data = S.need(PW.DATA, "load_sem_csv")
        root, truth = S.fixture("per_wafer_edge")
        e = truth["edge"]
        cols = e["columns"]
        errw = []
        for rel, info in sorted(truth["sem_files"].items()):
            t = data.load_sem_csv(os.path.join(root, rel))
            key = "|".join(info["wafers"][0])
            w = t.warnings
            with self.subTest(csv=rel, what="roles"):
                self.assertEqual(sorted(t.features), sorted(cols["features_by_load"]))
                self.assertEqual(sorted(t.roles.meta), sorted(cols["meta_by_load"]))
            n = info["n_rows"]
            with self.subTest(csv=rel, what="warnings"):
                op = [x for x in w if "OPERATOR" in x]
                self.assertEqual(len(op), 1, w)
                self.assertIn("holds text in %d of %d filled cells" % (n - cols["OPERATOR"]["numeric_rows"], n),
                              op[0])
                self.assertEqual(len([x for x in w if "NOTE" in x]), 1, w)
                self.assertEqual([x for x in w if "STAMP" in x or "LAYER_CODE" in x], [], w)
                err = [x for x in w if x.startswith("Feature ")]
                if key == e["err_wafer"]:
                    errw = err
                    rows = e["wafers"][key]["err"]["data_rows"]
                    self.assertEqual(len(err), 1, w)
                    self.assertIn("Feature %s: %d cells hold text (data row %d: 'ERR')"
                                  % (e["err_feature"], len(rows), rows[0] + 1), err[0])
                else:
                    self.assertEqual(err, [], w)
            with self.subTest(csv=rel, what="ERR read as missing"):
                ca = t.df["CAREAREA"].map(lambda s: "500" if s.lstrip("0").split(".")[0] == "500" else s)
                got = int(t.df.loc[(ca == CA).to_numpy(), e["err_feature"]].notna().sum())
                self.assertEqual(got, info["valid_counts"][CA][e["err_feature"]])
        print("\n  8 csv: features %s; meta %s; OPERATOR, NOTE one warning each; ERR: %s" % (
            len(cols["features_by_load"]), cols["meta_by_load"], errw[0] if errw else "-"), end="")

    def test_E22_a_feature_with_ERR_cells_still_trains_and_predicts(self):
        """Before D-33 the ERR made GLR_BSW_L0 a column of the file for LOT01_W03, so it was not a common
        feature of the collection and the model lost a true feature (coefficient 0.8)."""
        p = edge()
        ml = S.need(PW.ML, *PW.ML_NAMES)
        t = p.truth
        f = t["edge"]["err_feature"]
        self.assertIn(f, p.tables[CA].features)
        mt, res = edge_model(p)
        err = t["edge"]["wafers"][t["edge"]["err_wafer"]]["err"]
        lot, wafer = p.cwafer(t["edge"]["err_wafer"])
        x, y = err["tem_die"]
        die = ((mt.df["LOTID"].astype(str) == lot) & (mt.df["WAFERID"].astype(str) == wafer)
               & (mt.df["XINDEX"] == x) & (mt.df["YINDEX"] == y)).to_numpy()
        self.assertEqual(int(mt.df.loc[die, "TEM"].notna().sum()), 16)
        fm = res.final_model
        names = list(fm.features)
        self.assertIn(f, names)
        rows = mt.df[names].notna().all(axis=1).to_numpy()
        b, se, _, _ = PW.ols(mt.df.loc[rows, names].to_numpy(dtype=float), mt.df.loc[rows, "TEM"].to_numpy(dtype=float))
        i = names.index(f)
        true = t["model"]["coefficients"][f]
        out, _ = predicted(p, p.frames[CA][0], p.al, p.wal)
        mine = out[((out["LOTID"].astype(str) == lot) & (out["WAFERID"].astype(str) == wafer)
                    & (out["XINDEX"] == x) & (out["YINDEX"] == y)).to_numpy()]
        self.assertEqual(len(mine), 20)                 # the 20 cells of the TEM row
        self.assertTrue(np.isfinite(mine["TEM_PRED"].to_numpy(dtype=float)).all())
        print("\n  %s with %d ERR cells: coefficient %.3f (true %.1f, se %.3f); LOWO RMSE %.3f; TEM_PRED on the "
              "20 cells of the ERR die's TEM row (2 of them ERR); enters as %r" % (
                  f, err["n"], fm.coef[i], true, se[i], res.metrics["rmse"], mt.report["enters"].get(f)), end="")
        self.assertLess(res.metrics["rmse"], 1.5 * t["model"]["noise"])
        self.assertLess(abs(float(fm.coef[i]) - true), 4 * se[i] + 1e-6,
                        "builder-data: %s enters as %r (see test_E22_a_feature_with_ERR_cells_stays_at_the_TEM_positions)"
                        % (f, mt.report["enters"].get(f)))

    def test_E22_a_feature_with_ERR_cells_stays_at_the_TEM_positions(self):
        """FAILS AS BUILT, for builder-data. Five ERR cells in one csv of eight (5 of 265,800 cells) give
        GLR_BSW_L0 other present rows than GLR_FSW_L0, so `location_groups` (same rows = same group) splits
        it off the structure group: on "All SEM csv" and in the ERR csv the group key changes (the stored
        alignment no longer applies to it) and the feature enters the training table as its site's mean,
        not at the TEM positions. D-33: "one ERR written by a tool does not remove a feature"; here it
        removes the feature's position. Done when: the feature stays in the structure group, enters as
        `structure`, and the two ERR cells on the TEM row are the only missing values of it in the table."""
        p = edge()
        t = p.truth
        f = t["edge"]["err_feature"]
        g = fsw_group(p, p.frames[CA][0])
        mt, _ = edge_model(p)
        err = t["edge"]["wafers"][t["edge"]["err_wafer"]]["err"]
        lot, wafer = p.cwafer(t["edge"]["err_wafer"])
        x, y = err["tem_die"]
        die = ((mt.df["LOTID"].astype(str) == lot) & (mt.df["WAFERID"].astype(str) == wafer)
               & (mt.df["XINDEX"] == x) & (mt.df["YINDEX"] == y)).to_numpy()
        with self.subTest(what="group"):
            self.assertIn(f, g.features, "builder-data: %s split off the structure group %s by %d ERR cells"
                          % (f, g.features, err["n"]))
        with self.subTest(what="enters"):
            self.assertEqual(mt.report["enters"].get(f), "structure", "builder-data: %s" % mt.report["warnings"])
        with self.subTest(what="ERR cells missing at their positions"):
            self.assertEqual(int(mt.df.loc[die, f].isna().sum()), len(err["on_tem_row_cols"]),
                             "builder-data: the two ERR cells on the TEM row are not the missing values of %s" % f)

    def test_E22_a_role_set_by_hand_survives_a_reload_and_its_text_is_written(self):
        """LAYER_CODE (0500, 0510, 0520) reads as numbers: the load makes it a feature, and the output
        leaves out a feature with values. The user sets it as a column of the file; reload, reopen and
        rescan keep that (before D-33 the load overwrote the hand-set role), and the output then holds
        its cells as the file wrote them ("0500", not 500)."""
        p = edge()
        data = p.data
        rel = "sem/LOT01_W01.csv"
        name = "LOT01_W01"
        path = os.path.join(S.tmpdir(), "ws_hand")
        ws = data.Workspace(path)
        src = ws.add_source(os.path.join(p.root, "sem"))
        ws.scan_source(src)
        ids = {n: int(i) for n, i in zip(ws.sem_datasets()["name"], ws.sem_datasets()["id"])}
        t0 = ws.load_sem(ids[name])
        self.assertIn("LAYER_CODE", t0.features, "the load decides LAYER_CODE (digits) is a feature")
        roles = replace(t0.roles, features=[c for c in t0.roles.features if c != "LAYER_CODE"],
                        meta=list(t0.roles.meta) + ["LAYER_CODE"])
        ws.set_sem_roles(ids[name], roles)
        seen = {}
        t1 = ws.load_sem(ids[name])
        seen["reload"] = t1
        ws2 = data.Workspace(path)
        seen["reopen"] = ws2.load_sem(ids[name])
        ws2.scan_source(src)
        seen["rescan"] = ws2.load_sem(ids[name])
        for when, t in seen.items():
            with self.subTest(after=when):
                self.assertNotIn("LAYER_CODE", t.features)
                self.assertIn("LAYER_CODE", t.roles.meta)
        # the csv picked alone, the product's way (D-45): WAFERID is the csv's name, the file's cell comes back
        td = ws.load_sem_dataset(ids[name], carearea=CA)
        self.assertNotIn("LAYER_CODE", td.features)
        df, _ = data.add_local_coords(td.df)
        al, wal = specs(p, df)
        out, _ = predicted(p, df, al, wal)
        frame = data.inference_output(td, out, tem=p.tem, alignments=al, wafer_alignments=wal, carearea=CA)
        paths = data.write_inference_csv(frame, os.path.join(S.tmpdir(), "pred_hand"), split="source")
        back = read_text(paths[0])
        raw = raw_rows(p, rel)
        feats = set(t1.features)
        cols = [c for c in raw.columns if c not in feats]
        self.assertIn("LAYER_CODE", cols)
        for c in cols:
            with self.subTest(column=c):
                self.assertIn(c, back.columns)
                bad = np.flatnonzero(back[c].to_numpy() != raw[c].to_numpy())
                self.assertEqual(len(bad), 0, "%d cells differ, first %r against the file's %r" % (
                    len(bad), back[c].iloc[bad[0]] if len(bad) else None, raw[c].iloc[bad[0]] if len(bad) else None))
        print("\n  LAYER_CODE kept as a column of the file after reload, reopen and rescan; %s written cell for "
              "cell (%d rows): %s" % (os.path.basename(paths[0]), len(back), ", ".join(cols)), end="")

    def test_E22_the_output_holds_every_column_that_is_not_a_feature_with_values(self):
        """On "All SEM csv" (roles as the load decides): NOTE, STAMP and OPERATOR come back with the file's
        text in every written file, and no feature with values does (LAYER_CODE, the ERR feature).
        Before D-33 NOTE and OPERATOR were features: left out of the output."""
        p = edge()
        data = p.data
        frame, paths = self.collection_output(p)
        feats = set(p.tables[CA].features)
        for path in paths:
            name = os.path.basename(path)[:-len("_pred.csv")]
            rel = "sem/%s.csv" % name
            back = read_text(path)
            raw = raw_rows(p, rel)
            self.assertEqual(len(back), len(raw))
            for c in ("LAYER_CODE", p.truth["edge"]["err_feature"]):
                self.assertNotIn(c, back.columns)
            for c in [c for c in raw.columns if c not in feats]:
                with self.subTest(csv=name, column=c):
                    self.assertIn(c, back.columns)
                    bad = np.flatnonzero(back[c].to_numpy() != raw[c].to_numpy())
                    self.assertEqual(len(bad), 0, "%d cells differ, first %r against the file's %r" % (
                        len(bad), back[c].iloc[bad[0]] if len(bad) else None,
                        raw[c].iloc[bad[0]] if len(bad) else None))
        print("\n  8 files: %d rows; NOTE, STAMP, OPERATOR, RECIPE and the key columns as the files wrote them"
              % len(frame), end="")

    @staticmethod
    def collection_output(p):
        """The output of "All SEM csv" as the product makes it since decision D-39 (contracts 1.6, "A csv
        predicted in a collection gets what it gets alone"): one member at a time, never the stack. The
        collection decides the feature list, the care area and the alignments (`Workspace.collection_plan`);
        each member is read as the stack holds it (`load_sem_member`), the collection's alignments are put
        under that member's own group key and resolved on its own grid, and its `_pred.csv` is written.
        (Until W4-acceptance this predicted on the stacked frame `p.frames[CA][0]`, which D-39 replaced:
        inbox E-262.) Returns (the members' frames stacked, the paths)."""
        if "coll_out" not in _ST:
            data = p.data
            plan = p.ws.collection_plan(data.ALL_SEM, carearea=CA)
            folder = os.path.join(S.tmpdir(), "pred_coll")
            frames, paths = [], []
            for did, name in plan.sources:
                t = p.ws.load_sem_member(plan, did)
                if t is None:
                    continue
                df, _ = data.add_local_coords(t.df)
                al, wal = specs(p, df)
                out, _ = predicted(p, df, al, wal)
                frame = data.inference_output(t, out, tem=p.tem, alignments=al, wafer_alignments=wal, carearea=CA)
                frames.append(frame)
                paths += data.write_inference_csv(frame, folder, split="source")
            _ST["coll_out"] = (pd.concat(frames, ignore_index=True), paths)
        return _ST["coll_out"]


class AnchorTest(unittest.TestCase):
    """E23: a stored alignment names the same structures on any SEM data of its care area (contracts 1.5)."""

    NORMAL = "LOT01_W03"          # a member whose own grid numbers differ from the collection's
    EXTRA = "LOT01_W01"           # the member with two more rows at the low end
    MISSING = "LOT03_W02"         # the member without the TEM row

    def test_E23_the_collection_and_a_member_name_the_same_place(self):
        """The collection's rows are numbered from the extra-rows member's lowest row: its best is Row 9,
        a normal member's own is Row 7; `place_label()` is the same text. (Before anchors only `label()`
        existed, and the two disagree.)"""
        p = edge()
        data = p.data
        e = p.truth["edge"]["series_500"]
        best = p.coll.best.spec
        self.assertTrue(S.same_spec(best, e["collection"]), "%s, truth %s" % (best.label(), e["collection"]))
        self.assertIsNotNone(best.anchor)
        self.assertAlmostEqual(best.anchor.line, p.truth["edge"]["tem_row_y"], delta=best.anchor.tol_line)
        lines = ["collection: %s | %s" % (best.label(), best.place_label())]
        for name, want in ((self.NORMAL, e["own_grid"]), (self.EXTRA, e["extra_rows_member"])):
            _, df = member(p, name)
            points, grid = data.position_grid(data.feature_points(df, FSW))
            tw, _ = tem_of(p, name)
            own = data.search_alignment(points, tw, grid, feature=FSW).best.spec
            with self.subTest(member=name):
                self.assertTrue(S.same_spec(own, want), "%s, truth %s" % (own.label(), want))
                self.assertEqual(own.place_label(), best.place_label())
                self.assertTrue(S.same_spec(data.resolve_spec(best, grid), want))
            lines.append("%s alone: %s | %s" % (name, own.label(), own.place_label()))
        self.assertNotEqual(e["own_grid"]["index"], e["collection"]["index"])
        print("\n  " + "\n  ".join(lines), end="")

    def test_E23_a_stored_alignment_builds_the_same_table_for_a_member(self):
        """The collection's alignment, stored and read back, builds on a member alone the table of the
        member's own alignment, value for value. The same spec without its anchor (as before) reads Row 9
        of the member's grid, two rows off: the table differs, so this test fails on the old behaviour."""
        p = edge()
        data = p.data
        g = fsw_group(p, p.frames[CA][0])
        p.ws.save_project_alignment(g.key, p.coll.best.spec, g.features, score={"r2": float(p.coll.best.r2)},
                                    source="user", carearea=CA, feature=FSW)
        try:
            stored = p.ws.project_alignments(carearea=CA)[g.key][0]
        finally:
            p.ws.delete_project_alignment(g.key, carearea=CA)
        self.assertIsNotNone(stored.anchor, "the anchor is not in the stored alignment")
        self.assertEqual(stored.place_label(), p.coll.best.spec.place_label())
        keys = ["LOTID", "WAFERID", "XINDEX", "YINDEX", "ORD"]
        for name in (self.NORMAL, self.EXTRA):
            _, df = member(p, name)
            points, grid = data.position_grid(data.feature_points(df, FSW))
            tw, tkey = tem_of(p, name)
            own = data.search_alignment(points, tw, grid, feature=FSW).best.spec
            gk = fsw_group(p, df).key
            a = data.build_model_table(df, p.feats, tw, {gk: stored}).df.sort_values(keys).reset_index(drop=True)
            b = data.build_model_table(df, p.feats, tw, {gk: own}).df.sort_values(keys).reset_index(drop=True)
            with self.subTest(member=name):
                self.assertEqual(len(a), 16 * p.truth["wafers"][tkey]["n_tem_dies"])
                for c in ["TEM"] + p.feats:
                    np.testing.assert_allclose(a[c].to_numpy(dtype=float), b[c].to_numpy(dtype=float),
                                               rtol=0, atol=1e-12, equal_nan=True, err_msg=c)
            if name == self.NORMAL:
                old = data.build_model_table(df, p.feats, tw, {gk: replace(stored, anchor=None)}).df
                old = old.sort_values(keys).reset_index(drop=True)
                d = float(np.nanmax(np.abs(old[FSW].to_numpy(dtype=float) - b[FSW].to_numpy(dtype=float))))
                self.assertGreater(d, 0.5, "without the anchor the member's table should be two rows off")
                print("\n  %s alone: stored %s builds its own table (%d rows, equal); without the anchor %s "
                      "would differ by up to %.2f in %s" % (name, stored.place_label(), len(a), stored.label(), d,
                                                           FSW), end="")

    def test_E23_a_member_without_the_anchored_row_is_refused_not_shifted(self):
        """LOT03_W02 has no row at the TEM row's y: `resolve_spec` refuses naming the coordinate and the
        nearest row; the predict table leaves its structure features empty with one warning. Without the
        anchor (as before) Row 9 of its own grid, 2 rows off, would have been predicted silently."""
        p = edge()
        data = p.data
        _, df = member(p, self.MISSING)
        points, grid = data.position_grid(data.feature_points(df, FSW))
        with self.assertRaises(data.AlignmentError) as cm:
            data.resolve_spec(p.coll.best.spec, grid)
        msg = str(cm.exception)
        self.assertIn("y 2.95", msg)
        self.assertIn("nearest", msg)
        al, _ = specs(p, df)
        out, pt = predicted(p, df, al, {})
        warn = [w for w in pt.report.get("warnings", []) if "not on this csv's grid" in w]
        self.assertEqual(len(warn), 1, pt.report.get("warnings"))
        has = out[FSW].notna().to_numpy() if FSW in out.columns else np.zeros(len(out), bool)
        self.assertEqual(int(has.sum()), 0, "structure values were placed on a csv without the TEM row")
        old, _ = predicted(p, df, specs(p, df, replace(p.coll.best.spec, anchor=None))[0], {})
        n_old = int(old[FSW].notna().sum()) if FSW in old.columns else 0
        self.assertGreater(n_old, 0, "without the anchor the old reading would have placed values (shifted)")
        print("\n  %s refused: %s\n  predict table: %d rows, structure values on 0 (without the anchor: %d)"
              % (self.MISSING, msg, len(out), n_old), end="")


class OutputRowColTest(unittest.TestCase):
    """E24: ROW and COL in the inference output are each csv's own grid numbers, whatever was selected
    with it (contracts 1.5, E-155)."""

    def test_E24_each_members_output_from_the_collection_equals_its_output_alone(self):
        """Before the fix the output wrote the selection frame's numbers: Row 9 on the collection where
        the member alone says Row 7. The collection's predict table still holds those frame numbers, and
        the test asserts they differ, so the comparison below is one the old output fails."""
        p = edge()
        data = p.data
        frame, paths = FeatureOrColumnTest.collection_output(p)
        coll = {os.path.basename(x)[:-len("_pred.csv")]: read_text(x) for x in paths}
        cols = ["ROW", "COL", "ORD", "STRUCTURE"]
        lines = []
        for name in sorted(coll):
            t, df = member(p, name)
            al, wal = specs(p, df)
            out, _ = predicted(p, df, al, wal)
            alone = data.inference_output(t, out, tem=p.tem, alignments=al, wafer_alignments=wal, carearea=CA)
            path = data.write_inference_csv(alone, os.path.join(S.tmpdir(), "pred_alone"), split="source")[0]
            mine = read_text(path)
            with self.subTest(csv=name):
                self.assertEqual(len(mine), len(coll[name]))
                for c in cols:
                    bad = np.flatnonzero(mine[c].to_numpy() != coll[name][c].to_numpy())
                    self.assertEqual(len(bad), 0, "%s: %d rows differ, first: alone %r, from the collection %r"
                                     % (c, len(bad), mine[c].iloc[bad[0]] if len(bad) else None,
                                        coll[name][c].iloc[bad[0]] if len(bad) else None))
            n_ord = int((mine["ORD"] != "").sum())
            lines.append("%s %d rows, %d on the TEM series" % (name, len(mine), n_ord))
        # the frame's numbers differ from a normal member's own: the old output would fail above
        cp, _ = predicted(p, p.frames[CA][0], p.al, p.wal)
        lot, wafer = p.wafer_of_source[AnchorTest.NORMAL]
        rows_frame = sorted(set(cp.loc[(cp["LOTID"].astype(str) == lot) & (cp["WAFERID"].astype(str) == wafer),
                                       "ROW"].astype(int)))
        rows_own = sorted(set(coll[AnchorTest.NORMAL].loc[coll[AnchorTest.NORMAL]["ORD"] != "", "ROW"].astype(int)))
        self.assertNotEqual(rows_frame, rows_own)
        print("\n  ROW, COL, ORD, STRUCTURE equal per member: %s\n  %s TEM series: frame Row %s, its own Row %s"
              % ("; ".join(lines), AnchorTest.NORMAL, rows_frame, rows_own), end="")


SIX, WITHOUT = "six wafers", "without LOT03|W01"


class AutoPruneTest(unittest.TestCase):
    """E25 as reworded by main on 2026-12-15 (decision D-38; contracts 2.3 "What a fold may still keep"):
    auto selection prunes, on per_wafer with LOWO. On the six wafers with TEM and without the one-die wafer
    LOT03-W01: the final model is exactly the true three, each coefficient within 4 standard errors of
    truth.json, and no fold misses one of the three. With the six wafers no fold keeps a feature the truth
    calls zero; without LOT03-W01 (four training wafers per fold, the prune margin is the 2 % floor alone)
    a fold may keep at most one such feature, and `result.folds` shows it as selected.

    What it catches (shown inside the test with the role's switch `prune=False`): pruning off breaks it in
    both cases (final model of 8 features; folds keep 2 to 7 zero features). What it does not catch on
    this fixture: the single prune pass of D-36 as first built gives the very same folds here (qa's probe
    with `select._PRUNE_REPEAT = False`, 2026-12-15); builder-ml's tests/ml/test_nested.py shows that
    difference over redrawn noise."""

    def run_auto(self, ml, df, features, prune=True):
        sel = ml.SelectionConfig(method="auto", prune=prune)
        return ml.run_validation(df, features, ml.ValidationConfig(scheme="LOWO", selection=sel, level="STR"))

    @staticmethod
    def faults(t, case, df, res):
        """(faults against E25, report lines). A fault is (what, message); empty when the line holds."""
        true = set(t["model"]["coefficients"])
        zero = set(t["model"]["zero"])
        out = []
        fm = res.final_model
        names = list(fm.features)
        if set(names) != true:
            out.append(("final features", "final model %s, truth %s" % (names, sorted(true))))
        ff = res.fold_features
        sel = ff[ff["selected"].astype(bool)]
        per_fold = sel.groupby("group")["feature"].apply(lambda s: sorted(s)).to_dict()
        shown = {str(g): set(s.split(";")) - {""} for g, s in zip(res.folds["group"], res.folds["selected"])}
        for g, v in sorted(per_fold.items()):
            miss = sorted(true - set(v))
            if miss:
                out.append(("fold misses a true feature", "fold %s misses %s" % (g, miss)))
            z = sorted(set(v) & zero)
            if z and (case == SIX or len(z) > 1):
                out.append(("fold keeps a zero feature", "fold %s keeps %s (allowed: %s)" % (
                    g, z, "none" if case == SIX else "at most one")))
            if set(v) != shown.get(str(g)):
                out.append(("result.folds shows the fold", "fold %s: fold_features %s, result.folds %s" % (
                    g, sorted(v), sorted(shown.get(str(g), ())))))
        lines = []
        if set(names) == true:
            rows = df[names].notna().all(axis=1).to_numpy()
            _, se, _, _ = PW.ols(df.loc[rows, names].to_numpy(dtype=float), df.loc[rows, "TEM"].to_numpy(dtype=float))
            for i, f in enumerate(names):
                c = float(fm.coef[i])
                want = t["model"]["coefficients"][f]
                lines.append("%s %.3f (%.1f, se %.3f)" % (f, c, want, se[i]))
                if not abs(c - want) < 4 * se[i] + 1e-6:
                    out.append(("coefficient", "%s %.3f, truth %.1f, 4 se %.3f" % (f, c, want, 4 * se[i])))
        kept = {g: sorted(set(v) & zero) for g, v in per_fold.items() if set(v) & zero}
        lines.append("RMSE %.4f; fold sizes %s; zero features kept %s" % (
            res.metrics["rmse"], [len(v) for _, v in sorted(per_fold.items())], kept or "none"))
        return out, lines

    def test_E25_auto_keeps_the_true_three_with_and_without_the_one_die_wafer(self):
        """The line on both cases, then the same check on `prune=False` must find faults in both cases:
        the test fails on the behaviour before D-34."""
        p = PW.project()
        ml = S.need(PW.ML, *PW.ML_NAMES)
        t = p.truth
        mt = p.table()
        wk = (mt.df["LOTID"].astype(str) + "|" + mt.df["WAFERID"].astype(str)).to_numpy()
        cases = ((SIX, mt.df), (WITHOUT, mt.df[wk != p.ckey("LOT03|W01")].reset_index(drop=True)))
        for case, df in cases:
            res = self.run_auto(ml, df, mt.features)
            bad, lines = self.faults(t, case, df, res)
            print("\n  %s, auto: %s" % (case, "; ".join(lines)), end="")
            for what in sorted(set(w for w, _ in bad)) or ["E25"]:
                with self.subTest(case=case, what=what):
                    self.assertEqual([m for w, m in bad if w == what], [], "builder-ml")
        for case, df in cases:
            off = self.run_auto(ml, df, mt.features, prune=False)
            bad, _ = self.faults(t, case, df, off)
            print("\n  %s, prune=False: %d features %s; E25 faults: %s" % (
                case, len(off.final_model.features), list(off.final_model.features),
                sorted(set(w for w, _ in bad))), end="")
            with self.subTest(case=case, what="prune=False fails the line"):
                self.assertNotEqual(bad, [], "the fixture no longer shows what pruning fixes")


if __name__ == "__main__":
    unittest.main()
