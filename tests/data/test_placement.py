"""W8-data-placement (decision D-50 step 2, part A2): the placement of a csv's positions on its images, stored per
SEM csv and care area with a site's own offset; `place` and `unplace`, one arithmetic for the viewer and the score;
the scale proposals and the two-point fit (never stored by the program); the derived channel sumExternal; and the
part A defect qa found (a folder's wafer guessed from its wafer alone while fewer lots were known).

Fixture: qa's `placed` preset (tools.synth, through `synth.fixture_tree`), four csv with images drawn at every csv
position under a placement its truth states (truth key `placed`):

| csv       | unit | nm/px | px per unit | turn | flip | tag        | image          |
| LOT05_W01 | um   | 1     | 1000        | 0    | none | FEI        | 224 px, 16-bit |
| LOT05_W02 | mm   | 0.5   | 2,000,000   | 0    | none | none       | 448 px, 8-bit  |
| LOT06_W01 | um   | 0.5   | 2000        | 90   | x    | Zeiss, odd | 448 px, 8-bit  |
| LOT06_W02 | mm   | 1     | 1,000,000   | 0    | none | ImageJ     | 224 px, 8-bit  |

The truth's arithmetic: pixel = A (p - c) + image centre + offset + site shift, c the middle of the extent of the
site's positions; this module's `place` is held to its listed pixels (`positions_px`) within 0.01 px."""
import os
import shutil
import sqlite3
import tempfile
import time
import unittest

import numpy as np
import pandas as pd
from PIL import Image

from semlab.data import (SUM_EXTERNAL, DataError, Placement, Workspace, WorkspaceError, fit_two_points,
                         image_pixel_size, mean_of_images, place, placement_matrix, scale_candidates, site_centre,
                         sniff_csv, unplace)
from semlab.data import store as S
from tests.data import synth

load_tests = synth.prefetching("placed")       # the trees below are written by child processes at once

TOPO = ("topo1", "topo2", "topo3", "topo4")
PX_TOL = 0.01          # the done-when: place() against the truth's positions_px
MATRIX_TOL = 1e-6      # the done-when: the two-point fit against the truth's matrix, relative


def _tree():
    root, truth = synth.fixture_tree("placed")
    return root, truth["placed"]


def _truth_placement(ce) -> Placement:
    p = ce["placement"]
    return Placement(p["px_per_unit"], p["px_per_unit"], p["turn_deg"], p["flip"], p["offset_px"][0],
                     p["offset_px"][1])


def _sites(root, p):
    """(csv name, entry, care area, its entry, site, the site's rows, xy) for every site of every care area."""
    for name, e in p["csv"].items():
        df = pd.read_csv(os.path.join(root, *e["path"].split("/")))
        for ca, ce in e["careareas"].items():
            sub = df.loc[df["CAREAREA"] == ca]
            for site in ce["sites"]:
                rows = sub.loc[sub["SITE"] == site]
                yield name, e, ca, ce, site, rows, rows[["WAFERXREL", "WAFERYREL"]].to_numpy(dtype=float)


def _listed(e, ca, site):
    """The truth's pixels of a site in its first care area's row order (the shared shape's second care area has the
    same positions in the same order)."""
    return np.array([r[1:] for r in e["sites"][str(site)]["positions_px"]], dtype=float)


def _shift(e, site):
    return tuple(e["site_shift_px"].get(str(site), (0.0, 0.0)))


def _kept(prop):
    return {(c.unit, c.nm_per_px[0]) for c in prop.candidates}


def _truth_kept(e):
    return {(c["unit"], c["nm_per_px"]) for c in e["scale_candidates"] if c["fits"] and not c["too_fine"]}


