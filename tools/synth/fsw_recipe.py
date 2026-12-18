"""The fixture for the image recipe (decision D-58, plan item W11-qa-recipe-fixture; brief docs/briefs/W11-image-recipe.md).

Preset `fsw_recipe`, beside `fsw` (which it does not touch): the same lines between bars (30 x 20 per site, 1 nm/px, the
anchor at the right), eight wafers (one csv each, LOT11_W01..W08), one care area (LE500), four sites (dies) per wafer,
the five channels of `fsw` per site. Six wafers have TEM in the file given to the user (`fsw_recipe/tem/with_dataset.csv`),
two (LOT11_W07, LOT11_W08) are held out for inference: their TEM is in the truth only.

The planted answer. S, a line's true signal, is (amp factor - 1) / amp_sd of the line the image shows, plus a wafer level
and a die level (both carried by the pixels and by the csv: a seen between-wafer and between-die component).
  GLR_FSW_L0 = 40 + 2 (S + GL_NOISE e)       the csv's feature: the signal read at a slightly wrong place, so noisier
  image at the true points = the stored Internal image read at (mid_x, peak_y) (fsw's `_measured_heights`)
  TEM = 14 + 2 S + U_wafer + U_die + TEM_NOISE e    U: components the features do not carry (unseen)
So the image at the true points follows TEM better than GL, LOWO and LODO both have a floor (U_wafer, U_die), and a
perfect reader of either is not perfect. The truth (`fsw_recipe.reference`) holds r and the RMSE of a plain RidgeCV on the
true values under LOWO and LODO, which a product's number is to be compared with.

The cases (truth `cases`; wafers and dies without a case are clean):
  a  LOT11_W03: the csv is written the other way (placement flip y), as LOT10_W03 of `fsw`
  b  LOT11_W02 site 3: the image is of another field of view: its lines are at the same places (counts fit) but their
     brightness is not the csv's values (the per-site score against the check feature is at chance); TEM follows the csv's
  c  LOT11_W04 site 2: the image shows fewer lines than the csv has rows (the first pair of every gap is not there: 28 of 30)
  d  LOT11_W05: every image has another size than the rest (the kept ROIs do not fit)
  e  LOT11_W01 site 2: Topography3_Site_2.tiff is missing (no SumEx there)
Imports nothing of semlab. Pixel coordinates as in fsw.
"""
import json
import math
import os

import numpy as np
import pandas as pd
from PIL import Image

from tools.synth import fsw as F
from tools.synth import images
from tools.synth import placed as P

FOLDER = "fsw_recipe"
CAREAREA = F.CAREAREA
CHECK, FEATURES = F.CHECK, F.FEATURES
DIES = list(P.DIES)                        # sites 1..4
TEM_FILE = "fsw_recipe/tem/with_dataset.csv"
TEM_COL = F.TEM_COL
TEM_BASE, TEM_SLOPE, TEM_NOISE = 14.0, 2.0, 0.6
GL_NOISE = 1.1                             # the csv feature's extra error, in S units
LEVEL_W, LEVEL_D = 0.5, 0.4                # sd of the seen wafer and die level (S units, in pixels and in the csv)
UNSEEN_W, UNSEEN_D = 1.6, 0.8              # sd of the TEM components no feature carries (TEM units)
GAIN = (0.98, 1.02)
SHIFT_MAX = (11.0, 13.0)                   # the csv's shift per site, px, uniform per axis (under half a pitch)
ALT_EXTRA = (30, 25)                       # case d: margin_x and margin_y grow by this
GAP_CASE_C = (0, 1)                        # case c: the rows (the first pair) not drawn

