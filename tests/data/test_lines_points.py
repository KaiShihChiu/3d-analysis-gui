"""W10-data-two-points (decision D-57, inbox E-541): a stored refinement of the kind `lines` keeps both point sets
(`peak_px`, `centre_px`), the kind of line and `amp` per position, the strip's half width, the point in use, `centre_by`
and the lines sentence; switching the point in use is the write of one field (`Workspace.set_refined_point`: no array
rewritten, `refined_px` and the moves read back are the set in use, the image features at the positions read at the
other point go stale and hold again when it is put back); the direction of a csv's axes is one fact per csv and care
area (`set_direction`, `direction`, `clear_direction`); a workspace of schema 13 opens and a grid set reads as before.

Fixture: qa's `fsw` preset (tools.synth through `synth.fixture_tree`, truth key `fsw`): LOT10_W01, care area LE500, sites
1 and 2 of 600 lines, two kinds of line, one line wiped per wafer. A refine result in builder-ml's shape
(`semlab.ml.fswrefine.LinesResult` inside `RefineResult.lines`; semlab.data does not import semlab.ml) is made from the
truth: peak_px = (mid_x, peak_y), centre_px = (mid_x, centre_y), the wiped line kept at its csv position (not found)."""
import os
import shutil
import sqlite3
import tempfile
import types
import unittest

import numpy as np
import pandas as pd

from semlab.data import (IMG_DX, IMG_DY, POINTS, DataError, Placement, Workspace, direction_request, refine_request)
from semlab.data import store as S
from tests.data import synth
from tests.data.test_pos_features import _roiset
from tests.data.test_proof import _score

load_tests = synth.prefetching("fsw")       # the trees below are written by child processes at once

CSV = "LOT10_W01"
CA = "LE500"
SITES = [1, 2]
CHANNEL = "internal"
BY_KIND = {0: (-0.71, 0.31, 290), 1: (-0.64, 0.29, 289)}


def _bits(a):
    return np.ascontiguousarray(a, dtype=np.float64).view(np.uint64)


def _tree():
    root, truth = synth.fixture_tree("fsw")
    return root, truth["fsw"]


def _placement(ce) -> Placement:
    p = ce["placement"]
    return Placement(p["px_per_unit"], p["px_per_unit"], p["turn_deg"], p["flip"], p["offset_px"][0], p["offset_px"][1])


def _arrays(e, site, matrix):
    """The truth of one site as builder-ml's two point sets and the moves of each."""
    se = e["sites"][str(site)]
    keys = np.array(se["srcrow"], dtype=np.int64)
    csv = np.array(se["csv_px"], dtype=np.float64)
    mid = np.array(se["mid_x"], dtype=np.float64)
    pk = np.array([np.nan if v is None else v for v in se["peak_y"]], dtype=np.float64)
    ce = np.array([np.nan if v is None else v for v in se["centre_y"]], dtype=np.float64)
    found = np.isfinite(pk)
    peak, centre = csv.copy(), csv.copy()
    peak[found] = np.column_stack([mid[found], pk[found]])
    centre[found] = np.column_stack([mid[found], ce[found]])
    inv = np.linalg.inv(matrix)
    kind = np.array(se["kind"], dtype=np.int64)
    amp = np.array(se["amp"], dtype=np.float64)
    kind[~found] = -1
    amp[~found] = np.nan
    return dict(keys=keys, csv=csv, peak=peak, centre=centre, found=found, kind=kind, amp=amp, inv=inv,
                match=np.where(found, np.linspace(0.6, 0.99, len(keys)), 0.3))


