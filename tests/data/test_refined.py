"""W8-data-refined-store (decision D-53, inbox E-473): the refined points of a csv's positions kept in the workspace
per csv, care area and channel (`Workspace.set_refined`, `refined_points`, `refined_site`, `refined_sets`,
`clear_refined`), stale when the placement, a site's own offset or its image files change, read as the csv-like
features IMG_DX / IMG_DY (csv units, missing as -999 reads) on the group of their positions, and beside the placed
pixels (`placed_site(refined=...)`).

Fixture: qa's `placed_approx` preset (tools.synth through `synth.fixture_tree`, truth key `placed_approx`): three csv
of two care areas (LE500 sites 1..3, LE1000 sites 101..103), images whose structures sit at the truth's
`positions_px`, the csv's own positions off by a seeded error (`csv_px`). A refine result is made from the truth in
builder-ml's shape (`semlab.ml.refine.RefineResult`; semlab.data does not import semlab.ml): the refined pixel the
true centre, the move from the csv's position in pixels and in csv units (the placement's matrix), the wiped
structure not found. The timing reads qa's `real` preset (sample sem csv of 600 + 61 positions a site)."""
import os
import shutil
import sqlite3
import tempfile
import time
import types
import unittest

import numpy as np
import pandas as pd

from semlab.data import (IMG_DX, IMG_DY, MOVE_FEATURES, DataError, Placement, Workspace, WorkspaceError,
                         location_groups, refine_request, sniff_csv)
from semlab.data import store as S
from semlab.data.features import group_key
from tests._timing import check_budget, quiet_baseline
from tests.data import synth

load_tests = synth.prefetching("placed_approx", "real")       # the trees below are written by child processes at once

CSV = "LOT07_W01"
CHANNEL = "topo1"


def _tree():
    root, truth = synth.fixture_tree("placed_approx")
    return root, truth["placed_approx"]


def _placement(ce) -> Placement:
    p = ce["placement"]
    return Placement(p["px_per_unit"], p["px_per_unit"], p["turn_deg"], p["flip"], p["offset_px"][0],
                     p["offset_px"][1])


def _site_result(e, ca, site, seed):
    """One site of a refine result made from the truth, in builder-ml's RefinedSite names (plain arrays)."""
    s = e["sites"][str(site)]
    pos = np.array(s["positions_px"], dtype=float)
    csv = np.array(s["csv_px"], dtype=float)
    keys = pos[:, 0].astype(np.int64)
    assert np.array_equal(keys, csv[:, 0].astype(np.int64))
    rng = np.random.RandomState(seed)
    refined = pos[:, 1:].copy()
    found = ~np.isin(keys, [w["srcrow"] for w in e["wiped"] if w["carearea"] == ca and w["site"] == site])
    refined[~found] = csv[~found, 1:]                # kept at level 2 where not found (here: the csv's own)
    move = refined - csv[:, 1:]
    m = np.array(e["careareas"][ca]["placement"]["matrix"], dtype=float)
    units = move @ np.linalg.inv(m).T
    match = rng.uniform(0.62, 0.99, len(keys))
    match[~found] = rng.uniform(0.1, 0.5, int((~found).sum()))
    move[0, 0] = -0.0 if move[0, 0] == 0 else move[0, 0]
    match[-1] = np.nan                               # a position without a level-2 point reads NaN there
    return {"site": int(site), "keys": keys, "refined_px": refined, "move_px": move, "move_units": units,
            "match": match, "found": found}


def _result(e, ca, sites, channel=CHANNEL, seed=7, best=(11.5, 12.0)):
    return {"channel": channel, "best_point": best, "summary": "%d sites" % len(sites), "rounds": 2,
            "settle_px": [0.41, 0.06], "origin": (12.0, 12.0), "centre": (11.5, 12.0), "n_used": 120,
            "sites": [_site_result(e, ca, s, seed + i) for i, s in enumerate(sites)]}


def _as_object(res):
    """The same result as builder-ml's RefineResult reads (attributes, a `mean` with the channel and best point)."""
    sites = [types.SimpleNamespace(**s) for s in res["sites"]]
    mean = types.SimpleNamespace(channel=res["channel"], best_point=res["best_point"], origin=res["origin"],
                                 centre=res["centre"], n_used=res["n_used"])
    return types.SimpleNamespace(sites=sites, mean=mean, rounds=res["rounds"], settle_px=res["settle_px"],
                                 summary=res["summary"], words=[])


