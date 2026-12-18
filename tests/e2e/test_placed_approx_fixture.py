"""The `placed_approx` fixture (D-53; W8-qa-fixture-approx; inbox E-467): images whose csv is only approximate.

What W8-ml-refine and the image tab are proved on, held here with numpy and Pillow from the files as written and the
truth.json words (`placed_approx`), apart from the generator's own code:

1. the csv's positions are off the true structure centres by the error the truth states: per axis most under a third
   of a pitch, all regular ones under half; on LOT07_W01 LE500 one whole row over half a pitch and under one, where
   the nearest structure is a neighbour's and only the csv's order gives the right one; the csv's own grid still
   reads R x C, and a fit of the csv by order gives the truth's placement;
2. one structure per wafer is wiped (background where it was, its neighbours whole);
3. LOT08_W01 LE500: a missing row and column in csv and image, flipped x: the comb fits the flipped way only;
4. LOT07_W01 site 103: no structure in its images;
5. the turn of a square pitch: told by the counts (30 x 20 lines, LOT07_W02 LE1000), by the extents (more lines than
   the csv, LOT07_W01 LE1000 and LOT07_W02 LE500), by neither (a lattice over the whole image, LOT08_W01 LE1000);
6. the best point is the pad's centre, the brightest pixel the spot on its ring, brightest_offset_px from it;
and every structure's centre is at the truth's `positions_px`, the images reproducible from the seed (one wafer
written alone is byte for byte the same), the check feature planted at the true centres.

One test reads the csv with the product's own grid (`Workspace.site_positions`): it skips only while that is absent."""
import hashlib
import math
import os
import shutil
import time
import unittest

import numpy as np
import pandas as pd
from PIL import Image

from tests.e2e import _support as S

CHECK = "GLR_FSW_L0"
TOPO = ("topo1", "topo2", "topo3", "topo4")
CENTRE_TOL = 0.5          # px: the gray-level centroid of a structure against its true centre (0.26 measured on
CENTRE_TOL_R = 0.1        # pads of R >= 7.7); on smaller pads the measure's own noise: 0.1 R (0.54 seen at R 5.76)
THIRD = 1.0 / 3.0
UNDER_THIRD_MIN = 0.6     # share of positions whose error is under a third of a pitch on both axes (per care area)
TRUE_MIN = 0.75           # r of the check feature at the true centres
CSV_DROP = 0.4            # r at the csv's own positions is at least this much lower
WRONG_MAX = 0.2           # |r| one pitch off


def approx():
    root, truth = S.fixture("placed_approx")
    return root, truth["placed_approx"]


def load(root, rel):
    with Image.open(os.path.join(root, *rel.split("/"))) as img:
        mode, size = img.mode, img.size
        a = np.asarray(img).astype(np.float64)
    return a / (255.0 if mode == "L" else 65535.0), mode, size


def matrix_of(placement):
    """A from the words (turn, flip, scale), as truth's `placement` text says."""
    k = placement["px_per_unit"]
    a = np.array([[k, 0.0], [0.0, -k]])
    if placement["flip"] == "x":
        a = np.diag([-1.0, 1.0]) @ a
    elif placement["flip"] == "y":
        a = np.diag([1.0, -1.0]) @ a
    t = math.radians(placement["turn_deg"])
    c, s = round(math.cos(t)), round(math.sin(t))
    return np.array([[c, s], [-s, c]]) @ a


def marks_of(a, radius, spot):
    """The dark dots and the bright spot of a pad (offset in pixels, radius), from the truth's drawing words."""
    dx, dy = a[:, 0] / np.hypot(*a[:, 0]), a[:, 1] / np.hypot(*a[:, 1])
    return ((0.78 * radius * dx, 0.20 * radius), (0.78 * radius * dy, 0.13 * radius),
            (np.array(spot, dtype=float), 0.15 * radius))


def centroid(img, u, v, radius, bg, marks=()):
    """The centroid of the gray level above `bg` in a disc around (u, v), each mark left out with its mirror."""
    h, w = img.shape
    c0, c1 = max(0, int(u - radius - 2)), min(w, int(u + radius + 3))
    r0, r1 = max(0, int(v - radius - 2)), min(h, int(v + radius + 3))
    cc, rr = np.meshgrid(np.arange(c0, c1, dtype=float), np.arange(r0, r1, dtype=float))
    keep = np.hypot(cc - u, rr - v) <= radius + 1.0
    for off, rad in marks:
        for sgn in (1.0, -1.0):
            keep &= np.hypot(cc - u - sgn * off[0], rr - v - sgn * off[1]) > rad + 1.0
    wgt = np.clip(img[r0:r1, c0:c1] - bg, 0.0, None) * keep
    return float((wgt * cc).sum() / wgt.sum()), float((wgt * rr).sum() / wgt.sum())


