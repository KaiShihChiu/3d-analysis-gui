"""The `placed` fixture (D-50 part D, D-51; W8-qa-image-fixture): images that match their csv.

What every later line on placements is proved on, held here with numpy and Pillow only, from the files as written
and the placement truth.json states (`placed`): a structure's centre is at the placed pixel; the dark dots show the
turn and the flip; the check feature (GLR_FSW_L0) follows the core's gray level at the right placement and is at
chance one pitch off, mirrored, turned or at the other scale that fits; the smooth feature (GLR_TCD_L0) scores the
same one pitch off (it cannot tell neighbours apart); raw gray levels jump between images and the reference levels
take it out; the four Topography images are aligned and differ. The ROI means are computed here, apart from the
generator's own `placed.scores`, and must give its numbers.

Two tests read the fixture with calls the product has (`image_pixel_size`; `site_positions`, `folder_coverage`,
the folder's proposed csv): they skip only while a call is absent."""
import math
import os
import shutil
import unittest

import numpy as np
import pandas as pd
from PIL import Image

from tests.e2e import _support as S

DATA = "semlab.data"
CHECK, SMOOTH, NULL = "GLR_FSW_L0", "GLR_TCD_L0", "GLR_HGT_L0"
TOPO = ("topo1", "topo2", "topo3", "topo4")

# bars (seed 7, measured by placed.scores and again here)
RIGHT_MIN = 0.70          # check feature, pooled over a care area's sites, reference levels taken out
SITE_MIN = 0.55           # the same per site (24 or 25 positions)
WRONG_MAX = 0.35          # |r| of the check feature at a wrong placement
SMOOTH_MIN = 0.30         # the smooth feature at the right placement and one pitch off
SMOOTH_SAME = 0.20        # |right - one pitch off| of the smooth feature
CENTRE_TOL = 0.5          # px: the gray-level centroid of a pad against its placed pixel (0.20 measured)


def placed():
    root, truth = S.fixture("placed")
    return root, truth["placed"]


def load(root, rel):
    with Image.open(os.path.join(root, *rel.split("/"))) as img:
        mode, size = img.mode, img.size
        a = np.asarray(img).astype(np.float64)
    return a / (255.0 if mode == "L" else 65535.0), mode, size


def matrix_of(placement):
    """A from the words (turn, flip, scale), as truth's `placement` text says: independent of the generator."""
    k = placement["px_per_unit"]
    a = np.array([[k, 0.0], [0.0, -k]])
    if placement["flip"] == "x":
        a = np.diag([-1.0, 1.0]) @ a
    elif placement["flip"] == "y":
        a = np.diag([1.0, -1.0]) @ a
    t = math.radians(placement["turn_deg"])
    c, s = round(math.cos(t)), round(math.sin(t))
    return np.array([[c, s], [-s, c]]) @ a


def site_pixels(entry, ca, site, xy, step=(0.0, 0.0), m=None):
    """The placed pixels of a site's csv positions, from the truth's words."""
    ce = entry["careareas"][ca]
    a = matrix_of(ce["placement"]) if m is None else m
    w, h = entry["image_size"]
    centre = (xy.min(axis=0) + xy.max(axis=0)) / 2.0
    shift = np.array(entry["site_shift_px"].get(str(site), [0, 0]), dtype=float)
    origin = np.array([(w - 1) / 2.0, (h - 1) / 2.0]) + np.array(ce["placement"]["offset_px"], dtype=float) + shift
    return (xy + np.array(step) - centre) @ a.T + origin


def roi(img, pts, half):
    h, w = img.shape
    out = np.full(len(pts), np.nan)
    for i, (u, v) in enumerate(pts):
        c, r = int(round(u)), int(round(v))
        if half <= c < w - half and half <= r < h - half:
            out[i] = img[r - half:r + half + 1, c - half:c + half + 1].mean()
    return out


