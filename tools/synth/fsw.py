"""Lines between bars, the owner's "FSW" structure (decision D-57; plan item W10-qa-fsw-fixture).

The structure (owner, 2026-12-17, case 20261217-104735): long bright bars along y; in every gap between two bars thin
lines cross from bar to bar, two per pitch at unequal spacing, much darker than the bars (about 1 : 5). One csv row
is one line. 1 nm/px, pitch 49 nm. The image is the one the owner called similar (`sketchpad/fsw.py`, `generate`),
ported here with its numbers (DEFAULTS); `sketchpad` is not imported (it is not the product).

The preset `fsw`: one csv per wafer (D-45), one care area (LE500), two sites per wafer (dies (-1, 0) and (0, 0)),
per site 20 gaps (csv columns) x 30 lines (csv rows, 15 pairs) = 600 positions; five images per site (Internal and
Topography1..4, aligned, differently shaded as in `placed`), each site its own seed, gain and offset.
- LOT10_W01 (csv in um): the generator as it is: both lines of a pair have the gentle side above (toward row 0).
- LOT10_W02 (csv in mm): the skew mirrored inside a pair: the first line of a pair gentle above, the second gentle
  below (the owner's YZ drawing). Peak top and geometric centre then differ in opposite directions by kind.

The csv is off from the image as a real csv is: its positions are the nominal grid (the midline of the gap, the
line's nominal y) plus a seeded error per line (sd CSV_ERR_SD px, clipped to CSV_ERR_MAX), and the whole site is
shifted against the image (SITES: the csv under the default placement minus the lines' nominal places, under half
a pitch; (+7, -13) px on LOT10_W01 site 1, the generator's own, where 13 px is more than half the 20.6 px inside a
pair, so the nearest peak to the csv row of a pair's second line is the pair's first line). The line's own jitter
(the generator's, sd 1 px along y) is in the image, not in the csv.

The truth (key `fsw` of truth.json) per site and position: `mid_x` (the midline between the two bars' edges, rows
+- 4, as the generator measures it), `top_y` (the generator's parameter), and what an exact reader sees on the image
before noise (after the beam blur, the ground the generator added taken out), on the strip round(mid_x) +- 4 px
averaged along x: `peak_y` the maximum of that profile (a cubic spline through the samples), `centre_y` the middle
of the two places where it crosses EDGE_LEVEL (= semlab.ml.profiles.EDGE_LEVEL, 0.15) of the line's height. One line
per wafer is wiped (not drawn in any channel; its csv row kept). Imports nothing of semlab.

Part A2 (W10-qa-fsw-anchor): the image has an ANCHOR at its right side, the same box on every site (truth `anchor`,
`csv[].anchor_box_px`, `sites[].anchor`); a third wafer LOT10_W03 whose csv's y runs with the image's rows (placement
flip "y"; the images are the same way up); per site `roi_px`: a ROI for each projection that leaves the anchor out.
The pattern itself is unchanged (the anchor is a strip of ANCHOR_PAD columns added on the right), so the truth's
mid_x, top_y, peak_y and centre_y of the first two wafers are what they were.

Pixel coordinates: (col, row) of pixel centres, (0, 0) the centre of the top-left pixel, row growing down.
"""
import json
import math
import os

import numpy as np
import pandas as pd
from scipy import interpolate, ndimage, special

from tools.synth import images
from tools.synth import placed as P

FOLDER = "fsw"
FEATURES = P.FEATURES
CHECK, PARTNER, SMOOTH, NULL = P.CHECK, P.PARTNER, P.SMOOTH, P.NULL
CAREAREA = "LE500"
DIES = [(-1, 0), (0, 0)]                 # site 1, site 2
FIRST_NM = (3.1e6, 4.2e6)                # die-local place of the middle of a site's nominal grid

# sketchpad/fsw.py DEFAULTS, the owner's "similar" image (csv_dx, csv_dy are per site here: SITES)
DEFAULTS = dict(
    cols=20, pairs=15,              # gaps across x; pairs along y (two lines each: 30 rows)
    pitch=49.0, inside=20.6,        # one pair per pitch; the two lines of a pair this far apart
    bar=25.0, gap=34.0,             # a bar's width, and the gap the lines cross
    margin_x=38.0, margin_y=48.0,   # these set the image size; a site's own margins move the pattern in it
    ground=0.17, bar_level=0.50, line_ratio=0.2,    # gray above the ground: bar, and line / bar
    rim=0.38, rim_decay=1.8,        # the bright edge of a bar
    ler=0.9, ler_length=14.0,       # edge roughness of a bar: sd and correlation length
    sigma_gentle=2.9, sigma_steep=1.5,      # a line's skewed cross-section
    bow=1.8, bow_sd=0.8,            # how far a line's ends sit from its top on the midline
    jitter=1.0,                     # a line's own place against the csv's grid, sd
    amp_sd=0.15,                    # line to line brightness
    trend=0.035, wave=0.012,        # the ground along y: a slope and a slow wave
    blur=1.1,                       # the beam
    shot=0.075, streak=0.006, grain=0.012)          # noise: per pixel, per scan line, correlated
BAR_REACH = 30                      # columns beyond a bar's edges it is drawn on (its rim is 1e-7 there)

EDGE_LEVEL = 0.15                   # semlab.ml.profiles.EDGE_LEVEL (not imported: the generator imports no semlab)
STRIP_HALF = 4                      # the strip: round(mid_x) +- 4 columns
MID_ROWS = 4                        # mid_x: the bars' edges over rows round(top) +- 4
PROFILE_REACH = 12                  # the truth's profile: rows round(top) +- 12
CSV_ERR_SD, CSV_ERR_MAX = 2.0, 4.5  # the csv's error per line, px, per axis
GAIN, OFFSET = (0.85, 1.0), (0.0, 0.06)
DARK16, SPAN16, READ16 = (1200.0, 3000.0), 42000.0, 9.0   # 16-bit write (quantise): dark level counts, span, read noise sd
FEATURE_NOISE = 0.6                 # GLR_FSW_L0 = 40 + 2 z + 0.6 e, z = (amp factor - 1) / amp_sd

