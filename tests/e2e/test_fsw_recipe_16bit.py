"""The lines pipeline on 16-bit images (decision D-60: the owner's images are 16-bit, 2000 x 2000 px, 90 sites a wafer;
plan item W12-qa-16bit), beside the same preset in 8 bit with the same seed.

Presets `fsw_recipe` (8-bit tiff) and `fsw_recipe_16bit` (mode I;16): the same float images, csv, TEM and truth points, the 16-bit
ones written with a dark level, a span of 42,000 counts, a read noise (`tools/synth/fsw.py` `quantise`), so they are NOT the 8-bit
bytes times 257. Both are run through the public calls the 8-bit fixture test (`test_fsw_recipe_fixture.py`) and builder-ml's
`tests/ml/test_recipe.py` use:

1. the fixture itself: mode, dtype, the dark level, not 257 x the 8-bit image, the same csv bytes and truth points;
2. SumEx written at scan (`Workspace.scan_source(sum_external=True)`): float32, the mean of four Topography images, exact;
3. FSW lines found per site by `csvjob.apply_to_csv` (counts; x and y against the truth's `mid_x`, `peak_y` within the bounds of
   `tests/ml/test_fswlines.py`);
4. the per-site gate: planted refusals (cases b, c) refused, clean sites passed, the refusal of case d; the chance level;
5. the image features and `apply_to_csv`'s verdict per csv (state, stage, sites done and skipped);
6. `compare_with_images` at LOWO and LODO on the preset's TEM rows, A / B / C, beside qa's perfect reader.

THE ENVIRONMENT VARIABLE THIS FILE READS IS `SEMLAB_RECIPE_SEED` (default 11, as builder-ml's `tests/ml/test_recipe.py`); it is the
seed of both fixtures (8-bit and 16-bit). `SEMLAB_FSW_SEED` (default 7) is read only by builder-ml's `tests/ml/test_fswlines.py` (the plain
`fsw` preset), so setting it changes none of this file's numbers (the `fsw_16bit` test here uses the same SEMLAB_RECIPE_SEED). Every number is printed 8-bit beside 16-bit
(`[16bit ...]` lines); a test that fails keeps its assertion and names what differs (the handoff's Requests).
"""
import os
import time
import unittest

import numpy as np
import pandas as pd
from PIL import Image

from tests.e2e import _support as S

SEED = int(os.environ.get("SEMLAB_RECIPE_SEED", "11"))
CHECK = "GLR_FSW_L0"
ROI_X = (0, 0, 1293, 825)       # one ROI per projection for the whole csv, as builder-ml's test: the y one starts right of the
ROI_Y = (80, 0, 1200, 825)      # widest anchor box and ends inside the narrowest image
SIZE = (1381, 831)
DATA_BAR = 8
IMAGE_FEATURE = "IMG_Internal_strip3_minus_dn"
PLAIN_FEATURE = "IMG_Internal_strip3_mean"
# tests/ml/test_fswlines.py (the 8-bit bounds): x 99th percentile of |error| <= 0.5, none over 1.0, median <= 0.15; peak y mean
# within 0.3, median <= 0.5, 95th percentile <= 1.3, none over 5; lines lost at level 2 <= 2
X_P99, X_MAX, X_MEDIAN = 0.5, 1.0, 0.15
Y_MEAN, Y_MEDIAN, Y_P95, Y_MAX, LOST_MAX = 0.3, 0.5, 1.3, 5.0, 2
TOPO = ("Topography1", "Topography2", "Topography3", "Topography4")
PRESET = {8: "fsw_recipe", 16: "fsw_recipe_16bit"}
_C = {}                          # cache: results of the runs
_TABLE = []                      # the side-by-side lines, printed at the end


def need():
    """The product's pieces (skip when a name is not there yet)."""
    if "mods" not in _C:
        S.need("semlab.ml", "CsvJob", "CsvSite", "compare_with_images", "SelectionConfig", "ValidationConfig")
        S.need("semlab.data", "Workspace", "SUM_EXTERNAL", "load_image_array")
        S.need("semlab.ml.posfeat", "RoiBox", "RoiSet")
        _C["mods"] = True
    return True


