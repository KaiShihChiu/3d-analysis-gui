"""The `by_dataset` preset: the owner's data as the owner says it is (decisions D-41 to D-46; E-332).

One csv is always one wafer, and the cells do not tell the csv apart: N_CSV SEM csv (W01_LE ... W06_LE)
all say LOTID `LOT01` and WAFERID `W01`, hold the same dies (the N_DIES nearest the centre) and the two care
areas `500` and `1000` of the `per_wafer` preset, drawn by `per_wafer._wafer` (its grids, its features, its
TEM cut: row 7 forward +2 in 500, row 4 reversed +3 in 1000). Every csv has TEM on some dies (6, 5, 4, 4, 3
and 3), so LOWO has N_CSV folds; the TEM dies of several csv share their site numbers, so LOFO per csv is
told apart from LOFO by site number.

The true model is per_wafer's (care area 500, on the values as written):
    TEM = intercept + 2.5 * GLR_FSW_L0 + 0.8 * GLR_BSW_L0 + 1.5 * SITE_AVG_CD + N(0, NOISE)
except on DIFFERENT_CSV, whose GLR_FSW_L0 slope is DIFFERENT_SLOPE (the intercept moved so that the two
relations meet at GLR_FSW_L0 = 40): a little different, so LOWO means something.

Columns beside the features (rule R-114: with the role each should get, in truth.json):
- RECIPE: `A` on the dies of index 2, 5, 8, 11, 14, `B` on the others, the same split in every csv
  (metadata, E28); every csv has TEM dies of both values;
- TOOL: one value per csv (metadata, constant in a file);
- NOTE: per_wafer's text column (text on a few rows, empty in the first 50).

TEM, the same values written three ways:
- `tem/with_dataset.csv`: a `Dataset` column naming the csv of each row (most as the csv is named, one with
  `.csv`, one in lower case: the matching rules of contracts 1.8), LOTID/WAFERID columns that say the same
  on every row, and the rows of UNKNOWN_DIES dies naming UNKNOWN_CSV, which no csv is;
- `tem/per_csv/<csv>_tem.csv`: die and T columns only, one file per csv, to be assigned to it (D-46);
- `tem/lot_wafer.csv`: lot and wafer only: ambiguous by construction (every csv says the same), and a die
  of several csv is listed once per csv in the one file.

Two csv of the same name in two folders, `dup/a/SAME.csv` and `dup/b/SAME.csv` (B13): a few dies of W01_LE
and of W02_LE. The whole set is about 13 MB; written in about 3 s.

Imports nothing of semlab; `tools.synth.verify` checks the alignments independently.
"""
import json
import os

import numpy as np
import pandas as pd

from tools.synth import generate as G
from tools.synth import per_wafer as P
from tools.synth import verify

N_CSV = 6
NAMES = ["W%02d_LE" % (i + 1) for i in range(N_CSV)]
LOT, WAFER = "LOT01", "W01"                       # what every csv says
N_DIES = 16
TEM_DIES = dict(zip(NAMES, (6, 5, 4, 4, 3, 3)))
DIFFERENT_CSV = "W04_LE"
DIFFERENT_SLOPE = 2.2
UNKNOWN_CSV = "W07_LE"
UNKNOWN_DIES = 2
# how with_dataset.csv spells each csv's name (contracts 1.8: exact, any case, with or without .csv)
SPELLING = {"W05_LE": "W05_LE.csv", "W06_LE": "w06_le"}
TOOLS = ["ETCH-%02d" % (3 + 2 * i) for i in range(N_CSV)]
RECIPES = ("A", "B")
DUP = {"dup/a/SAME.csv": ("W01_LE", 2), "dup/b/SAME.csv": ("W02_LE", 3)}   # (from csv, its first n dies)
CAREAREAS = P.CAREAREAS
N_TEM = P.N_TEM
DIE_STYLES = ("comma", "paren", "xy")


def relation(name):
    """(intercept, coefficients) of the csv's true model."""
    coef = dict(P.COEF)
    icpt = P.INTERCEPT
    if name == DIFFERENT_CSV:
        icpt = icpt + (coef["GLR_FSW_L0"] - DIFFERENT_SLOPE) * 40.0
        coef["GLR_FSW_L0"] = DIFFERENT_SLOPE
    return icpt, coef


