"""W2f (decisions D-15, D-16): names that differ from the defaults.

The name map for key columns and features (contracts 1.2), image patterns and the built-in token rules
(1.7), the workspace's name map, patterns, set_file_kind and image_unmatched (1.8)."""
import os
import re
import shutil
import sqlite3
import tempfile
import time
import unittest

import numpy as np
import pandas as pd

from semlab.data import (DEFAULT_IMAGE_PATTERNS, IMAGE_EXTENSIONS, AlignmentSpec, ColumnRoles, DataError,
                         ImageName, ImagePattern, NameMap, SemCsvError, Workspace, WorkspaceError,
                         add_local_coords, build_model_table, check_image_pattern, detect_roles, load_sem_cached,
                         load_sem_csv, location_groups, parse_image_name, preview_image_patterns, preview_names,
                         rename_features, resolve_alignments, sniff_csv, suggest_image_pattern)
from tests._timing import check_budget, quiet_baseline
from tests.data import synth

KEYS = ["LOTID", "WAFERID", "SITE", "XINDEX", "YINDEX", "CAREAREA", "WAFERXREL", "WAFERYREL"]


class _Tmp(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="semlab_names_")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def path(self, *parts):
        return os.path.join(self.dir, *parts)


class NameMapKeysTest(_Tmp):
    def test_json_round_trip_and_check(self):
        nm = synth.renamed_name_map()
        back = NameMap.from_json(nm.to_json())
        self.assertEqual(back, nm)
        self.assertEqual(NameMap.from_json(""), NameMap())
        self.assertTrue(NameMap().is_empty())
        self.assertEqual(NameMap().digest(), "")
        self.assertNotEqual(nm.digest(), "")
        with self.assertRaises(DataError):
            NameMap(key_aliases={"colour": ["C"]}).check()

    def test_detect_roles_through_aliases(self):
        sem, _ = synth.make_data()
        cols = list(synth.renamed_sem(sem).columns)
        with self.assertRaises(SemCsvError):
            detect_roles(cols)
        roles = detect_roles(cols, names=synth.renamed_name_map())
        self.assertEqual((roles.x, roles.y, roles.xindex, roles.yindex, roles.lot, roles.wafer, roles.site,
                          roles.carearea), ("X_REL", "Y_REL", "DIE_X", "DIE_Y", "LOT", "WAFER", "FOV", "CA"))
        self.assertIn("M1_OVL_DX", roles.features)  # ColumnRoles keeps the source names
        # the canonical name wins over an alias; case and blanks do not matter
        r2 = detect_roles(["waferxrel", "X_REL", " WAFERYREL ", "xindex", "YINDEX", "F"],
                          names=NameMap(key_aliases={"x": ["x_rel"]}))
        self.assertEqual(r2.x, "waferxrel")
        self.assertIn("X_REL", r2.features)

    def test_sniff_other_then_sem(self):
        sem, _ = synth.make_data()
        p = synth.write_csv(synth.renamed_sem(sem), self.path("renamed", "sem_other_names.csv"))
        self.assertEqual(sniff_csv(p).kind, "other_csv")
        sn = sniff_csv(p, names=synth.renamed_name_map())
        self.assertEqual(sn.kind, "sem_csv")
        self.assertIn("X_REL", sn.reason)
        # a standard csv is unchanged by a map
        q = synth.write_csv(sem, self.path("std.csv"))
        self.assertEqual(sniff_csv(q, names=synth.renamed_name_map()).roles, sniff_csv(q).roles)