def _bits(a):
    return np.ascontiguousarray(a, dtype=np.float64).view(np.uint64)


def _accept(ws, did, ca, sites, channel="internal", check="GLR_FSW_L0", **kw):
    """D-51: a placement score accepted by the user (its numbers made up: what is kept is tested in test_proof), so
    IMG_DX / IMG_DY are taken from the care area's refined points."""
    score = {"check": check, "channel": channel, "r": 0.81, "chance": 0.25, "n": 90 * len(sites), "roi_half_px": 3,
             "norm": "site", "sites": list(sites)}
    return ws.set_placement_proof(did, ca, score, **kw)


class _Approx(unittest.TestCase):
    """A workspace over the placed_approx tree (read only), every csv summarised, the truth's placement of CSV
    stored with its sites' shifts as their own offsets."""

    @classmethod
    def setUpClass(cls):
        cls.root, cls.p = _tree()
        cls.e = cls.p["csv"][CSV]
        cls.dir = tempfile.mkdtemp(prefix="semlab_refined_")
        cls.ws = Workspace(os.path.join(cls.dir, "ws"))
        cls.ws.scan_source(cls.ws.add_source(os.path.join(cls.root, "placed_approx")))
        ds = cls.ws.sem_datasets()
        cls.ids = dict(zip(ds["name"], (int(x) for x in ds["id"])))
        for did in ds["id"]:
            cls.ws.summarise_sem(int(did))
        cls.did = cls.ids[CSV]
        for ca, ce in cls.e["careareas"].items():
            cls.ws.set_placement(cls.did, ca, _placement(ce))
            for site in ce["sites"]:
                if str(site) in cls.e["site_shift_px"]:
                    cls.ws.set_site_offset(cls.did, site, cls.e["site_shift_px"][str(site)], carearea=ca)

    @classmethod
    def tearDownClass(cls):
        cls.ws.close()
        shutil.rmtree(cls.dir, ignore_errors=True)

    def setUp(self):
        for ca in self.e["careareas"]:
            self.ws.clear_refined(self.did, ca)
            self.ws.clear_placement_proof(self.did, ca)
            self.ws.set_placement(self.did, ca, _placement(self.e["careareas"][ca]))


class FixtureTest(_Approx):
    def test_fixture_kinds_and_shape(self):
        """R-21/R-68: every csv of the tree is a SEM csv; LOT07_W01's sites hold one grid group per care area, the
        truth's positions (96 at LE500 site 1) and one wiped structure (LE500 site 2)."""
        for name, e in self.p["csv"].items():
            self.assertEqual(sniff_csv(os.path.join(self.root, *e["path"].split("/"))).kind, "sem_csv", name)
        pos = self.ws.site_positions(self.did, 1, carearea="LE500")
        self.assertEqual(len(pos), len(self.e["sites"]["1"]["positions_px"]))
        self.assertEqual(len(pos.attrs["groups"]), 1)
        self.assertEqual(pos.attrs["groups"][0][2], "grid")
        self.assertEqual([(w["carearea"], w["site"]) for w in self.e["wiped"]], [("LE500", 2)])


