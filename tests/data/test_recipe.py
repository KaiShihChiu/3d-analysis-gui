"""W11-data-recipe (decision D-58, brief docs/briefs/W11-image-recipe.md): the fingerprint every kept image feature
table carries (`Workspace.fingerprint_now`, `fingerprint_differences`), the named recipes per care area (`keep_recipe`,
`recipes`, `rename_recipe`, `delete_recipe`, `register_digest_use`), a recipe put on a csv in pieces (`recipe_fits`,
`apply_recipe`, `recipe_holds`), the per-site gate (`set_site_gates`, `site_gates`, `missing_image_gates`: a die that fails
is skipped, not the wafer) and what a model needs at prediction (`features_ready`, `fingerprint_agreement`).

Fixture: qa's `fsw_recipe` preset (tools.synth through `synth.fixture_tree`, truth key `fsw_recipe`): LOT11_W01..W08, care
area LE500, 4 sites of 600 lines each, images 1381 x 831 (LOT11_W05: 1441 x 881, case d), LOT11_W01 site 2 without
Topography3 (case e). The refinement is made from the truth (the points where the csv has them), the feature tables are
made of plain numbers: semlab.data does not import semlab.ml, and what is tested is what the store keeps and says."""
import copy
import dataclasses
import os
import shutil
import sqlite3
import tempfile
import time
import unittest

import numpy as np
import pandas as pd

from semlab.data import (DataError, Placement, Workspace, WorkspaceError, fingerprint_differences, fingerprint_digest,
                         fingerprint_text, roiset_digest)
from semlab.data import store as S
from tests.data import synth
from tests.data.test_lines_points import _direction
from tests.data.test_proof import _score

load_tests = synth.prefetching("fsw_recipe")       # the trees below are written by child processes at once

CA = "LE500"
_REFINED = {}      # (tree, csv, sites, job arguments) -> the job's result: see real_refine
SITES = [1, 2, 3, 4]
NAMES = ["LOT11_W0%d" % i for i in range(1, 9)]
RX = (40, 30, 1300, 790)
RY = (200, 30, 1100, 790)
SIZE = (1381, 831)
BASE = dict(point="peak", strip_half=4.0, min_match=0.5, min_amp=0.1, centre_level=0.5, smooth_px=1.5, x_pitch=None,
            polarity_x="dark", polarity_y="bright")


def _roiset(core=(-3.0, -3.0, 3.0, 3.0), pairs=(("core", "bg"),), reference="bg", ring=(5.0, -3.0, 9.0, 3.0)):
    """An ROI set as builder-ml's RoiSet.to_dict() gives it (a plain mapping)."""
    return {"version": 1, "carearea": CA, "patch_nm": [24.0, 32.0],
            "rois": [dict(name="core", x0=core[0], y0=core[1], x1=core[2], y1=core[3]),
                     dict(name="ring", x0=ring[0], y0=ring[1], x1=ring[2], y1=ring[3]),
                     dict(name="bg", x0=-11.0, y0=-15.0, x1=-7.0, y1=-11.0)],
            "reference": reference, "pairs": [list(p) for p in pairs]}


def _refine_result(e, kind="lines", channel="internal", args=None, **kw):
    """A refinement of the csv's sites in builder-ml's shape (a mapping), made from the truth: every position found at the
    csv's own pixel (the moves are zero: the kept settings are what is tested, not the points)."""
    a = dict(BASE, **kw)
    rs, ps = [], []
    for s in SITES:
        se = e["sites"][str(s)]
        keys = np.array(se["srcrow"], dtype=np.int64)
        px = np.array(se["csv_px"], dtype=np.float64)
        n = len(keys)
        rs.append(dict(site=s, keys=keys, refined_px=px, move_px=np.zeros((n, 2)), move_units=np.zeros((n, 2)),
                       match=np.full(n, 0.9), found=np.ones(n, dtype=bool)))
        ps.append(dict(site=s, peak_px=px, centre_px=px, kind=np.zeros(n, dtype=np.int64), amp=np.full(n, 1.0)))
    res = dict(channel=channel, best_point=(12.0, 20.0), summary="4 sites", rounds=1, settle_px=[0.1],
               origin=(12.0, 20.0), centre=(12.0, 20.0), n_used=100, sites=rs)
    if kind == "lines":
        res["lines"] = dict(points=ps, mean_lines=[], point=a["point"], centre_by="mean", strip_half=a["strip_half"],
                            kinds=1, gap_mean=0.0, gap_sd=0.1, gap_by_kind={}, sentence="a lines sentence",
                            min_match=a["min_match"], min_amp=a["min_amp"], centre_level=a["centre_level"],
                            smooth_px=a["smooth_px"], x_pitch=a["x_pitch"], polarity_x=a["polarity_x"],
                            polarity_y=a["polarity_y"])
        res["args"] = dict(window=0.3, rounds=3, centre_by="mean", strip_half=a["strip_half"]) if args is None else args
    elif args is not None:
        res["args"] = args
    return res


