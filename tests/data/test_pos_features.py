"""W8-data-pos-features (decision D-50 part C, inbox E-491): the ROI set kept per care area for every csv
(`Workspace.set_roi_set`, `roi_set`, `roi_sets`, `clear_roi_set`), the image features at the positions kept per csv and
care area (`set_position_features`, `position_features`, `position_feature_sets`, `clear_position_features`), stale
when what they stood on changes (the accepted proof, the placement, a site's offset, the refined set, the ROI set, an
image file, the channels or norm asked) and holding again when it comes back, carried by the loads as csv features of
the group of their positions (the rider rule of IMG_DX / IMG_DY), the kind of an `IMG_` name
(`schema.image_feature_kind`), and the csv unit beside the placement (`Placement.unit_nm`).

Fixtures: qa's `placed_approx` (as tests/data/test_proof.py: LOT07_W01, LE500 sites 1..3, LE1000 101..103, the truth's
placement and site shifts stored) with features computed by builder-ml's `semlab.ml.posfeat` on its images (the test
imports semlab.ml; semlab.data does not); qa's `real` (LOT01_W02: 25 sites of 600 grid positions per care area) for
the scale: 115 features x 4,800 rows (8 sites) and x 30,000 rows (25 sites, both care areas)."""
import os
import shutil
import sqlite3
import tempfile
import time
import unittest

import numpy as np
import pandas as pd

from semlab.data import (IMG_DX, MOVE_FEATURES, NM_PER_UNIT, POSFEAT_STORE_VERSION, DataError, Placement,
                         StoredPositionFeatures, Workspace, WorkspaceError, fit_two_points, image_feature_kind,
                         is_position_feature, location_groups, roiset_digest, scale_candidates)
from semlab.data import store as S
from semlab.data.features import group_key, is_rider
from semlab.data.schema import WHOLE_IMAGE_STATS
from tests._timing import check_budget, quiet_baseline
from tests.data import synth
from tests.data.test_proof import _own_tree, _score
from tests.data.test_refined import CSV, _placement, _result, _tree

load_tests = synth.prefetching("real")       # the trees below are written by child processes at once

CHANNELS = ["internal", "topo1"]
CA = "LE500"
SITES = [1, 2, 3]


def _bits(a):
    return np.ascontiguousarray(a, dtype=np.float64).view(np.uint64)


def _roiset(ca=CA, core=(-3.0, -3.0, 3.0, 3.0)):
    """builder-ml's RoiSet (24 x 32 nm pitch on placed_approx, 1 nm per pixel)."""
    from semlab.ml.posfeat import RoiBox, RoiSet
    return RoiSet(ca, (24.0, 32.0), (RoiBox("core", *core), RoiBox("ring", 5.0, -3.0, 9.0, 3.0),
                                     RoiBox("bg", -11.0, -15.0, -7.0, -11.0)), reference="bg",
                  pairs=(("core", "bg"), ("ring", "core")))


def _compute(ws, did, ca=CA, sites=SITES, roiset=None, channels=CHANNELS, norm="raw", refined=False, unit_nm=1000.0):
    """builder-ml's position_features on the workspace's images, as the Features tab's job calls it."""
    from semlab.ml.posfeat import FeatureJob, FeatureSite, position_features
    roiset = roiset or _roiset(ca)
    pl = ws.placement(did, ca)
    rp = ws.refined_points(did, ca) if refined else None
    fs = []
    for s in sites:
        pos = ws.placed_site(did, s, carearea=ca)
        imgs = {ch: ws.read_channel(s, ch, dataset_id=did) for ch in channels}
        ref = rp.sites[s] if rp is not None else None
        fs.append(FeatureSite(s, pos["SRCROW"].to_numpy(), pos[S.PLACED_COLUMNS].to_numpy(),
                              None if ref is None else ref.refined_px, None if ref is None else ref.found, imgs))
    job = FeatureJob(fs, list(channels), roiset, pl.matrix(), unit_nm, ws.placement_accepted(did, ca), norm,
                     refined_only=bool(refined), name=CSV)
    return position_features(job)