def _lines(e, matrix, point="peak", sites=SITES, as_mapping=False):
    """A RefineResult of the kind lines (attributes, as builder-ml gives it; or the same names as a mapping)."""
    rs, ps = [], []
    for s in sites:
        a = _arrays(e, s, matrix)
        used = a["peak"] if point == "peak" else a["centre"]
        move = used - a["csv"]
        rs.append(dict(site=s, keys=a["keys"], refined_px=used, move_px=move, move_units=move @ a["inv"].T,
                       match=a["match"], found=a["found"]))
        ps.append(dict(site=s, peak_px=a["peak"], centre_px=a["centre"], kind=a["kind"], amp=a["amp"],
                       strip_half=4.0))
    u = np.arange(-12.0, 12.5, 0.5)
    means = [dict(kind=k, u=u, profile=np.exp(-0.5 * ((u + 0.3 * k) / 2.9) ** 2), peak=0.0, centre=-0.7 + 0.1 * k,
                  height=1.0, n=290, words="mean line %d" % k) for k in (0, 1)]
    lines = dict(points=ps, mean_lines=means, point=point, centre_by="mean", strip_half=4.0, kinds=2, gap_mean=-0.68,
                 gap_sd=0.3, gap_by_kind=dict(BY_KIND),
                 sentence="1200 lines (1198 found): the centre lies 0.7 px above the peak on average, sd 0.3 px")
    res = dict(channel=CHANNEL, best_point=(12.0, 20.0), summary="2 sites", rounds=2, settle_px=[0.4, 0.1],
               origin=(12.0, 20.0), centre=(12.0, 19.3), n_used=580, sites=rs, lines=lines)
    if as_mapping:
        return res
    mean = types.SimpleNamespace(channel=CHANNEL, best_point=res["best_point"], origin=res["origin"],
                                 centre=res["centre"], n_used=580)
    obj = types.SimpleNamespace(
        sites=[types.SimpleNamespace(**r) for r in rs], mean=mean, rounds=2, settle_px=res["settle_px"],
        summary=res["summary"], words=[],
        lines=types.SimpleNamespace(**dict(lines, points=[types.SimpleNamespace(**p) for p in ps],
                                           mean_lines=[types.SimpleNamespace(**m) for m in means])))
    return obj


def _grid(e, matrix, sites=SITES):
    """The same sites as a refinement of the kind grid (no lines): refined at the peak."""
    res = _lines(e, matrix, "peak", sites, as_mapping=True)
    del res["lines"]
    return res


def _direction(by="score"):
    return types.SimpleNamespace(sign_y=-1.0, sign_x=1.0, decided_y=True, decided_x=True, by=by,
                                 scores={(-1.0, 1.0): (0.81, 0.25), (1.0, 1.0): (0.12, 0.25), (-1.0, -1.0): (0.1, 0.25),
                                         (1.0, -1.0): (0.09, 0.25)}, check="GLR_FSW_L0",
                                 words="y runs against the csv's y: the score at it is 0.81, the others 0.12 or less")


class _Fsw(unittest.TestCase):
    """A workspace over the fsw tree (read only), the truth's placement and site shifts of LOT10_W01 stored, its
    placement accepted (D-51: IMG_DX / IMG_DY are read only from an accepted placement)."""

    @classmethod
    def setUpClass(cls):
        cls.root, cls.p = _tree()
        cls.e = cls.p["csv"][CSV]
        cls.dir = tempfile.mkdtemp(prefix="semlab_lines_")
        cls.path = os.path.join(cls.dir, "ws")
        cls.ws = Workspace(cls.path)
        cls.ws.scan_source(cls.ws.add_source(os.path.join(cls.root, "fsw")))
        ds = cls.ws.sem_datasets()
        cls.did = int(dict(zip(ds["name"], ds["id"]))[CSV])
        cls.ws.summarise_sem(cls.did)
        cls.restore(cls)
        cls.matrix = cls.ws.placement(cls.did, CA).matrix()

    def restore(self):
        ce = self.e["careareas"][CA]
        self.ws.set_placement(self.did, CA, _placement(ce), unit_nm="um")
        for site in ce["sites"]:
            if str(site) in self.e["site_shift_px"]:
                self.ws.set_site_offset(self.did, site, self.e["site_shift_px"][str(site)], carearea=CA)

    @classmethod
    def tearDownClass(cls):
        cls.ws.close()
        shutil.rmtree(cls.dir, ignore_errors=True)

    def setUp(self):
        self.ws.clear_refined(self.did, CA)
        self.ws.clear_position_features(self.did, CA)
        self.ws.clear_direction(self.did, CA)
        self.ws.clear_placement_proof(self.did, CA)
        self.restore()
        self.ws.set_placement_proof(self.did, CA, _score(SITES))

    def result(self, point="peak", **kw):
        return _lines(self.e, self.matrix, point, **kw)


