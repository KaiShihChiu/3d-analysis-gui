"""The fixture generator (docs/spec/data-formats.md section 4). Imports nothing of semlab.

Reading order: the geometries (where the positions of a die are), `_wafer` (one wafer's SEM rows and
its TEM truth at every group A position), the TEM file writer, the presets (`_small_like`, `_real`,
`_large`), and `make_fixtures`, which puts it together and checks it with `tools.synth.verify`.
"""
import json
import math
import os

import numpy as np
import pandas as pd

from tools.synth import awkward, images, levels, renamed, verify

PITCH_X, PITCH_Y, DIE_RADIUS = 10.0, 12.0, 45.0
JITTER = 0.005
SHAPE = np.array([0.4, 0.0, -0.5, -1.2, 0.9, 1.6])      # small geometry, row 0 (data-formats.md)
GROUP_A = ["GLR_FSW_L0", "GLR_BSW_L0", "GLR_TCD_L0", "GLR_BCD_L0", "GLR_HGT_L0", "GLR_SWA_L0"]
GROUP_B = ["EDGE_RGH_L1", "EDGE_LWR_L1", "EDGE_LER_L1", "EDGE_CDU_L1"]
GROUP_C = ["OVL_X", "OVL_Y"]
FEATURES = GROUP_A + GROUP_B + GROUP_C
CAREAREAS = ("LE500", "LE1000")
N_TEM_DIES = 12
EXTRA_DIE = (8, 8)              # listed in tem_forward.csv, absent from the SEM csv
MISSING_T3 = (1, 4)             # in tem_forward.csv, these TEM dies of the first wafer lack T3
FLOAT_FORMAT = "%.6g"
PROFILE_DRAWS = 24              # real grid: the best of this many seeded profile draws is kept

PRESETS = {
    "small": {"kind": "small", "lots": 1, "wafers": 2, "repeats": 1, "image_size": 64, "image_bits": 8},
    "medium": {"kind": "small", "lots": 2, "wafers": 3, "repeats": 1, "image_size": 256, "image_bits": 16},
    "real": {"kind": "real", "image_size": 256, "image_bits": 16},
    "large": {"kind": "large", "wafers": 8, "image_size": None, "image_bits": None},
    # one csv per wafer, two numeric care areas, site averages (tools/synth/per_wafer.py; decision D-25)
    "per_wafer": {"kind": "per_wafer", "image_size": None, "image_bits": None},
    # per_wafer with text and code columns, ERR cells, and member grids that differ (D-33; contracts 1.5)
    "per_wafer_edge": {"kind": "per_wafer", "variant": "edge", "image_size": None, "image_bits": None},
    # csv that all say the same lot and wafer, TEM naming its csv three ways (tools/synth/by_dataset.py; D-41..D-46)
    "by_dataset": {"kind": "by_dataset", "image_size": None, "image_bits": None},
    # images that match their csv under a known placement (tools/synth/placed.py; D-50 part D, D-51), alone
    "placed": {"kind": "placed", "image_size": None, "image_bits": None},
    # images whose csv is only approximate (tools/synth/placed_approx.py; D-53, W8-qa-fixture-approx), alone
    "placed_approx": {"kind": "placed_approx", "image_size": None, "image_bits": None},
    # lines between bars, the owner's FSW structure (tools/synth/fsw.py; D-57, W10-qa-fsw-fixture), alone
    "fsw": {"kind": "fsw", "image_size": None, "image_bits": None},
    # the image recipe's fixture (tools/synth/fsw_recipe.py; D-58, W11-qa-recipe-fixture): 8 wafers, TEM, five cases, alone
    "fsw_recipe": {"kind": "fsw_recipe", "image_size": None, "image_bits": None},
    # the same two as 16-bit tiff (W12-qa-16bit, D-60: the owner's images are 16-bit): same seed, csv, TEM and truth points
    "fsw_16bit": {"kind": "fsw", "bits": 16, "image_size": None, "image_bits": None},
    "fsw_recipe_16bit": {"kind": "fsw_recipe", "bits": 16, "image_size": None, "image_bits": None},
    # sample_data: `real` value for value, plus `placed/` (W8-qa-image-fixture), `placed_approx/`
    # (W8-qa-fixture-approx) and `fsw/` (W10-qa-fsw-fixture); the tests read `real`
    "sample": {"kind": "real", "image_size": 256, "image_bits": 16, "placed": True, "placed_approx": True,
               "fsw": True, "fsw_recipe": True},
}


# ---- geometries ---------------------------------------------------------------------------------

def _geometry(name, a, layout):
    """`a`: group A positions as (own row, col, x, y, physical row). Groups B and C follow the name."""
    if name == "small":
        b = [(k, 0, 7.5, 1.0 + 2.0 * k) for k in range(4)]
        c = [(0, 0, 5.0, 9.0)]
        grid_b = [4, 1]
    else:
        b = [(r, k, 0.725 + 0.9 * k, 0.675 + 1.75 * r) for r in range(6) for k in range(10)]
        c = [(0, 0, 4.95, 11.5)]
        grid_b = [6, 10]
    layout = dict(layout, pitch_x=PITCH_X, pitch_y=PITCH_Y)
    return {"name": name, "A": a, "B": b, "C": c, "layout": layout,
            "grids": {"A": [layout["ny"], layout["nx"]], "B": grid_b, "C": [1, 1]}}


def small_geometry():
    a = [(r, c, 1.0 + 0.8 * c, 2.0 + 1.5 * r, r) for r in range(2) for c in range(6)]
    return _geometry("small", a, verify.SMALL_LAYOUT)


def grid_geometry(first_row=0):
    rows = list(range(first_row, 30))
    a = [(i, c, 0.5 + 0.45 * c, 0.5 + 0.35 * r, r) for i, r in enumerate(rows) for c in range(20)]
    return _geometry("grid" if first_row == 0 else "grid_rows_%d_29" % first_row, a,
                     {"x0": 0.5, "dx": 0.45, "nx": 20, "y0": 0.5 + 0.35 * first_row, "dy": 0.35,
                      "ny": len(rows)})


def line_geometry():
    a = [(0, c, 0.01 + 0.015 * c, 5.0, 0) for c in range(600)]
    return _geometry("line", a, {"x0": 0.01, "dx": 0.015, "nx": 600, "y0": 5.0, "dy": 1.0, "ny": 1})