class _Approx(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root, cls.p = _tree()
        cls.e = cls.p["csv"][CSV]
        cls.dir = tempfile.mkdtemp(prefix="semlab_posfeat_")
        cls.ws = Workspace(os.path.join(cls.dir, "ws"))
        cls.ws.scan_source(cls.ws.add_source(os.path.join(cls.root, "placed_approx")))
        ds = cls.ws.sem_datasets()
        cls.ids = dict(zip(ds["name"], (int(x) for x in ds["id"])))
        for did in ds["id"]:
            cls.ws.summarise_sem(int(did))
        cls.did = cls.ids[CSV]
        cls._restore(cls)
        cls.ws.set_placement_proof(cls.did, CA, _score(SITES))
        cls.ws.set_roi_set(CA, _roiset())
        cls.res = _compute(cls.ws, cls.did)

    def _restore(self):
        for ca, ce in self.e["careareas"].items():
            self.ws.set_placement(self.did, ca, _placement(ce), unit_nm="um")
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
        self.ws.clear_refined(self.did, CA)
        self.ws.clear_position_features(self.did, CA)
        self._restore()
        self.ws.set_placement_proof(self.did, CA, _score(SITES))
        self.ws.set_roi_set(CA, _roiset())

    def store(self, res=None, **kw):
        res = res or self.res
        return self.ws.set_position_features(self.did, CA, res.table, signature=res.signature,
                                             made_by="semlab.ml.posfeat 1", **kw)


class NamesTest(unittest.TestCase):
    def test_kind_of_an_img_name(self):
        """'move', 'position', 'image_set' or ''; every name builder-ml's feature_names gives is a position feature
        and a rider; a whole-image name (imgfeat's STAT_NAMES, also grad_mean that looks like <roi>_<stat>) is not."""
        from semlab.ml.imgfeat import STAT_NAMES
        from semlab.ml.posfeat import feature_names
        self.assertEqual(tuple(STAT_NAMES), WHOLE_IMAGE_STATS)              # the copy semlab.data keeps
        for n in ("IMG_DX", "IMG_DY"):
            self.assertEqual(image_feature_kind(n), "move")
        for norm in ("raw", "ref_sub", "ratio"):
            names = feature_names(["internal", "topo1", "sumExternal"], _roiset(), norm)
            self.assertTrue(names)
            self.assertEqual({image_feature_kind(n) for n in names}, {"position"})
            self.assertTrue(all(is_rider(n) for n in names))
        for ch in ("internal", "topo1", "Topography3"):
            for st in STAT_NAMES:
                self.assertEqual(image_feature_kind("IMG_%s_%s" % (ch, st)), "image_set", st)
                self.assertFalse(is_rider("IMG_%s_%s" % (ch, st)))
        self.assertEqual(image_feature_kind("IMG_PC1"), "image_set")
        self.assertEqual(image_feature_kind("GLR_FSW_L0"), "")
        self.assertFalse(is_position_feature("IMG_topo1_core_mean_x"))
        self.assertFalse(is_rider("GLR_FSW_L0"))

    def test_position_features_ride_on_the_group_of_their_rows(self):
        """As IMG_DX / IMG_DY: on the group whose rows hold theirs (keys, rows, names, notes unchanged), a group of
        their own when no group holds their rows."""
        sem, _tem = synth.make_data(wafers=(("LOT01", "W01"), ("LOT01", "W02")))
        df = synth.as_loaded(sem)
        base = location_groups(df, synth.FEATURES)
        a = next(g for g in base if g.features[0] in synth.A_FEATURES)
        on_a = df[synth.A_FEATURES].notna().any(axis=1).to_numpy()
        rng = np.random.RandomState(5)
        part = on_a & (rng.uniform(0, 1, len(df)) < 0.3)
        names = ["IMG_topo1_core_mean", "IMG_topo1_core_std", "IMG_topo1_core_minus_bg"]
        for k, v in enumerate(names):
            df[v] = np.where(part & (rng.uniform(0, 1, len(df)) < 0.9 + 0.05 * k), rng.normal(0, 1, len(df)), np.nan)
        got = location_groups(df, synth.FEATURES + names)
        self.assertEqual([(g.key, g.name, g.n_rows, g.layout, g.notes) for g in got],
                         [(g.key, g.name, g.n_rows, g.layout, g.notes) for g in base])
        self.assertEqual(next(g for g in got if g.key == a.key).features, a.features + names)
        on_b = df[synth.B_FEATURES].notna().any(axis=1).to_numpy()
        df[names[0]] = np.where(part | on_b, 0.5, np.nan)
        got3 = location_groups(df, synth.FEATURES + names)
        own = [g for g in got3 if g.features == [names[0]]]
        self.assertEqual(len(own), 1)
        self.assertEqual(own[0].key, group_key([names[0]]))
        self.assertEqual([(g.key, g.n_rows) for g in got3 if g is not own[0]], [(g.key, g.n_rows) for g in base])


class RoiSetTest(_Approx):
    def test_kept_per_care_area_and_read_back(self):
        """Kept as given: RoiSet.from_dict(roi_set(ca)) is the set, the digest is RoiSet.digest(); one per care area
        (another care area untouched); listed; cleared."""
        from semlab.ml.posfeat import RoiSet
        ws = self.ws
        rs = _roiset()
        rec = ws.set_roi_set(CA, rs.to_dict(), made_by="the Features tab")
        self.assertEqual(rec.digest, rs.digest())
        self.assertEqual(roiset_digest(ws.roi_set(CA)), rs.digest())
        self.assertEqual(RoiSet.from_dict(ws.roi_set(CA)), rs)
        self.assertEqual(ws.set_roi_set(None, rs).carearea, CA)                 # the set's own care area, the object
        other = _roiset("LE1000", core=(-2.0, -2.0, 2.0, 2.0))
        ws.set_roi_set("LE1000", other.to_dict())
        self.assertEqual(RoiSet.from_dict(ws.roi_set("LE1000")), other)
        self.assertEqual(RoiSet.from_dict(ws.roi_set(CA)), rs)
        lst = ws.roi_sets()
        self.assertEqual(list(lst.columns), S.ROI_SET_COLUMNS)
        self.assertEqual(lst[["carearea", "digest", "n_rois", "rois", "reference", "n_pairs"]].values.tolist(),
                         [["LE1000", other.digest(), 3, "core, ring, bg", "bg", 2],
                          [CA, rs.digest(), 3, "core, ring, bg", "bg", 2]])
        self.assertTrue(ws.clear_roi_set("LE1000"))
        self.assertFalse(ws.clear_roi_set("LE1000"))
        self.assertIsNone(ws.roi_set("LE1000"))
        print("\n[W8 roi set] %s kept: digest %s = RoiSet.digest()" % (CA, rec.digest))

    def test_bad_sets_are_refused(self):
        ws = self.ws
        good = _roiset().to_dict()
        with self.assertRaises(DataError):
            ws.set_roi_set("LE1000", good)                                         # the set names LE500
        for bad in (dict(good, rois=[]), dict(good, rois=[{"name": "a_b", "x0": 0, "y0": 0, "x1": 1, "y1": 1}]),
                    dict(good, rois=[{"name": "a", "x0": 1, "y0": 0, "x1": 1, "y1": 1}]),
                    dict(good, rois=good["rois"] + [dict(good["rois"][0], name="CORE")]),
                    dict(good, reference="nope"), dict(good, pairs=[["core", "nope"]]), "core"):
            with self.assertRaises(DataError):
                ws.set_roi_set(CA, bad)
        self.assertEqual(ws.roi_set(CA), good)                                      # the kept one untouched


class StoreReadTest(_Approx):
    def test_stored_and_read_back_to_the_last_bit(self):
        """builder-ml's table on 3 sites x 2 channels: read back equal bit for bit (NaN where not read), with its
        signature, the placement, the unit and the files it stood on; listed; cleared."""
        ws, did, res = self.ws, self.did, self.res
        self.assertIsNone(ws.position_features(did, CA))
        got = self.store()
        self.assertIsInstance(got, StoredPositionFeatures)
        self.assertTrue(got)
        self.assertEqual(got.stale, "")
        back = ws.position_features(did, CA)
        self.assertEqual(list(back.table.columns), ["SRCROW", "SITE"] + list(res.columns))
        self.assertTrue(np.array_equal(back.table["SRCROW"].to_numpy(), res.table["SRCROW"].to_numpy()))
        self.assertTrue(np.array_equal(back.table["SITE"].to_numpy(), res.table["SITE"].to_numpy()))
        self.assertTrue(np.array_equal(_bits(back.table[res.columns].to_numpy()),
                                       _bits(res.table[res.columns].to_numpy())))
        n_nan = int(np.isnan(res.table[res.columns].to_numpy()).sum())
        self.assertEqual(back.signature["roiset_digest"], res.signature["roiset_digest"])
        self.assertEqual(back.signature["matrix"], res.signature["matrix"])
        self.assertEqual((back.channels, back.norm, back.refined, back.unit_nm, back.sites, back.version),
                         (CHANNELS, "raw", "", 1000.0, tuple(SITES), POSFEAT_STORE_VERSION))
        self.assertEqual(back.placement.offset_x, _placement(self.e["careareas"][CA]).offset_x)
        self.assertEqual(sorted(back.files), ["1", "2", "3"])
        self.assertEqual(sorted(back.files["1"]), sorted(CHANNELS))
        self.assertTrue(back.proof_at)
        self.assertIn("%d features at %d positions of 3 sites" % (len(res.columns), len(res.table)), back.words)
        lst = ws.position_feature_sets(did)
        self.assertEqual(list(lst.columns), S.POSITION_SET_COLUMNS)
        self.assertEqual(lst[["carearea", "n_rows", "n_sites", "n_features", "stale", "used"]].values.tolist(),
                         [[CA, len(res.table), 3, len(res.columns), "", True]])
        again = self.store()                                                        # replaces
        self.assertEqual(again.digest, got.digest)
        self.assertEqual(len(ws.position_feature_sets()), 1)
        self.assertTrue(ws.clear_position_features(did, CA))
        self.assertFalse(ws.clear_position_features(did, CA))
        self.assertIsNone(ws.position_features(did, CA))
        print("\n[W8 position features] %d features x %d positions kept and read back bit for bit (%d NaN cells)"
              % (len(res.columns), len(res.table), n_nan))

    def test_refused(self):
        """No accepted proof (D-51, the proof's words); no ROI set or another one; another placement's matrix or unit;
        rows that are not their site's in the care area; a column the csv has; tables and signatures of other shapes;
        a refined set not stored. Nothing is kept."""
        ws, did, res = self.ws, self.did, self.res
        ws.clear_placement_proof(did, CA)
        with self.assertRaises(DataError) as cm:
            self.store()
        self.assertIn("No placement score accepted for care area LE500", str(cm.exception))
        ws.set_placement_proof(did, CA, _score(SITES))
        ws.clear_roi_set(CA)
        with self.assertRaises(WorkspaceError):
            self.store()
        ws.set_roi_set(CA, _roiset(core=(-2.0, -2.0, 2.0, 2.0)))
        with self.assertRaises(WorkspaceError):
            self.store()                                                            # made with another set
        ws.set_roi_set(CA, _roiset())
        sig = dict(res.signature, matrix=[[1001.0, 0.0], [0.0, -1001.0]])
        with self.assertRaises(DataError):
            ws.set_position_features(did, CA, res.table, signature=sig)
        with self.assertRaises(DataError):
            ws.set_position_features(did, CA, res.table, signature=dict(res.signature, unit_nm=1e6))
        t = res.table.copy()
        t.loc[0, "SITE"] = 2
        with self.assertRaises(DataError):
            ws.set_position_features(did, CA, t, signature=res.signature)          # SRCROW of site 1 named site 2
        other = ws.placed_site(did, 101, carearea="LE1000")["SRCROW"].iloc[0]
        t = res.table.copy()
        t.loc[0, "SRCROW"] = other
        with self.assertRaises(DataError):
            ws.set_position_features(did, CA, t, signature=res.signature)          # a row of LE1000
        for bad in (res.table.rename(columns={res.columns[0]: "GLR_FSW_L0"}),
                    res.table.rename(columns={res.columns[0]: "IMG_internal_mean"}),
                    res.table.drop(columns=["SRCROW"]), res.table[["SRCROW", "SITE"]],
                    pd.concat([res.table, res.table.iloc[:1]]), res.table.values):
            with self.assertRaises(DataError):
                ws.set_position_features(did, CA, bad, signature=res.signature)
        with self.assertRaises(DataError):
            ws.set_position_features(did, CA, res.table)                           # no signature
        with self.assertRaises(DataError):
            ws.set_position_features(did, CA, res.table, signature={"channels": CHANNELS})
        with self.assertRaises(DataError):
            self.store(refined=True)                                                # no refined set stored
        self.assertEqual(len(ws.position_feature_sets(did)), 0)


class StaleTest(_Approx):
    def assertStale(self, part):
        t = self.ws.position_features(self.did, CA)
        self.assertFalse(t, part)
        self.assertIsNone(t.table)
        self.assertIn(part, t.stale)
        self.assertIn("no longer hold", t.words)
        self.assertFalse(self.ws.position_feature_sets(self.did)["used"].iloc[0])
        return t

    def assertHolds(self):
        t = self.ws.position_features(self.did, CA)
        self.assertTrue(t, t.stale)
        self.assertIsNotNone(t.table)

    def test_placement_proof_offsets_roi_set(self):
        """Each change reads as none with its reason; the same state put back holds again."""
        ws, did = self.ws, self.did
        self.store()
        pl = ws.placement(did, CA)
        ws.set_placement(did, CA, Placement(pl.scale_x, pl.scale_y, 0.0, "none", pl.offset_x + 0.5, pl.offset_y))
        self.assertStale("the placement's offset x changed")
        self.assertIn("the placement score is not accepted now", ws.position_features(did, CA).stale)
        ws.set_placement(did, CA, pl)
        self.assertHolds()
        ws.set_placement_unit(did, CA, "mm")
        self.assertStale("csv unit is 1e+06 nm now, 1000 nm")
        ws.set_placement_unit(did, CA, "um")
        self.assertHolds()
        ws.set_site_offset(did, 1, (0.5, 0.0), carearea=CA)
        self.assertStale("own offset of site 1")
        ws.clear_site_offset(did, 1, carearea=CA)
        self.assertHolds()
        ws.set_site_offset(did, 101, (1.0, 1.0), carearea="LE1000")                 # another care area: no effect
        self.assertHolds()
        ws.clear_placement_proof(did, CA)
        t = self.assertStale("the placement score is not accepted now (D-51: none is kept for care area LE500)")
        ws.set_placement_proof(did, CA, _score(SITES))
        self.assertHolds()
        ws.set_roi_set(CA, _roiset(core=(-2.0, -2.0, 2.0, 2.0)))
        self.assertStale("the ROI set of care area LE500 changed")
        self.assertEqual(ws.roi_sets().set_index("carearea").loc[CA, "n_other_tables"], 1)
        ws.set_roi_set(CA, _roiset())
        self.assertHolds()
        ws.clear_roi_set(CA)
        self.assertStale("the ROI set of care area LE500 was cleared")
        ws.set_roi_set(CA, _roiset())
        self.assertHolds()
        back = ws.position_features(did, CA, channels=["internal"])
        self.assertIn("made on the channels internal, topo1, not internal", back.stale)
        self.assertIn("with the norm raw, not ref_sub", ws.position_features(did, CA, norm="ref_sub").stale)
        self.assertTrue(ws.position_features(did, CA, channels=CHANNELS, norm="raw"))
        kept = ws.position_features(did, CA, channels=["internal"], include_stale=True)
        self.assertIsNotNone(kept.table)                                             # shown, though stale
        print("\n[W8 position features] stale: %s" % t.words)

    def test_refined_points_they_were_read_at(self):
        ws, did = self.ws, self.did
        ws.set_refined(did, CA, _result(self.e, CA, SITES))
        ws.set_placement_proof(did, CA, _score(SITES), refined=True)
        res = _compute(ws, did, refined=True)
        self.assertGreater(int((res.centre == "refined").sum()), 0)
        got = self.store(res, refined=True)
        self.assertEqual(got.refined, ws.refined_points(did, CA).digest)
        ws.set_refined(did, CA, _result(self.e, CA, SITES, seed=99))
        self.assertStale("the refined points they were read at were stored again or cleared")
        ws.clear_refined(did, CA)
        self.assertStale("the refined points they were read at")

    def test_image_files(self):
        """An image of a channel read at a site read touched or gone: stale, named; another channel or a site not
        read: holds. A tree of its own."""
        d = tempfile.mkdtemp(prefix="semlab_posfeat_touch_")
        try:
            ws, did, data = _own_tree(self.root, self.e, d)
            ws.set_placement(did, CA, ws.placement(did, CA), unit_nm="um")
            ws.set_placement_proof(did, CA, _score([1, 2]))
            ws.set_roi_set(CA, _roiset())
            res = _compute(ws, did, sites=[1, 2])
            ws.set_position_features(did, CA, res.table, signature=res.signature)
            self.assertTrue(ws.position_features(did, CA))
            files = ws._site_files(None, dataset_id=did)

            def path(site, ch):
                return str(files.loc[(files["site"] == site) & (files["channel"] == ch), "path"].iloc[0])

            def touch(p):
                st = os.stat(p)
                os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns + 2 * 10 ** 9))
            touch(path(1, "topo2"))
            touch(path(3, "topo1"))
            self.assertTrue(ws.position_features(did, CA))
            touch(path(2, "topo1"))
            t = ws.position_features(did, CA)
            self.assertFalse(t)
            self.assertIn("the images they read changed: %s changed" % os.path.basename(path(2, "topo1")), t.stale)
            ws.set_position_features(did, CA, res.table, signature=res.signature)
            gone = path(1, "internal")
            os.rename(gone, gone + ".away")
            self.assertIn("gone", ws.position_features(did, CA).stale)
            os.rename(gone + ".away", gone)
            self.assertTrue(ws.position_features(did, CA))
            ws.close()
        finally:
            shutil.rmtree(d, ignore_errors=True)


