"""W8-data-placement-proof (decision D-51, inbox E-481): the accepted proof of a placement kept per csv and care area
(`Workspace.set_placement_proof`, `placement_proof`, `placement_proofs`, `clear_placement_proof`), the one cheap call
before any image-position feature (`placement_accepted`: a ProofStatus whose words the UI shows), stale when what it
stood on changes (the placement, a site's own offset, the csv file, the scored images, the refined set it read), and
IMG_DX / IMG_DY taken only from a care area whose placement is accepted.

Fixture: qa's `placed_approx` preset (as tests/data/test_refined.py): LOT07_W01, LE500 sites 1..3, LE1000 101..103,
the truth's placement stored with its sites' shifts as their own offsets. The score and map are given in
builder-ml's shapes (`semlab.ml.placescore.PlacementScore`, `OffsetMap`; semlab.data does not import semlab.ml)."""
import math
import os
import shutil
import sqlite3
import tempfile
import time
import types
import unittest

import numpy as np

from semlab.data import (IMG_DX, IMG_DY, PROOF_VERSION, DataError, Placement, PlacementProof, ProofStatus, Workspace,
                         WorkspaceError, proof_request)
from semlab.data import store as S
from tests._timing import check_budget, quiet_baseline
from tests.data import synth
from tests.data.test_refined import CHANNEL, CSV, _placement, _result, _tree

CHECK = "GLR_FSW_L0"


def _score(sites, channel="internal", r=0.812, chance=0.247, n=None, check=CHECK):
    """A placement score in PlacementScore's names (a mapping)."""
    rows = [{"site": s, "n": 90, "r": r - 0.01 * i, "chance": chance + 0.1, "low": False} for i, s in enumerate(sites)]
    return {"check": check, "proposed": False, "r": r, "score": abs(r), "chance": chance, "chance_p99": chance + 0.08,
            "above": abs(r) > chance, "n": 90 * len(sites) if n is None else n, "n_left_out": 1, "roi_half_px": 3,
            "norm": "site", "shuffles": 1000, "sites": rows, "shift_px": (0.1, -0.2), "apart": [], "low": [],
            "channel": channel, "words": ["a line"]}


def _map(rotation=0.0, flip="none", decided=True, margin=0.31):
    """An offset map in OffsetMap's names (a mapping; the arrays left out: they are not kept)."""
    return {"feature": CHECK, "flip": (rotation, flip), "flip_decided": decided, "flip_margin": margin,
            "clear": True, "cannot_tell": False, "peak_r": 0.8, "chance": 0.25, "map_chance": 0.4,
            "neighbour_r": 0.3, "other_way_r": 0.2, "peak_placement": (rotation, flip, 1.0, 2.0),
            "flip_words": "flip none by 0.31"}


def _obj(d):
    """The same as builder-ml's frozen dataclasses read (attributes; sites as objects)."""
    d = dict(d)
    if isinstance(d.get("sites"), list):
        d["sites"] = [types.SimpleNamespace(**s) if isinstance(s, dict) else s for s in d["sites"]]
    return types.SimpleNamespace(**d)


def _own_tree(root, e, d):
    """A copy of one csv and its images (a tree that may be touched); the workspace over it."""
    data = os.path.join(d, "data")
    os.makedirs(os.path.join(data, "csv"))
    shutil.copy(os.path.join(root, *e["path"].split("/")), os.path.join(data, "csv"))
    shutil.copytree(os.path.join(root, *e["image_folder"].split("/")), os.path.join(data, "images", "LOT07", "W01"))
    ws = Workspace(os.path.join(d, "ws"))
    ws.scan_source(ws.add_source(data))
    did = int(ws.sem_datasets()["id"].iloc[0])
    ws.summarise_sem(did)
    for ca, ce in e["careareas"].items():
        ws.set_placement(did, ca, _placement(ce))
        for site in ce["sites"]:
            if str(site) in e["site_shift_px"]:
                ws.set_site_offset(did, site, e["site_shift_px"][str(site)], carearea=ca)
    return ws, did, data


