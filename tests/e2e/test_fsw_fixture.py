"""The `fsw` preset (decision D-57; W10-qa-fsw-fixture): lines between bars, and its truth.

What W10-ml-fsw-lines (builder-ml) is measured against, held here with numpy, scipy and Pillow from the files as
written and the truth.json words (`fsw`), apart from the generator's own code:

1. sizes and counts: two csv (one wafer each), two sites each, 30 lines x 20 gaps per site, five 1281 x 831 images per
   site; the csv's own grid reads 30 rows x 20 columns (by its gaps, and through the product's `site_positions`);
2. every line that is not wiped shows a plain strip peak on the stored Internal image within 3 px of `peak_y`; the
   wiped line (one per wafer) shows none, its csv row kept;
3. `centre_y - peak_y` has one sign on LOT10_W01 and a sign by line kind on LOT10_W02 (mirrored skew);
4. the csv is off: under the default placement, on LOT10_W01 site 1 (shifted -13 px in y) the row of a pair's second
   line is nearer the pair's first line, on the other sites not; the truth's placement reproduces `csv_px` from the
   csv's values;
5. GLR_FSW_L0 follows the line's brightness (the planted score is above chance, one line off is not);
6. mid_x is the midline a reader finds between the bars on the stored image.

W10-qa-fsw-anchor (the brief's part A2): three csv (LOT10_W03: the csv's y runs with the image's rows, flip "y"); an
anchor at the image's right side, the same box on every site; per site a ROI for each projection that leaves it out;
the truth of the first two wafers is pinned (`PINNED`): what it was before the anchor."""
import os
import shutil
import time
import unittest

import numpy as np
import pandas as pd
from PIL import Image
from scipy import ndimage, signal

from tests.e2e import _support as S

CHECK = "GLR_FSW_L0"
CHANNELS = ("internal", "topo1", "topo2", "topo3", "topo4")
PLAIN_TOL = 3.0            # px: a plain strip peak on the stored image against peak_y (brief W10 part A point 4)
PLAIN_SMOOTH = 2.0         # px: the plain reader's Gaussian along y before its argmax and parabola
WIPED_MAX = 0.3            # the wiped place's bump, as a share of the median line height on its site
SIGN_SHARE = 0.97          # share of a kind's lines whose centre - peak has the kind's sign (a few lines are drawn
                           # nearly symmetric: the generator's sigmas vary +-15 % each)
SKEWED = 1.25              # lines whose two sides differ by this ratio or more all follow their skew's sign
WRONG_SHARE_MIN = 0.75     # second lines whose csv row is nearer the pair's first line, on the site off by -13 px
UNIT_PX = {"um": 1e3, "mm": 1e6}
NAMES = ["LOT10_W01", "LOT10_W02", "LOT10_W03"]
IMAGE = [1381, 831]        # the pattern's 1281 x 831 and the anchor's strip of 100 columns
PATTERN_W = 1281
DATA_BAR = 6
# the first two wafers' truth before the anchor (mean over the drawn lines of both sites: mid_x, top_y, peak_y,
# centre_y; n): proof that the anchor moved none of part A's numbers
PINNED = {"LOT10_W01": {"mid_x": 641.6807, "top_y": 418.6764, "peak_y": 418.1128, "centre_y": 417.3288},
          "LOT10_W02": {"mid_x": 637.2457, "top_y": 412.6156, "peak_y": 412.7839, "centre_y": 412.7921}}
_MADE = {}


def fsw():
    if "s" not in _MADE:
        t0 = time.perf_counter()
        root, truth = S.fixture("fsw")
        _MADE["s"] = time.perf_counter() - t0
    root, truth = S.fixture("fsw")
    return root, truth["fsw"]


def load(root, rel):
    with Image.open(os.path.join(root, *rel.split("/"))) as img:
        return np.asarray(img).astype(np.float64), img.size, img.mode


def strip_profile(img, mid_x, half=4):
    m = int(round(mid_x))
    return img[:, m - half:m + half + 1].mean(axis=1)


def plain_peak(prof, near, reach=6):
    """The plain reader: the strip smoothed along y, its highest sample within `reach` of `near`, a parabola."""
    s = ndimage.gaussian_filter1d(prof, PLAIN_SMOOTH)
    c = int(round(near))
    k = c - reach + int(np.argmax(s[c - reach:c + reach + 1]))
    a, b, d = s[k - 1], s[k], s[k + 1]
    den = a - 2 * b + d
    return k + (0.5 * (a - d) / den if den != 0 else 0.0)


def midline(img, x, y, rows=8, reach=26):
    """The middle between the left bar's falling edge and the right bar's rising edge near (x, y)."""
    xi, yi = int(round(x)), int(round(y))
    a = xi - reach
    part = img[yi - rows:yi + rows + 1, a:xi + reach + 1].mean(axis=0)
    g = np.gradient(ndimage.gaussian_filter1d(part, 1.3))
    c = xi - a

    def top(v, k):
        p, q, r = v[k - 1], v[k], v[k + 1]
        den = p - 2 * q + r
        return k + (0.5 * (p - r) / den if den != 0 else 0.0)

    fall = int(np.argmin(g[:c + 1]))
    rise = c + int(np.argmax(g[c:]))
    return a + 0.5 * (top(-g, fall) + top(g, rise))


class FswFixtureTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.root, cls.p = fsw()
        cls.csv = {n: pd.read_csv(os.path.join(cls.root, *e["path"].split("/"))) for n, e in cls.p["csv"].items()}
        cls.files = {(f["csv"], f["SITE"], f["channel"]): f for f in cls.p["files"]}
        cls._img = {}

    def img(self, name, site, channel="internal"):
        key = (name, site, channel)
        if key not in self._img:
            self._img[key] = load(self.root, self.files[key]["path"])[0]
        return self._img[key]

    def each_site(self):
        for name, e in sorted(self.p["csv"].items()):
            for s in sorted(e["sites"], key=int):
                yield name, e, int(s), e["sites"][s]

    # ---- 1. sizes and counts --------------------------------------------------------------------------

    def test_files_sizes_and_counts(self):
        """Every file listed is written; 3 csv of 1200 rows (600 per site, one care area); five 8-bit 1381 x 831 images
        per site at 1 nm/px (the pattern's 1281 columns and the anchor's strip); the pixels, bytes and the time the
        preset took are printed."""
        root, truth = S.fixture("fsw")
        on_disk, total, image_bytes = set(), 0, 0
        for d, _, fs in os.walk(root):
            for f in fs:
                rel = S.rel(os.path.join(d, f), root)
                size = os.path.getsize(os.path.join(d, f))
                total += size
                if rel != "truth.json":
                    on_disk.add(rel)
                if f.endswith(".tiff"):
                    image_bytes += size
        self.assertEqual(on_disk, set(truth["files"]))
        self.assertEqual(sorted(self.p["csv"]), NAMES)
        self.assertEqual(self.p["image_size"], IMAGE)
        self.assertEqual(self.p["pattern_size"], [PATTERN_W, 831])
        n_px = 0
        for name, e, site, se in self.each_site():
            df = self.csv[name]
            self.assertEqual(len(df), 1200, name)
            self.assertEqual(set(df["CAREAREA"]), {"LE500"})
            self.assertEqual(set(df["LOTID"]), {e["lot"]})
            self.assertEqual(set(df["WAFERID"]), {e["wafer"]})
            self.assertEqual(int((df["SITE"] == site).sum()), 600)
            self.assertEqual(se["srcrow"], list(np.flatnonzero((df["SITE"] == site).to_numpy())))
            self.assertEqual(sorted(set(se["row"])), list(range(30)))
            self.assertEqual(sorted(set(se["col"])), list(range(20)))
            for ch in CHANNELS:
                arr, size, mode = load(root, self.files[(name, site, ch)]["path"])
                self.assertEqual((list(size), mode), (IMAGE, "L"))
                n_px += arr.size
        self.assertEqual(self.p["n_images"], 30)
        for col in ("LOTID", "WAFERID", "SITE", "XINDEX", "YINDEX", "RELATIVEID", "CAREAREA", "WAFERXREL",
                    "WAFERYREL", "WAFERRADIUS", CHECK, "GLR_BSW_L0", "GLR_TCD_L0", "GLR_HGT_L0"):
            self.assertIn(col, self.csv["LOT10_W01"].columns)
        print("\n  fsw: %d csv, %d images, %d pixels, %d bytes of images, %d bytes in all; made in %.1f s"
              % (len(self.p["csv"]), self.p["n_images"], n_px, image_bytes, total, _MADE.get("s", float("nan"))))

    def test_csv_grid_reads_30_rows_by_20_columns(self):
        """In die-local csv units, the positions fall into 30 rows and 20 columns by their gaps (a gap over 6 px
        starts a new row or column; inside one the spread is the csv's error), in the truth's row and col order."""
        lines = []
        for name, e in sorted(self.p["csv"].items()):
            df = self.csv[name]
            k = UNIT_PX[e["unit"]]
            xl = (df["WAFERXREL"] - df["XINDEX"] * 10e6 / k).to_numpy() * k
            yl = (df["WAFERYREL"] - df["YINDEX"] * 12e6 / k).to_numpy() * k
            # flip none: csv y grows up the image, so row 0 (the top) has the largest y; flip y: the smallest
            for v, n, key, rev in ((xl, 20, "col", False), (yl, 30, "row", e["flip"] == "none")):
                order = np.argsort(v, kind="mergesort")
                gaps = np.diff(v[order])
                lab = np.empty(len(v), int)
                lab[order] = np.concatenate([[0], np.cumsum(gaps > 6.0)])
                self.assertEqual(int(lab.max()) + 1, n, (name, key))
                want = np.concatenate([e["sites"][s][key] for s in sorted(e["sites"], key=int)])
                srcs = np.concatenate([e["sites"][s]["srcrow"] for s in sorted(e["sites"], key=int)])
                got = lab[srcs]
                self.assertTrue((got == (n - 1 - want if rev else want)).all(), (name, key))
                lines.append("%s %s: %d, widest inside %.2f px, narrowest between %.2f px"
                             % (name, key, n, gaps[gaps <= 6.0].max(), gaps[gaps > 6.0].min()))
        print("\n  " + "\n  ".join(lines))

    # ---- 2. the peaks on the stored image; the wiped line ------------------------------------------------

    def test_plain_strip_peak_within_3px_of_peak_y(self):
        """A plain reader (strip round(mid_x) +- 4, smoothed, highest sample within 6 px, a parabola) on the stored
        Internal image finds every drawn line within 3 px of its `peak_y`."""
        lines = []
        allerr = []
        for name, e, site, se in self.each_site():
            img = self.img(name, site)
            err = []
            for i in range(se["n_positions"]):
                if se["peak_y"][i] is None:
                    continue
                y = plain_peak(strip_profile(img, se["mid_x"][i]), se["peak_y"][i])
                err.append(y - se["peak_y"][i])
            err = np.array(err)
            a = np.abs(err)
            allerr.append(err)
            self.assertLessEqual(a.max(), PLAIN_TOL, (name, site, float(a.max())))
            lines.append("%s site %d: %d lines, |plain - peak_y| median %.2f p95 %.2f max %.2f, mean %+.2f px"
                         % (name, site, len(a), np.median(a), np.percentile(a, 95), a.max(), err.mean()))
        print("\n  " + "\n  ".join(lines))

    def test_one_wiped_line_per_wafer(self):
        """One line per wafer is wiped: named in the truth, no peak_y or centre_y, its csv row kept; on the stored image
        no bump there (under 0.3 of the site's median line height), its neighbours in the gap drawn."""
        wiped = self.p["wiped"]
        self.assertEqual(sorted(w["csv"] for w in wiped), NAMES)
        lines = []
        for w in wiped:
            se = self.p["csv"][w["csv"]]["sites"][str(w["site"])]
            i = se["srcrow"].index(w["srcrow"])
            self.assertEqual((se["row"][i], se["col"][i]), (w["row"], w["col"]))
            self.assertIsNone(se["peak_y"][i])
            self.assertEqual(se["wiped_srcrows"], [w["srcrow"]])
            self.assertIn(w["srcrow"], self.csv[w["csv"]].index)
            img = self.img(w["csv"], w["site"])

            def bump(j):
                prof = ndimage.gaussian_filter1d(strip_profile(img, se["mid_x"][j]), 1.0)
                y = int(round(se["top_y"][j]))
                return float(prof[y - 3:y + 4].max() - np.median(prof[y - 10:y + 11]))

            others = [bump(j) for j in range(0, se["n_positions"], 7) if se["peak_y"][j] is not None]
            here = bump(i)
            ref = float(np.median(others))
            self.assertLess(here, WIPED_MAX * ref, w)
            for d in (-1, 1):
                j = [k for k in range(se["n_positions"]) if se["row"][k] == w["row"] + d and se["col"][k] == w["col"]]
                if j:
                    self.assertIsNotNone(se["peak_y"][j[0]])
                    self.assertGreater(bump(j[0]), 0.4 * ref)      # a neighbour with wide sigmas reads 0.5 (W03)
            lines.append("%s site %d row %d col %d (kind %d): bump %.2f gray against a median line %.2f"
                         % (w["csv"], w["site"], w["row"], w["col"], w["kind"], here, ref))
        print("\n  " + "\n  ".join(lines))

    # ---- 3. peak top and geometric centre --------------------------------------------------------------

    def test_centre_minus_peak_by_wafer_and_kind(self):
        """centre_y - peak_y: negative on LOT10_W01 and LOT10_W03 (both kinds gentle above; at least 97 % of a kind, the
        rest nearly symmetric lines under +0.3); on LOT10_W02 negative on
        the first lines of a pair and positive on the second (mirrored), each kind at least 97 %, and every line whose
        two sides differ by 1.25 or more follows its skew. The truth's point_gap is these numbers."""
        lines = []
        self.assertEqual(self.p["truth_points"]["edge_level"], 0.15)
        self.assertEqual(self.p["truth_points"]["strip_half_width_px"], 4)
        for name, e in sorted(self.p["csv"].items()):
            for kind in (0, 1):
                cp, pt, skew_ok = [], [], []
                for s, se in e["sites"].items():
                    for i in range(se["n_positions"]):
                        if se["kind"][i] != kind or se["peak_y"][i] is None:
                            continue
                        d = se["centre_y"][i] - se["peak_y"][i]
                        cp.append(d)
                        pt.append(se["peak_y"][i] - se["top_y"][i])
                        sa, sb = se["sigma_above"][i], se["sigma_below"][i]
                        if max(sa, sb) / min(sa, sb) >= SKEWED:
                            skew_ok.append((d < 0) == (sa > sb))
                cp, pt = np.array(cp), np.array(pt)
                sign = 1 if (e["mirror"] and kind == 1) else -1
                share = float((np.sign(cp) == sign).mean())
                self.assertGreaterEqual(share, SIGN_SHARE, (name, kind))
                if not e["mirror"]:
                    self.assertLess(float(cp.max()), 0.3, (name, kind))     # a nearly symmetric line may read +0.2
                self.assertTrue(all(skew_ok), (name, kind))
                g = e["point_gap"][str(kind)]
                self.assertAlmostEqual(g["centre_minus_peak"]["mean"], cp.mean(), places=3)
                self.assertAlmostEqual(g["peak_minus_top"]["mean"], pt.mean(), places=3)
                lines.append("%s kind %d: n %d, centre - peak mean %+.3f sd %.3f (range %+.2f..%+.2f, %.1f %% of sign "
                             "%+d); peak - top mean %+.3f sd %.3f px"
                             % (name, kind, len(cp), cp.mean(), cp.std(ddof=1), cp.min(), cp.max(), 100 * share, sign,
                                pt.mean(), pt.std(ddof=1)))
        print("\n  " + "\n  ".join(lines))

    def test_edge_level_is_the_products(self):
        """The truth's level is semlab.ml.profiles.EDGE_LEVEL (the generator does not import semlab)."""
        prof = S.need("semlab.ml.profiles", "EDGE_LEVEL")
        self.assertEqual(self.p["truth_points"]["edge_level"], prof.EDGE_LEVEL)

    # ---- 4. the csv is off ---------------------------------------------------------------------------

    def test_csv_shift_and_error(self):
        """The truth's placement words put the csv's values at csv_px (= nominal_px + csv_err_px); the error is within
        its clip with sd about 2 px; under the default placement (csv_px + csv_shift_px) the row of a pair's second
        line is nearer the pair's first line on LOT10_W01 site 1 (-13 px; every one at the nominal place, most with
        the error) and on no other site (the shifts there are under half of 20.6 px)."""
        lines = []
        for name, e, site, se in self.each_site():
            ce = e["careareas"]["LE500"]
            a = np.array(ce["placement"]["matrix"])
            xy = self.csv[name].iloc[se["srcrow"]][["WAFERXREL", "WAFERYREL"]].to_numpy(dtype=float)
            px = (xy - np.array(se["centre"])) @ a.T + np.array(se["centre_px"])
            np.testing.assert_allclose(px, np.array(se["csv_px"]), atol=2e-3)
            err = np.array(se["csv_err_px"])
            np.testing.assert_allclose(np.array(se["nominal_px"]) + err, np.array(se["csv_px"]), atol=2e-3)
            self.assertLessEqual(np.abs(err).max(), 4.5 + 1e-9)
            self.assertTrue(1.5 < err.std() < 2.5, err.std())
            np.testing.assert_allclose(np.array(se["centre_px"]) - np.array(se["shift_px"]),
                                       [(1281 - 1) / 2.0, (831 - 1) / 2.0])
            self.assertEqual(se["shift_px"], [-v for v in se["csv_shift_px"]])
            sh = np.array(se["csv_shift_px"])
            at = {(r, c): i for i, (r, c) in enumerate(zip(se["row"], se["col"]))}
            wrong = nominal_wrong = n = 0
            for i in range(se["n_positions"]):
                j = at.get((se["row"][i] - 1, se["col"][i]))
                if se["kind"][i] != 1 or se["peak_y"][i] is None or se["peak_y"][j] is None:
                    continue
                n += 1
                for y, count in ((se["csv_px"][i][1] + sh[1], "e"), (se["nominal_px"][i][1] + sh[1], "n")):
                    nearer = abs(y - se["peak_y"][j]) < abs(y - se["peak_y"][i])
                    if count == "e":
                        wrong += nearer
                    else:
                        nominal_wrong += nearer
            if name == "LOT10_W01" and site == 1:
                self.assertEqual(list(sh), [7.0, -13.0])
                self.assertEqual(nominal_wrong, n)
                self.assertGreaterEqual(wrong / float(n), WRONG_SHARE_MIN)
            else:
                self.assertLess(abs(sh[1]), 10.3)
                self.assertEqual(nominal_wrong, 0, (name, site))
            self.assertTrue(abs(sh[0]) < 59 / 2.0 and abs(sh[1]) < 49 / 2.0)
            lines.append("%s site %d: csv shift (%+.1f, %+.1f) px, error sd %.2f px; second lines nearer the pair's "
                         "first: %d of %d with the error, %d at the nominal place"
                         % (name, site, sh[0], sh[1], err.std(), wrong, n, nominal_wrong))
        print("\n  " + "\n  ".join(lines))

    # ---- 5. the check feature ------------------------------------------------------------------------

    def test_check_feature_follows_the_line_brightness(self):
        """GLR_FSW_L0 follows the line's amp factor (r over 0.9); the planted score in the truth is above chance at the
        right lines and not one line off, on the stored image and before noise."""
        lines = []
        for name, e in sorted(self.p["csv"].items()):
            df = self.csv[name]
            amp = np.concatenate([e["sites"][s]["amp_factor"] for s in sorted(e["sites"], key=int)])
            src = np.concatenate([e["sites"][s]["srcrow"] for s in sorted(e["sites"], key=int)])
            r = float(np.corrcoef(df[CHECK].to_numpy()[src], amp)[0, 1])
            self.assertGreater(r, 0.9, name)
            sc = e["scores"]
            for kind in ("stored", "noiseless"):
                s = sc[kind]
                self.assertGreater(s["right"], s["chance_p99"] + 0.3, (name, kind))
                self.assertLess(s["worst_wrong"], 0.2, (name, kind))
            lines.append("%s: r(check, amp) %.3f; score right %.3f (noiseless %.3f), one line off %.3f (noiseless "
                         "%.3f), chance %.3f" % (name, r, sc["stored"]["right"], sc["noiseless"]["right"],
                                                 sc["stored"]["worst_wrong"], sc["noiseless"]["worst_wrong"],
                                                 sc["stored"]["chance_p99"]))
        print("\n  " + "\n  ".join(lines))

    # ---- 6. mid_x --------------------------------------------------------------------------------------

    def test_mid_x_is_the_midline_on_the_image(self):
        """The midline between the bars' edges read on the stored image (rows +- 8 around the line) is within 1 px of
        mid_x at every line, median under 0.3 px."""
        lines = []
        for name, e, site, se in self.each_site():
            img = self.img(name, site)
            err = np.array([midline(img, se["nominal_px"][i][0], se["top_y"][i]) - se["mid_x"][i]
                            for i in range(se["n_positions"])])
            a = np.abs(err)
            self.assertLess(a.max(), 1.0, (name, site))
            self.assertLess(np.median(a), 0.3, (name, site))
            lines.append("%s site %d: |midline - mid_x| median %.3f max %.3f px" % (name, site, np.median(a), a.max()))
        print("\n  " + "\n  ".join(lines))