def modules():
    if "m" not in _C:
        import semlab.ml as ml
        from semlab.data import placement as P
        from semlab.ml import csvjob as cj
        from semlab.ml import profiles as pf
        from semlab.ml.posfeat import RoiBox, RoiSet
        _C["m"] = (ml, P, cj, pf, RoiBox, RoiSet)
    return _C["m"]


def fixture(bits):
    root, truth = S.fixture(PRESET[bits], SEED)
    return root, truth["fsw_recipe"]


def image_of(root, tr, name, site, channel="Internal_Site_%d_.tiff"):
    folder = os.path.join(root, *tr["csv"][name]["image_folder"].split("/"))
    return os.path.join(folder, channel % site)


def make_job(bits, name, sites=None, **kw):
    """The csv's job as builder-ml's `make_job` makes it (its ROIs, the 1 nm per pixel size, the Internal channel)."""
    ml, P, cj, pf, RoiBox, RoiSet = modules()
    root, tr = fixture(bits)
    e = tr["csv"][name]
    df = pd.read_csv(os.path.join(root, *e["path"].split("/")))
    roiset = RoiSet("LE500", (60.0, 60.0), (RoiBox("strip3", -4.5, -1.5, 4.5, 1.5), RoiBox("dn", -4.5, -11.5, 4.5, -8.5)), "",
                    (("strip3", "dn"),))
    cs = []
    for s in sorted(e["sites"], key=int):
        if sites is not None and int(s) not in sites:
            continue
        se = e["sites"][s]
        srcrow = np.array(se["srcrow"])
        d = df.iloc[srcrow]
        frame = pd.DataFrame({"WAFERXREL": d["WAFERXREL"].to_numpy(float), "WAFERYREL": d["WAFERYREL"].to_numpy(float),
                              "ROW": np.array(se["row"]), "COL": np.array(se["col"])})
        path = image_of(root, tr, name, int(s))
        with Image.open(path) as im:
            img = np.asarray(im).astype(np.float64)[:-DATA_BAR].astype(np.float32)
        cs.append(ml.CsvSite(int(s), frame, srcrow, d[CHECK].to_numpy(float), img, {"Internal": img}))
    unit_nm = 1000.0 if e["unit"] == "um" else 1e6
    return ml.CsvJob(name, "LE500", cs, tuple(e["image_size"]), pf.arithmetic_of(P), unit_nm, CHECK, roiset, ["Internal"],
                     "Internal", **dict(dict(roi_x=ROI_X, roi_y=ROI_Y, pixel_sizes=[1.0], expect_size=SIZE), **kw))


def result(bits, name):
    """`apply_to_csv` of the csv, once a process per depth; the seconds it took are kept."""
    key = (bits, name)
    if key not in _C:
        _, _, cj, _, _, _ = modules()
        job = make_job(bits, name)
        t0 = time.perf_counter()
        _C[key] = cj.apply_to_csv(job)
        _C[key].wall = time.perf_counter() - t0
    return _C[key]


def line(text):
    _TABLE.append(text)
    print(text, flush=True)


def tearDownModule():
    _C.clear()


