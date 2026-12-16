"""Acceptance B: registry (docs/spec/acceptance.md), against the `small` fixtures."""
import os
import unittest

import numpy as np
import pandas as pd

from tests.e2e import _support as S

DATA = "semlab.data"


def workspace(data):
    return data.Workspace(os.path.join(S.tmpdir(), "ws"))


def kinds_by_rel(ws, root):
    files = ws.files()
    return {S.rel(p, root): k for p, k in zip(files["path"], files["kind"])}


class RegistryTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.root, cls.truth = S.fixture("small")

    def test_B1_scan_finds_everything(self):
        data = S.need(DATA, "Workspace")
        for preset in ("small", "real"):
            root, truth = S.fixture(preset)
            ws = workspace(data)
            try:
                summary = ws.scan_source(ws.add_source(root))
                got = kinds_by_rel(ws, root)
            finally:
                ws.close()
            expected = {r: k for r, k in truth["files"].items() if k != "unparsed_image"}
            wrong = {r: (k, got.get(r)) for r, k in expected.items() if got.get(r) != k}
            self.assertEqual(wrong, {}, "%s: file -> (expected kind, found kind)" % preset)
            self.assertIn("awkward/nested/a/b/c/nested_sem.csv", got)
            print("\n  %s scan: %d files, by kind %s" % (preset, summary.n_files, summary.by_kind), end="")

    def test_B2_second_root_kept_same_root_once(self):
        data = S.need(DATA, "Workspace")
        from tools.synth import make_fixtures
        second = os.path.join(S.tmpdir(), "second")
        make_fixtures(second, "small", seed=8)
        ws = workspace(data)
        try:
            a = ws.add_source(self.root)
            b = ws.add_source(second)
            again = ws.add_source(self.root)
            self.assertNotEqual(a, b)
            self.assertEqual(a, again)
            self.assertEqual(len(ws.sources()), 2)
        finally:
            ws.close()

    def test_B3_awkward_files_do_not_stop_a_scan(self):
        data = S.need(DATA, "Workspace")
        aw = os.path.join(self.root, "awkward")
        ws = workspace(data)
        try:
            summary = ws.scan_source(ws.add_source(aw))
            got = kinds_by_rel(ws, self.root)
            images = ws.images()
        finally:
            ws.close()
        # the scan returned (no error job); a line in `errors` may only name a file whose name does not
        # parse, never one of the csv files
        unparsed = {r.split("/")[-1] for r, k in self.truth["files"].items() if k == "unparsed_image"}
        for line in summary.errors:
            self.assertTrue(any(n in line for n in unparsed), "unexpected scan error: %s" % line)
        self.assertEqual(got.get("awkward/not_sem.csv"), "other_csv")
        self.assertEqual(got.get("awkward/empty.csv"), "sem_csv")
        names = set(images["name"]) if len(images) else set()
        for f in ("broken.tiff", "Internal_Site_x_.tiff"):
            self.assertNotIn(f, names, "%s has an image row although its name does not parse" % f)

    def test_B4_mixed_case_and_no_optional(self):
        data = S.need(DATA, "load_sem_csv")
        aw = self.truth["awkward"]
        t = data.load_sem_csv(os.path.join(self.root, aw["mixed_case"]["path"]))
        for role, header in aw["mixed_case"]["roles"].items():
            found = getattr(t.roles, role)
            self.assertIsNotNone(found, role)
            self.assertEqual(found.strip().lower(), header.strip().lower(), role)
        self.assertEqual(sorted(t.features), sorted(aw["mixed_case"]["features"]))
        self.assertEqual(len(t.df), aw["mixed_case"]["n_rows"])
        t = data.load_sem_csv(os.path.join(self.root, aw["no_optional"]["path"]))
        wafers = t.df[["LOTID", "WAFERID"]].drop_duplicates()
        self.assertEqual([tuple(w) for w in wafers.values], [("", "")])
        self.assertEqual(sorted(t.features), sorted(aw["no_optional"]["features"]))

    def test_B5_minus_999_is_missing(self):
        data = S.need(DATA, "load_sem_csv")
        for relpath, info in self.truth["sem_files"].items():
            t = data.load_sem_csv(os.path.join(self.root, relpath))
            got = {f: int(t.df[f].notna().sum()) for f in self.truth["features"]}
            self.assertEqual(got, info["valid_counts"], relpath)
        aw = self.truth["awkward"]["all_missing_feature"]
        t = data.load_sem_csv(os.path.join(self.root, aw["path"]))
        self.assertEqual(int(t.df[aw["dead_feature"]].notna().sum()), 0)
        self.assertTrue(any(aw["dead_feature"] in w for w in t.warnings), t.warnings)
        bad = self.truth["awkward"]["bad_rows"]
        t = data.load_sem_csv(os.path.join(self.root, bad["path"]))
        self.assertEqual(t.n_dropped_rows, bad["n_dropped"])
        self.assertEqual(len(t.df), bad["n_rows_kept"])

    @staticmethod
    def _tem_cases():
        for preset in ("small", "real"):
            root, truth = S.fixture(preset)
            files = dict(truth["tem_files"])
            files["tem_multi_site"] = truth["awkward"]["multi_site"]["tem"]
            for name, info in sorted(files.items()):
                yield preset, name, info, root, truth

    def test_B6_tem_files_import_through_guessed_mapping(self):
        data = S.need(DATA, "sniff_tem_csv", "load_tem_csv")
        for preset, name, info, root, truth in self._tem_cases():
            with self.subTest(preset=preset, file=name):
                v = S.tem_values(data, root, truth, name, info=info)
                self.assertEqual(len(v), info["n_values"])
                # a file that names its csv in a Dataset column (real's grid_row_by_csv) has no lot or wafer:
                # its wafer is the csv it names (D-42)
                wafer = ["DATASET"] if info.get("dataset_column") else ["LOTID", "WAFERID"]
                if info.get("dataset_column"):
                    self.assertEqual(sorted(set(v["DATASET"].astype(str))), sorted(info["dataset_of"]))
                self.assertEqual(len(v[wafer + ["XINDEX", "YINDEX"]].drop_duplicates()), info["n_dies"])
                self.assertEqual(v["STRUCTURE"].nunique(), info["n_structures"])
                self.assertEqual(len(v[wafer].drop_duplicates()), info["n_wafers"])
                self.assertFalse(v["TEM"].isna().any())
                if info["layout"] == "wide":
                    order = list(v.drop_duplicates("ORD").sort_values("ORD")["STRUCTURE"])
                    self.assertEqual(order, [s for s in info["structures"] if s in order])

    def test_B7_hand_typed_tem_round_trips(self):
        data = S.need(DATA, "Workspace", "tem_grid_to_long", "tem_long_to_grid")
        structures = ["S1", "S2", "S3", "S4"]
        grid = pd.DataFrame({"LOTID": ["LOT01"] * 3, "WAFERID": ["W01"] * 3, "XINDEX": [0, 1, -2],
                             "YINDEX": [0, 0, 3], "S1": [1.5, 2.25, 3.0], "S2": [4.0, np.nan, 6.125],
                             "S3": [7.0, 8.0, 9.0], "S4": [-1.0, 0.0, 1e-3]})
        values = data.tem_grid_to_long(grid, structures)
        self.assertEqual(len(values), 11)
        path = os.path.join(S.tmpdir(), "ws")
        ws = data.Workspace(path)
        try:
            tid = ws.create_tem_dataset("typed by hand", values, structures, origin="manual")
        finally:
            ws.close()
        ws = data.Workspace(path)
        try:
            back = ws.tem_values(tid)
            listed = ws.tem_datasets()
        finally:
            ws.close()
        key = ["LOTID", "WAFERID", "XINDEX", "YINDEX", "STRUCTURE"]
        a = values.sort_values(key).reset_index(drop=True)
        b = back.sort_values(key).reset_index(drop=True)
        self.assertEqual(list(a[key].astype(str).values.tolist()), list(b[key].astype(str).values.tolist()))
        np.testing.assert_allclose(a["TEM"].values, b["TEM"].values, rtol=0, atol=1e-12)
        self.assertEqual(list(listed[listed["id"] == tid]["structures"].iloc[0]), structures)
        g2 = data.tem_long_to_grid(back, structures)
        g2 = g2.sort_values(["XINDEX", "YINDEX"]).reset_index(drop=True)
        g1 = grid.sort_values(["XINDEX", "YINDEX"]).reset_index(drop=True)
        np.testing.assert_allclose(g1[structures].values.astype(float), g2[structures].values.astype(float))

    def test_B8_image_folder_attached_by_path(self):
        data = S.need(DATA, "Workspace")
        ws = workspace(data)
        try:
            sid = ws.add_source(self.root)
            ws.scan_source(sid)
            for dsid in ws.sem_datasets()["id"]:
                try:
                    ws.summarise_sem(int(dsid))
                except data.DataError:
                    pass                      # empty.csv and the like: not this line's concern
            ws.scan_source(sid)               # the guess uses the wafers known from the summaries
            images = ws.images()
            folders = ws.image_folders()
        finally:
            ws.close()
        by_rel = {S.rel(p, self.root): (lot, w) for p, lot, w in zip(images["path"], images["LOTID"],
                                                                      images["WAFERID"])}
        for f in self.truth["images"]["files"]:
            self.assertEqual(by_rel.get(f["path"]), (f["LOTID"], f["WAFERID"]), f["path"])
        for folder, (lot, wafer) in self.truth["images"]["folders"].items():
            row = folders[[S.rel(p, self.root) == folder for p in folders["folder"]]]
            self.assertEqual(len(row), 1, folder)
            self.assertEqual(row["wafer_source"].iloc[0], "path")