class FswAnchorTest(unittest.TestCase):
    """W10-qa-fsw-anchor (brief W10 second round, points 2 and 4): the anchor at the image's right side, a wafer whose
    csv's y runs the other way, a ROI per projection that leaves the anchor out, and part A's truth unmoved."""

    @classmethod
    def setUpClass(cls):
        cls.root, cls.p = fsw()
        cls.files = {(f["csv"], f["SITE"], f["channel"]): f for f in cls.p["files"]}
        cls.csv = {n: pd.read_csv(os.path.join(cls.root, *e["path"].split("/"))) for n, e in cls.p["csv"].items()}
        cls._img = {}

    def img(self, name, site, channel="internal"):
        key = (name, site, channel)
        if key not in self._img:
            self._img[key] = load(self.root, self.files[key]["path"])[0]
        return self._img[key]

    def each_site(self):
        for name, e in sorted(self.p["csv"].items()):
            for s in sorted(e["sites"], key=int):
                yield name, e, int(s), e["sites"][s]

    def test_anchor_box_is_one_place_on_every_site(self):
        """The truth names one box, half-open [x0, y0, x1, y1), right of the pattern and inside the image, above the
        data bar; every csv and every site says the same box, with a margin of over 40 px to the last bar."""
        a = self.p["anchor"]
        x0, y0, x1, y1 = a["box_px"]
        self.assertEqual(a["side"], "right")
        self.assertEqual((x1 - x0, y1 - y0), (64, 64))
        self.assertTrue(PATTERN_W <= x0 and x1 <= IMAGE[0] and 0 <= y0 and y1 <= IMAGE[1] - DATA_BAR, a["box_px"])
        lines = ["anchor box %s (side right) in a %dx%d image" % (a["box_px"], IMAGE[0], IMAGE[1])]
        for name, e, site, se in self.each_site():
            self.assertEqual(e["anchor_box_px"], a["box_px"])
            self.assertEqual(se["anchor"]["box_px"], a["box_px"])
            self.assertGreater(se["anchor"]["margin_px"], 40.0, (name, site))
            lines.append("%s site %d: margin to the last bar %.1f px" % (name, site, se["anchor"]["margin_px"]))
        print("\n  " + "\n  ".join(lines))

    def test_anchor_is_bright_not_a_bar_and_the_same_way_up(self):
        """On the stored Internal image of every site of every wafer: the ring is over 1.4 x as bright above the ground
        as a bar's plateau; its up arm is brighter than the mirrored place below, its right arm than the left; the
        400 brightest pixels (smoothed, data bar left out) all lie in the box. So the images are the same way up on
        LOT10_W03 as on the others."""
        x0, y0, x1, y1 = self.p["anchor"]["box_px"]
        cx, cy = (x0 + x1 - 1) / 2.0, (y0 + y1 - 1) / 2.0
        yy, xx = np.mgrid[y0:y1, x0:x1]
        ring = (np.hypot(xx - cx, yy - cy) >= 15) & (np.hypot(xx - cx, yy - cy) <= 23)
        lines = []
        for name, e, site, se in self.each_site():
            img = self.img(name, site)
            ground = float(np.median(np.concatenate([img[100:300, x1 + 4:-2].ravel(), img[500:700, x1 + 4:-2].ravel()])))
            ring_ex = float(img[y0:y1, x0:x1][ring].mean()) - ground
            nom = np.array(se["nominal_px"])
            col = np.array(se["col"])
            bars = [int(round(np.median(nom[col == g, 0]) + 29.5)) for g in range(20)]
            bar_ex = float(np.mean([img[100:300, c - 3:c + 4].mean() for c in bars])) - ground
            self.assertGreater(ring_ex, 1.4 * bar_ex, (name, site))
            icx, icy = int(round(cx)), int(round(cy))
            up = img[y0 + 2:y0 + 8, icx - 2:icx + 3].mean() - img[y1 - 8:y1 - 2, icx - 2:icx + 3].mean()
            right = img[icy - 2:icy + 3, x1 - 8:x1 - 2].mean() - img[icy - 2:icy + 3, x0 + 2:x0 + 8].mean()
            self.assertGreater(up, 0.5 * ring_ex, (name, site, "up"))
            self.assertGreater(right, 0.5 * ring_ex, (name, site, "right"))
            sm = ndimage.gaussian_filter(img[:IMAGE[1] - DATA_BAR], 1.5)
            top = np.argpartition(sm.ravel(), -400)[-400:]
            tr, tc = np.unravel_index(top, sm.shape)
            inside = (tc >= x0) & (tc < x1) & (tr >= y0) & (tr < y1)
            self.assertTrue(inside.all(), (name, site, int((~inside).sum())))
            lines.append("%s site %d: ring %.1f gray above the ground, a bar's plateau %.1f (ratio %.2f); up arm %+.1f, "
                         "right arm %+.1f over the opposite side" % (name, site, ring_ex, bar_ex, ring_ex / bar_ex, up, right))
        print("\n  " + "\n  ".join(lines))

    def test_each_projection_has_a_roi_that_leaves_the_anchor_out(self):
        """Per site two different ROIs (x projection, y projection), inside the image above the data bar, each clear of
        the anchor's box. Read on the stored image: the x ROI's column profile holds the 21 bars (and so no anchor), and
        the y ROI's gap columns give a row profile with the 30 lines (one peak each)."""
        box = self.p["anchor"]["box_px"]
        lines = []
        for name, e, site, se in self.each_site():
            roi = se["roi_px"]
            self.assertNotEqual(roi["x_projection"], roi["y_projection"])
            for key in ("x_projection", "y_projection"):
                a, b, c, d = roi[key]
                self.assertTrue(0 <= a < c <= box[0] - 6 and 0 <= b < d <= IMAGE[1] - DATA_BAR, (name, site, key))
                self.assertTrue(c <= box[0] or a >= box[2] or d <= box[1] or b >= box[3], (name, site, key))
            gaps = roi["y_gap_columns_px"]
            a, b, c, d = roi["y_projection"]
            self.assertEqual(len(gaps), 20)
            self.assertEqual((gaps[0][0], gaps[-1][1]), (a, c))
            col = np.array(se["col"])
            mid = np.array(se["mid_x"])
            for g, (ga, gb) in enumerate(gaps):
                self.assertTrue(ga < np.median(mid[col == g]) < gb, (name, site, g))
                if g:
                    self.assertGreater(ga, gaps[g - 1][1], (name, site, g))
            img = self.img(name, site)
            a, b, c, d = roi["x_projection"]
            prof = ndimage.gaussian_filter1d(img[b:d, a:c].mean(axis=0), 2.0)
            level = 0.5 * (np.percentile(prof, 10) + np.percentile(prof, 90))
            on = prof > level
            n_bars = int(on[0]) + int(np.sum(on[1:] & ~on[:-1]))
            self.assertEqual(n_bars, 21, (name, site))
            a, b, c, d = roi["y_projection"]
            cols = np.concatenate([np.arange(ga, gb) for ga, gb in gaps])
            yprof = ndimage.gaussian_filter1d(img[b:d][:, cols].mean(axis=1), 1.0)
            gain = self.files[(name, site, "internal")]["gain"]
            height = 255.0 * gain * float(np.median([v for v in se["height"] if v is not None]))
            peaks, _ = signal.find_peaks(yprof, prominence=0.4 * height, distance=8)
            self.assertEqual(len(peaks), 30, (name, site, len(peaks)))
            lines.append("%s site %d: x ROI %s (%d bars), y ROI %s over %d gaps (%d line peaks)"
                         % (name, site, roi["x_projection"], n_bars, roi["y_projection"], len(gaps), len(peaks)))
        print("\n  " + "\n  ".join(lines))

    def test_third_wafer_csv_y_runs_with_the_image_rows(self):
        """LOT10_W03's placement flip is "y" (matrix [[k, 0], [0, +k]]), the first two "none" ([[k, 0], [0, -k]]); in
        the csv the y of the lines rises down the image on W03 and up the image on the others (r over 0.99 with the
        nominal row pixel, both signs); the images of all three are the same way up (the anchor's arms, above)."""
        lines = []
        for name, e in sorted(self.p["csv"].items()):
            pl = e["careareas"]["LE500"]["placement"]
            k = pl["px_per_unit"]
            want = "y" if name == "LOT10_W03" else "none"
            self.assertEqual((e["flip"], pl["flip"], self.p["flip"][name]), (want, want, want))
            self.assertEqual(pl["matrix"], [[k, 0.0], [0.0, k if want == "y" else -k]])
            for s, se in sorted(e["sites"].items()):
                y = self.csv[name].iloc[se["srcrow"]]["WAFERYREL"].to_numpy(dtype=float)
                r = float(np.corrcoef(y, np.array(se["nominal_px"])[:, 1])[0, 1])
                self.assertTrue(r > 0.99 if want == "y" else r < -0.99, (name, s, r))
                lines.append("%s site %s: flip %s, r(csv y, image row) %+.4f" % (name, s, want, r))
        print("\n  " + "\n  ".join(lines))

    def test_first_two_wafers_truth_is_what_it_was(self):
        """Part A's numbers are unmoved by the anchor: the means of mid_x, top_y, peak_y and centre_y over the drawn lines
        of both sites (taken before the anchor was added), the wiped lines, and the 1200 csv rows' count."""
        lines = []
        for name in ("LOT10_W01", "LOT10_W02"):
            e = self.p["csv"][name]
            for key, want in PINNED[name].items():
                v = [x for s in sorted(e["sites"]) for x in e["sites"][s][key] if x is not None]
                self.assertEqual(len(v), 1199 if key in ("peak_y", "centre_y") else 1200, (name, key))
                self.assertAlmostEqual(sum(v) / len(v), want, places=3, msg=(name, key))
            lines.append("%s: " % name + ", ".join("%s %.4f" % kv for kv in PINNED[name].items()))
        wiped = {w["csv"]: (w["site"], w["row"], w["col"], w["srcrow"]) for w in self.p["wiped"]}
        self.assertEqual(wiped["LOT10_W01"], (1, 17, 8, 348))
        self.assertEqual(wiped["LOT10_W02"], (2, 6, 13, 733))
        print("\n  " + "\n  ".join(lines))