def _true_tem(arrays, d, cells, name):
    icpt, coef = relation(name)
    st, sa = arrays["500"]["struct"], arrays["500"]["site"]
    return np.array([icpt + sum(coef[f] * (st[f][d, r, c] if f in st else sa[f][d]) for f in coef)
                     for r, c in cells], dtype=float)


def _recipe(d):
    """A on the dies of index 2, 5, 8, 11, 14 (sites 3, 6, 9, 12, 15), B on the others: every csv has TEM on
    dies of both values (a split by parity put the TEM dies of four csv all in B)."""
    return RECIPES[0] if d % 3 == 2 else RECIPES[1]


def _write(path, frame):
    if not os.path.isdir(os.path.dirname(path)):
        os.makedirs(os.path.dirname(path))
    frame.to_csv(path, index=False, float_format="%.10g", na_rep="")


def _tem_frame(rows, names, dataset=None, lot_cols=False, style="comma"):
    """rows: (csv name or None, die, values). `dataset`: name -> the text of the Dataset column."""
    data = []
    for name, die, v in rows:
        head = []
        if dataset is not None:
            head.append(dataset(name))
        if lot_cols:
            head += [LOT, WAFER]
        data.append(head + [G._label(die[0], die[1], style)] + list(np.round(v, 3)))
    cols = (["Dataset"] if dataset is not None else []) + (["LOTID", "WAFERID"] if lot_cols else [])
    return pd.DataFrame(data, columns=cols + ["die"] + list(names))


def _model_check(pairs):
    """Leave one csv out, ordinary least squares on (GLR_FSW_L0, GLR_BSW_L0, SITE_AVG_CD) at the true cells:
    the pooled out-of-fold R2 and RMSE, and per held-out csv the RMSE (an independent number for E27)."""
    names = sorted(pairs)
    pred, obs, per = [], [], {}
    for out in names:
        X = np.vstack([pairs[n][0] for n in names if n != out])
        y = np.concatenate([pairs[n][1] for n in names if n != out])
        A = np.column_stack([np.ones(len(X)), X])
        beta = np.linalg.lstsq(A, y, rcond=None)[0]
        Xo, yo = pairs[out]
        p = np.column_stack([np.ones(len(Xo)), Xo]) @ beta
        pred.append(p)
        obs.append(yo)
        per[out] = round(float(np.sqrt(np.mean((p - yo) ** 2))), 4)
    p, o = np.concatenate(pred), np.concatenate(obs)
    r2 = 1.0 - float(((o - p) ** 2).sum()) / float(((o - o.mean()) ** 2).sum())
    return {"scheme": "LOWO (one csv out)", "features": ["GLR_FSW_L0", "GLR_BSW_L0", "SITE_AVG_CD"],
            "method": "OLS", "r2": round(r2, 4), "rmse": round(float(np.sqrt(np.mean((o - p) ** 2))), 4),
            "rmse_by_csv": per, "n_rows": int(len(o))}


