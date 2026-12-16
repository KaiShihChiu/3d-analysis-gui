"""Images that match their csv (decisions D-50 part D and D-51; plan item W8-qa-image-fixture).

Every SEM image of this tree is an image of the csv beside it: a structure (a "pad") is drawn with its centre on
every csv position of the image's site, under a placement that truth.json states (pixels per csv unit, turn, flip,
offset; per csv and care area; a few sites with a stage shift of their own). The core of each pad is as bright as a
GLR feature of its row says, so the right placement shows a correlation and a placement one pitch off, flipped or
turned does not (D-51's proof); another feature is a smooth trend over the site, so it scores the same one pitch
off (the "cannot tell neighbours apart" case).

Reading order: the wafers (WAFERS: csv unit, pixel size, turn, flip, offsets, tags), the site layouts (LAYOUTS),
`placement_matrix`, `_rows` (one wafer's csv rows and the truth of every position), `_scene` (the pads of one site),
`_channels` (Internal and the four Topography images), `_save` (8 or 16-bit tiff, with or without a pixel-size tag),
`write` (the tree under `placed/` and its truth), `scores` (the numpy check of the planted correlation) and `make`
(the `placed` preset alone). Imports nothing of semlab.

Pixel coordinates: (col, row) of pixel centres, (0, 0) the centre of the top-left pixel, row growing down.
Physical coordinates: the csv's WAFERXREL, WAFERYREL in the csv's unit, y growing up (as a wafer map is drawn).
"""
import json
import math
import os

import numpy as np
import pandas as pd
from PIL import Image, TiffImagePlugin

from tools.synth import images

FOLDER = "placed"
CHECK, PARTNER, SMOOTH, NULL = "GLR_FSW_L0", "GLR_BSW_L0", "GLR_TCD_L0", "GLR_HGT_L0"
FEATURES = [CHECK, PARTNER, SMOOTH, NULL]
CAREAREAS = ("LE500", "LE1000")
NM_PER_UNIT = {"um": 1e3, "mm": 1e6}
CANDIDATE_NM_PX = (1.0, 0.5)          # the owner's two pixel sizes (D-50 answer 2)
FLOAT_FORMAT = "%.12g"                 # a mm csv needs 10 digits for a nanometre at 30 mm
DIE_PITCH_NM = (10.0e6, 12.0e6)
DIES = [(-1, -1), (0, -1), (-1, 0), (0, 0)]
JITTER_NM = 0.2
# where a care area's site lies in the die and how its structures are laid out (D-27: each care area measures
# its own positions). first_nm: die-local position of column 0, row 0; pitch_nm: (x, y).
LAYOUTS = {
    "LE500": {"cols": 6, "rows": 4, "pitch_nm": (24.0, 32.0), "first_nm": (3.1e6, 4.2e6)},
    "LE1000": {"cols": 5, "rows": 5, "pitch_nm": (28.0, 28.0), "first_nm": (6.3e6, 2.7e6)},
}
SITE_BASE = {"LE500": 0, "LE1000": 100}   # the owner's shape: one care area per site number

# what is drawn (levels before an image's own gain and offset; 0..1)
BACKGROUND, RING, CORE = 0.18, 0.66, 0.42
CORE_PER_SD = {CHECK: 0.09, SMOOTH: 0.06}   # core level = CORE + 0.09 z(check) + 0.06 t(smooth) + 0.02 e
CORE_NOISE = 0.02
PAD_RADIUS = 0.32          # of the smaller pitch of the site's grid, in pixels
CORE_RADIUS = 0.55         # of the pad radius
NOTCH_AT, NOTCH_X, NOTCH_Y = 0.78, 0.20, 0.13   # dark dots on the ring: at 0.78 R toward the csv's +x and +y
GAIN, OFFSET, PIXEL_NOISE = (0.5, 0.95), (0.0, 0.15), 0.02
TOPO_RAMP, TOPO_EDGE = 0.12, 0.3
TOPO_LIGHT = {"topo1": "left", "topo2": "right", "topo3": "up", "topo4": "down"}