class FswInTheWorkspaceTest(unittest.TestCase):
    """The csv through the product's own position grid (site_positions, contracts 1.6): every site reads 30 rows x 20
    columns, in the truth's order."""

    @classmethod
    def setUpClass(cls):
        cls.data = S.need("semlab.data", "Workspace")
        S.need_call(cls.data.Workspace, "site_positions", "dataset_id", "site", "carearea")
        cls.root, cls.p = fsw()
        cls.dir = S.tmpdir("semlab-fsw-ws-")
        cls.ws = cls.data.Workspace(os.path.join(cls.dir, "ws"))
        cls.ws.scan_source(cls.ws.add_source(os.path.join(cls.root, "fsw")))
        ds = cls.ws.sem_datasets()
        cls.ids = dict(zip(ds["name"], ds["id"].astype(int)))
        for did in cls.ids.values():
            cls.ws.summarise_sem(int(did))

    @classmethod
    def tearDownClass(cls):
        cls.ws.close()
        shutil.rmtree(cls.dir, ignore_errors=True)

    def test_csv_grid_reads_30_by_20_in_the_product(self):
        lines = []
        for name, e in sorted(self.p["csv"].items()):
            for s, se in sorted(e["sites"].items()):
                got = self.ws.site_positions(self.ids[name], int(s), carearea="LE500")
                self.assertEqual(got["SRCROW"].tolist(), se["srcrow"], (name, s))
                self.assertEqual((int(got["ROW"].max()) + 1, int(got["COL"].max()) + 1), (30, 20), (name, s))
                gr, gc = got["ROW"].to_numpy(), got["COL"].to_numpy()
                wr, wc = np.array(se["row"]), np.array(se["col"])
                self.assertTrue((gr == wr).all() or (gr == 29 - wr).all(), (name, s))
                self.assertTrue((gc == wc).all() or (gc == 19 - wc).all(), (name, s))
                lines.append("%s site %s: 30 x 20 (rows x cols) read" % (name, s))
        print("\n  " + "\n  ".join(lines))


