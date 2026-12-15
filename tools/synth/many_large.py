"""Acceptance E26's large case (the owner, 2026-12-15; contracts 1.8 "A few dies of many large csv"):
`n_csv` SEM csv of the real grid layout, 2 wafers of `n_dies` dies each (90: 237,780 rows, about 34 MB per
csv), and one TEM csv with 3 to 5 dies of each csv on the grid_row window (row 7, structures at columns 2
to 17, the series Row 7 offset 2 of the real preset). Imports nothing of semlab.

Not a preset of `make_fixtures`: the set is about 680 MB, so a test writes it into a temporary folder and
removes it. The grid profile is the real preset's (`grid_profile(seed)`, whose worst wrong window over the
grid_row window is recorded in truth.json); the values follow `_wafer` unchanged.

    python -m tools.synth.many_large --out DIR [--csv 20] [--dies 90] [--seed 7]
"""
import argparse
import json
import math
import os

import numpy as np
import pandas as pd

from tools.synth.generate import (FLOAT_FORMAT, PITCH_X, PITCH_Y, _names, _tem_rows, _wafer, grid_geometry,
                                  grid_profile, tem_die_indices)

CAREAREA = "LE500"
TEM_CELLS = [(7, c) for c in range(2, 18)]
SPEC = {"kind": "series", "axis": "row", "index": 7, "reverse": False, "offset": 2}
TEM_REL = "tem/few_dies.csv"


def die_list(n):
    """The n dies nearest the wafer centre, in die order (YINDEX, then XINDEX)."""
    cand = [(x, y) for y in range(-10, 11) for x in range(-10, 11)]
    ranked = sorted(cand, key=lambda d: (math.hypot(PITCH_X * d[0] + PITCH_X / 2, PITCH_Y * d[1] + PITCH_Y / 2),
                                         d[1], d[0]))[:n]
    return sorted(ranked, key=lambda d: (d[1], d[0]))


def n_tem_dies(i):
    """TEM dies of csv i: 3, 4, 5, 3, 4, 5, ..."""
    return 3 + i % 3


def make(out, n_csv=20, n_dies=90, seed=7):
    """Writes sem/LOTnn.csv (n_csv of them), tem/few_dies.csv and truth.json under `out`; returns truth."""
    rng = np.random.RandomState([seed, 2026, 12, 15])
    dies = die_list(n_dies)
    geom = grid_geometry(0)
    gp, gp_check = grid_profile(seed)
    os.makedirs(os.path.join(out, "sem"), exist_ok=True)
    os.makedirs(os.path.join(out, "tem"), exist_ok=True)
    sem_files, tem_rows, tem_dies = {}, [], {}
    for i in range(n_csv):
        lot = "LOT%02d" % (i + 1)
        frames, infos = [], []
        for w in ("W01", "W02"):
            df, info = _wafer(rng, lot, w, dies, geom, profile=gp, die_shift=True)
            frames.append(df)
            infos.append(info)
        rel = "sem/%s.csv" % lot
        df = pd.concat(frames, ignore_index=True)
        path = os.path.join(out, rel)
        df.to_csv(path, index=False, float_format=FLOAT_FORMAT)
        k = n_tem_dies(i)
        picks = tem_die_indices(dies, k)          # spread over the radius, split over the two wafers
        split = {infos[0]["wafer"]: picks[0::2], infos[1]["wafer"]: picks[1::2]}
        rows = _tem_rows(infos, TEM_CELLS, picks=lambda info: split[info["wafer"]])
        tem_rows.extend(rows)
        for lot_, wafer, d, _ in rows:
            tem_dies.setdefault("%s|%s" % (lot_, wafer), []).append([int(d[0]), int(d[1])])
        sem_files[rel] = {"n_rows": int(len(df)), "bytes": int(os.path.getsize(path)), "n_tem_dies": k,
                          "n_rows_carearea": int((df["CAREAREA"] == CAREAREA).sum())}
        del df, frames
    names = _names(len(TEM_CELLS))
    data = [[lot, wafer, "%d,%d" % (d[0], d[1])] + list(np.round(v, 3)) for lot, wafer, d, v in tem_rows]
    pd.DataFrame(data, columns=["LOTID", "WAFERID", "die"] + names).to_csv(os.path.join(out, TEM_REL), index=False)
    per_die = sem_files["sem/LOT01.csv"]["n_rows_carearea"] // (2 * n_dies)
    truth = {"preset": "many_large", "seed": seed, "n_csv": n_csv, "n_dies_per_wafer": n_dies, "carearea": CAREAREA,
             "sem_files": sem_files, "tem": {"path": TEM_REL, "structures": names, "spec": SPEC,
                                             "n_dies": len(tem_rows), "dies": tem_dies},
             "rows_per_die_carearea": int(per_die),
             "n_rows_tem_dies_carearea": int(per_die * len(tem_rows)),
             "bytes": int(sum(v["bytes"] for v in sem_files.values())),
             "profile_check": gp_check}
    with open(os.path.join(out, "truth.json"), "w") as f:
        json.dump(truth, f, indent=1)
    return truth


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", required=True)
    ap.add_argument("--csv", type=int, default=20)
    ap.add_argument("--dies", type=int, default=90)
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args(argv)
    t = make(a.out, a.csv, a.dies, a.seed)
    print("%d csv, %.0f MB, %d TEM dies" % (t["n_csv"], t["bytes"] / 1e6, t["tem"]["n_dies"]))


if __name__ == "__main__":
    main()