class LoadTest(_Approx):
    def test_columns_on_the_group_of_their_positions(self):
        """The load carries the columns after the csv's own: the stored values at their rows (bit for bit), NaN at
        every other row and in LE1000; the groups' keys, rows and notes unchanged, the columns on the group of their
        positions; the facts and site_positions offer them; a stale table is not offered (said); another csv's key
        and table unchanged; the key comes back with the state."""
        ws, did, res = self.ws, self.did, self.res
        other = self.ids["LOT07_W02"]
        k_other = ws._sem_cache_key(other)[3]
        before = ws.load_sem(did)
        b500 = ws.load_sem_dataset(did, features="union", carearea=CA)
        f500 = ws.collection_facts(ws.one_csv_collection(did), carearea=CA)
        k0 = ws._sem_cache_key(did)[3]
        self.store()
        k1 = ws._sem_cache_key(did)[3]
        self.assertNotEqual(k1, k0)
        self.assertEqual(ws._sem_cache_key(other)[3], k_other)
        t = ws.load_sem(did)
        self.assertEqual(t.features, list(before.features) + list(res.columns))
        pd.testing.assert_frame_equal(t.df[list(before.df.columns)], before.df)
        rows = {int(x): i for i, x in enumerate(t.df["SRCROW"])}
        want = np.full((len(t.df), len(res.columns)), np.nan)
        idx = [rows[int(k)] for k in res.table["SRCROW"]]
        want[idx] = res.table[res.columns].to_numpy()
        self.assertTrue(np.array_equal(_bits(t.df[res.columns].to_numpy()), _bits(want)))
        self.assertTrue(np.isnan(t.df.loc[t.df["CAREAREA"] == "LE1000", res.columns].to_numpy()).all())
        a500 = ws.load_sem_dataset(did, features="union", carearea=CA)
        self.assertEqual(a500.features, list(b500.features) + list(res.columns))
        ga, gb = location_groups(a500.df, a500.features), location_groups(b500.df, b500.features)
        self.assertEqual([(g.key, g.n_rows, g.notes) for g in ga], [(g.key, g.n_rows, g.notes) for g in gb])
        hosts = [g for g in ga if any(c in g.features for c in res.columns)]
        self.assertTrue(hosts)
        for g in hosts:
            self.assertEqual([f for f in g.features if not is_rider(f)], next(h.features for h in gb if h.key == g.key))
        self.assertNotIn(res.columns[0], ws.load_sem_dataset(did, features="union", carearea="LE1000").features)
        f2 = ws.collection_facts(ws.one_csv_collection(did), carearea=CA)
        self.assertEqual([g.key for g in f2.groups], [g.key for g in f500.groups])
        pos = ws.site_positions(did, 2, carearea=CA, features=[res.columns[0]])
        got = dict(zip(pos["SRCROW"], pos[res.columns[0]]))
        mine = res.table[res.table["SITE"] == 2]
        self.assertTrue(np.array_equal(_bits([got[k] for k in mine["SRCROW"]]), _bits(mine[res.columns[0]])))
        # stale: not offered, said; back: offered again under the same key
        ws.set_site_offset(did, 3, (0.5, 0.5), carearea=CA)
        t = ws.load_sem(did)
        self.assertNotIn(res.columns[0], t.features)
        said = [w for w in t.warnings if "Image features at the positions of care area LE500 are not offered" in w]
        self.assertEqual(len(said), 1, t.warnings)
        self.assertIn("own offset of site 3", said[0])
        ws.clear_site_offset(did, 3, carearea=CA)
        self.assertEqual(ws._sem_cache_key(did)[3], k1)
        self.assertIn(res.columns[0], ws.load_sem(did).features)
        ws.clear_position_features(did, CA)
        self.assertEqual(ws._sem_cache_key(did)[3], k0)
        pd.testing.assert_frame_equal(ws.load_sem(did).df, before.df)
        print("\n[W8 position features] load: %d columns joined at %d rows, NaN at %d others; %d groups kept their "
              "keys; stale said: %r" % (len(res.columns), len(idx), len(t.df) - len(idx), len(ga), said[0][:100]))

    def test_with_the_moves(self):
        """With IMG_DX / IMG_DY of an accepted proof: both, the moves first."""
        ws, did = self.ws, self.did
        ws.set_refined(did, CA, _result(self.e, CA, SITES))
        ws.set_placement_proof(did, CA, _score(SITES))
        self.store()
        t = ws.load_sem(did)
        self.assertEqual(t.features[-len(self.res.columns) - 2:], list(MOVE_FEATURES) + list(self.res.columns))
        self.assertGreater(int(np.isfinite(t.df[IMG_DX]).sum()), 0)