class FixtureTest(_Fsw):
    def test_fixture_shape(self):
        """R-21/R-68: the truth's matrix is the placement's; the csv holds 2 sites of 600 positions in LE500 and the
        keys of the truth are rows of its sites."""
        self.assertTrue(np.allclose(self.matrix, np.array(self.e["careareas"][CA]["placement"]["matrix"])))
        for s in SITES:
            pos = self.ws.site_positions(self.did, s, carearea=CA)
            self.assertEqual(len(pos), 600)
            self.assertTrue(set(self.e["sites"][str(s)]["srcrow"]) <= set(pos["SRCROW"].tolist()))
        self.assertEqual(sorted(set(self.e["sites"]["1"]["kind"])), [0, 1])


class StoreTest(_Fsw):
    def test_both_point_sets_kept_to_the_last_bit(self):
        """Stored and read back: peak_px, centre_px, kind, amp (NaN where none), found, the point in use, centre_by,
        strip half width, the lines sentence and the mean lines; refined_px is the point in use (bits)."""
        res = self.result()
        got = self.ws.set_refined(self.did, CA, res, made_by="test 1")
        self.assertEqual((got.structure, got.point, got.stale, got.channel), ("lines", "peak", "", CHANNEL))
        self.assertEqual((got.lines["centre_by"], got.lines["strip_half"], got.lines["kinds"]), ("mean", 4.0, 2))
        self.assertTrue(got.lines["sentence"].startswith("1200 lines"))
        self.assertEqual(got.lines["gap_by_kind"], BY_KIND)
        self.assertEqual([m["kind"] for m in got.lines["mean_lines"]], [0, 1])
        u = np.arange(-12.0, 12.5, 0.5)
        self.assertTrue(np.array_equal(_bits(got.lines["mean_lines"][1]["profile"]),
                                       _bits(np.exp(-0.5 * ((u + 0.3) / 2.9) ** 2))))
        for r in res.sites:
            s = got.sites[r.site]
            a = _arrays(self.e, r.site, self.matrix)
            for name, want in (("peak_px", a["peak"]), ("centre_px", a["centre"]), ("amp", a["amp"])):
                self.assertTrue(np.array_equal(_bits(getattr(s, name)), _bits(want)), (r.site, name))
            self.assertTrue(np.array_equal(s.line_kind, a["kind"]))
            self.assertTrue(np.array_equal(_bits(s.refined_px), _bits(a["peak"])))
            self.assertTrue(np.array_equal(_bits(s.move_units), _bits(r.move_units)))
            self.assertTrue(np.array_equal(s.found, a["found"]))
        # aligned with site_positions: every position stored, in its row order
        al = self.ws.refined_points(self.did, CA)
        pos = self.ws.site_positions(self.did, 1, carearea=CA)
        self.assertEqual(al.sites[1].srcrow.tolist(), pos["SRCROW"].tolist())
        self.assertTrue(al.sites[1].stored.all())
        fr = self.ws.refined_lines_site(self.did, 1, CA)
        self.assertEqual(list(fr.columns), ["SRCROW", "peak_x", "peak_y", "centre_x", "centre_y", "gap_px", "kind", "amp",
                                            "match", "found", "stored", "used_x", "used_y"])
        self.assertEqual((fr.attrs["point"], fr.attrs["structure"], fr.attrs["strip_half"]), ("peak", "lines", 4.0))
        ok = fr["found"].to_numpy(dtype=bool)
        self.assertEqual(int(ok.sum()), 599)
        self.assertTrue(np.allclose(fr["gap_px"][ok], fr["centre_y"][ok] - fr["peak_y"][ok]))
        sets = self.ws.refined_sets(self.did)
        self.assertEqual(sets[["structure", "point"]].values.tolist(), [["lines", "peak"]])
        print("\n[W10 lines] stored: %d sites, point %s, gap by kind %s" % (len(got.sites), got.point, got.lines["gap_by_kind"]))

    def test_mapping_and_object_alike(self):
        """The result as a mapping (the same names) keeps the same digest as the object."""
        a = self.ws.set_refined(self.did, CA, self.result(), made_by="a")
        b = self.ws.set_refined(self.did, CA, self.result(as_mapping=True), made_by="b")
        self.assertEqual(a.digest, b.digest)

    def test_bad_requests_are_refused(self):
        """A point that is not peak or centre, a site without its points, refined_px that is not the point in use, a
        kind that is not whole: DataError naming it; nothing is stored."""
        res = self.result(as_mapping=True)
        for bad in (dict(res, lines=dict(res["lines"], point="middle")),
                    dict(res, lines=dict(res["lines"], points=res["lines"]["points"][:1])),
                    dict(res, lines=dict(res["lines"], point="centre"))):          # refined_px is the peak
            with self.assertRaises(DataError):
                self.ws.set_refined(self.did, CA, bad)
        p0 = dict(res["lines"]["points"][0], kind=np.full(600, 0.5))
        with self.assertRaises(DataError):
            self.ws.set_refined(self.did, CA, dict(res, lines=dict(res["lines"], points=[p0] + res["lines"]["points"][1:])))
        self.assertIsNone(self.ws.refined_points(self.did, CA))
        with self.assertRaises(DataError):
            self.ws.set_refined_point(self.did, CA, "peak")                   # nothing stored