class ArithmeticTest(unittest.TestCase):
    """place / unplace / the two-point fit / the scale candidates on the truth's numbers, no workspace."""

    @classmethod
    def setUpClass(cls):
        cls.root, cls.p = _tree()

    def test_fixture_kinds(self):
        for e in self.p["csv"].values():
            self.assertEqual(sniff_csv(os.path.join(self.root, *e["path"].split("/"))).kind, "sem_csv")

    def test_matrix_is_the_truths(self):
        for name, e in self.p["csv"].items():
            for ca, ce in e["careareas"].items():
                np.testing.assert_array_equal(_truth_placement(ce).matrix(), np.array(ce["placement"]["matrix"]),
                                              err_msg="%s %s" % (name, ca))

    def test_place_gives_the_truths_pixels_and_unplace_the_positions(self):
        worst, worst_back, n = 0.0, 0.0, 0
        for name, e, ca, ce, site, _rows, xy in _sites(self.root, self.p):
            pl = _truth_placement(ce)
            centre = site_centre(xy)
            np.testing.assert_allclose(centre, e["sites"][str(site)]["centre"], rtol=0, atol=1e-12)
            got = place(xy, pl, e["image_size"], centre, _shift(e, site))
            worst = max(worst, float(np.abs(got - _listed(e, ca, site)).max()))
            back = unplace(got, pl, e["image_size"], centre, _shift(e, site))
            worst_back = max(worst_back, float(np.abs(back - xy).max() * ce["placement"]["px_per_unit"]))
            n += len(xy)
        print("\n[W8 place] %d positions: worst |place - truth| %.5f px, worst |unplace(place) - p| %.2e px"
              % (n, worst, worst_back))
        self.assertLessEqual(worst, PX_TOL)
        self.assertLessEqual(worst_back, 1e-6)

    def test_two_point_fit_gives_the_truths_matrix(self):
        worst, worst_off = 0.0, 0.0
        for name, e, ca, ce, site, _rows, xy in _sites(self.root, self.p):
            px = _listed(e, ca, site)
            i, j = int(np.argmin(xy.sum(axis=1))), int(np.argmax(xy.sum(axis=1)))     # two corners apart
            fit = fit_two_points(xy[[i, j]], px[[i, j]], e["image_size"], site_centre(xy), ce["placement"]["flip"],
                                 site_offset=_shift(e, site))
            k = ce["placement"]["px_per_unit"]
            worst = max(worst, float(np.abs(fit.matrix() - np.array(ce["placement"]["matrix"])).max() / k))
            worst_off = max(worst_off, float(np.abs(np.array([fit.offset_x, fit.offset_y])
                                                    - np.array(ce["placement"]["offset_px"])).max()))
            self.assertEqual((fit.rotation % 360.0, fit.flip), (float(ce["placement"]["turn_deg"]),
                                                                ce["placement"]["flip"]), (name, ca, site))
        print("\n[W8 two points] worst |A - truth| / scale %.2e, worst offset %.5f px" % (worst, worst_off))
        self.assertLessEqual(worst, MATRIX_TOL)
        self.assertLessEqual(worst_off, PX_TOL)

    def test_two_point_fit_any_angle_and_both_flips(self):
        rng = np.random.RandomState(3)
        xy = rng.uniform(-1.0, 1.0, (12, 2))
        for flip in ("none", "x", "y"):
            for rot in (0.0, 30.0, -135.5, 90.0, 180.0):
                truth = Placement(812.5, 812.5, rot, flip, -7.25, 3.5)
                px = place(xy, truth, (500, 400), site_centre(xy))
                fit = fit_two_points(xy[[0, 5]], px[[0, 5]], (500, 400), site_centre(xy), flip)
                np.testing.assert_allclose(fit.matrix(), truth.matrix(), rtol=0, atol=1e-9 * 812.5)
                np.testing.assert_allclose(place(xy, fit, (500, 400), site_centre(xy)), px, atol=1e-8)
        with self.assertRaises(DataError):
            fit_two_points(xy[[0, 0]], px[[0, 5]], (500, 400), site_centre(xy))
        # flip 'y' is flip 'x' turned by 180: one matrix
        np.testing.assert_allclose(placement_matrix(2, 2, 0, "y"), placement_matrix(2, 2, 180, "x"), atol=0)

    def test_scale_candidates_are_the_truths(self):
        """With no pixel size given, each site is offered the truth's candidates (`fits` and not `too_fine`: one on
        LOT05_W01 and LOT06_W02, two on LOT05_W02 and LOT06_W01), the true one first; a file's own tag gives the true
        scale alone; a typed pixel size with a chosen unit gives exactly one."""
        lines = {}
        for name, e, ca, ce, site, _rows, xy in _sites(self.root, self.p):
            prop = scale_candidates(xy, e["image_size"])
            self.assertEqual(_kept(prop), _truth_kept(e), (name, ca, site, [c.words for c in prop.candidates]))
            true_k = ce["placement"]["px_per_unit"]
            first = prop.candidates[0]
            self.assertEqual((first.placement.scale_x, first.unit), (true_k, e["unit"]), (name, ca, site))
            self.assertEqual((first.placement.offset_x, first.placement.offset_y, first.placement.rotation), (0, 0, 0))
            lines.setdefault(name, [c.words for c in prop.candidates])
            # the spacing said is the grid's smaller pitch (the nearest neighbour, jitter of 0.2 nm in it)
            pitch_px = min(ce["pitch_units"]) * true_k
            self.assertAlmostEqual(first.pitch_px / pitch_px, 1.0, delta=0.02, msg=(name, ca, site))
            self.assertIn("nm apart = %.4g px" % first.pitch_px, first.words)
            # the file's tag (Internal of the site): the true one alone when the file states its size
            f = [x for x in self.p["files"] if x["csv"] == name and x["SITE"] == site and x["channel"] == "internal"][0]
            ps = image_pixel_size(os.path.join(self.root, *f["path"].split("/")))
            tagged = scale_candidates(xy, e["image_size"], pixel_size=ps)
            if f["tag"]:
                self.assertEqual(_kept(tagged), {(e["unit"], e["nm_per_px"])}, (name, site))
                self.assertEqual(tagged.candidates[0].pixel_source, f["tag"])
            else:
                self.assertEqual(_kept(tagged), _truth_kept(e))
            # typed and chosen: exactly one, also one that does not fit (said in its words)
            one = scale_candidates(xy, e["image_size"], pixel_size=ps, nm_per_px=e["nm_per_px"], unit=e["unit"])
            self.assertEqual([(c.unit, c.px_per_unit) for c in one.candidates], [(e["unit"], (true_k, true_k))])
            other = "mm" if e["unit"] == "um" else "um"
            odd = scale_candidates(xy, e["image_size"], nm_per_px=0.5, unit=other)
            self.assertEqual(len(odd.candidates), 1)
            self.assertIn("(", odd.candidates[0].words)
            self.assertEqual(len(scale_candidates(xy, e["image_size"], nm_per_px=0.25).candidates
                                 + scale_candidates(xy, e["image_size"], nm_per_px=0.25).dropped), 2)
        print("\n[W8 scales] " + "\n  ".join("%s: %s" % (n, w) for n, w in lines.items()))

    def test_one_pitch_margin_decides_the_square_care_area(self):
        """LOT05_W01's LE1000 site spans 224 px at 0.5 nm per pixel in a 224 px image: without the half pitch around
        its outer positions it would fit; the truth (whose extent is the wafer's larger one) drops it, and so does
        the margin."""
        e = self.p["csv"]["LOT05_W01"]
        xy = next(r[6] for r in _sites(self.root, self.p) if r[0] == "LOT05_W01" and r[2] == "LE1000")
        prop = scale_candidates(xy, e["image_size"])
        half = [c for c in prop.dropped if c.unit == "um" and c.nm_per_px[0] == 0.5][0]
        self.assertAlmostEqual(half.extent_px[0], 224.0, delta=0.5)
        self.assertIn("does not fit", half.why)


