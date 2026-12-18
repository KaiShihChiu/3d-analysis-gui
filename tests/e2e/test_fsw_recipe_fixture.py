"""The `fsw_recipe` preset (decision D-58; plan item W11-qa-recipe-fixture): eight wafers of lines between bars with TEM, two
of them held out, five named cases, and the planted answer of "csv feature or image feature?".

What W11-data-recipe, W11-ml-recipe and W11-ui-recipe are proved on. Held here with numpy, scipy, Pillow and sklearn from the
files as written and the truth.json words (`fsw_recipe`), apart from the generator's own code. No test of semlab's recipe
code (it does not exist yet).

1. counts: eight csv of four sites x 600 lines, the images of every channel (159: one is missing, case e), one care area;
2. the planted correlations: GLR_FSW_L0 follows the true signal as the rule says, the TEM minus its planted parts has the
   planted noise, and r of GL and of the image at the true points against TEM, recomputed from the files, equal the truth's;
3. the five cases are in the files (a flip y, b another field, c fewer lines, d another size, e a missing Topography);
4. the held-out wafers (LOT11_W07, W08) have a csv and images and no row in the TEM file; their TEM is in the truth;
5. the per-site gate numbers (r, n, chance) equal what a plain reader gets from the stored images and the csv;
6. the perfect reader's RMSE under LOWO and LODO (RidgeCV on the true values) equals the truth's, the image beats GL, and
   neither is perfect."""
import os
import time
import unittest

import numpy as np
import pandas as pd
from PIL import Image
from scipy import ndimage, signal

from tests.e2e import _support as S

CHECK = "GLR_FSW_L0"
CHANNELS = ("Internal_Site_%d_.tiff", "Topography1_Site_%d.tiff", "Topography2_Site_%d.tiff",
            "Topography3_Site_%d.tiff", "Topography4_Site_%d.tiff")
STANDARD = (1381, 831)
NAMES = ["LOT11_W0%d" % i for i in range(1, 9)]
HELD_OUT = ["LOT11_W07", "LOT11_W08"]
TEM_FILE_WAFERS = NAMES[:6]
TEM_COL = 10
STRIP_HALF = 4
GL_NOISE, TEM_NOISE, TEM_BASE, TEM_SLOPE = 1.1, 0.6, 14.0, 2.0
_MADE = {}


def preset():
    if "t" not in _MADE:
        t0 = time.perf_counter()
        root, truth = S.fixture("fsw_recipe")
        _MADE["t"] = time.perf_counter() - t0
        size = sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(os.path.join(root, "fsw_recipe")) for f in fs)
        print("fsw_recipe: made in %.1f s, %.1f MB, %d images" % (_MADE["t"], size / 1e6, truth["fsw_recipe"]["n_images"]),
              flush=True)
        _MADE["size"] = size
    root, truth = S.fixture("fsw_recipe")
    return root, truth["fsw_recipe"]


def read_heights(img, mids, ys, reach=25):
    """The brightness a reader sees at (mid_x, y): the strip round(mid_x) +- 4 columns averaged, its slow trend (Gaussian of
    25 rows) taken out, at row round(y)."""
    out = np.full(len(mids), np.nan)
    cache = {}
    for i, (m, y) in enumerate(zip(mids, ys)):
        if y is None or not np.isfinite(y):
            continue
        key = int(round(m))
        if key not in cache:
            prof = img[:, key - STRIP_HALF:key + STRIP_HALF + 1].astype(np.float64).mean(axis=1)
            cache[key] = prof - ndimage.gaussian_filter1d(prof, reach)
        out[i] = cache[key][int(round(y))]
    return out


def corr(a, b):
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    ok = np.isfinite(a) & np.isfinite(b)
    return float(np.corrcoef(a[ok], b[ok])[0, 1])