# the anchor (W10-qa-fsw-anchor, brief W10 second round point 4): a structure that has nothing to do with FSW, at the
# right side of every image, the same place on every site and wafer. The pattern's pixels are as they were; the image
# grew by ANCHOR_PAD columns on the right (the pattern's x and y are unchanged, the image centre moved by PAD / 2).
ANCHOR_PAD = 100                    # columns added right of the pattern
ANCHOR_X = 18                       # the anchor's box starts this far right of the old image edge
ANCHOR_SIZE = 64                    # its box: 64 x 64 pixels, half-open [x0, y0, x1, y1)
ANCHOR_CY = 415                     # the box's first row is ANCHOR_CY - 32 (the old image's middle row)
ANCHOR_LEVEL = 0.9                  # gray above the ground (the bars' plateau is 0.5, a line 0.1)
ANCHOR_RING = (14.0, 24.0)          # inner and outer radius of the ring; the dot's radius is 5; two arms (right, up)
ANCHOR_CLEAR = 6                    # the x projection's ROI ends this far before the anchor's box
# the TEM (W9-qa-tem-image-fixture, E-536): one file `fsw/tem/with_dataset.csv`, the product's wide layout with a
# Dataset column naming the csv (D-42), one row per die (6), T1..T30 = the 30 lines of one gap (csv column TEM_COL)
TEM_FILE = "fsw/tem/with_dataset.csv"
TEM_COL = 10                        # the csv column (gap) the TEM cuts along: 0-based, no wiped line in it
TEM_BASE, TEM_SLOPE, TEM_NOISE = 14.0, 2.0, 0.3      # TEM = 14 + 2 (A z + B zr) + 0.3 e
TEM_A, TEM_B = 0.45, 0.70           # z: the line's true brightness (what GLR_FSW_L0 follows), zr: the image's read of it
TEM_BLANK = {"LOT10_W03": (2, 4)}   # csv: (site, the first n structures of its die left empty)
GAP_HALF_ROI = 12                  # the y projection's gap columns: the gap's midline +- 12 px (the gap is 34 px)

# per wafer: the unit, whether the skew is mirrored inside a pair, per site the csv's shift (px, the csv under the
# default placement minus the lines' nominal places), and the wiped line (site, row, col)
WAFERS = [
    {"csv": "LOT10_W01", "lot": "LOT10", "wafer": "W01", "unit": "um", "mirror": False, "tags": "fei",
     "sites": {1: (7.0, -13.0), 2: (-10.4, 5.7)}, "wiped": (1, 17, 8)},
    {"csv": "LOT10_W02", "lot": "LOT10", "wafer": "W02", "unit": "mm", "mirror": True, "tags": "fei",
     "sites": {1: (-5.8, 8.4), 2: (11.3, -3.6)}, "wiped": (2, 6, 13)},
    # the csv's y runs the other way against the image's rows than on the first two: the placement's flip is "y"
    {"csv": "LOT10_W03", "lot": "LOT10", "wafer": "W03", "unit": "um", "mirror": False, "flip": "y", "tags": "fei",
     "sites": {1: (4.9, -8.8), 2: (-7.6, 9.9)}, "wiped": (2, 22, 3)},
]


def image_size(p=DEFAULTS):
    period = p["bar"] + p["gap"]
    w = int(round(2 * p["margin_x"] + (p["cols"] + 1) * p["bar"] + p["cols"] * p["gap"]))
    h = int(round(2 * p["margin_y"] + p["pairs"] * p["pitch"]))
    return w, h, period


def nominal_grid(p, margin_x, margin_y):
    """(x of each gap's midline, y of each line's nominal place) in pixels, for the given margins."""
    period = p["bar"] + p["gap"]
    gx = np.array([margin_x + g * period + p["bar"] + p["gap"] / 2.0 for g in range(p["cols"])])
    gy = np.array([margin_y + pair * p["pitch"] + (p["pitch"] - p["inside"]) / 2.0 + k * p["inside"]
                   for pair in range(p["pairs"]) for k in (0, 1)])
    return gx, gy


def margins_for(p, shift):
    """The site's margins that put the middle of its nominal grid at the image centre minus the csv's shift."""
    w, h, _ = image_size(p)
    gx, gy = nominal_grid(p, 0.0, 0.0)
    cx, cy = (w - 1) / 2.0, (h - 1) / 2.0
    return cx - shift[0] - (gx[0] + gx[-1]) / 2.0, cy - shift[1] - (gy[0] + gy[-1]) / 2.0


def anchor_box(p=DEFAULTS):
    """The anchor's box in the grown image, half-open pixels [x0, y0, x1, y1): columns x0 <= c < x1."""
    w0, _, _ = image_size(p)
    x0, y0 = w0 + ANCHOR_X, ANCHOR_CY - ANCHOR_SIZE // 2
    return [x0, y0, x0 + ANCHOR_SIZE, y0 + ANCHOR_SIZE]


def draw_anchor(h, p=DEFAULTS):
    """The anchor strip (h x ANCHOR_PAD, columns right of the pattern) before noise: (with the ground, without). A ring
    with a dot in it and two arms, one to the right and one up (so a turn or a flip shows on it); not a bar, not a
    line; ANCHOR_LEVEL bright. Its own blur, its own pixels: the pattern's are not touched."""
    x0, y0, x1, y1 = anchor_box(p)
    w0 = x0 - ANCHOR_X
    xx = np.arange(ANCHOR_PAD, dtype=np.float64)[None, :] + w0 - 0.5 * (x0 + x1 - 1)      # from the box's middle
    yy = np.arange(h, dtype=np.float64)[:, None] - 0.5 * (y0 + y1 - 1)
    r = np.hypot(xx, yy)
    inner, outer = ANCHOR_RING
    ring = 0.5 * (special.erf((r - inner) / 0.9) - special.erf((r - outer) / 0.9))
    dot = 0.5 * (1.0 - special.erf((r - 5.0) / 0.9))
    half = ANCHOR_SIZE / 2.0
    across = 0.5 * (special.erf((xx + 3.0) / 0.9) - special.erf((xx - 3.0) / 0.9))        # an arm 6 px wide
    along = 0.5 * (special.erf((yy + 3.0) / 0.9) - special.erf((yy - 3.0) / 0.9))
    right = along * 0.5 * (special.erf((xx - outer + 1.0) / 0.9) - special.erf((xx - half + 2.0) / 0.9))
    up = across * 0.5 * (special.erf((-yy - outer + 1.0) / 0.9) - special.erf((-yy - half + 2.0) / 0.9))
    sig = ANCHOR_LEVEL * np.clip(ring + dot + right + up, 0.0, 1.0)
    rows = np.arange(h, dtype=np.float64)[:, None]
    ground = _ground(rows, h, p)
    return ndimage.gaussian_filter(sig + ground, p["blur"]), ndimage.gaussian_filter(sig, p["blur"])


def _ground(yy, h, p=DEFAULTS):
    return p["ground"] + p["trend"] * (yy / h - 0.5) * 2 + p["wave"] * np.sin(2 * np.pi * yy / 610.0 + 1.0)


def _edge(n, sd, length, rng):
    """A rough edge: n offsets with the asked spread, alike over the asked length (the generator's)."""
    v = ndimage.gaussian_filter1d(rng.standard_normal(n + 8 * int(length)), length)[4 * int(length):][:n]
    return v * (sd / (v.std() + 1e-12))


