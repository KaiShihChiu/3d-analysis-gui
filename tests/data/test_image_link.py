"""W8-data-image-link (decision D-50, part A): an image folder belongs to a SEM csv; what the link covers; the
positions of one site for the image viewer; the pixel size a file states.

- The link (schema 9): `image_folder.dataset_id` / `dataset_source` ('none', 'path', 'user'). A folder whose lot and
  wafer name exactly one summarised csv is proposed for it ('path'); `set_folder_csv` sets it by hand, a csv or none,
  and no scan, summary or wafer change replaces that; `proposal=True` goes back to the path's word. A workspace of
  schema 8 opens, gains the two columns and its proposals, every folder and its lot and wafer kept.
- `folder_coverage`: per channel, the images' sites the csv has and lacks and the csv's sites with no image; the csv's
  sites come from its keys file when the summary's n_sites says it holds them all (one site per die), else from
  its table (`csv_sites`, attrs["sites_from"]).
- `site_positions`: the rows of one site in one care area, with the XLOCAL / YLOCAL, group and ROW / COL the tables
  read (checked against add_local_coords, location_groups and position_grid on the whole csv); 50 ms warm.
- `image_pixel_size`: FEI / Thermo Fisher, Zeiss and ImageJ tags read; a print resolution or nothing: 'unknown'.

Fixtures: qa's `real` preset (images per site in images/LOT01/W01 and W02, one csv per wafer, care areas LE500 and
LE1000 with one site per die) and `by_dataset` (six csv that all say LOT01 / W01: no folder is proposed), both read
only through `synth.fixture_tree`; a small tree of synth.Real csv (one with two sites per die) of its own."""
import os
import shutil
import sqlite3
import tempfile
import time
import unittest

import numpy as np
import pandas as pd

from semlab.data import (DataError, Workspace, WorkspaceError, add_local_coords, feature_points, image_pixel_size,
                         location_groups, position_grid, sniff_csv)
from semlab.data import store as S
from tests._timing import check_budget, quiet_baseline
from tests.data import synth

load_tests = synth.prefetching("real", "by_dataset")       # the trees below are written by child processes at once

OLD_IMAGE_FOLDER = """CREATE TABLE image_folder_old (
  folder TEXT PRIMARY KEY, wafer_id INTEGER REFERENCES wafer(id),
  wafer_source TEXT NOT NULL DEFAULT 'none' CHECK (wafer_source IN ('none','path','user')))"""


def _summarise_all(ws):
    for did in ws.sem_datasets()["id"]:
        try:
            ws.summarise_sem(int(did))
        except DataError:
            pass        # qa's awkward csv that do not load


def _channels(cov):
    """The coverage rows of every care area, by channel ('' first: every channel)."""
    out = cov.loc[cov["carearea"] == ""].set_index("channel")
    out.attrs = dict(cov.attrs)
    return out


def _areas(cov):
    """The coverage rows per care area (every channel)."""
    return cov.loc[cov["carearea"] != ""].set_index("carearea")


def _ids(ws):
    ds = ws.sem_datasets()
    return dict(zip(ds["name"], (int(x) for x in ds["id"])))