def all_dies():
    """Dies whose centre lies within the radius, in die order (YINDEX, then XINDEX)."""
    found = []
    for yi in range(-6, 7):
        for xi in range(-6, 7):
            if math.hypot(PITCH_X * xi + PITCH_X / 2, PITCH_Y * yi + PITCH_Y / 2) <= DIE_RADIUS:
                found.append((xi, yi))
    return found


def _radius(d):
    return math.hypot(PITCH_X * d[0] + 5.0, PITCH_Y * d[1] + 6.0)


def central_dies(n):
    """The n dies nearest the wafer centre, in die order."""
    ranked = sorted(all_dies(), key=lambda d: (_radius(d), d[1], d[0]))[:n]
    return sorted(ranked, key=lambda d: (d[1], d[0]))


def tem_die_indices(die_list, n=N_TEM_DIES):
    """n dies spread over the radius (evenly spaced in the radius ranking), in die order."""
    ranked = np.argsort([_radius(d) for d in die_list], kind="mergesort")
    picks = ranked[np.round(np.linspace(0, len(die_list) - 1, n)).astype(int)]
    return sorted(int(i) for i in picks)


# ---- one wafer ----------------------------------------------------------------------------------

def _wafer(rng, lot, wafer, die_list, geom, profile=None, repeats=1, die_shift=False, sites="die"):
    """One wafer's SEM rows (canonical columns, -999 for not measured) and its truth arrays.

    `profile`: (physical rows, columns) fixed latent profile of group A, the same in every die; None
    for the small geometry (row 0 is SHAPE, row 1 an independent profile per die). `die_shift`: the
    die-wide TEM offset d carried by GLR_HGT_L0 (decision D-12). `sites`: "die" (one site per die) or
    "multi" (two per die: columns 0..2 of row 0 in one, everything else in the other)."""
    A, B, C = geom["A"], geom["B"], geom["C"]
    nA, nB = len(A), len(B)
    P, D, R, F = nA + nB + len(C), len(die_list), repeats, len(FEATURES)
    xi = np.array([d[0] for d in die_list])
    yi = np.array([d[1] for d in die_list])
    amp = rng.uniform(0.7, 1.3, D)
    # per-wafer and per-die offsets: small enough that GLR_FSW_L0 and GLR_BSW_L0 stay below the 0.98
    # correlation at which the model's pruning would drop one of them (about 0.97 here)
    off = rng.normal(0.0, 0.3) + rng.normal(0.0, 0.5, D)
    shift = rng.normal(0.0, 0.6, D) if die_shift else np.zeros(D)
    if profile is None:
        lat0 = amp[:, None] * SHAPE[None, :] + off[:, None] + rng.normal(0.0, 0.05, (D, 6))
        p1 = rng.normal(0.0, 1.0, (D, 6))                 # row 1: an independent profile per die
        lat_a = np.hstack([lat0, off[:, None] + p1 - p1.mean(axis=1, keepdims=True)])
    else:
        flat = np.array([profile[a[4], a[1]] for a in A])
        lat_a = amp[:, None] * flat[None, :] + off[:, None] + rng.normal(0.0, 0.05, (D, nA))
    rgh = rng.uniform(1.5, 3.5, D)

    V = np.full((R, D, P, F), np.nan)                         # LE500 values
    z = rng.normal(0.0, 1.0, (R, D, nA))
    V[:, :, :nA, 0] = 40.0 + lat_a[None] + rng.normal(0.0, 0.15, (R, D, nA))          # GLR_FSW_L0
    V[:, :, :nA, 1] = 38.0 + 0.6 * lat_a[None] + rng.normal(0.0, 0.15, (R, D, nA))    # GLR_BSW_L0
    V[:, :, :nA, 2] = 30.0 + rng.normal(0.0, 0.8, (R, D, nA))                         # noise
    V[:, :, :nA, 3] = 32.0 + rng.normal(0.0, 0.8, (R, D, nA))                         # noise
    V[:, :, :nA, 4] = 60.0 + z + 0.5 * shift[None, :, None]                           # HGT and SWA
    V[:, :, :nA, 5] = 88.0 + 0.99 * z + math.sqrt(1 - 0.99 ** 2) * rng.normal(0.0, 1.0, (R, D, nA))
    V[:, :, nA:nA + nB, 6] = rgh[None, :, None] + rng.normal(0.0, 0.1, (R, D, nB))
    V[:, :, nA:nA + nB, 7] = 3.0 + rng.normal(0.0, 0.3, (R, D, nB))
    V[:, :, nA:nA + nB, 8] = 2.0 + rng.normal(0.0, 0.2, (R, D, nB))
    V[:, :, nA:nA + nB, 9] = 1.0 + rng.normal(0.0, 0.1, (R, D, nB))
    V[:, :, P - 1, 10] = rng.normal(0.0, 2.0, (R, D))
    V[:, :, P - 1, 11] = rng.normal(0.0, 2.0, (R, D))
    V1000 = V[:, :, :nA + nB, :] * 1.03 + rng.normal(0.0, 0.05, (R, D, nA + nB, F))  # groups A, B only
    tem = (20.0 + 3.0 * (V[0, :, :nA, 0] - 40.0) - 2.0 * (V[0, :, :nA, 1] - 38.0)
           + rng.normal(0.0, 0.3, (D, nA)) + 0.75 * shift[:, None])

    # rows: every (repeat, die, position) in LE500, groups A and B also in LE1000;
    # file order: die, position, repeat, care area
    r5, d5, p5 = [a.ravel() for a in np.meshgrid(np.arange(R), np.arange(D), np.arange(P), indexing="ij")]
    r1, d1, p1 = [a.ravel() for a in np.meshgrid(np.arange(R), np.arange(D), np.arange(nA + nB), indexing="ij")]
    rr, dd, pp = np.concatenate([r5, r1]), np.concatenate([d5, d1]), np.concatenate([p5, p1])
    ca = np.concatenate([np.zeros(len(r5), int), np.ones(len(r1), int)])
    vals = np.concatenate([V[r5, d5, p5, :], V1000[r1, d1, p1, :]])
    order = np.lexsort((ca, rr, pp, dd))
    rr, dd, pp, ca, vals = rr[order], dd[order], pp[order], ca[order], vals[order]

    pos = A + B + C
    px = np.array([p[2] for p in pos])
    py = np.array([p[3] for p in pos])
    jit = rng.uniform(-JITTER, JITTER, (len(dd), 2))
    x = PITCH_X * xi[dd] + px[pp] + jit[:, 0]
    y = PITCH_Y * yi[dd] + py[pp] + jit[:, 1]
    if sites == "multi":
        first = np.array([(i < nA and A[i][0] == 0 and A[i][1] <= 2) for i in range(P)])
        site = 2 * dd + np.where(first[pp], 1, 2)
    else:
        site = dd + 1
    df = pd.DataFrame({
        "LOTID": lot, "WAFERID": wafer, "SITE": site, "XINDEX": xi[dd], "YINDEX": yi[dd],
        "RELATIVEID": pp + 1, "CAREAREA": np.array(CAREAREAS)[ca],
        "WAFERXREL": x, "WAFERYREL": y, "WAFERRADIUS": np.hypot(x, y),
    })
    feats = pd.DataFrame(np.where(np.isnan(vals), -999.0, vals), columns=FEATURES)
    df = pd.concat([df, feats], axis=1)
    info = {"lat_mean": lat_a.mean(axis=1), "rgh": rgh, "tem": tem, "dies": die_list, "lot": lot,
            "wafer": wafer, "geom": geom}
    return df, info