def disc_mean(img, u, v, radius):
    h, w = img.shape
    cc, rr = np.meshgrid(np.arange(w, dtype=float), np.arange(h, dtype=float), sparse=True)
    return float(img[np.hypot(cc - u, rr - v) <= radius].mean())


def profile_peaks(profile, pitch_px, radius):
    """Peak centres of a mean profile: smoothed over a pad's radius (wider makes the gap between two pads a peak on
    an 18 px pitch), local maxima above the middle of its range, maxima closer than half a pitch merged (the
    highest kept)."""
    k = max(1, int(round(radius / 2.0)))
    p = np.convolve(profile, np.ones(2 * k + 1) / (2 * k + 1), mode="same")
    p = p[k:-k] if len(p) > 2 * k else p
    lo, hi = np.percentile(p, 5), np.percentile(p, 95)
    thr = lo + 0.5 * (hi - lo)
    idx = [i for i in range(1, len(p) - 1) if p[i] >= p[i - 1] and p[i] > p[i + 1] and p[i] > thr]
    out = []
    for i in idx:
        if out and i - out[-1] < pitch_px / 2.0:
            if p[i] > p[out[-1]]:
                out[-1] = i
            continue
        out.append(i)
    return [i + k for i in out]


def r_of(a, b):
    ok = np.isfinite(a) & np.isfinite(b)
    return float(np.corrcoef(a[ok], b[ok])[0, 1])


def roi(img, pts, half):
    h, w = img.shape
    out = np.full(len(pts), np.nan)
    for i, (u, v) in enumerate(pts):
        c, r = int(round(u)), int(round(v))
        if half <= c < w - half and half <= r < h - half:
            out[i] = img[r - half:r + half + 1, c - half:c + half + 1].mean()
    return out


def sha1(path):
    with open(path, "rb") as fh:
        return hashlib.sha1(fh.read()).hexdigest()


class PlacedApproxFixtureTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        t0 = time.perf_counter()
        cls.root, cls.p = approx()
        cls.made_s = time.perf_counter() - t0
        cls.csv = {n: pd.read_csv(os.path.join(cls.root, *e["path"].split("/"))) for n, e in cls.p["csv"].items()}
        cls.files = {(f["csv"], f["SITE"], f["channel"]): f for f in cls.p["files"]}
        cls._img = {}

    def img(self, name, site, channel="internal", norm=True):
        key = (name, site, channel, norm)
        if key not in self._img:
            f = self.files[(name, site, channel)]
            a = load(self.root, f["path"])[0]
            if norm:
                a = (a - f["background_level"]) / (f["ring_level"] - f["background_level"])
            self._img[key] = a
        return self._img[key]

    def each_site(self, name=None):
        for n, e in sorted(self.p["csv"].items()):
            if name and n != name:
                continue
            for ca, ce in e["careareas"].items():
                for site in ce["sites"]:
                    yield n, e, ca, ce, site, e["sites"][str(site)]

    def true_xy(self, ce, se):
        """The true csv-unit positions, from positions_px and the placement's words (the inverse)."""
        a = matrix_of(ce["placement"])
        px = np.array([p[1:] for p in se["positions_px"]])
        return (px - np.array(se["centre_px"])) @ np.linalg.inv(a).T + np.array(se["centre"])

    def csv_xy(self, name, se):
        rows = [p[0] for p in se["positions_px"]]
        return self.csv[name].iloc[rows][["WAFERXREL", "WAFERYREL"]].to_numpy(dtype=float)

    # ---- the files --------------------------------------------------------------------------------------

    def test_files_shapes_and_sizes(self):
        """Every file listed is written; five channels per site; sizes as the truth says; one care area per site;
        the csv's rows per site are the csv grid's cells."""
        root, truth = S.fixture("placed_approx")
        on_disk, total = set(), 0
        for d, _, fs in os.walk(root):
            for f in fs:
                rel = S.rel(os.path.join(d, f), root)
                if rel != "truth.json":
                    on_disk.add(rel)
                    total += os.path.getsize(os.path.join(d, f))
        self.assertEqual(on_disk, set(truth["files"]))
        self.assertEqual(sorted(self.p["csv"]), ["LOT07_W01", "LOT07_W02", "LOT08_W01"])
        for name, e in self.p["csv"].items():
            df = self.csv[name]
            self.assertEqual(set(df.groupby("SITE")["CAREAREA"].nunique()), {1}, name)
            for ca, ce in e["careareas"].items():
                cols, rows = ce["grid_cols_rows"]
                for site in ce["sites"]:
                    self.assertEqual(int(((df["SITE"] == site) & (df["CAREAREA"] == ca)).sum()), cols * rows)
                    for ch in ("internal",) + TOPO:
                        with Image.open(os.path.join(root, *self.files[(name, site, ch)]["path"].split("/"))) as im:
                            self.assertEqual(list(im.size), e["image_size"])
        self.assertEqual(self.p["n_images"], 5 * sum(len(e["sites"]) for e in self.p["csv"].values()))
        print("\n  placed_approx: %d csv, %d images, %d bytes; fixture ready in %.2f s (cached in the process)"
              % (len(self.p["csv"]), self.p["n_images"], total, self.made_s))

    def test_one_wafer_alone_is_the_same_bytes(self):
        """Reproducible from the seed: LOT08_W01 written alone (its own stream) equals the fixture's, file by file;
        the generator is fast enough for a test."""
        from tools.synth import placed_approx
        tmp = S.tmpdir("semlab-approx-one-")
        t0 = time.perf_counter()
        one = placed_approx.make(tmp, seed=7, only=["LOT08_W01"])
        dt = time.perf_counter() - t0
        n = 0
        for rel in one["files"]:
            self.assertEqual(sha1(os.path.join(tmp, *rel.split("/"))), sha1(os.path.join(self.root, *rel.split("/"))),
                             rel)
            n += 1
        self.assertEqual(n, 1 + 5 * len(self.p["csv"]["LOT08_W01"]["sites"]))
        self.assertEqual(one["placed_approx"]["csv"]["LOT08_W01"]["sites"], self.p["csv"]["LOT08_W01"]["sites"])
        print("\n  LOT08_W01 alone: %d files equal, written in %.2f s" % (n, dt))
        shutil.rmtree(tmp, ignore_errors=True)

    # ---- 1. the csv's error ---------------------------------------------------------------------------------

    def test_csv_error_as_the_truth_says(self):
        """The csv's position minus the true one, in pitches, is the truth's csv_err_pitch; per care area each csv
        column shares one x error and each row one y error (a jitter of at most 0.04 pitch around it); most
        positions are under a third of a pitch on both axes, every regular one under half, some over a third;
        the far row only is over half and under one."""
        lines = []
        for name, e in sorted(self.p["csv"].items()):
            for ca, ce in e["careareas"].items():
                pu = np.array(ce["pitch_units"])
                errs, design = [], []
                for site in ce["sites"]:
                    se = e["sites"][str(site)]
                    err = (self.csv_xy(name, se) - self.true_xy(ce, se)) / pu
                    np.testing.assert_allclose(err, np.array(se["csv_err_pitch"]), atol=2e-3,
                                               err_msg="%s %s %d" % (name, ca, site))
                    errs.append(err)
                    design.append(np.array(se["design_row_col"]))
                err, design = np.vstack(errs), np.vstack(design)
                ce_err = ce["csv_error"]
                for axis, idx, listed, kept in ((0, 1, ce_err["col_err_pitch"], ce["csv_cols_design"]),
                                                (1, 0, ce_err["row_err_pitch"], ce["csv_rows_design"])):
                    for k, want in zip(kept, listed):
                        got = err[design[:, idx] == k, axis]
                        self.assertLessEqual(float(np.abs(got - want).max()), 0.04 + 2e-3, (name, ca, axis, k))
                    self.assertAlmostEqual(float(np.mean(listed)), 0.0, places=3)     # centred
                far = ce_err["far_row"]
                on_far = design[:, 0] == far["design_row"] if far else np.zeros(len(err), bool)
                reg = np.abs(err[~on_far]).max(axis=1)
                self.assertLess(float(reg.max()), 0.5, (name, ca))
                share = float((reg < THIRD).mean())
                self.assertGreaterEqual(share, UNDER_THIRD_MIN, (name, ca))
                self.assertGreater(int((reg > THIRD).sum()), 0, (name, ca))
                if far:
                    ey = np.abs(err[on_far, 1])
                    self.assertTrue(((ey > 0.5) & (ey < 1.0)).all(), (name, ca, ey.min(), ey.max()))
                    self.assertEqual(int(on_far.sum()), ce["grid_cols_rows"][0] * len(ce["sites"]))
                lines.append("%s %s: %d positions, under a third %.0f %%, regular max %.3f, over a third %d%s" % (
                    name, ca, len(err), 100 * share, reg.max(), int((reg > THIRD).sum()),
                    "; far row %d at %.3f..%.3f" % (far["design_row"], ey.min(), ey.max()) if far else ""))
        fars = self.p["cases"]["far_row"]
        self.assertEqual([(f["csv"], f["carearea"]) for f in fars], [("LOT07_W01", "LE500")])
        print("\n  " + "\n  ".join(lines))

    def test_only_the_order_places_the_far_row(self):
        """Nearest structure against order: every regular csv position's nearest lattice point is its own
        structure; every position of the far row is nearer the next row's structure; the csv's rows, sorted by
        their y, keep the design order at least 0.4 pitch apart, so the k-th csv row is the k-th row of
        structures."""
        n_far = 0
        for name, e, ca, ce, site, se in self.each_site():
            pu = np.array(ce["pitch_units"])
            err = (self.csv_xy(name, se) - self.true_xy(ce, se)) / pu
            design = np.array(se["design_row_col"])
            nearest_row = design[:, 0] + np.round(err[:, 1]).astype(int)
            nearest_col = design[:, 1] + np.round(err[:, 0]).astype(int)
            far = ce["csv_error"]["far_row"]
            on_far = design[:, 0] == far["design_row"] if far else np.zeros(len(err), bool)
            self.assertTrue((nearest_col == design[:, 1]).all(), (name, ca, site))
            self.assertTrue((nearest_row[~on_far] == design[~on_far, 0]).all(), (name, ca, site))
            if far:
                self.assertTrue((nearest_row[on_far] == far["toward_design_row"]).all(), (name, ca, site))
                n_far += int(on_far.sum())
            y = self.csv_xy(name, se)[:, 1]
            rows = sorted(set(design[:, 0].tolist()))
            mean_y = [float(y[design[:, 0] == r].mean()) for r in rows]
            self.assertEqual(sorted(range(len(rows)), key=lambda i: mean_y[i]), list(range(len(rows))))
            lo = [float(y[design[:, 0] == b].min() - y[design[:, 0] == a].max()) / pu[1]
                  for a, b in zip(rows, rows[1:]) if b == a + 1]
            if lo:
                self.assertGreaterEqual(min(lo), 0.4, (name, ca, site))
        self.assertEqual(n_far, 36)      # 12 columns x 3 sites
        print("\n  far row: %d positions nearest the next row's structure, each still the k-th csv row" % n_far)

    def test_a_fit_by_order_gives_the_truths_placement(self):
        """With A from the truth, the least-squares offset that puts the csv's positions (matched by order: each
        on its own structure) on the true centres is the truth's site origin within 0.5 px: the row and column
        errors are centred, so placement equals truth stays testable on this csv."""
        worst = 0.0
        for name, e, ca, ce, site, se in self.each_site():
            a = matrix_of(ce["placement"])
            true_px = np.array([p[1:] for p in se["positions_px"]])
            fit = (true_px - (self.csv_xy(name, se) - np.array(se["centre"])) @ a.T).mean(axis=0)
            d = math.hypot(*(fit - np.array(se["centre_px"])))
            worst = max(worst, d)
            self.assertLessEqual(d, 0.5, (name, ca, site, fit.tolist(), se["centre_px"]))
        print("\n  fitted origin off the truth's by at most %.3f px" % worst)

    def test_contract_reference_offset_places_the_csv_at_csv_px(self):
        """E-488: contracts 1.7 places a site about the middle of the csv's own positions. With the whole offset
        `offset_px_contract` that arithmetic (A (p - mid(csv)) + image centre + offset) puts the csv's positions at
        `csv_px` within 1e-3 px; the constant against the truth's reference is A (csv_centre - centre), a few px and
        not one per care area (one placement offset cannot absorb it; the sites' own offsets do)."""
        worst, lo, hi, spread = 0.0, 1e9, 0.0, 0.0
        for name, e in sorted(self.p["csv"].items()):
            size = np.array(e["image_size"], dtype=float)
            for ca, ce in e["careareas"].items():
                a = matrix_of(ce["placement"])
                deltas = []
                for site in ce["sites"]:
                    se = e["sites"][str(site)]
                    xy = self.csv_xy(name, se)
                    mid = (xy.min(axis=0) + xy.max(axis=0)) / 2.0
                    np.testing.assert_allclose(mid, se["csv_centre"], atol=1e-9)
                    got = (xy - mid) @ a.T + (size - 1.0) / 2.0 + np.array(se["offset_px_contract"])
                    want = np.array([p[1:] for p in se["csv_px"]])
                    worst = max(worst, float(np.abs(got - want).max()))
                    d = np.array(se["csv_centre_delta_px"])
                    np.testing.assert_allclose(d, a @ (np.array(se["csv_centre"]) - np.array(se["centre"])), atol=1e-3)
                    np.testing.assert_allclose(np.array(se["offset_px_contract"]),
                                               np.array(ce["placement"]["offset_px"]) + np.array(se["shift_px"]) + d,
                                               atol=1e-3)
                    deltas.append(d)
                    lo, hi = min(lo, float(np.hypot(*d))), max(hi, float(np.hypot(*d)))
                deltas = np.array(deltas)
                spread = max(spread, float(np.ptp(deltas, axis=0).max()))
        self.assertLess(worst, 1e-3)
        self.assertGreater(spread, 0.1)
        print("\n  E-488: offset_px_contract puts the csv at csv_px within %.5f px; |A(csv_centre - centre)| %.2f to "
              "%.2f px, spread within a care area up to %.2f px" % (worst, lo, hi, spread))

    # ---- the structures ----------------------------------------------------------------------------------

    def test_structures_at_true_centres_not_at_the_csv(self):
        """The centroid of every whole structure (dots and spot left out symmetrically) is at its true centre,
        on Internal and on the mean of the four Topography images; the csv's own pixel is off it as its error
        says. Tolerance max(0.5 px, 0.1 R): the centroid leaves out three marks and their mirrors, which on the
        smallest pads (R 5.76 px) is most of the ring."""
        worst, n, off = {}, 0, []
        for name, e, ca, ce, site, se in self.each_site():
            if se["blank"]:
                continue
            a = matrix_of(ce["placement"])
            rad = ce["pad_radius_px"]
            tol = max(CENTRE_TOL, CENTRE_TOL_R * rad)
            marks = marks_of(a, rad, ce["brightest_offset_px"])
            inner = self.img(name, site)
            topo = sum(self.img(name, site, ch, norm=False) for ch in TOPO) / 4.0
            tbg = float(np.median(topo))
            for (sr, u, v), (_, cu, cv) in zip(se["positions_px"], se["csv_px"]):
                if sr in se["wiped_srcrows"]:
                    continue
                for im, bg in ((inner, 0.15), (topo, tbg + 0.05)):
                    gu, gv = centroid(im, u, v, rad, bg, marks)
                    d = math.hypot(gu - u, gv - v)
                    worst[(name, ca)] = max(worst.get((name, ca), 0.0), d)
                    self.assertLessEqual(d, tol, (name, ca, site, sr))
                off.append(math.hypot(cu - u, cv - v) / min(np.hypot(*a[:, 0]) * ce["pitch_units"][0],
                                                            np.hypot(*a[:, 1]) * ce["pitch_units"][1]))
                n += 1
        print("\n  %d structures: worst centroid off the true centre %s px; the csv's pixel off it by a median "
              "%.2f and a max %.2f of the smaller pitch" % (n, {"%s %s" % k: round(v, 2) for k, v in
                                                                 sorted(worst.items())},
                                                            float(np.median(off)), max(off)))

    def test_one_wiped_structure_per_wafer(self):
        """Background where the wiped structure was (every channel's scene), its four lattice neighbours whole."""
        wiped = self.p["cases"]["wiped"]
        self.assertEqual(sorted(w["csv"] for w in wiped), sorted(self.p["csv"]))
        for w in wiped:
            e = self.p["csv"][w["csv"]]
            ce = e["careareas"][w["carearea"]]
            se = e["sites"][str(w["site"])]
            im = self.img(w["csv"], w["site"])
            rad = ce["pad_radius_px"]
            u, v = w["true_px"]
            self.assertLess(abs(disc_mean(im, u, v, rad)), 0.1, w)
            a = matrix_of(ce["placement"])
            for step in (a[:, 0] * ce["pitch_units"][0], a[:, 1] * ce["pitch_units"][1]):
                for sgn in (1.0, -1.0):
                    self.assertGreater(disc_mean(im, u + sgn * step[0], v + sgn * step[1], rad), 0.4, w)
            self.assertEqual(se["wiped_srcrows"], [w["srcrow"]])
            self.assertIn([w["srcrow"]] + w["true_px"], [p for p in se["positions_px"]])
        print("\n  wiped: %s" % [(w["csv"], w["site"], w["design_row_col"]) for w in wiped])

    def test_blank_site_holds_no_structure(self):
        """LOT07_W01 site 103: its Internal is background and noise; its mean profiles are flat against those of a
        site with structures."""
        blank = self.p["cases"]["blank_site"]
        self.assertEqual([(b["csv"], b["site"]) for b in blank], [("LOT07_W01", 103)])
        im = self.img("LOT07_W01", 103)[:-6]
        other = self.img("LOT07_W01", 102)[:-6]
        self.assertLess(abs(float(np.median(im))), 0.05)
        ptp = [float(np.ptp(im.mean(axis=k))) for k in (0, 1)]
        ptp_other = [float(np.ptp(other.mean(axis=k))) for k in (0, 1)]
        self.assertLess(max(ptp), 0.05, ptp)
        self.assertGreater(min(ptp_other), 0.2, ptp_other)
        for ch in TOPO:
            t = self.img("LOT07_W01", 103, ch, norm=False)
            g = np.abs(np.diff(t, axis=1)).mean()
            self.assertLess(float(g), 0.05, ch)
        print("\n  blank site: profile ptp %s (a site with structures %s)" % (
            [round(x, 3) for x in ptp], [round(x, 3) for x in ptp_other]))

    # ---- 3. the gap and the flip ---------------------------------------------------------------------------

    def test_the_gap_decides_the_flip(self):
        """LOT08_W01 LE500 (flip x): the image's column peaks hold the csv's column gap mirrored, its row peaks the
        row gap as y-up puts it (row 0 of the csv at the bottom). Of every turn (0, 90, 180, 270) and flip (none, x,
        y), one matrix only puts the csv's columns and rows, in their order, on the peaks: the truth's. The column
        gap tells flip x from no flip; the row gap tells it from a turn of 180."""
        gaps = self.p["cases"]["gap_flip"]
        self.assertEqual([(g["csv"], g["carearea"], g["flip"]) for g in gaps], [("LOT08_W01", "LE500", "x")])
        e = self.p["csv"]["LOT08_W01"]
        ce = e["careareas"]["LE500"]
        a = matrix_of(ce["placement"])
        pitch = np.array([abs(a[0, 0]) * ce["pitch_units"][0], abs(a[1, 1]) * ce["pitch_units"][1]])
        n_cols, n_rows = ce["design_cols_rows"]
        kept_c, kept_r = ce["csv_cols_design"], ce["csv_rows_design"]
        self.assertEqual((ce["missing_cols"], ce["missing_rows"]), ([6], [1]))
        def norm(idx):
            return sorted(int(i) - min(idx) for i in idx)

        fits_all = set()
        for site in ce["sites"]:
            im = self.img("LOT08_W01", site)[:-6]
            seen = []
            for axis, kept in ((0, kept_c), (1, kept_r)):
                prof = im.mean(axis=axis)        # axis 0: the mean over rows, the x profile
                pk = profile_peaks(prof, pitch[axis], ce["pad_radius_px"])
                self.assertEqual(len(pk), len(kept), (site, axis, pk))
                seen.append(norm([int(round((p - pk[0]) / pitch[axis])) for p in pk]))
            self.assertEqual(seen[0], norm([n_cols - 1 - k for k in kept_c]), site)      # the gap mirrored
            self.assertNotEqual(seen[0], norm(kept_c), site)
            self.assertEqual(seen[1], norm([n_rows - 1 - k for k in kept_r]), site)      # y up the image
            # the comb: which matrices put the csv's (col, row) design indices, in order, on the peaks
            fits = []
            for turn in (0, 90, 180, 270):
                for flip in ("none", "x", "y"):
                    m = matrix_of({"px_per_unit": 1.0, "turn_deg": turn, "flip": flip})
                    pts = np.array([[c, r] for r in kept_r for c in kept_c], dtype=float) @ m.T
                    if norm(sorted(set(np.round(pts[:, 0]).astype(int)))) == seen[0] and \
                            norm(sorted(set(np.round(pts[:, 1]).astype(int)))) == seen[1]:
                        fits.append((turn, flip, tuple(m.ravel().tolist())))
            mats = set(f[2] for f in fits)
            self.assertEqual(len(mats), 1, (site, fits))
            self.assertEqual(list(mats)[0], tuple(matrix_of(dict(ce["placement"], px_per_unit=1.0)).ravel()
                                                  .tolist()))
            fits_all.update((f[0], f[1]) for f in fits)
        self.assertEqual(ce["flip_cue"], "gap")
        self.assertEqual({c["flip_cue"] for n, x in self.p["csv"].items() for k, c in x["careareas"].items()
                          if (n, k) != ("LOT08_W01", "LE500")}, {"even"})
        print("\n  LOT08_W01 LE500: column peaks hold design column %d's gap mirrored, row peaks row %d's; one "
              "matrix fits, named %s" % (ce["missing_cols"][0], ce["missing_rows"][0], sorted(fits_all)))

    # ---- 5. what tells the turn ----------------------------------------------------------------------------

    def test_counts_and_extents_of_the_lines(self):
        """The lines of structures on each axis, counted from the image's profiles: 30 on x and 20 on y on
        LOT07_W02 LE1000 (turned 90, 30 rows x 20 columns: the counts decide); more lines than the csv's, in the
        csv's proportion, on LOT07_W01 LE1000 and LOT07_W02 LE500 (the extents); within one line both ways on
        LOT08_W01 LE1000 (neither)."""
        want = {("LOT07_W02", "LE1000"): "counts", ("LOT07_W01", "LE1000"): "extents",
                ("LOT07_W02", "LE500"): "extents", ("LOT08_W01", "LE1000"): "none",
                ("LOT07_W01", "LE500"): "pitch", ("LOT08_W01", "LE500"): "pitch"}
        got_cue = {(n, k): c["orientation_cue"] for n, x in self.p["csv"].items() for k, c in x["careareas"].items()}
        self.assertEqual(got_cue, want)
        lines = []
        for (name, ca), cue in sorted(want.items()):
            if cue == "pitch":
                continue
            e = self.p["csv"][name]
            ce = e["careareas"][ca]
            cols, rows = ce["grid_cols_rows"]
            turned = ce["placement"]["turn_deg"] % 180 == 90
            csv_xy = (rows, cols) if turned else (cols, rows)
            pitch = ce["pitch_nm"][0] / e["nm_per_px"]
            for site in ce["sites"]:
                se = e["sites"][str(site)]
                if se["blank"]:
                    continue
                im = self.img(name, site)[:-6]
                seen = tuple(len(profile_peaks(im.mean(axis=ax), pitch, ce["pad_radius_px"])) for ax in (0, 1))
                truth_seen = tuple(se["image_lines_xy"])
                self.assertLessEqual(max(abs(seen[0] - truth_seen[0]), abs(seen[1] - truth_seen[1])), 1,
                                     (name, ca, site, seen, truth_seen))
                if cue == "counts":
                    self.assertEqual(seen, csv_xy, (name, ca, site))
                    self.assertEqual(truth_seen, csv_xy)
                elif cue == "extents":
                    self.assertNotEqual(seen, csv_xy)
                    self.assertGreaterEqual((seen[0] - seen[1]) * np.sign(csv_xy[0] - csv_xy[1]), 2, (name, site))
                else:
                    self.assertLessEqual(abs(seen[0] - seen[1]), 1, (name, ca, site, seen))
                lines.append("%s %s site %d: csv %d rows x %d cols, turn %d; the image shows %d x %d lines (x, y) -> %s"
                             % (name, ca, site, rows, cols, ce["placement"]["turn_deg"], seen[0], seen[1], cue))
        print("\n  " + "\n  ".join(lines))

    # ---- 6. the best point ---------------------------------------------------------------------------------

    def test_brightest_pixel_is_off_the_best_point(self):
        """Of each whole structure the brightest pixel (3 x 3 mean, Internal) is the spot: within 1.5 px of the true
        centre + brightest_offset_px for 90 % or more, and at least half a pad radius from the true centre for 99 %
        or more (3 of 1799 on the smallest pads, R 5.76 px, are noise brighter than a 0.86 px spot); the best point
        (the disc's centre) is the true centre (test above)."""
        lines = []
        for name, e in sorted(self.p["csv"].items()):
            for ca, ce in e["careareas"].items():
                rad = ce["pad_radius_px"]
                spot = np.array(ce["brightest_offset_px"])
                self.assertGreaterEqual(math.hypot(*spot), 0.7 * rad)
                near, far_ok, n = 0, 0, 0
                for site in ce["sites"]:
                    se = e["sites"][str(site)]
                    if se["blank"]:
                        continue
                    im = self.img(name, site)
                    sm = (im[:-2, :-2] + im[1:-1, :-2] + im[2:, :-2] + im[:-2, 1:-1] + im[1:-1, 1:-1] + im[2:, 1:-1]
                          + im[:-2, 2:] + im[1:-1, 2:] + im[2:, 2:]) / 9.0
                    for sr, u, v in se["positions_px"]:
                        if sr in se["wiped_srcrows"]:
                            continue
                        c0, c1 = int(u - rad), int(u + rad) + 1
                        r0, r1 = int(v - rad), int(v + rad) + 1
                        cc, rr = np.meshgrid(np.arange(c0, c1), np.arange(r0, r1))
                        inside = np.hypot(cc - u, rr - v) <= rad
                        vals = np.where(inside, sm[r0 - 1:r1 - 1, c0 - 1:c1 - 1], -np.inf)
                        j = np.unravel_index(int(np.argmax(vals)), vals.shape)
                        bu, bv = float(cc[j]), float(rr[j])
                        near += math.hypot(bu - u - spot[0], bv - v - spot[1]) <= 1.5
                        far_ok += math.hypot(bu - u, bv - v) >= 0.5 * rad
                        n += 1
                self.assertGreaterEqual(near / float(n), 0.9, (name, ca, near, n))
                self.assertGreaterEqual(far_ok / float(n), 0.99, (name, ca, far_ok, n))
                lines.append("%s %s: brightest at the spot for %d of %d, off the centre by half R or more for %d "
                             "(spot %.2f px from the centre, R %.2f)" % (name, ca, near, n, far_ok,
                                                                        math.hypot(*spot), rad))
        print("\n  " + "\n  ".join(lines))

    # ---- the planted correlation ---------------------------------------------------------------------------

    def test_check_feature_planted_at_the_true_centres(self):
        """r of the check feature with the core's level: high at the true centres, much lower at the csv's own
        pixels, at chance one pitch off; the numbers are the generator's (placed_approx.scores)."""
        lines = []
        for name, e in sorted(self.p["csv"].items()):
            for ca, ce in e["careareas"].items():
                a = matrix_of(ce["placement"])
                steps = {"pitch_x": a @ np.array([ce["pitch_units"][0], 0.0]),
                         "pitch_y": a @ np.array([0.0, ce["pitch_units"][1]])}
                got = {w: [] for w in ("true", "csv", "pitch_x", "pitch_y")}
                vals = []
                for site in ce["sites"]:
                    se = e["sites"][str(site)]
                    if se["blank"]:
                        continue
                    im = self.img(name, site)
                    keep = [i for i, p in enumerate(se["positions_px"]) if p[0] not in se["wiped_srcrows"]]
                    tp = np.array([se["positions_px"][i][1:] for i in keep])
                    cp = np.array([se["csv_px"][i][1:] for i in keep])
                    vals.append(self.csv[name][CHECK].to_numpy(dtype=float)[[se["positions_px"][i][0] for i in keep]])
                    got["true"].append(roi(im, tp, ce["roi_half_px"]))
                    got["csv"].append(roi(im, cp, ce["roi_half_px"]))
                    for w, st in steps.items():
                        got[w].append(roi(im, tp + st, ce["roi_half_px"]))
                v = np.concatenate(vals)
                r = {w: r_of(np.concatenate(x), v) for w, x in got.items()}
                want = self.p["scores"][name][ca]
                for w in r:
                    self.assertAlmostEqual(r[w], want[w], places=3)
                self.assertGreaterEqual(r["true"], TRUE_MIN, (name, ca))
                self.assertLessEqual(r["csv"], r["true"] - CSV_DROP, (name, ca))
                self.assertLessEqual(max(abs(r["pitch_x"]), abs(r["pitch_y"])), WRONG_MAX, (name, ca))
                lines.append("%s %s: %s" % (name, ca, {w: round(x, 3) for w, x in r.items()}))
        print("\n  " + "\n  ".join(lines))