def make(out, seed=7):
    out = os.path.abspath(out)
    for sub in ("sem", "tem", os.path.join("tem", "per_csv")):
        p = os.path.join(out, sub)
        if not os.path.isdir(p):
            os.makedirs(p)
    files = {}
    rng = np.random.RandomState([seed, 808])
    tem_rng = np.random.RandomState([seed, 818])
    dies = G.central_dies(N_DIES)
    if len(dies) != N_DIES:
        raise AssertionError("by_dataset needs %d dies; the wafer has %d" % (N_DIES, len(dies)))
    prof, prof_check = P.profiles(seed)
    names = G._names(N_TEM)

    sem_files, canon, tem_rows = {}, {}, {}
    for i, name in enumerate(NAMES):
        df, arrays = P._wafer(rng, LOT, WAFER, dies, prof, i)
        die_index = {d: k for k, d in enumerate(dies)}
        idx = np.array([die_index[(x, y)] for x, y in zip(df["XINDEX"], df["YINDEX"])])
        df["RECIPE"] = np.array([_recipe(k) for k in idx], dtype=object)
        df.insert(list(df.columns).index("NOTE") + 1, "TOOL", TOOLS[i])
        canon[name] = (df, arrays)
        rel = "sem/%s.csv" % name
        _write(os.path.join(out, rel), df)
        files[rel] = "sem_csv"
        picks = G.tem_die_indices(dies, TEM_DIES[name])
        rows = []
        for d in picks:
            v = _true_tem(arrays, d, P.tem_cells("500"), name) + tem_rng.normal(0.0, P.NOISE, N_TEM)
            rows.append((name, dies[d], v))
        tem_rows[name] = rows
        by_rc = {r: {ca: int(((df["RECIPE"] == r) & (df["CAREAREA"] == ca)).sum()) for ca in CAREAREAS}
                 for r in RECIPES}
        icpt, coef = relation(name)
        sem_files[rel] = {
            "name": name, "n_rows": int(len(df)),
            "n_rows_by_carearea": {ca: int((df["CAREAREA"] == ca).sum()) for ca in CAREAREAS},
            "n_rows_by_recipe_carearea": by_rc, "wafers": [[LOT, WAFER]], "n_dies": N_DIES, "n_sites": N_DIES,
            "careareas": list(CAREAREAS), "features": P.FEATURES, "meta": ["RECIPE", "NOTE", "TOOL"],
            "tool": TOOLS[i],
            "tem_dies": [list(dies[d]) for d in picks], "tem_sites": [int(d + 1) for d in picks],
            "tem_recipes": [_recipe(d) for d in picks], "n_tem_values": N_TEM * len(picks),
            "n_tem_values_by_recipe": {r: N_TEM * sum(_recipe(d) == r for d in picks) for r in RECIPES},
            "intercept": icpt, "coefficients": coef,
        }

    # the two csv of one name in two folders (B13)
    dup = {}
    for rel, (src, n) in sorted(DUP.items()):
        df, _ = canon[src]
        keep = set(dies[:n])
        part = df[[(x, y) in keep for x, y in zip(df["XINDEX"], df["YINDEX"])]].reset_index(drop=True)
        _write(os.path.join(out, rel), part)
        files[rel] = "sem_csv"
        dup[rel] = {"name": "SAME", "rows_of": src, "dies": [list(d) for d in dies[:n]], "n_rows": int(len(part))}

    # TEM, three ways
    tem_files = {}
    all_rows = [r for n in NAMES for r in tem_rows[n]]
    unknown_rows = []
    upicks = G.tem_die_indices(dies, UNKNOWN_DIES)
    for d in upicks:
        v = _true_tem(canon[NAMES[0]][1], d, P.tem_cells("500"), NAMES[0]) + tem_rng.normal(0.0, P.NOISE, N_TEM)
        unknown_rows.append((UNKNOWN_CSV, dies[d], v))
    # with_dataset.csv: the unknown name's rows between the csv's, so they are not only at the end
    half = len(all_rows) // 2
    wd_rows = all_rows[:half] + unknown_rows + all_rows[half:]
    rel = "tem/with_dataset.csv"
    _write(os.path.join(out, rel), _tem_frame(wd_rows, names, dataset=lambda n: SPELLING.get(n, n), lot_cols=True))
    files[rel] = "tem_csv"
    tem_files["with_dataset"] = {
        "path": rel, "layout": "wide", "structures": names, "die_style": "comma", "has_lot_wafer": True,
        "dataset_column": "Dataset", "spelling": {n: SPELLING.get(n, n) for n in NAMES},
        "n_values": N_TEM * len(wd_rows), "n_dies": len(wd_rows),
        "matched_values_by_csv": {n: N_TEM * len(tem_rows[n]) for n in NAMES},
        "matched_dies_by_csv": {n: len(tem_rows[n]) for n in NAMES},
        "unknown_csv": UNKNOWN_CSV, "unknown_dies": [list(dies[d]) for d in upicks],
        "unknown_values": N_TEM * len(upicks),
        "note": "every csv says LOT01/W01; the Dataset column decides; '%s' is no csv" % UNKNOWN_CSV,
    }
    per_csv = {}
    for k, name in enumerate(NAMES):
        rel = "tem/per_csv/%s_tem.csv" % name
        style = DIE_STYLES[k % len(DIE_STYLES)]
        _write(os.path.join(out, rel), _tem_frame(tem_rows[name], names, style=style))
        files[rel] = "tem_csv"
        per_csv[name] = {"path": rel, "layout": "wide", "structures": names, "die_style": style,
                         "has_lot_wafer": False, "default_lot": LOT, "default_wafer": name,
                         "default_dataset": name, "csv": name, "n_values": N_TEM * len(tem_rows[name]),
                         "n_dies": len(tem_rows[name]), "dies": [list(d) for _, d, _ in tem_rows[name]]}
        tem_files["per_csv/%s_tem" % name] = per_csv[name]
    rel = "tem/lot_wafer.csv"
    _write(os.path.join(out, rel), _tem_frame(all_rows, names, lot_cols=True))
    files[rel] = "tem_csv"
    distinct = sorted({tuple(d) for _, d, _ in all_rows})
    tem_files["lot_wafer"] = {
        "path": rel, "layout": "wide", "structures": names, "die_style": "comma", "has_lot_wafer": True,
        "n_rows_in_file": len(all_rows), "n_distinct_dies": len(distinct),
        "n_dies_listed_twice_or_more": sum(1 for d in distinct
                                           if sum(tuple(x) == d for _, x, _ in all_rows) > 1),
        "matched_by_dataset": 0, "matched_dies_by_ids": len(distinct),
        "n_csv_saying_lot_wafer": N_CSV,
        "note": "lot and wafer only: under wafer_by 'dataset' nothing is matched (LOT01/W01 is in %d csv); under "
                "'ids' the one wafer kept takes every distinct die (a die listed by several csv is read once, the "
                "loader's mean)" % N_CSV,
    }

    # the independent check: per csv and care area, and pooled over the csv (each csv its own wafer)
    checks, pairs = {}, {}
    spec = {ca: P.spec(ca) for ca in CAREAREAS}
    for ca in CAREAREAS:
        pooled_cells, pooled_tem = {}, {}
        for name in NAMES:
            df, _ = canon[name]
            f = df.assign(WAFERID=name)
            cells = verify.group_a_cells(f, P.MAIN_FEATURE, ca, P.LAYOUT[ca])
            info = per_csv[name]
            tem = verify.read_tem(os.path.join(out, info["path"]), info, LOT, name)
            checks["%s@%s" % (name, ca)] = verify.check_tem(cells, tem, spec[ca])
            pooled_cells.update(cells)
            pooled_tem.update(tem)
        checks["pooled@%s" % ca] = verify.check_tem(pooled_cells, pooled_tem, spec[ca])
        rows_c = [c for c in verify.candidates(pooled_cells, pooled_tem) if c["spec"]["axis"] == "row"]
        cols_c = [c for c in verify.candidates(pooled_cells, pooled_tem) if c["spec"]["axis"] == "col"]
        checks["pooled@%s" % ca]["rows_only_best_spec"] = rows_c[0]["spec"]
        checks["pooled@%s" % ca]["rows_only_best_r2"] = round(rows_c[0]["r2"], 4)
        checks["pooled@%s" % ca]["cols_only_best_spec"] = cols_c[0]["spec"] if cols_c else None
        checks["pooled@%s" % ca]["cols_only_best_r2"] = round(cols_c[0]["r2"], 4) if cols_c else None
    # the model's pairs at the true cells, per csv (care area 500)
    for name in NAMES:
        df, arrays = canon[name]
        f = df.assign(WAFERID=name)
        maps = {ft: verify.group_a_cells(f, ft, "500", P.LAYOUT["500"]) for ft in ("GLR_FSW_L0", "GLR_BSW_L0")}
        X, y = [], []
        for _, die, v in tem_rows[name]:
            v = np.round(v, 3)
            key = (LOT, name, die[0], die[1])
            s1 = verify.series_values(maps["GLR_FSW_L0"][key], spec["500"], N_TEM)
            s2 = verify.series_values(maps["GLR_BSW_L0"][key], spec["500"], N_TEM)
            sa = arrays["500"]["site"]["SITE_AVG_CD"][dies.index(tuple(die))]
            for j in range(N_TEM):
                X.append([s1[j], s2[j], sa])
                y.append(v[j])
        pairs[name] = (np.array(X), np.array(y))

    sites = {}
    for name in NAMES:
        for s in sem_files["sem/%s.csv" % name]["tem_sites"]:
            sites.setdefault(s, []).append(name)
    truth = {
        "preset": "by_dataset", "seed": seed,
        "config": {"kind": "by_dataset", "image_size": None},
        "geometry": {"pitch_x": G.PITCH_X, "pitch_y": G.PITCH_Y, "jitter": G.JITTER,
                     "dies": [list(d) for d in dies], "n_dies_per_wafer": N_DIES, "sites_per_die": 1,
                     "site_of_die": "die index + 1, the same in every csv",
                     "layouts": P.LAYOUT, "profile_check": prof_check},
        "lot": LOT, "wafer": WAFER, "csv_names": NAMES, "n_csv": N_CSV,
        "careareas": list(CAREAREAS), "features": P.FEATURES, "main_feature": P.MAIN_FEATURE,
        "columns": {
            "RECIPE": {"role": "meta", "values": list(RECIPES), "rule": "A on dies of index 2, 5, 8, 11, 14 "
                                                                        "(site 3, 6, ...), B on the others, "
                                                                        "the same in every csv"},
            "TOOL": {"role": "meta", "values": TOOLS, "rule": "one value per csv"},
            "NOTE": {"role": "meta", "rule": "text on a few rows, empty in the first 50"},
            "meta": ["RECIPE", "NOTE", "TOOL"],
        },
        "n_rows_by_recipe_carearea": {r: {ca: sum(e["n_rows_by_recipe_carearea"][r][ca] for e in sem_files.values())
                                          for ca in CAREAREAS} for r in RECIPES},
        "n_rows_by_carearea": {ca: sum(e["n_rows_by_carearea"][ca] for e in sem_files.values()) for ca in CAREAREAS},
        "n_tem_values_by_recipe": {r: sum(e["n_tem_values_by_recipe"][r] for e in sem_files.values()) for r in RECIPES},
        "alignment": {ca: spec[ca] for ca in CAREAREAS},
        "model": {"carearea": "500", "intercept": P.INTERCEPT, "coefficients": dict(P.COEF), "noise": P.NOISE,
                  "different_csv": DIFFERENT_CSV, "different_slope": DIFFERENT_SLOPE,
                  "zero": [f for f in P.FEATURES if f not in P.COEF],
                  "note": "as per_wafer; the csv %s has GLR_FSW_L0 slope %.1f, the intercept moved so both "
                          "relations meet at GLR_FSW_L0 = 40" % (DIFFERENT_CSV, DIFFERENT_SLOPE)},
        "model_check": _model_check(pairs),
        "n_tem_dies": int(sum(TEM_DIES.values())), "n_tem_values": int(N_TEM * sum(TEM_DIES.values())),
        "tem_sites": {str(s): v for s, v in sorted(sites.items())},
        "shared_sites": sorted(s for s, v in sites.items() if len(v) > 1),
        "lofo": {"groups_per_csv": int(sum(TEM_DIES.values())),
                 "groups_by_site_number": len(sites),
                 "note": "LOFO per csv: one group per (csv, site) with TEM; by site number the shared sites of "
                         "several csv would be one group"},
        "collection": {
            "dataset": {"n_wafers": N_CSV, "wafers": NAMES, "n_rows_by_carearea": None},
            "ids": {"n_wafers": 1, "kept": NAMES[0], "left_out": NAMES[1:],
                    "note": "every csv says LOT01/W01 on the same dies: the first member is kept, the others' "
                            "rows are left out with a warning and the hint to set one wafer per csv"},
        },
        "sem_files": sem_files, "dup": dup,
        "tem_files": tem_files,
        "checks": checks,
        "images": {"n_images": 0},
        "files": dict(sorted(files.items())),
    }
    truth["collection"]["dataset"]["n_rows_by_carearea"] = truth["n_rows_by_carearea"]
    truth["collection"]["ids"]["n_rows_by_carearea"] = sem_files["sem/%s.csv" % NAMES[0]]["n_rows_by_carearea"]
    with open(os.path.join(out, "truth.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(truth, fh, indent=1, sort_keys=True, default=G._jsonable)
    with open(os.path.join(out, "truth.json"), encoding="utf-8") as fh:
        return json.load(fh)