def draw_site(rng, shift, mirror, wiped, p=DEFAULTS, level=0.0, wipe_rows=()):
    """The generator's image of one site, its pattern moved so the csv is off by `shift`. Returns the signal before
    noise (blurred, ground added), the same without the ground, the noisy Internal image (0..1, before gain), and per
    line (col, row) its truth: top, mid_x, amp factor, kind, sigmas, bow. `mirror`: the second line of a pair has
    its gentle side below. `wiped`: (row, col) of a line not drawn."""
    w, h, period = image_size(p)
    mx, my = margins_for(p, shift)
    yy = np.arange(h, dtype=np.float64)[:, None]
    sig = np.zeros((h, w))
    lefts, rights = [], []
    for b in range(p["cols"] + 1):                              # the bars, each with two rough edges
        el = _edge(h, p["ler"], p["ler_length"], rng)
        er = _edge(h, p["ler"], p["ler_length"], rng)
        xl = mx + b * period + el[:, None]
        xr = mx + b * period + p["bar"] + er[:, None]
        c0 = max(0, int(math.floor(mx + b * period)) - BAR_REACH)
        c1 = min(w, int(math.ceil(mx + b * period + p["bar"])) + BAR_REACH + 1)
        xx = np.arange(c0, c1, dtype=np.float64)[None, :]
        plateau = 0.5 * (special.erf((xx - xl) / 0.9) - special.erf((xx - xr) / 0.9))
        rim = np.exp(-np.abs(xx - xl) / p["rim_decay"]) + np.exp(-np.abs(xx - xr) / p["rim_decay"])
        sig[:, c0:c1] += p["bar_level"] * (plateau * (1.0 + 0.06 * rng.standard_normal()) + p["rim"] * rim)
        lefts.append(xl[:, 0])
        rights.append(xr[:, 0])
    lines = {}
    fade = 1.0 - 0.2 * (yy[:, 0] / h)                           # the lines get weaker down the image
    for g in range(p["cols"]):
        mid_nominal = mx + g * period + p["bar"] + p["gap"] / 2.0
        x0 = int(np.floor(mx + g * period + p["bar"] - 3))
        x1 = int(np.ceil(x0 + p["gap"] + 6))
        u = (np.arange(x0, x1) - mid_nominal) / p["gap"]        # -0.5 .. 0.5 across the gap
        for pair in range(p["pairs"]):
            for k in (0, 1):
                grid_y = my + pair * p["pitch"] + (p["pitch"] - p["inside"]) / 2.0 + k * p["inside"]
                top = grid_y + p["jitter"] * rng.standard_normal()
                bow = max(0.0, p["bow"] + p["bow_sd"] * rng.standard_normal()) * (1 if k == 0 else -1)
                factor = max(0.3, 1.0 + p["amp_sd"] * rng.standard_normal() + level)   # level: fsw_recipe's wafer/die shift
                amp = p["bar_level"] * p["line_ratio"] * factor
                s_a = p["sigma_gentle"] * (1.0 + 0.15 * rng.standard_normal())
                s_b = p["sigma_steep"] * (1.0 + 0.15 * rng.standard_normal())
                above, below = (s_b, s_a) if (mirror and k == 1) else (s_a, s_b)
                row = 2 * pair + k
                r0 = int(top) - 16
                rows = np.arange(max(r0, 0), min(r0 + 33, h))
                centre = top + bow * (2.0 * u) ** 2             # the line's place at each column
                d = rows[:, None] - centre[None, :]
                shape = np.where(d < 0, np.exp(-0.5 * (d / above) ** 2), np.exp(-0.5 * (d / below) ** 2))
                if (row, g) != tuple(wiped or (-1, -1)) and row not in wipe_rows:     # wipe_rows: fsw_recipe's case c
                    sig[rows[0]:rows[-1] + 1, x0:x1] += amp * fade[rows][:, None] * shape
                r = int(round(top))
                mid = 0.5 * (rights[g][max(r - MID_ROWS, 0):r + MID_ROWS + 1].mean()
                             + lefts[g + 1][max(r - MID_ROWS, 0):r + MID_ROWS + 1].mean())
                lines[(row, g)] = {"top": float(top), "mid_x": float(mid), "factor": float(factor),
                                   "amp": float(amp), "kind": k, "pair": pair, "sigma_above": float(above),
                                   "sigma_below": float(below), "bow": float(bow), "nominal": (mid_nominal, grid_y)}
    ground = _ground(yy, h, p)
    bare = ndimage.gaussian_filter(sig, p["blur"])
    clean = ndimage.gaussian_filter(sig + ground, p["blur"])
    return clean, bare, lines


def noise(rng, sig, p=DEFAULTS):
    """The generator's noise on a signal: shot per pixel, a streak per scan line, correlated grain."""
    noisy = sig + np.sqrt(np.clip(sig, 0.02, None)) * p["shot"] * rng.standard_normal(sig.shape)
    noisy += p["streak"] * rng.standard_normal((sig.shape[0], 1))
    noisy += p["grain"] * ndimage.gaussian_filter(rng.standard_normal(sig.shape), (0.5, 1.6)) * 3.0
    return noisy


def quantise(raw, bits, key):
    """The stored image from the float image `raw` (0 dark .. 1 the Internal bar's white, before clipping).
    8 bit: `placed`'s rule, nothing else drawn (the stream of the preset is untouched). 16 bit (W12-qa-16bit, D-60): the
    SAME float image `raw` (same seed, same truth), then a realistic 16-bit acquisition: a dark level DARK16 counts (drawn
    per image from the stream `key`, not 0), signal span SPAN16 counts (raw 1.0 lands at about two thirds of the range, the
    anchor's 1.07 does not clip), and a white read noise of READ16 counts sd on top of the shot, streak and grain noise
    that `raw` already holds. The result is NOT 257 x the 8-bit image: the 8-bit one has a zero dark level, a 1/255
    step, clips at 1.0 and has lost all noise below its step; here a step is 1 count of 65535 (1/256 of an 8-bit step).
    Returns (array, dark counts or None)."""
    if bits == 8:
        return P._quantise(raw, 8), None
    rng = np.random.RandomState(key)
    dark = float(rng.uniform(*DARK16))
    arr = np.rint(np.clip(dark + SPAN16 * raw + READ16 * rng.standard_normal(raw.shape), 0.0, 65535.0))
    return arr.astype(np.uint16), dark


def strip(img, mid_x, r0, r1, half=STRIP_HALF):
    m = int(round(mid_x))
    return img[r0:r1, m - half:m + half + 1].astype(np.float64).mean(axis=1)


def exact_points(bare, mid_x, top, level=EDGE_LEVEL):
    """(peak_y, centre_y, height) on the image before noise with the ground taken out: the strip's profile, a cubic
    spline through it, its maximum next to the line's top, and the middle of the two crossings of `level` x the
    height."""
    r0 = int(round(top)) - PROFILE_REACH
    prof = strip(bare, mid_x, r0, r0 + 2 * PROFILE_REACH + 1)
    ys = np.arange(r0, r0 + len(prof), dtype=np.float64)
    cs = interpolate.CubicSpline(ys, prof)
    c = PROFILE_REACH
    k = c - 6 + int(np.argmax(prof[c - 6:c + 7]))
    fine = np.linspace(ys[k] - 1.0, ys[k] + 1.0, 4001)
    v = cs(fine)
    peak = float(fine[int(np.argmax(v))])
    height = float(v.max())
    roots = np.asarray(cs.solve(level * height, extrapolate=False), dtype=float)
    left, right = roots[roots < peak], roots[roots > peak]
    centre = 0.5 * (float(left.max()) + float(right.min()))
    return peak, centre, height