class _PlacedWorkspace(unittest.TestCase):
    """A workspace over the placed tree (read only), every csv summarised in name order (as qa's e2e test does)."""

    @classmethod
    def setUpClass(cls):
        cls.root, cls.p = _tree()
        cls.dir = tempfile.mkdtemp(prefix="semlab_placement_")
        cls.ws = Workspace(os.path.join(cls.dir, "ws"))
        cls.ws.scan_source(cls.ws.add_source(os.path.join(cls.root, "placed")))
        ds = cls.ws.sem_datasets()
        cls.ids = dict(zip(ds["name"], (int(x) for x in ds["id"])))
        for did in ds["id"]:
            cls.ws.summarise_sem(int(did))

    @classmethod
    def tearDownClass(cls):
        cls.ws.close()
        shutil.rmtree(cls.dir, ignore_errors=True)

    def folder(self, name):
        return os.path.join(self.root, *self.p["csv"][name]["image_folder"].split("/"))


class FolderGuessTest(_PlacedWorkspace):
    def test_folders_proposed_their_csv(self):
        """qa's defect of part A: images/LOT06/W01 and W02 were guessed LOT05's wafers (their wafer alone) while only
        LOT05's csv were summarised, and never guessed again. Now each folder has its own lot, wafer and csv."""
        f = self.ws.image_folders()
        got = {os.path.relpath(a, self.root).replace(os.sep, "/"): (lot, waf, n, s) for a, lot, waf, n, s in
               zip(f["folder"], f["LOTID"], f["WAFERID"], f["dataset_name"], f["dataset_source"])}
        want = {e["image_folder"]: (e["lot"], e["wafer"], name, "path") for name, e in self.p["csv"].items()}
        self.assertEqual(got, want)

    def test_a_wafer_only_guess_is_taken_back_when_ambiguous(self):
        """A folder that names a wafer only (scans/W01) is guessed while one lot has W01, and goes back to none when
        a second lot has W01 too; a folder set by hand is not touched."""
        d = tempfile.mkdtemp(prefix="semlab_placement_guess_")
        try:
            data = os.path.join(d, "data")
            for lot in ("LOT05", "LOT06"):
                os.makedirs(os.path.join(data, "csv"), exist_ok=True)
                shutil.copy(os.path.join(self.root, "placed", "csv", "%s_W01.csv" % lot),
                            os.path.join(data, "csv", "%s_W01.csv" % lot))
            scans = os.path.join(data, "scans", "W01")
            synth.tiny_tiff(os.path.join(scans, "Internal_Site_1_.tiff"))
            ws = Workspace(os.path.join(d, "ws"))
            ws.scan_source(ws.add_source(data))
            ids = dict(zip(ws.sem_datasets()["name"], (int(x) for x in ws.sem_datasets()["id"])))
            ws.summarise_sem(ids["LOT05_W01"])
            f = ws.image_folders().set_index("folder")
            self.assertEqual((f.loc[scans, "LOTID"], f.loc[scans, "WAFERID"], f.loc[scans, "dataset_source"]),
                             ("LOT05", "W01", "path"))
            ws.summarise_sem(ids["LOT06_W01"])
            f = ws.image_folders().set_index("folder")
            self.assertEqual((f.loc[scans, "WAFERID"], f.loc[scans, "wafer_source"], f.loc[scans, "dataset_id"]),
                             ("", "none", None))
            ws.set_folder_wafer(scans, "LOT06", "W01")
            ws.summarise_sem(ids["LOT05_W01"])
            f = ws.image_folders().set_index("folder")
            self.assertEqual((f.loc[scans, "LOTID"], f.loc[scans, "wafer_source"], f.loc[scans, "dataset_id"]),
                             ("LOT06", "user", ids["LOT06_W01"]))
            ws.close()
        finally:
            shutil.rmtree(d, ignore_errors=True)