class FixtureTest(unittest.TestCase):
    def test_the_16bit_fixture_is_the_same_scene_in_other_gray_levels(self):
        need()
        root8, tr8 = fixture(8)
        root16, tr16 = fixture(16)
        # the csv and the truth points are the same bytes / lists; the stored image numbers are on their own files
        for name in sorted(tr8["csv"]):
            p8 = os.path.join(root8, *tr8["csv"][name]["path"].split("/"))
            p16 = os.path.join(root16, *tr16["csv"][name]["path"].split("/"))
            with open(p8, "rb") as a, open(p16, "rb") as b:
                self.assertEqual(a.read(), b.read(), name)
            for s in ("1", "2", "3", "4"):
                a, b = tr8["csv"][name]["sites"][s], tr16["csv"][name]["sites"][s]
                for key in ("mid_x", "top_y", "peak_y", "csv_px", "signal", "srcrow", "col", "row", "roi_px"):
                    self.assertEqual(a[key], b[key], (name, s, key))
            self.assertEqual(tr16["csv"][name]["bits"], 16)
            self.assertEqual(tr8["csv"][name]["bits"], 8)
        self.assertEqual(tr8["tem"]["by_csv"]["LOT11_W01"]["positions"]["tem"], tr16["tem"]["by_csv"]["LOT11_W01"]["positions"]["tem"])
        # the files
        a8 = np.asarray(Image.open(image_of(root8, tr8, "LOT11_W01", 1))).astype(np.float64)
        with Image.open(image_of(root16, tr16, "LOT11_W01", 1)) as im:
            self.assertEqual(im.mode, "I;16")
            a16 = np.asarray(im)
        self.assertEqual(a16.dtype, np.uint16)
        self.assertEqual(a16.shape, a8.shape)
        body = slice(0, -DATA_BAR)
        self.assertGreater(int(a16[body].min()), 500, "a dark level: not zero")
        self.assertGreater(int(a16.max()), 40000)
        self.assertLess(int(a16.max()), 65535, "the 16-bit image does not clip")
        self.assertGreater(float((a16[body] % 257).astype(bool).mean()), 0.95, "not an 8-bit image times 257")
        self.assertGreater(len(np.unique(a16[body])), 20 * len(np.unique(a8[body])), "finer levels than 8-bit steps")
        c = float(np.corrcoef(a8[body].ravel(), a16[body].astype(np.float64).ravel())[0, 1])
        self.assertGreater(c, 0.99)                 # the same scene
        ratio = float(a16[body].astype(np.float64).std() / a8[body].std())
        self.assertGreater(abs(ratio / 257.0 - 1.0), 0.1, "its spread is not 257 x the 8-bit's")
        line("[16bit fixture] LOT11_W01 site 1 Internal: 8-bit min %d max %d (clipped share %.4f) | 16-bit min %d max %d, "
             "%d levels against %d; sd ratio %.1f (x257 would be 257); corr of the two %.4f"
             % (a8[body].min(), a8.max(), float((a8 == 255).mean()), a16[body].min(), a16.max(), len(np.unique(a16[body])),
                len(np.unique(a8[body])), ratio, c))


    def test_the_fsw_preset_in_16_bit_is_the_same_scene_too(self):
        root8, t8 = S.fixture("fsw", SEED)
        root16, t16 = S.fixture("fsw_16bit", SEED)
        a, b = t8["fsw"], t16["fsw"]
        self.assertEqual(sorted(a["csv"]), sorted(b["csv"]))
        for name in a["csv"]:
            with open(os.path.join(root8, *a["csv"][name]["path"].split("/")), "rb") as x, \
                    open(os.path.join(root16, *b["csv"][name]["path"].split("/")), "rb") as y:
                self.assertEqual(x.read(), y.read(), name)
            for s in a["csv"][name]["sites"]:
                for key in ("mid_x", "top_y", "peak_y", "csv_px", "srcrow"):
                    self.assertEqual(a["csv"][name]["sites"][s][key], b["csv"][name]["sites"][s][key], (name, s, key))
            self.assertEqual((a["csv"][name]["bits"], b["csv"][name]["bits"]), (8, 16))
            path = os.path.join(root16, *b["csv"][name]["image_folder"].split("/"), "Internal_Site_1_.tiff")
            with Image.open(path) as im:
                self.assertEqual(im.mode, "I;16")
                self.assertEqual(im.size, tuple(b["csv"][name]["image_size"]))
        self.assertTrue(all(f["bits"] == 16 and f["dark_counts"] > 1000 for f in b["files"]))
        self.assertTrue(all(f["bits"] == 8 and "dark_counts" not in f for f in a["files"]))
        self.assertEqual(t16["preset"], "fsw_16bit")
        self.assertEqual(t8["preset"], "fsw")