# ---- TEM files ----------------------------------------------------------------------------------

def _label(x, y, style):
    return {"comma": "%d,%d" % (x, y), "xy": "X%dY%d" % (x, y), "paren": "(%d,%d)" % (x, y)}[style]


class TemWriter(object):
    """Writes TEM files and records, per file, its truth entry (counts, expected spec, its SEM file)."""

    def __init__(self, out, record):
        self.out, self.record, self.entries = out, record, {}

    def write(self, name, rows, structures, expected, sem, cells, die_style="comma", lot_cols=True,
              layout="wide", folder="tem", default=("", "")):
        """`rows`: list of (lot, wafer, (xi, yi), values). `cells[i]`: True when structure i has a SEM
        position under the expected alignment (False for an invented value)."""
        rel = "%s/%s.csv" % (folder, name)
        path = os.path.join(self.out, rel)
        if not os.path.isdir(os.path.dirname(path)):
            os.makedirs(os.path.dirname(path))
        if layout == "long":
            data = [[lot, wafer, _label(d[0], d[1], die_style), structures[j], round(float(v[j]), 3)]
                    for lot, wafer, d, v in rows for j in range(len(structures)) if np.isfinite(v[j])]
            pd.DataFrame(data, columns=["lot", "wafer", "die", "structure", "value"]).to_csv(path, index=False)
        else:
            head = ["LOTID", "WAFERID"] if lot_cols else []
            data = [([lot, wafer] if lot_cols else []) + [_label(d[0], d[1], die_style)] + list(np.round(v, 3))
                    for lot, wafer, d, v in rows]
            pd.DataFrame(data, columns=head + ["die"] + list(structures)).to_csv(path, index=False, na_rep="")
        self.record(rel, "tem_csv")
        n_values = sum(int(np.isfinite(v).sum()) for _, _, _, v in rows)
        sem_dies = sem["dies"]
        n_with = sum(int(np.isfinite(v[j]) and cells[j]) for lot, wafer, d, v in rows
                     if (lot, wafer) + tuple(d) in sem_dies for j in range(len(structures)))
        self.entries[name] = {
            "path": rel, "layout": layout, "structures": list(structures), "die_style": die_style,
            "has_lot_wafer": lot_cols, "default_lot": default[0], "default_wafer": default[1],
            "expected": expected, "sem": sem["rel"], "n_values": n_values,
            "n_dies": len({(lot, wafer) + tuple(d) for lot, wafer, d, _ in rows}),
            "n_wafers": len({(lot, wafer) for lot, wafer, _, _ in rows}), "n_structures": len(structures),
            "model_rows": n_values, "model_rows_with_sem": n_with,
        }
        return self.entries[name]


def _spec(axis="row", index=0, reverse=False, offset=0, kind="series"):
    return {"kind": kind, "axis": axis, "index": index, "reverse": reverse, "offset": offset}


def _names(n):
    return ["T%d" % (i + 1) for i in range(n)]


def _cell_index(geom):
    """(own row, col) -> index into the wafer's group A arrays."""
    return {(a[0], a[1]): i for i, a in enumerate(geom["A"])}


def _tem_rows(wafers, cells, picks=None, own=False):
    """Rows (lot, wafer, die, values) of the TEM at the given group A cells (own grid indices) for the
    dies `picks(info)` of each wafer (default: its 12 TEM dies)."""
    rows = []
    for info in wafers:
        idx = _cell_index(info["geom"])
        dies = picks(info) if picks else tem_die_indices(info["dies"])
        cols = [idx[c] for c in cells]
        for d in dies:
            rows.append((info["lot"], info["wafer"], info["dies"][d], info["tem"][d, cols].copy()))
    return rows


# ---- writing SEM ---------------------------------------------------------------------------------

def _write_sem(out, rel, frames, geom, record):
    df = pd.concat(frames, ignore_index=True) if len(frames) > 1 else frames[0]
    path = os.path.join(out, rel)
    if not os.path.isdir(os.path.dirname(path)):
        os.makedirs(os.path.dirname(path))
    df.to_csv(path, index=False, float_format=FLOAT_FORMAT)
    record(rel, "sem_csv")
    dies = set(zip(df["LOTID"], df["WAFERID"], df["XINDEX"].astype(int), df["YINDEX"].astype(int)))
    entry = {
        "n_rows": int(len(df)), "wafers": [list(w) for w in df[["LOTID", "WAFERID"]].drop_duplicates().values],
        "n_dies": len(dies), "n_sites": int(len(df[["LOTID", "WAFERID", "SITE"]].drop_duplicates())),
        "careareas": sorted(CAREAREAS), "features": FEATURES, "geometry": geom["name"],
        "layout": geom["layout"], "grids": geom["grids"],
        "valid_counts": {f: int((df[f] != -999.0).sum()) for f in FEATURES},
        "valid_counts_le500": {f: int(((df[f] != -999.0) & (df["CAREAREA"] == "LE500")).sum())
                               for f in FEATURES},
    }
    return df, entry, {"rel": rel, "dies": {(a, b, int(c), int(d)) for a, b, c, d in dies}}


# ---- profiles of the 600-position layouts ---------------------------------------------------------