class StoreReadTest(_Approx):
    def test_stored_and_read_back_to_the_last_bit(self):
        """A refine result of one csv and care area stored and read back equal: keys, every float bit for bit (NaN
        and -0.0 included), found, the channel, the best point and the result's words; aligned with site_positions."""
        res = _result(self.e, "LE500", [1, 2, 3])
        got = self.ws.set_refined(self.did, "LE500", res, made_by="test 1")
        self.assertEqual((got.channel, got.best_point, got.made_by, got.stale), (CHANNEL, (11.5, 12.0), "test 1", ""))
        self.assertTrue(got.used)
        self.assertEqual(got.info["rounds"], 2)
        self.assertEqual(got.info["settle_px"], [0.41, 0.06])
        self.assertEqual(got.placement.offset_x, _placement(self.e["careareas"]["LE500"]).offset_x)
        self.assertEqual(got.site_offsets[2], tuple(float(v) for v in self.e["site_shift_px"]["2"]))
        back = self.ws.refined_points(self.did, "LE500", channel=CHANNEL, align=False)
        self.assertEqual(sorted(back.sites), [1, 2, 3])
        n = 0
        for s in res["sites"]:
            r = back.sites[s["site"]]
            self.assertTrue(np.array_equal(r.srcrow, s["keys"]))
            for k in ("refined_px", "move_px", "move_units", "match"):
                self.assertTrue(np.array_equal(_bits(getattr(r, k)), _bits(s[k])), (s["site"], k))
            self.assertTrue(np.array_equal(r.found, s["found"]))
            self.assertEqual(r.stale, "")
            n += len(r.srcrow)
        self.assertTrue(np.isnan(back.sites[1].match[-1]))
        self.assertEqual(int(back.sites[2].found.sum()), len(back.sites[2].found) - 1)      # the wiped structure
        # aligned with site_positions (the default read)
        al = self.ws.refined_points(self.did, "LE500")
        for s in (1, 2, 3):
            pos = self.ws.site_positions(self.did, s, carearea="LE500")
            r = al.sites[s]
            self.assertTrue(np.array_equal(r.srcrow, pos["SRCROW"].to_numpy()))
            self.assertTrue(r.stored.all())
            k = {int(x): i for i, x in enumerate(res["sites"][s - 1]["keys"])}
            idx = np.array([k[int(x)] for x in r.srcrow])
            self.assertTrue(np.array_equal(_bits(r.move_units), _bits(res["sites"][s - 1]["move_units"][idx])))
        one = self.ws.refined_site(self.did, 2)
        self.assertEqual(list(one.columns), ["SRCROW", "refined_x", "refined_y", "dx_px", "dy_px", "dx_units",
                                             "dy_units", "match", "found", "stored"])
        self.assertEqual(one.attrs["stale"], "")
        self.assertFalse(bool(one.loc[one["SRCROW"] == 192, "found"].iloc[0]))
        print("\n[W8 refined] %d positions of 3 sites stored and read back bit for bit" % n)

    def test_the_result_object_reads_as_the_mapping(self):
        """builder-ml's RefineResult (attributes; the channel and best point on its `mean`) is read as the mapping."""
        res = _result(self.e, "LE500", [1, 2])
        a = refine_request(res)
        b = refine_request(_as_object(res))
        self.assertEqual((a.channel, a.best_point, a.info), (b.channel, b.best_point, b.info))
        for x, y in zip(a.sites, b.sites):
            self.assertTrue(np.array_equal(_bits(x.move_units), _bits(y.move_units)))
        got = self.ws.set_refined(self.did, "LE500", _as_object(res))
        self.assertEqual(got.channel, CHANNEL)

    def test_bad_requests_are_refused(self):
        res = _result(self.e, "LE500", [1])
        bad = dict(res, sites=[dict(res["sites"][0], keys=None)])
        with self.assertRaises(DataError):
            self.ws.set_refined(self.did, "LE500", bad)
        other = dict(res, sites=[dict(res["sites"][0], keys=res["sites"][0]["keys"] + 100000)])
        with self.assertRaises(DataError):
            self.ws.set_refined(self.did, "LE500", other)                  # not rows of the site
        with self.assertRaises(DataError):
            self.ws.set_refined(self.did, "LE1000", res)                   # site 1 is LE500's
        with self.assertRaises(DataError):
            self.ws.set_refined(self.did, "LE500", dict(res, channel="", best_point=(1, 2)), channel="")
        self.ws.clear_placement(self.did, "LE500")
        try:
            with self.assertRaises(WorkspaceError):
                self.ws.set_refined(self.did, "LE500", res)                # no placement to stand on
        finally:
            ce = self.e["careareas"]["LE500"]
            self.ws.set_placement(self.did, "LE500", _placement(ce))
            for site in ce["sites"]:
                if str(site) in self.e["site_shift_px"]:
                    self.ws.set_site_offset(self.did, site, self.e["site_shift_px"][str(site)], carearea="LE500")
        self.assertEqual(len(self.ws.refined_sets(self.did)), 0)

    def test_another_carearea_and_channel_do_not_touch_it(self):
        """A second care area and a second channel of the same csv are kept apart: the first set's arrays, digest
        and time stay; clearing them leaves it."""
        self.ws.set_refined(self.did, "LE500", _result(self.e, "LE500", [1, 2, 3]))
        first = self.ws.refined_points(self.did, "LE500", channel=CHANNEL, align=False)
        self.ws.set_refined(self.did, "LE1000", _result(self.e, "LE1000", [101, 102, 103], seed=11))
        time.sleep(1.05)                                        # set_at has whole seconds: the later one is used
        self.ws.set_refined(self.did, "LE500", _as_object(_result(self.e, "LE500", [1, 3], channel="topo2", seed=3,
                                                                  best=(10.0, 13.0))))
        sets = self.ws.refined_sets(self.did)
        self.assertEqual(sorted(zip(sets["carearea"], sets["channel"])),
                         [("LE1000", CHANNEL), ("LE500", CHANNEL), ("LE500", "topo2")])
        self.assertEqual(sorted(zip(sets["carearea"], sets["channel"], sets["used"])),
                         [("LE1000", CHANNEL, True), ("LE500", CHANNEL, False), ("LE500", "topo2", True)])
        again = self.ws.refined_points(self.did, "LE500", channel=CHANNEL, align=False)
        self.assertEqual((again.digest, again.set_at, again.best_point), (first.digest, first.set_at, first.best_point))
        for s in first.sites:
            for k in ("refined_px", "move_px", "move_units", "match"):
                self.assertTrue(np.array_equal(_bits(getattr(first.sites[s], k)), _bits(getattr(again.sites[s], k))))
        self.assertEqual(self.ws.refined_points(self.did, "LE500").channel, "topo2")       # the used one
        self.assertEqual(self.ws.clear_refined(self.did, "LE1000"), 1)
        self.assertEqual(self.ws.clear_refined(self.did, "LE500", channel="topo2"), 1)
        last = self.ws.refined_points(self.did, "LE500")
        self.assertEqual((last.channel, last.digest, last.used), (CHANNEL, first.digest, True))