class _Tree(unittest.TestCase):
    """A tree of its own: csv A (LOT01/W01, one site per die), B (LOT01/W02, two sites per die) and image folders
    images/LOT01/W01 (sites 1, 2, 3 and 40), images/LOT01/W02 (sites 1, 2) and misc (site 5)."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="semlab_imglink_")
        self.data = os.path.join(self.dir, "data")
        one = synth.Real(wafers=(("LOT01", "W01"),), careareas=("LE500", "LE1000"), seed=3)
        two = synth.Real(wafers=(("LOT01", "W02"),), careareas=("LE500",), seed=4, sites="multi")
        self.one, self.two = one, two
        self.path_a = os.path.join(self.data, "sem", "A.csv")
        self.path_b = os.path.join(self.data, "sem", "B.csv")
        synth.write_csv(one.sem, self.path_a)
        synth.write_csv(two.sem, self.path_b)
        # C: the owner's shape (D-50 answers): each care area's positions are sites of their own (LE1000: 101..125)
        three = synth.Real(wafers=(("LOT01", "W03"),), careareas=("LE500", "LE1000"), seed=5)
        sem = three.sem.copy()
        sem.loc[sem["CAREAREA"] == "LE1000", "SITE"] += 100
        self.three = sem
        self.path_c = os.path.join(self.data, "sem", "C.csv")
        synth.write_csv(sem, self.path_c)
        self.f1 = os.path.join(self.data, "images", "LOT01", "W01")
        self.f2 = os.path.join(self.data, "images", "LOT01", "W02")
        self.misc = os.path.join(self.data, "images", "misc")
        for s in (1, 2, 3, 40):
            synth.tiny_tiff(os.path.join(self.f1, "Internal_Site_%d_.tiff" % s))
        for s in (1, 2):
            synth.tiny_tiff(os.path.join(self.f1, "Topography1_Site_%d.tiff" % s))
            synth.tiny_tiff(os.path.join(self.f2, "Internal_Site_%d_.tiff" % s))
        synth.tiny_tiff(os.path.join(self.misc, "Internal_Site_5_.tiff"))
        self.ws = Workspace(os.path.join(self.dir, "ws"))
        self.sid = self.ws.add_source(self.data)
        self.ws.scan_source(self.sid)

    def tearDown(self):
        self.ws.close()
        shutil.rmtree(self.dir, ignore_errors=True)

    def folders(self):
        return self.ws.image_folders().set_index("folder")


class LinkTest(_Tree):
    def test_fixture_kinds(self):
        for p in (self.path_a, self.path_b, self.path_c):
            self.assertEqual(sniff_csv(p).kind, "sem_csv")
        self.assertEqual(len(self.ws.images()), 9)

    def test_proposal_and_the_users_word(self):
        ws = self.ws
        f = self.folders()
        self.assertEqual(list(ws.image_folders().columns),
                         ["folder", "n_images", "LOTID", "WAFERID", "wafer_source", "dataset_id", "dataset_name",
                          "dataset_label", "dataset_source"])
        self.assertEqual(set(f["dataset_source"]), {"none"})       # no csv summarised: no lot or wafer known
        self.assertTrue(all(v is None for v in f["dataset_id"]))
        ids = _ids(ws)
        _summarise_all(ws)
        f = self.folders()
        self.assertEqual((f.loc[self.f1, "dataset_id"], f.loc[self.f1, "dataset_source"]), (ids["A"], "path"))
        self.assertEqual((f.loc[self.f2, "dataset_id"], f.loc[self.f2, "dataset_source"]), (ids["B"], "path"))
        self.assertEqual((f.loc[self.f1, "dataset_name"], f.loc[self.f1, "dataset_label"]), ("A", ""))
        self.assertEqual((f.loc[self.misc, "dataset_id"], f.loc[self.misc, "dataset_source"]), (None, "none"))
        ws.set_sem_label(ids["A"], "first wafer")
        self.assertEqual(self.folders().loc[self.f1, "dataset_label"], "first wafer")
        # by hand: a csv, and none; a rescan, a summary and a wafer change keep both
        self.assertEqual(ws.set_folder_csv(self.misc, ids["B"]), (ids["B"], "user"))
        self.assertEqual(ws.set_folder_csv(self.f1, None), (None, "user"))
        ws.scan_source(self.sid)
        _summarise_all(ws)
        ws.set_folder_wafer(self.f1, "LOT01", "W02")
        f = self.folders()
        self.assertEqual((f.loc[self.misc, "dataset_id"], f.loc[self.misc, "dataset_source"]), (ids["B"], "user"))
        self.assertEqual((f.loc[self.f1, "dataset_id"], f.loc[self.f1, "dataset_source"]), (None, "user"))
        self.assertEqual((f.loc[self.f1, "WAFERID"], f.loc[self.f1, "wafer_source"]), ("W02", "user"))
        # back to the proposal: the folder's lot and wafer are now LOT01/W02, which is B's
        self.assertEqual(ws.set_folder_csv(self.f1, None, proposal=True), (ids["B"], "path"))
        ws.set_folder_wafer(self.f1, "LOT01", "W01")
        self.assertEqual(self.folders().loc[self.f1, "dataset_id"], ids["A"])   # a proposal follows the wafer
        # images of a csv's folders (the call to use since D-50); images(lot, wafer) as before
        self.assertEqual(sorted(set(ws.images(dataset_id=ids["B"])["folder"])), sorted([self.f2, self.misc]))
        self.assertEqual(len(ws.images(dataset_id=ids["A"])), 6)
        self.assertEqual(len(ws.images(lot="LOT01", wafer="W01")), 6)
        with self.assertRaises(WorkspaceError):
            ws.set_folder_csv("/no/such/folder", ids["A"])
        with self.assertRaises(WorkspaceError):
            ws.set_folder_csv(self.misc, 9999)

    def test_a_second_csv_of_the_wafer_takes_the_proposal_back(self):
        ws = self.ws
        _summarise_all(ws)
        self.assertEqual(self.folders().loc[self.f1, "dataset_source"], "path")
        shutil.copy(self.path_a, os.path.join(self.data, "sem", "A_again.csv"))
        ws.scan_source(self.sid)
        _summarise_all(ws)
        f = self.folders()
        self.assertEqual((f.loc[self.f1, "dataset_id"], f.loc[self.f1, "dataset_source"]), (None, "none"))
        self.assertEqual(f.loc[self.f2, "dataset_source"], "path")       # W02 is still B's alone

    def test_a_changed_csv_keeps_its_proposal_until_read_again(self):
        ws = self.ws
        _summarise_all(ws)
        ids = _ids(ws)
        time.sleep(0.02)
        synth.write_csv(self.one.sem.iloc[:-5], self.path_a)
        ws.scan_source(self.sid)                     # A's summary is cleared: its wafers are not known now
        self.assertEqual(self.folders().loc[self.f1, "dataset_id"], ids["A"])
        ws.summarise_sem(ids["A"])
        self.assertEqual(self.folders().loc[self.f1, "dataset_source"], "path")

    def test_coverage(self):
        ws = self.ws
        _summarise_all(ws)
        ids = _ids(ws)
        raw = ws.folder_coverage(self.f1)
        self.assertEqual(list(zip(raw["channel"], raw["carearea"])),
                         [("", ""), ("internal", ""), ("topo1", ""), ("", "LE500"), ("", "LE1000")])
        cov = _channels(raw)
        # every site of A has rows in both care areas (synth.Real): counted under each and named
        per = _areas(raw)
        self.assertEqual(per.loc["LE1000", ["n_matched", "n_no_image"]].tolist(), [3, 22])
        self.assertEqual((raw.attrs["n_shared_sites"], raw.attrs["shared_sites"]), (25, list(range(1, 21))))
        self.assertIn("more than one care area", raw.attrs["note"])
        every = cov.loc[""]
        self.assertEqual((every["n_images"], every["n_sites"], every["n_matched"], every["n_lacking"]), (6, 4, 3, 1))
        self.assertEqual(every["lacking"], [40])
        self.assertEqual(every["n_no_image"], 25 - 3)
        self.assertEqual(every["no_image"], list(range(4, 24)))          # the first LISTED_SITES
        self.assertEqual(len(every["no_image"]), S.LISTED_SITES)
        self.assertEqual((cov.loc["topo1", "n_matched"], cov.loc["topo1", "n_no_image"]), (2, 23))
        self.assertEqual(cov.attrs["sites_from"], "keys")                # one site per die: the keys file
        self.assertEqual((cov.attrs["n_csv_sites"], cov.attrs["careareas"]), (25, ["LE500", "LE1000"]))
        # B has two sites per die (1..50): the keys file holds one row per die, so the table is read
        cov_b = ws.folder_coverage(self.f1, dataset_id=ids["B"])
        self.assertEqual(cov_b.attrs["sites_from"], "table")
        self.assertEqual(cov_b.attrs["n_csv_sites"], 50)
        self.assertEqual(_channels(cov_b).loc["", "lacking"], [])
        self.assertEqual(cov_b.attrs["n_shared_sites"], 0)
        # C (the owner's shape): a site number belongs to one care area, LE1000's sites are 101..125
        cov_c = ws.folder_coverage(self.f1, dataset_id=ids["C"])
        per = _areas(cov_c)
        self.assertEqual((cov_c.attrs["n_shared_sites"], cov_c.attrs["note"]), (0, ""))
        self.assertEqual(per.loc["LE500", ["n_matched", "n_lacking", "n_no_image"]].tolist(), [3, 1, 22])
        self.assertEqual(per.loc["LE1000", ["n_matched", "n_lacking", "n_no_image"]].tolist(), [0, 4, 25])
        self.assertEqual(per.loc["LE1000", "no_image"][:2], [101, 102])
        sites = ws.csv_sites(ids["B"])
        self.assertEqual(sites["SITE"].tolist(), list(range(1, 51)))
        self.assertEqual(sites["SITE"].tolist(), sorted(self.two.sem["SITE"].unique().tolist()))
        # what the keys hold equals the table where it is used
        a_keys = ws.csv_sites(ids["A"])
        a_table = S.Workspace._site_rows(ws.load_sem(ids["A"]).df)
        pd.testing.assert_frame_equal(a_keys.reset_index(drop=True), a_table.reset_index(drop=True))
        ws.set_folder_csv(self.misc, None)
        with self.assertRaises(WorkspaceError):
            ws.folder_coverage(self.misc)                                # linked to no csv

    def test_site_positions_of_two_sites_in_a_die(self):
        ws = self.ws
        ids = _ids(ws)
        p1 = ws.site_positions(ids["B"], 1)       # row 0 of group A of the first die
        p2 = ws.site_positions(ids["B"], 2)       # the rest of that die
        self.assertEqual(len(p1), 20)
        self.assertEqual(set(p1["ROW"]), {0})
        self.assertEqual(len(p2), 580 + 60 + 1)
        self.assertEqual(len(set(zip(p1["XINDEX"], p1["YINDEX"])) | set(zip(p2["XINDEX"], p2["YINDEX"]))), 1)
        self.assertEqual(len(ws.site_positions(ids["B"], 999)), 0)
        self.assertIn("no row of site 999", ws.site_positions(ids["B"], 999).attrs["note"])
        self.assertEqual(p1.attrs["carearea"], "LE500")                  # B's only care area

    def test_the_care_area_is_the_sites_own(self):
        """Without a care area the site's rows say it (one care area per site, the owner's data); a site under two
        is named, not guessed."""
        ws = self.ws
        ids = _ids(ws)
        a = ws.site_positions(ids["C"], 7, features=["GLR_FSW_L0"])
        b = ws.site_positions(ids["C"], 107, features=["GLR_FSW_L0"])
        self.assertEqual((a.attrs["carearea"], set(a["CAREAREA"]), len(a)), ("LE500", {"LE500"}, 661))
        self.assertEqual((b.attrs["carearea"], set(b["CAREAREA"]), len(b)), ("LE1000", {"LE1000"}, 660))
        self.assertEqual(set(zip(a["XINDEX"], a["YINDEX"])), set(zip(b["XINDEX"], b["YINDEX"])))
        self.assertEqual(len(ws.site_positions(ids["C"], 107, carearea="LE500")), 0)
        with self.assertRaises(DataError) as e:
            ws.site_positions(ids["A"], 7)
        self.assertIn("LE500, LE1000", str(e.exception))
        self.assertEqual(ws.site_positions(ids["C"], 999).attrs["carearea"], "")


class OldWorkspaceTest(_Tree):
    def test_schema_8_opens(self):
        ws = self.ws
        _summarise_all(ws)
        ws.set_folder_wafer(self.misc, "LOT01", "W02")
        before = ws.image_folders()[["folder", "n_images", "LOTID", "WAFERID", "wafer_source"]]
        root = ws.root
        ws.close()
        con = sqlite3.connect(os.path.join(root, "semlab.sqlite"))
        con.execute("PRAGMA foreign_keys=OFF")
        con.execute(OLD_IMAGE_FOLDER)
        con.execute("INSERT INTO image_folder_old SELECT folder, wafer_id, wafer_source FROM image_folder")
        con.execute("DROP TABLE image_folder")
        con.execute("ALTER TABLE image_folder_old RENAME TO image_folder")
        con.execute("UPDATE meta SET value = '8' WHERE key = 'schema_version'")
        con.commit()
        con.close()
        self.ws = ws = Workspace(root)
        self.assertEqual(ws._one("SELECT value FROM meta WHERE key = 'schema_version'")[0], S.SCHEMA_VERSION)
        self.assertEqual(S.SCHEMA_VERSION, "17")      # 13: D-50 part C; 12: D-51's placement proof; 11: D-53's refined points; 9 was D-50's link; 10 its placement (W8-data-placement)
        after = ws.image_folders()
        pd.testing.assert_frame_equal(after[list(before.columns)], before)
        ids = _ids(ws)
        f = after.set_index("folder")
        self.assertEqual((f.loc[self.f1, "dataset_id"], f.loc[self.f1, "dataset_source"]), (ids["A"], "path"))
        # misc says LOT01/W02 by hand (its wafer): proposed B, as a scan would
        self.assertEqual((f.loc[self.misc, "dataset_id"], f.loc[self.misc, "dataset_source"]), (ids["B"], "path"))
        cols = [r[1] for r in ws._conn().execute("PRAGMA table_info(image_folder)").fetchall()]
        self.assertEqual(cols, ["folder", "wafer_id", "wafer_source", "dataset_id", "dataset_source"])
        ws.close()
        self.ws = Workspace(root)                                       # a second open writes nothing new
        pd.testing.assert_frame_equal(self.ws.image_folders(), after)


class RealPresetTest(unittest.TestCase):
    """qa's real preset: images per site of LOT01_W01 and LOT01_W02 (five channels), care areas LE500 and LE1000."""

    @classmethod
    def setUpClass(cls):
        cls.root, cls.truth = synth.fixture_tree("real")
        cls.dir = tempfile.mkdtemp(prefix="semlab_imglink_real_")
        cls.ws = Workspace(os.path.join(cls.dir, "ws"))
        cls.ws.scan_source(cls.ws.add_source(cls.root))
        _summarise_all(cls.ws)
        cls.ids = _ids(cls.ws)

    @classmethod
    def tearDownClass(cls):
        cls.ws.close()
        shutil.rmtree(cls.dir, ignore_errors=True)

    def test_folders_are_proposed_their_csv(self):
        f = self.ws.image_folders()
        self.assertEqual(len(f), 2)
        got = {os.path.relpath(a, self.root).replace(os.sep, "/"): (n, s) for a, n, s in
               zip(f["folder"], f["dataset_name"], f["dataset_source"])}
        self.assertEqual(got, {"images/LOT01/W01": ("LOT01_W01", "path"), "images/LOT01/W02": ("LOT01_W02", "path")})
        for folder in f["folder"]:
            raw = self.ws.folder_coverage(folder)
            self.assertEqual(len(raw), 1 + 5 + 2)
            cov = _channels(raw)
            self.assertEqual(_areas(raw)["n_matched"].tolist(), [25, 25])
            self.assertEqual(raw.attrs["n_shared_sites"], 25)          # qa's site numbers are per die
            self.assertEqual(cov.loc["", "n_images"], 125)
            self.assertEqual((cov.loc["", "n_matched"], cov.loc["", "n_lacking"], cov.loc["", "n_no_image"]),
                             (25, 0, 0))
            self.assertEqual(cov.attrs["sites_from"], "keys")
            truth = [r for r in self.truth["images"]["files"] if os.path.join(self.root, *r["path"].split("/")[:-1])
                     == folder]
            self.assertEqual(len(truth), 125)

    def test_a_site_is_one_die_in_both_careareas(self):
        """The site number names one die's field of view; each care area gives its own positions of it."""
        did = self.ids["LOT01_W01"]
        sites = self.ws.csv_sites(did)
        self.assertEqual(len(sites), 25)
        self.assertTrue(all(v == ["LE500", "LE1000"] for v in sites["careareas"]))
        for site in (1, 13, 25):
            a = self.ws.site_positions(did, site, carearea="LE500")
            b = self.ws.site_positions(did, site, carearea="LE1000")
            self.assertEqual(len(set(zip(a["XINDEX"], a["YINDEX"]))), 1)
            self.assertEqual(set(zip(a["XINDEX"], a["YINDEX"])), set(zip(b["XINDEX"], b["YINDEX"])))
            self.assertEqual((len(a), len(b)), (661, 660))     # group C is in LE500 only
        with self.assertRaises(DataError):
            self.ws.site_positions(did, 1)                     # two care areas: name one

    def test_positions_are_the_tables_numbers(self):
        """Every row of site 7 in LE500 against an independent path: the csv's rows of the care area as
        load_sem_dataset reads them, add_local_coords on them, location_groups and position_grid per group."""
        did = self.ids["LOT01_W01"]
        feats = ["GLR_FSW_L0", "EDGE_RGH_L1", "OVL_X"]
        got = self.ws.site_positions(did, 7, carearea="LE500", features=feats)
        t = self.ws.load_sem_dataset(did, features="union", carearea="LE500")
        df = t.df.reset_index(drop=True)
        local, _pitch = add_local_coords(df)
        mine = local.loc[local["SITE"] == 7]
        self.assertEqual(got["SRCROW"].tolist(), mine["SRCROW"].astype(np.int64).tolist())
        np.testing.assert_array_equal(got["WAFERXREL"].to_numpy(), mine["WAFERXREL"].to_numpy(dtype=np.float64))
        np.testing.assert_array_equal(got["XLOCAL"].to_numpy(), mine["XLOCAL"].to_numpy(dtype=np.float64))
        np.testing.assert_array_equal(got["YLOCAL"].to_numpy(), mine["YLOCAL"].to_numpy(dtype=np.float64))
        for f in feats:
            np.testing.assert_array_equal(got[f].to_numpy(), mine[f].to_numpy(dtype=np.float64))
        self.assertEqual(set(got["WAFERID"]), {"LOT01_W01"})      # the wafer as the tables spell it (D-45)
        groups = location_groups(local, t.features)
        self.assertEqual([g.key for g in groups], [k for k, _n, _l in got.attrs["groups"]])
        n_checked = 0
        for g in groups:
            f = g.features[0]
            pts, _grid = position_grid(feature_points(local, f))
            on = local[f].notna().to_numpy()
            sel = (local.loc[on, "SITE"] == 7).to_numpy()
            mine_g = got.loc[got["group"] == g.key]
            self.assertEqual(mine_g["SRCROW"].tolist(), local.loc[on, "SRCROW"].astype(np.int64)[sel].tolist())
            self.assertEqual(mine_g["ROW"].tolist(), pts["ROW"].astype(np.int64)[sel].tolist(), g.name)
            self.assertEqual(mine_g["COL"].tolist(), pts["COL"].astype(np.int64)[sel].tolist(), g.name)
            n_checked += len(mine_g)
        self.assertEqual(n_checked, len(got))
        self.assertEqual((got["ROW"].max(), got.loc[got["group"] == groups[0].key, "COL"].max()), (29, 19))
        # the scale is the viewer's to work out, in the csv's units: the grid's spacing and the site's extent
        sx, sy = got.attrs["spacing"][groups[0].key]
        self.assertAlmostEqual(sx, 0.45, places=2)                       # tools.synth's grid pitch of group A
        self.assertAlmostEqual(sy, 0.35, places=2)
        ex, ey = got.attrs["extent"]
        self.assertAlmostEqual(ex, float(mine["WAFERXREL"].max() - mine["WAFERXREL"].min()))
        self.assertAlmostEqual(ey, float(mine["WAFERYREL"].max() - mine["WAFERYREL"].min()))
        self.assertTrue(np.isnan(got.attrs["spacing"][groups[-1].key][0]))   # group C: one point

    def test_the_viewer_budget(self):
        """50 ms warm for a site of 661 positions (budget of the brief); the cold costs are printed."""
        did = self.ids["LOT01_W02"]
        d2 = tempfile.mkdtemp(prefix="semlab_imglink_cold_")
        try:
            ws = Workspace(os.path.join(d2, "ws"))
            ws.scan_source(ws.add_source(os.path.join(self.root, "sem")))
            did = _ids(ws)["LOT01_W02"]
            ws.summarise_sem(did)        # the csv read and its table cache written (as the Registry does)
            t0 = time.perf_counter()
            ws.site_positions(did, 1, carearea="LE500", features=["GLR_FSW_L0"])
            first = time.perf_counter() - t0
            ws.close()
            ws = Workspace(os.path.join(d2, "ws"))
            t0 = time.perf_counter()
            ws.site_positions(did, 1, carearea="LE500", features=["GLR_FSW_L0"])
            reopened = time.perf_counter() - t0
            base = [quiet_baseline()]
            warm = []
            for site in range(2, 26):
                t0 = time.perf_counter()
                p = ws.site_positions(did, site, carearea="LE500", features=["GLR_FSW_L0", "GLR_BSW_L0"])
                warm.append(time.perf_counter() - t0)
            base.append(quiet_baseline())
            ws.close()
        finally:
            shutil.rmtree(d2, ignore_errors=True)
        print("\n[W8 site] %d positions: first call (table cache warm, facts cold) %.3f s, after a reopen (disk caches "
              "warm) %.3f s, warm max %.4f s median %.4f s" % (len(p), first, reopened, max(warm), float(np.median(warm))))
        self.assertEqual(len(p), 661)
        check_budget(self, max(warm), 0.05, "[W8 site] warm site_positions, worst of 24 sites", base)