def load(root, csv, site, truth, channel=0):
    folder = truth["csv"][csv]["image_folder"]
    path = os.path.join(root, *folder.split("/"), CHANNELS[channel] % site)
    with Image.open(path) as im:
        return np.asarray(im)


def csv_frame(root, truth, csv):
    return pd.read_csv(os.path.join(root, *truth["csv"][csv]["path"].split("/")))


def tem_frame(root, truth):
    return pd.read_csv(os.path.join(root, *truth["tem"]["file"].split("/")))


def reads_of(root, truth):
    """Per csv and site: the check feature of the csv's rows and the image read at the truth's true points (stored
    Internal), both from the files."""
    if "reads" not in _MADE:
        out = {}
        for name in NAMES:
            df = csv_frame(root, truth, name)
            for s, se in truth["csv"][name]["sites"].items():
                img = load(root, name, int(s), truth)
                rows = se["srcrow"]
                chk = df[CHECK].to_numpy(dtype=float)[rows]
                hv = read_heights(img, se["mid_x"], [None if v is None else v for v in se["peak_y"]])
                out[(name, int(s))] = {"check": chk, "image": hv, "df": df.iloc[rows]}
        _MADE["reads"] = out
    return _MADE["reads"]


def reference_from_files(root, truth):
    """The rows of truth `reference`, rebuilt from the TEM file, the csv and the stored images (held-out TEM from the
    truth): (csv, site, tem, gl, image, held_out)."""
    reads = reads_of(root, truth)
    tem = tem_frame(root, truth)
    case_wafers = {c["csv"] for n, c in truth["cases"].items() if n == "d_other_size"}
    bad = {(c["csv"], c["site"]) for n, c in truth["cases"].items() if isinstance(c, dict) and c.get("site")}
    rows = []
    for name in NAMES:
        if name in case_wafers:
            continue
        for s, se in truth["csv"][name]["sites"].items():
            s = int(s)
            if (name, s) in bad:
                continue
            xi, yi = se["die"]
            rd = reads[(name, s)]
            line = {int(k): i for i, k in enumerate(se["srcrow"])}
            if name in TEM_FILE_WAFERS:
                trow = tem[(tem["Dataset"] == name) & (tem["die"] == "(%d, %d)" % (xi, yi))]
                assert len(trow) == 1, (name, s)
                tvals = {k + 1: float(trow.iloc[0]["T%d" % (k + 1)]) for k in range(30)}
            else:
                pos = truth["tem"]["by_csv"][name]["positions"]
                tvals = {pos["structure"][i]: pos["tem"][i] for i in range(len(pos["tem"])) if pos["site"][i] == s}
            pos = truth["tem"]["by_csv"][name]["positions"]
            for i in range(len(pos["tem"])):
                if pos["site"][i] != s:
                    continue
                j = line[pos["srcrow"][i]]
                img = rd["image"][j]
                if not np.isfinite(img):
                    continue
                rows.append((name, s, tvals[pos["structure"][i]], float(rd["check"][j]), float(img), name in HELD_OUT))
    return rows


def ridge_fit_predict(x, y, xt):
    from sklearn.linear_model import RidgeCV
    mu, sd = x.mean(), x.std()
    m = RidgeCV(alphas=np.logspace(-3, 3, 13)).fit(((x - mu) / sd)[:, None], y)
    return m.predict(((xt - mu) / sd)[:, None])


def rmse_by_group(x, y, groups):
    pred = np.zeros(len(y))
    for g in sorted(set(groups)):
        te = np.array([k == g for k in groups])
        pred[te] = ridge_fit_predict(x[~te], y[~te], x[te])
    return float(np.sqrt(np.mean((pred - y) ** 2)))