class _Approx(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root, cls.p = _tree()
        cls.e = cls.p["csv"][CSV]
        cls.dir = tempfile.mkdtemp(prefix="semlab_proof_")
        cls.ws = Workspace(os.path.join(cls.dir, "ws"))
        cls.ws.scan_source(cls.ws.add_source(os.path.join(cls.root, "placed_approx")))
        ds = cls.ws.sem_datasets()
        cls.ids = dict(zip(ds["name"], (int(x) for x in ds["id"])))
        for did in ds["id"]:
            cls.ws.summarise_sem(int(did))
        cls.did = cls.ids[CSV]
        cls._restore(cls)

    def _restore(self):
        for ca, ce in self.e["careareas"].items():
            self.ws.set_placement(self.did, ca, _placement(ce))
            for site in ce["sites"]:
                if str(site) in self.e["site_shift_px"]:
                    self.ws.set_site_offset(self.did, site, self.e["site_shift_px"][str(site)], carearea=ca)
                else:
                    self.ws.clear_site_offset(self.did, site, carearea=ca)

    @classmethod
    def tearDownClass(cls):
        cls.ws.close()
        shutil.rmtree(cls.dir, ignore_errors=True)

    def setUp(self):
        for ca in self.e["careareas"]:
            self.ws.clear_refined(self.did, ca)
            self.ws.clear_placement_proof(self.did, ca)
        self._restore()


class StoreReadTest(_Approx):
    def test_kept_and_read_back(self):
        """Every number of the score and map comes back as given (floats to the last bit), with who, when, the
        placement and the site offsets it stood on; the listing has one row; the cheap call says accepted."""
        ws, did = self.ws, self.did
        sc, mp = _score([1, 2, 3]), _map()
        got = ws.set_placement_proof(did, "LE500", sc, mp, accepted_by="user", made_by="semlab.ml.placescore 1")
        self.assertIsInstance(got, PlacementProof)
        self.assertEqual((got.check, got.channel, got.r, got.chance, got.n, got.roi_half_px, got.norm),
                         (CHECK, "internal", sc["r"], sc["chance"], sc["n"], 3, "site"))
        self.assertEqual((got.flip, got.flip_decided, got.flip_margin), ((0.0, "none"), True, 0.31))
        self.assertEqual((got.accepted_by, got.made_by, got.points, got.version, got.stale),
                         ("user", "semlab.ml.placescore 1", "placed", PROOF_VERSION, ""))
        self.assertEqual(got.sites, (1, 2, 3))
        self.assertEqual(got.placement.offset_x, _placement(self.e["careareas"]["LE500"]).offset_x)
        self.assertEqual(got.site_offsets, {2: tuple(float(v) for v in self.e["site_shift_px"]["2"])})
        self.assertEqual(got.info["chance_p99"], sc["chance_p99"])
        self.assertEqual(got.info["sites"][0], [1, 90, sc["r"], sc["chance"] + 0.1, False])
        self.assertEqual(got.info["map"]["map_chance"], 0.4)
        self.assertTrue(got.above)
        st = ws.placement_accepted(did, "LE500")
        self.assertIsInstance(st, ProofStatus)
        self.assertTrue(st)
        self.assertEqual((st.accepted, st.state, st.stale), (True, "accepted", ""))
        self.assertIn("accepted by the user", st.words)
        self.assertIn("GLR_FSW_L0 r 0.812 against chance 0.247", st.words)
        lst = ws.placement_proofs(did)
        self.assertEqual(list(lst.columns), S.PROOF_COLUMNS)
        self.assertEqual(lst[["carearea", "check", "accepted", "n_sites"]].values.tolist(),
                         [["LE500", CHECK, True, 3]])
        # the objects of builder-ml read as the mappings; a second acceptance replaces the first
        again = ws.set_placement_proof(did, "LE500", _obj(sc), _obj(mp), accepted_by="auto")
        self.assertEqual((again.r, again.flip_margin, again.info["sites"], again.accepted_by),
                         (got.r, got.flip_margin, got.info["sites"], "auto"))
        self.assertEqual(len(ws.placement_proofs(did)), 1)
        self.assertIn("accepted automatically", ws.placement_accepted(did, "LE500").words)
        # without a map: no flip, margin NaN
        bare = ws.set_placement_proof(did, "LE500", sc)
        self.assertEqual((bare.flip, bare.flip_decided), (None, None))
        self.assertTrue(math.isnan(bare.flip_margin))
        self.assertTrue(ws.clear_placement_proof(did, "LE500"))
        self.assertFalse(ws.clear_placement_proof(did, "LE500"))
        self.assertIsNone(ws.placement_proof(did, "LE500"))
        self.assertEqual(len(ws.placement_proofs(did)), 0)
        print("\n[W8 proof] kept and read back: %s" % st.words)

    def test_none_is_refused_in_words(self):
        """No proof: not accepted, the words name the care area; another care area's proof does not count."""
        ws, did = self.ws, self.did
        st = ws.placement_accepted(did, "LE500")
        self.assertFalse(st)
        self.assertEqual((st.state, st.proof), ("none", None))
        self.assertIn("No placement score accepted for care area LE500", st.words)
        ws.set_placement_proof(did, "LE1000", _score([101, 102]))
        self.assertTrue(ws.placement_accepted(did, "LE1000"))
        self.assertFalse(ws.placement_accepted(did, "LE500"))

    def test_bad_proofs_are_refused(self):
        """A score that cannot be a proof, a check feature the csv lacks, a site of another care area, no placement,
        an automatic acceptance below chance or against the map's decided flip: refused; the user may accept a
        score below chance (said in the words)."""
        ws, did = self.ws, self.did
        for bad in (dict(_score([1]), check=""), dict(_score([1]), r=float("nan")), dict(_score([1]), n=2),
                    dict(_score([1]), sites=[]), dict(_score([1]), roi_half_px=0), dict(_score([1]), channel=""),
                    dict(_score([1]), sites=[1, 1])):
            with self.assertRaises(DataError):
                ws.set_placement_proof(did, "LE500", bad)
        with self.assertRaises(DataError):
            ws.set_placement_proof(did, "LE500", _score([1], check="NOT_A_FEATURE"))
        with self.assertRaises(DataError):
            ws.set_placement_proof(did, "LE500", _score([1, 101]))
        with self.assertRaises(DataError):
            ws.set_placement_proof(did, "LE500", _score([1]), accepted_by="someone")
        with self.assertRaises(DataError):
            ws.set_placement_proof(did, "LE500", _score([1], r=0.2, chance=0.25), accepted_by="auto")
        with self.assertRaises(DataError):
            ws.set_placement_proof(did, "LE500", _score([1]), _map(flip="x"), accepted_by="auto")
        with self.assertRaises(WorkspaceError):
            ws.set_placement_proof(did, "LE500", _score([1]), refined=True)          # no refined points stored
        self.assertEqual(len(ws.placement_proofs(did)), 0)
        low = ws.set_placement_proof(did, "LE500", _score([1], r=-0.2, chance=0.25), _map(flip="x"))
        self.assertFalse(low.above)
        self.assertIn("below chance", ws.placement_accepted(did, "LE500").words)
        ws.clear_placement(did, "LE500")
        try:
            with self.assertRaises(WorkspaceError):
                ws.set_placement_proof(did, "LE500", _score([1]))
        finally:
            self._restore()
        with self.assertRaises(DataError):
            proof_request(_score([1]), {"flip": (0.0, "z")})


class StaleTest(_Approx):
    def test_placement_and_offsets(self):
        """A changed placement (the field named), a cleared one, a site's own offset set or cleared: stale, in
        words; the same placement and offsets again: accepted again."""
        ws, did = self.ws, self.did
        ws.set_placement_proof(did, "LE500", _score([1, 2, 3]), _map())
        ce = self.e["careareas"]["LE500"]
        pl = _placement(ce)
        for moved, field in ((Placement(pl.scale_x * 1.01, pl.scale_y * 1.01, 0.0, "none", pl.offset_x, pl.offset_y),
                              "scale x, scale y"),
                             (Placement(pl.scale_x, pl.scale_y, 90.0, "none", pl.offset_x, pl.offset_y), "rotation"),
                             (Placement(pl.scale_x, pl.scale_y, 0.0, "x", pl.offset_x, pl.offset_y), "flip"),
                             (Placement(pl.scale_x, pl.scale_y, 0.0, "none", pl.offset_x + 0.5, pl.offset_y),
                              "offset x")):
            ws.set_placement(did, "LE500", moved)
            st = ws.placement_accepted(did, "LE500")
            self.assertEqual((st.accepted, st.state), (False, "stale"), field)
            self.assertIn("the placement's %s changed" % field, st.words)
            self.assertIn("no longer holds", st.words)
            self.assertIsNotNone(st.proof)
        ws.set_placement(did, "LE500", pl)
        self.assertTrue(ws.placement_accepted(did, "LE500"))                    # the same placement again
        ws.set_site_offset(did, 1, (1.0, 0.0), carearea="LE500")
        self.assertIn("own offset of site 1", ws.placement_accepted(did, "LE500").stale)
        ws.clear_site_offset(did, 1, carearea="LE500")
        self.assertTrue(ws.placement_accepted(did, "LE500"))
        ws.clear_site_offset(did, 2, carearea="LE500")                          # one the proof stood on
        self.assertIn("own offset of site 2", ws.placement_accepted(did, "LE500").stale)
        ws.set_site_offset(did, 2, self.e["site_shift_px"]["2"], carearea="LE500")
        self.assertTrue(ws.placement_accepted(did, "LE500"))
        ws.set_site_offset(did, 101, (1.0, 1.0), carearea="LE1000")             # another care area: no effect
        self.assertTrue(ws.placement_accepted(did, "LE500"))
        ws.clear_placement(did, "LE500")
        self.assertIn("the placement was cleared", ws.placement_accepted(did, "LE500").stale)
        self.assertEqual(ws.placement_proofs(did)["accepted"].tolist(), [False])
        # a placement passed that is not the stored one is stale at once
        self._restore()
        p = ws.set_placement_proof(did, "LE500", _score([1]),
                                   placement=Placement(pl.scale_x, pl.scale_y, 0.0, "none", 0.0, 0.0))
        self.assertIn("offset x, offset y", p.stale)

    def test_csv_and_image_files(self):
        """The csv file rewritten, an image of the scored channel at a scored site touched, gone or new: stale, the
        file named; an image of another channel or of a site not scored: still accepted. A tree of its own."""
        d = tempfile.mkdtemp(prefix="semlab_proof_touch_")
        try:
            ws, did, data = _own_tree(self.root, self.e, d)
            ws.set_placement_proof(did, "LE500", _score([1, 2], channel="topo1"))
            self.assertTrue(ws.placement_accepted(did, "LE500"))
            files = ws._site_files(None, dataset_id=did)

            def path(site, ch):
                return str(files.loc[(files["site"] == site) & (files["channel"] == ch), "path"].iloc[0])

            def touch(p):
                st = os.stat(p)
                os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns + 2 * 10 ** 9))
            touch(path(1, "topo2"))                                              # another channel
            touch(path(3, "topo1"))                                              # a site not scored
            self.assertTrue(ws.placement_accepted(did, "LE500"))
            touch(path(2, "topo1"))
            st = ws.placement_accepted(did, "LE500")
            self.assertFalse(st)
            self.assertIn("the topo1 images it read changed: %s changed" % os.path.basename(path(2, "topo1")), st.words)
            ws.set_placement_proof(did, "LE500", _score([1, 2], channel="topo1"))      # scored again
            self.assertTrue(ws.placement_accepted(did, "LE500"))
            gone = path(1, "topo1")
            os.rename(gone, gone + ".away")
            self.assertIn("gone", ws.placement_accepted(did, "LE500").stale)
            os.rename(gone + ".away", gone)
            self.assertTrue(ws.placement_accepted(did, "LE500"))
            # sumExternal stands on the four Topography files
            ws.set_placement_proof(did, "LE500", _score([1], channel="sumExternal"))
            touch(path(1, "topo3"))
            self.assertIn(os.path.basename(path(1, "topo3")), ws.placement_accepted(did, "LE500").stale)
            # the csv rewritten
            ws.set_placement_proof(did, "LE500", _score([1], channel="internal"))
            csv = os.path.join(data, "csv", CSV + ".csv")
            touch(csv)
            st = ws.placement_accepted(did, "LE500")
            self.assertIn("the csv file %s.csv changed" % CSV, st.stale)
            ws.close()
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_refined_points_it_read(self):
        """A proof read at refined points stands on that set: stored again or cleared, it is stale; a stale set
        cannot be named."""
        ws, did = self.ws, self.did
        ws.set_refined(did, "LE500", _result(self.e, "LE500", [1, 2, 3]))
        p = ws.set_placement_proof(did, "LE500", _score([1, 2, 3]), refined=True)
        self.assertEqual((p.points, p.refined_channel, p.stale), ("refined", CHANNEL, ""))
        self.assertIn("at the refined points", ws.placement_accepted(did, "LE500").words)
        ws.set_refined(did, "LE500", _result(self.e, "LE500", [1, 2, 3], seed=99))
        self.assertIn("refined points of channel %s it read were stored again" % CHANNEL,
                      ws.placement_accepted(did, "LE500").stale)
        ws.set_placement_proof(did, "LE500", _score([1, 2, 3]), refined=CHANNEL)
        ws.clear_refined(did, "LE500")
        self.assertIn("were cleared", ws.placement_accepted(did, "LE500").stale)
        ws.set_refined(did, "LE500", _result(self.e, "LE500", [1, 2, 3]))
        ws.set_site_offset(did, 1, (3.0, 3.0), carearea="LE500")
        ws.set_placement(did, "LE500", Placement(1.0, 1.0))
        with self.assertRaises(DataError):
            ws.set_placement_proof(did, "LE500", _score([1]), refined=True)           # the set is stale


