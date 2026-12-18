"""Images whose csv is only approximate (decision D-53; plan item W8-qa-fixture-approx; inbox E-467).

The owner (2026-12-17): the csv gives only an approximate position, its error under half a pitch as a rule and under
one pitch at most; the structures are periodic grids along the image's axes (no tilt); the best point is a geometric
point of the structure and is found on the image. `placed` (tools/synth/placed.py) draws every pad on its csv
position exactly; this sibling draws the structures on a true lattice and writes csv positions that are off it by a
seeded error, and states both in its truth (key `placed_approx`).

The cases, each named in truth `cases`:
1. csv error: per care area one x error per csv column and one y error per csv row (the same in every die, as a
   recipe's coordinates are), plus a small jitter per position; most under a third of a pitch, some up to half; on
   LOT07_W01 LE500 one whole row is off by more than half a pitch and under one (only matching by order places it).
2. One structure per wafer wiped from the image (every channel); its csv row is kept.
3. LOT08_W01 LE500: a missing row (design row 1 of 6) and a missing column (design column 6 of 9) in the csv AND in
   the image, flipped x: of every turn and flip one matrix only puts the csv's rows and columns, in order, on the
   image's peaks. The column gap tells flip x from no flip; the row gap tells it from a turn of 180.
4. LOT07_W01 site 103: images with no structure (background and noise only).
5. Rows and columns of one pitch that differ in number: LOT07_W02 LE1000, 30 rows x 20 columns, turned 90, the image
   holding exactly those structures (the counts decide); LOT07_W02 LE500 the same csv grid with two more lines of
   structures on every side (32 x 22 lines: the counts do not decide, the extents do); LOT08_W01 LE1000 a lattice
   that fills the image (about as many lines both ways: neither decides, the other care area does).
6. The structure (placed's pad: ring, core, two dark dots toward the csv's +x and +y) carries a bright spot on its
   ring toward the csv's -x -y diagonal: the brightest pixel is off the best point, which is the disc's centre.

Pixel coordinates and the placement are those of placed.py (pixel = A @ (p - c) + o + s), with p the TRUE position
(the lattice) and c the middle of the extent of the site's true positions. Imports nothing of semlab.
"""
import json
import math
import os

import numpy as np
import pandas as pd

from tools.synth import images
from tools.synth import placed as P

FOLDER = "placed_approx"
FEATURES = P.FEATURES
CHECK, PARTNER, SMOOTH, NULL = P.CHECK, P.PARTNER, P.SMOOTH, P.NULL
CAREAREAS = P.CAREAREAS
SITE_BASE = P.SITE_BASE
DIES = [(-1, 0), (0, 0), (0, -1)]       # three sites per care area (LE500 1..3, LE1000 101..103)

# the csv's error, in pitches of its own axis
ERR_SD = 0.17               # per csv column (x) and per csv row (y), drawn, then centred to mean 0
ERR_MAX = 0.43              # |error| of a regular row or column after centring
JITTER_SD, JITTER_MAX = 0.02, 0.04     # per position, per die
FAR_ERR = (0.62, 0.75)      # the far row (case 1): drawn here before centring, 0.55..0.85 after
FAR_BOUNDS = (0.55, 0.85)
MIN_SPACING = 0.5           # neighbouring csv rows (columns) at least this many pitches apart: the csv's grid reads
UNDER_THIRD_MIN = 0.7       # share of regular rows (columns) under a third of a pitch
ERR_DRAWS = 400

# the bright spot (case 6), on the ring: offset SPOT_AT x R toward SPOT_DEG (counterclockwise from the csv's +x
# toward its +y), radius SPOT_R x R, level SPOT_LEVEL
SPOT_AT, SPOT_R, SPOT_LEVEL, SPOT_DEG = 0.75, 0.15, 0.97, 225.0
EXTRA_CORE_SD = 0.09
EXTENT_MIN_LINES = 2        # the extents tell the turn only when one axis shows this many lines more