class SumExTest(unittest.TestCase):
    """SumEx written at scan: the mean of the site's four Topography images, float32, exact for 16-bit."""

    def test_sumex_at_scan_is_the_exact_mean_in_both_depths(self):
        need()
        from semlab.data import SUM_EXTERNAL, Workspace, load_image_array
        out = {}
        for bits in (8, 16):
            root, tr = fixture(bits)
            folder = os.path.join(root, *tr["csv"]["LOT11_W01"]["image_folder"].split("/"))
            work = S.tmpdir("semlab-sumex16-")
            ws = Workspace(os.path.join(work, "ws"))
            self.addCleanup(ws.close)
            sid = ws.add_source(folder)
            t0 = time.perf_counter()
            rep = ws.scan_source(sid, sum_external=True).sum_external
            dt = time.perf_counter() - t0
            self.assertEqual((rep["computed"], rep["cached"]), (3, 0), rep)          # site 2 lacks Topography3 (case e)
            self.assertEqual(len(rep["lacking"]), 1)
            size = 0
            for site in (1, 3, 4):
                parts = [np.asarray(Image.open(os.path.join(folder, "%s_Site_%d.tiff" % (t, site)))).astype(np.float64)
                         for t in TOPO]
                exact = (parts[0] + parts[1] + parts[2] + parts[3]) / 4.0
                ch = ws.site_channels(site, folder=folder).set_index("channel")
                path = ch.loc[SUM_EXTERNAL, "path"]
                self.assertTrue(os.path.isfile(path), path)
                size += os.path.getsize(path)
                back = load_image_array(path)
                self.assertEqual(back.dtype, np.float32)
                np.testing.assert_array_equal(back.astype(np.float64), exact, err_msg="bits %d site %d" % (bits, site))
                np.testing.assert_array_equal(ws.read_channel(site, SUM_EXTERNAL, folder=folder), back)
                if bits == 16:
                    self.assertGreater(float(back.max()), 4 * 255.0, "a 16-bit mean is above the 8-bit range")
                    self.assertGreater(float(back.max()), 20000.0)
                    # an overflow of a uint16 sum of four (above 65535) would wrap: the true sum is above it somewhere
                    self.assertGreater(float((exact * 4.0).max()), 65535.0)
                out[(bits, site)] = exact
            self.assertEqual(sorted(ch for ch in ws.site_channels(2, folder=folder)["channel"])[-1], "topo4")
            line("[16bit sumex] %d-bit: 3 sites in %.2f s, files %.2f MB (%.2f MB a site); mean max %.1f"
                 % (bits, dt, size / 1e6, size / 3e6, max(float(v.max()) for k, v in out.items() if k[0] == bits)))
        # the same scene: the 16-bit mean follows the 8-bit one
        c = float(np.corrcoef(out[(8, 1)].ravel(), out[(16, 1)].ravel())[0, 1])
        self.assertGreater(c, 0.99)


def _errors(bits, name):
    """Per site of the csv: (x errors, y errors, lost) of the refined peak points against the truth's, lines drawn only."""
    _, tr = fixture(bits)
    res = result(bits, name)
    out = {}
    if res.state != "done":
        return out
    for rs, pts in zip(res.refined.sites, res.refined.lines.points):
        se = tr["csv"][name]["sites"][str(rs.site)]
        mid = np.array([np.nan if v is None else v for v in se["mid_x"]], dtype=float)
        pk = np.array([np.nan if v is None else v for v in se["peak_y"]], dtype=float)
        drawn = np.isfinite(pk)
        ok = drawn & rs.found
        ex = pts.peak_px[ok, 0] - mid[ok]
        ey = pts.peak_px[ok, 1] - pk[ok]
        out[rs.site] = (ex, ey, int((drawn & ~rs.found).sum()))
    return out


def _stats(e):
    a = np.abs(e)
    return "%.2f/%.2f/%.2f" % (np.median(a), np.percentile(a, 95), a.max())


