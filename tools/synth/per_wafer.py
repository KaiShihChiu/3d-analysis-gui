"""The `per_wafer` preset: the owner's way of working (decisions D-25, D-27, D-28, D-29, D-31, D-32).

One SEM csv per wafer (8 wafers over 3 lots, 50 dies each), two numeric care areas that measure other
positions (`500` on a 30 x 20 grid, `1000` on a 15 x 20 grid at other places), each care area written
in a different spelling per file (`500`, `500.0`, `0500`). In each care area:

- the structure group on its grid: GLR_FSW_L0 (the main feature), GLR_BSW_L0, and two noise features;
- a second group on other positions (EDGE_*), unrelated to TEM;
- a site average (SITE_AVG_CD, SITE_AVG_HGT): one row per site at the die's middle, the other features
  -999 there;
- a one-row-per-site pair (OVL_X, OVL_Y) at another position.

TEM is one physical cut. In care area 500 it pairs with row 7 forward at offset +2 (columns 2..17); in
care area 1000 the same structures sit on row 4 of that grid, reversed, offset +3. One wafer (the
"shifted" one) was cut two structures further along: offset +4 in 500, reversed +1 in 1000.

The true model (care area 500) is linear in what the csv holds:
    TEM = intercept + 2.5 * GLR_FSW_L0 + 0.8 * GLR_BSW_L0 + 1.5 * SITE_AVG_CD + N(0, NOISE)
on the values as written (rounded to 4 decimals), at the cell the alignment pairs with the structure,
and SITE_AVG_CD of the die's site. Every other feature has coefficient 0.

TEM for 6 wafers with 1, 2, 2, 3, 5 and 8 dies: one TEM csv per wafer (two of them without lot and
wafer columns, named after their wafer) and the same values as one file. Two wafers have no TEM; one of
them carries a batch shift of +3 on GLR_FSW_L0 that the truth follows (the structure is different there,
so the model still holds but its values lie outside the training range). For those two, truth.json holds
the noiseless true value at every cell of the TEM row, so a prediction on them can be scored.

Imports nothing of semlab; `tools.synth.verify` checks the alignments independently.
"""
import json
import os

import numpy as np
import pandas as pd

from tools.synth import generate as G
from tools.synth import verify

WAFERS = [("LOT01", "W01"), ("LOT01", "W02"), ("LOT01", "W03"), ("LOT02", "W01"), ("LOT02", "W02"),
          ("LOT02", "W03"), ("LOT03", "W01"), ("LOT03", "W02")]
TEM_DIES = {("LOT01", "W01"): 8, ("LOT01", "W02"): 5, ("LOT01", "W03"): 3, ("LOT02", "W01"): 2,
            ("LOT02", "W03"): 2, ("LOT03", "W01"): 1}
NO_WAFER_COLUMNS = (("LOT02", "W03"), ("LOT03", "W01"))
SHIFTED = ("LOT01", "W02")                       # TEM cut two structures further along the row
FEATURE_SHIFT = {("LOT02", "W02"): {"GLR_FSW_L0": 3.0}}   # an unseen wafer; the truth follows it
N_DIES = 50
N_TEM = 16
CAREAREAS = ("500", "1000")                      # canonical (decision D-29); natural order
SPELLINGS = {"500": ("500", "500.0", "0500"), "1000": ("1000", "1000.0", "01000")}
STRUCT = ["GLR_FSW_L0", "GLR_BSW_L0", "GLR_TCD_L0", "GLR_HGT_L0"]
OTHER = ["EDGE_RGH_L1", "EDGE_LWR_L1"]
SITE_AVG = ["SITE_AVG_CD", "SITE_AVG_HGT"]
PAIR = ["OVL_X", "OVL_Y"]
FEATURES = STRUCT + OTHER + SITE_AVG + PAIR
META = ["RECIPE", "NOTE"]                        # text columns the inference output must carry back
MAIN_FEATURE = "GLR_FSW_L0"
COEF = {"GLR_FSW_L0": 2.5, "GLR_BSW_L0": 0.8, "SITE_AVG_CD": 1.5}
INTERCEPT = 20.0 - 2.5 * 40.0 - 0.8 * 38.0 - 1.5 * 25.0
NOISE = 0.3
DECIMALS = 4
PROFILE_DRAWS = 24