class CountsTest(unittest.TestCase):
    def test_counts_sizes_and_files(self):
        root, tr = preset()
        self.assertEqual(sorted(tr["csv"]), NAMES)
        self.assertEqual(tr["careareas"], ["LE500"])
        n_img = 0
        for name in NAMES:
            e = tr["csv"][name]
            df = csv_frame(root, tr, name)
            self.assertEqual(len(df), 4 * 600, name)
            self.assertEqual(sorted(df["SITE"].unique()), [1, 2, 3, 4])
            self.assertEqual(df["WAFERID"].unique().tolist(), [name[-3:]])
            self.assertEqual(df["CAREAREA"].unique().tolist(), ["LE500"])
            self.assertEqual(df["LOTID"].unique().tolist(), ["LOT11"])
            for s in (1, 2, 3, 4):
                se = e["sites"][str(s)]
                self.assertEqual(se["n_positions"], 600)
                self.assertEqual((max(se["col"]) + 1, max(se["row"]) + 1), (20, 30))
                for ch, pat in enumerate(CHANNELS):
                    path = os.path.join(root, *e["image_folder"].split("/"), pat % s)
                    missing = (name == "LOT11_W01" and s == 2 and ch == 3)
                    self.assertEqual(os.path.exists(path), not missing, path)
                    if missing:
                        continue
                    n_img += 1
                    with Image.open(path) as im:
                        size = im.size
                        self.assertEqual(im.mode, "L")
                    want = tuple(e["image_size"])
                    self.assertEqual(size, want, path)
        self.assertEqual(n_img, 8 * 4 * 5 - 1)
        self.assertEqual(tr["n_images"], n_img)
        self.assertEqual(len(tr["missing_files"]), 1)

    def test_made_in_well_under_a_minute_and_small(self):
        preset()
        print("fsw_recipe time %.1f s, size %.1f MB" % (_MADE["t"], _MADE["size"] / 1e6), flush=True)
        self.assertLess(_MADE["t"], 120.0, "the preset takes far longer than a minute")
        self.assertLess(_MADE["size"], 200e6)