class UnitTest(_Approx):
    def test_unit_beside_the_placement(self):
        """placement() gives the matrix and unit_nm in one call; a scale candidate's placement carries its unit; a
        two-point fit (no unit) keeps the stored one; set_placement_unit changes the unit alone (nothing goes
        stale); placements() lists it."""
        ws, did = self.ws, self.did
        p = ws.placement(did, CA)
        self.assertEqual((p.unit_nm, p.unit), (1000.0, "um"))
        self.assertEqual(p.matrix().tolist(), [[1000.0, 0.0], [0.0, -1000.0]])
        prop = scale_candidates(np.array([[0.0, 0.0], [0.024, 0.032], [0.048, 0.0]]), (448, 448), unit="mm")
        self.assertTrue(all(c.placement.unit_nm == NM_PER_UNIT[c.unit] for c in prop.candidates + prop.dropped))
        fit = fit_two_points(np.array([[0.0, 0.0], [0.024, 0.0]]), np.array([[10.0, 10.0], [34.0, 10.0]]),
                             (448, 448), (0.0, 0.0))
        self.assertIsNone(fit.unit_nm)
        kept = ws.set_placement(did, CA, Placement(p.scale_x, p.scale_y, 0.0, "none", p.offset_x, p.offset_y))
        self.assertEqual(kept.unit_nm, 1000.0)                                   # kept from the one stored
        self.assertTrue(ws.placement_accepted(did, CA))
        self.assertEqual(ws.set_placement_unit(did, CA, 1e6).unit, "mm")
        self.assertTrue(ws.placement_accepted(did, CA))                            # the unit alone: not stale
        self.assertEqual(ws.placements(did).set_index("carearea").loc[CA, "unit_nm"], 1e6)
        with self.assertRaises(DataError):
            ws.set_placement_unit(did, CA, "inch")
        with self.assertRaises(DataError):
            ws.set_placement(did, CA, p, unit_nm=-1)
        self.assertEqual(Placement.from_dict(p.to_dict()), p)