class PlacedApproxInTheWorkspaceTest(unittest.TestCase):
    """The csv through the product's own position grid (site_positions, contracts 1.6): with the seeded error the
    csv still reads its R x C, and its ROW and COL are the design rows and columns in order (the gap skipped)."""

    @classmethod
    def setUpClass(cls):
        cls.data = S.need("semlab.data", "Workspace")
        S.need_call(cls.data.Workspace, "site_positions", "dataset_id", "site", "carearea")
        cls.root, cls.p = approx()
        cls.dir = S.tmpdir("semlab-approx-ws-")
        cls.ws = cls.data.Workspace(os.path.join(cls.dir, "ws"))
        cls.ws.scan_source(cls.ws.add_source(os.path.join(cls.root, "placed_approx")))
        ds = cls.ws.sem_datasets()
        cls.ids = dict(zip(ds["name"], ds["id"].astype(int)))
        for did in cls.ids.values():
            cls.ws.summarise_sem(int(did))

    @classmethod
    def tearDownClass(cls):
        cls.ws.close()
        shutil.rmtree(cls.dir, ignore_errors=True)

    def test_csv_grid_reads_its_rows_and_columns(self):
        lines = []
        for name, e in sorted(self.p["csv"].items()):
            for ca, ce in e["careareas"].items():
                cols, rows = ce["grid_cols_rows"]
                rank_r = {k: i for i, k in enumerate(ce["csv_rows_design"])}
                rank_c = {k: i for i, k in enumerate(ce["csv_cols_design"])}
                for site in ce["sites"]:
                    se = e["sites"][str(site)]
                    got = self.ws.site_positions(self.ids[name], site, carearea=ca)
                    self.assertEqual(got["SRCROW"].tolist(), [p[0] for p in se["positions_px"]], (name, site))
                    self.assertEqual((int(got["ROW"].max()) + 1, int(got["COL"].max()) + 1), (rows, cols),
                                     (name, ca, site))
                    want_r = np.array([rank_r[d[0]] for d in se["design_row_col"]])
                    want_c = np.array([rank_c[d[1]] for d in se["design_row_col"]])
                    gr, gc = got["ROW"].to_numpy(), got["COL"].to_numpy()
                    # ROW may count down the wafer (y up) or up: either way the design order
                    self.assertTrue((gr == want_r).all() or (gr == rows - 1 - want_r).all(), (name, ca, site))
                    self.assertTrue((gc == want_c).all() or (gc == cols - 1 - want_c).all(), (name, ca, site))
                lines.append("%s %s: %d x %d (rows x cols) read on every site" % (name, ca, rows, cols))
        print("\n  " + "\n  ".join(lines))


if __name__ == "__main__":
    unittest.main()