def r_of(a, b):
    ok = np.isfinite(a) & np.isfinite(b)
    return float(np.corrcoef(a[ok], b[ok])[0, 1])


def centroid(img, u, v, radius, bg, dots=()):
    """The centroid of the gray level above the background in a disc around (u, v). `dots`: (offset, radius) of the
    dark dots; each is left out with its mirror image through (u, v), so the measure stays symmetric."""
    h, w = img.shape
    c0, c1 = max(0, int(u - radius - 2)), min(w, int(u + radius + 3))
    r0, r1 = max(0, int(v - radius - 2)), min(h, int(v + radius + 3))
    cc, rr = np.meshgrid(np.arange(c0, c1, dtype=float), np.arange(r0, r1, dtype=float))
    keep = np.hypot(cc - u, rr - v) <= radius + 1.0
    for off, rad in dots:
        for sgn in (1.0, -1.0):
            keep &= np.hypot(cc - u - sgn * off[0], rr - v - sgn * off[1]) > rad + 1.0
    wgt = np.clip(img[r0:r1, c0:c1] - bg, 0.0, None) * keep
    return float((wgt * cc).sum() / wgt.sum()), float((wgt * rr).sum() / wgt.sum())


def dots_of(a, radius):
    """The two dark dots of a pad (offset in pixels, radius), from the placement's A (truth's drawing words)."""
    dx, dy = a[:, 0] / np.hypot(*a[:, 0]), a[:, 1] / np.hypot(*a[:, 1])
    return ((0.78 * radius * dx, 0.20 * radius), (0.78 * radius * dy, 0.13 * radius))


class PlacedFixtureTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.root, cls.p = placed()
        cls.csv = {n: pd.read_csv(os.path.join(cls.root, *e["path"].split("/"))) for n, e in cls.p["csv"].items()}
        cls.files = {(f["csv"], f["SITE"], f["channel"]): f for f in cls.p["files"]}
        cls._img = {}

    def img(self, name, site, channel):
        key = (name, site, channel)
        if key not in self._img:
            f = self.files[key]
            self._img[key] = load(self.root, f["path"])[0]
        return self._img[key]

    def sites(self, name, ca):
        df = self.csv[name]
        sub = df.loc[df["CAREAREA"] == ca]
        for site in self.p["csv"][name]["careareas"][ca]["sites"]:
            rows = sub.loc[sub["SITE"] == site]
            yield site, rows, rows[["WAFERXREL", "WAFERYREL"]].to_numpy(dtype=float)

    def test_files_shapes_and_sizes(self):
        """Every file listed is written; per site five channels; sizes, 8 and 16 bit as the truth says; the owner's
        shape gives a site number one care area, the other shape both."""
        root, truth = S.fixture("placed")
        on_disk = set()
        total = 0
        for d, _, fs in os.walk(root):
            for f in fs:
                rel = S.rel(os.path.join(d, f), root)
                if rel != "truth.json":
                    on_disk.add(rel)
                    total += os.path.getsize(os.path.join(d, f))
        self.assertEqual(on_disk, set(truth["files"]))
        modes = set()
        for name, e in self.p["csv"].items():
            df = self.csv[name]
            areas = df.groupby("SITE")["CAREAREA"].nunique()
            self.assertEqual(set(areas), {1} if e["shape"] == "owner" else {2}, name)
            for site in sorted(set(df["SITE"])):
                for ch in ("internal",) + TOPO:
                    f = self.files[(name, int(site), ch)]
                    with Image.open(os.path.join(root, *f["path"].split("/"))) as img:
                        self.assertEqual(list(img.size), e["image_size"], f["path"])
                        modes.add(img.mode)
                        self.assertEqual(img.mode, "L" if e["bits"] == 8 else "I;16", f["path"])
            n_img = sum(1 for f in self.p["files"] if f["csv"] == name)
            self.assertEqual(n_img, 5 * df["SITE"].nunique(), name)
        self.assertEqual(modes, {"L", "I;16"})
        self.assertEqual({e["unit"] for e in self.p["csv"].values()}, {"um", "mm"})
        self.assertEqual({e["nm_per_px"] for e in self.p["csv"].values()}, {1.0, 0.5})
        self.assertEqual({(e["careareas"]["LE500"]["placement"]["turn_deg"], e["careareas"]["LE500"]["placement"]
                          ["flip"]) for e in self.p["csv"].values()}, {(0, "none"), (90, "x")})
        print("\n  placed: %d csv, %d images, %d bytes (images and csv)" % (len(self.p["csv"]), self.p["n_images"],
                                                                         total))

    def test_csv_positions_follow_their_unit_and_the_candidates(self):
        """The csv's spacing is the pitch in its own unit; the scale candidates that fit are the truth's."""
        for name, e in self.p["csv"].items():
            per_unit = {"um": 1e3, "mm": 1e6}[e["unit"]]
            for ca, ce in e["careareas"].items():
                cols, rows = ce["grid_cols_rows"]
                want = np.array([(cols - 1) * ce["pitch_nm"][0], (rows - 1) * ce["pitch_nm"][1]]) / per_unit
                for site, _rows, xy in self.sites(name, ca):
                    ext = xy.max(axis=0) - xy.min(axis=0)
                    np.testing.assert_allclose(ext, want, atol=0.5 / per_unit, err_msg="%s %s %d" % (name, ca, site))
                    self.assertEqual(len(xy), cols * rows)
            for c in e["scale_candidates"]:
                factor = {"um": 1e3, "mm": 1e6}[c["unit"]] / per_unit / c["nm_per_px"]
                ext = max((ce["grid_cols_rows"][0] - 1) * ce["pitch_nm"][0] for ce in e["careareas"].values())
                fits = ext * factor <= e["image_size"][0]
                self.assertEqual(c["fits"], bool(fits), (name, c))
            true = [c for c in e["scale_candidates"] if c["true"]]
            self.assertEqual(len(true), 1)
            self.assertTrue(true[0]["fits"] and not true[0]["too_fine"], name)

    def test_placed_pixels_are_the_truths(self):
        """The pixels truth.json lists equal the placement's words applied to the csv positions."""
        n = 0
        for name, e in self.p["csv"].items():
            for ca in e["careareas"]:
                for site, rows, xy in self.sites(name, ca):
                    got = site_pixels(e, ca, site, xy)
                    listed = e["sites"][str(site)]["positions_px"]
                    if ca == e["sites"][str(site)]["careareas"][0]:
                        self.assertEqual([r[0] for r in listed], [int(i) for i in rows.index], (name, site))
                    np.testing.assert_allclose(got, np.array([r[1:] for r in listed]), atol=2e-3)
                    n += len(got)
        print("\n  %d placed positions equal the placement's words" % n)

    def test_structure_centre_at_the_placed_pixel(self):
        """The centroid of each pad's gray level is at its placed pixel, on Internal and on the mean of the four
        Topography images; a stage-shifted site is at its own shift, not at the care area's offset."""
        worst, shifted = 0.0, []
        for name, e in self.p["csv"].items():
            for ca, ce in e["careareas"].items():
                rad = ce["pad_radius_px"]
                dots = dots_of(matrix_of(ce["placement"]), rad)
                for site, _rows, xy in self.sites(name, ca):
                    pts = site_pixels(e, ca, site, xy)
                    f = self.files[(name, site, "internal")]
                    inner = (self.img(name, site, "internal") - f["background_level"]) / (
                        f["ring_level"] - f["background_level"])
                    topo = sum(self.img(name, site, ch) for ch in TOPO) / 4.0
                    tbg = float(np.median(topo))
                    for u, v in pts:
                        for im, bg in ((inner, 0.15), (topo, tbg + 0.05)):
                            cu, cv = centroid(im, u, v, rad, bg, dots)
                            worst = max(worst, math.hypot(cu - u, cv - v))
                    shift = e["site_shift_px"].get(str(site))
                    if shift:
                        # from the care area's own placement (no shift), the pad's centroid followed: it ends at the
                        # site's shift
                        found = []
                        for u, v in pts - np.array(shift):
                            for _ in range(6):
                                u, v = centroid(inner, u, v, rad, 0.15, dots)
                            found.append((u, v))
                        moved = np.median(np.array(found) - (pts - np.array(shift)), axis=0)
                        shifted.append((name, site, shift, [round(float(x), 2) for x in moved]))
                        self.assertLessEqual(math.hypot(*(moved - np.array(shift))), CENTRE_TOL, (name, site, moved))
        self.assertLessEqual(worst, CENTRE_TOL)
        self.assertEqual(len(shifted), sum(len(e["site_shift_px"]) for e in self.p["csv"].values()))
        print("\n  worst centroid off its placed pixel %.2f px; stage-shifted sites seen off the care area's "
              "offset by %s" % (worst, shifted))

    def test_turn_and_flip_show_in_the_dark_dots(self):
        """The larger dark dot of every pad lies toward the csv's +x, the smaller toward +y, as A says: on LOT06_W01
        (turned 90, flipped x) +x is down the image and +y to the left."""
        for name, e in self.p["csv"].items():
            for ca, ce in e["careareas"].items():
                a = matrix_of(ce["placement"])
                rad = ce["pad_radius_px"]
                dx, dy = a[:, 0] / np.hypot(*a[:, 0]), a[:, 1] / np.hypot(*a[:, 1])
                for site, _rows, xy in self.sites(name, ca):
                    f = self.files[(name, site, "internal")]
                    im = (self.img(name, site, "internal") - f["background_level"]) / (
                        f["ring_level"] - f["background_level"])
                    pts = site_pixels(e, ca, site, xy)
                    at = lambda d: roi(im, pts + 0.78 * rad * d, 0)  # noqa: E731
                    self.assertLess(np.nanmedian(at(dx)), 0.35, (name, ca, site, "+x"))
                    self.assertGreater(np.nanmedian(at(-dx)), 0.7, (name, ca, site, "-x"))
                    if rad * 0.13 >= 1.0:
                        self.assertLess(np.nanmedian(at(dy)), 0.6, (name, ca, site, "+y"))
            if name == "LOT06_W01":
                a = matrix_of(e["careareas"]["LE500"]["placement"])
                self.assertEqual(np.sign(a[:, 0]).tolist(), [0.0, 1.0])      # +x: down
                self.assertEqual(np.sign(a[:, 1]).tolist(), [-1.0, 0.0])     # +y: left

    def _scores(self, name, ca, ways):
        e = self.p["csv"][name]
        ce = e["careareas"][ca]
        half = ce["roi_half_px"]
        out = {w: {"norm": [], "raw": []} for w in ways}
        vals = {f: [] for f in (CHECK, SMOOTH, NULL)}
        per_site = {}
        for site, rows, xy in self.sites(name, ca):
            f = self.files[(name, site, "internal")]
            im = self.img(name, site, "internal")
            for feat in vals:
                vals[feat].append(rows[feat].to_numpy(dtype=float))
            for w, (m, step) in ways.items():
                raw = roi(im, site_pixels(e, ca, site, xy, step, m), half)
                out[w]["raw"].append(raw)
                out[w]["norm"].append((raw - f["background_level"]) / (f["ring_level"] - f["background_level"]))
            per_site[site] = r_of(out["right"]["norm"][-1], vals[CHECK][-1])
        v = {k: np.concatenate(a) for k, a in vals.items()}
        res = {w: {kind: {feat: r_of(np.concatenate(a), v[feat]) for feat in v} for kind, a in d.items()}
               for w, d in out.items()}
        return res, per_site

    def _ways(self, e, ca):
        ce = e["careareas"][ca]
        a = matrix_of(ce["placement"])
        px, py = ce["pitch_units"]
        ways = {"right": (a, (0.0, 0.0)), "pitch_x": (a, (px, 0.0)), "pitch_y": (a, (0.0, py)),
                "flip_x": (a @ np.diag([-1.0, 1.0]), (0.0, 0.0)),
                "turn_90": (a @ np.array([[0.0, -1.0], [1.0, 0.0]]), (0.0, 0.0))}
        k = ce["placement"]["px_per_unit"]
        for c in e["scale_candidates"]:
            if c["fits"] and not c["too_fine"] and not c["true"]:
                ways["scale_%g" % (c["px_per_unit"] / k)] = (a * (c["px_per_unit"] / k), (0.0, 0.0))
        return ways

    def test_planted_correlation_at_the_right_placement_only(self):
        """D-51's proof on this fixture: the check feature at the right placement, chance at every wrong one; the
        numbers are the generator's (placed.scores)."""
        lines = []
        n_scale = 0
        for name, e in self.p["csv"].items():
            for ca in e["careareas"]:
                ways = self._ways(e, ca)
                n_scale += sum(1 for w in ways if w.startswith("scale_"))
                got, per_site = self._scores(name, ca, ways)
                want = self.p["scores"][name][ca]
                for w in ways:
                    self.assertAlmostEqual(got[w]["norm"][CHECK], want[w]["internal_norm"][CHECK], places=3)
                    self.assertAlmostEqual(got[w]["raw"][CHECK], want[w]["internal_raw"][CHECK], places=3)
                right = got["right"]["norm"][CHECK]
                self.assertGreaterEqual(right, RIGHT_MIN, (name, ca))
                self.assertGreaterEqual(min(per_site.values()), SITE_MIN, (name, ca, per_site))
                wrong = {w: round(got[w]["norm"][CHECK], 3) for w in ways if w != "right"}
                for w, r in wrong.items():
                    self.assertLessEqual(abs(r), WRONG_MAX, (name, ca, w))
                    self.assertLessEqual(abs(r), right / 2.0, (name, ca, w))
                for w in ways:
                    self.assertLessEqual(abs(got[w]["norm"][NULL]), WRONG_MAX, (name, ca, w, NULL))
                lines.append("%s %s right %.3f (per site >= %.3f, chance p99 %.3f), wrong %s" % (
                    name, ca, right, min(per_site.values()), want["chance_p99"], wrong))
        self.assertEqual(n_scale, 4, "the two 0.5 nm wafers offer the 1 nm scale too, in both care areas")
        print("\n  " + "\n  ".join(lines))

    def test_smooth_feature_cannot_tell_neighbours_apart(self):
        """GLR_TCD_L0 (a plane over the site) scores about the same one pitch off as at the right placement."""
        lines = []
        for name, e in self.p["csv"].items():
            for ca in e["careareas"]:
                ways = self._ways(e, ca)
                got, _ = self._scores(name, ca, {w: ways[w] for w in ("right", "pitch_x", "pitch_y")})
                r = {w: got[w]["norm"][SMOOTH] for w in got}
                for w, v in r.items():
                    self.assertGreaterEqual(v, SMOOTH_MIN, (name, ca, w))
                    self.assertLessEqual(abs(v - r["right"]), SMOOTH_SAME, (name, ca, w))
                lines.append("%s %s %s" % (name, ca, {w: round(v, 3) for w, v in r.items()}))
        print("\n  " + "\n  ".join(lines))

    def test_raw_gray_jumps_and_the_reference_levels_take_it_out(self):
        """Each file has its own gain and offset: the measured background differs between files, and equals the
        truth's background level; with the background and ring levels taken out the check feature scores higher
        than on raw gray, pooled over the sites."""
        bgs = []
        for name, e in self.p["csv"].items():
            for site in sorted(set(self.csv[name]["SITE"])):
                f = self.files[(name, int(site), "internal")]
                im = self.img(name, int(site), "internal")[:-6]
                bg = float(np.median(im))
                self.assertAlmostEqual(bg, f["background_level"], delta=0.012, msg=f["path"])
                bgs.append(bg)
        self.assertGreater(max(bgs) - min(bgs), 0.1)
        gains = []
        for name, cas in self.p["scores"].items():
            for ca, s in cas.items():
                gains.append(s["right"]["internal_norm"][CHECK] - s["right"]["internal_raw"][CHECK])
                self.assertGreaterEqual(gains[-1], -0.01, (name, ca))
        self.assertGreater(float(np.mean(gains)), 0.05)
        print("\n  background %.3f..%.3f over %d files; reference levels add %.3f to r on average"
              % (min(bgs), max(bgs), len(bgs), float(np.mean(gains))))

    def test_topographies_are_aligned_and_differ(self):
        """The four Topography images of a site differ from each other, and their mean follows Internal more closely
        than any one of them (a real mean, not a copy)."""
        worst_gap = 1.0
        for name, e in self.p["csv"].items():
            for site in sorted(set(self.csv[name]["SITE"])):
                site = int(site)
                inner = self.img(name, site, "internal")[:-6]
                topo = [self.img(name, site, ch)[:-6] for ch in TOPO]
                for i in range(4):
                    for j in range(i + 1, 4):
                        self.assertGreater(float(np.abs(topo[i] - topo[j]).mean()), 0.02, (name, site, i, j))
                mean = sum(topo) / 4.0
                r_mean = float(np.corrcoef(mean.ravel(), inner.ravel())[0, 1])
                r_one = max(float(np.corrcoef(t.ravel(), inner.ravel())[0, 1]) for t in topo)
                self.assertGreater(r_mean, r_one, (name, site))
                worst_gap = min(worst_gap, r_mean - r_one)
        print("\n  the mean of the four follows Internal better than any one, by >= %.3f in r" % worst_gap)

    def test_tiff_tags_as_the_truth_says(self):
        """Tag 34682 (FEI) on LOT05_W01, 34118 (Zeiss) on LOT06_W01's odd sites, an ImageJ description on LOT06_W02,
        none on the rest (read with Pillow)."""
        tag_of = {"fei": 34682, "zeiss": 34118, "imagej": 270}
        kinds = {}
        for f in self.p["files"]:
            with Image.open(os.path.join(self.root, *f["path"].split("/"))) as img:
                tags = set(img.tag_v2.keys())
            for kind, t in tag_of.items():
                self.assertEqual(t in tags, f["tag"] == kind, (f["path"], kind))
            kinds[f["tag"]] = kinds.get(f["tag"], 0) + 1
        self.assertEqual(kinds, {"fei": 40, "zeiss": 20, "imagej": 20, None: 60})

    def test_product_reads_the_pixel_size_tags(self):
        """semlab.data.image_pixel_size reads each tag as the truth's nm per pixel, and 'unknown' where none."""
        data = S.need(DATA, "image_pixel_size")
        for f in self.p["files"]:
            ps = data.image_pixel_size(os.path.join(self.root, *f["path"].split("/")))
            if f["tag"] is None:
                self.assertEqual(ps.source, "unknown", f["path"])
            else:
                self.assertEqual(ps.source, f["tag"], f["path"])
                self.assertAlmostEqual(ps.x_nm, f["tag_nm_per_px"], places=6)
                self.assertAlmostEqual(ps.y_nm, f["tag_nm_per_px"], places=6)