class ByDatasetTest(unittest.TestCase):
    """qa's by_dataset preset: six csv that all say LOT01 / W01 (one csv is one wafer, D-45): a folder of that lot and
    wafer is proposed none; linked by hand, it covers the csv's sites 1..16."""

    def test_six_csv_of_one_wafer(self):
        root, truth = synth.fixture_tree("by_dataset")
        d = tempfile.mkdtemp(prefix="semlab_imglink_bd_")
        try:
            imgs = os.path.join(d, "images", "LOT01", "W01")
            for s in (3, 5, 17, 40):
                synth.tiny_tiff(os.path.join(imgs, "Internal_Site_%d_.tiff" % s))
            ws = Workspace(os.path.join(d, "ws"))
            ws.scan_source(ws.add_source(root))
            ws.scan_source(ws.add_source(os.path.join(d, "images")))
            _summarise_all(ws)
            f = ws.image_folders().set_index("folder")
            self.assertEqual((f.loc[imgs, "LOTID"], f.loc[imgs, "WAFERID"], f.loc[imgs, "dataset_source"]),
                             ("LOT01", "W01", "none"))
            ids = _ids(ws)
            ws.set_folder_csv(imgs, ids["W03_LE"])
            cov = _channels(ws.folder_coverage(imgs))
            every = cov.loc[""]
            self.assertEqual((every["n_matched"], every["lacking"], every["n_no_image"]), (2, [17, 40], 14))
            self.assertEqual(cov.attrs["n_csv_sites"], truth["sem_files"]["sem/W03_LE.csv"]["n_sites"])
            p = ws.site_positions(ids["W03_LE"], 3, carearea="500", features=["GLR_FSW_L0"])
            self.assertEqual(set(p["WAFERID"]), {"W03_LE"})
            self.assertEqual(len(set(zip(p["XINDEX"], p["YINDEX"]))), 1)
            self.assertGreater(len(p), 0)
            ws.close()
        finally:
            shutil.rmtree(d, ignore_errors=True)


class PixelSizeTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="semlab_pixel_")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def tiff(self, name, tags=None, dpi=None):
        from PIL import Image, TiffImagePlugin
        ifd = TiffImagePlugin.ImageFileDirectory_v2()
        for tag, (value, kind) in (tags or {}).items():
            ifd[tag] = value
            ifd.tagtype[tag] = kind
        path = os.path.join(self.dir, name)
        img = Image.fromarray(np.zeros((8, 10), dtype=np.uint8))
        kw = {"tiffinfo": ifd}
        if dpi is not None:
            kw["dpi"] = dpi
        img.save(path, format="TIFF", **kw)
        return path

    def test_tags(self):
        fei = self.tiff("fei.tif", {34682: ("[User]\r\nDate=x\r\n[Scan]\r\nPixelWidth=2.5e-09\r\n"
                                           "PixelHeight=2.6e-09\r\n", 2)})
        got = image_pixel_size(fei)
        self.assertEqual((got.source, got.known), ("fei", True))
        self.assertAlmostEqual(got.x_nm, 2.5)
        self.assertAlmostEqual(got.y_nm, 2.6)
        # SmartSEM writes its text as bytes (the micro sign is latin-1 0xB5)
        zeiss = self.tiff("zeiss.tif", {34118: ("AP_PIXEL_SIZE\r\nImage Pixel Size = 1.234 µm\r\n".encode("latin-1"),
                                                7)})
        got = image_pixel_size(zeiss)
        self.assertEqual(got.source, "zeiss")
        self.assertAlmostEqual(got.x_nm, 1234.0)
        imagej = self.tiff("ij.tif", {270: ("ImageJ=1.53t\nunit=nm\n", 2)}, dpi=(0.5, 0.25))
        got = image_pixel_size(imagej)
        self.assertEqual(got.source, "imagej")
        self.assertAlmostEqual(got.x_nm, 2.0)
        self.assertAlmostEqual(got.y_nm, 4.0)

    def test_unknown_is_said_not_guessed(self):
        got = image_pixel_size(self.tiff("plain.tif", dpi=(72, 72)))
        self.assertEqual((got.source, got.known, got.x_nm), ("unknown", False, None))
        self.assertIn("print resolution", got.note)
        got = image_pixel_size(synth.tiny_tiff(os.path.join(self.dir, "tiny.tiff")))
        self.assertEqual(got.source, "unknown")
        png = os.path.join(self.dir, "a.png")
        from PIL import Image
        Image.fromarray(np.zeros((4, 4), dtype=np.uint8)).save(png)
        self.assertEqual(image_pixel_size(png).source, "unknown")
        self.assertEqual(image_pixel_size(self.tiff("bad.tif", {34682: ("[Scan]\nPixelWidth=0\n", 2)})).source,
                         "unknown")
        broken = os.path.join(self.dir, "broken.tiff")
        with open(broken, "w") as fh:
            fh.write("text")
        with self.assertRaises(DataError):
            image_pixel_size(broken)


if __name__ == "__main__":
    unittest.main()