def _grid_windows():
    """The real preset's grid TEM windows: (name, first own row of the csv, cells, expected spec)."""
    return [
        ("grid_row", 0, [(7, c) for c in range(2, 18)], _spec("row", 7, False, 2)),
        ("grid_col", 0, [(r, 11) for r in range(3, 27)], _spec("col", 11, False, 3)),
        ("grid_row_full", 0, [(7, c) for c in range(20)], _spec("row", 7, False, 0)),
        ("grid_row_lot03", 2, [(5, c) for c in range(2, 18)], _spec("row", 5, False, 2)),
    ]


def noiseless_worst(profile, windows):
    """Per window: (true alignment ranks first, worst wrong candidate's r2) on the bare profile."""
    out = {}
    key = ("L", "W", 0, 0)
    for name, first_row, cells, exp in windows:
        grid = profile[first_row:]
        t = np.array([grid[r, c] for r, c in cells])
        cands = verify.candidates({key: grid}, {key: t})
        wrong = [c["r2"] for c in cands if not verify.same_spec(c["spec"], exp)]
        out[name] = [bool(verify.same_spec(cands[0]["spec"], exp)), round(max(wrong), 4)]
    return out


def grid_profile(seed):
    """The 30 x 20 profile: of PROFILE_DRAWS seeded draws, the one whose worst wrong window (over the
    real preset's TEM windows, without noise) scores lowest."""
    best = None
    for k in range(PROFILE_DRAWS):
        p = np.random.RandomState([seed, 101, k]).normal(0.0, 1.0, (30, 20))
        w = noiseless_worst(p, _grid_windows())
        score = max(v[1] for v in w.values()) + (0.0 if all(v[0] for v in w.values()) else 9.0)
        if best is None or score < best[0]:
            best = (score, k, p, w)
    return best[2], {"draw": best[1], "of": PROFILE_DRAWS, "worst_wrong_noiseless": best[3]}


def line_profile(seed):
    p = np.random.RandomState([seed, 202]).normal(0.0, 1.0, (1, 600))
    w = noiseless_worst(p, [("line_part", 0, [(0, c) for c in range(200, 280)], _spec("row", 0, False, 200))])
    return p, {"worst_wrong_noiseless": w}


def small_profile_check():
    key = ("L", "W", 0, 0)
    out = {}
    for name, t, exp in (("forward", SHAPE, _spec()), ("short", SHAPE[1:5], _spec(offset=1))):
        cands = verify.candidates({key: SHAPE[None, :]}, {key: np.asarray(t)})
        out[name] = round(max(c["r2"] for c in cands if not verify.same_spec(c["spec"], exp)), 4)
    return {"worst_wrong_noiseless": out}


# ---- presets --------------------------------------------------------------------------------------

def _small_like(out, cfg, rng, record):
    geom = small_geometry()
    die_list = all_dies()
    lots = ["LOT%02d" % (i + 1) for i in range(cfg["lots"])]
    wafer_ids = ["W%02d" % (j + 1) for j in range(cfg["wafers"])]
    wafers, sem_files, sems = [], {}, {}
    for lot in lots:
        frames = []
        for w in wafer_ids:
            df, info = _wafer(rng, lot, w, die_list, geom)
            frames.append(df)
            wafers.append(info)
        rel = "sem/%s.csv" % lot
        _, sem_files[rel], sems[lot] = _write_sem(out, rel, frames, geom, record)
    sem_all = {"rel": "sem/*.csv", "dies": set().union(*[s["dies"] for s in sems.values()])}
    tw = TemWriter(out, record)
    rows = _tem_rows(wafers, [(0, c) for c in range(6)])
    for k in MISSING_T3:
        rows[k][3][2] = np.nan
    rows.append((wafers[0]["lot"], wafers[0]["wafer"], EXTRA_DIE, 20.0 + rng.normal(0.0, 2.0, 6)))
    invented = np.array([np.nanmean(v) for _, _, _, v in rows])[:, None] + rng.normal(0.0, 1.5, (len(rows), 2))
    T = _names(8)
    six = [True] * 6
    tw.write("tem_forward", rows, T[:6], _spec(), sem_all, six)
    tw.write("tem_reversed", [(a, b, d, v[::-1]) for a, b, d, v in rows], T[:6], _spec(reverse=True), sem_all, six)
    tw.write("tem_short", [(a, b, d, v[1:5]) for a, b, d, v in rows], T[:4], _spec(offset=1), sem_all, six[:4])
    tw.write("tem_long", [(a, b, d, np.concatenate([[invented[i, 0]], v, [invented[i, 1]]]))
                          for i, (a, b, d, v) in enumerate(rows)], T[:8], _spec(offset=-1), sem_all,
             [False] + six + [False])
    tw.write("tem_long_format", rows, T[:6], _spec(), sem_all, six, layout="long")
    tw.write("tem_per_die", [(a, b, d, np.array([np.nanmean(v)])) for a, b, d, v in rows], ["TEM"],
             _spec(kind="die"), sem_all, [True], die_style="xy")
    first = _tem_rows(wafers[:1], [(0, c) for c in range(6)])
    tw.write("tem_nolot", first, T[:6], _spec(), sem_all, six, die_style="paren", lot_cols=False,
             default=(wafers[0]["lot"], wafers[0]["wafer"]))
    checks = [(name, None) for name in tw.entries]
    image_sets = [(info, tem_die_indices(info["dies"])) for info in wafers]
    project = None
    return {"wafers": wafers, "sem_files": sem_files, "tem": tw.entries, "checks": checks, "geom": {"small": geom},
            "image_sets": image_sets, "project": project, "profile_check": small_profile_check(),
            "dies": die_list}


# The real preset is one csv per wafer (the owner, 2026-12-16; decision D-45): the csv is named by its
# wafer and holds that lot and wafer only. (folder, csv stem, lot, wafer, geometry, the csv of the shape
# before W6 that held these rows). The wafers are drawn in the order of before, so every value is the same
# as in the csv of before; only the line's lot changed (it said LOT01 W01/W02, the grid's ids). The line
# csv (another layout under the same feature names) live in `line/`, so that `sem/` is one product: a
# collection of the line with the grid reads one position grid of both (31 x 2) and finds no alignment.
REAL_CSV = [
    ("sem", "LOT01_W01", "LOT01", "W01", "full", "LOT01_grid"),
    ("sem", "LOT01_W02", "LOT01", "W02", "full", "LOT01_grid"),
    ("sem", "LOT02_W01", "LOT02", "W01", "full", "LOT02_grid"),
    ("sem", "LOT02_W02", "LOT02", "W02", "full", "LOT02_grid"),
    ("sem", "LOT03_W01", "LOT03", "W01", "fewer", "LOT03_fewer_rows"),
    ("line", "LOT04_W01", "LOT04", "W01", "line", "LOT01_line"),
    ("line", "LOT04_W02", "LOT04", "W02", "line", "LOT01_line"),
]
FORMER_LINE_LOT = "LOT01"
# the TEM written with a Dataset column, and one TEM file per csv (D-42, D-46): the csv with grid_row's cells
BY_CSV = ["LOT01_W01", "LOT01_W02", "LOT02_W01", "LOT02_W02"]
DATASET_COLUMN = "Dataset"