WAFERS = [
    {"csv": "LOT11_W01", "wafer": "W01", "unit": "um", "mirror": False},
    {"csv": "LOT11_W02", "wafer": "W02", "unit": "mm", "mirror": True},
    {"csv": "LOT11_W03", "wafer": "W03", "unit": "um", "mirror": False, "flip": "y"},
    {"csv": "LOT11_W04", "wafer": "W04", "unit": "mm", "mirror": False},
    {"csv": "LOT11_W05", "wafer": "W05", "unit": "um", "mirror": True},
    {"csv": "LOT11_W06", "wafer": "W06", "unit": "um", "mirror": False},
    {"csv": "LOT11_W07", "wafer": "W07", "unit": "mm", "mirror": True, "held_out": True},
    {"csv": "LOT11_W08", "wafer": "W08", "unit": "um", "mirror": False, "held_out": True},
]
LOT = "LOT11"
NAMES = [w["csv"] for w in WAFERS]
HELD_OUT = [w["csv"] for w in WAFERS if w.get("held_out")]
IN_FILE = [n for n in NAMES if n not in HELD_OUT]
CASES = {
    "a_flip_y": {"csv": "LOT11_W03", "site": None},
    "b_other_field": {"csv": "LOT11_W02", "site": 3},
    "c_fewer_lines": {"csv": "LOT11_W04", "site": 2},
    "d_other_size": {"csv": "LOT11_W05", "site": None},
    "e_missing_topography": {"csv": "LOT11_W01", "site": 2, "file": "Topography3_Site_2.tiff"},
}
NROW = 30


def params_of(csv):
    p = dict(F.DEFAULTS)
    p.update(shot=0.02, streak=0.0015, grain=0.003)      # quieter than fsw: the image at the true points reads S well
    if csv == CASES["d_other_size"]["csv"]:
        p["margin_x"] += ALT_EXTRA[0]
        p["margin_y"] += ALT_EXTRA[1]
    return p


def case_of(csv, site):
    """The case names that apply to a site (wafer cases a and d to every site of the wafer)."""
    out = []
    for name, c in CASES.items():
        if c["csv"] == csv and (c["site"] is None or c["site"] == site):
            out.append(name)
    return out


def _save(path, arr, tag, nm_px):
    info = P._tiffinfo(tag, nm_px)
    img = Image.fromarray(arr)
    kw = {"format": "TIFF", "compression": "tiff_adobe_deflate"}
    if info is not None:
        kw["tiffinfo"] = info
    img.save(path, **kw)


def _levels(seed):
    rng = np.random.RandomState([seed, 1103])
    nw, nd = len(WAFERS), len(DIES)
    return {"seen_w": rng.normal(0, LEVEL_W, nw), "seen_d": rng.normal(0, LEVEL_D, (nw, nd)),
            "unseen_w": rng.normal(0, UNSEEN_W, nw), "unseen_d": rng.normal(0, UNSEEN_D, (nw, nd))}


def _csv_site(rng, wafer, site, lines, shift, k, centre_units, ysign, S, p):
    """The csv rows of one site and their pixel truth; S the csv's own true signal per line (in `keys` order)."""
    w, h, _ = F.image_size(p)
    w += F.ANCHOR_PAD
    image_centre = np.array([(w - 1) / 2.0, (h - 1) / 2.0])
    keys = sorted(lines)
    nom = np.array([lines[key]["nominal"] for key in keys])
    mid_px = image_centre - np.array(shift)
    err = np.clip(rng.normal(0.0, F.CSV_ERR_SD, (len(keys), 2)), -F.CSV_ERR_MAX, F.CSV_ERR_MAX)
    rel = nom + err - mid_px
    xy = np.column_stack([centre_units[0] + rel[:, 0] / k, centre_units[1] + ysign * rel[:, 1] / k])
    xy = np.array([[P._written(a), P._written(b)] for a, b in xy])
    col = np.array([key[1] for key in keys])
    row = np.array([key[0] for key in keys])
    lay = {"cols": p["cols"], "rows": 2 * p["pairs"]}
    t, _ = P._trend(rng.uniform(0.0, 2.0 * math.pi), col, row, lay)
    n = len(keys)
    gl_noise = rng.normal(0.0, 1.0, n)
    vals = {CHECK: 40.0 + 2.0 * (S + GL_NOISE * gl_noise),
            F.PARTNER: 38.0 + 1.2 * S + 1.2 * rng.normal(0.0, 1.0, n),
            F.SMOOTH: 30.0 + 3.0 * t + rng.normal(0.0, 0.05, n), F.NULL: 60.0 + rng.normal(0.0, 1.0, n)}
    xi, yi = DIES[site - 1]
    df = pd.DataFrame({
        "LOTID": LOT, "WAFERID": wafer["wafer"], "SITE": site, "XINDEX": xi, "YINDEX": yi,
        "RELATIVEID": np.arange(n) + 1, "CAREAREA": CAREAREA, "WAFERXREL": xy[:, 0], "WAFERYREL": xy[:, 1],
        "WAFERRADIUS": np.hypot(xy[:, 0], xy[:, 1])})
    for f in FEATURES:
        df[f] = vals[f]
    return df, keys, nom, err, xy