# per csv and care area: the true lattice (cols, rows, pitch, where column 0 row 0 lies in the die), the design
# indices missing from csv and image, the structures drawn beyond the csv's ("margin", k lines on every side;
# "fill", the lattice over the whole image; None), the far row (design index, sign of its y error)
WAFERS = [
    {"csv": "LOT07_W01", "lot": "LOT07", "wafer": "W01", "unit": "um", "nm_px": 1.0, "turn": 0, "flip": "none",
     "size": 448, "bits": 8, "tags": "fei", "shape": "owner",
     "offset": {"LE500": (8.3, -5.6), "LE1000": (-39.7, 12.4)}, "site_shift": {2: (4, -3), 102: (-3, 4)},
     "layouts": {
         "LE500": {"cols": 12, "rows": 8, "pitch_nm": (24.0, 32.0), "first_nm": (3.1e6, 4.2e6),
                   "missing_cols": [], "missing_rows": [], "extra": ("margin", 2), "far_row": (5, 1)},
         "LE1000": {"cols": 6, "rows": 9, "pitch_nm": (28.0, 28.0), "first_nm": (6.3e6, 2.7e6),
                    "missing_cols": [], "missing_rows": [], "extra": ("margin", 1), "far_row": None}},
     "wiped": [("LE500", 2, 3, 6)], "blank_sites": [103]},
    {"csv": "LOT07_W02", "lot": "LOT07", "wafer": "W02", "unit": "mm", "nm_px": 1.0, "turn": 90, "flip": "none",
     "size": 640, "bits": 8, "tags": "none", "shape": "owner",
     "offset": {"LE500": (-6.2, 8.35), "LE1000": (12.6, -8.8)}, "site_shift": {3: (5, 2)},
     "layouts": {
         "LE500": {"cols": 20, "rows": 30, "pitch_nm": (18.0, 18.0), "first_nm": (3.1e6, 4.2e6),
                   "missing_cols": [], "missing_rows": [], "extra": ("margin", 2), "far_row": None},
         "LE1000": {"cols": 20, "rows": 30, "pitch_nm": (18.0, 18.0), "first_nm": (6.3e6, 2.7e6),
                    "missing_cols": [], "missing_rows": [], "extra": None, "far_row": None}},
     "wiped": [("LE1000", 102, 15, 10)], "blank_sites": []},
    {"csv": "LOT08_W01", "lot": "LOT08", "wafer": "W01", "unit": "um", "nm_px": 0.5, "turn": 0, "flip": "x",
     "size": 512, "bits": 8, "tags": "zeiss_odd", "shape": "owner",
     "offset": {"LE500": (10.45, -11.7), "LE1000": (-6.8, 5.25)}, "site_shift": {101: (-4, -4)},
     "layouts": {
         "LE500": {"cols": 9, "rows": 6, "pitch_nm": (24.0, 32.0), "first_nm": (3.1e6, 4.2e6),
                   "missing_cols": [6], "missing_rows": [1], "extra": None, "far_row": None},
         "LE1000": {"cols": 6, "rows": 8, "pitch_nm": (24.0, 24.0), "first_nm": (6.3e6, 2.7e6),
                    "missing_cols": [], "missing_rows": [], "extra": ("fill", 0), "far_row": None}},
     "wiped": [("LE1000", 102, 4, 3)], "blank_sites": []},
]


# ---- the csv's error ---------------------------------------------------------------------------------

def axis_errors(rng, n, far=None):
    """One error per csv row (or column), in pitches: centred to mean 0, regular ones within ERR_MAX, at least
    UNDER_THIRD_MIN of them under a third, one at least over a third when n >= 4, neighbours MIN_SPACING apart in
    the csv; `far` (index, sign): that one off by FAR_BOUNDS. Seeded draws until one holds (ERR_DRAWS at most)."""
    for _ in range(ERR_DRAWS):
        e = np.clip(rng.normal(0.0, ERR_SD, n), -ERR_MAX, ERR_MAX)
        if far is not None:
            e[far[0]] = far[1] * rng.uniform(*FAR_ERR)
        e = e - e.mean()
        reg = np.abs(np.delete(e, [far[0]]) if far is not None else e)
        if reg.max() > ERR_MAX:
            continue
        if far is not None and not FAR_BOUNDS[0] < abs(e[far[0]]) < FAR_BOUNDS[1]:
            continue
        if n > 1 and (1.0 + np.diff(e)).min() < MIN_SPACING:
            continue
        if (reg < 1.0 / 3.0).mean() < UNDER_THIRD_MIN:
            continue
        if n >= 4 and reg.max() < 1.0 / 3.0 + 0.02:
            continue
        return e
    raise RuntimeError("no error draw held for n=%d" % n)


# ---- the lattice -------------------------------------------------------------------------------------

def _kept(n, missing):
    return [i for i in range(n) if i not in set(missing)]


def csv_cells(lay):
    """(design col, design row) of the csv's positions of one site, row by row (row-major), the missing left out."""
    cols, rows = _kept(lay["cols"], lay["missing_cols"]), _kept(lay["rows"], lay["missing_rows"])
    c = np.array([cc for _ in rows for cc in cols])
    r = np.array([rr for rr in rows for _ in cols])
    return c, r


def extra_cells(lay, to_px, size, radius):
    """(design col, design row) of the structures drawn beyond the csv's: a margin of k lines on every side, or
    the lattice over the whole image (fill: every cell whose pad touches the image). `to_px` maps (c, r) arrays
    to pixels."""
    kind = lay["extra"]
    if kind is None:
        return np.zeros(0, int), np.zeros(0, int)
    if kind[0] == "margin":
        k = kind[1]
        cr = range(-k, lay["cols"] + k)
        rr = range(-k, lay["rows"] + k)
    else:
        cr = range(-80, lay["cols"] + 80)
        rr = range(-80, lay["rows"] + 80)
    c = np.array([a for b in rr for a in cr])
    r = np.array([b for b in rr for _a in cr])
    inside = (c >= 0) & (c < lay["cols"]) & (r >= 0) & (r < lay["rows"])
    gap = np.isin(c, lay["missing_cols"]) | np.isin(r, lay["missing_rows"])
    keep = ~inside & ~gap
    c, r = c[keep], r[keep]
    if kind[0] == "fill":
        px = to_px(c, r)
        w, h = size
        on = ((px[:, 0] > -radius) & (px[:, 0] < w - 1 + radius) & (px[:, 1] > -radius)
              & (px[:, 1] < h - 1 + radius))
        c, r = c[on], r[on]
    return c, r