class NameMapFeaturesTest(_Tmp):
    def frames(self):
        sem, tem = synth.make_data(wafers=(("LOT01", "W01"), ("LOT01", "W02")))
        std = synth.write_csv(sem, self.path("std.csv"))
        ren = synth.write_csv(synth.renamed_sem(sem), self.path("ren.csv"))
        return std, ren, tem

    def test_renamed_equals_standard(self):
        std, ren, tem = self.frames()
        nm = synth.renamed_name_map()
        a = load_sem_csv(std)
        b = load_sem_csv(ren, names=nm)
        self.assertEqual(b.features, a.features)
        self.assertEqual(b.source_names["OVL_X"], "M1_OVL_DX")
        self.assertEqual(b.source_names["GLR_FSW_L0"], "M1_GLR_FSW_L0")
        self.assertEqual(a.source_names["GLR_FSW_L0"], "GLR_FSW_L0")
        self.assertIn("M1_GLR_FSW_L0", b.roles.features)
        for c in KEYS + a.features:
            self.assertTrue(a.df[c].equals(b.df[c]), c)
        da, _ = add_local_coords(a.df)
        db, _ = add_local_coords(b.df)
        ga, gb = location_groups(da, a.features), location_groups(db, b.features)
        self.assertEqual([g.key for g in ga], [g.key for g in gb])
        # the project's alignment stored from the standard csv resolves for the renamed one
        A = ga[0]
        project = {A.key: (AlignmentSpec("series", "row", 0), A.features)}
        got = resolve_alignments(gb, project, {})
        self.assertEqual(got[A.key].origin, "project")
        ma = build_model_table(da, a.features, tem, {A.key: AlignmentSpec("series", "row", 0)})
        mb = build_model_table(db, b.features, tem, {k: v.spec for k, v in got.items()})
        pd.testing.assert_frame_equal(ma.df, mb.df)

    def test_without_the_map_names_differ_and_nothing_breaks(self):
        std, ren, tem = self.frames()
        roles = detect_roles(list(pd.read_csv(ren, nrows=1).columns), names=synth.renamed_name_map())
        b = load_sem_csv(ren, roles=roles)  # roles given by the user, no name map
        self.assertIn("M1_GLR_FSW_L0", b.features)
        db, _ = add_local_coords(b.df)
        groups = location_groups(db, b.features)
        A = groups[0]
        a_groups = location_groups(add_local_coords(load_sem_csv(std).df)[0], load_sem_csv(std).features)
        self.assertNotEqual(A.key, a_groups[0].key)
        got = resolve_alignments(groups, {a_groups[0].key: (AlignmentSpec(), a_groups[0].features)}, {})
        self.assertEqual(got, {})  # nothing shared: no inherited alignment, no crash
        mt = build_model_table(db, b.features, tem, {A.key: AlignmentSpec("series", "row", 0)})
        self.assertEqual(len(mt.df), len(tem))
        self.assertIn("M1_GLR_FSW_L0", mt.features)

    def test_collision_and_bad_rule(self):
        nm = NameMap(feature_rules=[("^M[12]_", "")])
        with self.assertRaises(SemCsvError) as cm:
            rename_features(["M1_A", "M2_A", "B"], nm)
        self.assertIn("M1_A", str(cm.exception))
        self.assertIn("M2_A", str(cm.exception))
        with self.assertRaises(DataError) as cm:
            rename_features(["A"], NameMap(feature_rules=[("ok", ""), ("(unclosed", "")]))
        self.assertIn("rule 2", str(cm.exception).lower())
        # a rule or alias that matches nothing is not an error; names=None changes nothing
        self.assertEqual(rename_features(["A"], NameMap(feature_rules=[("^Z", "")], feature_aliases={"Q": "R"})),
                         {"A": "A"})
        self.assertEqual(rename_features(["A", "B"], None), {"A": "A", "B": "B"})
        # the loader raises the collision too
        p = synth.write_csv(pd.DataFrame({"WAFERXREL": [1.0], "WAFERYREL": [1.0], "XINDEX": [0], "YINDEX": [0],
                                          "M1_A": [1.0], "M2_A": [2.0]}), self.path("c.csv"))
        with self.assertRaises(SemCsvError):
            load_sem_csv(p, names=nm)

    def test_preview_names(self):
        sem, _ = synth.make_data()
        r = synth.renamed_sem(sem)
        r["NOTE"] = "x"
        r["M1_OVL_X"] = 1.0  # becomes OVL_X, as M1_OVL_DX does through its alias
        pv = preview_names(list(r.columns), synth.renamed_name_map(), sample=r.head(20)).set_index("column")
        self.assertEqual(list(pv.columns), ["role", "project_name", "note"])
        self.assertEqual((pv.loc["X_REL", "role"], pv.loc["X_REL", "project_name"], pv.loc["X_REL", "note"]),
                         ("x", "WAFERXREL", "alias"))
        self.assertEqual((pv.loc["M1_GLR_FSW_L0", "project_name"], pv.loc["M1_GLR_FSW_L0", "note"]),
                         ("GLR_FSW_L0", "rule 1"))
        self.assertEqual(pv.loc["M1_OVL_DX", "note"], "rule 1, alias")
        self.assertEqual(pv.loc["M1_OVL_X", "note"], "collision with M1_OVL_DX")
        self.assertEqual(pv.loc["NOTE", "role"], "")

    def test_cache_key_takes_the_map(self):
        std, ren, tem = self.frames()
        cache = self.path("cache")
        nm = synth.renamed_name_map()
        a = load_sem_cached(ren, cache, names=None, roles=detect_roles(list(pd.read_csv(ren, nrows=1).columns),
                                                                       names=nm))
        b = load_sem_cached(ren, cache, names=nm)
        self.assertIn("M1_GLR_FSW_L0", a.features)
        self.assertIn("GLR_FSW_L0", b.features)
        self.assertEqual(len(os.listdir(cache)), 2)
        # an empty map keeps the key of no map
        c = load_sem_cached(std, cache)
        d = load_sem_cached(std, cache, names=NameMap())
        self.assertEqual(c.features, d.features)
        self.assertEqual(len(os.listdir(cache)), 3)