# The wafers: one csv each (D-45). offset: the pixel of a site's centre minus the image's centre, per care area;
# site_shift: a stage shift of a site's own, in pixels (added to the care area's offset); tags: what the tiff
# states about its pixel size ("fei" on every file, "zeiss_odd" on odd sites only, "imagej", "none").
WAFERS = [
    {"csv": "LOT05_W01", "lot": "LOT05", "wafer": "W01", "unit": "um", "nm_px": 1.0, "turn": 0, "flip": "none",
     "size": 224, "bits": 16, "tags": "fei", "shape": "owner",
     "offset": {"LE500": (6, -4), "LE1000": (-9, 7)}, "site_shift": {2: (4, -3)}},
    {"csv": "LOT05_W02", "lot": "LOT05", "wafer": "W02", "unit": "mm", "nm_px": 0.5, "turn": 0, "flip": "none",
     "size": 448, "bits": 8, "tags": "none", "shape": "owner",
     "offset": {"LE500": (29, 17), "LE1000": (-21, 12)}, "site_shift": {103: (-5, 2)}},
    {"csv": "LOT06_W01", "lot": "LOT06", "wafer": "W01", "unit": "um", "nm_px": 0.5, "turn": 90, "flip": "x",
     "size": 448, "bits": 8, "tags": "zeiss_odd", "shape": "owner",
     "offset": {"LE500": (-14, 9), "LE1000": (11, -18)}, "site_shift": {3: (3, 5), 101: (-4, -4)}},
    # the other shape, for the refusal: every site number under both care areas, LE1000 at LE500's positions
    {"csv": "LOT06_W02", "lot": "LOT06", "wafer": "W02", "unit": "mm", "nm_px": 1.0, "turn": 0, "flip": "none",
     "size": 224, "bits": 8, "tags": "imagej", "shape": "shared",
     "offset": {"LE500": (5, 3), "LE1000": (5, 3)}, "site_shift": {}},
]

SHAPES = {
    "owner": "one care area per site number (the owner's data, D-50 answer 3): LE500 sites 1..4, LE1000 sites "
             "101..104, each at its own place in the die; one folder holds both",
    "shared": "every site number under both care areas (the shape of the other presets): LE1000 rows at LE500's "
              "positions, values 1.03 x LE500's; site_positions(carearea=None) must refuse to guess",
}


# ---- the placement ---------------------------------------------------------------------------------

def placement_matrix(scale, turn, flip):
    """2 x 2 pixels per csv unit: A @ (x - xc, y - yc) is the pixel step from the site's centre.

    In this order: the csv's x to the image's columns and its y up the image (row = -scale * y); then the flip on
    the image ("x": columns mirrored, "y": rows mirrored, "none"); then the turn, counterclockwise as seen on the
    image, in degrees (a multiple of 90)."""
    base = np.array([[scale, 0.0], [0.0, -scale]])
    f = {"none": np.eye(2), "x": np.diag([-1.0, 1.0]), "y": np.diag([1.0, -1.0])}[flip]
    q = int(turn) % 360
    c, s = int(round(math.cos(math.radians(q)))), int(round(math.sin(math.radians(q))))
    rot = np.array([[c, s], [-s, c]], dtype=float)       # (col, row) with row down: +90 sends right to up
    return rot @ f @ base


def image_centre(size):
    return np.array([(size[0] - 1) / 2.0, (size[1] - 1) / 2.0])


def site_centre(xy):
    """The site's reference point: the middle of the extent of its positions (csv units)."""
    return (xy.min(axis=0) + xy.max(axis=0)) / 2.0


def to_pixels(xy, centre, matrix, origin_px):
    return (np.asarray(xy, dtype=float) - centre) @ np.asarray(matrix).T + origin_px


def scale_candidates(wafer, extents_nm, pitches_nm):
    """The owner's candidates (csv unit x pixel size, D-50 answer 2) for a wafer: each with its scale, the largest
    site extent and the smallest pitch it gives in pixels, whether the positions fit in the image (either way
    round), and whether it is the truth."""
    out = []
    true_k = NM_PER_UNIT[wafer["unit"]] / wafer["nm_px"]
    w, h = wafer["size"], wafer["size"]
    for unit in ("um", "mm"):
        for nm_px in CANDIDATE_NM_PX:
            # read as `unit`, a csv written in wafer["unit"] spans extent_nm * (nm per `unit`/nm per its own unit)
            k = NM_PER_UNIT[unit] / nm_px
            factor = NM_PER_UNIT[unit] / NM_PER_UNIT[wafer["unit"]]
            ex = [(e[0] * factor / nm_px, e[1] * factor / nm_px) for e in extents_nm]
            pmin = min(min(p) for p in pitches_nm) * factor / nm_px
            ext = (max(e[0] for e in ex), max(e[1] for e in ex))
            fits = (ext[0] <= w and ext[1] <= h) or (ext[1] <= w and ext[0] <= h)
            out.append({"unit": unit, "nm_per_px": nm_px, "px_per_unit": k, "extent_px": [round(ext[0], 3),
                        round(ext[1], 3)], "min_pitch_px": round(pmin, 4), "fits": bool(fits),
                        "too_fine": bool(pmin < 2.0), "true": bool(unit == wafer["unit"] and nm_px == wafer["nm_px"]
                                                                   and abs(k - true_k) < 1e-9)})
    return out