class SwitchTest(_Fsw):
    def blobs(self):
        return self.ws._conn().execute("SELECT set_id, site, n, srcrow, refined_px, move_px, move_units, match, found, "
                                       "peak_px, centre_px, line_kind, amp, alt_move_px, alt_move_units FROM refine_site "
                                       "ORDER BY set_id, site").fetchall()

    def test_switch_is_one_field(self):
        """The point in use switched: no array row rewritten (every blob of every site as it was), the set's id, time and
        maker kept; refined_px, move_px and move_units read back are the other set's (the move as builder-ml makes it,
        centre - csv position through the inverse matrix); the same point again changes nothing; back: the first
        digest and the first arrays, to the bit."""
        ws = self.ws
        first = ws.set_refined(self.did, CA, self.result(), made_by="semlab.ml.refine 1")
        rows0 = self.blobs()
        before = ws.refined_points(self.did, CA, align=False)
        got = ws.set_refined_point(self.did, CA, "centre")
        self.assertEqual((got.point, got.structure, got.set_id, got.made_by, got.set_at),
                         ("centre", "lines", first.set_id, "semlab.ml.refine 1", first.set_at))
        self.assertNotEqual(got.digest, first.digest)
        self.assertEqual(got.other_digest, first.digest)
        self.assertEqual(self.blobs(), rows0)                                  # not one array rewritten
        self.assertEqual(ws.refined_sets(self.did)["point"].tolist(), ["centre"])
        for s in SITES:
            a = _arrays(self.e, s, self.matrix)
            r = got.sites[s]
            self.assertTrue(np.array_equal(_bits(r.refined_px), _bits(a["centre"])))
            self.assertTrue(np.array_equal(_bits(r.peak_px), _bits(a["peak"])))              # both still there
            move = a["centre"] - a["csv"]
            self.assertTrue(np.allclose(r.move_px, move, rtol=0, atol=1e-9))
            self.assertTrue(np.allclose(r.move_units, move @ a["inv"].T, rtol=1e-9, atol=1e-9))
            self.assertTrue(np.array_equal(r.found, a["found"]))
            self.assertFalse(np.array_equal(r.refined_px[a["found"]], before.sites[s].refined_px[a["found"]]))
        again = ws.set_refined_point(self.did, CA, "centre")
        self.assertEqual(again.digest, got.digest)
        back = ws.set_refined_point(self.did, CA, "peak")
        self.assertEqual(back.digest, first.digest)
        for s in SITES:
            for name in ("refined_px", "move_px", "move_units", "peak_px", "centre_px"):
                self.assertTrue(np.array_equal(_bits(getattr(back.sites[s], name)),
                                               _bits(getattr(before.sites[s], name))), (s, name))
        for bad in ("middle", "", None):
            with self.assertRaises(DataError):
                ws.set_refined_point(self.did, CA, bad)
        # a set stored at the centre: the point not given with the result is derived once, and read back both ways
        ws.set_refined(self.did, CA, self.result("centre"))
        c0 = ws.refined_points(self.did, CA, align=False)
        self.assertEqual(c0.point, "centre")
        p1 = ws.set_refined_point(self.did, CA, "peak")
        a = _arrays(self.e, 1, self.matrix)
        self.assertTrue(np.array_equal(_bits(p1.sites[1].refined_px), _bits(a["peak"])))
        self.assertTrue(np.allclose(p1.sites[1].move_units, (a["peak"] - a["csv"]) @ a["inv"].T, rtol=1e-9, atol=1e-9))
        print("\n[W10 lines] switch: peak -> centre -> peak, %d blob rows untouched, digests %s.. / %s.."
              % (len(rows0), first.digest[:8], got.digest[:8]))

    def test_moves_in_the_table_say_which_point(self):
        """IMG_DX / IMG_DY of the csv's table are the point in use's moves at the found positions; the table says which
        point (attrs image_moves, image_move_points); the other point's moves after a switch; a grid set says ''."""
        ws = self.ws
        ws.set_refined(self.did, CA, self.result())
        a = _arrays(self.e, 1, self.matrix)
        keys = a["keys"]

        def moves():
            t = ws.load_sem(self.did)
            self.assertIn(IMG_DX, t.features)
            df = t.df.set_index("SRCROW")
            return t, df.loc[keys, IMG_DX].to_numpy(), df.loc[keys, IMG_DY].to_numpy()
        t, dx, dy = moves()
        want = ((a["peak"] - a["csv"]) @ a["inv"].T)
        self.assertTrue(np.allclose(dx[a["found"]], want[a["found"], 0], rtol=1e-9, atol=1e-9))
        self.assertTrue(np.isnan(dx[~a["found"]]).all())
        self.assertEqual(t.df.attrs["image_moves"], {CA: {"structure": "lines", "point": "peak"}})
        self.assertEqual(ws.image_move_points(self.did), {CA: "peak"})
        ws.set_refined_point(self.did, CA, "centre")
        t2, dx2, dy2 = moves()
        want2 = ((a["centre"] - a["csv"]) @ a["inv"].T)
        self.assertTrue(np.allclose(dx2[a["found"]], want2[a["found"], 0], rtol=1e-9, atol=1e-9))
        self.assertTrue(np.allclose(dy2[a["found"]], want2[a["found"], 1], rtol=1e-9, atol=1e-9))
        self.assertGreater(float(np.nanmax(np.abs(dy2 - dy))), 0.0)          # the centre is not the peak
        self.assertEqual(t2.df.attrs["image_moves"], {CA: {"structure": "lines", "point": "centre"}})
        self.assertEqual(ws.image_move_points(self.did), {CA: "centre"})
        # a grid set: the point is '' and a switch is refused; refined_lines_site is empty
        ws.set_refined(self.did, CA, _grid(self.e, self.matrix))
        self.assertEqual(ws.image_move_points(self.did), {CA: ""})
        self.assertEqual(ws.load_sem(self.did).df.attrs["image_moves"], {CA: {"structure": "grid", "point": ""}})
        with self.assertRaises(DataError):
            ws.set_refined_point(self.did, CA, "centre")
        self.assertEqual(len(ws.refined_lines_site(self.did, 1, CA)), 0)
        fr = ws.refined_site(self.did, 1, CA)
        self.assertEqual((fr.attrs["structure"], fr.attrs["point"]), ("grid", ""))
        self.assertEqual(ws.refined_points(self.did, CA).sites[1].peak_px, None)

    def test_features_at_the_positions_go_stale_and_hold_again(self):
        """Image features at the positions made at the refined points: stale when the point in use changes (the words
        say was and now), the table not offered and its warning in the load; the point put back: they hold again;
        they say which point they were read at."""
        ws = self.ws
        rs = _roiset()
        ws.set_roi_set(CA, rs)
        ws.set_refined(self.did, CA, self.result())
        keys = np.array(self.e["sites"]["1"]["srcrow"], dtype=np.int64)
        name = "IMG_internal_core_mean"
        table = pd.DataFrame({"SRCROW": keys, "SITE": 1, name: np.linspace(0.0, 1.0, len(keys))})
        sig = {"roiset_digest": rs.digest(), "channels": [CHANNEL], "norm": "raw"}
        got = ws.set_position_features(self.did, CA, table, signature=sig, refined=True, made_by="test")
        self.assertTrue(got)
        self.assertEqual((got.refined_point, got.refined), ("peak", ws.refined_points(self.did, CA).digest))
        self.assertIn(name, ws.load_sem(self.did).features)
        ws.set_refined_point(self.did, CA, "centre")
        t = ws.position_features(self.did, CA)
        self.assertFalse(t)
        self.assertIsNone(t.table)
        self.assertIn("the point in use of the refined points of channel internal was peak, it is centre now", t.stale)
        self.assertEqual(t.refined_point, "peak")
        self.assertFalse(ws.position_feature_sets(self.did)["used"].iloc[0])
        loaded = ws.load_sem(self.did)
        self.assertNotIn(name, loaded.features)
        self.assertTrue(any("no longer hold" in w or "not offered" in w for w in loaded.warnings), loaded.warnings)
        ws.set_refined_point(self.did, CA, "peak")
        t = ws.position_features(self.did, CA)
        self.assertTrue(t, t.stale)
        self.assertIn(name, ws.load_sem(self.did).features)
        # features read at the centre are of the centre
        ws.set_refined_point(self.did, CA, "centre")
        got2 = ws.set_position_features(self.did, CA, table, signature=sig, refined=True)
        self.assertEqual((got2.refined_point, bool(got2)), ("centre", True))
        ws.set_refined_point(self.did, CA, "peak")
        self.assertFalse(ws.position_features(self.did, CA))
        print("\n[W10 lines] features at the positions: stale on a switch (%s), hold when put back"
              % ws.position_features(self.did, CA).stale)

    def test_placement_score_read_at_the_points_goes_stale_on_a_switch(self):
        """A placement score read at the refined points stands on the point in use: a switch makes it stale, said."""
        ws = self.ws
        ws.set_refined(self.did, CA, self.result())
        ws.set_placement_proof(self.did, CA, _score(SITES), refined=True)
        self.assertTrue(ws.placement_proof(self.did, CA).stale == "")
        ws.set_refined_point(self.did, CA, "centre")
        self.assertIn("the point in use of the refined points of channel internal was peak, it is centre now",
                      ws.placement_proof(self.did, CA).stale)
        ws.set_refined_point(self.did, CA, "peak")
        self.assertEqual(ws.placement_proof(self.did, CA).stale, "")