class FeaturesTest(_Approx):
    def test_moves_only_from_an_accepted_placement(self):
        """IMG_DX / IMG_DY: refused (the words in the load's warnings and refined_sets' `refused`) until the placement
        is accepted; then the stored moves; refused again when the proof goes stale or is cleared; a proof read at the
        refined points of one channel does not give another channel's. Each state its own table key."""
        ws, did = self.ws, self.did
        plain = ws.load_sem(did)
        ws.set_refined(did, "LE500", _result(self.e, "LE500", [1, 2, 3]))
        t = ws.load_sem(did)
        self.assertEqual(t.features, plain.features)
        said = [w for w in t.warnings if IMG_DX in w and "not offered" in w]
        self.assertEqual(len(said), 1, t.warnings)
        self.assertIn("No placement score accepted for care area LE500", said[0])
        sets = ws.refined_sets(did)
        self.assertEqual((bool(sets["used"].iloc[0]), "No placement score" in sets["refused"].iloc[0]), (True, True))
        k_refused = ws._sem_cache_key(did)[3]
        ws.set_placement_proof(did, "LE500", _score([1, 2, 3]))
        k_ok = ws._sem_cache_key(did)[3]
        self.assertNotEqual(k_ok, k_refused)
        t = ws.load_sem(did)
        self.assertEqual(t.features, list(plain.features) + [IMG_DX, IMG_DY])
        self.assertFalse([w for w in t.warnings if "not offered" in w])
        self.assertEqual(ws.refined_sets(did)["refused"].tolist(), [""])
        n_dx = int(np.isfinite(t.df[IMG_DX]).sum())
        self.assertGreater(n_dx, 0)
        a = ws.load_sem_dataset(did, features="union", carearea="LE500")
        self.assertIn(IMG_DX, a.features)
        # stale: refused again
        ws.set_site_offset(did, 3, (0.5, 0.5), carearea="LE500")
        t = ws.load_sem(did)
        self.assertNotIn(IMG_DX, t.features)
        self.assertTrue([w for w in t.warnings if "no longer holds" in w and "own offset of site 3" in w], t.warnings)
        ws.clear_site_offset(did, 3, carearea="LE500")
        self.assertEqual(ws._sem_cache_key(did)[3], k_ok)
        self.assertIn(IMG_DX, ws.load_sem(did).features)
        # read at topo1's refined points: a later topo2 set (the one used) is refused, in words
        ws.set_placement_proof(did, "LE500", _score([1, 2, 3]), refined=CHANNEL)
        self.assertIn(IMG_DX, ws.load_sem(did).features)
        time.sleep(1.05)                                        # set_at has whole seconds: the later one is used
        ws.set_refined(did, "LE500", _result(self.e, "LE500", [1, 2], channel="topo2", seed=5))
        sets = ws.refined_sets(did).set_index("channel")
        self.assertTrue(bool(sets.loc["topo2", "used"]))
        self.assertIn("refined points of channel %s, not at those of channel topo2" % CHANNEL,
                      sets.loc["topo2", "refused"])
        self.assertNotIn(IMG_DX, ws.load_sem(did).features)
        ws.clear_refined(did, "LE500", channel="topo2")
        self.assertIn(IMG_DX, ws.load_sem(did).features)
        ws.clear_placement_proof(did, "LE500")
        self.assertNotIn(IMG_DX, ws.load_sem(did).features)
        print("\n[W8 proof] IMG_DX / IMG_DY: refused before the acceptance (%r), %d values after, refused when stale "
              "or cleared" % (said[0][:90], n_dx))

    def test_placed_site_carries_the_answer(self):
        """placed_site's attrs["proof"] is placement_accepted's answer; the refined points' `found` stays readable
        by SRCROW beside it (E-481's mask: refined_points / placed_site(refined=True) already give it)."""
        ws, did = self.ws, self.did
        pl = ws.placed_site(did, 2, carearea="LE500")
        self.assertFalse(pl.attrs["proof"].accepted)
        self.assertIn("No placement score accepted for care area LE500", pl.attrs["proof"].words)
        res = _result(self.e, "LE500", [2])
        ws.set_refined(did, "LE500", res)
        ws.set_placement_proof(did, "LE500", _score([2]), refined=True)
        pl = ws.placed_site(did, 2, carearea="LE500", refined=True)
        self.assertTrue(pl.attrs["proof"].accepted)
        rp = ws.refined_points(did, "LE500")
        self.assertTrue(np.array_equal(rp.sites[2].srcrow, pl["SRCROW"].to_numpy()))
        self.assertTrue(np.array_equal(rp.sites[2].found, pl["refined_found"].to_numpy()))
        self.assertFalse(bool(pl.loc[pl["SRCROW"] == 192, "refined_found"].iloc[0]))     # the wiped structure