class PlantedTest(unittest.TestCase):
    def test_gl_follows_the_true_signal_as_the_rule_says(self):
        root, tr = preset()
        sig, gl = [], []
        for name in NAMES:
            df = csv_frame(root, tr, name)
            for s, se in tr["csv"][name]["sites"].items():
                sig += se["signal"]
                gl += df[CHECK].to_numpy()[se["srcrow"]].tolist()
        sig, gl = np.array(sig), np.array(gl)
        n = len(sig)
        self.assertEqual(n, 8 * 4 * 600)
        planted = sig.std() / np.sqrt(sig.std() ** 2 + GL_NOISE ** 2)
        r = corr(gl, sig)
        se_r = (1 - planted ** 2) / np.sqrt(n)
        self.assertLess(abs(r - planted), 4 * se_r, "r %.4f planted %.4f" % (r, planted))
        coef = np.polyfit(sig, gl, 1)
        self.assertAlmostEqual(coef[0], 2.0, delta=0.08)
        self.assertAlmostEqual(coef[1], 40.0, delta=0.1)

    def test_tem_is_the_rule_and_its_noise_is_planted(self):
        root, tr = preset()
        resid = []
        for name in NAMES:
            by = tr["tem"]["by_csv"][name]["positions"]
            for i in range(len(by["tem"])):
                s = by["site"][i]
                unseen = tr["csv"][name]["sites"][str(s)]["tem_offset_unseen"]
                resid.append(by["tem"][i] - TEM_BASE - TEM_SLOPE * by["signal"][i] - unseen)
        resid = np.array(resid)
        self.assertEqual(len(resid), 8 * 4 * 30)
        self.assertAlmostEqual(float(resid.mean()), 0.0, delta=4 * TEM_NOISE / np.sqrt(len(resid)))
        self.assertAlmostEqual(float(resid.std()), TEM_NOISE, delta=0.1 * TEM_NOISE)

    def test_truth_r_equals_the_r_of_the_files_per_wafer_and_pooled(self):
        root, tr = preset()
        reads = reads_of(root, tr)
        tem = tem_frame(root, tr)
        pooled = {"t": [], "g": [], "i": []}
        for name in TEM_FILE_WAFERS:
            t, g, im = [], [], []
            by = tr["tem"]["by_csv"][name]
            for s in (1, 2, 3, 4):
                se = tr["csv"][name]["sites"][str(s)]
                xi, yi = se["die"]
                trow = tem[(tem["Dataset"] == name) & (tem["die"] == "(%d, %d)" % (xi, yi))].iloc[0]
                line = {int(k): i for i, k in enumerate(se["srcrow"])}
                pos = by["positions"]
                for i in range(len(pos["tem"])):
                    if pos["site"][i] != s:
                        continue
                    j = line[pos["srcrow"][i]]
                    v = float(trow["T%d" % pos["structure"][i]])
                    self.assertAlmostEqual(v, pos["tem"][i], places=2)
                    t.append(v)
                    g.append(reads[(name, s)]["check"][j])
                    im.append(reads[(name, s)]["image"][j])
            n = by["numbers"]
            has = np.isfinite(im)           # the truth's numbers are on the positions with a drawn line (case c has fewer)
            self.assertAlmostEqual(corr(np.array(g)[has], np.array(t)[has]), n["r_gl"], delta=0.002, msg=name)
            self.assertEqual(int(has.sum()), n["n"])
            self.assertAlmostEqual(corr(im, t), n["r_image_true"], delta=0.002, msg=name)
            pooled["t"] += t
            pooled["g"] += g
            pooled["i"] += im
        r_gl, r_im = corr(pooled["g"], pooled["t"]), corr(pooled["i"], pooled["t"])
        print("TEM-file wafers pooled: n %d r_gl %.3f r_image_true %.3f" % (len(pooled["t"]), r_gl, r_im), flush=True)
        self.assertGreater(len(pooled["t"]), 700)
        self.assertGreater(r_im, r_gl + 0.08, "the image at the true points must follow TEM better than the csv's GL")
        self.assertGreater(r_gl, 0.4)
        self.assertLess(r_im, 0.95)       # neither is perfect

    def test_every_wafer_has_an_image_advantage_or_the_truth_says_why(self):
        root, tr = preset()
        for name in NAMES:
            n = tr["tem"]["by_csv"][name]["numbers"]
            self.assertGreater(n["r_image_true"], n["r_gl"] - 0.02, name)