class _Recipe(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root, cls.p = synth.fixture_tree("fsw_recipe")
        cls.p = cls.p["fsw_recipe"]
        cls.dir = tempfile.mkdtemp(prefix="semlab_recipe_")
        cls.ws = Workspace(os.path.join(cls.dir, "ws"))
        cls.ws.scan_source(cls.ws.add_source(os.path.join(cls.root, "fsw_recipe")))
        ds = cls.ws.sem_datasets()
        ids = dict(zip(ds["name"], (int(x) for x in ds["id"])))
        cls.ids = {n: ids[n] for n in NAMES}
        for i in cls.ids.values():
            cls.ws.summarise_sem(i)

    @classmethod
    def tearDownClass(cls):
        cls.ws.close()
        shutil.rmtree(cls.dir, ignore_errors=True)

    def setUp(self):
        for n in NAMES:
            self.wipe(n)
        for r in list(self.ws.recipes()["name"]):
            self.ws.delete_recipe(r)
        for row in self.ws.digest_uses().itertuples():
            self.ws.unregister_digest_use(row.digest, row.used_by)

    # ---------------------------------------------------------------- one csv, made the way a batch job leaves it
    def wipe(self, name):
        ws, did = self.ws, self.ids[name]
        ws.clear_position_features(did, CA)
        ws.clear_site_gates(did, CA)
        ws.clear_refined(did, CA)
        ws.clear_rois(did, CA)
        ws.clear_direction(did, CA)
        ws.clear_placement_proof(did, CA)

    def prepare(self, name, roiset=None, rois=(RX, RY), image_size=None, kind="lines", channel="internal", args=None,
                chans=("internal",), norm="raw", check="GLR_FSW_L0", offset=None, flip=None, site_offsets=None,
                direction=False, r=0.812, gates=None, unit_mult=1.0, features=True, result=None, typed=None, **refine):
        """Placement, proof, ROI set, placing ROIs, refinement and (features=True) the kept feature table of csv `name`."""
        ws, did, e = self.ws, self.ids[name], self.p["csv"][name]
        self.wipe(name)
        ce = e["careareas"][CA]["placement"]
        off = ce["offset_px"] if offset is None else offset
        unit = {"um": 1e3, "mm": 1e6}[e["unit"]] * unit_mult
        ws.set_placement(did, CA, Placement(ce["px_per_unit"], ce["px_per_unit"], ce["turn_deg"],
                                            ce["flip"] if flip is None else flip, off[0], off[1]), unit_nm=unit)
        for s in SITES:
            ws.clear_site_offset(did, s, carearea=CA)
        for s, o in (site_offsets or {}).items():
            ws.set_site_offset(did, s, o, carearea=CA)
        if direction:
            ws.set_direction(did, CA, _direction())
        ws.set_placement_proof(did, CA, _score(SITES, check=check, r=r))
        rs = roiset or _roiset()
        ws.set_roi_set(CA, rs)
        if kind == "lines" and rois is not None:
            ws.set_rois(did, CA, rois[0], rois[1], image_size=image_size or tuple(e["image_size"]))
        ws.set_refined(did, CA, result if result is not None else _refine_result(e, kind, channel, args, **refine),
                       made_by="test", typed=typed)
        if gates is not None:
            ws.set_site_gates(did, CA, gates, made_by="test")
        if features:
            return self.store(name, rs, chans, norm)
        return None

    def real_refine(self, name, sites=("1", "2"), **kw):
        """builder-ml's own `RefineResult` of csv `name` (the batch job of `semlab.ml.csvjob`, run on the preset's images
        of `sites`, about 0.4 s a site), with `kw` the job's arguments (strip_half, window, x_pitch, ...). Skips the test
        when semlab.ml or Pillow is not there. The job is run once for the same csv, sites and arguments a process (it reads
        the preset's images only, 1.4 s a run; the suite asked for the same run 6 times) and each caller gets its own copy."""
        key = (self.root, name, tuple(sites), tuple(sorted(kw.items())))
        if key not in _REFINED:
            _REFINED[key] = self._real_refine(name, sites, **kw)
        return copy.deepcopy(_REFINED[key])

    def _real_refine(self, name, sites, **kw):
        try:
            from PIL import Image
            from semlab.data import placement as P
            from semlab.ml import CsvJob, CsvSite, csvjob as cj, profiles as pf
            from semlab.ml.posfeat import RoiBox, RoiSet
            from tools.synth import images as simg
        except Exception as e:                       # noqa: BLE001 - a sibling not written yet may raise anything
            raise unittest.SkipTest("needs semlab.ml, Pillow and tools.synth: %s" % e)
        e = self.p["csv"][name]
        df = pd.read_csv(os.path.join(self.root, *e["path"].split("/")))
        folder = os.path.join(self.root, *e["image_folder"].split("/"))
        cs = []
        for s in sites:
            se = e["sites"][s]
            src = np.array(se["srcrow"])
            d = df.iloc[src]
            frame = pd.DataFrame({"WAFERXREL": d["WAFERXREL"].to_numpy(float), "WAFERYREL": d["WAFERYREL"].to_numpy(float),
                                  "ROW": np.array(se["row"]), "COL": np.array(se["col"])})
            with Image.open(os.path.join(folder, simg.image_name("internal", int(s)))) as im:
                img = np.asarray(im).astype(np.float64)[:-simg.DATA_BAR_ROWS].astype(np.float32)
            cs.append(CsvSite(int(s), frame, src, d["GLR_FSW_L0"].to_numpy(float), img, {"Internal": img}))
        roiset = RoiSet(CA, (60.0, 60.0), (RoiBox("strip3", -4.5, -1.5, 4.5, 1.5), RoiBox("dn", -4.5, -11.5, 4.5, -8.5)),
                        "", (("strip3", "dn"),))
        job = CsvJob(name, CA, cs, tuple(e["image_size"]), pf.arithmetic_of(P), 1e3 if e["unit"] == "um" else 1e6,
                     "GLR_FSW_L0", roiset, ["Internal"], "Internal", roi_x=(0, 0, 1293, 825), roi_y=(80, 0, 1200, 825),
                     pixel_sizes=[1.0], expect_size=SIZE, **kw)
        res = cj.apply_to_csv(job)
        self.assertEqual(res.state, "done", (kw, res.reason))
        return res.refined

    def columns(self, rs, chans):
        names = [r["name"] for r in rs["rois"]]
        cols = ["IMG_%s_%s_mean" % (ch, n) for ch in chans for n in names]
        cols += ["IMG_%s_%s_minus_%s" % (ch, a, b) for ch in chans for a, b in rs.get("pairs", [])]
        return cols

    def table(self, name, cols):
        ws, did = self.ws, self.ids[name]
        parts = []
        for s in SITES:
            pos = ws.site_positions(did, s, carearea=CA)
            src = pos["SRCROW"].to_numpy(dtype=np.int64)
            df = pd.DataFrame({"SRCROW": src, "SITE": np.full(len(src), s, dtype=np.int64)})
            for k, c in enumerate(cols):
                df[c] = 100.0 + 0.01 * src + 7.0 * k + s
            parts.append(df)
        return pd.concat(parts, ignore_index=True)

    def store(self, name, rs, chans=("internal",), norm="raw"):
        ws, did = self.ws, self.ids[name]
        pl = ws.placement(did, CA)
        cols = self.columns(rs, chans)
        sig = {"roiset_digest": roiset_digest(rs), "channels": list(chans), "norm": norm,
               "reference": rs.get("reference", "") if norm in ("ref_sub", "ref_scale") else "", "refined_only": True,
               "matrix": pl.matrix().tolist(), "unit_nm": pl.unit_nm}
        return ws.set_position_features(did, CA, self.table(name, cols), signature=sig, refined=True, made_by="test")

    def fp(self, name):
        return self.ws.fingerprint_now(self.ids[name], CA)


class FingerprintTest(_Recipe):
    def test_the_fixture_and_the_pixel_size(self):
        """R-21/R-68: 8 csv, 4 sites of 600 lines in LE500; the pixel size is 1 nm on every csv (um and mm units alike)."""
        self.assertEqual(sorted(self.ids), NAMES)
        for n in NAMES:
            e = self.p["csv"][n]
            self.assertEqual(e["n_rows"], 2400)
            self.assertEqual(len(self.ws.site_positions(self.ids[n], 1, carearea=CA)), 600)
        units = {self.p["csv"][n]["unit"] for n in NAMES}
        self.assertEqual(units, {"um", "mm"})
        for n in ("LOT11_W01", "LOT11_W07"):          # W07 is mm
            self.prepare(n, features=False)
            self.assertEqual(self.fp(n).fingerprint["placing"]["pixel_nm"], 1.0, n)

    def test_same_settings_by_hand_on_two_csv_are_one_digest(self):
        """The same settings on two csv (one um, one mm; each its own offset, site offsets, proof, direction): one
        canonical text, one digest; every table carries it and was made under the settings now."""
        a = self.prepare("LOT11_W01")
        b = self.prepare("LOT11_W07", offset=(-30, 12), site_offsets={2: (3.0, -2.0)}, direction=True, r=0.7)
        fa, fb = self.fp("LOT11_W01"), self.fp("LOT11_W07")
        self.assertEqual(len(fa.digest), 16)
        self.assertEqual(fa.digest, fb.digest)
        self.assertEqual(fingerprint_text(fa.fingerprint), fingerprint_text(fb.fingerprint))
        self.assertEqual((a.fingerprint_digest, b.fingerprint_digest), (fa.digest, fb.digest))
        self.assertEqual(a.fingerprint, fa.fingerprint)
        self.assertTrue(fa.made_under_these and fb.made_under_these)
        self.assertEqual(fa.differences, [])
        self.assertEqual(set(self.ws.position_feature_sets()["fingerprint"]), {fa.digest})
        fp = fa.fingerprint
        self.assertEqual((fp["carearea"], fp["structure"], fp["channel"]), (CA, "lines", "internal"))
        self.assertEqual(fp["placing"], {"roi_x": list(RX), "roi_y": list(RY), "image_size": list(SIZE),
                                         "polarity_x": "dark", "polarity_y": "bright", "check": "GLR_FSW_L0",
                                         "pixel_nm": 1})
        self.assertEqual(fp["refine"]["point"], "peak")
        self.assertEqual((fp["refine"]["strip_half"], fp["refine"]["min_amp"], fp["refine"]["x_pitch"]), (4, 0.1, None))
        self.assertEqual(fp["features"]["channels"], ["internal"])
        self.assertEqual(fp["features"]["pairs"], [["core", "bg"]])
        self.assertEqual(sorted(fp["features"]["rois"]), ["bg", "core", "ring"])

    def test_the_csvs_own_things_do_not_change_it(self):
        """Offset, direction, flip, a site's own offset, the proof's score and its time, and the image files' stamps are
        each csv's own: none is in the fingerprint."""
        self.prepare("LOT11_W01")
        base = self.fp("LOT11_W01").digest
        for kw in (dict(offset=(55.0, -20.0)), dict(flip="y"), dict(site_offsets={1: (1.5, 2.5), 3: (-2.0, 4.0)}),
                   dict(direction=True), dict(r=0.55)):
            self.prepare("LOT11_W01", **kw)
            self.assertEqual(self.fp("LOT11_W01").digest, base, str(kw))

    def test_each_single_change_is_another_digest_and_the_words_name_it(self):
        """One setting changed at a time, everything else the same: another digest, and `fingerprint_differences` says
        which (field by field, the first csv's settings 'there', the other's 'here')."""
        self.prepare("LOT11_W01")
        base = self.fp("LOT11_W01")
        changes = [
            ("x ROI", dict(rois=((60, 30, 1300, 790), RY)), "the x projection ROI is (40, 30, 1300, 790) there and (60, 30, 1300, 790) here"),
            ("y ROI", dict(rois=(RX, (200, 30, 1100, 700))), "the y projection ROI"),
            ("image size", dict(image_size=(1400, 850)), "the image size the placing ROIs were drawn on is 1381 x 831 there and 1400 x 850 here"),
            ("polarity x", dict(polarity_x="bright"), "the x polarity is dark there and bright here"),
            ("polarity y", dict(polarity_y="dark"), "the y polarity is bright there and dark here"),
            ("point", dict(point="centre"), "the point in use is the peak top there and the geometric centre here"),
            ("strip", dict(strip_half=6.0), "the strip half width is 4 px there and 6 px here"),
            ("match", dict(min_match=0.6), "the least match is 0.5 there and 0.6 here"),
            ("height", dict(min_amp=0.2), "the least height is 0.1 there and 0.2 here"),
            ("level", dict(centre_level=0.4), "the centre level is 0.5 there and 0.4 here"),
            ("smooth", dict(smooth_px=2.5), "the smoothing is 1.5 px there and 2.5 px here"),
            ("pitch", dict(x_pitch=59.0), "the x pitch is automatic there and 59 px here"),
            ("channel", dict(channel="topo1"), "the refined channel is internal there and topo1 here"),
            ("check", dict(check="GLR_BSW_L0"), "the check feature is GLR_FSW_L0 there and GLR_BSW_L0 here"),
            ("pixel", dict(unit_mult=2.0), "the pixel size is 1 nm there and 2 nm here"),
            ("roi size", dict(roiset=_roiset(core=(-3.0, -3.0, 6.0, 9.0))), "the ROI 'core' is 6 x 6 nm there and 9 x 12 nm here"),
            ("roi place", dict(roiset=_roiset(core=(-2.0, -3.0, 4.0, 3.0))), "the ROI 'core' (6 x 6 nm) lies at"),
            ("pairs", dict(roiset=_roiset(pairs=(("core", "bg"), ("ring", "core")))), "the difference and ratio of ring and core is made here only"),
            ("reference", dict(roiset=_roiset(reference="ring"), norm="ref_sub"), "the norm is raw there and ref_sub here"),
            ("norm", dict(norm="ref_sub"), "the norm is raw there and ref_sub here"),
            ("channels", dict(chans=("internal", "topo1")), "the set of channels read is internal there and internal, topo1 here"),
        ]
        seen = {base.digest: "base"}
        for label, kw, words in changes:
            self.prepare("LOT11_W02", **kw)
            now = self.fp("LOT11_W02")
            self.assertNotIn(now.digest, seen, "%s gives the digest of %s" % (label, seen.get(now.digest)))
            seen[now.digest] = label
            d = fingerprint_differences(base.fingerprint, now.fingerprint)
            self.assertTrue(any(words in x for x in d), "%s: %s" % (label, d))
        self.prepare("LOT11_W02", roiset=_roiset(reference="ring"), norm="ref_sub")
        d = fingerprint_differences(base.fingerprint, self.fp("LOT11_W02").fingerprint)
        self.assertTrue(any("the reference ROI is none there and ring here" in x for x in d), d)

    def test_lines_arguments_each_single_change_is_another_digest(self):
        """W11-data-lines-args (E-584): the refinement of the kind lines is builder-ml's real job result (`refine`'s
        `RefineResult.args`, `LinesResult.polarity_x/_y/x_pitch`) stored by the store; each argument changed alone gives
        another digest and `fingerprint_differences` names it; the fingerprint's `refine.args` is not empty."""
        self.prepare("LOT11_W01", features=False, result=self.real_refine("LOT11_W01"))
        base = self.fp("LOT11_W01")
        fp = base.fingerprint
        self.assertEqual(fp["refine"]["args"], {"window": 0.4, "rounds": 3, "centre_by": "mean"})
        self.assertEqual((fp["placing"]["polarity_x"], fp["placing"]["polarity_y"], fp["refine"]["x_pitch"]),
                         ("dark", "bright", None))
        for k in ("n_under_match", "n_under_height"):      # results of the job, not settings
            self.assertNotIn(k, fp["refine"])
            self.assertNotIn(k, fp["refine"]["args"])
        changes = [
            ("strip half", dict(strip_half=6.0), "the strip half width is 4 px there and 6 px here"),
            ("window", dict(window=0.3), "the refining argument window is 0.4 there and 0.3 here"),
            ("rounds", dict(rounds=2), "the refining argument rounds is 3 there and 2 here"),
            ("centre by", dict(centre_by="own"), "the refining argument centre_by is mean there and own here"),
            ("match", dict(min_match=0.6), "the least match is 0.5 there and 0.6 here"),
            ("height", dict(min_amp=0.2), "the least height is 0.3 there and 0.2 here"),
            ("level", dict(centre_level=0.3), "the centre level is 0.15 there and 0.3 here"),
            ("smooth", dict(smooth_px=2.0), "the smoothing is 0 px there and 2 px here"),
            ("pitch typed", dict(x_pitch=59.0), "the x pitch is automatic there and 59 px here"),
            ("polarity x", dict(polarity_x="bright"), "the x polarity is dark there and bright here"),
            ("polarity y", dict(polarity_y="dark"), "the y polarity is bright there and dark here"),
            ("point", dict(point="centre"), "the point in use is the peak top there and the geometric centre here"),
        ]
        seen = {base.digest: "base"}
        for label, kw, words in changes:
            if label.startswith("polarity"):         # the job refuses a csv read the wrong way round: the result as it is
                r = self.real_refine("LOT11_W02")    # given back with the polarity the job was said to have run with
                r = dataclasses.replace(r, lines=dataclasses.replace(r.lines, **kw))
            else:
                r = self.real_refine("LOT11_W02", **kw)
            self.prepare("LOT11_W02", features=False, result=r)
            now = self.fp("LOT11_W02")
            self.assertNotIn(now.digest, seen, "%s gives the digest of %s" % (label, seen.get(now.digest)))
            seen[now.digest] = label
            d = fingerprint_differences(base.fingerprint, now.fingerprint)
            self.assertTrue(any(words in x for x in d), "%s: %s" % (label, d))
        # the same arguments on another csv (another size of file, unit, offset): one digest, a result is not a setting
        self.prepare("LOT11_W02", features=False, result=self.real_refine("LOT11_W02"))
        same = self.fp("LOT11_W02")
        self.assertEqual(same.digest, base.digest)
        print("\n[W11 lines args] %d settings changed alone, %d digests; args %s" % (len(changes), len(seen), fp["refine"]["args"]))

    def test_a_found_pitch_is_not_the_same_value_typed(self):
        """The pitch the job found is a result (the store keeps None: builder-ui stores None for "found"); the same
        value typed is a setting. Two csv with the found pitch share a digest whatever it was found to be; typed is another;
        the number under the n_under_* counts changes nothing."""
        r = self.real_refine("LOT11_W01")
        self.assertIsNone(r.lines.x_pitch)
        self.prepare("LOT11_W01", features=False, result=r)
        found = self.fp("LOT11_W01")
        self.assertIsNone(found.fingerprint["refine"]["x_pitch"])
        typed = self.real_refine("LOT11_W01", x_pitch=59.0)
        self.assertEqual(typed.lines.x_pitch, 59.0)
        self.prepare("LOT11_W02", features=False, result=typed)
        t = self.fp("LOT11_W02")
        self.assertEqual(t.fingerprint["refine"]["x_pitch"], 59)
        self.assertNotEqual(found.digest, t.digest)
        self.assertIn("the x pitch is automatic there and 59 px here",
                      fingerprint_differences(found.fingerprint, t.fingerprint))
        # by hand: the counts of lines under the least match / height are results, the pitch given or not is the setting
        self.prepare("LOT11_W03", features=False, x_pitch=None)
        a = self.fp("LOT11_W03").digest
        e = self.p["csv"]["LOT11_W03"]
        res = _refine_result(e, "lines")
        res["lines"].update(n_under_match=3, n_under_height=5)
        self.prepare("LOT11_W03", features=False, result=res)
        self.assertEqual(self.fp("LOT11_W03").digest, a)
        res["lines"].update(x_pitch=59.0)
        self.prepare("LOT11_W03", features=False, result=res)
        self.assertNotEqual(self.fp("LOT11_W03").digest, a)

    def test_a_set_kept_before_the_arguments_reads_as_none_kept(self):
        """A lines set stored without `args` (before W11) has `refine.args` {}: another digest than a set with them (so it
        never shares one), the same digest as before for a table made under it (it still holds); the words say the argument
        was not kept; a model trained on the new digest finds that table 'other fingerprint' with those words, never ok."""
        ws, did = self.ws, self.ids["LOT11_W01"]
        new = self.prepare("LOT11_W01")
        old = _refine_result(self.p["csv"]["LOT11_W01"], "lines")
        del old["args"]
        self.prepare("LOT11_W01", features=False, result=old)
        self.store("LOT11_W01", _roiset())
        fo = self.fp("LOT11_W01")
        self.assertEqual(fo.fingerprint["refine"]["args"], {})
        self.assertTrue(fo.made_under_these)
        self.assertNotEqual(fo.digest, new.fingerprint_digest)
        d = fingerprint_differences(new.fingerprint, fo.fingerprint)
        self.assertIn("the refining argument rounds is 3 there and was not kept here", d)
        self.assertIn("the refining argument window is 0.3 there and was not kept here", d)
        got = ws.features_ready(did, CA, self.columns(_roiset(), ["internal"]), new.fingerprint_digest,
                                fingerprint=new.fingerprint)
        self.assertEqual((got.ok, got.kind), (False, "other fingerprint"))
        self.assertIn("was not kept", got.words)
        back = fingerprint_differences(fo.fingerprint, new.fingerprint)
        self.assertIn("the refining argument window was not kept there and is 0.3 here", back)

    def test_grid_kind_and_placed_points(self):
        """The grid kind keeps its own arguments (`args` of the refinement) in the fingerprint; a table of placed points has
        structure 'placed'; the kinds differ from each other and from lines."""
        self.prepare("LOT11_W01")
        lines = self.fp("LOT11_W01")
        self.prepare("LOT11_W02", kind="grid", args={"n": 5, "polarity": "bright"})
        g1 = self.fp("LOT11_W02")
        self.assertEqual((g1.fingerprint["structure"], g1.fingerprint["refine"]["args"], g1.fingerprint["placing"]["roi_x"]),
                         ("grid", {"n": 5, "polarity": "bright"}, None))
        self.prepare("LOT11_W03", kind="grid", args={"n": 7, "polarity": "bright"})
        g2 = self.fp("LOT11_W03")
        self.assertEqual(len({lines.digest, g1.digest, g2.digest}), 3)
        self.assertTrue(any("the refining argument n is 5 there and 7 here" in x
                            for x in fingerprint_differences(g1.fingerprint, g2.fingerprint)))
        ws, did = self.ws, self.ids["LOT11_W04"]
        self.prepare("LOT11_W04", features=False)
        ws.clear_refined(did, CA)
        rs = _roiset()
        pl = ws.placement(did, CA)
        sig = {"roiset_digest": roiset_digest(rs), "channels": ["internal"], "norm": "raw", "reference": "",
               "refined_only": False, "matrix": pl.matrix().tolist(), "unit_nm": pl.unit_nm}
        t = ws.set_position_features(did, CA, self.table("LOT11_W04", self.columns(rs, ["internal"])), signature=sig)
        self.assertEqual((t.fingerprint["structure"], t.fingerprint["channel"], t.fingerprint["refine"]["point"]),
                         ("placed", "", None))
        self.assertTrue(self.fp("LOT11_W04").made_under_these)

    def test_numbers_are_one_whatever_they_are_written_as(self):
        """0.5 and 0.50, 5 and 5.0, -0.0 and 0, a numpy float and a float: one canonical text and digest; key order is
        not meaning; NaN is none; 1e-3 against 0.0010000000001 (past 9 digits) is one number, a real change is not."""
        a = {"x": 0.5, "n": 5, "z": 0.0, "k": [1, 2.5], "m": {"b": 1, "a": 2}}
        b = {"m": {"a": 2.0, "b": 1.0}, "k": [1.0, 2.50], "z": -0.0, "n": 5.0, "x": np.float64(0.50)}
        self.assertEqual(fingerprint_digest(a), fingerprint_digest(b))
        self.assertEqual(fingerprint_text(a), fingerprint_text(b))
        self.assertEqual(fingerprint_digest({"x": float("nan")}), fingerprint_digest({"x": None}))
        self.assertEqual(fingerprint_digest({"x": 1e-3}), fingerprint_digest({"x": 0.0010000000001}))
        self.assertNotEqual(fingerprint_digest({"x": 1e-3}), fingerprint_digest({"x": 0.0011}))
        self.assertEqual((fingerprint_text({}), fingerprint_digest(None)), ("", ""))

    def test_a_table_kept_before_fingerprints_reads_as_none(self):
        """A table without a fingerprint (kept before this wave) is "no fingerprint": never guessed from the settings now
        (the settings now are given, the table's are empty), said in words, not a recipe's source, not ready for a model."""
        self.prepare("LOT11_W01")
        ws, did = self.ws, self.ids["LOT11_W01"]
        with ws._write() as con:
            con.execute("UPDATE position_feature SET fingerprint_json = '', fingerprint_digest = ''")
        t = ws.position_features(did, CA)
        self.assertTrue(t)
        self.assertEqual((t.fingerprint, t.fingerprint_digest), ({}, ""))
        fn = self.fp("LOT11_W01")
        self.assertEqual((fn.has_table, fn.table_digest, fn.table_fingerprint, fn.made_under_these, fn.differences),
                         (True, "", {}, False, []))
        self.assertTrue(fn.digest)
        self.assertIn("no fingerprint", fn.words)
        with self.assertRaises(DataError) as cm:
            ws.keep_recipe("x", did, CA)
        self.assertIn("no fingerprint", str(cm.exception))
        cols = self.columns(_roiset(), ["internal"])
        for digest in ("abc", fn.digest):
            got = ws.features_ready(did, CA, cols, digest)
            self.assertEqual((got.ok, got.kind), (False, "before"))
            self.assertIn("kept before fingerprints existed", got.words)
        self.assertEqual(ws.position_feature_sets()["fingerprint"].tolist(), [""])


class OldWorkspaceTest(_Recipe):
    def test_schema_15_opens_and_its_table_reads_no_fingerprint(self):
        """A schema 15 workspace (position_feature without the three columns; no image_recipe, recipe_use, site_gate) opens:
        the columns are added in place (every table, key and bit kept), the tables made, the table reads "no fingerprint"
        and still holds; the next table stored carries one."""
        self.prepare("LOT11_W01")
        ws = self.ws
        did = self.ids["LOT11_W01"]
        was = ws.position_features(did, CA)
        d = tempfile.mkdtemp(prefix="semlab_recipe_old_")
        try:
            root = os.path.join(d, "ws")
            import shutil as sh
            sh.copytree(ws.root, root, ignore=sh.ignore_patterns("cache"))
            con = sqlite3.connect(os.path.join(root, "semlab.sqlite"))
            con.execute("PRAGMA foreign_keys=OFF")
            old_cols = ("dataset_id, carearea, columns_json, n, k, sites_json, signature_json, roiset_digest, channels_json, "
                        "norm, refined_digest, unit_nm, placement_json, site_offsets_json, files_json, proof_at, made_by, "
                        "set_at, version, digest, srcrow, site, vals")
            con.execute(S.POSITION_FEATURE_TABLE.replace("CREATE TABLE IF NOT EXISTS position_feature (",
                                                         "CREATE TABLE pf_old (").replace(
                ", fingerprint_json TEXT NOT NULL DEFAULT '',\n  fingerprint_digest TEXT NOT NULL DEFAULT '', "
                "skipped_json TEXT NOT NULL DEFAULT '{}'", ""))
            con.execute("INSERT INTO pf_old(%s) SELECT %s FROM position_feature" % (old_cols, old_cols))
            con.execute("DROP TABLE position_feature")
            con.execute("ALTER TABLE pf_old RENAME TO position_feature")
            for t in ("image_recipe", "recipe_use", "site_gate"):
                con.execute("DROP TABLE %s" % t)
            con.execute("UPDATE meta SET value = '15' WHERE key = 'schema_version'")
            con.commit()
            cols = [r[1] for r in con.execute("PRAGMA table_info(position_feature)").fetchall()]
            self.assertNotIn("fingerprint_json", cols)
            con.close()
            old = Workspace(root)
            self.assertEqual(old._one("SELECT value FROM meta WHERE key = 'schema_version'")[0], S.SCHEMA_VERSION)
            t = old.position_features(did, CA)
            self.assertEqual((t.fingerprint, t.fingerprint_digest, t.skipped, t.digest, t.n_rows),
                             ({}, "", {}, was.digest, was.n_rows))
            pd.testing.assert_frame_equal(t.table, was.table)
            self.assertTrue(t, t.stale)
            fn = old.fingerprint_now(did, CA)
            self.assertEqual((fn.has_table, fn.table_digest, fn.made_under_these), (True, "", False))
            self.assertEqual(len(old.recipes()), 0)
            self.assertEqual(len(old.digest_uses()), 0)
            self.assertEqual(len(old.site_gates(did, CA)), 0)
            self.assertEqual(old.position_feature_sets()["fingerprint"].tolist(), [""])
            old.close()
        finally:
            shutil.rmtree(d, ignore_errors=True)


class RecipeLifeTest(_Recipe):
    def test_keep_list_rename_delete(self):
        """Keep from a csv that has everything, list (name, care area, digest, made from, when), rename, a second recipe
        of the same settings or name refused, deleted only when no table and no model uses it, never edited in place (a
        change is a new recipe)."""
        ws = self.ws
        self.prepare("LOT11_W01")
        d1 = self.fp("LOT11_W01").digest
        r = ws.keep_recipe("  LE500   standard ", self.ids["LOT11_W01"], CA, made_by="test")
        self.assertEqual((r.name, r.carearea, r.digest, r.made_from, r.made_from_id, r.made_by),
                         ("LE500 standard", CA, d1, "LOT11_W01", self.ids["LOT11_W01"], "test"))
        self.assertTrue(r.made_at)
        self.assertEqual((r.n_tables, r.n_uses), (1, 0))
        self.assertEqual(r.payload["roiset"], _roiset())
        self.assertEqual(r.payload["rois"], {"x": list(RX), "y": list(RY), "image_size": list(SIZE)})
        lst = ws.recipes()
        self.assertEqual(list(lst.columns), ["name", "carearea", "digest", "made_from", "made_at", "made_by", "structure",
                                             "channels", "norm", "n_rois", "n_tables", "n_uses"])
        self.assertEqual(lst.iloc[0].tolist()[:4] + lst.iloc[0].tolist()[6:], ["LE500 standard", CA, d1, "LOT11_W01",
                                                                             "lines", "internal", "raw", 3, 1, 0])
        self.assertEqual(ws.recipe("le500 STANDARD").digest, d1)
        self.assertEqual(ws.recipe_for_digest(d1).name, "LE500 standard")
        self.assertEqual(len(ws.recipes(CA)), 1)
        with self.assertRaises(DataError) as cm:                       # the same name, any case
            ws.keep_recipe("le500 standard", self.ids["LOT11_W01"], CA)
        self.assertIn("never changed in place", str(cm.exception))
        self.prepare("LOT11_W02")                                      # the same settings under another name
        with self.assertRaises(DataError) as cm:
            ws.keep_recipe("again", self.ids["LOT11_W02"], CA)
        self.assertIn("already kept as the recipe 'LE500 standard'", str(cm.exception))
        self.prepare("LOT11_W03", min_match=0.6)                       # a change is a new recipe
        r2 = ws.keep_recipe("stricter match", self.ids["LOT11_W03"], CA)
        self.assertNotEqual(r2.digest, d1)
        self.assertEqual(ws.recipe("LE500 standard").fingerprint, r.fingerprint)
        self.assertEqual(len(ws.recipes()), 2)
        for bad in ("", "   ", "x" * 61):
            with self.assertRaises(DataError):
                ws.keep_recipe(bad, self.ids["LOT11_W03"], CA)
        r3 = ws.rename_recipe("stricter match", "match 0.6")
        self.assertEqual((r3.name, r3.digest, r3.id), ("match 0.6", r2.digest, r2.id))
        self.assertIsNone(ws.recipe("stricter match"))
        with self.assertRaises(DataError):
            ws.rename_recipe("match 0.6", "LE500 STANDARD")
        with self.assertRaises(DataError):
            ws.rename_recipe("nothing", "x")
        # a table carries its digest: the recipe is not deleted
        with self.assertRaises(DataError) as cm:
            ws.delete_recipe("LE500 standard")
        self.assertIn("the image features of LOT11_W01, LOT11_W02 carry its digest", str(cm.exception))
        ws.clear_position_features(self.ids["LOT11_W01"], CA)
        ws.clear_position_features(self.ids["LOT11_W02"], CA)
        ws.register_digest_use(d1, "model 7", CA)
        ws.register_digest_use(d1, "model 7", CA)                      # once
        self.assertEqual(ws.digest_uses(d1).values.tolist()[0][:3] + [ws.digest_uses(d1).iloc[0]["recipe"]],
                         [d1, "model 7", CA, "LE500 standard"])
        self.assertEqual(len(ws.digest_uses()), 1)
        self.assertEqual(ws.recipe("LE500 standard").n_uses, 1)
        with self.assertRaises(DataError) as cm:
            ws.delete_recipe("LE500 standard")
        self.assertIn("models use it (model 7)", str(cm.exception))
        self.assertTrue(ws.unregister_digest_use(d1, "model 7"))
        self.assertFalse(ws.unregister_digest_use(d1, "model 7"))
        self.assertTrue(ws.delete_recipe("LE500 standard"))
        self.assertFalse(ws.delete_recipe("LE500 standard"))
        self.assertEqual(ws.recipes()["name"].tolist(), ["match 0.6"])

    def test_a_csv_that_does_not_have_everything_keeps_no_recipe(self):
        """No table, a table that no longer holds, a table of other settings than those kept now: refused with the reason."""
        ws = self.ws
        did = self.ids["LOT11_W01"]
        self.prepare("LOT11_W01", features=False)
        with self.assertRaises(DataError) as cm:
            ws.keep_recipe("x", did, CA)
        self.assertIn("keeps no image features", str(cm.exception))
        self.prepare("LOT11_W01")
        ws.set_site_offset(did, 1, (4.0, 4.0), carearea=CA)             # a site's own offset: the table is stale
        with self.assertRaises(DataError) as cm:
            ws.keep_recipe("x", did, CA)
        self.assertIn("no longer hold", str(cm.exception))
        self.assertEqual(len(ws.recipes()), 0)


class ApplyTest(_Recipe):
    def make(self):
        self.prepare("LOT11_W01")
        return self.ws.keep_recipe("standard", self.ids["LOT11_W01"], CA)

    def test_put_on_a_csv_leaves_its_own_things(self):
        """The recipe's placing ROIs and the care area's ROI set are put on a csv; the csv's placement, site offsets,
        direction, proof are not touched; the job's arguments come back; a second application writes nothing."""
        ws = self.ws
        r = self.make()
        did, e = self.ids["LOT11_W02"], self.p["csv"]["LOT11_W02"]
        self.prepare("LOT11_W02", features=False, offset=(-33.0, 7.0), site_offsets={2: (1.0, 1.0)}, direction=True)
        ws.clear_rois(did, CA)
        before = (ws.placement(did, CA), ws.site_offsets(did, CA).values.tolist(), ws.direction(did, CA).words,
                  ws.placement_proof(did, CA).accepted_at)
        fit = ws.recipe_fits("standard", did)
        self.assertEqual((fit.ok, fit.kind, fit.csv_size, fit.recipe_size), (True, "ok", SIZE, SIZE))
        got = ws.apply_recipe(r, did, made_by="batch")
        self.assertEqual((got.rois_set, got.roi_set_replaced, got.n_tables_stale, got.recipe, got.digest),
                         (True, False, 0, "standard", r.digest))
        rec = ws.rois(did, CA)
        self.assertEqual((rec.roi_x, rec.roi_y, rec.image_size, rec.made_by), (RX, RY, SIZE, "batch"))
        self.assertEqual(ws.roi_set(CA), _roiset())
        after = (ws.placement(did, CA), ws.site_offsets(did, CA).values.tolist(), ws.direction(did, CA).words,
                 ws.placement_proof(did, CA).accepted_at)
        self.assertEqual(before, after)
        a = got.arguments
        self.assertEqual((a["structure"], a["channel"], a["point"], a["strip_half"], a["min_match"], a["min_amp"],
                          a["centre_level"], a["smooth_px"], a["x_pitch"], a["polarity_x"], a["polarity_y"], a["check"],
                          a["nm_per_px"], a["channels"], a["norm"], a["reference"], a["refined_only"]),
                         ("lines", "internal", "peak", 4, 0.5, 0.1, 0.5, 1.5, None, "dark", "bright", "GLR_FSW_L0", 1,
                          ["internal"], "raw", "", True))
        self.assertEqual(a["roiset"], _roiset())
        again = ws.apply_recipe("standard", did)
        self.assertEqual((again.rois_set, again.roi_set_replaced), (False, False))
        self.assertEqual(ws.rois(did, CA).set_at, rec.set_at)
        # the job's output under the recipe's own arguments is the recipe's digest
        self.prepare("LOT11_W02", offset=(-33.0, 7.0), site_offsets={2: (1.0, 1.0)}, direction=True)
        self.assertEqual(self.fp("LOT11_W02").digest, r.digest)

    def test_already_holds(self):
        """None kept: 'none'; made under the recipe's settings: holds (nothing to compute); another setting: 'other', the
        words naming it; stale: 'stale', the table's own reason; kept before fingerprints: 'before'."""
        ws = self.ws
        r = self.make()
        did = self.ids["LOT11_W02"]
        self.prepare("LOT11_W02", features=False)
        self.assertEqual(ws.recipe_holds(r, did).kind, "none")
        self.prepare("LOT11_W02")
        h = ws.recipe_holds("standard", did)
        self.assertEqual((h.holds, h.kind), (True, "ok"))
        self.assertIn("already holds the features of the recipe 'standard'", h.words)
        ws.set_site_offset(did, 2, (3.0, 3.0), carearea=CA)
        h = ws.recipe_holds("standard", did)
        self.assertEqual((h.holds, h.kind), (False, "stale"))
        self.assertIn("own offset of site 2", h.words)
        self.prepare("LOT11_W02", point="centre")
        h = ws.recipe_holds("standard", did)
        self.assertEqual((h.holds, h.kind), (False, "other"))
        self.assertIn("the point in use is the peak top in the recipe and the geometric centre on the csv", h.words)
        self.assertEqual(h.differences, fingerprint_differences(r.fingerprint, self.fp("LOT11_W02").fingerprint,
                                                                "in the recipe", "on the csv"))
        with ws._write() as con:
            con.execute("UPDATE position_feature SET fingerprint_json = '', fingerprint_digest = '' WHERE dataset_id = ?",
                        (did,))
        self.assertEqual(ws.recipe_holds(r, did).kind, "before")

    def test_another_image_size_is_refused_and_nothing_is_written(self):
        """qa's case d (LOT11_W05: every image 1441 x 881, the recipe's ROIs drawn on 1381 x 831): refused with words naming
        both sizes; the csv keeps no ROIs; a csv of another care area is refused too."""
        ws = self.ws
        r = self.make()
        did = self.ids["LOT11_W05"]
        self.assertEqual(tuple(self.p["csv"]["LOT11_W05"]["image_size"]), (1441, 881))
        ws.clear_rois(did, CA)
        fit = ws.recipe_fits(r, did)
        self.assertEqual((fit.ok, fit.kind, fit.csv_size, fit.recipe_size), (False, "image size", (1441, 881), SIZE))
        self.assertIn("1441 x 881", fit.words)
        self.assertIn("1381 x 831", fit.words)
        with self.assertRaises(DataError) as cm:
            ws.apply_recipe(r, did)
        self.assertIn("1441 x 881", str(cm.exception))
        self.assertIsNone(ws.rois(did, CA))
        with ws._write() as con:
            con.execute("INSERT INTO image_recipe(name, carearea, digest, fingerprint_json, payload_json, made_at) VALUES "
                        "('other area', 'LE900', 'dg', '{}', '{\"roiset\": {}, \"rois\": null}', 'then')")
        fit = ws.recipe_fits("other area", self.ids["LOT11_W02"])
        self.assertEqual((fit.ok, fit.kind), (False, "carearea"))
        self.assertIn("LE900", fit.words)

    def test_the_roi_set_of_the_care_area_is_replaced_when_asked(self):
        """The ROI set is one per care area for the project: applying a recipe with another set replaces it (the kept tables
        made with the other go stale and say so; counted); replace_roi_set=False refuses and writes nothing."""
        ws = self.ws
        r = self.make()
        self.prepare("LOT11_W03", roiset=_roiset(core=(-3.0, -3.0, 6.0, 9.0)))
        self.assertTrue(ws.position_features(self.ids["LOT11_W03"], CA))
        self.assertFalse(ws.position_features(self.ids["LOT11_W01"], CA))        # W01's was made with the first set
        did = self.ids["LOT11_W02"]
        ws.clear_rois(did, CA)
        with self.assertRaises(DataError):
            ws.apply_recipe(r, did, replace_roi_set=False)
        self.assertIsNone(ws.rois(did, CA))
        self.assertEqual(ws.roi_set(CA)["rois"][0]["x1"], 6.0)
        got = ws.apply_recipe(r, did)
        self.assertEqual((got.roi_set_replaced, got.n_tables_stale), (True, 1))
        self.assertEqual(ws.roi_set(CA), _roiset())
        self.assertTrue(ws.position_features(self.ids["LOT11_W01"], CA))         # held again with its set put back
        self.assertFalse(ws.position_features(self.ids["LOT11_W03"], CA))


class GateTest(_Recipe):
    def gate(self, skip=(), reason="score at chance", others=()):
        rows = []
        for s in SITES:
            if s in skip:
                rows.append(dict(site=s, verdict="skipped", reason=reason, score=0.005, chance=0.10, n=600,
                                 lines_found=30, lines_asked=30, decided_by="gate"))
            else:
                rows.append(dict(site=s, passed=True, reason="clean", score=0.6, chance=0.1, n=600, lines_found=30,
                                 lines_asked=30))
        return rows

    def test_set_read_clear(self):
        """The verdicts of a csv, replaced as a whole, read back with their numbers and who decided; the words say how many
        sites are skipped and why; bad rows refused."""
        ws = self.ws
        did = self.ids["LOT11_W02"]
        self.prepare("LOT11_W02", features=False)
        g = ws.set_site_gates(did, CA, self.gate(skip=(3,)), made_by="test")
        self.assertEqual(list(g.columns), ["site", "verdict", "reason", "score", "chance", "n", "lines_found", "lines_asked",
                                           "decided_by", "set_at", "stale"])
        self.assertEqual(g["site"].tolist(), SITES)
        self.assertEqual(g["verdict"].tolist(), ["passed", "passed", "skipped", "passed"])
        row = g[g["site"] == 3].iloc[0]
        self.assertEqual((row["reason"], row["score"], row["chance"], row["n"], row["lines_found"], row["lines_asked"],
                          row["decided_by"], row["stale"]), ("score at chance", 0.005, 0.10, 600, 30, 30, "gate", ""))
        self.assertEqual(g.attrs["skipped"], {3: "score at chance"})
        self.assertIn("1 of 4 sites are skipped by the per-site gate: site 3 (score at chance)", g.attrs["words"])
        self.assertEqual(ws.skipped_sites(did, CA), {3: "score at chance"})
        g2 = ws.set_site_verdict(did, 3, "passed", "the user looked", decided_by="user")
        self.assertEqual(g2.set_index("site").loc[3, ["verdict", "decided_by", "score"]].tolist(), ["passed", "user", 0.005])
        self.assertEqual(ws.skipped_sites(did, CA), {})
        for bad, what in (([dict(site=1, verdict="skipped")], "reason"), ([dict(site=1, passed=True), dict(site=1, passed=True)], "twice"),
                          ([dict(site=9, passed=True)], "no row of site"), ([dict(site=1, verdict="maybe")], "verdict"),
                          ([dict(site=1, passed=True, decided_by="me")], "decided_by"), ([dict(site=1)], "verdict")):
            with self.assertRaises(DataError, msg=what) as cm:
                ws.set_site_gates(did, CA, bad)
            self.assertIn(what, str(cm.exception))
        self.assertEqual(len(ws.site_gates(did, CA)), 4)                  # a refusal wrote nothing
        self.assertTrue(ws.clear_site_gates(did, CA))
        self.assertFalse(ws.clear_site_gates(did, CA))
        self.assertEqual(len(ws.site_gates(did, CA)), 0)
        self.assertEqual(ws.site_gates(did, CA).attrs["words"], "No per-site gate is kept.")

    def test_a_skipped_site_has_no_rows_and_is_counted(self):
        """The kept table has no rows for the skipped site (the other sites' values are those of the table without the gate,
        bit for bit); the load says how many dies were left out and why; the dies have no value in the load."""
        ws = self.ws
        did = self.ids["LOT11_W02"]
        full = self.prepare("LOT11_W02")
        t = self.prepare("LOT11_W02", gates=self.gate(skip=(3,)))
        self.assertEqual((full.n_rows, t.n_rows, t.sites, t.skipped), (2400, 1800, (1, 2, 4), {3: "score at chance"}))
        self.assertEqual(set(t.table["SITE"]), {1, 2, 4})
        part = full.table[full.table["SITE"] != 3].reset_index(drop=True)
        pd.testing.assert_frame_equal(ws.position_features(did, CA).table, part)
        self.assertEqual(ws.position_feature_sets(did)[["n_sites", "n_skipped"]].values.tolist(), [[3, 1]])
        tab = ws.load_sem(did)
        col = self.columns(_roiset(), ["internal"])[0]
        self.assertEqual(int(tab.df[col].notna().sum()), 1800)
        sites = tab.df.loc[tab.df[col].notna(), "SITE"].unique().tolist()
        self.assertEqual(sorted(sites), [1, 2, 4])
        words = [w for w in tab.warnings if "left out by the per-site gate" in w]
        self.assertEqual(len(words), 1, tab.warnings)
        self.assertIn("1 of 4 sites is left out by the per-site gate (site 3: score at chance)", words[0])
        # the same table with no gate offers all 2400
        self.prepare("LOT11_W02")
        self.assertEqual(int(ws.load_sem(did).df[col].notna().sum()), 2400)

    def test_a_gate_changed_after_the_table_makes_it_stale_and_back_holds(self):
        """The set of skipped sites a table was made under is part of what it stands on: a verdict changed or the gate
        cleared makes it stale (said), the same gate put back makes it hold."""
        ws = self.ws
        did = self.ids["LOT11_W02"]
        self.prepare("LOT11_W02", gates=self.gate(skip=(3,)))
        self.assertTrue(ws.position_features(did, CA))
        ws.set_site_verdict(did, 3, "passed", "user passes it")
        t = ws.position_features(did, CA)
        self.assertFalse(t)
        self.assertIn("the per-site gate changed after they were made (site 3 no longer skipped)", t.stale)
        ws.set_site_verdict(did, 3, "skipped", "score at chance", decided_by="gate")
        self.assertTrue(ws.position_features(did, CA))
        ws.set_site_verdict(did, 1, "skipped", "user skips it")
        self.assertIn("site 1 skipped now", ws.position_features(did, CA).stale)
        ws.clear_site_gates(did, CA)
        self.assertIn("site 3 no longer skipped", ws.position_features(did, CA).stale)
        self.assertEqual(ws.fingerprint_now(did, CA).made_under_these, False)

    def test_the_gate_stands_on_the_proof_it_was_made_on(self):
        """The pooled proof stays the first gate: a gate made on an older proof is stale (said in the listing) and no table
        is kept under it; every site skipped: nothing to keep."""
        ws = self.ws
        did = self.ids["LOT11_W02"]
        self.prepare("LOT11_W02", features=False, gates=self.gate(skip=(2,)))
        with ws._write() as con:
            con.execute("UPDATE site_gate SET proof_at = '2020-01-01T00:00:00'")
        g = ws.site_gates(did, CA)
        self.assertIn("run the gate again", g["stale"].iloc[0])
        self.assertIn("Stale:", g.attrs["words"])
        with self.assertRaises(DataError) as cm:
            self.store("LOT11_W02", _roiset())
        self.assertIn("stands on an older proof", str(cm.exception))
        with self.assertRaises(DataError):
            ws.set_site_verdict(did, 1, "skipped", "x")
        ws.set_site_gates(did, CA, self.gate(skip=SITES))
        with self.assertRaises(DataError) as cm:
            self.store("LOT11_W02", _roiset())
        self.assertIn("Every site", str(cm.exception))
        self.assertIsNone(ws.position_features(did, CA))

    def test_no_topography_image_no_sumex_the_others_stay(self):
        """qa's case e (LOT11_W01 site 2 without Topography3): the sites lacking an image of the channel come as skipped
        gate rows with the reason; on the channel internal none is missing; with them kept, sumExternal features have no
        rows for site 2 and the other three sites keep theirs."""
        ws = self.ws
        did = self.ids["LOT11_W01"]
        self.assertEqual(self.p["missing_files"][0]["site"], 2)
        self.prepare("LOT11_W01", features=False)
        self.assertEqual(ws.missing_image_gates(did, CA, "internal"), [])
        miss = ws.missing_image_gates(did, CA, "sumExternal")
        self.assertEqual([(m["site"], m["verdict"], m["decided_by"]) for m in miss], [(2, "skipped", "gate")])
        self.assertIn("topo3", miss[0]["reason"])
        self.assertIn("site 2", miss[0]["reason"])
        ws.set_site_gates(did, CA, miss + [dict(site=s, passed=True) for s in (1, 3, 4)])
        t = self.store("LOT11_W01", _roiset(), chans=("sumExternal",))
        self.assertEqual((t.sites, t.n_rows, list(t.skipped)), ((1, 3, 4), 1800, [2]))
        self.assertTrue(all(c.startswith("IMG_sumExternal_") for c in t.columns))
        self.assertTrue(t)
        fc = ws.features_ready(did, CA, t.columns, t.fingerprint_digest)
        self.assertEqual((fc.ok, fc.kind, list(fc.left_out)), (True, "ok", [2]))
        self.assertIn("1 sites are left out by the per-site gate (site 2:", fc.words)


class PredictionTest(_Recipe):
    def test_ok_and_every_refusal_in_words(self):
        """features_ready: ok; no features (none kept, other names); another fingerprint (the differences named, the model's
        settings found through a recipe or given); stale (the table's reason); kept before; no digest asked: unchecked."""
        ws = self.ws
        self.prepare("LOT11_W01")
        self.prepare("LOT11_W02")
        self.prepare("LOT11_W03", min_match=0.6, strip_half=6.0)
        cols = self.columns(_roiset(), ["internal"])
        d0 = self.fp("LOT11_W01").digest
        ok = ws.features_ready(self.ids["LOT11_W02"], CA, cols, d0)
        self.assertEqual((ok.ok, ok.kind, ok.left_out, ok.missing, ok.differences), (True, "ok", {}, [], []))
        un = ws.features_ready(self.ids["LOT11_W02"], CA, cols, "")
        self.assertEqual((un.ok, un.kind), (True, "unchecked"))
        self.assertIn("cannot be checked", un.words)
        none = ws.features_ready(self.ids["LOT11_W04"], CA, cols, d0)
        self.assertEqual((none.ok, none.kind, none.missing), (False, "no features", cols))
        self.assertIn("LOT11_W04 keeps no image features", none.words)
        other_names = ws.features_ready(self.ids["LOT11_W02"], CA, cols[:1] + ["IMG_topo1_core_mean"], d0)
        self.assertEqual((other_names.ok, other_names.kind, other_names.missing), (False, "no features",
                                                                                 ["IMG_topo1_core_mean"]))
        bad = ws.features_ready(self.ids["LOT11_W03"], CA, cols, d0, fingerprint=self.fp("LOT11_W01").fingerprint)
        self.assertEqual((bad.ok, bad.kind), (False, "other fingerprint"))
        self.assertIn("the least match is 0.5 in the model and 0.6 on csv LOT11_W03", bad.words)
        self.assertIn("the strip half width is 4 px in the model and 6 px on csv LOT11_W03", bad.words)
        self.assertEqual(len(bad.differences), 2)
        blind = ws.features_ready(self.ids["LOT11_W03"], CA, cols, d0)          # the model's settings are not found anywhere
        self.assertTrue(any("least match" in x for x in blind.differences))     # a table with that digest is kept (W01's)
        ws.clear_position_features(self.ids["LOT11_W01"], CA)
        ws.clear_position_features(self.ids["LOT11_W02"], CA)
        gone = ws.features_ready(self.ids["LOT11_W03"], CA, cols, d0)
        self.assertEqual((gone.ok, gone.kind, gone.differences), (False, "other fingerprint", []))
        self.assertIn("cannot be named", gone.words)
        self.prepare("LOT11_W06")
        d6 = self.fp("LOT11_W06").table_digest
        ws.set_site_offset(self.ids["LOT11_W06"], 1, (2.0, 2.0), carearea=CA)
        st = ws.features_ready(self.ids["LOT11_W06"], CA, cols, d6)
        self.assertEqual((st.ok, st.kind), (False, "stale"))
        self.assertIn("own offset of site 1", st.words)

    def test_the_csv_trained_on_agree_or_say_who_differs(self):
        """fingerprint_agreement over the csv a model is trained on: one digest, or who has none / is stale / was made
        under other settings, the difference from the first csv named."""
        ws = self.ws
        ids = [self.ids[n] for n in ("LOT11_W01", "LOT11_W02", "LOT11_W03")]
        for n in ("LOT11_W01", "LOT11_W02", "LOT11_W03"):
            self.prepare(n)
        a = ws.fingerprint_agreement(ids, CA)
        self.assertEqual((a.ok, a.digest, set(a.kinds.values())), (True, self.fp("LOT11_W01").digest, {"ok"}))
        self.prepare("LOT11_W03", smooth_px=2.5)
        self.prepare("LOT11_W04", features=False)
        ids.append(self.ids["LOT11_W04"])
        a = ws.fingerprint_agreement(ids, CA, self.columns(_roiset(), ["internal"]))
        self.assertEqual((a.ok, a.digest), (False, ""))
        self.assertEqual([a.kinds[i] for i in ids], ["ok", "ok", "ok", "none"])
        self.assertIn("csv LOT11_W04 keep no such image features", a.words)
        self.assertIn("csv LOT11_W03 was made under other settings than csv LOT11_W01: the smoothing is 1.5 px on "
                      "LOT11_W01 and 2.5 px on LOT11_W03", a.words)


class CostTest(_Recipe):
    def test_cost_of_the_fingerprint(self):
        """What the fingerprint adds: nothing is computed on a load (the digest is stored); a load reads two more strings
        and one gate query per table; `fingerprint_now` is a few small queries. Printed; a loose bound only."""
        ws = self.ws
        did = self.ids["LOT11_W01"]
        self.prepare("LOT11_W01")
        ws.load_sem(did)
        t0 = time.perf_counter()
        for _ in range(5):
            ws.load_sem(did)
        warm = (time.perf_counter() - t0) / 5
        t0 = time.perf_counter()
        for _ in range(20):
            ws._pf_row(did, CA)
        pf = (time.perf_counter() - t0) / 20
        t0 = time.perf_counter()
        for _ in range(20):
            ws._skipped_now(did, CA)
        gate = (time.perf_counter() - t0) / 20
        t0 = time.perf_counter()
        for _ in range(20):
            ws.fingerprint_now(did, CA)
        fn = (time.perf_counter() - t0) / 20
        fp = ws.fingerprint_now(did, CA).fingerprint
        t0 = time.perf_counter()
        for _ in range(1000):
            fingerprint_digest(fp)
        dg = (time.perf_counter() - t0) / 1000
        print("\n[W11 recipe cost] load_sem warm %.4f s; the table's metadata read (_pf_of, whole) %.4f s of which the new gate "
              "query %.5f s; fingerprint_now %.4f s; one digest of the fingerprint %.6f s" % (warm, pf, gate, fn, dg))
        self.assertLess(gate, 0.01)
        self.assertLess(dg, 0.005)


if __name__ == "__main__":
    unittest.main()