class ReopenTest(_Fsw):
    def test_saved_closed_reopened(self):
        """The done-when of E-541: points, point in use, centre_by, sentence, mean lines and the direction come back
        equal from a workspace closed and opened again; a switch made before closing is kept."""
        ws = self.ws
        ws.set_refined(self.did, CA, self.result(), made_by="semlab.ml.refine 1")
        ws.set_direction(self.did, CA, _direction(), made_by="semlab.ml.fswlines 1")
        ws.set_refined_point(self.did, CA, "centre")
        was = ws.refined_points(self.did, CA, align=False)
        was_dir = ws.direction(self.did, CA)
        ws.close()
        type(self).ws = Workspace(self.path)
        try:
            ws = self.ws
            now = ws.refined_points(self.did, CA, align=False)
            self.assertEqual((now.structure, now.point, now.digest, now.made_by, now.set_at, now.point_set_at),
                             (was.structure, "centre", was.digest, was.made_by, was.set_at, was.point_set_at))
            self.assertEqual(now.lines["sentence"], was.lines["sentence"])
            self.assertEqual((now.lines["centre_by"], now.lines["strip_half"]), ("mean", 4.0))
            for s in SITES:
                for name in ("refined_px", "move_units", "peak_px", "centre_px", "amp", "line_kind"):
                    self.assertTrue(np.array_equal(_bits(getattr(now.sites[s], name)),
                                                   _bits(getattr(was.sites[s], name))), (s, name))
            self.assertEqual(ws.direction(self.did, CA), was_dir)
            d = ws.direction(self.did, CA)
            self.assertEqual((d.sign_y, d.sign_x, d.decided, d.by, d.check), (-1.0, 1.0, True, "score", "GLR_FSW_L0"))
            self.assertEqual(d.scores[(-1.0, 1.0)], (0.81, 0.25))
            self.assertEqual(d.signs(), (-1.0, 1.0))
        finally:
            pass