class OldWorkspaceTest(unittest.TestCase):
    def test_schema_12_opens(self):
        """A schema 12 workspace (no roi_set, no position_feature, placement without unit_nm) opens: the tables are
        made, the column added (NULL), the placement kept."""
        d = tempfile.mkdtemp(prefix="semlab_posfeat_old_")
        try:
            root = os.path.join(d, "ws")
            Workspace(root).close()
            con = sqlite3.connect(os.path.join(root, "semlab.sqlite"))
            con.execute("PRAGMA foreign_keys=OFF")
            con.execute("DROP TABLE roi_set")
            con.execute("DROP TABLE position_feature")
            con.execute("DROP TABLE placement")
            con.execute(S.PLACEMENT_TABLE.replace(", unit_nm REAL", ""))
            con.execute("INSERT INTO placement(dataset_id, carearea, scale_x, scale_y, set_at) VALUES (7, 'LE500', 1000, "
                        "1000, 'then')")
            con.execute("UPDATE meta SET value = '12' WHERE key = 'schema_version'")
            con.commit()
            con.close()
            ws = Workspace(root)
            self.assertEqual(ws._one("SELECT value FROM meta WHERE key = 'schema_version'")[0], "17")
            self.assertEqual(ws._query("SELECT scale_x, unit_nm, set_at FROM placement"), [(1000.0, None, "then")])
            self.assertEqual((len(ws.roi_sets()), len(ws.position_feature_sets())), (0, 0))
            self.assertEqual(list(ws.placements().columns)[-1], "unit_nm")
            ws.close()
        finally:
            shutil.rmtree(d, ignore_errors=True)