class StoredPlacementTest(_PlacedWorkspace):
    def test_set_read_clear_and_place_every_site(self):
        """Per csv and care area the truth's placement stored, each shifted site's shift as its own offset: placed_site
        gives the truth's pixels within 0.01 px for every site, its rows the csv's (SRCROW)."""
        ws = self.ws
        worst, n = 0.0, 0
        for name, e in self.p["csv"].items():
            did = self.ids[name]
            for ca, ce in e["careareas"].items():
                got = ws.set_placement(did, ca, _truth_placement(ce))
                self.assertEqual((got.set_by, got.flip), ("user", ce["placement"]["flip"]))
                self.assertTrue(got.set_at)
                self.assertEqual(ws.placement(did, ca), got)
                for site in ce["sites"]:
                    if str(site) in e["site_shift_px"]:
                        ws.set_site_offset(did, site, e["site_shift_px"][str(site)], carearea=ca)
            for ca, ce in e["careareas"].items():
                for site in ce["sites"]:
                    kw = {"carearea": ca} if e["shape"] == "shared" else {}
                    got = ws.placed_site(did, site, **kw)
                    self.assertEqual(got.attrs["image_size"], tuple(e["image_size"]))
                    if ca == e["sites"][str(site)]["careareas"][0]:
                        self.assertEqual(got["SRCROW"].tolist(), [r[0] for r in e["sites"][str(site)]["positions_px"]])
                    d = np.abs(got[S.PLACED_COLUMNS].to_numpy() - _listed(e, ca, site)).max()
                    worst = max(worst, float(d))
                    n += len(got)
            if e["shape"] == "shared":
                with self.assertRaises(DataError):
                    ws.placed_site(did, e["careareas"]["LE500"]["sites"][0])
                with self.assertRaises(DataError):
                    ws.set_site_offset(did, e["careareas"]["LE500"]["sites"][0], (1, 1))
        print("\n[W8 placed_site] %d positions over 4 csv: worst |pixel - truth| %.5f px" % (n, worst))
        self.assertLessEqual(worst, PX_TOL)
        pl = ws.placements()
        self.assertEqual(len(pl), 8)
        self.assertEqual(int(pl["n_site_offsets"].sum()), sum(len(e["site_shift_px"]) for e in self.p["csv"].values()))
        did = self.ids["LOT06_W01"]
        self.assertEqual(ws.site_offsets(did, "LE500")["site"].tolist(), [3])
        self.assertTrue(ws.clear_site_offset(did, 3))
        self.assertFalse(ws.clear_site_offset(did, 3))
        self.assertTrue(ws.clear_placement(did, "LE1000"))
        self.assertIsNone(ws.placement(did, "LE1000"))
        self.assertEqual(len(ws.site_offsets(did, "LE1000")), 0)                # its sites' offsets went with it
        with self.assertRaises(WorkspaceError):
            ws.placed_site(did, 101)                                             # no placement stored
        with self.assertRaises(WorkspaceError):
            ws.set_site_offset(did, 101, (1, 2))
        with self.assertRaises(WorkspaceError):
            ws.set_placement(did, "LE700", _truth_placement(self.p["csv"]["LOT06_W01"]["careareas"]["LE500"]))
        with self.assertRaises(DataError):
            ws.set_placement(did, "LE500", Placement(0.0, 1.0))
        with self.assertRaises(DataError):
            ws.set_placement(did, "LE500", Placement(1.0, 1.0, flip="z"))
        with self.assertRaises(DataError):
            ws.placement(did)                                                    # two care areas: name one

    def test_proposals_through_the_workspace(self):
        """propose_scales reads the site's files in the csv's folders (the first stating a pixel size): FEI, ImageJ
        and Zeiss's odd sites give the true scale alone, the rest the truth's candidates; a typed size and a chosen
        unit give one. Nothing is stored."""
        ws = self.ws
        for name, e in self.p["csv"].items():
            for ca, ce in e["careareas"].items():
                for site in ce["sites"]:
                    kw = {"carearea": ca} if e["shape"] == "shared" else {}
                    prop = ws.propose_scales(self.ids[name], site, **kw)
                    tag = [f["tag"] for f in self.p["files"] if f["csv"] == name and f["SITE"] == site][0]
                    want = {(e["unit"], e["nm_per_px"])} if tag else _truth_kept(e)
                    self.assertEqual(_kept(prop), want, (name, ca, site))
                    self.assertEqual(prop.image_size, tuple(e["image_size"]))
                    one = ws.propose_scales(self.ids[name], site, nm_per_px=1.0, unit="um", **kw)
                    self.assertEqual(len(one.candidates), 1)
        self.assertEqual(len(ws.placements()), 0)