class DirectionTest(_Fsw):
    def test_set_read_clear(self):
        ws = self.ws
        self.assertIsNone(ws.direction(self.did, CA))
        rec = ws.set_direction(self.did, CA, _direction("given"), made_by="the Place page")
        self.assertEqual((rec.by, rec.made_by, rec.carearea, rec.dataset_id), ("user", "the Place page", CA, self.did))
        self.assertEqual(len(rec.scores), 4)
        self.assertTrue(rec.set_at)
        # None: the csv's only care area; replaced, not added
        spac = {"sign_y": 1, "sign_x": -1, "decided_y": True, "decided_x": False, "by": "spacings", "scores": {},
                "check": "", "words": "the spacings fit one way better by 31 %"}
        rec2 = ws.set_direction(self.did, None, spac)
        self.assertEqual((rec2.sign_y, rec2.sign_x, rec2.decided_y, rec2.decided_x, rec2.decided, rec2.by),
                         (1.0, -1.0, True, False, False, "spacings"))
        self.assertEqual(rec2.signs(), (1.0, None))
        self.assertEqual(rec2.scores, {})
        self.assertEqual(ws.direction(self.did).words, spac["words"])
        # cannot tell: the signs are the default, not decided, the words say so
        ct = ws.set_direction(self.did, CA, dict(spac, by="", decided_y=False, words="cannot tell: the score is under chance"))
        self.assertEqual((ct.by, ct.decided, ct.signs()), ("cannot tell", False, (None, None)))
        self.assertEqual(ws.set_direction(self.did, CA, dict(spac, by="user")).by, "user")
        self.assertTrue(ws.clear_direction(self.did, CA))
        self.assertFalse(ws.clear_direction(self.did, CA))
        self.assertIsNone(ws.direction(self.did, CA))

    def test_bad_directions_are_refused(self):
        good = {"sign_y": 1, "sign_x": 1, "decided_y": True, "decided_x": True, "by": "score"}
        for bad in (dict(good, sign_y=0), dict(good, sign_x=2.5), dict(good, sign_y="up"), dict(good, by="guess"),
                    dict(good, scores={(1, 1): "high"}), None):
            with self.assertRaises(DataError):
                self.ws.set_direction(self.did, CA, bad)
            with self.assertRaises(DataError):
                direction_request(bad)
        self.assertIsNone(self.ws.direction(self.did, CA))

    def test_a_direction_survives_a_refinement_and_its_clearing(self):
        """It is a fact of the csv and care area, not of one refinement: refining again or clearing the points leaves it."""
        ws = self.ws
        ws.set_direction(self.did, CA, _direction())
        ws.set_refined(self.did, CA, self.result())
        ws.clear_refined(self.did, CA)
        self.assertTrue(ws.direction(self.did, CA).decided)