# the grids of the structure group, per care area (die-local positions; verify's layout form)
LAYOUT = {
    "500": {"x0": 0.5, "dx": 0.45, "nx": 20, "y0": 0.5, "dy": 0.35, "ny": 30,
            "pitch_x": G.PITCH_X, "pitch_y": G.PITCH_Y},
    "1000": {"x0": 0.725, "dx": 0.45, "nx": 20, "y0": 0.675, "dy": 0.7, "ny": 15,
             "pitch_x": G.PITCH_X, "pitch_y": G.PITCH_Y},
}
OTHER_POS = {"500": [(0.725 + 0.9 * k, 0.675 + 1.75 * r) for r in range(6) for k in range(10)],
             "1000": [(0.6 + 0.9 * k, 0.9 + 1.6 * r) for r in range(6) for k in range(10)]}
SITE_POS = {"500": (5.0, 6.0), "1000": (5.05, 6.05)}      # the die's middle: the site average's row
PAIR_POS = {"500": (4.95, 11.5), "1000": (5.2, 11.6)}


def spec(ca, shifted=False):
    """The true AlignmentSpec (as a dict) of the structure group in care area `ca`."""
    if ca == "500":
        return G._spec("row", 7, False, 4 if shifted else 2)
    return G._spec("row", 4, True, 1 if shifted else 3)


def tem_cells(ca, shifted=False):
    """(row, col) of the structure group's grid that TEM ordinal j (0..15) is paired with."""
    if ca == "500":
        first = 4 if shifted else 2
        return [(7, first + j) for j in range(N_TEM)]
    last = 16 if shifted else 18
    return [(4, last - j) for j in range(N_TEM)]


# ---- profiles -------------------------------------------------------------------------------------

def _windows():
    return [("500", s, tem_cells("500", s), spec("500", s)) for s in (False, True)] + \
           [("1000", s, tem_cells("1000", s), spec("1000", s)) for s in (False, True)]


def _worst(profiles):
    """Per window: (the true alignment ranks first, the worst wrong candidate's r2), noiseless."""
    key = ("L", "W", 0, 0)
    out = {}
    for ca, shifted, cells, exp in _windows():
        p = profiles[ca]
        t = np.array([p[r, c] for r, c in cells])
        cands = verify.candidates({key: p}, {key: t})
        wrong = [c["r2"] for c in cands if not verify.same_spec(c["spec"], exp)]
        out["%s%s" % (ca, "_shifted" if shifted else "")] = [bool(verify.same_spec(cands[0]["spec"], exp)),
                                                              round(max(wrong), 4)]
    return out


def profiles(seed):
    """The latent profiles of both grids. Row 4 of the 1000 grid holds the same physical structures as
    row 7 of the 500 grid, reversed: P1000[4, c] = P500[7, 20 - c] for c = 1..18. Of PROFILE_DRAWS
    seeded draws the one whose worst wrong window (noiseless, over the four TEM windows) is lowest."""
    best = None
    for k in range(PROFILE_DRAWS):
        rs = np.random.RandomState([seed, 404, k])
        p5 = rs.normal(0.0, 1.0, (30, 20))
        p1 = rs.normal(0.0, 1.0, (15, 20))
        for c in range(1, 19):
            p1[4, c] = p5[7, 20 - c]
        w = _worst({"500": p5, "1000": p1})
        score = max(v[1] for v in w.values()) + (0.0 if all(v[0] for v in w.values()) else 9.0)
        if best is None or score < best[0]:
            best = (score, k, {"500": p5, "1000": p1}, w)
    return best[2], {"draw": best[1], "of": PROFILE_DRAWS, "worst_wrong_noiseless": best[3]}


# ---- one wafer --------------------------------------------------------------------------------------