class LinesTest(unittest.TestCase):
    def test_lines_found_per_site_counts_and_positions_against_the_truth(self):
        need()
        _, tr = fixture(16)
        bad = []
        for name in sorted(tr["csv"]):
            if name == "LOT11_W05":
                continue                                    # case d: refused before any line is looked for
            r8, r16 = result(8, name), result(16, name)
            self.assertEqual((r16.state, r16.stage), (r8.state, r8.stage), name)
            self.assertEqual((r16.lines_found, r16.lines_asked), (r8.lines_found, r8.lines_asked), name)
            e8, e16 = _errors(8, name), _errors(16, name)
            self.assertEqual(sorted(e8), sorted(e16), name)
            for s in sorted(e16):
                x8, y8, l8 = e8[s]
                x16, y16, l16 = e16[s]
                line("[16bit lines] %s s%d  found %d/%d (8-bit %d/%d)  lost %d (%d) | |dx| med/p95/max 16 %s  8 %s | "
                     "|dy| med/p95/max 16 %s  8 %s | dy mean %+.2f (%+.2f)"
                     % (name, s, len(x16), len(x16) + l16, len(x8), len(x8) + l8, l16, l8, _stats(x16), _stats(x8),
                        _stats(y16), _stats(y8), y16.mean(), y8.mean()))
                try:
                    self.assertEqual(len(x16), len(x8), "same lines found")
                    if "c_fewer_lines" in tr["csv"][name]["sites"][str(s)]["cases"]:
                        # 28 of 30 lines in the image: the csv's rows land one pair off (the gate skips the site); the
                        # truth has no line for the 2 x 20 rows not drawn, so no position bound is asked of this site
                        self.assertEqual(l16, l8)
                        continue
                    self.assertLessEqual(l16, LOST_MAX)
                    self.assertLessEqual(float(np.percentile(np.abs(x16), 99)), X_P99)
                    self.assertLessEqual(float(np.abs(x16).max()), X_MAX)
                    self.assertLessEqual(float(np.median(np.abs(x16))), X_MEDIAN)
                    self.assertLessEqual(abs(float(y16.mean())), Y_MEAN)
                    self.assertLessEqual(float(np.median(np.abs(y16))), Y_MEDIAN)
                    self.assertLessEqual(float(np.percentile(np.abs(y16), 95)), Y_P95)
                    self.assertLessEqual(float(np.abs(y16).max()), Y_MAX)
                except AssertionError as e:
                    bad.append((name, s, str(e)))
        self.assertEqual(bad, [])


class GateTest(unittest.TestCase):
    def test_the_per_site_gate_on_16_bit_images(self):
        need()
        _, tr = fixture(16)
        wrong, rows = [], []
        for name in sorted(tr["csv"]):
            if name == "LOT11_W05":
                continue
            r8, r16 = result(8, name), result(16, name)
            g8 = {g.site: g for g in r8.gates}
            g16 = {g.site: g for g in r16.gates}
            self.assertEqual(sorted(g8), sorted(g16), name)
            for s in sorted(g16):
                exp = tr["csv"][name]["sites"][str(s)]["gate"]["expected"]
                got = "pass" if g16[s].passed else "fail"
                t8 = fixture(8)[1]["csv"][name]["sites"][str(s)]["gate"]
                t16 = tr["csv"][name]["sites"][str(s)]["gate"]
                line("[16bit gate] %s s%d expected %s | 16-bit %s score %.3f chance %.3f (truth r %.3f, chance %.3f) | "
                     "8-bit %s score %.3f chance %.3f (truth r %.3f, chance %.3f)"
                     % (name, s, exp, got, g16[s].score, g16[s].chance, t16["abs_r"], t16["chance_p99"],
                        "pass" if g8[s].passed else "fail", g8[s].score, g8[s].chance, t8["abs_r"], t8["chance_p99"]))
                rows.append((name, s, exp, got, "pass" if g8[s].passed else "fail"))
                if got != exp:
                    wrong.append((name, s, exp, got, g16[s].reason))
            if name == "LOT11_W02":
                self.assertEqual(sorted(r16.sites_skipped), [3], r16.sites_skipped)          # b
            if name == "LOT11_W04":
                self.assertEqual(sorted(r16.sites_skipped), [2], r16.sites_skipped)          # c
                self.assertIn("the csv has 30 rows, the image shows 28 lines", r16.sites_skipped[2])
        n_clean = sum(1 for r in rows if r[2] == "pass")
        line("[16bit gate] %d sites (W05 refused whole), %d clean, %d differ from the truth, %d differ from the 8-bit verdict"
             % (len(rows), n_clean, len(wrong), sum(1 for r in rows if r[3] != r[4])))
        self.assertEqual(wrong, [])

    def test_the_refusal_of_another_image_size_and_the_cases(self):
        need()
        d8, d16 = result(8, "LOT11_W05"), result(16, "LOT11_W05")
        self.assertEqual((d16.state, d16.stage), ("refused", "input"))
        self.assertEqual((d8.state, d8.stage), (d16.state, d16.stage))
        self.assertIn("another image size", d16.reason)
        a, e = result(16, "LOT11_W03"), result(16, "LOT11_W01")
        self.assertEqual((a.state, a.sites_done), ("done", [1, 2, 3, 4]))
        self.assertTrue(a.fit.direction.decided_y)
        self.assertEqual(e.sites_done, [1, 2, 3, 4])