class OldWorkspaceTest(_Fsw):
    OLD_SET = """CREATE TABLE refine_set (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  dataset_id INTEGER NOT NULL REFERENCES sem_dataset(id) ON DELETE CASCADE, carearea TEXT NOT NULL DEFAULT '',
  channel TEXT NOT NULL, best_col REAL NOT NULL, best_row REAL NOT NULL, placement_json TEXT NOT NULL,
  made_by TEXT NOT NULL DEFAULT '', version TEXT NOT NULL, set_at TEXT NOT NULL, digest TEXT NOT NULL,
  info_json TEXT NOT NULL DEFAULT '{}', UNIQUE (dataset_id, carearea, channel))"""
    OLD_SITE = """CREATE TABLE refine_site (
  set_id INTEGER NOT NULL REFERENCES refine_set(id) ON DELETE CASCADE, site INTEGER NOT NULL, n INTEGER NOT NULL,
  offset_x REAL NOT NULL, offset_y REAL NOT NULL, files_json TEXT NOT NULL,
  srcrow BLOB NOT NULL, refined_px BLOB NOT NULL, move_px BLOB NOT NULL, move_units BLOB NOT NULL,
  match BLOB NOT NULL, found BLOB NOT NULL, PRIMARY KEY (set_id, site))"""

    def test_schema_13_opens_and_its_grid_set_reads_as_before(self):
        """A workspace of schema 13 (refine tables without the lines columns, no direction table) holding a grid set:
        opens at 14 with the set read the same (bits, digest, structure grid, point ''); a set of the kind lines can
        then be kept and switched, and a direction."""
        ws = self.ws
        ws.set_refined(self.did, CA, _grid(self.e, self.matrix), made_by="old")
        was = ws.refined_points(self.did, CA, align=False)
        ws.close()
        con = sqlite3.connect(self.path + "/semlab.sqlite")
        sets = con.execute("SELECT id, dataset_id, carearea, channel, best_col, best_row, placement_json, made_by, "
                           "version, set_at, digest, info_json FROM refine_set").fetchall()
        sites = con.execute("SELECT set_id, site, n, offset_x, offset_y, files_json, srcrow, refined_px, move_px, "
                            "move_units, match, found FROM refine_site").fetchall()
        con.execute("PRAGMA foreign_keys=OFF")
        for t in ("refine_site", "refine_set", "lines_direction"):
            con.execute("DROP TABLE %s" % t)
        con.execute(self.OLD_SET)
        con.execute(self.OLD_SITE)
        con.executemany("INSERT INTO refine_set VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", sets)
        con.executemany("INSERT INTO refine_site VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", sites)
        con.execute("UPDATE meta SET value = '13' WHERE key = 'schema_version'")
        con.commit()
        con.close()
        type(self).ws = Workspace(self.path)
        ws = self.ws
        self.assertEqual(ws._one("SELECT value FROM meta WHERE key = 'schema_version'")[0], "17")
        now = ws.refined_points(self.did, CA, align=False)
        self.assertEqual((now.structure, now.point, now.lines, now.digest, now.made_by), ("grid", "", None, was.digest, "old"))
        for s in SITES:
            for name in ("refined_px", "move_px", "move_units", "match"):
                self.assertTrue(np.array_equal(_bits(getattr(now.sites[s], name)), _bits(getattr(was.sites[s], name))))
            self.assertIsNone(now.sites[s].peak_px)
        self.assertIsNone(ws.direction(self.did, CA))
        ws.set_refined(self.did, CA, self.result())
        self.assertEqual(ws.set_refined_point(self.did, CA, "centre").point, "centre")
        ws.set_direction(self.did, CA, _direction())
        self.assertTrue(ws.direction(self.did, CA).decided)
        print("\n[W10 lines] schema 13 workspace: opens at 14, grid set unchanged, lines + direction kept after")