def _grid_pos(ca):
    L = LAYOUT[ca]
    return [(r, c, L["x0"] + L["dx"] * c, L["y0"] + L["dy"] * r) for r in range(L["ny"]) for c in range(L["nx"])]


def _wafer(rng, lot, wafer, dies, prof, index):
    """One wafer's csv rows (with the file's own care-area spelling) and its arrays, rounded as written."""
    D = len(dies)
    xi = np.array([d[0] for d in dies])
    yi = np.array([d[1] for d in dies])
    amp = rng.uniform(0.7, 1.3, D)
    off = rng.normal(0.0, 0.3) + rng.normal(0.0, 0.5, D)
    shift = FEATURE_SHIFT.get((lot, wafer), {})
    arrays, frames = {}, []
    site = np.arange(1, D + 1)
    for ca in CAREAREAS:
        L = LAYOUT[ca]
        ny, nx = L["ny"], L["nx"]
        k = 1.0 if ca == "500" else 1.03
        base = 0.0 if ca == "500" else 1.0
        lat = amp[:, None, None] * prof[ca][None] + off[:, None, None] + rng.normal(0.0, 0.05, (D, ny, nx))
        st = {
            "GLR_FSW_L0": 40.0 + base + k * lat + rng.normal(0.0, 0.15, (D, ny, nx)),
            "GLR_BSW_L0": 38.0 + base + 0.5 * k * lat + rng.normal(0.0, 0.3, (D, ny, nx)),
            "GLR_TCD_L0": 30.0 + base + rng.normal(0.0, 0.8, (D, ny, nx)),
            "GLR_HGT_L0": 60.0 + base + rng.normal(0.0, 1.0, (D, ny, nx)),
        }
        for f, v in shift.items():
            st[f] = st[f] + v
        rgh = rng.uniform(1.5, 3.5, D)
        n_o = len(OTHER_POS[ca])
        ot = {"EDGE_RGH_L1": k * rgh[:, None] + rng.normal(0.0, 0.1, (D, n_o)),
              "EDGE_LWR_L1": 3.0 * k + rng.normal(0.0, 0.3, (D, n_o))}
        sa = {"SITE_AVG_CD": 25.0 + base + rng.normal(0.0, 1.0, D),
              "SITE_AVG_HGT": 60.0 + base + rng.normal(0.0, 1.0, D)}
        pr = {"OVL_X": rng.normal(0.0, 2.0, D), "OVL_Y": rng.normal(0.0, 2.0, D)}
        for group in (st, ot, sa, pr):
            for f in group:
                group[f] = np.round(group[f], DECIMALS)
        arrays[ca] = {"struct": st, "other": ot, "site": sa, "pair": pr}

        # the rows of this care area, per die: grid, other positions, the site average, the pair
        gp = _grid_pos(ca)
        local = ([(p[2], p[3]) for p in gp] + OTHER_POS[ca] + [SITE_POS[ca]] + [PAIR_POS[ca]])
        P = len(local)
        n_g = len(gp)
        vals = np.full((D, P, len(FEATURES)), -999.0)
        for j, f in enumerate(STRUCT):
            vals[:, :n_g, j] = st[f].reshape(D, n_g)
        for j, f in enumerate(OTHER):
            vals[:, n_g:n_g + n_o, len(STRUCT) + j] = ot[f]
        for j, f in enumerate(SITE_AVG):
            vals[:, n_g + n_o, len(STRUCT) + len(OTHER) + j] = sa[f]
        for j, f in enumerate(PAIR):
            vals[:, n_g + n_o + 1, len(STRUCT) + len(OTHER) + len(SITE_AVG) + j] = pr[f]
        dd, pp = [a.ravel() for a in np.meshgrid(np.arange(D), np.arange(P), indexing="ij")]
        lx = np.array([q[0] for q in local])
        ly = np.array([q[1] for q in local])
        jit = rng.uniform(-G.JITTER, G.JITTER, (len(dd), 2))
        x = np.round(G.PITCH_X * xi[dd] + lx[pp] + jit[:, 0], 5)
        y = np.round(G.PITCH_Y * yi[dd] + ly[pp] + jit[:, 1], 5)
        note = np.where((pp == 0) & (dd % 7 == 3), "re-measured, tilt 2°", "")
        frame = pd.DataFrame({
            "LOTID": lot, "WAFERID": wafer, "SITE": site[dd], "XINDEX": xi[dd], "YINDEX": yi[dd],
            "RELATIVEID": pp + 1 + (0 if ca == "500" else 1000), "CAREAREA": ca,
            "WAFERXREL": x, "WAFERYREL": y, "WAFERRADIUS": np.round(np.hypot(x, y), 5),
            "RECIPE": "R%s-%s-LE%s" % (lot[-2:], wafer, ca), "NOTE": note,
        })
        feats = pd.DataFrame(vals[dd, pp, :], columns=FEATURES)
        frame = pd.concat([frame, feats], axis=1)
        frame["_die"] = dd
        frame["_ca"] = 0 if ca == "500" else 1
        frames.append(frame)
    df = pd.concat(frames, ignore_index=True)
    # file order: die, then care area, then position (each die's rows of both care areas together)
    df = df.iloc[np.lexsort((np.arange(len(df)), df["_ca"].to_numpy(), df["_die"].to_numpy()))]
    df = df.drop(columns=["_die", "_ca"]).reset_index(drop=True)
    return df, arrays