class StaleTest(_Approx):
    def test_a_changed_placement_or_site_offset_is_stale(self):
        """set_placement with another offset makes the set stale (said, IMG_DX not read, no refined pixel beside the
        placed ones); the same placement again makes it good; a site's own offset changed makes that site stale."""
        ws, did = self.ws, self.did
        ws.set_refined(did, "LE500", _result(self.e, "LE500", [1, 2, 3]))
        _accept(ws, did, "LE500", [1, 2, 3])
        ce = self.e["careareas"]["LE500"]
        moved = _placement(ce)
        moved = Placement(moved.scale_x, moved.scale_y, moved.rotation, moved.flip, moved.offset_x + 1.0,
                          moved.offset_y)
        ws.set_placement(did, "LE500", moved)
        rp = ws.refined_points(did, "LE500")
        self.assertIn("placement of care area LE500 changed", rp.stale)
        self.assertEqual(sorted(rp.stale_sites()), [1, 2, 3])
        sets = ws.refined_sets(did)
        self.assertEqual((bool(sets["used"].iloc[0]), int(sets["n_stale_sites"].iloc[0])), (False, 3))
        t = ws.load_sem(did)
        self.assertNotIn(IMG_DX, t.features)
        self.assertTrue(any("stale" in w for w in t.warnings))
        pl = ws.placed_site(did, 1, carearea="LE500", refined=True)
        self.assertTrue(np.isnan(pl["refined_x"]).all())
        self.assertIn("changed", pl.attrs["refined"]["stale"])
        ws.set_placement(did, "LE500", _placement(ce))                     # the placement it stood on, again
        self.assertEqual(ws.refined_points(did, "LE500").stale, "")
        self.assertIn(IMG_DX, ws.load_sem(did).features)
        ws.set_site_offset(did, 1, (2.0, -1.0), carearea="LE500")
        self.assertNotIn(IMG_DX, ws.load_sem(did).features)                # D-51: the proof stood on the offsets
        _accept(ws, did, "LE500", [1, 2, 3])                               # scored again
        rp = ws.refined_points(did, "LE500")
        self.assertEqual((rp.stale, sorted(rp.stale_sites())), ("", [1]))
        self.assertIn("site 1's own offset changed", rp.sites[1].stale)
        t = ws.load_sem(did)
        rows1 = set(rp.sites[1].srcrow.tolist())
        on1 = t.df["SRCROW"].isin(rows1).to_numpy()
        self.assertTrue(np.isnan(t.df.loc[on1, IMG_DX]).all())
        self.assertTrue(np.isfinite(t.df.loc[t.df["SRCROW"].isin(rp.sites[2].srcrow.tolist()), IMG_DX]).any())
        ws.clear_site_offset(did, 1, carearea="LE500")
        self.assertEqual(ws.refined_points(did, "LE500").stale_sites(), {})
        ws.clear_placement(did, "LE500")
        try:
            self.assertIn("cleared", ws.refined_points(did, "LE500").stale)
        finally:
            ws.set_placement(did, "LE500", _placement(ce))
            for site in ce["sites"]:
                if str(site) in self.e["site_shift_px"]:
                    ws.set_site_offset(did, site, self.e["site_shift_px"][str(site)], carearea="LE500")

    def test_a_touched_image_file_is_stale(self):
        """A site whose image file of the channel was written after the points were found is stale (its rows' moves
        not read), the other sites not; sumExternal stands on its four Topography files. A tree of its own: the
        shared one is read only."""
        d = tempfile.mkdtemp(prefix="semlab_refined_touch_")
        try:
            data = os.path.join(d, "data")
            os.makedirs(os.path.join(data, "csv"))
            shutil.copy(os.path.join(self.root, *self.e["path"].split("/")), os.path.join(data, "csv"))
            shutil.copytree(os.path.join(self.root, *self.e["image_folder"].split("/")),
                            os.path.join(data, "images", "LOT07", "W01"))
            ws = Workspace(os.path.join(d, "ws"))
            ws.scan_source(ws.add_source(data))
            did = int(ws.sem_datasets()["id"].iloc[0])
            ws.summarise_sem(did)
            ce = self.e["careareas"]["LE500"]
            ws.set_placement(did, "LE500", _placement(ce))
            ws.set_site_offset(did, 2, self.e["site_shift_px"]["2"], carearea="LE500")
            ws.set_refined(did, "LE500", _result(self.e, "LE500", [1, 2, 3]))
            ws.set_refined(did, "LE500", _result(self.e, "LE500", [1, 2, 3], channel="sumExternal"))
            _accept(ws, did, "LE500", [1, 2, 3])                     # scored on internal: untouched below
            self.assertEqual(ws.refined_points(did, "LE500", channel=CHANNEL).stale_sites(), {})
            files = ws._site_files(1, dataset_id=did)
            topo1 = str(files.loc[files["channel"] == "topo1", "path"].iloc[0])
            topo3 = str(files.loc[files["channel"] == "topo3", "path"].iloc[0])
            st = os.stat(topo1)
            os.utime(topo1, ns=(st.st_atime_ns, st.st_mtime_ns + 2 * 10 ** 9))
            rp = ws.refined_points(did, "LE500", channel=CHANNEL)
            self.assertEqual(sorted(rp.stale_sites()), [1])
            self.assertIn(os.path.basename(topo1), rp.sites[1].stale)
            self.assertEqual(sorted(ws.refined_points(did, "LE500", channel="sumExternal").stale_sites()), [1])
            st = os.stat(topo3)
            os.utime(topo3, ns=(st.st_atime_ns, st.st_mtime_ns + 2 * 10 ** 9))
            self.assertEqual(sorted(ws.refined_points(did, "LE500", channel=CHANNEL).stale_sites()), [1])
            self.assertIn(os.path.basename(topo3),
                          ws.refined_points(did, "LE500", channel="sumExternal").sites[1].stale)
            used = ws.refined_points(did, "LE500")
            t = ws.load_sem(did)
            on1 = t.df["SRCROW"].isin(used.sites[1].srcrow.tolist()).to_numpy()
            on2 = t.df["SRCROW"].isin(used.sites[2].srcrow[used.sites[2].found].tolist()).to_numpy()
            self.assertTrue(np.isnan(t.df.loc[on1, IMG_DX]).all())
            self.assertTrue(np.isfinite(t.df.loc[on2, IMG_DX]).all())
            ws.close()
        finally:
            shutil.rmtree(d, ignore_errors=True)