# ---- the csv ---------------------------------------------------------------------------------------

def _written(v):
    """A number as the csv holds it."""
    return float(FLOAT_FORMAT % v)


def _grid(layout):
    cols, rows = layout["cols"], layout["rows"]
    c, r = np.meshgrid(np.arange(cols), np.arange(rows))
    return c.ravel(), r.ravel()


def _ring(layout):
    """The unmeasured pads around a site's grid (the pattern goes on past the positions the csv measures): one
    ring of (col, row) cells just outside it."""
    cols, rows = layout["cols"], layout["rows"]
    cells = [(c, r) for r in range(-1, rows + 1) for c in range(-1, cols + 1)
             if c in (-1, cols) or r in (-1, rows)]
    return np.array([c for c, _ in cells]), np.array([r for _, r in cells])


def _trend(phi, c, r, layout, ref=None):
    """A smooth trend over the site: a plane in the direction phi, sd 1 over the measured cells (`ref`: their
    (mean, sd) for the ring around them)."""
    u = (c - (layout["cols"] - 1) / 2.0) / max(1.0, (layout["cols"] - 1) / 2.0)
    v = (r - (layout["rows"] - 1) / 2.0) / max(1.0, (layout["rows"] - 1) / 2.0)
    t = math.cos(phi) * u + math.sin(phi) * v
    m, s = (t.mean(), t.std()) if ref is None else ref
    return (t - m) / s, (m, s)


def _values(rng, c, r, layout):
    """The features of the measured cells, the core level drawn at each, and the core levels of the ring around
    them (the same rule: their own z, the trend continued)."""
    phi = rng.uniform(0.0, 2.0 * math.pi)
    z = rng.normal(0.0, 1.0, len(c))
    t, ref = _trend(phi, c, r, layout)
    e = rng.normal(0.0, 1.0, len(c))
    vals = {CHECK: 40.0 + 2.0 * z, PARTNER: 38.0 + 1.2 * z + 1.2 * rng.normal(0.0, 1.0, len(c)),
            SMOOTH: 30.0 + 3.0 * t + rng.normal(0.0, 0.05, len(c)), NULL: 60.0 + rng.normal(0.0, 1.0, len(c))}
    core = CORE + CORE_PER_SD[CHECK] * z + CORE_PER_SD[SMOOTH] * t + CORE_NOISE * e
    rc, rr = _ring(layout)
    rt, _ = _trend(phi, rc, rr, layout, ref)
    ring_core = (CORE + CORE_PER_SD[CHECK] * rng.normal(0.0, 1.0, len(rc)) + CORE_PER_SD[SMOOTH] * rt
                 + CORE_NOISE * rng.normal(0.0, 1.0, len(rc)))
    return vals, core, (rc, rr, ring_core)


def _rows(rng, wafer):
    """One wafer's csv rows, and per site the truth of its positions (csv units, the core level drawn)."""
    k = NM_PER_UNIT[wafer["unit"]]
    frames, sites = [], {}
    for d, (xi, yi) in enumerate(DIES):
        for ca in CAREAREAS:
            lay = LAYOUTS["LE500" if wafer["shape"] == "shared" else ca]
            c, r = _grid(lay)
            n = len(c)
            if wafer["shape"] == "shared":
                site = d + 1
            else:
                site = SITE_BASE[ca] + d + 1
            if wafer["shape"] == "shared" and ca == "LE1000":
                base = sites[site]
                vals = {f: base["values"][f] * 1.03 + rng.normal(0.0, 0.05, n) for f in FEATURES}
                xy = base["xy"]
            else:
                vals, core, (rc, rr, ring_core) = _values(rng, c, r, lay)
                jit = rng.uniform(-JITTER_NM, JITTER_NM, (n, 2))
                x0 = DIE_PITCH_NM[0] * xi + lay["first_nm"][0]
                y0 = DIE_PITCH_NM[1] * yi + lay["first_nm"][1]
                x_nm = x0 + lay["pitch_nm"][0] * c + jit[:, 0]
                y_nm = y0 + lay["pitch_nm"][1] * r + jit[:, 1]
                xy = np.array([[_written(a / k), _written(b / k)] for a, b in zip(x_nm, y_nm)])
                ring_xy = np.column_stack([(x0 + lay["pitch_nm"][0] * rc) / k, (y0 + lay["pitch_nm"][1] * rr) / k])
                sites[site] = {"carearea": ca, "die": [xi, yi], "xy": xy, "col": c, "row": r, "core": core,
                               "values": vals, "layout": lay, "ring_xy": ring_xy, "ring_core": ring_core}
            df = pd.DataFrame({
                "LOTID": wafer["lot"], "WAFERID": wafer["wafer"], "SITE": site, "XINDEX": xi, "YINDEX": yi,
                "RELATIVEID": np.arange(n) + 1, "CAREAREA": ca, "WAFERXREL": xy[:, 0], "WAFERYREL": xy[:, 1],
                "WAFERRADIUS": np.hypot(xy[:, 0], xy[:, 1])})
            for f in FEATURES:
                df[f] = vals[f]
            frames.append(df)
    return pd.concat(frames, ignore_index=True), sites


