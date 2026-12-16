"""The independent check of the fixtures: plain numpy (pandas only to read csv), no semlab.

It re-does the alignment search of contracts.md 1.5 in the simplest way that knows the fixture's design:
a point's cell is found by rounding its die-local position onto the designed grid of group A (given
as a `layout`), not by clustering. For each TEM file it scores every (series, direction, offset) by the
pooled, per-die centred R2 and reports the best, the runner-up and the best on a wrong series, so a
test can assert that the true alignment is identifiable with a clear margin.

As in the contract, a candidate needs an overlap of at least max(min_pairs, 3) positions, so series of
two cells are never candidates. All dies of a candidate are scored at once from per-die sums.
"""
import csv
import re

import numpy as np
import pandas as pd

MISSING = -999.0

# group A of the small geometry: x = 1.0 + 0.8 c (6 columns), y = 2.0 + 1.5 r (2 rows)
SMALL_LAYOUT = {"x0": 1.0, "dx": 0.8, "nx": 6, "y0": 2.0, "dy": 1.5, "ny": 2, "pitch_x": 10.0, "pitch_y": 12.0}

_INT = re.compile(r"[-+]?\d+")


def die_from_label(text):
    """The first two signed integers of a die label ("2,-1", "X2Y-1", "(2,-1)", "2_-1")."""
    found = _INT.findall(str(text))
    if len(found) < 2:
        return None
    return int(found[0]), int(found[1])


def read_sem(paths):
    """Concatenate SEM csv files as written by the generator (the canonical headers)."""
    frames = [pd.read_csv(p) for p in paths]
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def group_a_cells(sem, feature="GLR_FSW_L0", carearea="LE500", layout=None):
    """{(lot, wafer, xi, yi): array (ny, nx)} of the mean of `feature` per group A cell; NaN for none."""
    L = layout or SMALL_LAYOUT
    s = sem
    if carearea is not None and "CAREAREA" in s.columns:
        s = s[s["CAREAREA"].astype(str) == carearea]
    v = s[feature].astype(float).values
    ok = np.isfinite(v) & (np.abs(v - MISSING) > 1e-9)
    s = s[ok]
    v = v[ok]
    xi = s["XINDEX"].astype(int).values
    yi = s["YINDEX"].astype(int).values
    xl = s["WAFERXREL"].astype(float).values - L["pitch_x"] * xi
    yl = s["WAFERYREL"].astype(float).values - L["pitch_y"] * yi
    col = np.round((xl - L["x0"]) / L["dx"]).astype(int) if L["nx"] > 1 else np.zeros(len(xl), int)
    row = np.round((yl - L["y0"]) / L["dy"]).astype(int) if L["ny"] > 1 else np.zeros(len(yl), int)
    on_grid = ((np.abs(xl - (L["x0"] + L["dx"] * col)) < 0.02) & (np.abs(yl - (L["y0"] + L["dy"] * row)) < 0.02)
               & (row >= 0) & (row < L["ny"]) & (col >= 0) & (col < L["nx"]))
    frame = pd.DataFrame({"LOTID": s["LOTID"].astype(str).values[on_grid],
                          "WAFERID": s["WAFERID"].astype(str).values[on_grid],
                          "XINDEX": xi[on_grid], "YINDEX": yi[on_grid],
                          "ROW": row[on_grid], "COL": col[on_grid], "v": v[on_grid]})
    means = frame.groupby(["LOTID", "WAFERID", "XINDEX", "YINDEX", "ROW", "COL"])["v"].mean()
    cells = {}
    for (lot, wafer, x, y, r, c), m in means.items():
        key = (lot, wafer, int(x), int(y))
        if key not in cells:
            cells[key] = np.full((L["ny"], L["nx"]), np.nan)
        cells[key][int(r), int(c)] = m
    return cells