class FeaturesTest(_Approx):
    def test_moves_are_features_at_their_rows_and_missing_elsewhere(self):
        """IMG_DX / IMG_DY read as features: the stored moves (csv units, found positions) at their rows, missing
        (-999's reading) at every other row; the csv's own columns unchanged; on the group of their positions with
        its key unchanged; offered in LE500 only (the care-area rule); in the facts and a few-dies load."""
        ws, did = self.ws, self.did
        before = ws.load_sem(did)
        b500 = ws.load_sem_dataset(did, features="union", carearea="LE500")
        f500 = ws.collection_facts(ws.one_csv_collection(did), carearea="LE500")
        res = _result(self.e, "LE500", [1, 2])                             # site 3 not refined
        ws.set_refined(did, "LE500", res)
        _accept(ws, did, "LE500", [1, 2, 3])
        t = ws.load_sem(did)
        self.assertEqual(t.features, list(before.features) + [IMG_DX, IMG_DY])
        pd.testing.assert_frame_equal(t.df[list(before.df.columns)], before.df)
        want_dx = np.full(len(t.df), np.nan)
        want_dy = np.full(len(t.df), np.nan)
        rows = {int(x): i for i, x in enumerate(t.df["SRCROW"])}
        n_found = 0
        for s in res["sites"]:
            for k, f, mv in zip(s["keys"], s["found"], s["move_units"]):
                if f:
                    want_dx[rows[int(k)]], want_dy[rows[int(k)]] = mv
                    n_found += 1
        self.assertTrue(np.array_equal(_bits(t.df[IMG_DX].to_numpy()), _bits(want_dx)))
        self.assertTrue(np.array_equal(_bits(t.df[IMG_DY].to_numpy()), _bits(want_dy)))
        self.assertEqual(int(np.isfinite(t.df[IMG_DX]).sum()), n_found)
        self.assertTrue(np.isnan(t.df.loc[t.df["SRCROW"] == 192, IMG_DX]).all())          # the wiped structure
        self.assertTrue(np.isnan(t.df.loc[t.df["CAREAREA"] == "LE1000", IMG_DX]).all())
        # the Features / Model tabs' read: one csv in a care area
        a500 = ws.load_sem_dataset(did, features="union", carearea="LE500")
        self.assertEqual(a500.features, list(b500.features) + [IMG_DX, IMG_DY])
        ga, gb = location_groups(a500.df, a500.features), location_groups(b500.df, b500.features)
        self.assertEqual([g.key for g in ga], [g.key for g in gb])
        host = next(g for g in ga if IMG_DX in g.features)
        self.assertEqual(host.features, next(g.features for g in gb if g.key == host.key) + [IMG_DX, IMG_DY])
        self.assertEqual(host.n_rows, next(g.n_rows for g in gb if g.key == host.key))
        self.assertEqual(host.key, group_key([f for f in host.features if f not in MOVE_FEATURES]))
        a1000 = ws.load_sem_dataset(did, features="union", carearea="LE1000")
        self.assertNotIn(IMG_DX, a1000.features)
        # the Alignment tab's read: the facts, and a few dies (the site 3 die has no move: the guard holds)
        f2 = ws.collection_facts(ws.one_csv_collection(did), carearea="LE500")
        self.assertEqual([g.key for g in f2.groups], [g.key for g in f500.groups])
        self.assertEqual(next(g for g in f2.groups if IMG_DX in g.features).key, host.key)
        self.assertEqual(f2.group_grid(host.key).n_rows, f500.group_grid(host.key).n_rows)
        for site in (1, 3):
            die = tuple(self.e["sites"][str(site)]["die"])
            dies = pd.DataFrame({"LOTID": ["LOT07"], "WAFERID": ["W01"], "XINDEX": [die[0]], "YINDEX": [die[1]]})
            few = ws.load_sem_dataset(did, features="union", carearea="LE500", dies=dies)
            self.assertIn(IMG_DX, few.features)
            self.assertFalse([w for w in few.warnings if "every row is read" in w], few.warnings)
        # site_positions offers them as features
        pos = ws.site_positions(did, 1, carearea="LE500", features=[IMG_DX, IMG_DY])
        self.assertEqual(int(np.isfinite(pos[IMG_DX]).sum()), int(res["sites"][0]["found"].sum()))
        print("\n[W8 refined] IMG_DX / IMG_DY: %d values at the found positions, missing at %d other rows; group %s "
              "kept its key" % (n_found, len(t.df) - n_found, host.key))

    def test_a_csv_without_refined_points_is_unchanged(self):
        """Another csv's table, key, groups and facts are those it had before CSV's points were stored."""
        ws = self.ws
        other = self.ids["LOT07_W02"]
        key0 = ws._sem_cache_key(other)[3]
        t0 = ws.load_sem(other)
        d0 = ws.load_sem_dataset(other, features="union", carearea="LE500")
        ws.set_refined(self.did, "LE500", _result(self.e, "LE500", [1, 2, 3]))
        self.assertEqual(ws._sem_cache_key(other)[3], key0)
        t1 = ws.load_sem(other)
        self.assertEqual(t1.features, t0.features)
        pd.testing.assert_frame_equal(t1.df, t0.df)
        d1 = ws.load_sem_dataset(other, features="union", carearea="LE500")
        pd.testing.assert_frame_equal(d1.df, d0.df)
        self.assertEqual((d1.features, d1.warnings), (d0.features, d0.warnings))
        self.assertNotEqual(ws._sem_cache_key(self.did)[3].split(".img")[0], ws._sem_cache_key(self.did)[3])
        ws.clear_refined(self.did, "LE500")
        self.assertNotIn(".img", ws._sem_cache_key(self.did)[3])          # cleared: the csv's own key again

    def test_refined_pixels_beside_the_placed_ones(self):
        ws, did = self.ws, self.did
        none = ws.placed_site(did, 1, carearea="LE500", refined=True)
        self.assertIsNone(none.attrs["refined"])
        self.assertTrue(np.isnan(none["refined_x"]).all())
        res = _result(self.e, "LE500", [1, 2, 3])
        ws.set_refined(did, "LE500", res)
        pl = ws.placed_site(did, 2, carearea="LE500", refined=True)
        self.assertEqual(pl.attrs["refined"]["stale"], "")
        s = res["sites"][1]
        k = {int(x): i for i, x in enumerate(s["keys"])}
        idx = np.array([k[int(x)] for x in pl["SRCROW"]])
        self.assertTrue(np.array_equal(_bits(pl["refined_x"].to_numpy()), _bits(s["refined_px"][idx, 0])))
        self.assertTrue(np.array_equal(pl["refined_found"].to_numpy(), s["found"][idx]))
        self.assertTrue(np.isfinite(pl[S.PLACED_COLUMNS].to_numpy()).all())          # the placed ones stay
        self.assertEqual(list(ws.placed_site(did, 2, carearea="LE500").columns)[-2:], S.PLACED_COLUMNS)