def _site_rows(rng, wafer, site, lines, shift, k, centre_units, ysign=-1.0):
    """The csv rows of one site (row-major: line rows top to bottom, gaps left to right) and their pixel truth.
    `ysign` -1: the csv's y grows up the image (flip none); +1: with the image's rows (flip y)."""
    p = DEFAULTS
    w, h, _ = image_size(p)
    image_centre = np.array([(w - 1) / 2.0, (h - 1) / 2.0])
    keys = sorted(lines)                                         # (row, col)
    nom = np.array([lines[key]["nominal"] for key in keys])
    mid_px = image_centre - np.array(shift)                     # the middle of the lines' nominal grid
    err = np.clip(rng.normal(0.0, CSV_ERR_SD, (len(keys), 2)), -CSV_ERR_MAX, CSV_ERR_MAX)
    # csv units: p = c + A^-1 (pixel - middle), A = [[k, 0], [0, ysign k]]
    rel = nom + err - mid_px
    xy = np.column_stack([centre_units[0] + rel[:, 0] / k, centre_units[1] + ysign * rel[:, 1] / k])
    xy = np.array([[P._written(a), P._written(b)] for a, b in xy])
    z = np.array([(lines[key]["factor"] - 1.0) / p["amp_sd"] for key in keys])
    col = np.array([key[1] for key in keys])
    row = np.array([key[0] for key in keys])
    lay = {"cols": p["cols"], "rows": 2 * p["pairs"]}
    t, _ = P._trend(rng.uniform(0.0, 2.0 * math.pi), col, row, lay)
    n = len(keys)
    vals = {CHECK: 40.0 + 2.0 * z + FEATURE_NOISE * rng.normal(0.0, 1.0, n),
            PARTNER: 38.0 + 1.2 * z + 1.2 * rng.normal(0.0, 1.0, n),
            SMOOTH: 30.0 + 3.0 * t + rng.normal(0.0, 0.05, n), NULL: 60.0 + rng.normal(0.0, 1.0, n)}
    xi, yi = DIES[site - 1]
    df = pd.DataFrame({
        "LOTID": wafer["lot"], "WAFERID": wafer["wafer"], "SITE": site, "XINDEX": xi, "YINDEX": yi,
        "RELATIVEID": np.arange(n) + 1, "CAREAREA": CAREAREA, "WAFERXREL": xy[:, 0], "WAFERYREL": xy[:, 1],
        "WAFERRADIUS": np.hypot(xy[:, 0], xy[:, 1])})
    for f in FEATURES:
        df[f] = vals[f]
    return df, keys, nom, err, xy


def _measured_heights(img, mids, ys, reach=25):
    """Per line the strip's value at its row on an image, the strip's slow trend (a Gaussian of 25 rows) taken out:
    the brightness a reader sees there."""
    out = np.zeros(len(mids))
    cache = {}
    for i, (m, y) in enumerate(zip(mids, ys)):
        key = int(round(m))
        if key not in cache:
            prof = img[:, key - STRIP_HALF:key + STRIP_HALF + 1].astype(np.float64).mean(axis=1)
            cache[key] = prof - ndimage.gaussian_filter1d(prof, reach)
        out[i] = cache[key][int(round(y))]
    return out