def _gate_numbers(se, img, df_check, seed=7):
    """The planted per-site gate: r (signed) and |r| of the check feature against the image (Internal as stored) read at
    the true points, n, and the chance level (99th percentile of |r| over 200 shuffles of the check feature)."""
    mids = np.array(se["mid_x"], dtype=float)
    ok = np.array([v is not None for v in se["peak_y"]])
    ys = np.array([np.nan if v is None else v for v in se["peak_y"]], dtype=float)
    hv = np.full(len(mids), np.nan)
    hv[ok] = F._measured_heights(img, mids[ok], ys[ok])
    chk = np.asarray(df_check, dtype=float)
    r = P.corr(hv, chk)
    sh = np.random.RandomState(seed)
    good = np.isfinite(hv)
    chance = float(np.percentile([abs(P.corr(hv[good], sh.permutation(chk[good]))) for _ in range(200)], 99))
    return hv, {"n": int(good.sum()), "r": round(r, 4), "abs_r": round(abs(r), 4), "chance_p99": round(chance, 4)}


def _tem_site(se, img, hv, S_csv, lev, rng, ysign, df_check_all, srcrows, gl_all):
    idx = [i for i in range(len(se["col"])) if se["col"][i] == TEM_COL]
    prow = {i: (NROW - 1 - se["row"][i]) if ysign < 0 else se["row"][i] for i in idx}
    idx.sort(key=lambda i: prow[i])
    mids = np.array([se["mid_x"][i] for i in idx])
    ys = np.array([se["top_y"][i] if se["peak_y"][i] is None else se["peak_y"][i] for i in idx])
    csv_px = np.array([se["csv_px"][i] for i in idx])
    s = np.array([S_csv[i] for i in idx])
    tem = np.round(TEM_BASE + TEM_SLOPE * s + lev[0] + lev[1] + TEM_NOISE * rng.normal(0.0, 1.0, len(idx)), 3)
    read_true = np.array([hv[i] for i in idx])                  # NaN where the line is not drawn
    read_csv = F._measured_heights(img, csv_px[:, 0], csv_px[:, 1])
    return [{"site": se["site"], "srcrow": se["srcrow"][i], "structure": prow[i] + 1, "row": se["row"][i],
             "col": se["col"][i], "tem": float(tem[j]),
             "image_true": None if not np.isfinite(read_true[j]) else round(float(read_true[j]), 6),
             "image_csv": round(float(read_csv[j]), 6), "gl": round(float(gl_all[i]), 6),
             "signal": round(float(s[j]), 5)} for j, i in enumerate(idx)]