class RiderGroupsTest(unittest.TestCase):
    """features: IMG_DX / IMG_DY ride on the group whose rows hold theirs (keys, rows, names, notes unchanged), and are
    a group of their own when no group holds their rows (one csv and a collection of two)."""

    def test_riders_join_the_group_of_their_rows(self):
        sem, _tem = synth.make_data(wafers=(("LOT01", "W01"), ("LOT01", "W02")))
        df = synth.as_loaded(sem)
        base = location_groups(df, synth.FEATURES)
        a = next(g for g in base if g.features[0] in synth.A_FEATURES)
        on_a = df[synth.A_FEATURES].notna().any(axis=1).to_numpy()
        rng = np.random.RandomState(5)
        part = on_a & (rng.uniform(0, 1, len(df)) < 0.3)                # some positions of group A refined
        for v in MOVE_FEATURES:
            df[v] = np.where(part, rng.normal(0, 0.01, len(df)), np.nan)
        got = location_groups(df, synth.FEATURES + list(MOVE_FEATURES))
        self.assertEqual([(g.key, g.name, g.n_rows, g.layout, g.notes) for g in got],
                         [(g.key, g.name, g.n_rows, g.layout, g.notes) for g in base])
        self.assertEqual(next(g for g in got if g.key == a.key).features, a.features + list(MOVE_FEATURES))
        # a collection of two members, one without the moves
        two = df.assign(SOURCEID=np.where(df["WAFERID"] == "W01", 1, 2), SOURCE="x")
        two.loc[two["SOURCEID"] == 2, list(MOVE_FEATURES)] = np.nan
        got2 = location_groups(two, synth.FEATURES + list(MOVE_FEATURES))
        self.assertEqual([g.key for g in got2], [g.key for g in base])
        self.assertIn(IMG_DX, next(g for g in got2 if g.key == a.key).features)
        # rows of two groups: no group holds them, the moves are a group of their own (no other group changes)
        on_b = df[synth.B_FEATURES].notna().any(axis=1).to_numpy()
        for v in MOVE_FEATURES:
            df[v] = np.where(part | on_b, 0.001, np.nan)
        got3 = location_groups(df, synth.FEATURES + list(MOVE_FEATURES))
        own = [g for g in got3 if g.features == list(MOVE_FEATURES)]
        self.assertEqual(len(own), 1)
        self.assertEqual(own[0].key, group_key(list(MOVE_FEATURES)))
        self.assertEqual([(g.key, g.features, g.n_rows) for g in got3 if g is not own[0]],
                         [(g.key, g.features, g.n_rows) for g in base])