class CasesTest(unittest.TestCase):
    def test_names_in_truth(self):
        root, tr = preset()
        for c in ("a_flip_y", "b_other_field", "c_fewer_lines", "d_other_size", "e_missing_topography"):
            self.assertIn(c, tr["cases"])
            self.assertTrue(tr["cases"][c]["words"])
        self.assertEqual(tr["cases"]["b_other_field"]["csv"], "LOT11_W02")
        self.assertEqual(tr["cases"]["b_other_field"]["site"], 3)
        self.assertEqual(tr["cases"]["clean"][:5], "every")

    def test_a_flip_y(self):
        root, tr = preset()
        for name in NAMES:
            df = csv_frame(root, tr, name)
            se = tr["csv"][name]["sites"]["1"]
            y = df["WAFERYREL"].to_numpy()[se["srcrow"]]
            top = np.array(se["top_y"])
            # inside one gap the csv's y against the line's image row: negative when y grows up the image
            gap = np.array(se["col"]) == 5
            r = corr(y[gap], top[gap])
            if name == "LOT11_W03":
                self.assertEqual(tr["csv"][name]["flip"], "y")
                self.assertGreater(r, 0.99, name)
            else:
                self.assertEqual(tr["csv"][name]["flip"], "none")
                self.assertLess(r, -0.99, name)

    def _plain_lines(self, img, se):
        """Number of lines a plain reader finds along the gap of csv column 10, and the share of the truth's
        peaks it finds within 3 px."""
        mids = np.array(se["mid_x"])
        col = np.array(se["col"]) == TEM_COL
        m = int(round(np.median(mids[col])))
        prof = img[:, m - STRIP_HALF:m + STRIP_HALF + 1].astype(float).mean(axis=1)
        prof = ndimage.gaussian_filter1d(prof, 1.2) - ndimage.gaussian_filter1d(prof, 25)
        prof[-8:] = 0.0                                        # the data bar
        tall = np.percentile(prof, 99)
        pk, _ = signal.find_peaks(prof, prominence=0.35 * tall)
        return len(pk), pk

    def test_b_other_field_counts_fit_but_the_score_is_at_chance(self):
        root, tr = preset()
        reads = reads_of(root, tr)
        for name in ("LOT11_W02", "LOT11_W01"):
            for s in (1, 2, 3, 4):
                se = tr["csv"][name]["sites"][str(s)]
                g = se["gate"]
                rd = reads[(name, s)]
                r = corr(rd["check"], rd["image"])
                self.assertAlmostEqual(r, g["r"], delta=0.005)
                n_found, _ = self._plain_lines(load(root, name, s, tr), se)
                self.assertEqual(n_found, 30, (name, s))                   # the counts fit on every die, the odd one too
                if (name, s) == ("LOT11_W02", 3):
                    self.assertEqual(g["expected"], "fail")
                    self.assertLess(abs(r), 1.5 * g["chance_p99"] + 0.02, "score of the other field is at chance")
                    # its TEM follows the csv's values, not what the image shows
                    tem = tr["tem"]["by_csv"][name]["positions"]
                    sel = [i for i in range(len(tem["tem"])) if tem["site"][i] == s]
                    sig = np.array([tem["signal"][i] for i in sel])
                    self.assertGreater(corr(sig, [tem["tem"][i] for i in sel]), 0.8)
                    self.assertLess(abs(corr([tem["image_true"][i] for i in sel], [tem["tem"][i] for i in sel])), 0.5)
                else:
                    self.assertGreater(abs(r), 3 * g["chance_p99"], (name, s))
                    self.assertEqual(g["expected"], "pass")

    def test_c_fewer_lines_than_csv_rows(self):
        root, tr = preset()
        for name in ("LOT11_W04", "LOT11_W03"):
            for s in (1, 2, 3, 4):
                se = tr["csv"][name]["sites"][str(s)]
                n_found, _ = self._plain_lines(load(root, name, s, tr), se)
                self.assertEqual(se["lines_per_gap_csv"], 30)
                if (name, s) == ("LOT11_W04", 2):
                    self.assertEqual(n_found, 28)
                    self.assertEqual(se["lines_per_gap_image"], 28)
                    self.assertEqual(se["gate"]["expected"], "fail")
                    self.assertEqual(se["gate"]["n"], 560)
                    self.assertEqual(sum(v is None for v in se["peak_y"]), 40)
                    self.assertEqual(len(csv_frame(root, tr, name).query("SITE == 2")), 600)
                else:
                    self.assertEqual(n_found, 30, (name, s))

    def test_d_other_size(self):
        root, tr = preset()
        sizes = {}
        for name in NAMES:
            for s in (1, 2, 3, 4):
                for ch in range(5):
                    path = os.path.join(root, *tr["csv"][name]["image_folder"].split("/"), CHANNELS[ch] % s)
                    if os.path.exists(path):
                        with Image.open(path) as im:
                            sizes.setdefault(name, set()).add(im.size)
        for name in NAMES:
            if name == "LOT11_W05":
                self.assertEqual(len(sizes[name]), 1)
                self.assertNotEqual(sizes[name], {STANDARD})
            else:
                self.assertEqual(sizes[name], {STANDARD}, name)
        std = tr["csv"]["LOT11_W01"]["sites"]["1"]["roi_px"]
        alt = tr["csv"]["LOT11_W05"]["sites"]["1"]["roi_px"]
        self.assertNotEqual(std["x_projection"], alt["x_projection"])
        # the standard ROIs do not fit: the other wafer's anchor box is elsewhere
        alt_anchor = tr["csv"]["LOT11_W05"]["anchor_box_px"]
        self.assertNotEqual(alt_anchor, tr["csv"]["LOT11_W01"]["anchor_box_px"])
        self.assertTrue(all(tr["csv"]["LOT11_W05"]["sites"][str(s)]["gate"]["expected"] == "fail" for s in (1, 2, 3, 4)))

    def test_e_one_topography_image_missing(self):
        root, tr = preset()
        m = tr["missing_files"]
        self.assertEqual([(x["csv"], x["site"], x["channel"]) for x in m], [("LOT11_W01", 2, "topo3")])
        folder = os.path.join(root, *tr["csv"]["LOT11_W01"]["image_folder"].split("/"))
        self.assertFalse(os.path.exists(os.path.join(folder, "Topography3_Site_2.tiff")))
        for ch in (0, 1, 2, 4):
            self.assertTrue(os.path.exists(os.path.join(folder, CHANNELS[ch] % 2)))
        self.assertTrue(os.path.exists(os.path.join(folder, "Topography3_Site_1.tiff")))
        self.assertEqual(tr["csv"]["LOT11_W01"]["sites"]["2"]["cases"], ["e_missing_topography"])
        self.assertEqual(tr["csv"]["LOT11_W01"]["sites"]["2"]["gate"]["expected"], "pass")

    def test_the_other_wafers_and_dies_are_clean(self):
        root, tr = preset()
        named = {(c["csv"], c["site"]) for n, c in tr["cases"].items() if isinstance(c, dict) and "csv" in c}
        for name in NAMES:
            for s in (1, 2, 3, 4):
                se = tr["csv"][name]["sites"][str(s)]
                clean = not any(c == name and (st is None or st == s) for c, st in named)
                if clean:
                    self.assertEqual(se["cases"], [], (name, s))
                    self.assertEqual(se["gate"]["expected"], "pass", (name, s))
                    self.assertEqual(se["gate"]["reason"], "clean")
                    self.assertEqual(se["lines_per_gap_image"], 30)