def _names(n_ch=5):
    """115 position feature names: 5 channels x (4 ROIs x 5 statistics + 3 differences)."""
    chans = ["internal", "topo1", "topo2", "topo3", "sumExternal"][:n_ch]
    out = []
    for ch in chans:
        for roi in ("core", "ring", "edge", "bg"):
            out += ["IMG_%s_%s_%s" % (ch, roi, s) for s in ("mean", "std", "median", "p10", "p90")]
        out += ["IMG_%s_%s_minus_bg" % (ch, roi) for roi in ("core", "ring", "edge")]
    return chans, out


class SpeedTest(unittest.TestCase):
    """qa's `real` preset, LOT01_W02: 115 features at the 600 grid positions of 8 sites (4,800 rows) in LE500, then
    of 25 sites in both care areas (30,000 rows): stored, read back bit for bit, joined into a load. Times: the store
    (the site book read cold), the read (cold: the first; warm: the worst of 5), load_sem (cold: the first after the
    store; warm) and load_sem_dataset (union, LE500: the facts built cold, then warm)."""

    @classmethod
    def setUpClass(cls):
        root, _truth = synth.fixture_tree("real")
        cls.dir = tempfile.mkdtemp(prefix="semlab_posfeat_speed_")
        cls.ws = Workspace(os.path.join(cls.dir, "ws"))
        cls.ws.scan_source(cls.ws.add_source(os.path.join(root, "sem")))
        cls.did = int(cls.ws.sem_datasets().set_index("name").loc["LOT01_W02", "id"])
        cls.ws.summarise_sem(cls.did)
        cls.chans, cls.cols = _names()
        cls.rows = {}
        for ca in ("LE500", "LE1000"):
            cls.ws.set_placement(cls.did, ca, Placement(1000.0, 1000.0, 0.0, "none", 0.0, 0.0), unit_nm="um")
            cls.ws.set_placement_proof(cls.did, ca, {"check": "GLR_FSW_L0", "channel": "internal", "r": 0.8,
                                                     "chance": 0.25, "n": 300, "roi_half_px": 3, "norm": "site",
                                                     "sites": [1, 2, 3]})
            cls.ws.set_roi_set(ca, {"version": 1, "carearea": ca, "patch_nm": [40.0, 40.0], "rois": [
                {"name": n, "x0": -5.0 + 2 * i, "y0": -5.0, "x1": -4.0 + 2 * i, "y1": 5.0}
                for i, n in enumerate(("core", "ring", "edge", "bg"))], "reference": "bg", "pairs": []})
            for site in range(1, 26):
                pos = cls.ws.site_positions(cls.did, site, carearea=ca)
                cls.rows[(ca, site)] = pos.loc[pos["group"] == pos.attrs["groups"][0][0], "SRCROW"].to_numpy()

    @classmethod
    def tearDownClass(cls):
        cls.ws.close()
        shutil.rmtree(cls.dir, ignore_errors=True)

    def table(self, ca, sites, seed):
        keys = np.concatenate([self.rows[(ca, s)] for s in sites])
        site = np.concatenate([np.full(len(self.rows[(ca, s)]), s) for s in sites])
        rng = np.random.RandomState(seed)
        v = rng.normal(100, 20, (len(keys), len(self.cols)))
        v[rng.uniform(0, 1, v.shape) < 0.01] = np.nan                          # some cells not read
        t = pd.DataFrame(v, columns=self.cols)
        t.insert(0, "SITE", site)
        t.insert(0, "SRCROW", keys)
        sig = {"version": "1", "roiset_digest": self.ws.roi_set_record(ca).digest, "channels": self.chans,
               "norm": "raw", "refined_only": False, "matrix": [[1000.0, 0.0], [0.0, -1000.0]], "unit_nm": 1000.0}
        return t, sig

    def run_case(self, cases):
        ws, did = self.ws, self.did
        for ca in ("LE500", "LE1000"):
            ws.clear_position_features(did, ca)
        tabs = []
        t0 = time.perf_counter()
        for ca, sites, seed in cases:
            t, sig = self.table(ca, sites, seed)
            ws.set_position_features(did, ca, t, signature=sig, made_by="speed")
            tabs.append((ca, t))
        store = time.perf_counter() - t0
        t0 = time.perf_counter()
        back = [ws.position_features(did, ca) for ca, _t in tabs]
        read_cold = time.perf_counter() - t0
        for (ca, t), b in zip(tabs, back):
            self.assertTrue(np.array_equal(_bits(b.table[self.cols].to_numpy()), _bits(t[self.cols].to_numpy())))
            self.assertTrue(np.array_equal(b.table["SRCROW"].to_numpy(), t["SRCROW"].to_numpy()))
        t0 = time.perf_counter()
        loaded = ws.load_sem(did)
        load_cold = time.perf_counter() - t0
        n = sum(len(t) for _ca, t in tabs)
        self.assertEqual(int(np.isfinite(loaded.df[self.cols[0]]).sum()),
                         sum(int(np.isfinite(t[self.cols[0]]).sum()) for _ca, t in tabs))
        rows = {int(x): i for i, x in enumerate(loaded.df["SRCROW"])}
        for ca, t in tabs:
            idx = [rows[int(k)] for k in t["SRCROW"]]
            self.assertTrue(np.array_equal(_bits(loaded.df[self.cols].to_numpy()[idx]),
                                           _bits(t[self.cols].to_numpy())))
        t0 = time.perf_counter()
        ds = ws.load_sem_dataset(did, features="union", carearea="LE500")
        facts_cold = time.perf_counter() - t0
        self.assertEqual(ds.features[-len(self.cols):], self.cols)
        base = [quiet_baseline()]
        read_w, load_w, ds_w = [], [], []
        for _ in range(5):
            t0 = time.perf_counter()
            for ca, _t in tabs:
                ws.position_features(did, ca)
            read_w.append(time.perf_counter() - t0)
            t0 = time.perf_counter()
            ws.load_sem(did)
            load_w.append(time.perf_counter() - t0)
            t0 = time.perf_counter()
            ws.load_sem_dataset(did, features="union", carearea="LE500")
            ds_w.append(time.perf_counter() - t0)
        base.append(quiet_baseline())
        fresh = Workspace(ws.root)                         # another process's first calls: no connection, no book
        try:
            t0 = time.perf_counter()
            for ca, _t in tabs:
                fresh.position_features(did, ca)
            f_read = time.perf_counter() - t0
            t0 = time.perf_counter()
            fresh.load_sem_dataset(did, features="union", carearea="LE500")
            f_ds = time.perf_counter() - t0
        finally:
            fresh.close()
        print("\n[W8 position features speed] %d features x %d rows (%d tables): store %.3f s; read cold %.3f s, warm "
              "%.3f s; load_sem cold %.3f s, warm %.3f s; load_sem_dataset (LE500, union) cold %.3f s (facts built), "
              "warm %.3f s; a workspace opened again: read %.3f s, load_sem_dataset %.3f s"
              % (len(self.cols), n, len(tabs), store, read_cold, max(read_w), load_cold, max(load_w), facts_cold,
                 max(ds_w), f_read, f_ds))
        return n, max(read_w), max(load_w), max(ds_w), base

    def test_a_4800_rows(self):
        n, read_w, _load_w, _ds_w, base = self.run_case([("LE500", list(range(1, 9)), 1)])
        self.assertEqual((n, len(self.cols)), (4800, 115))
        check_budget(self, read_w, 0.1, "[W8 position features] 115 x 4,800 read from the store, warm", base)

    def test_b_30000_rows(self):
        n, read_w, _load_w, _ds_w, base = self.run_case([("LE500", list(range(1, 26)), 2),
                                                         ("LE1000", list(range(1, 26)), 3)])
        self.assertEqual(n, 30000)
        check_budget(self, read_w, 0.4, "[W8 position features] 115 x 30,000 read from the store, warm", base)


if __name__ == "__main__":
    unittest.main()