class OldWorkspaceTest(unittest.TestCase):
    def test_schema_11_opens(self):
        d = tempfile.mkdtemp(prefix="semlab_proof_old_")
        try:
            root = os.path.join(d, "ws")
            Workspace(root).close()
            con = sqlite3.connect(os.path.join(root, "semlab.sqlite"))
            con.execute("DROP TABLE placement_proof")
            con.execute("UPDATE meta SET value = '11' WHERE key = 'schema_version'")
            con.commit()
            con.close()
            ws = Workspace(root)
            self.assertEqual(ws._one("SELECT value FROM meta WHERE key = 'schema_version'")[0], "17")
            self.assertEqual(len(ws.placement_proofs()), 0)
            ws.close()
        finally:
            shutil.rmtree(d, ignore_errors=True)


class SpeedTest(_Approx):
    def test_the_answer_is_cheap(self):
        """placement_accepted on a proof of 3 sites read on sumExternal (12 image files and the csv stat-ed, the
        placement and offsets read): warm, under 20 ms."""
        ws, did = self.ws, self.did
        ws.set_placement_proof(did, "LE500", _score([1, 2, 3], channel="sumExternal"))
        ws.placement_accepted(did, "LE500")
        base = [quiet_baseline()]
        warm = []
        for _ in range(20):
            t0 = time.perf_counter()
            st = ws.placement_accepted(did, "LE500")
            warm.append(time.perf_counter() - t0)
        base.append(quiet_baseline())
        self.assertTrue(st.accepted)
        print("\n[W8 proof speed] placement_accepted, 3 sites x 4 files: warm worst %.4f s median %.4f s" % (
            max(warm), float(np.median(warm))))
        check_budget(self, max(warm), 0.02, "[W8 proof] placement_accepted of 3 sites on sumExternal", base)


if __name__ == "__main__":
    unittest.main()