def write(out, seed, record, bits=8):
    """Write `fsw/` under `out` (csv, images) and return its truth (the `fsw` key of truth.json). `bits` 16: the same
    images as 16-bit tiff (see `quantise`), the same csv and truth points; `bits` 8 (default) changes nothing."""
    p = DEFAULTS
    w0, h, period = image_size(p)
    w = w0 + ANCHOR_PAD                                          # the image: the pattern, then the anchor's strip
    size = (w, h)
    abox = anchor_box(p)
    a_clean, a_bare = draw_anchor(h, p)
    rows_ok = h - images.DATA_BAR_ROWS                           # the ROIs stop above the data bar
    truth = {
        "folder": FOLDER, "features": FEATURES, "careareas": [CAREAREA], "check_feature": CHECK,
        "partner_feature": PARTNER, "smooth_feature": SMOOTH, "null_feature": NULL, "params": dict(p),
        "nm_per_px": 1.0, "image_size": [w, h], "pattern_size": [w0, h],
        "pixels": "(col, row) of pixel centres, (0, 0) the centre of the top-left pixel, row growing down",
        "anchor": {
            "side": "right", "box_px": abox, "box_words": "[x0, y0, x1, y1), half-open: columns x0 <= c < x1, rows "
            "y0 <= r < y1; the same on every site of every wafer",
            "what": "a ring (radius %g to %g px) with a dot (radius 5) and two arms, one to the right and one up, "
                    "%g gray above the ground (the bars' plateau is %g, a line %g): nothing to do with FSW, brighter "
                    "than the bars, round, not periodic; the strip right of the pattern holds it and the ground"
                    % (ANCHOR_RING[0], ANCHOR_RING[1], ANCHOR_LEVEL, p["bar_level"], p["bar_level"] * p["line_ratio"]),
            "pad_px": ANCHOR_PAD, "pattern_columns": [0, w0],
            "image": "the pattern is as it was (its pixels, mid_x, top_y, peak_y, centre_y unchanged); the image "
                     "grew by %d columns on the right; the care area's offset_px (%g, 0) puts the image centre "
                     "back on the pattern's" % (ANCHOR_PAD, -ANCHOR_PAD / 2.0),
            "roi_rule": "per site `roi_px`: x_projection = the whole image without the data bar and without the "
                        "anchor (x1 = the anchor's x0 - %d); y_projection = the gap columns only (first gap's "
                        "left to the last gap's right, gap midline +- %d px; `y_gap_columns_px` one [a, b) per gap), "
                        "rows without the data bar; neither touches the anchor's box. Without a ROI the whole image "
                        "holds the anchor: the brightest structure of the image (the bars are 0.5 gray, the ring "
                        "0.9), not periodic with the bars, not a line."
                        % (ANCHOR_CLEAR, GAP_HALF_ROI)},
        "structure": (
            "bars along y (width %g px, period %g px: %d bars), %d gaps (csv columns) between them; in each gap %d "
            "lines cross from bar to bar, two per pitch (%g px), %g px apart inside a pair (the next pair %g px on): "
            "%d csv rows. A line's cross-section along y is skewed: sigma %g px on its gentle side, %g on its steep "
            "side (each +-15 %% per line); a line is %g of a bar's gray (amp factor 1 + %g N, at least 0.3), %d %% "
            "weaker at the bottom of the image than at the top; its ends bow %g px from its top on the midline."
            % (p["bar"], period, p["cols"] + 1, p["cols"], 2 * p["pairs"], p["pitch"], p["inside"],
               p["pitch"] - p["inside"], 2 * p["pairs"], p["sigma_gentle"], p["sigma_steep"], p["line_ratio"],
               p["amp_sd"], 20, p["bow"])),
        "kinds": {"0": "the first line of a pair (the upper one; its previous neighbour %g px above, the other line "
                       "of its pair %g px below)" % (p["pitch"] - p["inside"], p["inside"]),
                  "1": "the second line of a pair (the lower one; the other line of its pair %g px above)"
                       % p["inside"]},
        "skew": {"LOT10_W01": "both kinds gentle above (toward row 0): centre_y < peak_y on every line",
                 "LOT10_W02": "mirrored inside a pair: kind 0 gentle above (centre_y < peak_y), kind 1 gentle "
                              "below (centre_y > peak_y)",
                 "LOT10_W03": "both kinds gentle above, as LOT10_W01; its csv's y runs with the image's rows (flip y)"},
        "flip": {"LOT10_W01": "none", "LOT10_W02": "none", "LOT10_W03": "y",
                 "words": "placement matrix = flip @ [[k, 0], [0, -k]]: with flip none the csv's y grows up the "
                          "image (pixel row = -k y); with flip y it grows down the image, with the rows (pixel row = "
                          "+k y). The images are the same way up on all three wafers (the anchor's arm points up on "
                          "every one); only the csv's y direction differs."},
        "placement": (
            "pixel = A @ (p - c) + o + s, as in `placed`: p the line's NOMINAL csv position (the csv's without its "
            "error), c the site's centre (the middle of the extent of the nominal positions, `sites[].centre`), "
            "A = flip @ [[k, 0], [0, -k]] (k pixels per csv unit; x to the columns, y up the image, then the "
            "flip: none or y, truth `flip`), o the image centre plus the care area's offset_px (%g, 0: the "
            "image is the pattern and the anchor's strip), s the site's own shift (shift_px = -csv_shift_px). Under "
            "it the csv's row lands at `csv_px` (the nominal place plus the csv's error) and the nominal place is "
            "`nominal_px`; the line itself is at (mid_x, top_y). The contract's reference (contracts.md 1.7, "
            "E-488) is the middle of the csv's OWN positions (`csv_centre`): there the whole offset is "
            "`sites[].offset_px_contract` = offset_px + shift_px + csv_centre_delta_px." % (-ANCHOR_PAD / 2.0)),
        "csv_shift": (
            "csv_shift_px: where the csv's positions fall under the DEFAULT placement (the site's nominal centre "
            "at the pattern's centre, the image centre with offset_px) minus the lines' nominal places; under half a pitch on each axis. "
            "Per line the csv also has its own error csv_err_px (normal, sd %g px, clipped to %g, each axis). "
            "On a site shifted by more than half the %g px inside a pair (LOT10_W01 site 1: -13 px), the csv row of "
            "a pair's second line is nearer the pair's first line." % (CSV_ERR_SD, CSV_ERR_MAX, p["inside"])),
        "truth_points": {
            "mid_x": "the midline: half-way between the left bar's right edge and the right bar's left edge (the "
                     "edges as drawn, before blur), each averaged over rows round(top_y) +- %d" % MID_ROWS,
            "top_y": "the generator's own parameter: the nominal y plus the line's jitter (sd %g px)" % p["jitter"],
            "peak_y": "the maximum of the strip's profile on the image before noise (after the beam blur), the "
                      "ground taken out: columns round(mid_x) +- %d averaged, rows round(top_y) +- %d, a cubic "
                      "spline through the samples, its maximum within 1 px of the highest sample"
                      % (STRIP_HALF, PROFILE_REACH),
            "centre_y": "on the same spline, the middle of the two places nearest peak_y where it crosses "
                        "edge_level x height (height = the spline's maximum above the ground)",
            "strip_half_width_px": STRIP_HALF, "edge_level": EDGE_LEVEL,
            "default_best_point": "peak (D-57 proposes peak top for this kind; positions_px holds (mid_x, peak_y))"},
        "check_rule": (
            "%s = 40 + 2 z + %g e, z = (amp factor - 1) / %g (the line's own brightness before the fade down the "
            "image), e independent N(0, 1); %s = 38 + 1.2 z + 1.2 e'; %s = 30 + 3 t + N(0, 0.05), t a plane over "
            "the site's (col, row) in a random direction, sd 1; %s = 60 + N(0, 1). A wiped line keeps its row and "
            "its values." % (CHECK, FEATURE_NOISE, p["amp_sd"], PARTNER, SMOOTH, NULL)),
        "drawing": {
            "image": "Internal = clip(gain x (signal + noise) + offset), the %d-row data bar at its bottom; "
                     "Topography1..4 = placed's shading of the signal (truth placed.drawing.topography) plus its "
                     "own noise of the same kind, its own gain and offset; 8-bit; noise: shot %g x sqrt(signal) per "
                     "pixel, %g per scan line, grain %g (correlated)"
                     % (images.DATA_BAR_ROWS, p["shot"], p["streak"], p["grain"]),
            "ground": "%g + %g (2 y / H - 1) + %g sin(2 pi y / 610 + 1), added before the blur"
                      % (p["ground"], p["trend"], p["wave"]),
            "wiped": "a wiped line is not drawn in any channel; its csv row is kept (truth wiped[])"},
        "csv": {}, "files": [], "n_images": 0, "wiped": [],
    }
    tem_parts = {}
    for wi, wafer in enumerate(WAFERS):
        units = P.NM_PER_UNIT[wafer["unit"]]
        k = units / 1.0
        flip = wafer.get("flip", "none")
        matrix = P.placement_matrix(k, 0, flip)
        ysign = float(np.sign(matrix[1][1]))
        rel ="%s/csv/%s.csv" % (FOLDER, wafer["csv"])
        folder_rel = "%s/images/%s/%s" % (FOLDER, wafer["lot"], wafer["wafer"])
        folder = os.path.join(out, *folder_rel.split("/"))
        if not os.path.isdir(folder):
            os.makedirs(folder)
        entry = {"path": rel, "lot": wafer["lot"], "wafer": wafer["wafer"], "unit": wafer["unit"],
                 "mirror": wafer["mirror"], "flip": flip, "image_folder": folder_rel, "nm_per_px": 1.0,
                 "image_size": [w, h], "anchor_box_px": abox, "bits": bits, "tags": wafer["tags"], "careareas": {}, "sites": {},
                 "site_shift_px": {str(s): [-v[0], -v[1]] for s, v in sorted(wafer["sites"].items())}}
        entry["careareas"][CAREAREA] = {
            "sites": sorted(wafer["sites"]), "grid_cols_rows": [p["cols"], 2 * p["pairs"]],
            "n_positions_per_site": p["cols"] * 2 * p["pairs"],
            "pitch_px": {"x": period, "y": p["pitch"], "inside_pair": p["inside"],
                         "between_pairs": p["pitch"] - p["inside"]},
            "placement": {"px_per_unit": k, "turn_deg": 0, "flip": flip, "matrix": matrix.tolist(),
                          "offset_px": [-ANCHOR_PAD / 2.0, 0.0],
                          "site_centre_px_unshifted": [(w - 1) / 2.0, (h - 1) / 2.0]}}
        frames, n0 = [], 0
        for site in sorted(wafer["sites"]):
            shift = wafer["sites"][site]
            rng = np.random.RandomState([seed, 909, wi, site])
            crng = np.random.RandomState([seed, 910, wi, site])
            wiped = wafer["wiped"][1:] if wafer["wiped"][0] == site else None
            clean, bare, lines = draw_site(rng, shift, wafer["mirror"], wiped)
            xi, yi = DIES[site - 1]
            centre = np.array([(P.DIE_PITCH_NM[0] * xi + FIRST_NM[0]) / units,
                               (P.DIE_PITCH_NM[1] * yi + FIRST_NM[1]) / units])
            df, keys, nom, err, xy = _site_rows(crng, wafer, site, lines, shift, k, centre, ysign)
            frames.append(df)
            srcrows = list(range(n0, n0 + len(df)))
            n0 += len(df)
            shift_px = -np.array(shift, dtype=float)
            origin = np.array([(w0 - 1) / 2.0, (h - 1) / 2.0]) + shift_px      # the pattern's middle, as it was
            csv_centre = P.site_centre(xy)
            delta = matrix @ (csv_centre - centre)
            csv_px = P.to_pixels(xy, centre, matrix, origin)
            pts = {"mid_x": [], "top_y": [], "peak_y": [], "centre_y": [], "height": []}
            wiped_rows = []
            for i, key in enumerate(keys):
                ln = lines[key]
                pts["mid_x"].append(round(ln["mid_x"], 4))
                pts["top_y"].append(round(ln["top"], 4))
                if wiped is not None and key == tuple(wiped):
                    wiped_rows.append(srcrows[i])
                    for f in ("peak_y", "centre_y", "height"):
                        pts[f].append(None)
                    truth["wiped"].append({"csv": wafer["csv"], "carearea": CAREAREA, "site": site,
                                           "srcrow": srcrows[i], "row": key[0], "col": key[1],
                                           "kind": ln["kind"], "mid_x": round(ln["mid_x"], 4),
                                           "top_y": round(ln["top"], 4)})
                    continue
                pk, ce, hg = exact_points(bare, ln["mid_x"], ln["top"])
                pts["peak_y"].append(round(pk, 4))
                pts["centre_y"].append(round(ce, 4))
                pts["height"].append(round(hg, 5))
            se = {
                "careareas": [CAREAREA], "die": [xi, yi], "centre": centre.tolist(),
                "csv_centre": csv_centre.tolist(), "shift_px": shift_px.tolist(), "csv_shift_px": list(shift),
                "centre_px": origin.tolist(), "n_positions": len(keys),
                "csv_centre_delta_px": [round(float(v), 4) for v in delta],
                "offset_px_contract": [round(float(v), 4) for v in shift_px + delta
                                       + np.array([-ANCHOR_PAD / 2.0, 0.0])],
                "srcrow": srcrows, "row": [key[0] for key in keys], "col": [key[1] for key in keys],
                "kind": [lines[key]["kind"] for key in keys], "pair": [lines[key]["pair"] for key in keys],
                "amp": [round(lines[key]["amp"], 5) for key in keys],
                "amp_factor": [round(lines[key]["factor"], 5) for key in keys],
                "sigma_above": [round(lines[key]["sigma_above"], 4) for key in keys],
                "sigma_below": [round(lines[key]["sigma_below"], 4) for key in keys],
                "nominal_px": [[round(float(a), 4), round(float(b), 4)] for a, b in nom],
                "csv_err_px": [[round(float(a), 4), round(float(b), 4)] for a, b in err],
                "csv_px": [[round(float(a), 4), round(float(b), 4)] for a, b in csv_px],
                "wiped_srcrows": wiped_rows}
            se.update(pts)
            mids = np.array(pts["mid_x"])
            colmid = [float(np.median(mids[np.array(se["col"]) == g])) for g in range(p["cols"])]
            gaps = [[int(math.floor(m - GAP_HALF_ROI)), int(math.ceil(m + GAP_HALF_ROI)) + 1] for m in colmid]
            mx_site = margins_for(p, shift)[0]
            field_right = mx_site + p["cols"] * period + p["bar"]            # the last bar's right edge, nominal
            se["anchor"] = {"box_px": abox, "side": "right", "field_right_px": round(float(field_right), 3),
                            "margin_px": round(float(abox[0] - field_right), 3)}
            se["roi_px"] = {
                "x_projection": [0, 0, abox[0] - ANCHOR_CLEAR, rows_ok],
                "y_projection": [gaps[0][0], 0, gaps[-1][1], rows_ok],
                "y_gap_columns_px": gaps,
                "words": "[x0, y0, x1, y1) half-open pixels; each leaves the anchor's box out and the data bar "
                         "(the bottom %d rows); y_gap_columns_px: the gaps' columns the y projection reads"
                         % images.DATA_BAR_ROWS}
            se["positions_px"] = [[sr, mx, py] for sr, mx, py in zip(srcrows, pts["mid_x"], pts["peak_y"])]
            entry["sites"][str(site)] = se
            # the five images
            arrays = {}
            ch_signal = P._channels(np.hstack([clean, a_clean]))
            for chi, ch in enumerate(images.CHANNELS):
                noisy = noise(rng, ch_signal[ch])
                gain = float(rng.uniform(*GAIN))
                off = float(rng.uniform(*OFFSET))
                raw = gain * noisy + off
                if ch == "internal":
                    bar = np.ones((images.DATA_BAR_ROWS, w))
                    bar[1:-1, 2:w // 3] = 0.0
                    bar[1:-1, w // 2:w // 2 + 4] = 0.0
                    raw[-images.DATA_BAR_ROWS:, :] = bar
                arr, dark = quantise(raw, bits, [seed, 1601, wi, site, chi])
                arrays[ch] = arr
                name = images.image_name(ch, site)
                frel = folder_rel + "/" + name
                P._save(os.path.join(folder, name), arr, wafer["tags"], 1.0)
                record(frel, "image")
                rec = {
                    "path": frel, "csv": wafer["csv"], "LOTID": wafer["lot"], "WAFERID": wafer["wafer"],
                    "SITE": int(site), "careareas": [CAREAREA], "channel": ch, "gain": round(gain, 6),
                    "offset": round(off, 6), "ground_level": round(gain * p["ground"] + off, 6),
                    "tag": wafer["tags"], "tag_nm_per_px": 1.0, "bits": bits, "size": [w, h],
                    "saturated_share": round(float((arr == (255 if bits == 8 else 65535)).mean()), 6)}
                if bits != 8:
                    rec.update(dark_counts=round(dark, 3), span_counts=SPAN16, read_noise_counts=READ16)
                truth["files"].append(rec)
            se["_internal"] = arrays["internal"]
            se["_bare"] = bare
        df = pd.concat(frames, ignore_index=True)
        path = os.path.join(out, *rel.split("/"))
        if not os.path.isdir(os.path.dirname(path)):
            os.makedirs(os.path.dirname(path))
        df.to_csv(path, index=False, float_format=P.FLOAT_FORMAT)
        record(rel, "sem_csv")
        entry["n_rows"] = int(len(df))
        entry["scores"] = scores(df, entry)
        tem_parts[wafer["csv"]] = tem_wafer(entry, df, wi, seed, ysign)
        for se in entry["sites"].values():
            del se["_internal"], se["_bare"]
        entry["point_gap"] = point_gap(entry)
        truth["csv"][wafer["csv"]] = entry
    truth["n_images"] = len(truth["files"])
    truth["tem"] = write_tem(out, tem_parts, truth, record)
    return truth


def write_tem(out, tem_parts, truth, record):
    """`fsw/tem/with_dataset.csv` and the truth's `tem` key. Written after the images, from their stored pixels, on
    streams of its own: no byte of the csv or the images depends on it."""
    nrow = 2 * DEFAULTS["pairs"]
    rows = []
    for name in NAMES_OF:
        q = tem_parts[name]
        for site in (1, 2):
            at = [i for i, s in enumerate(q["site"]) if s == site]
            vals = [None] * nrow
            for i in at:
                vals[q["structure"][i] - 1] = q["tem"][i]
            xi, yi = DIES[site - 1]
            rows.append([name, "(%d, %d)" % (xi, yi)] + vals)
    df = pd.DataFrame(rows, columns=["Dataset", "die"] + ["T%d" % (k + 1) for k in range(nrow)])
    path = os.path.join(out, *TEM_FILE.split("/"))
    if not os.path.isdir(os.path.dirname(path)):
        os.makedirs(os.path.dirname(path))
    df.to_csv(path, index=False, float_format="%.10g", na_rep="")
    record(TEM_FILE, "tem_csv")
    by_csv, pooled = {}, {k: [] for k in ("srcrow", "tem", "image_true", "image_csv", "gl")}
    for name in NAMES_OF:
        q = tem_parts[name]
        num = tem_numbers(q)
        by_csv[name] = {"positions": q, "numbers": num, "dies": [list(DIES[0]), list(DIES[1])],
                        "blank": ({"site": TEM_BLANK[name][0], "first_structures": TEM_BLANK[name][1]}
                                  if name in TEM_BLANK else None)}
        for k in pooled:
            pooled[k] += q[k]
    return {
        "file": TEM_FILE, "layout": "wide, one row per die: Dataset (the csv's name, D-42), die ('(x, y)'), T1..T%d; "
        "no lot or wafer column; the empty cell is a structure the die has no value for" % nrow,
        "tem_mapping": {"layout": "wide", "dataset": "Dataset", "die": "die", "structures": ["T%d" % (k + 1) for k in range(nrow)]},
        "dataset_of": {n: n for n in NAMES_OF},
        "series": {"axis": "col", "index": TEM_COL, "words": "TEM cuts one gap: csv column %d (0-based, product COL %d, "
                   "the same on every csv): the %d lines of it, structure T(k+1) = the product's grid row k (rows grow "
                   "with the csv's y, as Workspace.site_positions reads them): image row %d - k on the csv whose y "
                   "grows up the image (LOT10_W01, W02), row k on LOT10_W03 (flip y)" % (TEM_COL, TEM_COL, nrow, nrow - 1)},
        "expected": {"kind": "series", "axis": "col", "index": TEM_COL, "reverse": False, "offset": 0},
        "rule": "TEM = %g + %g (%g z + %g zr) + %g e per position: z = (amp factor - 1) / %g, the line's true "
                "brightness, which GLR_FSW_L0 (unchanged, 40 + 2 z + noise) follows; zr the standardised brightness of "
                "the stored Internal image (9-column strip, slow trend taken out, as truth `scores`) read at the "
                "line's TRUE point (mid_x, peak_y), standardised over the csv's two sites (it holds z and the "
                "image's own noise); e N(0, 1) of its own stream; written to 3 decimals. So the image feature at "
                "the true points follows TEM better than the csv's GL column does, and the GL still follows TEM "
                "enough for the alignment search." % (TEM_BASE, TEM_SLOPE, TEM_A, TEM_B, TEM_NOISE, DEFAULTS["amp_sd"]),
        "positions_words": "per csv, parallel lists in the order of the file (site 1 then 2, structure 1..%d): `srcrow` "
                           "= the csv's row (0-based, in file order), `structure` 1..%d, `row`/`col` the truth's "
                           "(image) line row and column, `tem` (None where the cell is empty), `image_true` the "
                           "image read at the true point, `image_csv` the same read at the csv's own point, `gl` the "
                           "csv's GLR_FSW_L0. `numbers`: n and `srcrow` = the rows the correlations are on (those "
                           "with TEM), r_image_true, r_gl, r_image_at_csv_point, chance_p99 (99th percentile of |r| "
                           "of GL against shuffled TEM, 200 shuffles)." % (nrow, nrow),
        "by_csv": by_csv, "pooled": _pooled(pooled)}


NAMES_OF = [w["csv"] for w in WAFERS]


def _pooled(p):
    ok = np.array([v is not None for v in p["tem"]])
    t = np.array([np.nan if v is None else v for v in p["tem"]])[ok]
    return {"n": int(ok.sum()), "r_image_true": round(P.corr(np.array(p["image_true"])[ok], t), 4),
            "r_gl": round(P.corr(np.array(p["gl"])[ok], t), 4),
            "r_image_at_csv_point": round(P.corr(np.array(p["image_csv"])[ok], t), 4)}


def tem_wafer(entry, df, wi, seed, ysign):
    """TEM of one csv (W9-qa-tem-image-fixture): one value per line of the csv's TEM column (TEM_COL), both sites.
    Returns (rows, truth): rows = [(site, die, structure ordinal, value or None)], truth = per position lists in
    the order of the TEM file (site 1 then 2, structure 1..30) with the planted numbers.
    Structure k (0-based) is the line of the product's grid row k (the grid's rows grow with the csv's y, as
    `Workspace.site_positions` reads it): image row 29 - k when the csv's y grows up the image, k when it runs
    with the rows. The value is TEM_BASE + TEM_SLOPE (A z + B zr) + TEM_NOISE e: z the line's true brightness (what
    GLR_FSW_L0 follows), zr the standardised brightness of the stored Internal image read at the line's TRUE point
    (mid_x, peak_y) (z plus the image's own realisation), e independent: the image feature at the true points follows
    TEM better than the csv's GL column does, and the GL column still follows it enough for the alignment search."""
    p = DEFAULTS
    nrow = 2 * p["pairs"]
    rng = np.random.RandomState([seed, 911, wi])
    gl_all = df[CHECK].to_numpy(dtype=float)
    parts = []
    for site, se in sorted(entry["sites"].items(), key=lambda kv: int(kv[0])):
        img = se["_internal"]
        idx = [i for i in range(len(se["col"])) if se["col"][i] == TEM_COL]
        prow = {i: (nrow - 1 - se["row"][i]) if ysign < 0 else se["row"][i] for i in idx}
        idx.sort(key=lambda i: prow[i])
        mids = np.array([se["mid_x"][i] for i in idx])
        ys = np.array([se["top_y"][i] if se["peak_y"][i] is None else se["peak_y"][i] for i in idx])
        csv_px = np.array([se["csv_px"][i] for i in idx])
        parts.append({"site": int(site), "idx": idx, "prow": [prow[i] for i in idx],
                      "read_true": _measured_heights(img, mids, ys),
                      "z": np.array([(se["amp_factor"][i] - 1.0) / p["amp_sd"] for i in idx]),
                      "read_csv": _measured_heights(img, csv_px[:, 0], csv_px[:, 1]),
                      "srcrow": [se["srcrow"][i] for i in idx],
                      "row": [se["row"][i] for i in idx], "col": [se["col"][i] for i in idx]})
    rt = np.concatenate([q["read_true"] for q in parts])
    zr = (rt - rt.mean()) / rt.std()
    zt = np.concatenate([q["z"] for q in parts])
    tem = np.round(TEM_BASE + TEM_SLOPE * (TEM_A * zt + TEM_B * zr) + TEM_NOISE * rng.normal(0.0, 1.0, len(zr)), 3)
    out = {"site": [], "srcrow": [], "structure": [], "row": [], "col": [], "tem": [], "image_true": [],
           "image_csv": [], "gl": []}
    blank = TEM_BLANK.get(entry["path"].split("/")[-1][:-len(".csv")])
    at = 0
    for q in parts:
        for j, i in enumerate(q["idx"]):
            v = float(tem[at])
            if blank and blank[0] == q["site"] and j < blank[1]:
                v = None
            out["site"].append(q["site"])
            out["srcrow"].append(q["srcrow"][j])
            out["structure"].append(q["prow"][j] + 1)
            out["row"].append(q["row"][j])
            out["col"].append(q["col"][j])
            out["tem"].append(v)
            out["image_true"].append(round(float(q["read_true"][j]), 6))
            out["image_csv"].append(round(float(q["read_csv"][j]), 6))
            out["gl"].append(round(float(gl_all[q["srcrow"][j]]), 6))
            at += 1
    return out


def tem_numbers(parts, seed=7):
    """r, n and the rows of the two planted correlations over the positions that have TEM: the image feature at the
    true points and the csv's GLR_FSW_L0 (and, for the record, the image read at the csv's own points)."""
    ok = np.array([v is not None for v in parts["tem"]])
    t = np.array([np.nan if v is None else v for v in parts["tem"]])[ok]
    res = {"n": int(ok.sum()), "srcrow": [r for r, k in zip(parts["srcrow"], ok) if k],
           "r_image_true": round(P.corr(np.array(parts["image_true"])[ok], t), 4),
           "r_gl": round(P.corr(np.array(parts["gl"])[ok], t), 4),
           "r_image_at_csv_point": round(P.corr(np.array(parts["image_csv"])[ok], t), 4)}
    sh = np.random.RandomState(seed)
    res["chance_p99"] = round(float(np.percentile(
        [abs(P.corr(np.array(parts["gl"])[ok], sh.permutation(t))) for _ in range(200)], 99)), 4)
    return res


def scores(df, entry):
    """The planted correlation (D-51's score): r between the check feature and the line's brightness read at the
    strip's row (the strip's slow trend taken out), pooled over the csv's sites with the wiped lines left out: at
    the line's own row ('right'), at the next line's along y in the same gap ('line_down') and the previous one's
    ('line_up'): one line off. 'stored' on the Internal file as written, 'noiseless' on the image before noise; the
    chance level is the 99th percentile of |r| over 200 shuffles of the check feature."""
    out = {}
    for kind in ("stored", "noiseless"):
        got = {"right": [], "line_down": [], "line_up": []}
        vals = []
        for site, se in sorted(entry["sites"].items()):
            img = se["_internal"] if kind == "stored" else se["_bare"]
            rows = np.array(se["row"])
            cols = np.array(se["col"])
            ok = np.array([pk is not None for pk in se["peak_y"]])
            at = {(r, c): i for i, (r, c) in enumerate(zip(rows, cols))}
            mids = np.array(se["mid_x"])
            peak = np.array([np.nan if pk is None else pk for pk in se["peak_y"]])
            top = np.array(se["top_y"])
            ys = np.where(ok, peak, top)
            for name, step in (("right", 0), ("line_down", 1), ("line_up", -1)):
                idx = np.array([at.get((r + step, c), -1) for r, c in zip(rows, cols)])
                keep = ok & (idx >= 0)
                if step:
                    keep &= ok[np.clip(idx, 0, None)]
                y = np.where(idx >= 0, ys[np.clip(idx, 0, None)], np.nan)
                hv = np.full(len(rows), np.nan)
                hv[keep] = _measured_heights(img, mids[keep], y[keep])
                got[name].append(hv)
            vals.append(df[CHECK].to_numpy(dtype=float)[se["srcrow"]])
        v = np.concatenate(vals)
        res = {name: round(P.corr(np.concatenate(a), v), 4) for name, a in got.items()}
        right = np.concatenate(got["right"])
        sh = np.random.RandomState(7)
        ok = np.isfinite(right)
        res["chance_p99"] = round(float(np.percentile(
            [abs(P.corr(right[ok], sh.permutation(v[ok]))) for _ in range(200)], 99)), 4)
        res["worst_wrong"] = max(abs(res["line_down"]), abs(res["line_up"]))
        res["n"] = int(ok.sum())
        out[kind] = res
    return out


def point_gap(entry):
    """centre_y - peak_y and peak_y - top_y per line kind over the csv's lines that are drawn: mean, sd, min, max."""
    out = {}
    for kind in (0, 1):
        cp, pt = [], []
        for se in entry["sites"].values():
            for kd, pk, ce, tp in zip(se["kind"], se["peak_y"], se["centre_y"], se["top_y"]):
                if kd == kind and pk is not None:
                    cp.append(ce - pk)
                    pt.append(pk - tp)
        cp, pt = np.array(cp), np.array(pt)
        out[str(kind)] = {
            "n": int(len(cp)),
            "centre_minus_peak": {"mean": round(float(cp.mean()), 4), "sd": round(float(cp.std(ddof=1)), 4),
                                  "min": round(float(cp.min()), 4), "max": round(float(cp.max()), 4)},
            "peak_minus_top": {"mean": round(float(pt.mean()), 4), "sd": round(float(pt.std(ddof=1)), 4),
                               "min": round(float(pt.min()), 4), "max": round(float(pt.max()), 4)}}
    return out


def make(out, seed=7, bits=8):
    """The `fsw` preset alone: `fsw/` and a truth.json whose `fsw` key is `write`'s truth (`bits` 16: preset `fsw_16bit`)."""
    out = os.path.abspath(out)
    if not os.path.isdir(out):
        os.makedirs(out)
    files = {}

    def record(rel, kind):
        files[rel] = kind

    fsw = write(out, seed, record, bits=bits)
    truth = {"preset": "fsw" if bits == 8 else "fsw_16bit", "seed": seed, "fsw": fsw, "files": dict(sorted(files.items()))}
    with open(os.path.join(out, "truth.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(truth, fh, indent=1, sort_keys=True)
    with open(os.path.join(out, "truth.json"), encoding="utf-8") as fh:
        return json.load(fh)