def lines_seen(pts, size, pitch_px):
    """How many lines of structures the image shows along its x (distinct columns of centres) and its y: centres
    inside the image above its data bar, grouped to within a third of the smaller pitch in pixels."""
    w, h = size
    pitch = float(pitch_px)
    ok = ((pts[:, 0] >= -0.5) & (pts[:, 0] <= w - 0.5) & (pts[:, 1] >= -0.5)
          & (pts[:, 1] <= h - 0.5 - images.DATA_BAR_ROWS))
    out = []
    for axis in (0, 1):
        v = np.sort(pts[ok, axis])
        out.append(int(1 + (np.diff(v) > pitch / 3.0).sum()) if len(v) else 0)
    return out


# ---- the values --------------------------------------------------------------------------------------

def _values(rng, c, r, lay, ec, er):
    """placed's rule: the check feature z drawn per position, the smooth feature a plane over the site, the core
    level from both; the extra structures their own z and the plane continued."""
    phi = rng.uniform(0.0, 2.0 * math.pi)
    n = len(c)
    z = rng.normal(0.0, 1.0, n)
    t, ref = P._trend(phi, c, r, lay)
    e = rng.normal(0.0, 1.0, n)
    vals = {CHECK: 40.0 + 2.0 * z, PARTNER: 38.0 + 1.2 * z + 1.2 * rng.normal(0.0, 1.0, n),
            SMOOTH: 30.0 + 3.0 * t + rng.normal(0.0, 0.05, n), NULL: 60.0 + rng.normal(0.0, 1.0, n)}
    core = P.CORE + P.CORE_PER_SD[CHECK] * z + P.CORE_PER_SD[SMOOTH] * t + P.CORE_NOISE * e
    if len(ec):
        et, _ = P._trend(phi, ec, er, lay, ref)
        ecore = (P.CORE + EXTRA_CORE_SD * rng.normal(0.0, 1.0, len(ec)) + P.CORE_PER_SD[SMOOTH] * et
                 + P.CORE_NOISE * rng.normal(0.0, 1.0, len(ec)))
    else:
        ecore = np.zeros(0)
    return vals, core, ecore


# ---- the images --------------------------------------------------------------------------------------

def directions(matrix):
    """Unit vectors on the image of the csv's +x and +y."""
    return [col / np.hypot(col[0], col[1]) for col in (matrix[:, 0], matrix[:, 1])]


def spot_offset_px(matrix, radius):
    """Where the bright spot lies from the pad's centre, in pixels (case 6)."""
    dx, dy = directions(matrix)
    a = math.radians(SPOT_DEG)
    return SPOT_AT * radius * (math.cos(a) * dx + math.sin(a) * dy)


def _scene(size, pts, core, radius, matrix):
    """placed's pad (ring, core, two dark dots) plus the bright spot on its ring."""
    w, h = size
    img = np.full((h, w), P.BACKGROUND)
    rc = P.CORE_RADIUS * radius
    dirs = directions(matrix)
    spot = spot_offset_px(matrix, radius)
    span = int(math.ceil(radius + 2))
    for (u, v), lc in zip(pts, core):
        c0, c1 = max(0, int(math.floor(u)) - span), min(w, int(math.floor(u)) + span + 2)
        r0, r1 = max(0, int(math.floor(v)) - span), min(h, int(math.floor(v)) + span + 2)
        if c0 >= c1 or r0 >= r1:
            continue
        cc, rr = np.meshgrid(np.arange(c0, c1, dtype=float), np.arange(r0, r1, dtype=float))
        d = np.hypot(cc - u, rr - v)
        lev = P.BACKGROUND + (P.RING - P.BACKGROUND) * P._ramp(radius - d) + (lc - P.RING) * P._ramp(rc - d)
        for dvec, rad in ((dirs[0], P.NOTCH_X), (dirs[1], P.NOTCH_Y)):
            du, dv = u + P.NOTCH_AT * radius * dvec[0], v + P.NOTCH_AT * radius * dvec[1]
            lev = lev + (P.BACKGROUND - lev) * P._ramp(rad * radius - np.hypot(cc - du, rr - dv))
        lev = lev + (SPOT_LEVEL - lev) * P._ramp(SPOT_R * radius - np.hypot(cc - u - spot[0], rr - v - spot[1]))
        img[r0:r1, c0:c1] = lev
    return img


# ---- one wafer ---------------------------------------------------------------------------------------