def _join_sems(sems, rels):
    """One TEM file's SEM side over several csv: rel is the list (a single csv stays a string)."""
    rels = list(rels)
    return {"rel": rels[0] if len(rels) == 1 else rels, "dies": set().union(*[sems[r]["dies"] for r in rels])}


def sem_rels(sem, all_rels):
    """The csv a TEM entry's `sem` names: "sem/*.csv" (every csv), a list of csv, or one csv."""
    if sem == "sem/*.csv":
        return sorted(all_rels)
    return list(sem) if isinstance(sem, (list, tuple)) else [sem]


def _real(out, cfg, rng, record, seed):
    die_list = central_dies(25)
    gp, gp_check = grid_profile(seed)
    lp, lp_check = line_profile(seed)
    g_full, g_fewer, g_line = grid_geometry(0), grid_geometry(2), line_geometry()
    geoms = {"full": (g_full, gp), "fewer": (g_fewer, gp), "line": (g_line, lp)}
    sem_files, sems, by_file, former = {}, {}, {}, {}

    for folder, stem, lot, wafer, gkey, old in REAL_CSV:
        geom, profile = geoms[gkey]
        rel = "%s/%s.csv" % (folder, stem)
        df, info = _wafer(rng, lot, wafer, die_list, geom, profile=profile, die_shift=True)
        _, sem_files[rel], sems[rel] = _write_sem(out, rel, [df], geom, record)
        sem_files[rel]["name"] = stem
        sem_files[rel]["former_csv"] = old
        by_file[rel] = [info]
        former.setdefault(old, []).append(rel)

    def infos(old):
        return [i for r in former[old] for i in by_file[r]]

    tw = TemWriter(out, record)
    grid, lot02, lot03, line = infos("LOT01_grid"), infos("LOT02_grid"), infos("LOT03_fewer_rows"), infos("LOT01_line")
    s_grid, s_02, s_03, s_line = [_join_sems(sems, former[o]) for o in
                                  ("LOT01_grid", "LOT02_grid", "LOT03_fewer_rows", "LOT01_line")]
    row7_16 = [(7, c) for c in range(2, 18)]
    row7 = [(7, c) for c in range(20)]
    r = _tem_rows(grid, row7_16)
    tw.write("grid_row", r, _names(16), _spec("row", 7, False, 2), s_grid, [True] * 16)
    tw.write("grid_row_reversed", [(a, b, d, v[::-1]) for a, b, d, v in r], _names(16),
             _spec("row", 7, True, 2), s_grid, [True] * 16)
    tw.write("grid_col", _tem_rows(grid, [(rr, 11) for rr in range(3, 27)]), _names(24),
             _spec("col", 11, False, 3), s_grid, [True] * 24)
    full = _tem_rows(grid, row7)
    inv = rng.normal(0.0, 1.5, (len(full), 4))
    tw.write("grid_long", [(a, b, d, np.concatenate([np.nanmean(v) + inv[i, :2], v, np.nanmean(v) + inv[i, 2:]]))
                           for i, (a, b, d, v) in enumerate(full)], _names(24), _spec("row", 7, False, -2),
             s_grid, [False, False] + [True] * 20 + [False, False])
    tw.write("grid_row_2dies", _tem_rows(grid, row7, picks=lambda info: tem_die_indices(info["dies"])[:1]),
             _names(20), _spec("row", 7, False, 0), s_grid, [True] * 20)
    tw.write("grid_row_full", full, _names(20), _spec("row", 7, False, 0), s_grid, [True] * 20)
    tw.write("line_part", _tem_rows(line, [(0, c) for c in range(200, 280)]), _names(80),
             _spec("row", 0, False, 200), s_line, [True] * 80)
    tw.write("line_full", _tem_rows(line, [(0, c) for c in range(600)], picks=lambda info: range(len(die_list))),
             _names(600), _spec("row", 0, False, 0), s_line, [True] * 600)
    every = _tem_rows(grid, row7, picks=lambda info: range(len(die_list)))
    tw.write("per_die", [(a, b, d, np.array([np.mean(v)])) for a, b, d, v in every], ["TEM"],
             _spec(kind="die"), s_grid, [True])
    tw.write("grid_row_lot02", _tem_rows(lot02, row7_16), _names(16), _spec("row", 7, False, 2), s_02, [True] * 16)
    tw.write("grid_row_lot03", _tem_rows(lot03, [(5, c) for c in range(2, 18)]), _names(16),
             _spec("row", 5, False, 2), s_03, [True] * 16)

    # the TEM that names its csv (no rng draw here: the images after it stay the same)
    by_csv_rows = {}
    for stem in BY_CSV:
        rel = "sem/%s.csv" % stem
        by_csv_rows[stem] = _tem_rows(by_file[rel], row7_16)
    s_by = _join_sems(sems, ["sem/%s.csv" % s for s in BY_CSV])
    lot_wafer_of = {stem: [lot, wafer] for _, stem, lot, wafer, _, _ in REAL_CSV}
    _write_dataset_tem(tw, "grid_row_by_csv", by_csv_rows, _names(16), _spec("row", 7, False, 2), s_by,
                       lot_wafer_of)
    for k, stem in enumerate(BY_CSV):
        rel = "sem/%s.csv" % stem
        lot, wafer = lot_wafer_of[stem]
        e = tw.write("per_csv/%s_tem" % stem, by_csv_rows[stem], _names(16), _spec("row", 7, False, 2),
                     _join_sems(sems, [rel]), [True] * 16, die_style=("comma", "paren", "xy")[k % 3],
                     lot_cols=False, default=(lot, wafer))
        e["default_dataset"] = stem
        e["csv"] = stem
        e["note"] = "die and T columns only: assigned to its csv (D-46, Assign to csv... or the dialog's csv)"

    project_spec = _spec("row", 7, False, 2)
    project = {"group_a": {"from": "tem/grid_row.csv", "sem": former["LOT01_grid"], "spec": project_spec,
                           "features": GROUP_A}}
    tem_of_former = {"LOT01_grid": ("grid_row", True), "LOT02_grid": ("grid_row_lot02", True),
                     "LOT03_fewer_rows": ("grid_row_lot03", True), "LOT01_line": ("line_part", False)}
    inherit = {rel: tem_of_former[old] for old, rels in former.items() for rel in rels}
    checks = [(name, None) for name in tw.entries]
    image_sets = [(info, list(range(len(die_list)))) for info in grid]
    return {"wafers": grid, "sem_files": sem_files, "tem": tw.entries, "checks": checks,
            "geom": {"grid": g_full, g_fewer["name"]: g_fewer, "line": g_line}, "image_sets": image_sets,
            "project": project, "inherit": inherit, "dies": die_list,
            "profile_check": {"grid": gp_check, "line": lp_check},
            "former": {old: {"files": rels, "tem": tem_of_former[old][0], "has_tem": tem_of_former[old][1]}
                       for old, rels in former.items()}}