def _true_tem(arrays, d, cells):
    """The noiseless true TEM of die `d` at the 500-grid cells given (the truth model)."""
    st, sa = arrays["500"]["struct"], arrays["500"]["site"]
    out = []
    for r, c in cells:
        v = INTERCEPT + sum(COEF[f] * (st[f][d, r, c] if f in st else sa[f][d]) for f in COEF)
        out.append(float(v))
    return np.array(out)


# ---- the `per_wafer_edge` variant (decision D-33; contracts 1.5 anchors and the output's ROW/COL) -------
#
# per_wafer's data unchanged (same draws, same TEM, same truth model), written with what the owner's files
# hold beside the features and with grids that differ between members:
# - every csv: LAYER_CODE (digits such as 0500: read as numbers, so the load makes it a feature; the user
#   keeps it as a column of the file by hand), STAMP (a timestamp: text), OPERATOR (badge numbers on the
#   first OPERATOR_NUMERIC rows, words after: the first 500 rows propose a feature, the whole file decides
#   a column of the file);
# - ERR_WAFER: ERR in a few cells of ERR_FEATURE (a true feature), two of them on the TEM row of a TEM die;
# - EXTRA_ROWS_WAFER: two more rows of the structure grid below row 0 in care area 500, so the collection's
#   row numbers are those of this member and two more than every other member's own;
# - MISSING_ROW_WAFER (no TEM): the TEM row (row 7 of 500) not measured, so an alignment anchored there
#   has no place on this csv alone.

EDGE_COLUMNS = ["LAYER_CODE", "STAMP", "OPERATOR"]
LAYER_CODES = ("0500", "0510", "0520")
OPERATOR_NUMERIC = 600
OPERATOR_NAMES = ("kim", "lee", "park", "choi")
ERR_WAFER = ("LOT01", "W03")
ERR_FEATURE = "GLR_BSW_L0"
EXTRA_ROWS_WAFER = ("LOT01", "W01")
EXTRA_ROWS = (-2, -1)
MISSING_ROW_WAFER = ("LOT03", "W02")
TEM_ROW = 7