class PlacedInTheWorkspaceTest(unittest.TestCase):
    """The fixture through the calls builder-data has built (W8-data-image-link): the folders' csv proposed by path,
    the coverage, and site_positions giving the csv's own rows of each site (um and mm alike); the other shape's
    site refused without a care area."""

    @classmethod
    def setUpClass(cls):
        cls.data = S.need(DATA, "Workspace", "DataError")
        S.need_call(cls.data.Workspace, "site_positions", "dataset_id", "site", "carearea")
        S.need_call(cls.data.Workspace, "folder_coverage")
        cls.root, cls.p = placed()
        cls.dir = S.tmpdir("semlab-placed-ws-")
        cls.ws = cls.data.Workspace(os.path.join(cls.dir, "ws"))
        cls.ws.scan_source(cls.ws.add_source(os.path.join(cls.root, "placed")))
        ds = cls.ws.sem_datasets()
        cls.ids = dict(zip(ds["name"], ds["id"].astype(int)))
        for did in cls.ids.values():
            cls.ws.summarise_sem(int(did))

    @classmethod
    def tearDownClass(cls):
        cls.ws.close()
        shutil.rmtree(cls.dir, ignore_errors=True)

    def test_folders_proposed_their_csv(self):
        """builder-data (D-50 part A.1): each folder images/<LOT>/<WAFER> is proposed the one csv of that lot and
        wafer, LOT06's folders included although their lot and wafer were first guessed while only LOT05's csv were
        summarised (a wafer-only match). Met since W8-data-placement (`_reguess_folders`)."""
        f = self.ws.image_folders()
        got = {S.rel(a, self.root): (n, s) for a, n, s in zip(f["folder"], f["dataset_name"], f["dataset_source"])}
        want = {e["image_folder"]: (name, "path") for name, e in self.p["csv"].items()}
        self.assertEqual(got, want)

    def test_folders_covered_by_their_csv(self):
        """With the csv named (the link the user sets), every site of the folder is matched, none lacking."""
        for name, e in self.p["csv"].items():
            folder = os.path.join(self.root, *e["image_folder"].split("/"))
            cov = self.ws.folder_coverage(folder, dataset_id=self.ids[name])
            every = cov.loc[(cov["channel"] == "") & (cov["carearea"] == "")].iloc[0]
            n_sites = len(e["sites"])
            self.assertEqual((int(every["n_images"]), int(every["n_matched"]), int(every["n_lacking"]),
                              int(every["n_no_image"])), (5 * n_sites, n_sites, 0, 0), name)
            self.assertEqual(int(cov.attrs["n_shared_sites"]), 0 if e["shape"] == "owner" else n_sites, name)

    def test_site_positions_are_the_csv_rows(self):
        lines = []
        for name, e in self.p["csv"].items():
            did = self.ids[name]
            for ca, ce in e["careareas"].items():
                for site in ce["sites"]:
                    se = e["sites"][str(site)]
                    kw = {"carearea": ca} if e["shape"] == "shared" else {}
                    got = self.ws.site_positions(did, site, **kw)
                    self.assertEqual(got.attrs["carearea"], ca, (name, site))
                    if ca == se["careareas"][0]:
                        self.assertEqual(got["SRCROW"].tolist(), [r[0] for r in se["positions_px"]], (name, site))
                    self.assertEqual(len(got), ce["n_positions_per_site"])
                    cols, rows = ce["grid_cols_rows"]
                    want = np.array([(cols - 1) * ce["pitch_units"][0], (rows - 1) * ce["pitch_units"][1]])
                    np.testing.assert_allclose(np.array(got.attrs["extent"], dtype=float), want,
                                               atol=0.5 / {"um": 1e3, "mm": 1e6}[e["unit"]])
                    self.assertEqual((int(got["ROW"].max()) + 1, int(got["COL"].max()) + 1), (rows, cols),
                                     (name, ca, site))
                sp = list(got.attrs["spacing"].values())[0]
                lines.append("%s %s spacing %s extent %s" % (name, ca, sp, got.attrs["extent"]))
            if e["shape"] == "shared":
                with self.assertRaises(self.data.DataError):
                    self.ws.site_positions(did, ce["sites"][0])
        print("\n  " + "\n  ".join(lines))


if __name__ == "__main__":
    unittest.main()