def _write_dataset_tem(tw, name, rows_by_csv, structures, expected, sem, lot_wafer_of):
    """tem/<name>.csv: a Dataset column naming the csv of each row (D-42), the die and the T columns; no lot
    or wafer column, so only the csv name says where a row belongs."""
    rel = "tem/%s.csv" % name
    path = os.path.join(tw.out, rel)
    data = [[stem, _label(d[0], d[1], "comma")] + list(np.round(v, 3))
            for stem in sorted(rows_by_csv) for _, _, d, v in rows_by_csv[stem]]
    pd.DataFrame(data, columns=[DATASET_COLUMN, "die"] + list(structures)).to_csv(path, index=False, na_rep="")
    tw.record(rel, "tem_csv")
    n_values = sum(int(np.isfinite(v).sum()) for rows in rows_by_csv.values() for _, _, _, v in rows)
    tw.entries[name] = {
        "path": rel, "layout": "wide", "structures": list(structures), "die_style": "comma",
        "has_lot_wafer": False, "default_lot": "", "default_wafer": "",
        "dataset_column": DATASET_COLUMN, "dataset_of": {s: lot_wafer_of[s] for s in rows_by_csv},
        "expected": expected, "sem": sem["rel"], "n_values": n_values,
        "n_dies": sum(len(r) for r in rows_by_csv.values()), "n_wafers": len(rows_by_csv),
        "n_structures": len(structures), "model_rows": n_values, "model_rows_with_sem": n_values,
        "matched_dies_by_csv": {s: len(r) for s, r in sorted(rows_by_csv.items())},
        "note": "the csv of each row is named in the Dataset column (exact csv names, no lot or wafer column): "
                "every row is matched to its csv with no question (D-42)",
    }
    return tw.entries[name]


def _large(out, cfg, rng, record, seed):
    die_list = central_dies(25)
    gp, gp_check = grid_profile(seed)
    geom = grid_geometry(0)
    frames, infos = [], []
    for j in range(cfg["wafers"]):
        df, info = _wafer(rng, "LOT01", "W%02d" % (j + 1), die_list, geom, profile=gp, die_shift=True)
        frames.append(df)
        infos.append(info)
    sem_files = {}
    _, sem_files["sem/LOT01_grid.csv"], s = _write_sem(out, "sem/LOT01_grid.csv", frames, geom, record)
    tw = TemWriter(out, record)
    tw.write("grid_row", _tem_rows(infos, [(7, c) for c in range(2, 18)]), _names(16),
             _spec("row", 7, False, 2), s, [True] * 16)
    return {"wafers": infos, "sem_files": sem_files, "tem": tw.entries, "checks": [], "geom": {"grid": geom},
            "image_sets": [], "project": None, "dies": die_list, "profile_check": {"grid": gp_check}}


# ---- the whole tree -------------------------------------------------------------------------------

def _images(out, cfg, rng, image_sets, record):
    truth = {"n_images": 0, "size": cfg["image_size"], "bits": cfg["image_bits"],
             "data_bar_rows": images.DATA_BAR_ROWS, "folders": {}, "files": []}
    if not cfg["image_size"]:
        return truth
    for info, die_idx in image_sets:
        rel_folder = "images/%s/%s" % (info["lot"], info["wafer"])
        sites = [(d + 1, float(info["lat_mean"][d]), float(info["rgh"][d])) for d in die_idx]
        written = images.write_site_images(os.path.join(out, rel_folder), rng, sites, cfg["image_size"],
                                           cfg["image_bits"])
        truth["folders"][rel_folder] = [info["lot"], info["wafer"]]
        for name, channel, site in written:
            rel = rel_folder + "/" + name
            record(rel, "image")
            d = info["dies"][site - 1]
            truth["files"].append({"path": rel, "LOTID": info["lot"], "WAFERID": info["wafer"], "SITE": site,
                                   "channel": channel, "XINDEX": d[0], "YINDEX": d[1]})
    truth["n_images"] = len(truth["files"])
    return truth


def _multi_site(out, rng, record):
    """awkward/multi_site.csv: one wafer of the small geometry with two sites per die, and its TEM."""
    geom = small_geometry()
    df, info = _wafer(rng, "LOT09", "W02", all_dies(), geom, sites="multi")
    rel = "awkward/multi_site.csv"
    df.to_csv(os.path.join(out, rel), index=False, float_format=FLOAT_FORMAT)
    record(rel, "sem_csv")
    tw = TemWriter(out, record)
    rows = _tem_rows([info], [(0, c) for c in range(6)])
    sem = {"rel": rel, "dies": {("LOT09", "W02") + tuple(d) for d in info["dies"]}}
    e = tw.write("tem_multi_site", rows, _names(6), _spec(), sem, [True] * 6, folder="awkward")
    return df, {"path": rel, "n_rows": int(len(df)), "sites_per_die": 2, "tem": e,
                "n_lodo_groups": len(rows), "n_lofo_groups": 2 * len(rows),
                "note": "columns 0..2 of group A row 0 in one site, everything else in the other, so the "
                        "TEM rows of a die fall in two sites"}


TWO_WAFERS = ("LOT08", ("W01", "W02"))