def _edge_rows(df, rng, lot, wafer):
    """Two grid rows below row 0 in care area 500, before each die's rows of 500 (file order kept)."""
    L = LAYOUT["500"]
    first = df.index[(df["CAREAREA"] == "500") & (df["RELATIVEID"] == 1)].to_numpy()
    blocks, keys = [df], [np.arange(len(df), dtype=float)]
    for n, i in enumerate(first):
        die = df.loc[i]
        rows = []
        for k, r in enumerate(EXTRA_ROWS):
            for c in range(L["nx"]):
                jx, jy = rng.uniform(-G.JITTER, G.JITTER, 2)
                x = round(G.PITCH_X * die["XINDEX"] + L["x0"] + L["dx"] * c + jx, 5)
                y = round(G.PITCH_Y * die["YINDEX"] + L["y0"] + L["dy"] * r + jy, 5)
                row = {"LOTID": lot, "WAFERID": wafer, "SITE": die["SITE"], "XINDEX": die["XINDEX"],
                       "YINDEX": die["YINDEX"], "RELATIVEID": 2001 + k * L["nx"] + c, "CAREAREA": "500",
                       "WAFERXREL": x, "WAFERYREL": y, "WAFERRADIUS": round(float(np.hypot(x, y)), 5),
                       "RECIPE": die["RECIPE"], "NOTE": ""}
                for f in FEATURES:
                    row[f] = -999.0
                row["GLR_FSW_L0"] = round(40.0 + rng.normal(0.0, 1.0), DECIMALS)
                row["GLR_BSW_L0"] = round(38.0 + rng.normal(0.0, 0.8), DECIMALS)
                row["GLR_TCD_L0"] = round(30.0 + rng.normal(0.0, 0.8), DECIMALS)
                row["GLR_HGT_L0"] = round(60.0 + rng.normal(0.0, 1.0), DECIMALS)
                rows.append(row)
        extra = pd.DataFrame(rows, columns=list(df.columns))
        blocks.append(extra)
        keys.append(i - 1.0 + (np.arange(len(extra)) + 1.0) / (len(extra) + 1.0))
    out = pd.concat(blocks, ignore_index=True)
    order = np.argsort(np.concatenate(keys), kind="stable")
    return out.iloc[order].reset_index(drop=True)