def write(out, seed, record, bits=8):
    """Write `fsw_recipe/` under `out` and return its truth (the `fsw_recipe` key). `bits` 16 (preset `fsw_recipe_16bit`,
    W12-qa-16bit, D-60): the same float images, csv, TEM and truth points written as 16-bit tiff by `fsw.quantise`; the
    truth's image-read numbers (`image_true`, `gate.r`) are on the 16-bit files. `bits` 8: bytes unchanged."""
    lev = _levels(seed)
    site_rng = np.random.RandomState([seed, 1104])
    shifts = {(wi, s): (float(site_rng.uniform(-SHIFT_MAX[0], SHIFT_MAX[0])),
                        float(site_rng.uniform(-SHIFT_MAX[1], SHIFT_MAX[1])))
              for wi in range(len(WAFERS)) for s in range(1, len(DIES) + 1)}
    truth = {"folder": FOLDER, "features": FEATURES, "careareas": [CAREAREA], "check_feature": CHECK,
             "nm_per_px": 1.0, "csv": {}, "files": [], "missing_files": [], "n_images": 0, "tem": None}
    tem_rows = {}
    for wi, wafer in enumerate(WAFERS):
        csv = wafer["csv"]
        p = params_of(csv)
        w0, h, period = F.image_size(p)
        w = w0 + F.ANCHOR_PAD
        abox = F.anchor_box(p)
        a_clean, _a_bare = F.draw_anchor(h, p)
        rows_ok = h - images.DATA_BAR_ROWS
        units = P.NM_PER_UNIT[wafer["unit"]]
        k = units / 1.0
        flip = wafer.get("flip", "none")
        matrix = P.placement_matrix(k, 0, flip)
        ysign = float(np.sign(matrix[1][1]))
        rel = "%s/csv/%s.csv" % (FOLDER, csv)
        folder_rel = "%s/images/%s/%s" % (FOLDER, LOT, wafer["wafer"])
        folder = os.path.join(out, *folder_rel.split("/"))
        os.makedirs(folder, exist_ok=True)
        entry = {"path": rel, "lot": LOT, "wafer": wafer["wafer"], "unit": wafer["unit"], "mirror": wafer["mirror"],
                 "flip": flip, "image_folder": folder_rel, "nm_per_px": 1.0, "image_size": [w, h],
                 "pattern_size": [w0, h], "anchor_box_px": abox, "bits": bits, "held_out": bool(wafer.get("held_out")),
                 "in_tem_file": csv in IN_FILE, "sites": {}, "cases": [],
                 "level_seen": round(float(lev["seen_w"][wi]), 4), "tem_offset_unseen": round(float(lev["unseen_w"][wi]), 4),
                 "careareas": {CAREAREA: {
                     "sites": list(range(1, len(DIES) + 1)), "grid_cols_rows": [p["cols"], NROW],
                     "n_positions_per_site": p["cols"] * NROW,
                     "pitch_px": {"x": period, "y": p["pitch"], "inside_pair": p["inside"],
                                  "between_pairs": p["pitch"] - p["inside"]},
                     "placement": {"px_per_unit": k, "turn_deg": 0, "flip": flip, "matrix": matrix.tolist(),
                                   "offset_px": [-F.ANCHOR_PAD / 2.0, 0.0],
                                   "site_centre_px_unshifted": [(w - 1) / 2.0, (h - 1) / 2.0]}}}}
        entry["cases"] = sorted(c for c in CASES if CASES[c]["csv"] == csv and CASES[c]["site"] is None)
        frames, n0, tem_parts = [], 0, []
        tem_rng = np.random.RandomState([seed, 1106, wi])
        for site in range(1, len(DIES) + 1):
            shift = shifts[(wi, site)]
            cases = case_of(csv, site)
            level_s = float(lev["seen_w"][wi] + lev["seen_d"][wi, site - 1])
            rng = np.random.RandomState([seed, 1101, wi, site])
            crng = np.random.RandomState([seed, 1102, wi, site])
            wipe_rows = GAP_CASE_C if "c_fewer_lines" in cases else ()
            clean, bare, lines = F.draw_site(rng, shift, wafer["mirror"], None, p,
                                             level=p["amp_sd"] * level_s, wipe_rows=wipe_rows)
            keys = sorted(lines)
            if "b_other_field" in cases:        # the csv's values come from a field that is not the one in the image
                S = (np.maximum(0.3, 1.0 + p["amp_sd"] * crng.standard_normal(len(keys)) + p["amp_sd"] * level_s)
                     - 1.0) / p["amp_sd"]
            else:
                S = np.array([(lines[key]["factor"] - 1.0) / p["amp_sd"] for key in keys])
            S_image = np.array([(lines[key]["factor"] - 1.0) / p["amp_sd"] for key in keys])
            xi, yi = DIES[site - 1]
            centre = np.array([(P.DIE_PITCH_NM[0] * xi + F.FIRST_NM[0]) / units,
                               (P.DIE_PITCH_NM[1] * yi + F.FIRST_NM[1]) / units])
            df, keys, nom, err, xy = _csv_site(crng, wafer, site, lines, shift, k, centre, ysign, S, p)
            frames.append(df)
            srcrows = list(range(n0, n0 + len(df)))
            n0 += len(df)
            shift_px = -np.array(shift, dtype=float)
            origin = np.array([(w0 - 1) / 2.0, (h - 1) / 2.0]) + shift_px
            csv_centre = P.site_centre(xy)
            delta = matrix @ (csv_centre - centre)
            csv_px = P.to_pixels(xy, centre, matrix, origin)
            pts = {"mid_x": [], "top_y": [], "peak_y": [], "centre_y": [], "height": []}
            for key in keys:
                ln = lines[key]
                pts["mid_x"].append(round(ln["mid_x"], 4))
                pts["top_y"].append(round(ln["top"], 4))
                if key[0] in wipe_rows:
                    for f in ("peak_y", "centre_y", "height"):
                        pts[f].append(None)
                    continue
                pk, ce, hg = F.exact_points(bare, ln["mid_x"], ln["top"])
                pts["peak_y"].append(round(pk, 4))
                pts["centre_y"].append(round(ce, 4))
                pts["height"].append(round(hg, 5))
            mids = np.array(pts["mid_x"])
            colmid = [float(np.median(mids[np.array([kk[1] for kk in keys]) == g])) for g in range(p["cols"])]
            gaps = [[int(math.floor(m - F.GAP_HALF_ROI)), int(math.ceil(m + F.GAP_HALF_ROI)) + 1] for m in colmid]
            se = {"site": site, "careareas": [CAREAREA], "die": [xi, yi], "centre": centre.tolist(),
                  "csv_centre": csv_centre.tolist(), "shift_px": shift_px.tolist(), "csv_shift_px": list(shift),
                  "centre_px": origin.tolist(), "n_positions": len(keys),
                  "csv_centre_delta_px": [round(float(v), 4) for v in delta],
                  "offset_px_contract": [round(float(v), 4) for v in shift_px + delta
                                         + np.array([-F.ANCHOR_PAD / 2.0, 0.0])],
                  "srcrow": srcrows, "row": [kk[0] for kk in keys], "col": [kk[1] for kk in keys],
                  "kind": [lines[kk]["kind"] for kk in keys], "pair": [lines[kk]["pair"] for kk in keys],
                  "signal": [round(float(v), 5) for v in S], "image_signal": [round(float(v), 5) for v in S_image],
                  "nominal_px": [[round(float(a), 4), round(float(b), 4)] for a, b in nom],
                  "csv_err_px": [[round(float(a), 4), round(float(b), 4)] for a, b in err],
                  "csv_px": [[round(float(a), 4), round(float(b), 4)] for a, b in csv_px],
                  "level_seen": round(level_s, 4),
                  "tem_offset_unseen": round(float(lev["unseen_w"][wi] + lev["unseen_d"][wi, site - 1]), 4),
                  "cases": cases, "lines_per_gap_csv": NROW,
                  "lines_per_gap_image": NROW - (len(wipe_rows) if wipe_rows else 0),
                  "wiped_rows": list(wipe_rows)}
            se.update(pts)
            se["anchor"] = {"box_px": abox, "side": "right"}
            se["roi_px"] = {"x_projection": [0, 0, abox[0] - F.ANCHOR_CLEAR, rows_ok],
                            "y_projection": [gaps[0][0], 0, gaps[-1][1], rows_ok], "y_gap_columns_px": gaps,
                            "words": "[x0, y0, x1, y1) half-open pixels; each leaves the anchor's box out and the "
                                     "data bar (the bottom %d rows)" % images.DATA_BAR_ROWS}
            se["positions_px"] = [[sr, a, b] for sr, a, b in zip(srcrows, pts["mid_x"], pts["peak_y"])]
            ch_signal = P._channels(np.hstack([clean, a_clean]))
            internal = None
            for chi, ch in enumerate(images.CHANNELS):
                noisy = F.noise(rng, ch_signal[ch], p)
                gain = float(rng.uniform(*GAIN))
                off = float(rng.uniform(*F.OFFSET))
                raw = gain * noisy + off
                if ch == "internal":
                    bar = np.ones((images.DATA_BAR_ROWS, w))
                    bar[1:-1, 2:w // 3] = 0.0
                    bar[1:-1, w // 2:w // 2 + 4] = 0.0
                    raw[-images.DATA_BAR_ROWS:, :] = bar
                arr, dark = F.quantise(raw, bits, [seed, 1601, wi, site, chi])
                if ch == "internal":
                    internal = arr
                name = images.image_name(ch, site)
                frel = folder_rel + "/" + name
                miss = CASES["e_missing_topography"]
                if csv == miss["csv"] and site == miss["site"] and name == miss["file"]:
                    truth["missing_files"].append({"path": frel, "csv": csv, "site": site, "channel": ch})
                    continue
                _save(os.path.join(folder, name), arr, "fei", 1.0)
                record(frel, "image")
                rec = {"path": frel, "csv": csv, "LOTID": LOT, "WAFERID": wafer["wafer"],
                       "SITE": site, "careareas": [CAREAREA], "channel": ch, "gain": round(gain, 6),
                       "offset": round(off, 6), "bits": bits, "size": [w, h]}
                if bits != 8:
                    rec.update(dark_counts=round(dark, 3), span_counts=F.SPAN16, read_noise_counts=F.READ16)
                truth["files"].append(rec)
            hv, gate = _gate_numbers(se, internal, df[CHECK].to_numpy(dtype=float))
            gate["expected"] = ("fail" if ("b_other_field" in cases or "c_fewer_lines" in cases
                                           or "d_other_size" in entry["cases"]) else "pass")
            gate["reason"] = ("score at chance: the image is of another field of view" if "b_other_field" in cases else
                              "the image shows %d lines per gap, the csv has %d rows" % (se["lines_per_gap_image"], NROW)
                              if "c_fewer_lines" in cases else
                              "another image size (%d x %d, the rest %d x %d)" % (w, h, *_standard_size())
                              if "d_other_size" in entry["cases"] else
                              "Topography3 is missing: no SumEx on this die; the Internal-only features are fine"
                              if "e_missing_topography" in cases else "clean")
            se["gate"] = gate
            tem_parts.extend(_tem_site(se, internal, hv, S, (lev["unseen_w"][wi], lev["unseen_d"][wi, site - 1]),
                                       tem_rng, ysign, None, srcrows, df[CHECK].to_numpy(dtype=float)))
            entry["sites"][str(site)] = se
        df = pd.concat(frames, ignore_index=True)
        path = os.path.join(out, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        df.to_csv(path, index=False, float_format=P.FLOAT_FORMAT)
        record(rel, "sem_csv")
        entry["n_rows"] = int(len(df))
        tem_rows[csv] = tem_parts
        truth["csv"][csv] = entry
    truth["n_images"] = len(truth["files"])
    truth["cases"] = _cases_truth()
    truth["tem"] = write_tem(out, tem_rows, truth, record)
    truth["reference"] = reference(truth)
    return truth


def _standard_size():
    w0, h, _ = F.image_size(F.DEFAULTS)
    return w0 + F.ANCHOR_PAD, h


def _cases_truth():
    out = {}
    words = {
        "a_flip_y": "the csv is written the other way (placement flip y: its y runs with the image's rows); images "
                    "the same way up as on every wafer",
        "b_other_field": "the image of this die is of another field of view: lines at the same places (the count "
                         "fits), their brightness is not the csv's values; the per-site score against the check feature "
                         "is at chance (`gate.abs_r` under `gate.chance_p99` or about it); TEM follows the csv's values",
        "c_fewer_lines": "the image shows %d of the csv's %d lines per gap: the first pair of every gap is not drawn "
                         "(rows %s); the csv has all %d rows" % (NROW - len(GAP_CASE_C), NROW, list(GAP_CASE_C), NROW),
        "d_other_size": "every image of the wafer has another size (wider and taller margins): the kept ROIs of a "
                        "recipe made on a standard wafer do not fit",
        "e_missing_topography": "Topography3_Site_2.tiff of this die is not there (no SumEx); the csv, the other "
                                "channels and the counts are fine"}
    for name, c in CASES.items():
        out[name] = dict(c, words=words[name], expected_batch=(
            "csv accepted, direction flip y found" if name == "a_flip_y" else
            "csv refused: another image size" if name == "d_other_size" else
            "the die is skipped, the wafer is not" if name in ("b_other_field", "c_fewer_lines") else
            "the die keeps its Internal features; a feature that needs Topography3 is missing there"))
    out["clean"] = "every csv, site and file not named above"
    return out


def write_tem(out, tem_rows, truth, record):
    rows = []
    for name in IN_FILE:
        q = tem_rows[name]
        for site in range(1, len(DIES) + 1):
            vals = [None] * NROW
            for r in q:
                if r["site"] == site:
                    vals[r["structure"] - 1] = r["tem"]
            xi, yi = DIES[site - 1]
            rows.append([name, "(%d, %d)" % (xi, yi)] + vals)
    df = pd.DataFrame(rows, columns=["Dataset", "die"] + ["T%d" % (k + 1) for k in range(NROW)])
    path = os.path.join(out, *TEM_FILE.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    df.to_csv(path, index=False, float_format="%.10g", na_rep="")
    record(TEM_FILE, "tem_csv")
    by_csv = {}
    for name in NAMES:
        q = tem_rows[name]
        cols = {key: [r[key] for r in q] for key in q[0]}
        by_csv[name] = {"positions": cols, "in_file": name in IN_FILE, "held_out": name in HELD_OUT,
                        "numbers": numbers(cols), "per_site": {
                            str(s): numbers({key: [v for v, r in zip(cols[key], q) if r["site"] == s] for key in cols})
                            for s in range(1, len(DIES) + 1)}}
    return {
        "file": TEM_FILE, "layout": "wide, one row per die: Dataset (the csv's name), die ('(x, y)'), T1..T%d; "
        "only the csv of `in_file` wafers; no lot or wafer column" % NROW,
        "tem_mapping": {"layout": "wide", "dataset": "Dataset", "die": "die",
                        "structures": ["T%d" % (k + 1) for k in range(NROW)]},
        "in_file": IN_FILE, "held_out": HELD_OUT,
        "held_out_words": "LOT11_W07 and LOT11_W08 have no row in the TEM file; their TEM is in `by_csv[csv].positions.tem` "
                          "so a prediction can be scored",
        "series": {"axis": "col", "index": TEM_COL, "words": "TEM cuts one gap: csv column %d (0-based) of every die: "
                   "the %d lines of it, structure T(k+1) = the product's grid row k (rows grow with the csv's y): image "
                   "row %d - k when the csv's y grows up the image, row k on the flip y wafer (LOT11_W03)"
                   % (TEM_COL, NROW, NROW - 1)},
        "expected": {"kind": "series", "axis": "col", "index": TEM_COL, "reverse": False, "offset": 0},
        "rule": "TEM = %g + %g S + U_wafer + U_die + %g e; S the line's true signal (`signal`: (amp factor - 1)/amp_sd of "
                "the csv's own values, with the seen wafer and die level), U the unseen components (`tem_offset_unseen` per "
                "csv and per site), e N(0,1); GLR_FSW_L0 = 40 + 2 (S + %g e): the csv's reading is noisier; "
                "`image_true` the stored Internal image read at the true point (mid_x, peak_y), None where the line is not "
                "drawn (case c)" % (TEM_BASE, TEM_SLOPE, TEM_NOISE, GL_NOISE),
        "by_csv": by_csv}


def numbers(cols):
    ok = np.array([v is not None and i is not None for v, i in zip(cols["tem"], cols["image_true"])])
    t = np.array(cols["tem"], dtype=float)
    img = np.array([np.nan if v is None else v for v in cols["image_true"]], dtype=float)
    gl = np.array(cols["gl"], dtype=float)
    sig = np.array(cols["signal"], dtype=float)
    return {"n": int(ok.sum()), "r_image_true": round(P.corr(img[ok], t[ok]), 4), "r_gl": round(P.corr(gl[ok], t[ok]), 4),
            "r_signal": round(P.corr(sig[ok], t[ok]), 4)}


def reference_rows(truth):
    """The rows of the reference: wafers in the TEM file, without a case wafer (d) and without a case die (b, c, e),
    every position with a TEM value and a drawn line."""
    cases_w = {c["csv"] for n, c in CASES.items() if n == "d_other_size"}
    bad_dies = {(c["csv"], c["site"]) for n, c in CASES.items() if c["site"] is not None}
    rows = []
    for name in NAMES:
        if name in cases_w:
            continue
        pos = truth["tem"]["by_csv"][name]["positions"]
        for i in range(len(pos["tem"])):
            if (name, pos["site"][i]) in bad_dies or pos["image_true"][i] is None:
                continue
            rows.append((name, pos["site"][i], pos["tem"][i], pos["gl"][i], pos["image_true"][i],
                         name in HELD_OUT))
    return rows


def _fit_predict(x, y, xt):
    """Plain RidgeCV on the standardised feature (the sklearn estimator the product uses for its models)."""
    from sklearn.linear_model import RidgeCV
    mu, sd = x.mean(), x.std()
    m = RidgeCV(alphas=np.logspace(-3, 3, 13)).fit(((x - mu) / sd)[:, None], y)
    return m.predict(((xt - mu) / sd)[:, None])


def perfect_reader(rows):
    """RMSE of GL and of the image at the true points under LOWO and LODO on the reference rows of the TEM file's
    wafers (the held-out wafers are not in it), and on the two held-out wafers trained on all of them."""
    train = [r for r in rows if not r[5]]
    held = [r for r in rows if r[5]]
    out = {}
    for fname, col in (("gl", 3), ("image_true", 4)):
        x = np.array([r[col] for r in train], dtype=float)
        y = np.array([r[2] for r in train], dtype=float)
        res = {}
        for mode, key in (("LOWO", lambda r: r[0]), ("LODO", lambda r: (r[0], r[1]))):
            keys = [key(r) for r in train]
            g = np.array([sorted(set(keys)).index(k) for k in keys])
            pred = np.zeros(len(y))
            for gid in np.unique(g):
                te = g == gid
                pred[te] = _fit_predict(x[~te], y[~te], x[te])
            res[mode] = {"rmse": round(float(np.sqrt(np.mean((pred - y) ** 2))), 4), "n": int(len(y)),
                         "groups": int(len(np.unique(g))), "r": round(P.corr(x, y), 4)}
        if held:
            xh = np.array([r[col] for r in held], dtype=float)
            yh = np.array([r[2] for r in held], dtype=float)
            ph = _fit_predict(x, y, xh)
            res["held_out"] = {"rmse": round(float(np.sqrt(np.mean((ph - yh) ** 2))), 4), "n": int(len(yh))}
        out[fname] = res
    return out


def reference(truth):
    rows = reference_rows(truth)
    train = [r for r in rows if not r[5]]
    per_wafer = {}
    for name in sorted({r[0] for r in rows}):
        q = [r for r in rows if r[0] == name]
        t = np.array([r[2] for r in q])
        per_wafer[name] = {"n": len(q), "r_gl": round(P.corr(np.array([r[3] for r in q]), t), 4),
                           "r_image_true": round(P.corr(np.array([r[4] for r in q]), t), 4)}
    t = np.array([r[2] for r in train])
    return {
        "words": "the rows a perfect reader is scored on: the TEM-file wafers without the case wafer d (LOT11_W05) and "
                 "without the case dies b, c, e (the dies a batch would skip or has partial), every position with TEM and "
                 "a drawn line; GL = the csv's GLR_FSW_L0, image = the stored Internal image at the true points. "
                 "`perfect_reader`: RMSE of sklearn RidgeCV (alphas 1e-3..1e3, the feature standardised on the training "
                 "rows) under LOWO (groups = wafers) and LODO (groups = dies = wafer + site), and `held_out` = trained on "
                 "all of these rows, scored on LOT11_W07 + LOT11_W08 (rows of the truth, not in the TEM file)",
        "n_rows": len(train), "wafers": sorted({r[0] for r in train}), "dies": len({(r[0], r[1]) for r in train}),
        "per_wafer_all": per_wafer,
        "pooled": {"n": len(train), "r_gl": round(P.corr(np.array([r[3] for r in train]), t), 4),
                   "r_image_true": round(P.corr(np.array([r[4] for r in train]), t), 4)},
        "perfect_reader": perfect_reader(rows),
        "tem_sd": round(float(t.std()), 4)}


def make(out, seed=7, bits=8):
    """The `fsw_recipe` preset alone (`bits` 16: preset `fsw_recipe_16bit`)."""
    out = os.path.abspath(out)
    os.makedirs(out, exist_ok=True)
    files = {}

    def record(rel, kind):
        files[rel] = kind

    tr = write(out, seed, record, bits=bits)
    truth = {"preset": "fsw_recipe" if bits == 8 else "fsw_recipe_16bit", "seed": seed, "fsw_recipe": tr, "files": dict(sorted(files.items()))}
    with open(os.path.join(out, "truth.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(truth, fh, indent=1, sort_keys=True)
    with open(os.path.join(out, "truth.json"), encoding="utf-8") as fh:
        return json.load(fh)