B11A = [
    ("Internal_Site_12_.tiff", "BSE", "internal", 12),
    ("LOT01_W03_Internal_Site_012_x2.tif", "BSE", "internal", 12),
    ("site-12 internal.tiff", "BSE", "internal", 12),
    ("Topography3_Site_12.tiff", "SE", "topo3", 12),
    ("W03-Site12-Topography3-001.tif", "SE", "topo3", 12),
    ("topography7_site_5.tif", "SE", "topo7", 5),
]
RENAMED_PATTERNS = [ImagePattern("S{site}_INT", "internal"), ImagePattern("S{site}_TOPO{k}", "topo{k}"),
                    ImagePattern("{lot}/{wafer}/img_{site}", "internal")]


class ImageDefaultsTest(unittest.TestCase):
    """acceptance.md B11a (D-16): the built-in rules match tokens, not a whole name."""

    def test_b11a(self):
        for name, det, ch, site in B11A:
            got = parse_image_name(name)
            self.assertIsNotNone(got, name)
            self.assertEqual((got.detector, got.channel, got.site), (det, ch, site), name)
        for name in ("Site_12.tiff", "Internal_12.tiff", "Topography_Site_3.tif", "notes.txt", "Internal_Site_.tif"):
            self.assertIsNone(parse_image_name(name), name)

    def test_both_words_are_se(self):
        got = parse_image_name("Internal_Topography2_Site_4.tif")
        self.assertEqual((got.detector, got.channel, got.site), ("SE", "topo2", 4))

    def test_extensions_and_equality(self):
        self.assertEqual(IMAGE_EXTENSIONS, (".tif", ".tiff", ".png", ".jpg", ".jpeg", ".bmp"))
        self.assertEqual(parse_image_name("Internal_Site_3.PNG"), ImageName("internal", 3))
        self.assertIsNone(parse_image_name("Internal_Site_3.gif"))
        # detector is not part of equality: ImageName(channel, site) compares as before
        self.assertEqual(ImageName("internal", 3, detector="BSE"), ImageName("internal", 3))
        self.assertEqual([p.detector for p in DEFAULT_IMAGE_PATTERNS], ["SE", "BSE"])