class PureTest(unittest.TestCase):
    def test_pack_roundtrip_and_digests(self):
        """The pure parts: a request read from a mapping, packed, unpacked at either point (the base moves of one,
        the alternative of the other), the digest of the point in use."""
        from semlab.data.refined import BLOBS, LINES_BLOBS, other_moves, pack, unpack
        root, truth = _tree()
        e = truth["csv"][CSV]
        m = np.array(e["careareas"][CA]["placement"]["matrix"])
        req = refine_request(_lines(e, m, as_mapping=True))
        self.assertEqual((req.structure, req.point), ("lines", "peak"))
        s = req.sites[0]
        alt = other_moves(s, "peak", m)
        b = pack(s, alt)
        blobs = [b[k] for k in BLOBS + LINES_BLOBS]
        n = len(s.srcrow)
        at_peak = unpack(1, n, blobs, "", "peak", "peak")
        at_centre = unpack(1, n, blobs, "", "centre", "peak")
        self.assertTrue(np.array_equal(_bits(at_peak.move_px), _bits(s.move_px)))
        self.assertTrue(np.array_equal(_bits(at_peak.refined_px), _bits(s.peak_px)))
        self.assertTrue(np.array_equal(_bits(at_centre.refined_px), _bits(s.centre_px)))
        self.assertTrue(np.array_equal(_bits(at_centre.move_px), _bits(alt[0])))
        self.assertTrue(np.array_equal(_bits(at_centre.move_units), _bits(alt[1])))
        self.assertTrue(np.array_equal(_bits(at_centre.peak_px), _bits(s.peak_px)))
        gp = pack(s)                                              # no alt: the lines blobs stay empty (a grid site)
        self.assertEqual([len(gp[k]) for k in LINES_BLOBS], [0] * 6)
        grid = unpack(1, n, [gp[k] for k in BLOBS + LINES_BLOBS], "", "", "")
        self.assertIsNone(grid.peak_px)
        self.assertEqual(sorted(POINTS), ["centre", "peak"])
        self.assertEqual(refine_request(_grid(e, m)).structure, "grid")
        self.assertEqual(refine_request(_grid(e, m)).point, "")


if __name__ == "__main__":
    unittest.main()