class OldWorkspaceTest(unittest.TestCase):
    def test_schema_10_opens(self):
        d = tempfile.mkdtemp(prefix="semlab_refined_old_")
        try:
            root = os.path.join(d, "ws")
            Workspace(root).close()
            con = sqlite3.connect(os.path.join(root, "semlab.sqlite"))
            con.execute("DROP TABLE refine_site")
            con.execute("DROP TABLE refine_set")
            con.execute("UPDATE meta SET value = '10' WHERE key = 'schema_version'")
            con.commit()
            con.close()
            ws = Workspace(root)
            self.assertEqual(ws._one("SELECT value FROM meta WHERE key = 'schema_version'")[0], "17")
            self.assertEqual(len(ws.refined_sets()), 0)
            ws.close()
        finally:
            shutil.rmtree(d, ignore_errors=True)


class SpeedTest(unittest.TestCase):
    def test_eight_sites_of_600_positions_read_under_50_ms(self):
        """qa's `real` preset, LOT01_W02 in LE500: 8 sites of 661 positions, the 600 of the grid group refined. Read:
        `refined_points(did, 'LE500', channel)` of the 8 sites aligned with site_positions (the set's staleness: the
        placement, the sites' offsets and image files; the arrays of 8 sites; each aligned to its site's rows)."""
        root, _truth = synth.fixture_tree("real")
        d = tempfile.mkdtemp(prefix="semlab_refined_speed_")
        try:
            ws = Workspace(os.path.join(d, "ws"))
            ws.scan_source(ws.add_source(os.path.join(root, "sem")))
            did = int(ws.sem_datasets().set_index("name").loc["LOT01_W02", "id"])
            ws.summarise_sem(did)
            ws.set_placement(did, "LE500", Placement(1000.0, 1000.0, 0.0, "none", 0.0, 0.0))
            rng = np.random.RandomState(3)
            sites = []
            for site in range(1, 9):
                pos = ws.site_positions(did, site, carearea="LE500")
                keys = pos.loc[pos["group"] == pos.attrs["groups"][0][0], "SRCROW"].to_numpy()
                n = len(keys)
                sites.append({"site": site, "keys": keys, "refined_px": rng.uniform(0, 2048, (n, 2)),
                              "move_px": rng.normal(0, 3, (n, 2)), "move_units": rng.normal(0, 0.003, (n, 2)),
                              "match": rng.uniform(0.6, 1, n), "found": rng.uniform(0, 1, n) > 0.01})
            self.assertEqual([len(s["keys"]) for s in sites], [600] * 8)
            ws.set_refined(did, "LE500", {"channel": CHANNEL, "best_point": (14, 14), "sites": sites})
            t0 = time.perf_counter()
            ws.refined_points(did, "LE500", channel=CHANNEL)
            first = time.perf_counter() - t0
            base = [quiet_baseline()]
            warm = []
            for _ in range(5):
                t0 = time.perf_counter()
                rp = ws.refined_points(did, "LE500", channel=CHANNEL)
                warm.append(time.perf_counter() - t0)
            base.append(quiet_baseline())
            ws.close()
        finally:
            shutil.rmtree(d, ignore_errors=True)
        self.assertEqual(sorted(rp.sites), list(range(1, 9)))
        self.assertEqual([int(r.stored.sum()) for r in rp.sites.values()], [600] * 8)
        self.assertEqual([len(r.srcrow) for r in rp.sites.values()], [661] * 8)
        print("\n[W8 refined speed] 8 sites x 600 positions (661 rows a site): first read after the store (the site "
              "book built again) %.3f s; warm worst %.4f s median %.4f s" % (first, max(warm), float(np.median(warm))))
        check_budget(self, max(warm), 0.05, "[W8 refined] 8 sites of 600 positions read from the store", base)


if __name__ == "__main__":
    unittest.main()