def read_tem(path, info, default_lot="", default_wafer=""):
    """{(lot, wafer, xi, yi): array (n,)} from a TEM file written by the generator, read with `csv`.

    `info` is the file's entry in truth.json (layout, structures). Empty cells are NaN.
    """
    with open(path, "r", newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    structures = info["structures"]
    index = {s: i for i, s in enumerate(structures)}
    out = {}
    if info["layout"] == "long":
        for r in rows:
            die = die_from_label(r["die"])
            key = (r["lot"], r["wafer"], die[0], die[1])
            if key not in out:
                out[key] = np.full(len(structures), np.nan)
            if r["value"] != "":
                out[key][index[r["structure"]]] = float(r["value"])
        return out
    col, of = info.get("dataset_column"), info.get("dataset_of") or {}
    for r in rows:
        die = die_from_label(r["die"])
        lot = r.get("LOTID", default_lot)
        wafer = r.get("WAFERID", default_wafer)
        if col and r.get(col, "") in of:          # the csv named in the row says its lot and wafer (D-42)
            lot, wafer = of[r[col]]
        out[(lot, wafer, die[0], die[1])] = np.array(
            [float(r[s]) if r[s] != "" else np.nan for s in structures])
    return out


def _stack(cells, tem):
    keys = sorted(set(cells) & set(tem))
    if not keys:
        return keys, None, None
    return keys, np.stack([cells[k] for k in keys]), np.stack([tem[k] for k in keys])


def _sums(a, b):
    """Per-die centred sums of the pairs (a, b), each (D, k) with NaN for missing."""
    mask = np.isfinite(a) & np.isfinite(b)
    a0 = np.where(mask, a, 0.0)
    b0 = np.where(mask, b, 0.0)
    cnt = mask.sum(axis=1).astype(float)
    with np.errstate(invalid="ignore", divide="ignore"):
        sa, sb = a0.sum(1), b0.sum(1)
        cov = (a0 * b0).sum(1) - sa * sb / cnt
        va = (a0 * a0).sum(1) - sa * sa / cnt
        vb = (b0 * b0).sum(1) - sb * sb / cnt
    return cnt, cov, va, vb


def _r2(cov, va, vb):
    if va < 1e-12 or vb < 1e-12:
        return float("nan")
    return float(cov * cov / (va * vb))


def candidates(cells, tem, min_pairs=3, only=None, with_dies=False):
    """Every listed candidate, best first, ranked as contracts.md 1.5 step 6 says.

    Each is {"spec", "r2", "n_pairs"}; with `with_dies` also "die_r2" (one value per die, in the
    order of `sorted(set(cells) & set(tem))`, NaN where the die has fewer than min_pairs pairs)."""
    keys, C, T = _stack(cells, tem)
    if C is None:
        return []
    D, ny, nx = C.shape
    n = T.shape[1]
    need = max(min_pairs, 3)
    out = []
    series = [("row", r) for r in range(ny)] + [("col", c) for c in range(nx)]
    for axis, index in series:
        if only is not None and (axis, index) != tuple(only):
            continue
        S = C[:, index, :] if axis == "row" else C[:, :, index]
        m = S.shape[1]
        if np.isfinite(S).any(axis=0).sum() < 2:
            continue
        offsets = range(0, m - n + 1) if n <= m else range(m - n, 1)
        for reverse in (False, True):
            Tt = T[:, ::-1] if reverse else T
            for off in offsets:
                i0, i1 = max(0, -off), min(n, m - off)
                if i1 - i0 < need:
                    continue
                cnt, cov, va, vb = _sums(Tt[:, i0:i1], S[:, i0 + off:i1 + off])
                use = cnt >= 2
                n_pairs = int(cnt[use].sum())
                if n_pairs < min_pairs:
                    continue
                r2 = _r2(cov[use].sum(), va[use].sum(), vb[use].sum())
                if not np.isfinite(r2):
                    continue
                c = {"spec": {"kind": "series", "axis": axis, "index": int(index), "reverse": reverse,
                              "offset": int(off)}, "r2": r2, "n_pairs": n_pairs}
                if with_dies:
                    with np.errstate(invalid="ignore", divide="ignore"):
                        d = cov * cov / (va * vb)
                    d[(cnt < min_pairs) | (va < 1e-12) | (vb < 1e-12)] = np.nan
                    c["die_r2"] = d
                out.append(c)
    out.sort(key=_rank)
    return out


def _rank(c):
    s = c["spec"]
    return (-round(c["r2"], 9), -c["n_pairs"], s["axis"] != "row", s["index"], s["reverse"], abs(s["offset"]))


def per_die_r2(cells, tem):
    """One value per die: r2 over dies of the die's TEM mean against its mean feature value."""
    keys = sorted(set(cells) & set(tem))
    t = np.array([np.nanmean(tem[k]) for k in keys])
    s = np.array([np.nanmean(cells[k]) for k in keys])
    if len(keys) < 3 or np.std(t) < 1e-12 or np.std(s) < 1e-12:
        return float("nan"), len(keys)
    return float(np.corrcoef(t, s)[0, 1] ** 2), len(keys)


def same_spec(a, b):
    if a.get("kind", "series") != b.get("kind", "series"):
        return False
    if a.get("kind", "series") == "die":
        return True
    return all(a[k] == b[k] for k in ("axis", "index", "reverse", "offset"))


def check_tem(cells, tem, expected, min_pairs=3):
    """The identifiability check of one TEM dataset against its expected AlignmentSpec."""
    if expected.get("kind") == "die":
        r2, n_dies = per_die_r2(cells, tem)
        return {"kind": "die", "best_is_expected": True, "best_r2": round(r2, 4), "n_dies": n_dies}
    keys = sorted(set(cells) & set(tem))
    cands = candidates(cells, tem, min_pairs, with_dies=True)
    best, runner = cands[0], (cands[1] if len(cands) > 1 else None)
    wrong = [c for c in cands if not (c["spec"]["axis"] == expected["axis"]
                                      and c["spec"]["index"] == expected["index"])]
    exp = [c for c in cands if same_spec(c["spec"], expected)]
    # per die: the die's own best (ties broken in the ranking order), and whether it is the expected
    agree, n_dies, by_wafer = 0, 0, {}
    M = np.array([c["die_r2"] for c in cands])          # (n_candidates, n_dies), ranked order
    for j, key in enumerate(keys):
        col = M[:, j]
        if not np.isfinite(col).any():
            continue
        top = np.nanmax(col)
        i = int(np.nonzero(np.round(col, 9) >= round(top, 9))[0][0])
        n_dies += 1
        hit = same_spec(cands[i]["spec"], expected)
        agree += int(hit)
        w = by_wafer.setdefault("%s|%s" % (key[0], key[1]), [0, 0])
        w[0] += int(hit)
        w[1] += 1
    return {
        "kind": "series",
        "best_is_expected": same_spec(best["spec"], expected),
        "best_spec": best["spec"],
        "best_r2": round(best["r2"], 4),
        "best_n_pairs": best["n_pairs"],
        "expected_r2": round(exp[0]["r2"], 4) if exp else None,
        "runner_up_spec": runner["spec"] if runner else None,
        "runner_up_r2": round(runner["r2"], 4) if runner else None,
        "margin": round(best["r2"] - runner["r2"], 4) if runner else None,
        "best_wrong_series_r2": round(wrong[0]["r2"], 4) if wrong else None,
        "best_wrong_series_spec": wrong[0]["spec"] if wrong else None,
        "n_candidates": len(cands),
        "per_die_agree": agree,
        "per_die_n": n_dies,
        "per_die_agree_by_wafer": by_wafer,
    }


def spec_r2(cells, tem, spec, min_pairs=3):
    """The pooled score of one given spec (for an inherited alignment), NaN when it is not scorable."""
    c = [x for x in candidates(cells, tem, min_pairs, only=(spec["axis"], spec["index"]))
         if same_spec(x["spec"], spec)]
    return round(c[0]["r2"], 4) if c else float("nan")


def series_values(cells_of_die, spec, n):
    """For one die: the SEM cell value paired with each TEM ordinal 0..n-1 under `spec` (NaN outside)."""
    s = cells_of_die[spec["index"], :] if spec["axis"] == "row" else cells_of_die[:, spec["index"]]
    out = np.full(n, np.nan)
    for i in range(n):
        k = (n - 1 - i) if spec["reverse"] else i
        j = k + spec["offset"]
        if 0 <= j < len(s):
            out[i] = s[j]
    return out


def true_pairs(sem, tem, spec, features=("GLR_FSW_L0", "GLR_BSW_L0"), carearea="LE500", layout=None):
    """X (features at the paired cell), y (TEM) and a die label per pair, for the true alignment."""
    maps = [group_a_cells(sem, f, carearea, layout) for f in features]
    X, y, groups = [], [], []
    for key in sorted(set(maps[0]) & set(tem)):
        t = tem[key]
        cols = [series_values(m[key], spec, len(t)) for m in maps]
        for i, value in enumerate(t):
            row = [c[i] for c in cols]
            if np.isfinite(value) and all(np.isfinite(row)):
                X.append(row)
                y.append(value)
                groups.append("%s|%s|%d|%d" % key)
    return np.array(X), np.array(y), np.array(groups)