class ImagePatternsTest(unittest.TestCase):
    def test_renamed_names(self):
        got = parse_image_name("S012_INT.tif", RENAMED_PATTERNS)
        # D-37: the pattern's 'internal' is the built-in channel, with its detector (the pattern names none)
        self.assertEqual((got.channel, got.site, got.detector), ("internal", 12, "BSE"))
        got = parse_image_name("S012_TOPO2.tif", RENAMED_PATTERNS)
        self.assertEqual((got.channel, got.site), ("topo2", 12))
        folder = os.path.join("data", "renamed", "images_by_folder", "LOT01", "W01")
        got = parse_image_name("img_0012.png", RENAMED_PATTERNS, folder)
        self.assertEqual((got.channel, got.site, got.lot, got.wafer), ("internal", 12, "LOT01", "W01"))
        got = parse_image_name(os.path.join(folder, "IMG_0012.PNG"), RENAMED_PATTERNS)  # folder from the path
        self.assertEqual((got.lot, got.wafer), ("LOT01", "W01"))
        self.assertIsNone(parse_image_name("img_0012.png", RENAMED_PATTERNS))  # no folder to read lot from
        # the whole name must match
        for bad in ("S012_TOPO2x.tif", "xS012_INT.tif", "S012_INT.csv", "S_INT.tif"):
            self.assertIsNone(parse_image_name(bad, RENAMED_PATTERNS), bad)
        # without patterns the renamed files match nothing
        self.assertIsNone(parse_image_name("S012_INT.tif"))

    def test_project_before_defaults(self):
        mine = [ImagePattern("Internal_Site_{site}_", "bse")]
        self.assertEqual(parse_image_name("Internal_Site_5_.tif", mine).channel, "bse")
        self.assertEqual(parse_image_name("Internal_Site_5.tif", mine).channel, "internal")  # falls to default

    def test_regex_and_channel_placeholder(self):
        rx = ImagePattern(r"S(?P<site>\d+)_(?P<channel>[a-z]+)", "", True, "SE")
        got = parse_image_name("S7_abc.tif", [rx])
        self.assertEqual((got.channel, got.site, got.detector), ("abc", 7, "SE"))
        got = parse_image_name("x_Site_3_SE2.tif", [ImagePattern("*_Site_{site}_{channel}")])
        self.assertEqual((got.channel, got.site), ("SE2", 3))

    def test_check(self):
        self.assertIsNone(check_image_pattern(RENAMED_PATTERNS[1]))
        self.assertIn("{site}", check_image_pattern(ImagePattern("S_TOPO{k}", "topo{k}")))
        self.assertIn("{foo}", check_image_pattern(ImagePattern("S{site}_{foo}", "x")))
        self.assertIn("not valid", check_image_pattern(ImagePattern("S(?P<site>\\d+", "x", True)))
        self.assertIn("site", check_image_pattern(ImagePattern("S(\\d+)", "x", True)))
        self.assertIn("channel", check_image_pattern(ImagePattern("S{site}")))
        self.assertIn("{k}", check_image_pattern(ImagePattern("S{site}", "topo{k}")))
        self.assertIn("twice", check_image_pattern(ImagePattern("{site}_{site}", "x")))
        for p in DEFAULT_IMAGE_PATTERNS:
            self.assertIsNone(check_image_pattern(p))

    def test_suggest(self):
        p = suggest_image_pattern("W03_S012_TOPO2.tif", site_text="012", channel_text="TOPO2")
        self.assertEqual(p.template, "*_S{site}_{channel}")
        self.assertIsNone(check_image_pattern(p))
        for name, site in (("W03_S012_TOPO2.tif", 12), ("W11_S7_TOPO4.tif", 7)):
            self.assertEqual(parse_image_name(name, [p]).site, site)
        q = suggest_image_pattern("S012_TOPO2.tif", "012", "TOPO2")
        for k in range(1, 5):
            self.assertEqual(parse_image_name("S%d_TOPO%d.tif" % (k * 3, k), [q]).channel, "topo%d" % k)  # D-37
        one = suggest_image_pattern("img_0012.png", "0012")
        self.assertEqual((one.template, one.channel), ("img_{site}", "internal"))
        with self.assertRaises(DataError):
            suggest_image_pattern("S012.tif", "999")

    def test_preview(self):
        paths = ["a/S1_INT.tif", "b/x.tif", os.path.join("LOT01", "W01", "img_3.png"), "c/Internal_Site_2.tif"]
        pv = preview_image_patterns(paths, RENAMED_PATTERNS)
        self.assertEqual(list(pv.columns), ["path", "channel", "site", "lot", "wafer", "pattern"])
        self.assertEqual(pv["pattern"].tolist(), [0, -1, 2, -1])
        self.assertEqual(pv["lot"].tolist()[2], "LOT01")
        pv2 = preview_image_patterns(paths, list(RENAMED_PATTERNS) + list(DEFAULT_IMAGE_PATTERNS))
        self.assertEqual(pv2["pattern"].tolist(), [0, -1, 2, 4])