# ---- the images ------------------------------------------------------------------------------------

def _ramp(x):
    return np.clip(x + 0.5, 0.0, 1.0)


def pad_radius_px(layout, nm_px):
    return PAD_RADIUS * min(layout["pitch_nm"]) / nm_px


def _scene(size, pts, core, radius, matrix):
    """The pads of one site (float64, rows x cols, 0..1 levels before gain): background, ring, core, and the two
    dark dots toward the csv's +x (larger) and +y (smaller)."""
    w, h = size
    img = np.full((h, w), BACKGROUND)
    rc = CORE_RADIUS * radius
    dirs = []
    for col in (matrix[:, 0], matrix[:, 1]):
        dirs.append(col / np.hypot(col[0], col[1]))
    span = int(math.ceil(radius + 2))
    for (u, v), lc in zip(pts, core):
        c0, c1 = max(0, int(math.floor(u)) - span), min(w, int(math.floor(u)) + span + 2)
        r0, r1 = max(0, int(math.floor(v)) - span), min(h, int(math.floor(v)) + span + 2)
        cc, rr = np.meshgrid(np.arange(c0, c1, dtype=float), np.arange(r0, r1, dtype=float))
        d = np.hypot(cc - u, rr - v)
        lev = BACKGROUND + (RING - BACKGROUND) * _ramp(radius - d) + (lc - RING) * _ramp(rc - d)
        for dvec, rad in ((dirs[0], NOTCH_X), (dirs[1], NOTCH_Y)):
            du, dv = u + NOTCH_AT * radius * dvec[0], v + NOTCH_AT * radius * dvec[1]
            dd = np.hypot(cc - du, rr - dv)
            lev = lev + (BACKGROUND - lev) * _ramp(rad * radius - dd)
        img[r0:r1, c0:c1] = lev
    return img


def _channels(scene):
    """Internal (the scene) and Topography1..4: the scene shaded from the left, right, top and bottom, with the
    edges facing that side bright; the four ramps and the four edge terms cancel, so their mean is the scene."""
    h, w = scene.shape
    gy, gx = np.gradient(scene)
    cols = (np.arange(w) - (w - 1) / 2.0) / ((w - 1) / 2.0)
    rows = (np.arange(h) - (h - 1) / 2.0) / ((h - 1) / 2.0)
    shade = {"left": (-cols[None, :], gx), "right": (cols[None, :], -gx),
             "up": (-rows[:, None], gy), "down": (rows[:, None], -gy)}
    out = {"internal": scene}
    for ch, side in TOPO_LIGHT.items():
        ramp, edge = shade[side]
        out[ch] = scene * (1.0 + TOPO_RAMP * ramp) + TOPO_EDGE * edge
    return out


def _quantise(img, bits):
    top = 255.0 if bits == 8 else 65535.0
    arr = np.round(np.clip(img, 0.0, 1.0) * top)
    return arr.astype(np.uint8 if bits == 8 else np.uint16)


def _tiffinfo(kind, nm_px):
    """The tags that state the pixel size, as the three makers write them (semlab.data.image_pixel_size reads
    these); None: no tag at all."""
    if kind is None:
        return None
    ifd = TiffImagePlugin.ImageFileDirectory_v2()
    if kind == "fei":
        ifd[34682] = ("[User]\r\nUser=synth\r\n[Scan]\r\nPixelWidth=%.6e\r\nPixelHeight=%.6e\r\n"
                      % (nm_px * 1e-9, nm_px * 1e-9))
        ifd.tagtype[34682] = 2
    elif kind == "zeiss":
        ifd[34118] = "\r\nAP_PIXEL_SIZE\r\nImage Pixel Size = %g nm\r\n" % nm_px
        ifd.tagtype[34118] = 2
    elif kind == "imagej":
        ifd[270] = "ImageJ=1.54f\nunit=nm\n"
        ifd[282] = 1.0 / nm_px
        ifd[283] = 1.0 / nm_px
        ifd[296] = 1
    return ifd