def _two_wafers(out, rng, record):
    """awkward/two_wafers.csv: the shape of before W6, one csv holding two wafers (small geometry, LOT08 W01
    and W02), and its TEM awkward/two_wafers_tem.csv by lot and wafer. Under the default (one csv is one
    wafer, D-45) the csv is never one wafer: each of its ids is a wafer named `two_wafers:W01`, `:W02`."""
    geom = small_geometry()
    lot, wafer_ids = TWO_WAFERS
    frames, infos = [], []
    for w in wafer_ids:
        df, info = _wafer(rng, lot, w, all_dies(), geom)
        frames.append(df)
        infos.append(info)
    df = pd.concat(frames, ignore_index=True)
    rel = "awkward/two_wafers.csv"
    df.to_csv(os.path.join(out, rel), index=False, float_format=FLOAT_FORMAT)
    record(rel, "sem_csv")
    tw = TemWriter(out, record)
    rows = _tem_rows(infos, [(0, c) for c in range(6)])
    sem = {"rel": rel, "dies": {(lot, w) + tuple(d) for w in wafer_ids for d in all_dies()}}
    e = tw.write("two_wafers_tem", rows, _names(6), _spec(), sem, [True] * 6, folder="awkward")
    stem = "two_wafers"
    return df, {
        "path": rel, "n_rows": int(len(df)), "wafers": [[lot, w] for w in wafer_ids],
        "n_dies_per_wafer": len(all_dies()), "n_dies": len(all_dies()) * len(wafer_ids),
        "wafer_names": ["%s:%s" % (stem, w) for w in wafer_ids],
        "tem": e, "n_tem_dies": len(rows),
        "tem_dies_by_wafer": {"%s:%s" % (stem, w): sum(1 for r in rows if r[1] == w) for w in wafer_ids},
        "note": "the shape of before W6 (the former real preset's LOT01_grid): one csv, two wafers. Under the "
                "default wafer rule (D-45) it gives the wafers two_wafers:W01 and two_wafers:W02, never one; "
                "its TEM names lot LOT08 and wafers W01/W02, held by this csv alone, so the TEM is matched "
                "to both. Under Lot + Wafer id the wafers are LOT08/W01 and LOT08/W02."}