class FswTemTest(unittest.TestCase):
    """W9-qa-tem-image-fixture (E-536): the TEM of the `fsw` preset, from the stored files and the truth's `tem` key.
    One file `fsw/tem/with_dataset.csv` (the wide layout with a Dataset column), TEM along one gap (csv column 10,
    30 lines) of each csv; the image feature at the true points follows it better than the csv's GLR_FSW_L0."""

    TOL_R = 0.02                    # a planted r recomputed here against the truth's, from the stored files
    GAP_MIN = 0.10                  # r (image at the true points) - r (GL), on each csv and pooled

    @classmethod
    def setUpClass(cls):
        cls.root, cls.p = fsw()
        cls.tem = cls.p["tem"]
        cls.file = pd.read_csv(os.path.join(cls.root, *cls.tem["file"].split("/")))
        cls.csvs = {n: pd.read_csv(os.path.join(cls.root, *e["path"].split("/"))) for n, e in cls.p["csv"].items()}

    def value_in_file(self, name, site, structure):
        die = "(%d, %d)" % tuple(self.p["csv"][name]["sites"][str(site)]["die"])
        row = self.file[(self.file["Dataset"] == name) & (self.file["die"] == die)]
        self.assertEqual(len(row), 1, (name, die))
        return row["T%d" % structure].iloc[0]

    def test_file_layout_and_tem_present_for_the_truth_rows(self):
        self.assertEqual(list(self.file.columns), ["Dataset", "die"] + ["T%d" % k for k in range(1, 31)])
        self.assertEqual(len(self.file), 6)
        self.assertEqual(sorted(self.file["Dataset"].unique()), NAMES)
        n_present = 0
        for name in NAMES:
            q = self.tem["by_csv"][name]["positions"]
            for i in range(len(q["srcrow"])):
                v = self.value_in_file(name, q["site"][i], q["structure"][i])
                if q["tem"][i] is None:
                    self.assertTrue(np.isnan(v), (name, i))
                else:
                    self.assertAlmostEqual(v, q["tem"][i], places=6, msg=(name, i))
                    n_present += 1
            blank = self.tem["by_csv"][name]["blank"]
            row = self.file[self.file["Dataset"] == name].isna().sum(axis=1).sum()
            self.assertEqual(int(row), blank["first_structures"] if blank else 0, name)
        self.assertEqual(n_present, self.tem["pooled"]["n"])
        print("\n  tem file %s: 6 dies x 30 structures, %d values, %d bytes" % (
            self.tem["file"], n_present, os.path.getsize(os.path.join(self.root, *self.tem["file"].split("/")))))

    def test_truth_rows_are_the_csv_column_in_the_products_row_order(self):
        for name in NAMES:
            e = self.p["csv"][name]
            q = self.tem["by_csv"][name]["positions"]
            self.assertEqual(self.tem["series"]["index"], 10)
            for site, se in e["sites"].items():
                mine = [i for i, s in enumerate(q["site"]) if s == int(site)]
                self.assertEqual(len(mine), 30)
                at = {sr: k for k, sr in enumerate(se["srcrow"])}
                for i in mine:
                    k = at[q["srcrow"][i]]
                    self.assertEqual((se["row"][k], se["col"][k]), (q["row"][i], q["col"][i]))
                    self.assertEqual(q["col"][i], 10)
                    grid_row = 29 - q["row"][i] if e["flip"] == "none" else q["row"][i]
                    self.assertEqual(q["structure"][i] - 1, grid_row, (name, site))
                    self.assertEqual(self.csvs[name].index[q["srcrow"][i]], q["srcrow"][i])

    def test_the_two_planted_correlations_on_the_stored_files(self):
        lines, pooled = [], {"img": [], "gl": [], "tem": []}
        for name in NAMES:
            e = self.p["csv"][name]
            q = self.tem["by_csv"][name]["positions"]
            num = self.tem["by_csv"][name]["numbers"]
            reads = {}
            for site, se in e["sites"].items():
                img, _, _ = load(self.root, e["image_folder"] + "/Internal_Site_%s_.tiff" % site)
                prof_cache = {}
                for i, s in enumerate(q["site"]):
                    if s != int(site):
                        continue
                    k = se["srcrow"].index(q["srcrow"][i])
                    m = int(round(se["mid_x"][k]))
                    if m not in prof_cache:
                        pr = img[:, m - 4:m + 5].mean(axis=1)
                        prof_cache[m] = pr - ndimage.gaussian_filter1d(pr, 25)
                    reads[i] = prof_cache[m][int(round(se["peak_y"][k]))]
            ok = [i for i in range(len(q["srcrow"])) if q["tem"][i] is not None]
            self.assertEqual(len(ok), num["n"])
            self.assertEqual([q["srcrow"][i] for i in ok], num["srcrow"])
            tem = np.array([self.value_in_file(name, q["site"][i], q["structure"][i]) for i in ok])
            img_v = np.array([reads[i] for i in ok])
            gl = np.array([self.csvs[name][CHECK].iloc[q["srcrow"][i]] for i in ok])
            r_img, r_gl = np.corrcoef(img_v, tem)[0, 1], np.corrcoef(gl, tem)[0, 1]
            self.assertAlmostEqual(r_img, num["r_image_true"], delta=self.TOL_R, msg=name)
            self.assertAlmostEqual(r_gl, num["r_gl"], delta=self.TOL_R, msg=name)
            self.assertGreater(r_img - r_gl, self.GAP_MIN, name)
            self.assertGreater(r_gl, num["chance_p99"], name)
            self.assertGreater(num["r_image_true"], num["r_image_at_csv_point"] + 0.3, name)
            for k, v in (("img", img_v), ("gl", gl), ("tem", tem)):
                pooled[k].append(v)
            lines.append("%s: n %d  r(image at true points, TEM) %.3f  r(GL, TEM) %.3f  (truth %.3f, %.3f; image at the "
                         "csv's points %.3f; chance p99 %.3f)" % (name, len(ok), r_img, r_gl, num["r_image_true"],
                                                                 num["r_gl"], num["r_image_at_csv_point"],
                                                                 num["chance_p99"]))
        t = np.concatenate(pooled["tem"])
        r_img, r_gl = (np.corrcoef(np.concatenate(pooled[k]), t)[0, 1] for k in ("img", "gl"))
        self.assertEqual(len(t), self.tem["pooled"]["n"])
        self.assertAlmostEqual(r_img, self.tem["pooled"]["r_image_true"], delta=self.TOL_R)
        self.assertAlmostEqual(r_gl, self.tem["pooled"]["r_gl"], delta=self.TOL_R)
        self.assertGreater(r_img - r_gl, self.GAP_MIN)
        lines.append("pooled: n %d  r(image) %.3f  r(GL) %.3f" % (len(t), r_img, r_gl))
        print("\n  " + "\n  ".join(lines))