def name_map(data, d, aliases=None):
    return data.NameMap(key_aliases={k: list(v) for k, v in d["key_aliases"].items()},
                        feature_rules=[tuple(r) for r in d["feature_rules"]],
                        feature_aliases=dict(aliases if aliases is not None else d["feature_aliases"]))


class RenamedTest(unittest.TestCase):
    """B9 and B10 at the level of the package (decision D-15): `renamed/` of the fixtures. "Treat as SEM
    csv" and the Save button are the Registry tab's and wait for W4-acceptance."""

    @classmethod
    def setUpClass(cls):
        cls.root, cls.truth = S.fixture("small")
        cls.r = cls.truth["renamed"]

    def test_B9_other_headers_sniff_as_other_csv_and_as_sem_with_the_names(self):
        data = S.need(DATA, "sniff_csv", "NameMap", "ColumnRoles")
        path = os.path.join(self.root, self.r["path"])
        plain = data.sniff_csv(path)
        self.assertEqual(plain.kind, self.r["kind_without_map"], plain.reason)
        named = data.sniff_csv(path, names=name_map(data, self.r["name_map"]))
        self.assertEqual(named.kind, self.r["kind_with_map"], named.reason)
        roles = named.roles
        for role, header in sorted(self.r["roles"].items()):
            with self.subTest(role=role):
                self.assertEqual(getattr(roles, role), header)
        print("\n  without names: %s (%s); with names: %s" % (plain.kind, plain.reason, named.kind), end="")

    def test_B9_remembered_names_recognise_a_copy_by_the_scan_alone(self):
        data = S.need(DATA, "Workspace", "NameMap")
        folder = os.path.join(self.root, "renamed")
        ws = workspace(data)
        try:
            ws.scan_source(ws.add_source(folder))
            before = kinds_by_rel(ws, self.root)
            ws.save_name_map(name_map(data, self.r["name_map"]))
            ws.scan_source(ws.add_source(folder))
            after = kinds_by_rel(ws, self.root)
        finally:
            ws.close()
        for rel in (self.r["path"], self.r["copy"]):
            with self.subTest(file=rel):
                self.assertEqual(before.get(rel), "other_csv")
                self.assertEqual(after.get(rel), "sem_csv")

    def test_B10_features_with_other_names_load_as_the_standard(self):
        data = S.need(DATA, "load_sem_csv", "NameMap", "location_groups", "expand_careareas", "SemCsvError")
        std = data.load_sem_csv(os.path.join(self.root, self.r["standard"]))
        path = os.path.join(self.root, self.r["path"])
        ren = data.load_sem_csv(path, names=name_map(data, self.r["name_map"]))
        self.assertEqual(sorted(ren.features), sorted(std.features))
        self.assertEqual(getattr(ren, "source_names", {}), {v: k for k, v in self.r["features"].items()})
        self.assertEqual(len(ren.df), len(std.df))
        for f in std.features:
            a = std.df[f].to_numpy(dtype=float)
            b = ren.df[f].to_numpy(dtype=float)
            with self.subTest(feature=f):
                self.assertTrue(np.array_equal(np.isnan(a), np.isnan(b)))
                self.assertTrue(np.array_equal(a[~np.isnan(a)], b[~np.isnan(b)]))
        for c in ("LOTID", "WAFERID", "XINDEX", "YINDEX", "SITE", "CAREAREA", "WAFERXREL", "WAFERYREL"):
            with self.subTest(key=c):
                self.assertEqual(list(ren.df[c].astype(str)), list(std.df[c].astype(str)))
        keys = []
        for t in (std, ren):
            df, feats = data.expand_careareas(t.df, t.features, mode="filter", carearea="LE500")
            keys.append(sorted((g.key, tuple(sorted(g.features))) for g in data.location_groups(df, feats)))
        self.assertEqual(keys[0], keys[1])
        # two columns ending on one name: refused, naming both
        with self.assertRaises(data.SemCsvError) as cm:
            data.load_sem_csv(path, names=name_map(data, self.r["name_map"], self.r["colliding_aliases"]))
        for src in self.r["colliding_sources"]:
            self.assertIn(src, str(cm.exception))
        print("\n  renamed csv: %d features as the standard's, %d location groups with the same keys; "
              "collision refused: %s" % (len(ren.features), len(keys[0]), str(cm.exception)[:100]), end="")


if __name__ == "__main__":
    unittest.main()