def make_fixtures(out, preset="small", seed=7):
    if preset not in PRESETS:
        raise ValueError("preset must be one of %s" % ", ".join(sorted(PRESETS)))
    cfg = PRESETS[preset]
    if cfg["kind"] == "per_wafer":
        from tools.synth import per_wafer
        return per_wafer.make(out, seed=seed, variant=cfg.get("variant"))
    if cfg["kind"] == "by_dataset":
        from tools.synth import by_dataset
        return by_dataset.make(out, seed=seed)
    if cfg["kind"] == "placed":
        from tools.synth import placed
        return placed.make(out, seed=seed)
    if cfg["kind"] == "placed_approx":
        from tools.synth import placed_approx
        return placed_approx.make(out, seed=seed)
    if cfg["kind"] == "fsw":
        from tools.synth import fsw
        return fsw.make(out, seed=seed, bits=cfg.get("bits", 8))
    if cfg["kind"] == "fsw_recipe":
        from tools.synth import fsw_recipe
        return fsw_recipe.make(out, seed=seed, bits=cfg.get("bits", 8))
    rng = np.random.RandomState(seed)
    out = os.path.abspath(out)
    for sub in ("sem", "tem", "images", "awkward") + (("line",) if cfg["kind"] == "real" else ()):
        p = os.path.join(out, sub)
        if not os.path.isdir(p):
            os.makedirs(p)
    files = {}

    def record(rel, kind):
        files[rel] = kind

    if cfg["kind"] == "small":
        built = _small_like(out, cfg, rng, record)
    elif cfg["kind"] == "real":
        built = _real(out, cfg, rng, record, seed)
    else:
        built = _large(out, cfg, rng, record, seed)

    # the independent check of every TEM file against the SEM file it pairs with
    sem_frames, cells_cache = {}, {}

    def cells_for(sem):
        rels = tuple(sem_rels(sem, built["sem_files"]))
        if rels not in cells_cache:
            sem_frames[rels] = verify.read_sem([os.path.join(out, r) for r in rels])
            layout = built["sem_files"][rels[0]]["layout"]
            cells_cache[rels] = (verify.group_a_cells(sem_frames[rels], "GLR_FSW_L0", "LE500", layout), layout)
        return cells_cache[rels]

    def tem_of(entry):
        return verify.read_tem(os.path.join(out, entry["path"]), entry, entry["default_lot"], entry["default_wafer"])

    for name, entry in built["tem"].items():
        cells, _ = cells_for(entry["sem"])
        entry["check"] = verify.check_tem(cells, tem_of(entry), entry["expected"])
        # per csv: the dies of the file that fall in it (one csv is one wafer, D-45)
        keys = set(tem_of(entry))
        entry["matched_dies_by_csv"] = {
            built["sem_files"][r].get("name", r): sum(1 for k in keys if k in cells_for(r)[0])
            for r in sem_rels(entry["sem"], built["sem_files"])}

    project = built.get("project")
    if project:
        spec = project["group_a"]["spec"]

        def inherit_of(rels, tem_name, has):
            e = built["tem"][tem_name]
            cells, _ = cells_for(rels)
            grids = built["sem_files"][sem_rels(rels, built["sem_files"])[0]]["grids"]
            fits = spec["index"] < grids["A"][0 if spec["axis"] == "row" else 1]
            return {"inherits": bool(has and fits), "inherit_tem": "tem/%s.csv" % tem_name,
                    "inherited_series_exists": bool(fits),
                    "inherited_r2": verify.spec_r2(cells, tem_of(e), spec) if fits else None,
                    "own_best": e["check"]["best_spec"], "own_best_r2": e["check"]["best_r2"]}

        for sem_rel, (tem_name, has) in built["inherit"].items():
            built["sem_files"][sem_rel].update(inherit_of(sem_rel, tem_name, has))
        for old, f in built.get("former", {}).items():
            f.update(inherit_of(f["files"], f["tem"], f["has_tem"]))
        lv = built["tem"]["grid_row_full"]
        sem = sem_frames[tuple(sem_rels(lv["sem"], built["sem_files"]))]
        tem = verify.read_tem(os.path.join(out, lv["path"]), lv)
        cells = levels.four_cells(sem, tem, lv["expected"],
                                  built["sem_files"][sem_rels(lv["sem"], built["sem_files"])[0]]["layout"],
                                  FEATURES, GROUP_A)
        lv["levels"] = {k: [round(cells[k] - 0.05, 4), round(cells[k] + 0.05, 4)]
                        for k in ("str_str", "str_die", "die_die", "die_str")}
        lv["levels_measured"] = cells

    image_truth = _images(out, cfg, rng, built["image_sets"], record)
    if "former" in built:
        image_truth["csv_of_folder"] = {f: "%s_%s" % tuple(lw) for f, lw in image_truth["folders"].items()}
    aw_rng = np.random.RandomState([seed, 303])
    aw_df, _ = _wafer(aw_rng, "LOT09", "W01", all_dies(), small_geometry())
    awkward_truth = awkward.write_awkward(out, aw_df, FEATURES, record)
    ms_df, awkward_truth["multi_site"] = _multi_site(out, aw_rng, record)
    tw_df, awkward_truth["two_wafers"] = _two_wafers(out, aw_rng, record)      # after multi_site: no draw moved
    renamed_truth = renamed.write_renamed(out, aw_df, FEATURES, record)
    renamed_truth["images"] = renamed.write_renamed_images(out, image_truth, record)
    for df_, e_ in ((ms_df, awkward_truth["multi_site"]["tem"]), (tw_df, awkward_truth["two_wafers"]["tem"])):
        e_["check"] = verify.check_tem(verify.group_a_cells(df_, "GLR_FSW_L0", "LE500", verify.SMALL_LAYOUT),
                                       verify.read_tem(os.path.join(out, e_["path"]), e_), e_["expected"])
    placed_truth = None
    if cfg.get("placed"):     # its own random stream, after every other file: nothing of `real` moves
        from tools.synth import placed
        placed_truth = placed.write(out, seed, record)
        placed_truth["owner_table"] = placed.owner_table(placed_truth)
    approx_truth = None
    if cfg.get("placed_approx"):     # its own streams (one per wafer), after placed/: nothing before it moves
        from tools.synth import placed_approx
        approx_truth = placed_approx.write(out, seed, record)
    fsw_truth = None
    if cfg.get("fsw"):     # its own streams (one per site), after placed_approx/: nothing before it moves
        from tools.synth import fsw
        fsw_truth = fsw.write(out, seed, record)
    recipe_truth = None
    if cfg.get("fsw_recipe"):     # its own streams (per wafer and site), after fsw/: nothing before it moves
        from tools.synth import fsw_recipe
        recipe_truth = fsw_recipe.write(out, seed, record)
    small_geom = small_geometry()
    csv_names = {}
    if "former" in built:
        for rel, sf in built["sem_files"].items():
            csv_names[sf["name"]] = {
                "path": rel, "lot": sf["wafers"][0][0], "wafer": sf["wafers"][0][1], "geometry": sf["geometry"],
                "n_rows": sf["n_rows"], "n_dies": sf["n_dies"], "former_csv": sf["former_csv"],
                "tem_dies": {n: e["matched_dies_by_csv"][sf["name"]] for n, e in sorted(built["tem"].items())
                             if e["matched_dies_by_csv"].get(sf["name"])}}

    truth = {
        "preset": preset, "seed": seed, "config": cfg,
        "geometry": {
            "pitch_x": PITCH_X, "pitch_y": PITCH_Y, "die_radius": DIE_RADIUS, "jitter": JITTER,
            "dies": [list(d) for d in built["dies"]], "n_dies_per_wafer": len(built["dies"]),
            "tem_dies": [list(built["dies"][i]) for i in tem_die_indices(built["dies"])],
            "extra_tem_die": list(EXTRA_DIE), "sites_per_die": 1, "lofo_equals_lodo": True,
            "profile_check": built["profile_check"],
            "groups": {"A": {"features": GROUP_A, "kind": "series"}, "B": {"features": GROUP_B, "kind": "series"},
                       "C": {"features": GROUP_C, "kind": "single"}},
            "layouts": {name: {"grids": g["grids"], "layout": g["layout"],
                               "positions": {k: [[p[2], p[3]] for p in g[k]] for k in ("A", "B", "C")}}
                        for name, g in dict(built["geom"], small=small_geom).items()},
        },
        "wafers": [[w["lot"], w["wafer"]] for w in built["wafers"]],
        "features": FEATURES,
        "careareas": sorted(CAREAREAS),
        "sem_files": built["sem_files"],
        "tem_files": built["tem"],
        "project": project,
        "check_settings": {"feature": "GLR_FSW_L0", "carearea": "LE500", "min_pairs": 3},
        "images": image_truth,
        "awkward": awkward_truth,
        "renamed": renamed_truth,
        "files": dict(sorted(files.items())),
    }
    if placed_truth is not None:
        truth["placed"] = placed_truth
    if approx_truth is not None:
        truth["placed_approx"] = approx_truth
    if fsw_truth is not None:
        truth["fsw"] = fsw_truth
    if recipe_truth is not None:
        truth["fsw_recipe"] = recipe_truth
    if "former" in built:
        truth["one_wafer_per_csv"] = True
        truth["csv"] = csv_names
        truth["former"] = built["former"]
        truth["former_note"] = (
            "former: the csv of the real preset before W6 (one csv, several wafers) -> the csv that hold its rows "
            "now, value for value; the line's lot was %s (the grid's ids) and is now LOT04. Inheritance numbers "
            "pooled over those csv. The shape of before stays in awkward/two_wafers.csv." % FORMER_LINE_LOT)
        in_sem = sorted(n for n, c in csv_names.items() if c["path"].startswith("sem/"))
        truth["collection"] = {
            "of": "the csv of sem/ (the line csv of line/ are another layout)", "csv": in_sem,
            "dataset": {"n_wafers": len(in_sem), "wafers": in_sem,
                        "note": "default (D-45): each csv one wafer named by the csv; no TEM file needs a csv "
                                "assigned (every lot and wafer is in one csv only)"},
            "ids": {"n_wafers": len(in_sem), "note": "the same rows and the same wafers, named LOTID/WAFERID"},
            "with_line": {"note": "sem/ and line/ in one collection mix two layouts under the same feature names "
                                  "(30 x 20 and 1 x 600): there is no one position grid of both"}}
    with open(os.path.join(out, "truth.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(truth, fh, indent=1, sort_keys=True, default=_jsonable)
    with open(os.path.join(out, "truth.json"), encoding="utf-8") as fh:
        return json.load(fh)


def _jsonable(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, (np.bool_,)):
        return bool(o)
    if isinstance(o, set):
        return sorted(o)
    raise TypeError(type(o))