class FeaturesTest(unittest.TestCase):
    def test_image_features_carry_the_same_information_in_other_units(self):
        need()
        _, tr = fixture(16)
        ratios = []
        for name in sorted(tr["csv"]):
            if name == "LOT11_W05":
                continue
            t8, t16 = result(8, name).features.table, result(16, name).features.table
            self.assertEqual(sorted(t8["SITE"].unique()), sorted(t16["SITE"].unique()), name)
            self.assertEqual(len(t8), len(t16), name)
            m = t8.merge(t16, on=["SITE", "SRCROW"], suffixes=("_8", "_16"))
            self.assertEqual(len(m), len(t8))
            for feat in (IMAGE_FEATURE, PLAIN_FEATURE):
                a, b = m[feat + "_8"].to_numpy(float), m[feat + "_16"].to_numpy(float)
                ok = np.isfinite(a) & np.isfinite(b)
                r = float(np.corrcoef(a[ok], b[ok])[0, 1])
                slope = float(np.polyfit(a[ok], b[ok], 1)[0])
                sd_ratio = float(b[ok].std() / a[ok].std())
                if feat == IMAGE_FEATURE:
                    ratios.append(sd_ratio)
                line("[16bit features] %s %s: n %d, r(8, 16) %.4f, 16-bit sd %.1f vs 8-bit sd %.3f -> sd ratio %.1f "
                     "(slope %.1f; mean %.1f vs %.2f)" % (name, feat, int(ok.sum()), r, b[ok].std(), a[ok].std(), sd_ratio,
                                                           slope, b[ok].mean(), a[ok].mean()))
                # the plain strip mean carries each image's own dark level (16-bit: 1200 to 3000 counts drawn per image, a
                # spread of the order of its own sd), gain and the slow trend: it follows the 8-bit one less (r 0.84 to 0.98
                # over wafers and two seeds); the strip minus the ground under it cancels them (r 0.9994 and over)
                self.assertGreater(r, 0.99 if feat == IMAGE_FEATURE else 0.5, (name, feat))
        # the value of a feature scales with the bit depth: a model trained on one depth cannot read the other
        line("[16bit features] image feature sd, 16-bit over 8-bit: %s (one 8-bit gray level is 1; x257 would be 257)"
             % ", ".join("%.0f" % v for v in ratios))
        self.assertTrue(all(v > 50 for v in ratios), "a feature in gray units scales with the depth (documented, not a fault)")