def _wafer(out, wafer, index, seed, record):
    """Write one wafer's csv and images; return its truth entry and the files' truth."""
    rng = np.random.RandomState([seed, 606, index])
    units = P.NM_PER_UNIT[wafer["unit"]]
    k = units / wafer["nm_px"]
    size = (wafer["size"], wafer["size"])
    matrix = P.placement_matrix(k, wafer["turn"], wafer["flip"])
    errs = {}
    for ca in CAREAREAS:
        lay = wafer["layouts"][ca]
        cols, rows = _kept(lay["cols"], lay["missing_cols"]), _kept(lay["rows"], lay["missing_rows"])
        far = None
        if lay["far_row"] is not None:
            far = (rows.index(lay["far_row"][0]), lay["far_row"][1])
        errs[ca] = {"col": dict(zip(cols, axis_errors(rng, len(cols)))),
                    "row": dict(zip(rows, axis_errors(rng, len(rows), far)))}
    frames, sites, n0 = [], {}, 0
    for d, (xi, yi) in enumerate(DIES):
        for ca in CAREAREAS:
            lay = wafer["layouts"][ca]
            site = SITE_BASE[ca] + d + 1
            c, r = csv_cells(lay)
            n = len(c)
            x0 = P.DIE_PITCH_NM[0] * xi + lay["first_nm"][0]
            y0 = P.DIE_PITCH_NM[1] * yi + lay["first_nm"][1]
            px_nm, py_nm = lay["pitch_nm"]
            jit = np.clip(rng.normal(0.0, JITTER_SD, (n, 2)), -JITTER_MAX, JITTER_MAX)
            ex = np.array([errs[ca]["col"][int(i)] for i in c]) + jit[:, 0]
            ey = np.array([errs[ca]["row"][int(i)] for i in r]) + jit[:, 1]
            true_xy = np.column_stack([(x0 + px_nm * c) / units, (y0 + py_nm * r) / units])
            csv_xy = np.array([[P._written((x0 + px_nm * (a + ea)) / units), P._written((y0 + py_nm * (b + eb)) / units)]
                               for a, b, ea, eb in zip(c, r, ex, ey)])
            centre = P.site_centre(true_xy)
            shift = np.array(wafer["site_shift"].get(site, (0, 0)), dtype=float)
            origin = P.image_centre(size) + np.array(wafer["offset"][ca], dtype=float) + shift

            def to_px(cc, rr, x0=x0, y0=y0, centre=centre, origin=origin, px_nm=px_nm, py_nm=py_nm):
                xy = np.column_stack([(x0 + px_nm * np.asarray(cc)) / units, (y0 + py_nm * np.asarray(rr)) / units])
                return P.to_pixels(xy, centre, matrix, origin)

            radius = P.pad_radius_px(lay, wafer["nm_px"])
            ec, er = extra_cells(lay, to_px, size, radius)
            vals, core, ecore = _values(rng, c, r, lay, ec, er)
            sites[site] = {"carearea": ca, "die": [xi, yi], "c": c, "r": r, "true_xy": true_xy, "csv_xy": csv_xy,
                           "err": np.column_stack([ex, ey]), "centre": centre, "shift": shift, "origin": origin,
                           "core": core, "extra_c": ec, "extra_r": er, "extra_core": ecore, "to_px": to_px,
                           "srcrows": list(range(n0, n0 + n)), "radius": radius, "vals": vals}
            df = pd.DataFrame({
                "LOTID": wafer["lot"], "WAFERID": wafer["wafer"], "SITE": site, "XINDEX": xi, "YINDEX": yi,
                "RELATIVEID": np.arange(n) + 1, "CAREAREA": ca, "WAFERXREL": csv_xy[:, 0], "WAFERYREL": csv_xy[:, 1],
                "WAFERRADIUS": np.hypot(csv_xy[:, 0], csv_xy[:, 1])})
            for f in FEATURES:
                df[f] = vals[f]
            frames.append(df)
            n0 += n
    df = pd.concat(frames, ignore_index=True)
    rel = "%s/csv/%s.csv" % (FOLDER, wafer["csv"])
    path = os.path.join(out, *rel.split("/"))
    if not os.path.isdir(os.path.dirname(path)):
        os.makedirs(os.path.dirname(path))
    df.to_csv(path, index=False, float_format=P.FLOAT_FORMAT)
    record(rel, "sem_csv")
    folder_rel = "%s/images/%s/%s" % (FOLDER, wafer["lot"], wafer["wafer"])
    folder = os.path.join(out, *folder_rel.split("/"))
    if not os.path.isdir(folder):
        os.makedirs(folder)

    entry = {"path": rel, "lot": wafer["lot"], "wafer": wafer["wafer"], "unit": wafer["unit"],
             "shape": wafer["shape"], "image_folder": folder_rel, "nm_per_px": wafer["nm_px"],
             "image_size": list(size), "bits": wafer["bits"], "tags": wafer["tags"], "n_rows": int(len(df)),
             "careareas": {}, "sites": {},
             "site_shift_px": {str(s): list(v) for s, v in sorted(wafer["site_shift"].items())},
             "blank_sites": list(wafer["blank_sites"]), "wiped": []}
    extents, pitches = [], []
    for ca in CAREAREAS:
        lay = wafer["layouts"][ca]
        cols, rows = _kept(lay["cols"], lay["missing_cols"]), _kept(lay["rows"], lay["missing_rows"])
        extents.append(((lay["cols"] - 1) * lay["pitch_nm"][0], (lay["rows"] - 1) * lay["pitch_nm"][1]))
        pitches.append(lay["pitch_nm"])
        radius = P.pad_radius_px(lay, wafer["nm_px"])
        ce = [errs[ca]["col"][i] for i in cols]
        re_ = [errs[ca]["row"][i] for i in rows]
        far = None
        if lay["far_row"] is not None:
            fi = rows.index(lay["far_row"][0])
            far = {"design_row": lay["far_row"][0], "csv_row": fi, "err_pitch": round(float(re_[fi]), 4),
                   "toward_design_row": lay["far_row"][0] + lay["far_row"][1]}
        reg = np.abs(np.array([e for i, e in enumerate(re_) if far is None or i != far["csv_row"]] + ce))
        entry["careareas"][ca] = {
            "sites": sorted(s for s, v in sites.items() if v["carearea"] == ca),
            "grid_cols_rows": [len(cols), len(rows)], "design_cols_rows": [lay["cols"], lay["rows"]],
            "missing_cols": list(lay["missing_cols"]), "missing_rows": list(lay["missing_rows"]),
            "csv_cols_design": cols, "csv_rows_design": rows,
            "pitch_nm": list(lay["pitch_nm"]), "pitch_units": [p / units for p in lay["pitch_nm"]],
            "n_positions_per_site": len(cols) * len(rows),
            "pad_radius_px": round(radius, 4), "roi_half_px": P.roi_half(lay, wafer["nm_px"]),
            "extra": {"kind": lay["extra"][0] if lay["extra"] else "none",
                      "margin": lay["extra"][1] if lay["extra"] and lay["extra"][0] == "margin" else 0},
            "placement": {"px_per_unit": k, "turn_deg": wafer["turn"], "flip": wafer["flip"],
                          "matrix": matrix.tolist(), "offset_px": list(wafer["offset"][ca]),
                          "site_centre_px_unshifted": (P.image_centre(size) + wafer["offset"][ca]).tolist()},
            "csv_error": {"col_err_pitch": [round(float(e), 4) for e in ce],
                          "row_err_pitch": [round(float(e), 4) for e in re_],
                          "jitter_sd_pitch": JITTER_SD, "jitter_max_pitch": JITTER_MAX, "far_row": far,
                          "regular_max_pitch": round(float(reg.max()), 4),
                          "regular_share_under_third": round(float((reg < 1.0 / 3.0).mean()), 4)},
            "brightest_offset_px": [round(float(v), 4) for v in spot_offset_px(matrix, radius)],
            "best_point": "the centre of the pad's disc (ring and core): positions_px. The brightest pixel is the "
                          "spot, brightest_offset_px from it",
        }
    entry["scale_candidates"] = P.scale_candidates(wafer, extents, pitches)
    wiped = {(w[1], w[2], w[3]): w[0] for w in wafer["wiped"]}
    files = []
    for site in sorted(sites):
        s = sites[site]
        ca = s["carearea"]
        lay = wafer["layouts"][ca]
        true_px = P.to_pixels(s["true_xy"], s["centre"], matrix, s["origin"])
        csv_px = P.to_pixels(s["csv_xy"], s["centre"], matrix, s["origin"])
        keep = np.ones(len(true_px), bool)
        wiped_rows = []
        for i, (cc, rr) in enumerate(zip(s["c"], s["r"])):
            if (site, int(rr), int(cc)) in wiped:
                keep[i] = False
                wiped_rows.append(s["srcrows"][i])
                entry["wiped"].append({"carearea": ca, "site": site, "srcrow": s["srcrows"][i],
                                       "design_row_col": [int(rr), int(cc)], "true_px": [round(float(x), 4) for x
                                                                                         in true_px[i]]})
        blank = site in wafer["blank_sites"]
        extra_px = s["to_px"](s["extra_c"], s["extra_r"]) if len(s["extra_c"]) else np.zeros((0, 2))
        drawn = np.vstack([true_px[keep], extra_px])
        lines = lines_seen(drawn, size, min(lay["pitch_nm"]) / wafer["nm_px"]) if not blank else [0, 0]
        csv_centre = P.site_centre(s["csv_xy"])
        # E-488: contracts 1.7 places a site about the middle of the csv's OWN positions (csv_centre); this truth about
        # the middle of the true ones (centre). The same pixels in the contract's reference need the offset
        # o + s + A (csv_centre - centre): with it the contract's arithmetic puts the csv's positions at csv_px.
        delta = matrix @ (np.asarray(csv_centre, dtype=float) - s["centre"])
        entry["sites"][str(site)] = {
            "careareas": [ca], "die": s["die"], "centre": s["centre"].tolist(),
            "csv_centre": csv_centre.tolist(), "shift_px": s["shift"].tolist(),
            "centre_px": s["origin"].tolist(), "n_positions": int(len(true_px)),
            # the contract's reference (E-488): A (csv_centre - centre), and the whole offset (placement + site's own)
            # that places the csv's positions about csv_centre at csv_px
            "csv_centre_delta_px": [round(float(v), 4) for v in delta],
            "offset_px_contract": [round(float(v), 4) for v in
                                   (np.array(wafer["offset"][ca], dtype=float) + s["shift"] + delta)],
            # per position, in the csv's row order: data row (0-based), then the true centre (the best point)
            "positions_px": [[sr, round(float(p[0]), 4), round(float(p[1]), 4)]
                             for sr, p in zip(s["srcrows"], true_px)],
            # where the csv's own position falls under the true placement
            "csv_px": [[sr, round(float(p[0]), 4), round(float(p[1]), 4)] for sr, p in zip(s["srcrows"], csv_px)],
            "design_row_col": [[int(rr), int(cc)] for cc, rr in zip(s["c"], s["r"])],
            # the csv's error in pitches of each axis (x along the csv's columns' pitch, y the rows')
            "csv_err_pitch": [[round(float(a), 4), round(float(b), 4)] for a, b in s["err"]],
            "blank": bool(blank), "wiped_srcrows": wiped_rows,
            "n_structures_drawn": 0 if blank else int(len(drawn)),
            "n_extra_structures": 0 if blank else int(len(extra_px)),
            "image_lines_xy": lines}
        if blank:
            scene = np.full((size[1], size[0]), P.BACKGROUND)
        else:
            scene = _scene(size, drawn, np.concatenate([s["core"][keep], s["extra_core"]]), s["radius"], matrix)
        for ch, img in P._channels(scene).items():
            gain = float(rng.uniform(*P.GAIN))
            off = float(rng.uniform(*P.OFFSET))
            raw = gain * img + off + rng.normal(0.0, P.PIXEL_NOISE, img.shape)
            if ch == "internal":
                bar = np.ones((images.DATA_BAR_ROWS, size[0]))
                bar[1:-1, 2:size[0] // 3] = 0.0
                bar[1:-1, size[0] // 2:size[0] // 2 + 4] = 0.0
                raw[-images.DATA_BAR_ROWS:, :] = bar
            name = images.image_name(ch, site)
            frel = folder_rel + "/" + name
            tag = P._tag_of(wafer, site)
            P._save(os.path.join(folder, name), P._quantise(raw, wafer["bits"]), tag, wafer["nm_px"])
            record(frel, "image")
            files.append({
                "path": frel, "csv": wafer["csv"], "LOTID": wafer["lot"], "WAFERID": wafer["wafer"],
                "SITE": int(site), "careareas": [ca], "channel": ch, "gain": round(gain, 6), "offset": round(off, 6),
                "background_level": round(gain * P.BACKGROUND + off, 6), "ring_level": round(gain * P.RING + off, 6),
                "tag": tag, "tag_nm_per_px": wafer["nm_px"] if tag else None, "bits": wafer["bits"],
                "size": list(size), "blank": bool(blank)})
    return entry, files


# ---- what decides the turn and the flip ---------------------------------------------------------------

def orientation_cue(ce, site_entries):
    """What tells the turn of a care area on its own (the owner, 2026-12-17): 'pitch' when its two pitches
    differ; else 'counts' when the image shows exactly the csv's rows and columns as lines (rows != columns);
    else 'extents' when it shows EXTENT_MIN_LINES or more lines more one way, as the csv has more rows or columns
    (on every site); else 'none' (a lattice that fills a square image shows about as many both ways: one line
    more or less is its edge, not its shape)."""
    if abs(ce["pitch_nm"][0] - ce["pitch_nm"][1]) > 1e-9:
        return "pitch"
    cols, rows = ce["grid_cols_rows"]
    if cols == rows:
        return "none"
    seen = [tuple(e["image_lines_xy"]) for e in site_entries if not e["blank"]]
    turned = ce["placement"]["turn_deg"] % 180 == 90
    want = (rows, cols) if turned else (cols, rows)
    if seen and all(s == want for s in seen):
        return "counts"
    if seen and all((s[0] > s[1]) == (want[0] > want[1]) and abs(s[0] - s[1]) >= EXTENT_MIN_LINES for s in seen):
        return "extents"
    return "none"


def flip_cue(ce):
    """'gap' when the csv's kept rows or columns are not symmetric (mirrored they fit at no shift): the comb fits
    one flip only; else 'even' (the D-51 score or the user decides)."""
    for kept, n in ((ce["csv_cols_design"], ce["design_cols_rows"][0]), (ce["csv_rows_design"],
                                                                         ce["design_cols_rows"][1])):
        a = set(kept)
        if a != set(n - 1 - i for i in kept):
            return "gap"
    return "even"


# ---- the planted correlation, at the true centres and at the csv's positions ------------------------------

def scores(out, truth):
    """Per csv and care area, pooled over its sites (blank sites and wiped structures left out): r between the
    check feature and the core ROI's mean (Internal, reference levels taken out) at the true centres, at the
    csv's own positions under the true placement, and one pitch off along each image axis."""
    res = {}
    files = {(f["csv"], f["SITE"], f["channel"]): f for f in truth["files"]}
    for name, entry in truth["csv"].items():
        df = pd.read_csv(os.path.join(out, *entry["path"].split("/")))
        res[name] = {}
        for ca, ce in entry["careareas"].items():
            half = ce["roi_half_px"]
            m = np.array(ce["placement"]["matrix"])
            step = {"pitch_x": m @ np.array([ce["pitch_units"][0], 0.0]),
                    "pitch_y": m @ np.array([0.0, ce["pitch_units"][1]])}
            got = {w: [] for w in ("true", "csv", "pitch_x", "pitch_y")}
            vals = []
            for site in ce["sites"]:
                se = entry["sites"][str(site)]
                if se["blank"]:
                    continue
                fi = files[(name, site, "internal")]
                img = P._load(out, fi["path"], entry["bits"])
                keep = [i for i, p in enumerate(se["positions_px"]) if p[0] not in se["wiped_srcrows"]]
                tp = np.array([se["positions_px"][i][1:] for i in keep])
                cp = np.array([se["csv_px"][i][1:] for i in keep])
                rows = [se["positions_px"][i][0] for i in keep]
                vals.append(df[CHECK].to_numpy(dtype=float)[rows])
                norm = lambda a: (a - fi["background_level"]) / (fi["ring_level"] - fi["background_level"])  # noqa
                got["true"].append(norm(P.roi_means(img, tp, half)))
                got["csv"].append(norm(P.roi_means(img, cp, half)))
                for w, st in step.items():
                    got[w].append(norm(P.roi_means(img, tp + st, half)))
            v = np.concatenate(vals)
            res[name][ca] = {w: round(P.corr(np.concatenate(a), v), 4) for w, a in got.items()}
            res[name][ca]["n"] = int(len(v))
    return res


# ---- the tree ----------------------------------------------------------------------------------------

def write(out, seed, record, only=None):
    """Write `placed_approx/` under `out` and return its truth (the `placed_approx` key of truth.json). `only`: the
    names of the csv to write (each wafer has its own random stream, so one written alone is byte for byte the
    one written with the others); the scores and cases then cover those."""
    truth = {
        "folder": FOLDER, "features": FEATURES, "careareas": list(CAREAREAS), "shapes": P.SHAPES,
        "check_feature": CHECK, "partner_feature": PARTNER, "smooth_feature": SMOOTH, "null_feature": NULL,
        "pixels": "(col, row) of pixel centres, (0, 0) the centre of the top-left pixel, row growing down",
        "placement": (
            "pixel = A @ (p - c) + o + s, as in `placed`, with p the TRUE position of a structure (its lattice point, "
            "csv units) and c the middle of the extent of the site's true positions (`sites[].centre`; "
            "`csv_centre` is that of the csv's own positions). The csv's position is p + (ex * pitch_x, ey * pitch_y) "
            "with ex = the column's error + jitter and ey = the row's error + jitter (csv_err_pitch); under the "
            "same placement it falls at csv_px. The row and column errors are centred to mean 0 per care area, so "
            "a least-squares fit of the csv's rows and columns, matched by order, gives the truth's OFFSET; the "
            "SCALE from one csv is not the truth's: the errors lean on the row (column) number by chance, and the "
            "fitted pixels-per-unit is off by that lean (up to about 3.3 % here, E-529, D-56: the placing scale is "
            "snapped to a known pixel size when the fit cannot tell them apart). "
            "The contract's reference (contracts.md 1.7, E-488) is the middle of the csv's OWN positions "
            "(`csv_centre`), which only the csv gives: there the same pixels need the whole offset "
            "`sites[].offset_px_contract` = offset_px + shift_px + `csv_centre_delta_px` (= A @ (csv_centre - centre), "
            "a constant per site, 3 to 12 px here, not the same in the sites of a care area). A placement in the "
            "contract's arithmetic (Placement.offset + the site's own offset) equal to offset_px_contract puts the "
            "csv's positions at csv_px exactly and its rows and columns, matched by order, on positions_px in least "
            "squares; compare a stored placement with that, never with offset_px."),
        "error_model": (
            "per care area one x error per csv column and one y error per csv row, the same in every die "
            "(normal, sd %.2f pitch, clipped to %.2f, centred), plus a jitter per position and die (sd %.2f, clipped "
            "to %.2f); neighbouring csv rows and columns stay at least %.1f pitch apart (the csv's own grid reads "
            "R x C); at least %d %% of the regular rows and columns are under a third of a pitch, and where there "
            "are 4 or more one is over a third. The far row (cases.far_row) is off by %.2f..%.2f of a pitch."
            % (ERR_SD, ERR_MAX, JITTER_SD, JITTER_MAX, MIN_SPACING, int(100 * UNDER_THIRD_MIN), FAR_BOUNDS[0],
               FAR_BOUNDS[1])),
        "drawing": {
            "pad": "placed's pad (truth placed.drawing.pad, the same numbers) plus a bright spot of level %.2f, radius "
                   "%.2f R, on the ring at %.2f R toward %g degrees from the csv's +x toward its +y (the -x -y "
                   "diagonal): the brightest pixel is there, not at the centre" % (SPOT_LEVEL, SPOT_R, SPOT_AT, SPOT_DEG),
            "extra_structures": "careareas[].extra: 'margin' k lines of structures beyond the csv's on every side "
                                "(the image is larger than the csv, the owner's usual case); 'fill' the lattice over "
                                "the whole image; 'none' only the csv's own. Their core level is drawn as the "
                                "measured ones' (own z, the plane continued); no csv row names them. The missing "
                                "rows and columns of a gapped care area are empty in the image too",
            "wiped": "a wiped structure is not drawn in any channel (the background there); its csv row is kept",
            "blank": "a blank site's five images hold background, shading and noise only",
            "image": "as placed: file value / full scale = clip(gain x channel + offset + N(0, %.2f)), the %d-row "
                     "data bar at the bottom of Internal" % (P.PIXEL_NOISE, images.DATA_BAR_ROWS),
            "image_lines_xy": "sites[].image_lines_xy: how many lines of structures the image shows along its x "
                              "(distinct centre columns: peaks of the x profile) and its y"},
        "csv": {}, "files": [], "n_images": 0,
    }
    for index, wafer in enumerate(WAFERS):
        if only is not None and wafer["csv"] not in only:
            continue
        entry, files = _wafer(out, wafer, index, seed, record)
        for ca, ce in entry["careareas"].items():
            ses = [entry["sites"][str(s)] for s in ce["sites"]]
            ce["orientation_cue"] = orientation_cue(ce, ses)
            ce["flip_cue"] = flip_cue(ce)
        truth["csv"][wafer["csv"]] = entry
        truth["files"].extend(files)
    truth["n_images"] = len(truth["files"])
    truth["cases"] = cases(truth)
    truth["scores"] = scores(out, truth)
    return truth


def cases(truth):
    """Where each case of the module's docstring lies."""
    out = {"far_row": [], "wiped": [], "gap_flip": [], "blank_site": [], "turn_by_counts": [],
           "turn_by_extents": [], "turn_cannot_tell": [], "best_point": []}
    for name, e in sorted(truth["csv"].items()):
        for w in e["wiped"]:
            out["wiped"].append(dict(w, csv=name))
        for s in e["blank_sites"]:
            out["blank_site"].append({"csv": name, "site": s, "carearea": e["sites"][str(s)]["careareas"][0]})
        for ca, ce in e["careareas"].items():
            key = {"csv": name, "carearea": ca}
            if ce["csv_error"]["far_row"]:
                out["far_row"].append(dict(key, **ce["csv_error"]["far_row"]))
            if ce["flip_cue"] == "gap":
                out["gap_flip"].append(dict(key, flip=ce["placement"]["flip"], missing_cols=ce["missing_cols"],
                                            missing_rows=ce["missing_rows"]))
            cue = ce["orientation_cue"]
            if cue in ("counts", "extents", "none") and ce["pitch_nm"][0] == ce["pitch_nm"][1]:
                out[{"counts": "turn_by_counts", "extents": "turn_by_extents", "none": "turn_cannot_tell"}[cue]].append(
                    dict(key, turn_deg=ce["placement"]["turn_deg"], csv_cols_rows=ce["grid_cols_rows"],
                         image_lines_xy=sorted(set(tuple(s["image_lines_xy"]) for s in
                                                   (e["sites"][str(x)] for x in ce["sites"]) if not s["blank"]))))
            out["best_point"].append(dict(key, brightest_offset_px=ce["brightest_offset_px"],
                                          pad_radius_px=ce["pad_radius_px"]))
    return out


def make(out, seed=7, only=None):
    """The `placed_approx` preset alone: `placed_approx/` and a truth.json whose `placed_approx` key is `write`'s."""
    out = os.path.abspath(out)
    if not os.path.isdir(out):
        os.makedirs(out)
    files = {}

    def record(rel, kind):
        files[rel] = kind

    pa = write(out, seed, record, only=only)
    truth = {"preset": "placed_approx", "seed": seed, "placed_approx": pa, "files": dict(sorted(files.items()))}
    with open(os.path.join(out, "truth.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(truth, fh, indent=1, sort_keys=True)
    with open(os.path.join(out, "truth.json"), encoding="utf-8") as fh:
        return json.load(fh)
