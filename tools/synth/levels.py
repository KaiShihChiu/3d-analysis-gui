"""qa's independent measurement of the two modelling levels (decision D-12) on one TEM file, with numpy
and sklearn only: the four cells str_str, str_die, die_die, die_str under leave-one-die-out.

Tables, as contracts.md 1.6 describes them, built here from the fixture's design (LE500 only):
- STR: one row per TEM value; group A features at the SEM cell the alignment pairs with the structure,
  groups B and C the die's mean (aligned as one value per die).
- DIE: one row per die; every feature the die's mean over its valid positions; TEM the mean of the
  die's TEM values.
Each fold: standardise on the training rows, RidgeCV(alphas = logspace(-3, 3, 13)), no selection.
"""
import numpy as np
import pandas as pd

from tools.synth import verify

ALPHAS = np.logspace(-3, 3, 13)


def tables(sem, tem, spec, layout, features, group_a, carearea="LE500"):
    s = sem[sem["CAREAREA"].astype(str) == carearea].copy()
    for f in features:
        s.loc[s[f] == verify.MISSING, f] = np.nan
    keycols = ["LOTID", "WAFERID", "XINDEX", "YINDEX"]
    means = s.groupby(keycols)[list(features)].mean()
    die_keys = [(str(a), str(b), int(c), int(d)) for a, b, c, d in means.index]
    cells = {f: verify.group_a_cells(sem, f, carearea, layout) for f in group_a}
    str_rows, str_y, str_g = [], [], []
    for key in sorted(set(cells[group_a[0]]) & set(tem)):
        t = tem[key]
        paired = {f: verify.series_values(cells[f][key], spec, len(t)) for f in group_a}
        dm = means.loc[key]
        for i, value in enumerate(t):
            if not np.isfinite(value):
                continue
            str_rows.append([paired[f][i] if f in paired else dm[f] for f in features])
            str_y.append(value)
            str_g.append(key)
    die_X = means[list(features)].values
    die_y = np.array([np.nanmean(tem[k]) if k in tem else np.nan for k in die_keys])
    return (np.array(str_rows), np.array(str_y), str_g), (die_X, die_y, die_keys)


def _fit(X, y):
    from sklearn.linear_model import RidgeCV
    mu = X.mean(axis=0)
    sd = X.std(axis=0)
    sd[sd < 1e-12] = 1.0
    model = RidgeCV(alphas=ALPHAS).fit((X - mu) / sd, y)
    return lambda Z: model.predict((Z - mu) / sd)


def _r2(y, p):
    y, p = np.asarray(y, float), np.asarray(p, float)
    return float(1.0 - ((y - p) ** 2).sum() / ((y - y.mean()) ** 2).sum())


def four_cells(sem, tem, spec, layout, features, group_a):
    """{"str_str", "str_die", "die_die", "die_str"}: out-of-fold R2 under leave-one-die-out over the
    dies with TEM."""
    (sX, sy, sg), (dX, dy, dk) = tables(sem, tem, spec, layout, features, group_a)
    with_tem = [k for k, v in zip(dk, dy) if np.isfinite(v)]
    sg_arr = np.array(["%s|%s|%d|%d" % k for k in sg])
    dk_arr = np.array(["%s|%s|%d|%d" % k for k in dk])
    oof_str = np.full(len(sy), np.nan)
    oof_die_str = np.full(len(sy), np.nan)
    die_true, die_from_str, die_from_die = [], [], []
    has_tem = np.isfinite(dy)
    for k in with_tem:
        g = "%s|%s|%d|%d" % k
        test_s = sg_arr == g
        f_str = _fit(sX[~test_s], sy[~test_s])
        oof_str[test_s] = f_str(sX[test_s])
        train_d = has_tem & (dk_arr != g)
        f_die = _fit(dX[train_d], dy[train_d])
        j = int(np.nonzero(dk_arr == g)[0][0])
        die_true.append(dy[j])
        die_from_die.append(float(f_die(dX[j:j + 1])[0]))
        die_from_str.append(float(oof_str[test_s].mean()))
        oof_die_str[test_s] = f_die(sX[test_s])
    return {"str_str": round(_r2(sy, oof_str), 4), "str_die": round(_r2(die_true, die_from_str), 4),
            "die_die": round(_r2(die_true, die_from_die), 4), "die_str": round(_r2(sy, oof_die_str), 4),
            "n_str_rows": int(len(sy)), "n_dies_with_tem": len(with_tem), "n_dies": int(len(dk))}