def _tag_of(wafer, site):
    t = wafer["tags"]
    if t == "none":
        return None
    if t == "zeiss_odd":
        return "zeiss" if site % 2 == 1 else None
    return t


def _save(path, arr, tag, nm_px):
    info = _tiffinfo(tag, nm_px)
    img = Image.fromarray(arr)
    if info is None:
        img.save(path, format="TIFF")
    else:
        img.save(path, format="TIFF", tiffinfo=info)


# ---- the numpy check of the planted correlation ------------------------------------------------------------

def roi_means(img, pts, half):
    """Mean of the (2 half + 1)^2 box at each rounded pixel; NaN where the box leaves the image."""
    h, w = img.shape
    out = np.full(len(pts), np.nan)
    for i, (u, v) in enumerate(pts):
        c, r = int(round(u)), int(round(v))
        if c - half < 0 or r - half < 0 or c + half >= w or r + half >= h:
            continue
        out[i] = float(img[r - half:r + half + 1, c - half:c + half + 1].mean())
    return out


def roi_half(layout, nm_px):
    """The check's ROI: a box inside the core (half width in pixels)."""
    return max(1, int(CORE_RADIUS * pad_radius_px(layout, nm_px) / math.sqrt(2.0) - 0.5))


def corr(a, b):
    ok = np.isfinite(a) & np.isfinite(b)
    if ok.sum() < 3:
        return float("nan")
    x, y = a[ok] - a[ok].mean(), b[ok] - b[ok].mean()
    den = math.sqrt(float((x * x).sum() * (y * y).sum()))
    return float((x * y).sum() / den) if den > 0 else float("nan")


def wrong_placements(matrix, pitch_units, other_scales=()):
    """name -> (matrix, step in csv units added to every position): the right one and the wrong ones D-51 names
    (one pitch off in x and in y, mirrored, turned by 90 degrees about the site's centre), and per other scale
    candidate that fits the image ('scale_<px per unit / true px per unit>') the same placement at that scale."""
    px, py = pitch_units
    rot = np.array([[0.0, -1.0], [1.0, 0.0]])          # a turn of the positions by 90 degrees about the centre
    out = {"right": (matrix, (0.0, 0.0)), "pitch_x": (matrix, (px, 0.0)), "pitch_y": (matrix, (0.0, py)),
           "flip_x": (matrix @ np.diag([-1.0, 1.0]), (0.0, 0.0)), "turn_90": (matrix @ rot, (0.0, 0.0))}
    for ratio in other_scales:
        out["scale_%g" % ratio] = (matrix * ratio, (0.0, 0.0))
    return out


def other_scales(entry):
    """The ratios to the true scale of the other candidates that fit the image and are not too fine."""
    true_k = [c["px_per_unit"] for c in entry["scale_candidates"] if c["true"]][0]
    return [c["px_per_unit"] / true_k for c in entry["scale_candidates"]
            if c["fits"] and not c["too_fine"] and not c["true"]]


# ---- the tree ----------------------------------------------------------------------------------------