def _compare_rows(bits):
    _, tr = fixture(bits)
    tem = tr["tem"]["by_csv"]
    rows = []
    case_dies = {("LOT11_W02", 3), ("LOT11_W04", 2), ("LOT11_W01", 2)}
    for name in sorted(tr["csv"]):
        e = tr["csv"][name]
        if name not in tem or e["held_out"] or name == "LOT11_W05":
            continue
        ft = result(bits, name).features.table
        key = {(int(s), int(r)): i for i, (s, r) in enumerate(zip(ft["SITE"], ft["SRCROW"]))}
        pos = tem[name]["positions"]
        for i in range(len(pos["tem"])):
            s, r = int(pos["site"][i]), int(pos["srcrow"][i])
            if (name, s) in case_dies or (s, r) not in key:
                continue
            k = key[(s, r)]
            die = e["sites"][str(s)]["die"]
            rows.append({"LOTID": "LOT11", "WAFERID": name, "XINDEX": die[0], "YINDEX": die[1], "SITE": s,
                         "TEM": pos["tem"][i], "GL": pos["gl"][i], "IMG_true": pos["image_true"][i],
                         IMAGE_FEATURE: ft[IMAGE_FEATURE].iloc[k], PLAIN_FEATURE: ft[PLAIN_FEATURE].iloc[k]})
    return pd.DataFrame(rows)


class CompareTest(unittest.TestCase):
    def test_compare_with_images_at_lowo_and_lodo_in_both_depths(self):
        need()
        ml = modules()[0]
        got = {}
        for bits in (8, 16):
            _, tr = fixture(bits)
            ref = tr["reference"]["perfect_reader"]
            df = _compare_rows(bits)
            self.assertEqual(len(df), tr["reference"]["n_rows"], bits)
            for scheme in ("LOWO", "LODO"):
                cfg = ml.ValidationConfig(scheme=scheme, selection=ml.SelectionConfig(method="none"))
                real = ml.compare_with_images(df, ["GL"], [IMAGE_FEATURE], cfg)
                perfect = ml.compare_with_images(df, ["GL"], ["IMG_true"], cfg)
                plain = ml.compare_with_images(df, ["GL"], [PLAIN_FEATURE], cfg)
                got[(bits, scheme)] = dict(real=real, perfect=perfect, plain=plain, ref=ref, n=real.n)
        bad = []
        for scheme in ("LOWO", "LODO"):
            for bits in (8, 16):
                g = got[(bits, scheme)]
                real, perfect, plain, ref = g["real"], g["perfect"], g["plain"], g["ref"]
                r, p = real.table["rmse"].tolist(), perfect.table["rmse"].tolist()
                qa_gl, qa_img = ref["gl"][scheme]["rmse"], ref["image_true"][scheme]["rmse"]
                line("[16bit compare] %s %2d-bit n %d, %d folds: A %.3f (qa %.3f) | B %.3f [%.3f, %.3f] | C %.3f | perfect B %.3f "
                     "(qa %.3f) | plain B %.3f | B-A %+.3f, %d of %d folds lower, %s"
                     % (scheme, bits, real.n, real.n_folds, r[0], qa_gl, r[1], real.table["rmse_lo"][1], real.table["rmse_hi"][1],
                        r[2], p[1], qa_img, plain.table["rmse"][1], real.tests["mean_diff"][0], real.tests["improved"][0],
                        real.n_folds, "exceeds the spread" if real.tests["exceeds"][0] else "within the spread"))
                try:
                    self.assertLess(abs(r[0] - qa_gl) / qa_gl, 0.02)
                    self.assertLess(abs(p[1] - qa_img) / qa_img, 0.02)
                    self.assertLess(r[1], r[0])
                    self.assertLess(r[1], 1.05 * qa_img)
                    self.assertTrue(real.tests["exceeds"][0], real.verdicts["B"])
                    self.assertGreater(plain.table["rmse"][1], plain.table["rmse"][0])
                except AssertionError as e:
                    bad.append((scheme, bits, str(e)))
            a, b = got[(8, scheme)]["real"].table["rmse"], got[(16, scheme)]["real"].table["rmse"]
            line("[16bit compare] %s B 16-bit over 8-bit %.3f, A %.3f, C %.3f (1.000 = the same)"
                 % (scheme, b[1] / a[1], b[0] / a[0], b[2] / a[2]))
            self.assertLess(abs(b[1] / a[1] - 1.0), 0.05, "the real pipeline's B reads the same on both depths")
        self.assertEqual(bad, [])