class SumExternalTest(_PlacedWorkspace):
    def _topo(self, name, site):
        out = []
        for ch in TOPO:
            f = [x for x in self.p["files"] if x["csv"] == name and x["SITE"] == site and x["channel"] == ch][0]
            with Image.open(os.path.join(self.root, *f["path"].split("/"))) as img:
                out.append(np.asarray(img).astype(np.float64))
        return out

    def test_mean_of_the_four_pixel_for_pixel(self):
        ws = self.ws
        n, t0 = 0, time.perf_counter()
        for name, e in self.p["csv"].items():
            did = self.ids[name]
            self.assertEqual(ws.image_channels(dataset_id=did), ["internal"] + list(TOPO) + [SUM_EXTERNAL])
            for site in sorted(int(s) for s in e["sites"]):
                arr = ws.read_channel(site, SUM_EXTERNAL, dataset_id=did)
                self.assertEqual(arr.dtype, np.float32)
                want = sum(self._topo(name, site)) / 4.0
                np.testing.assert_array_equal(arr.astype(np.float64), want, err_msg="%s %d" % (name, site))
                n += 1
        first = time.perf_counter() - t0
        self.assertEqual(ws.image_channels(), ["internal"] + list(TOPO) + [SUM_EXTERNAL])
        did = self.ids["LOT05_W01"]                                       # 16-bit: quarters above 255 kept
        arr = ws.read_channel(2, SUM_EXTERNAL, dataset_id=did)
        self.assertGreater(float(arr.max()), 255.0)
        self.assertTrue(np.any(arr != np.round(arr)))
        ch = ws.site_channels(2, dataset_id=did).set_index("channel")
        self.assertEqual(list(ch.index), ["internal"] + list(TOPO) + [SUM_EXTERNAL])
        self.assertEqual((bool(ch.loc[SUM_EXTERNAL, "available"]), bool(ch.loc[SUM_EXTERNAL, "cached"]),
                          os.path.basename(ch.loc[SUM_EXTERNAL, "path"])), (True, True, "SumEx_Site_2.tiff"))   # W11
        t0 = time.perf_counter()
        again = ws.build_sum_external(dataset_id=did)
        warm = time.perf_counter() - t0
        self.assertEqual((again["computed"], again["cached"], again["lacking"]), (0, 8, {}))
        cache = os.path.join(ws.cache_dir, S.DERIVED_FOLDER)
        self.assertEqual([f for f in os.listdir(cache) if f.endswith(".npy")], [])          # W11: one file a site, the tiff
        tiffs = [f for _r, _d, fs in os.walk(cache) for f in fs if f.startswith("SumEx_Site_")]
        self.assertEqual(len(tiffs), n)
        self.assertEqual([f for f in os.listdir(cache) if f.endswith(".tmp")], [])
        # a file channel is read by the same call
        internal = ws.read_channel(1, "Internal", dataset_id=did, crop_bottom=6)
        self.assertEqual(internal.shape, (218, 224))
        self.assertEqual(ws.read_channel(1, SUM_EXTERNAL, dataset_id=did, crop_bottom=6).shape, (218, 224))
        print("\n[W8 sumExternal] %d sites: first reads (mean taken, written) %.3f s, warm build of 8 sites %.3f s"
              % (n, first, warm))

    def test_a_site_lacking_a_topography_says_which(self):
        """A copy of one folder with topo3 of site 2 removed: no sumExternal for it, the note names topo3; a changed
        file gives a new mean (its size and mtime are in the key)."""
        d = tempfile.mkdtemp(prefix="semlab_placement_sum_")
        try:
            src = self.folder("LOT05_W02")
            folder = os.path.join(d, "imgs")
            shutil.copytree(src, folder)
            os.remove(os.path.join(folder, "Topography3_Site_2.tiff"))
            ws = Workspace(os.path.join(d, "ws"))
            ws.scan_source(ws.add_source(folder))
            ch = ws.site_channels(2, folder=folder).set_index("channel")
            self.assertEqual((bool(ch.loc[SUM_EXTERNAL, "available"]), ch.loc[SUM_EXTERNAL, "missing"]),
                             (False, ["topo3"]))
            self.assertIn("topo3", ch.loc[SUM_EXTERNAL, "note"])
            with self.assertRaises(DataError) as err:
                ws.read_channel(2, SUM_EXTERNAL, folder=folder)
            self.assertIn("lacks topo3", str(err.exception))
            got = ws.build_sum_external(folder=folder)
            self.assertEqual((got["computed"], sorted(got["lacking"])), (7, [2]))
            self.assertEqual(ws.image_channels(folder=folder)[-1], SUM_EXTERNAL)    # other sites have the four
            # a file written again: another key, another mean
            before = ws.read_channel(1, SUM_EXTERNAL, folder=folder)
            p = os.path.join(folder, "Topography1_Site_1.tiff")
            with Image.open(p) as img:
                a = np.asarray(img).copy()
            del img             # Pillow maps an uncompressed tiff: the map lives with the image object (Windows)
            time.sleep(0.02)
            Image.fromarray(np.clip(a.astype(np.int32) + 40, 0, 255).astype(np.uint8)).save(p, format="TIFF")
            after = ws.read_channel(1, SUM_EXTERNAL, folder=folder)
            self.assertAlmostEqual(float((after - before).mean()), 10.0, delta=0.5)
            ws.close()
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_mixed_bit_depths_are_refused(self):
        d = tempfile.mkdtemp(prefix="semlab_placement_mix_")
        try:
            a = os.path.join(d, "a.tiff")
            b = os.path.join(d, "b.tiff")
            Image.fromarray(np.zeros((4, 5), dtype=np.uint8)).save(a)
            Image.fromarray(np.zeros((4, 5), dtype=np.uint16)).save(b)
            with self.assertRaises(DataError):
                mean_of_images([a, b])
        finally:
            shutil.rmtree(d, ignore_errors=True)


class OldWorkspaceTest(unittest.TestCase):
    def test_schema_9_opens(self):
        d = tempfile.mkdtemp(prefix="semlab_placement_old_")
        try:
            root = os.path.join(d, "ws")
            Workspace(root).close()
            con = sqlite3.connect(os.path.join(root, "semlab.sqlite"))
            con.execute("DROP TABLE placement")
            con.execute("DROP TABLE placement_site")
            con.execute("UPDATE meta SET value = '9' WHERE key = 'schema_version'")
            con.commit()
            con.close()
            ws = Workspace(root)
            self.assertEqual(ws._one("SELECT value FROM meta WHERE key = 'schema_version'")[0], S.SCHEMA_VERSION)
            self.assertEqual(S.SCHEMA_VERSION, "17")    # 13: D-50 part C; 12: D-51's placement proof; 11: D-53's refined points
            self.assertEqual(len(ws.placements()), 0)
            ws.close()
        finally:
            shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