def write(out, seed, record):
    """Write `placed/` under `out` (csv, images) and return its truth (the `placed` key of truth.json)."""
    rng = np.random.RandomState([seed, 505])
    truth = {
        "folder": FOLDER, "features": FEATURES, "careareas": list(CAREAREAS), "shapes": SHAPES,
        "check_feature": CHECK, "partner_feature": PARTNER, "smooth_feature": SMOOTH, "null_feature": NULL,
        "pixels": "(col, row) of pixel centres, (0, 0) the centre of the top-left pixel, row growing down",
        "placement": (
            "pixel = A @ (p - c) + o + s: p a csv position (WAFERXREL, WAFERYREL, csv units); c the site's centre "
            "(the middle of the extent of its positions, `sites[].centre`); A = turn @ flip @ [[k, 0], [0, -k]] "
            "with k pixels per csv unit (x to the columns, y up the image), flip 'x' mirrors the columns and 'y' "
            "the rows, turn counterclockwise as seen on the image; o = the image centre ((W-1)/2, (H-1)/2) plus "
            "the care area's offset_px; s = the site's own stage shift (most sites 0). `matrix` is A."),
        "drawing": {
            "pad": "a disc of radius %.2f x the smaller pitch (pixels) centred on the position: a ring at level "
                   "%.2f, a core of radius %.2f x the pad radius at the core level, on background %.2f; two dark "
                   "dots on the ring at %.2f x the pad radius toward the csv's +x (radius %.2f R) and +y (%.2f R), "
                   "so the turn and the flip show on the image"
                   % (PAD_RADIUS, RING, CORE_RADIUS, BACKGROUND, NOTCH_AT, NOTCH_X, NOTCH_Y),
            "unmeasured_pads": "one ring of pads on the same lattice just outside each site's grid, drawn by the "
                               "same rule (their own z, the trend continued) but in no csv row: the pattern goes "
                               "on past the measured positions, so a placement one pitch off lands on pads (the "
                               "check feature then scores at chance, the smooth one does not), two pitches off "
                               "partly on background",
            "core_rule": "core level = %.2f + %.2f z + %.2f t + %.2f e: z = (%s - 40) / 2 (independent per position), "
                         "t = (%s - 30) / 3 (a plane over the site in a random direction, sd 1), e independent "
                         "noise; %s = 38 + 1.2 z + 1.2 e' follows z partly; %s = 60 + noise is not drawn"
                         % (CORE, CORE_PER_SD[CHECK], CORE_PER_SD[SMOOTH], CORE_NOISE, CHECK, SMOOTH, PARTNER, NULL),
            "levels": {"background": BACKGROUND, "ring": RING, "core_mean": CORE},
            "image": "file value / full scale (255 or 65535) = clip(gain x channel + offset + N(0, %.2f)); gain "
                     "and offset per file (truth files[])" % PIXEL_NOISE,
            "topography": "topo1..4 = scene x (1 + %.2f ramp) + %.2f edge, lit from the left, right, top, bottom: "
                          "ramp -1..1 brighter toward that side, edge = the scene's slope facing it (central "
                          "differences). The four ramps and edges cancel: their mean before gain is the scene"
                          % (TOPO_RAMP, TOPO_EDGE),
            "internal": "the scene, with the %d-row data bar at the bottom (crop_bottom), outside every pad"
                        % images.DATA_BAR_ROWS,
            "check_roi": "a box of (2 half + 1)^2 pixels at the rounded placed pixel, inside the core "
                         "(csv[].careareas[].roi_half_px)"},
        "csv": {}, "files": [], "n_images": 0,
    }
    for wafer in WAFERS:
        df, sites = _rows(rng, wafer)
        rel = "%s/csv/%s.csv" % (FOLDER, wafer["csv"])
        path = os.path.join(out, *rel.split("/"))
        if not os.path.isdir(os.path.dirname(path)):
            os.makedirs(os.path.dirname(path))
        df.to_csv(path, index=False, float_format=FLOAT_FORMAT)
        record(rel, "sem_csv")
        folder_rel = "%s/images/%s/%s" % (FOLDER, wafer["lot"], wafer["wafer"])
        folder = os.path.join(out, *folder_rel.split("/"))
        if not os.path.isdir(folder):
            os.makedirs(folder)
        units = NM_PER_UNIT[wafer["unit"]]
        k = units / wafer["nm_px"]
        size = (wafer["size"], wafer["size"])
        matrix = placement_matrix(k, wafer["turn"], wafer["flip"])
        entry = {"path": rel, "lot": wafer["lot"], "wafer": wafer["wafer"], "unit": wafer["unit"],
                 "shape": wafer["shape"], "image_folder": folder_rel, "nm_per_px": wafer["nm_px"],
                 "image_size": list(size), "bits": wafer["bits"], "tags": wafer["tags"], "n_rows": int(len(df)),
                 "careareas": {}, "sites": {}, "site_shift_px": {str(s): list(v) for s, v in
                                                                  sorted(wafer["site_shift"].items())}}
        own = df["SITE"].groupby(df["CAREAREA"]).unique()
        extents, pitches = [], []
        for ca in CAREAREAS:
            lay = LAYOUTS["LE500" if wafer["shape"] == "shared" else ca]
            extents.append(((lay["cols"] - 1) * lay["pitch_nm"][0], (lay["rows"] - 1) * lay["pitch_nm"][1]))
            pitches.append(lay["pitch_nm"])
            entry["careareas"][ca] = {
                "sites": sorted(int(s) for s in own[ca]), "grid_cols_rows": [lay["cols"], lay["rows"]],
                "pitch_nm": list(lay["pitch_nm"]), "pitch_units": [p / units for p in lay["pitch_nm"]],
                "n_positions_per_site": lay["cols"] * lay["rows"],
                "pad_radius_px": round(pad_radius_px(lay, wafer["nm_px"]), 4),
                "roi_half_px": roi_half(lay, wafer["nm_px"]),
                "placement": {"px_per_unit": k, "turn_deg": wafer["turn"], "flip": wafer["flip"],
                              "matrix": matrix.tolist(), "offset_px": list(wafer["offset"][ca]),
                              "site_centre_px_unshifted": (image_centre(size) + wafer["offset"][ca]).tolist()}}
        entry["scale_candidates"] = scale_candidates(wafer, extents, pitches)
        # what an image shows: per site the scene, then per channel a file
        site_px = {}
        for site in sorted(sites):
            s = sites[site]
            ca = s["carearea"]
            lay = s["layout"]
            centre = site_centre(s["xy"])
            shift = np.array(wafer["site_shift"].get(site, (0, 0)), dtype=float)
            origin = image_centre(size) + np.array(wafer["offset"][ca], dtype=float) + shift
            pts = to_pixels(s["xy"], centre, matrix, origin)
            site_px[site] = pts
            careas = [ca] if wafer["shape"] == "owner" else list(CAREAREAS)
            srcrows = [int(i) for i in np.flatnonzero((df["SITE"] == site).to_numpy() & df["CAREAREA"].isin(careas)
                                                      .to_numpy())]
            entry["sites"][str(site)] = {
                "careareas": careas, "die": s["die"], "centre": centre.tolist(), "shift_px": shift.tolist(),
                "centre_px": origin.tolist(), "n_positions": int(len(pts)),
                # per position (csv row order of the site's first care area): data row (0-based), col, row
                "positions_px": [[r, round(float(p[0]), 4), round(float(p[1]), 4)]
                                 for r, p in zip(srcrows[:len(pts)], pts)]}
            ring_pts = to_pixels(s["ring_xy"], centre, matrix, origin)
            entry["sites"][str(site)]["n_unmeasured_pads"] = int(len(ring_pts))
            scene = _scene(size, np.vstack([pts, ring_pts]), np.concatenate([s["core"], s["ring_core"]]),
                           pad_radius_px(lay, wafer["nm_px"]), matrix)
            for ch, img in _channels(scene).items():
                gain = float(rng.uniform(*GAIN))
                off = float(rng.uniform(*OFFSET))
                raw = gain * img + off + rng.normal(0.0, PIXEL_NOISE, img.shape)
                if ch == "internal":
                    bar = np.ones((images.DATA_BAR_ROWS, size[0]))
                    bar[1:-1, 2:size[0] // 3] = 0.0
                    bar[1:-1, size[0] // 2:size[0] // 2 + 4] = 0.0
                    raw[-images.DATA_BAR_ROWS:, :] = bar
                name = images.image_name(ch, site)
                frel = folder_rel + "/" + name
                tag = _tag_of(wafer, site)
                arr = _quantise(raw, wafer["bits"])
                _save(os.path.join(folder, name), arr, tag, wafer["nm_px"])
                record(frel, "image")
                truth["files"].append({
                    "path": frel, "csv": wafer["csv"], "LOTID": wafer["lot"], "WAFERID": wafer["wafer"],
                    "SITE": int(site), "careareas": careas, "channel": ch, "gain": round(gain, 6),
                    "offset": round(off, 6), "background_level": round(gain * BACKGROUND + off, 6),
                    "ring_level": round(gain * RING + off, 6), "tag": tag,
                    "tag_nm_per_px": wafer["nm_px"] if tag else None, "bits": wafer["bits"], "size": list(size)})
        truth["csv"][wafer["csv"]] = entry
    truth["n_images"] = len(truth["files"])
    truth["scores"] = scores(out, truth)
    return truth


def _load(out, rel, bits):
    with Image.open(os.path.join(out, *rel.split("/"))) as img:
        a = np.asarray(img).astype(np.float64)
    return a / (255.0 if bits == 8 else 65535.0)


def scores(out, truth, n_shuffle=200):
    """The planted correlation, from the files as written: per csv and care area, pooled over its sites, r between
    the check ROI's mean and each feature, under the right placement and the wrong ones; 'internal_norm' with
    each file's background and ring levels taken out ((x - background) / (ring - background): no gain, no
    offset), 'internal_raw' as the file holds it, 'sum_external_raw' the mean of the four Topography files; the
    chance level is the 99th percentile of |r| over shuffles of the check feature among the positions."""
    res = {}
    files = {(f["csv"], f["SITE"], f["channel"]): f for f in truth["files"]}
    for name, entry in truth["csv"].items():
        df = pd.read_csv(os.path.join(out, *entry["path"].split("/")))
        res[name] = {}
        for ca, ce in entry["careareas"].items():
            matrix = np.array(ce["placement"]["matrix"])
            half = ce["roi_half_px"]
            sub = df.loc[df["CAREAREA"] == ca]
            cache = {}
            ways = wrong_placements(matrix, ce["pitch_units"], other_scales(entry))
            got = {p: {"internal_norm": [], "internal_raw": [], "sum_external_raw": []} for p in ways}
            vals = {f: [] for f in FEATURES}
            per_site = {}
            for site in ce["sites"]:
                se = entry["sites"][str(site)]
                rows = sub.loc[sub["SITE"] == site]
                xy = rows[["WAFERXREL", "WAFERYREL"]].to_numpy(dtype=float)
                centre = np.array(se["centre"])
                origin = np.array(se["centre_px"])
                if (site, "i") not in cache:
                    fi = files[(name, site, "internal")]
                    cache[(site, "i")] = (_load(out, fi["path"], entry["bits"]), fi)
                    topo = [_load(out, files[(name, site, ch)]["path"], entry["bits"]) for ch in TOPO_LIGHT]
                    cache[(site, "t")] = sum(topo) / 4.0
                img, fi = cache[(site, "i")]
                for f in FEATURES:
                    vals[f].append(rows[f].to_numpy(dtype=float))
                for pname, (m, step) in ways.items():
                    pts = to_pixels(xy + np.array(step), centre, m, origin)
                    raw = roi_means(img, pts, half)
                    bg, ring = fi["background_level"], fi["ring_level"]
                    got[pname]["internal_raw"].append(raw)
                    got[pname]["internal_norm"].append((raw - bg) / (ring - bg))
                    got[pname]["sum_external_raw"].append(roi_means(cache[(site, "t")], pts, half))
                    if pname == "right":
                        per_site[str(site)] = round(corr(got[pname]["internal_norm"][-1], vals[CHECK][-1]), 4)
            v = {f: np.concatenate(vals[f]) for f in FEATURES}
            out_ca = {"n": int(len(v[CHECK])), "per_site_right_r": per_site}
            for pname, kinds in got.items():
                out_ca[pname] = {kind: {f: round(corr(np.concatenate(a), v[f]), 4) for f in FEATURES}
                                 for kind, a in kinds.items()}
            right = np.concatenate(got["right"]["internal_norm"])
            sh = np.random.RandomState(7)
            null = [abs(corr(right, sh.permutation(v[CHECK]))) for _ in range(n_shuffle)]
            out_ca["chance_p99"] = round(float(np.percentile(null, 99)), 4)
            out_ca["worst_wrong_check"] = max(abs(out_ca[p]["internal_norm"][CHECK]) for p in ways if p != "right")
            res[name][ca] = out_ca
    return res


def owner_table(truth):
    """One line per csv and care area: what the owner should see when the placement is right."""
    lines = []
    for name, e in sorted(truth["csv"].items()):
        for ca, ce in e["careareas"].items():
            p = ce["placement"]
            lines.append({"csv": name, "carearea": ca, "unit": e["unit"], "nm_per_px": e["nm_per_px"],
                          "px_per_unit": p["px_per_unit"], "turn_deg": p["turn_deg"], "flip": p["flip"],
                          "offset_px": p["offset_px"], "sites": ce["sites"], "tags": e["tags"],
                          "site_shift_px": {s: v for s, v in e["site_shift_px"].items()
                                            if int(s) in ce["sites"]}})
    return lines


def make(out, seed=7):
    """The `placed` preset alone: `placed/` and a truth.json whose `placed` key is `write`'s truth."""
    out = os.path.abspath(out)
    if not os.path.isdir(out):
        os.makedirs(out)
    files = {}

    def record(rel, kind):
        files[rel] = kind

    placed = write(out, seed, record)
    placed["owner_table"] = owner_table(placed)
    truth = {"preset": "placed", "seed": seed, "placed": placed, "files": dict(sorted(files.items()))}
    with open(os.path.join(out, "truth.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(truth, fh, indent=1, sort_keys=True)
    with open(os.path.join(out, "truth.json"), encoding="utf-8") as fh:
        return json.load(fh)