def _build(root):
    sem, tem = synth.make_data(wafers=(("LOT01", "W01"),))
    synth.write_csv(sem, os.path.join(root, "std", "LOT01.csv"))
    synth.write_csv(synth.renamed_sem(sem), os.path.join(root, "renamed", "sem_other_names.csv"))
    for name in ("S012_INT.tif", "S012_TOPO2.tif", "S013_TOPO1.tif"):
        synth.tiny_tiff(os.path.join(root, "renamed", "images", name))
    synth.tiny_tiff(os.path.join(root, "renamed", "images_by_folder", "LOT01", "W01", "img_0012.png"))
    synth.tiny_tiff(os.path.join(root, "std_images", "Internal_Site_12_.tiff"))
    return sem, tem


class WorkspaceNamesTest(_Tmp):
    def setUp(self):
        super().setUp()
        self.data = self.path("data")
        self.sem, self.tem = _build(self.data)
        self.ws = Workspace(self.path("ws"))

    def tearDown(self):
        self.ws.close()
        super().tearDown()

    def test_b9_set_file_kind_then_remember(self):
        ws = self.ws
        s = ws.scan_source(ws.add_source(self.data))
        self.assertEqual(s.by_kind.get("sem_csv"), 1)
        f = ws.files().set_index("name")
        fid = int(f.loc["sem_other_names.csv", "id"])
        self.assertEqual(f.loc["sem_other_names.csv", "kind"], "other_csv")
        with self.assertRaises(WorkspaceError):
            ws.set_file_kind(fid, "sem_csv")  # no roles found, none given
        with self.assertRaises(WorkspaceError):
            ws.set_file_kind(fid, "image")
        roles = detect_roles(list(pd.read_csv(f.loc["sem_other_names.csv", "path"], nrows=1).columns),
                             names=synth.renamed_name_map())
        ws.set_file_kind(fid, "sem_csv", roles)
        ds = ws.sem_datasets().set_index("name")
        self.assertIn("sem_other_names", ds.index)
        t = ws.load_sem(int(ds.loc["sem_other_names", "id"]))
        self.assertIn("M1_GLR_FSW_L0", t.features)  # no name map yet
        # the user's word survives a change of the file
        time.sleep(0.02)
        synth.write_csv(synth.renamed_sem(self.sem).iloc[:200], f.loc["sem_other_names.csv", "path"])
        ws.scan_source(1)
        self.assertEqual(ws.files().set_index("name").loc["sem_other_names.csv", "kind"], "sem_csv")
        # remember the names: features renamed, a second copy is recognised by the scan alone
        ws.save_name_map(synth.renamed_name_map())
        self.assertEqual(ws.name_map(), synth.renamed_name_map())
        t = ws.load_sem(int(ds.loc["sem_other_names", "id"]))
        self.assertIn("GLR_FSW_L0", t.features)
        synth.write_csv(synth.renamed_sem(self.sem), self.path("data", "copy", "again.csv"))
        s = ws.scan_source(1)
        self.assertEqual(ws.files().set_index("name").loc["again.csv", "kind"], "sem_csv")

    def test_save_name_map_registers_and_marks_for_reload(self):
        ws = self.ws
        ws.scan_source(ws.add_source(self.data))
        std_id = int(ws.sem_datasets()["id"].iloc[0])
        ws.summarise_sem(std_id)
        self.assertIsNotNone(ws.sem_datasets().set_index("id").loc[std_id, "n_rows"])
        ws.save_name_map(NameMap(key_aliases=synth.renamed_name_map().key_aliases))  # keys only
        ds = ws.sem_datasets().set_index("name")
        self.assertIn("sem_other_names", ds.index)  # registered without walking
        self.assertIsNotNone(ds.loc["LOT01", "n_rows"])  # its names are unchanged: not marked
        ws.save_name_map(NameMap(feature_rules=[("_L0$", "_LEVEL0")]))
        self.assertIsNone(ws.sem_datasets().set_index("id").loc[std_id, "n_rows"])  # marked for reload
        t = ws.load_sem(std_id)
        self.assertIn("GLR_FSW_LEVEL0", t.features)
        with self.assertRaises(WorkspaceError):
            ws.save_name_map(NameMap(feature_rules=[("(", "")]))

    def test_b11_patterns(self):
        ws = self.ws
        s = ws.scan_source(ws.add_source(self.data))
        self.assertEqual(s.by_kind.get("image_unmatched"), 4)
        self.assertEqual(s.by_kind.get("image"), 1)
        self.assertEqual(s.errors, [])
        self.assertEqual(len(ws.files("image_unmatched")), 4)
        with self.assertRaises(WorkspaceError):
            ws.save_image_patterns([ImagePattern("S_TOPO", "x")])
        self.assertEqual(ws.image_patterns(), [])
        s = ws.save_image_patterns(RENAMED_PATTERNS)
        self.assertEqual(ws.image_patterns(), RENAMED_PATTERNS)
        self.assertEqual((s.n_files, s.n_changed, s.by_kind), (5, 4, {"image": 5}))
        self.assertEqual(len(ws.files("image_unmatched")), 0)
        imgs = ws.images().set_index("name")
        self.assertEqual((imgs.loc["S012_TOPO2.tif", "channel"], imgs.loc["S012_TOPO2.tif", "site"]), ("topo2", 12))
        self.assertEqual((imgs.loc["img_0012.png", "LOTID"], imgs.loc["img_0012.png", "WAFERID"]), ("LOT01", "W01"))
        self.assertEqual(imgs.loc["Internal_Site_12_.tiff", "detector"], "BSE")
        # taking the patterns away puts them back to unmatched; a later scan walks nothing new
        s = ws.save_image_patterns([])
        self.assertEqual(s.by_kind, {"image": 1, "image_unmatched": 4})
        self.assertEqual(len(ws.images()), 1)
        ws.save_image_patterns(RENAMED_PATTERNS)
        s = ws.scan_source(1)
        self.assertEqual((s.n_new, s.n_changed), (0, 0))
        self.assertEqual(len(ws.images()), 5)

    def test_save_image_patterns_timing(self):
        folder = self.path("many")
        os.makedirs(folder)
        for i in range(5000):
            with open(os.path.join(folder, "S%04d_TOPO%d.tif" % (i // 4, i % 4 + 1)), "wb") as fh:
                fh.write(b"x")
        ws = self.ws
        s = ws.scan_source(ws.add_source(folder))
        self.assertEqual(s.by_kind, {"image_unmatched": 5000})
        base = [quiet_baseline()]
        t0 = time.perf_counter()
        s = ws.save_image_patterns(RENAMED_PATTERNS)
        dt = time.perf_counter() - t0
        base.append(quiet_baseline())
        print("\n[names] save_image_patterns on 5000 registered image files: %.3f s (budget 1 s)" % dt, end="")
        self.assertEqual(s.by_kind, {"image": 5000})
        t0 = time.perf_counter()
        s = ws.save_image_patterns(RENAMED_PATTERNS)
        dt2 = time.perf_counter() - t0
        print("\n[names] again, nothing changes: %.3f s" % dt2, end="")
        self.assertEqual(s.n_changed, 0)
        # last: a miss on a loaded machine skips the test, after every check above has run
        check_budget(self, dt, 1.0, "[names] save_image_patterns on 5000 image files", base)

    def test_workspace_made_before_w2f(self):
        ws = self.ws
        sid = ws.add_source(self.data)
        ws.scan_source(sid)
        before = ws.files()[["path", "kind"]].sort_values("path").reset_index(drop=True)
        n_img = len(ws.images())
        ws.close()
        # make it look like a workspace written before this change: the old file and image tables
        con = sqlite3.connect(os.path.join(self.path("ws"), "semlab.sqlite"), isolation_level=None)
        con.execute("PRAGMA foreign_keys=OFF")
        con.execute("BEGIN")
        con.execute("UPDATE file SET kind = 'image', status = 'error', error = 'old' WHERE kind = 'image_unmatched'")
        con.execute("CREATE TABLE file_old (id INTEGER PRIMARY KEY, source_id INTEGER NOT NULL REFERENCES source(id) "
                    "ON DELETE CASCADE, path TEXT NOT NULL UNIQUE, folder TEXT NOT NULL, name TEXT NOT NULL, "
                    "kind TEXT NOT NULL CHECK (kind IN ('sem_csv','tem_csv','image','other_csv')), "
                    "size INTEGER NOT NULL, mtime REAL NOT NULL, status TEXT NOT NULL DEFAULT 'ok' "
                    "CHECK (status IN ('ok','missing','error')), error TEXT)")
        con.execute("INSERT INTO file_old SELECT id, source_id, path, folder, name, kind, size, mtime, status, error "
                    "FROM file")
        con.execute("DROP TABLE file")
        con.execute("ALTER TABLE file_old RENAME TO file")
        con.execute("CREATE TABLE image_old (id INTEGER PRIMARY KEY, file_id INTEGER NOT NULL UNIQUE REFERENCES "
                    "file(id) ON DELETE CASCADE, channel TEXT NOT NULL CHECK (channel IN "
                    "('internal','topo1','topo2','topo3','topo4')), site INTEGER NOT NULL)")
        con.execute("INSERT INTO image_old SELECT id, file_id, channel, site FROM image")
        con.execute("DROP TABLE image")
        con.execute("ALTER TABLE image_old RENAME TO image")
        con.execute("UPDATE meta SET value = '1' WHERE key = 'schema_version'")
        con.execute("COMMIT")
        con.close()
        ws = self.ws = Workspace(self.path("ws"))
        con = ws._conn()
        # opened by today's program: brought to the latest version (4 since W3, D-32)
        self.assertEqual(con.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()[0], "16")   # W8 pos features (D-50 C), W8 placement proof (D-51), W8 refined points (D-53), W6 (D-48), W7 (D-49), W8 (D-50), W8 placement
        self.assertEqual(con.execute("PRAGMA foreign_key_check").fetchall(), [])
        self.assertEqual(con.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        self.assertEqual(len(ws.images()), n_img)
        self.assertEqual(len(ws.sem_datasets()), 1)
        # the old error rows are read again by the patterns (no walk), and the scan works as before
        s = ws.save_image_patterns(RENAMED_PATTERNS)
        self.assertEqual(s.by_kind, {"image": 5})
        after = ws.files()[["path", "kind"]].sort_values("path").reset_index(drop=True)
        self.assertEqual(after["path"].tolist(), before["path"].tolist())
        ws.save_image_patterns([])
        s = ws.scan_source(sid)
        self.assertEqual(s.errors, [])
        # deleting a source still cascades through the rebuilt tables
        ws.remove_source(sid)
        self.assertEqual(len(ws.files()), 0)
        self.assertEqual(len(ws.images()), 0)


class NothingNamesAChannelTest(unittest.TestCase):
    """Brief item 5: semlab/data depends on no channel name and no feature name."""

    def test_grep(self):
        root = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                            "semlab", "data")
        hits = []
        for name in sorted(os.listdir(root)):
            if not name.endswith(".py"):
                continue
            with open(os.path.join(root, name), encoding="utf-8") as fh:
                for i, line in enumerate(fh, 1):
                    code = line.split("#", 1)[0]
                    if re.search(r"\b(GLR|OVL|EDGE)_|_L[01]\b|['\"]topo\d['\"]", code):
                        hits.append("%s:%d: %s" % (name, i, line.strip()))
        self.assertEqual(hits, [])


if __name__ == "__main__":
    unittest.main()