class DepthOfAModelTest(unittest.TestCase):
    """A feature in gray units scales with the bit depth. What the product says when a model of one depth meets the other."""

    def test_a_model_trained_on_8_bit_features_meets_16_bit_features(self):
        need()
        ml = modules()[0]
        from semlab.ml.validate import predict
        d8, d16 = _compare_rows(8), _compare_rows(16)
        cfg = ml.ValidationConfig(scheme="LOWO", selection=ml.SelectionConfig(method="none"))
        feats = ["GL", IMAGE_FEATURE]
        m8 = ml.run_validation(d8, feats, cfg).final_model
        m16 = ml.run_validation(d16, feats, cfg).final_model

        def rmse(model, df):
            return float(np.sqrt(np.mean((np.asarray(predict(model, df), dtype=float) - df["TEM"].to_numpy(float)) ** 2)))
        same8, same16 = rmse(m8, d8), rmse(m16, d16)
        cross, cross_back = rmse(m8, d16), rmse(m16, d8)
        rep = ml.predict_report(m8, d16)
        line("[16bit model] trained on 8-bit, RMSE on 8-bit %.2f, on 16-bit features %.2f (sd of TEM %.2f); trained on 16-bit: "
             "on 16-bit %.2f, on 8-bit features %.2f; outside the training range: %.0f %% (%s); warnings: %s"
             % (same8, cross, d8["TEM"].std(), same16, cross_back, 100 * rep["outside"]["overall"],
                {k: round(v, 2) for k, v in rep["outside"]["per_feature"].items()}, len(rep["warnings"])))
        self.assertAlmostEqual(same8, same16, delta=0.05 * same8)
        self.assertGreater(cross, 3 * same8, "a model of one depth cannot predict the other")
        self.assertGreater(cross_back, 3 * same16)
        # the product's one guard: the range warning (it is not a refusal, and the fingerprint does not carry the depth)
        self.assertGreater(rep["outside"]["per_feature"][IMAGE_FEATURE], 0.95)
        self.assertTrue(any("outside the range" in w for w in rep["warnings"]), rep["warnings"])

    def test_a_ratio_feature_reads_the_dark_level(self):
        """norm 'ratio' (strip over the ground under it) is dimensionless but not free of the dark level: the 16-bit
        images have a dark level of 1200 to 3000 counts, the 8-bit ones about 0 to 15 (the fixture's own offset)."""
        need()
        _, _, cj, _, _, _ = modules()
        out = {}
        for bits in (8, 16):
            res = cj.apply_to_csv(make_job(bits, "LOT11_W01", sites=[1], norm="ratio"))
            self.assertEqual(res.state, "done", res.reason)
            out[bits] = res.features.table
        cols = [c for c in out[8].columns if c.startswith("IMG_") and c in out[16].columns]
        self.assertTrue(cols, list(out[8].columns))
        for c in cols:
            a, b = out[8][c].to_numpy(float), out[16][c].to_numpy(float)
            ok = np.isfinite(a) & np.isfinite(b)
            line("[16bit ratio] %s: 8-bit mean %.3f sd %.3f | 16-bit mean %.3f sd %.3f | r %.3f"
                 % (c, a[ok].mean(), a[ok].std(), b[ok].mean(), b[ok].std(), float(np.corrcoef(a[ok], b[ok])[0, 1])))
            self.assertGreater(float(np.corrcoef(a[ok], b[ok])[0, 1]), 0.9)


class ZSummaryTest(unittest.TestCase):
    def test_timing_of_the_csv_jobs(self):
        need()
        _, tr = fixture(16)
        for name in sorted(tr["csv"]):
            if name in ("LOT11_W05",):
                continue
            line("[16bit time] %s apply_to_csv: 8-bit %.2f s, 16-bit %.2f s (1381 x 831, 4 sites)"
                 % (name, result(8, name).wall, result(16, name).wall))


if __name__ == "__main__":
    unittest.main()