def _edge(df, rng, index, lot, wafer, tem_dies):
    """per_wafer's rows of one wafer as the edge variant writes them: (frame to write, the frame with the
    ERR cells as NaN for counting, what was changed)."""
    info = {}
    if (lot, wafer) == EXTRA_ROWS_WAFER:
        df = _edge_rows(df, rng, lot, wafer)
        info["extra_rows"] = {"carearea": "500", "rows": list(EXTRA_ROWS), "n_per_die": len(EXTRA_ROWS) * 20}
    if (lot, wafer) == MISSING_ROW_WAFER:
        lo = TEM_ROW * 20 + 1
        drop = (df["CAREAREA"] == "500") & df["RELATIVEID"].between(lo, lo + 19)
        df = df.loc[~drop.to_numpy()].reset_index(drop=True)
        info["missing_row"] = {"carearea": "500", "row": TEM_ROW, "n_rows_dropped": int(drop.sum())}
    n = len(df)
    rid = df["RELATIVEID"].to_numpy()
    site = df["SITE"].to_numpy()
    ops = np.array([OPERATOR_NAMES[i % len(OPERATOR_NAMES)] for i in range(n)], dtype=object)
    ops[:OPERATOR_NUMERIC] = [str(1040 + i % 7) for i in range(min(n, OPERATOR_NUMERIC))]
    cols = {
        "LAYER_CODE": np.array([LAYER_CODES[r % 3] for r in rid], dtype=object),
        "STAMP": np.array(["2026-12-%02d %02d:%02d:%02d" % (1 + index, 8 + s // 60, s % 60, r % 60)
                           for s, r in zip(site, rid)], dtype=object),
        "OPERATOR": ops,
    }
    at = list(df.columns).index("NOTE") + 1
    for k, c in enumerate(EDGE_COLUMNS):
        df.insert(at + k, c, cols[c])
    counted = df.copy()
    if (lot, wafer) == ERR_WAFER:
        die0 = tem_dies[0]
        on_die = (df["XINDEX"] == die0[0]) & (df["YINDEX"] == die0[1]) & (df["CAREAREA"] == "500")
        # two cells on the TEM row (columns 5 and 6) of the first TEM die, three elsewhere in the file
        want = [df.index[on_die & (df["RELATIVEID"] == TEM_ROW * 20 + c + 1)][0] for c in (5, 6)]
        valid = df.index[(df["CAREAREA"] == "500") & (df[ERR_FEATURE] != -999.0) & ~on_die].to_numpy()
        want += [int(valid[j]) for j in (3, len(valid) // 2, len(valid) - 4)]
        rows = sorted(int(i) for i in want)
        text = np.array(["%.10g" % v for v in df[ERR_FEATURE].to_numpy()], dtype=object)
        text[rows] = "ERR"
        df[ERR_FEATURE] = text
        counted.loc[rows, ERR_FEATURE] = np.nan
        info["err"] = {"feature": ERR_FEATURE, "data_rows": rows, "n": len(rows),
                       "tem_die": list(die0), "on_tem_row_cols": [5, 6]}
    return df, counted, info


# ---- the tree ------------------------------------------------------------------------------------

def make(out, seed=7, variant=None):
    """The per_wafer tree; `variant="edge"` writes the per_wafer_edge preset (see _edge)."""
    if variant not in (None, "edge"):
        raise ValueError("variant is None or 'edge', not %r" % (variant,))
    out = os.path.abspath(out)
    for sub in ("sem", "tem", os.path.join("tem", "per_wafer")):
        p = os.path.join(out, sub)
        if not os.path.isdir(p):
            os.makedirs(p)
    rng = np.random.RandomState([seed, 505])
    files = {}

    def record(rel, kind):
        files[rel] = kind

    dies = G.central_dies(N_DIES)
    if len(dies) != N_DIES:
        raise AssertionError("per_wafer needs %d dies; the wafer has %d" % (N_DIES, len(dies)))
    prof, prof_check = profiles(seed)
    sem_files, wafers, canon = {}, {}, {}
    edge_rng = np.random.RandomState([seed, 707])       # its own stream: per_wafer's draws stay as they are
    edge_info = {}
    for i, (lot, wafer) in enumerate(WAFERS):
        df, arrays = _wafer(rng, lot, wafer, dies, prof, i)
        canon[(lot, wafer)] = (df, arrays)
        counted = df
        written = df.copy()
        meta = list(META)
        if variant == "edge":
            picks = [dies[d] for d in G.tem_die_indices(dies, TEM_DIES[(lot, wafer)])] \
                if (lot, wafer) in TEM_DIES else []
            written, counted, info = _edge(written, edge_rng, i, lot, wafer, picks)
            meta = META + EDGE_COLUMNS
            if info:
                edge_info["%s|%s" % (lot, wafer)] = info
        spell = {ca: SPELLINGS[ca][i % 3] for ca in CAREAREAS}
        written["CAREAREA"] = written["CAREAREA"].map(spell)
        rel = "sem/%s_%s.csv" % (lot, wafer)
        written.to_csv(os.path.join(out, rel), index=False, float_format="%.10g")
        record(rel, "sem_csv")
        n_ca = {ca: int((counted["CAREAREA"] == ca).sum()) for ca in CAREAREAS}
        sem_files[rel] = {
            "n_rows": int(len(counted)), "n_rows_by_carearea": n_ca, "wafers": [[lot, wafer]], "n_dies": N_DIES,
            "n_sites": N_DIES, "careareas": list(CAREAREAS), "carearea_spelling": spell,
            "features": FEATURES, "meta": meta,
            "valid_counts": {ca: {f: int(((counted[f] != -999.0) & counted[f].notna()
                                          & (counted["CAREAREA"] == ca)).sum()) for f in FEATURES}
                             for ca in CAREAREAS},
        }

    # TEM: one file per wafer, and all of them as one file
    tw = G.TemWriter(out, record)
    names = G._names(N_TEM)
    styles = ["comma", "paren", "xy"]
    all_rows, tem_rng = [], np.random.RandomState([seed, 606])
    for k, (lot, wafer) in enumerate(WAFERS):
        shifted = (lot, wafer) == SHIFTED
        _, arrays = canon[(lot, wafer)]
        n = TEM_DIES.get((lot, wafer), 0)
        series = {ca: spec(ca, shifted) for ca in CAREAREAS}
        entry = {"sem": "sem/%s_%s.csv" % (lot, wafer), "series": series, "shifted": shifted,
                 "feature_shift": FEATURE_SHIFT.get((lot, wafer), {}), "n_tem_dies": n, "tem_file": None,
                 "unseen": n == 0}
        if n:
            picks = G.tem_die_indices(dies, n)
            rows = []
            for d in picks:
                v = _true_tem(arrays, d, tem_cells("500", shifted)) + tem_rng.normal(0.0, NOISE, N_TEM)
                rows.append((lot, wafer, dies[d], v))
            has_cols = (lot, wafer) not in NO_WAFER_COLUMNS
            sem = {"rel": entry["sem"], "dies": {(lot, wafer) + tuple(dies[d]) for d in range(N_DIES)}}
            name = "%s_%s" % (lot, wafer)
            e = tw.write(name, rows, names, series["500"], sem, [True] * N_TEM, die_style=styles[k % 3],
                         lot_cols=has_cols, folder="tem/per_wafer",
                         default=("", "") if has_cols else (lot, wafer))
            e["wafer"] = [lot, wafer]
            e["expected_by_carearea"] = series
            entry["tem_file"] = e["path"]
            entry["tem_dies"] = [list(dies[d]) for d in picks]
            all_rows.extend(rows)
        else:
            # the unseen wafers: the noiseless truth at every cell of the TEM row (500 grid, row 7), per die
            entry["truth_row"] = 7
            entry["truth_by_col"] = {"%d,%d" % tuple(dies[d]): [round(x, 6) for x in
                                                                _true_tem(arrays, d, [(7, c) for c in range(20)])]
                                     for d in range(N_DIES)}
        wafers["%s|%s" % (lot, wafer)] = entry
    sem_all = {"rel": "sem/*.csv", "dies": {(l, w) + tuple(d) for l, w in WAFERS for d in dies}}
    e = tw.write("all_wafers", all_rows, names, spec("500"), sem_all, [True] * N_TEM, folder="tem")
    e["note"] = "the six per-wafer files as one; the shifted wafer's dies follow its own series"

    # the independent check: per wafer and care area, and pooled over the six wafers
    checks = {}
    for ca in CAREAREAS:
        pooled_cells, pooled_tem = {}, {}
        for (lot, wafer), n in TEM_DIES.items():
            df, _ = canon[(lot, wafer)]
            cells = verify.group_a_cells(df, MAIN_FEATURE, ca, LAYOUT[ca])
            info = tw.entries["%s_%s" % (lot, wafer)]
            tem = verify.read_tem(os.path.join(out, info["path"]), info, lot, wafer)
            exp = wafers["%s|%s" % (lot, wafer)]["series"][ca]
            checks["%s|%s@%s" % (lot, wafer, ca)] = verify.check_tem(cells, tem, exp)
            pooled_cells.update(cells)
            pooled_tem.update(tem)
        checks["pooled@%s" % ca] = verify.check_tem(pooled_cells, pooled_tem, spec(ca))
    # the main feature: pooled r2 of each structure feature at the true alignment (500, shifted wafer
    # at its own series), against TEM
    main_r2 = {}
    for f in STRUCT:
        num, den_a, den_b = 0.0, 0.0, 0.0
        for (lot, wafer), n in TEM_DIES.items():
            df, _ = canon[(lot, wafer)]
            cells = verify.group_a_cells(df, f, "500", LAYOUT["500"])
            info = tw.entries["%s_%s" % (lot, wafer)]
            tem = verify.read_tem(os.path.join(out, info["path"]), info, lot, wafer)
            sp = wafers["%s|%s" % (lot, wafer)]["series"]["500"]
            for key, t in tem.items():
                s = verify.series_values(cells[key], sp, len(t))
                ok = np.isfinite(s) & np.isfinite(t)
                a, b = s[ok] - s[ok].mean(), t[ok] - t[ok].mean()
                num += float((a * b).sum())
                den_a += float((a * a).sum())
                den_b += float((b * b).sum())
        main_r2[f] = round(num * num / (den_a * den_b), 4)

    truth = {
        "preset": "per_wafer_edge" if variant == "edge" else "per_wafer", "seed": seed,
        "config": {"kind": "per_wafer", "image_size": None, "variant": variant},
        "geometry": {"pitch_x": G.PITCH_X, "pitch_y": G.PITCH_Y, "jitter": G.JITTER,
                     "dies": [list(d) for d in dies], "n_dies_per_wafer": N_DIES, "sites_per_die": 1,
                     "layouts": LAYOUT, "other_positions": OTHER_POS, "site_position": SITE_POS,
                     "pair_position": PAIR_POS, "profile_check": prof_check},
        "careareas": list(CAREAREAS),
        "spellings": {ca: list(v) for ca, v in SPELLINGS.items()},
        "features": FEATURES,
        "groups": {"struct": {"features": STRUCT, "enters": "structure"},
                   "other": {"features": OTHER, "enters": "site_mean"},
                   "site_avg": {"features": SITE_AVG, "enters": "site"},
                   "pair": {"features": PAIR, "enters": "site"}},
        "meta": META,
        "main_feature": MAIN_FEATURE,
        "main_feature_r2": main_r2,
        "model": {"carearea": "500", "intercept": INTERCEPT, "coefficients": dict(COEF), "noise": NOISE,
                  "zero": [f for f in FEATURES if f not in COEF],
                  "note": "TEM = intercept + sum(coef * feature) on the values as written, + N(0, noise); "
                          "SITE_AVG_CD is the die's site value"},
        "wafers": wafers,
        "wafer_order": ["%s|%s" % w for w in WAFERS],
        "shifted_wafer": "%s|%s" % SHIFTED,
        "unseen_wafers": ["%s|%s" % w for w in WAFERS if w not in TEM_DIES],
        "n_tem_dies": int(sum(TEM_DIES.values())),
        "n_dies_without_tem": int(len(WAFERS) * N_DIES - sum(TEM_DIES.values())),
        "sem_files": sem_files,
        "tem_files": tw.entries,
        "checks": checks,
        "images": {"n_images": 0},
        "files": dict(sorted(files.items())),
    }
    if variant == "edge":
        L = LAYOUT["500"]
        extra = "%s|%s" % EXTRA_ROWS_WAFER
        n_low = len(EXTRA_ROWS)
        truth["edge"] = {
            "wafers": edge_info,
            "columns": {
                # what the load decides without roles (D-33), and the warnings it gives per csv
                "features_by_load": FEATURES + ["LAYER_CODE"],
                "meta_by_load": META + ["STAMP", "OPERATOR"],
                "LAYER_CODE": {"codes": list(LAYER_CODES), "role": "feature (digits); meta when set by hand"},
                "STAMP": {"role": "meta"},
                "OPERATOR": {"role": "meta", "numeric_rows": OPERATOR_NUMERIC,
                             "note": "numbers on the first %d rows (the 500-row proposal says feature), words "
                                     "after (the whole file says column of the file)" % OPERATOR_NUMERIC},
            },
            "err_wafer": "%s|%s" % ERR_WAFER, "err_feature": ERR_FEATURE,
            "extra_rows_wafer": extra, "missing_row_wafer": "%s|%s" % MISSING_ROW_WAFER,
            # the TEM row in die-relative y (the anchor's line) and the structure series in grid numbers:
            # on the collection and on the extra-rows member the grid starts two rows lower
            "tem_row_y": L["y0"] + L["dy"] * TEM_ROW,
            "series_500": {"own_grid": spec("500"), "own_grid_shifted": spec("500", True),
                           "collection": G._spec("row", TEM_ROW + n_low, False, 2),
                           "extra_rows_member": G._spec("row", TEM_ROW + n_low, False, 2)},
        }
    with open(os.path.join(out, "truth.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(truth, fh, indent=1, sort_keys=True, default=G._jsonable)
    with open(os.path.join(out, "truth.json"), encoding="utf-8") as fh:
        return json.load(fh)