class FswTemAlignmentTest(unittest.TestCase):
    """The product's alignment search on each csv of `fsw` with the TEM file: the truth's column 10, forward,
    offset 0, its R2 the numpy pooled per-die centred R2 of GLR_FSW_L0 against TEM at the truth's positions."""

    @classmethod
    def setUpClass(cls):
        cls.data = S.need("semlab.data", "Workspace", "position_grid", "search_alignment", "sniff_tem_csv",
                          "load_tem_csv", "feature_points", "add_local_coords")
        cls.root, cls.p = fsw()
        cls.dir = S.tmpdir("semlab-fsw-tem-")
        cls.ws = cls.data.Workspace(os.path.join(cls.dir, "ws"))
        cls.ws.scan_source(cls.ws.add_source(os.path.join(cls.root, "fsw")))
        ds = cls.ws.sem_datasets()
        cls.ids = dict(zip(ds["name"], ds["id"].astype(int)))
        for did in cls.ids.values():
            cls.ws.summarise_sem(int(did))
        path = os.path.join(cls.root, *cls.p["tem"]["file"].split("/"))
        sniff = cls.data.sniff_tem_csv(path)
        cls.sniff = sniff
        cls.tid = cls.ws.create_tem_dataset("fsw tem", cls.data.load_tem_csv(path, sniff.mapping),
                                            sniff.mapping.structures, origin="file")

    @classmethod
    def tearDownClass(cls):
        cls.ws.close()
        shutil.rmtree(cls.dir, ignore_errors=True)

    def numpy_r2(self, name):
        q = self.p["tem"]["by_csv"][name]["positions"]
        a, b = [], []
        for site in (1, 2):
            at = [i for i, s in enumerate(q["site"]) if s == site and q["tem"][i] is not None]
            x = np.array([q["gl"][i] for i in at])
            y = np.array([q["tem"][i] for i in at])
            a.append(x - x.mean())
            b.append(y - y.mean())
        return float(np.corrcoef(np.concatenate(a), np.concatenate(b))[0, 1] ** 2)

    def test_the_mapping_is_the_dataset_layout_and_names_every_csv(self):
        m = self.sniff.mapping
        self.assertEqual((m.layout, m.dataset, m.die), ("wide", "Dataset", "die"))
        self.assertEqual(list(m.structures), self.p["tem"]["tem_mapping"]["structures"])
        for name in NAMES:
            tem = self.ws.tem_for(self.tid, dataset_id=self.ids[name])
            self.assertEqual(len(tem), self.p["tem"]["by_csv"][name]["numbers"]["n"], name)

    def test_the_product_finds_the_truths_alignment_on_each_csv(self):
        exp = self.p["tem"]["expected"]
        lines = []
        for name in NAMES:
            tbl = self.ws.load_sem_dataset(self.ids[name], carearea="LE500")
            df, _ = self.data.add_local_coords(tbl.df)
            tem = self.ws.tem_for(self.tid, dataset_id=self.ids[name])
            pts, grid = self.data.position_grid(self.data.feature_points(df, CHECK))
            res = self.data.search_alignment(pts, tem, grid, feature=CHECK)
            self.assertIsNotNone(res.best, res.messages)
            s = res.best.spec
            self.assertEqual((s.kind, s.axis, s.index, s.reverse, s.offset),
                             (exp["kind"], exp["axis"], exp["index"], exp["reverse"], exp["offset"]), name)
            mine = self.numpy_r2(name)
            self.assertAlmostEqual(res.best.r2, mine, delta=0.03, msg=name)
            wrong = [c.r2 for c in res.candidates if not (c.spec.axis == exp["axis"] and c.spec.index == exp["index"])]
            self.assertGreater(res.best.r2, max(wrong) + 0.15, name)
            lines.append("%s: %s, R2 %.3f (numpy %.3f), best wrong series %.3f, %d candidates, n_pairs %d" % (
                name, s.label(), res.best.r2, mine, max(wrong), res.n_candidates, res.best.n_pairs))
        print("\n  " + "\n  ".join(lines))


if __name__ == "__main__":
    unittest.main()