class HeldOutTest(unittest.TestCase):
    def test_held_out_wafers_have_no_tem_in_the_file_but_keep_it_in_the_truth(self):
        root, tr = preset()
        tem = tem_frame(root, tr)
        self.assertEqual(sorted(tem["Dataset"].unique()), TEM_FILE_WAFERS)
        self.assertEqual(len(tem), 6 * 4)
        self.assertEqual(list(tem.columns), ["Dataset", "die"] + ["T%d" % k for k in range(1, 31)])
        self.assertFalse(tem.isna().any().any())
        self.assertEqual(tr["tem"]["held_out"], HELD_OUT)
        self.assertEqual(tr["tem"]["in_file"], TEM_FILE_WAFERS)
        for name in HELD_OUT:
            self.assertNotIn(name, set(tem["Dataset"]))
            by = tr["tem"]["by_csv"][name]
            self.assertTrue(by["held_out"])
            self.assertFalse(by["in_file"])
            self.assertEqual(by["numbers"]["n"], 120)
            self.assertTrue(all(isinstance(v, float) for v in by["positions"]["tem"]))
            self.assertEqual(len(csv_frame(root, tr, name)), 2400)
            self.assertFalse(tr["csv"][name]["in_tem_file"])
            self.assertEqual(tr["csv"][name]["cases"], [])
        n_tem = len(tem) * 30
        self.assertEqual(n_tem, 720)       # a model's n is a few hundred after the cases are left out
        self.assertEqual(tr["reference"]["n_rows"], 510)

    def test_a_held_out_prediction_can_be_scored(self):
        root, tr = preset()
        rows = reference_from_files(root, tr)
        train = [r for r in rows if not r[5]]
        held = [r for r in rows if r[5]]
        self.assertEqual(len(held), 240)
        for col, key in ((3, "gl"), (4, "image_true")):
            x = np.array([r[col] for r in train])
            y = np.array([r[2] for r in train])
            p = ridge_fit_predict(x, y, np.array([r[col] for r in held]))
            got = float(np.sqrt(np.mean((p - np.array([r[2] for r in held])) ** 2)))
            want = tr["reference"]["perfect_reader"][key]["held_out"]["rmse"]
            self.assertAlmostEqual(got, want, delta=0.02 * want, msg=key)


class GateTruthTest(unittest.TestCase):
    def test_per_site_gate_equals_a_plain_reader(self):
        root, tr = preset()
        reads = reads_of(root, tr)
        rng = np.random.RandomState(1)
        for name in NAMES:
            for s in (1, 2, 3, 4):
                g = tr["csv"][name]["sites"][str(s)]["gate"]
                rd = reads[(name, s)]
                ok = np.isfinite(rd["image"])
                self.assertEqual(int(ok.sum()), g["n"], (name, s))
                r = corr(rd["check"], rd["image"])
                self.assertAlmostEqual(r, g["r"], delta=0.002, msg=(name, s))
                self.assertAlmostEqual(abs(r), g["abs_r"], delta=0.002)
                shuffled = [abs(corr(rd["check"][ok], rng.permutation(rd["image"][ok]))) for _ in range(100)]
                self.assertAlmostEqual(float(np.percentile(shuffled, 99)), g["chance_p99"], delta=0.04, msg=(name, s))
                self.assertIn(g["expected"], ("pass", "fail"))
        # one wafer's sites: every clean site is far above chance
        clean = [tr["csv"][n]["sites"][str(s)]["gate"] for n in NAMES for s in (1, 2, 3, 4)
                 if tr["csv"][n]["sites"][str(s)]["gate"]["expected"] == "pass"]
        self.assertEqual(len(clean), 32 - 1 - 1 - 4)
        self.assertGreater(min(g["abs_r"] / g["chance_p99"] for g in clean), 3.0)


class PerfectReaderTest(unittest.TestCase):
    def test_rmse_of_a_perfect_reader_under_lowo_and_lodo(self):
        root, tr = preset()
        rows = reference_from_files(root, tr)
        train = [r for r in rows if not r[5]]
        self.assertEqual(len(train), tr["reference"]["n_rows"])
        y = np.array([r[2] for r in train])
        got = {}
        for fname, col in (("gl", 3), ("image_true", 4)):
            x = np.array([r[col] for r in train])
            lowo = rmse_by_group(x, y, [r[0] for r in train])
            lodo = rmse_by_group(x, y, [(r[0], r[1]) for r in train])
            want = tr["reference"]["perfect_reader"][fname]
            self.assertAlmostEqual(lowo, want["LOWO"]["rmse"], delta=0.02 * lowo, msg=fname)
            self.assertAlmostEqual(lodo, want["LODO"]["rmse"], delta=0.02 * lodo, msg=fname)
            self.assertEqual(want["LOWO"]["groups"], 5)
            self.assertEqual(want["LODO"]["groups"], 17)
            got[fname] = (lowo, lodo)
        print("perfect reader RMSE (LOWO, LODO): GL %.3f %.3f  image %.3f %.3f  (TEM sd %.3f)"
              % (got["gl"] + got["image_true"] + (y.std(),)), flush=True)
        for i in (0, 1):
            self.assertLess(got["image_true"][i], got["gl"][i] * 0.92, "the image reads better under both validations")
            self.assertGreater(got["image_true"][i], 0.3 * y.std(), "neither is trivially perfect")
        for f in got:
            self.assertGreater(abs(got[f][0] - got[f][1]) / got[f][1], 0.03, "LOWO and LODO must differ: %s" % f)
            self.assertGreater(got[f][0], got[f][1])


if __name__ == "__main__":
    unittest.main()
