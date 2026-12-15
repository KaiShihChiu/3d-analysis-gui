"""The learning curve over wafers (contracts 2.2, decision D-25): would one more wafer of TEM still help?

For k = 1 .. W-1 training wafers, a draw holds one wafer out and trains on k of the others (steps 2 to
5 of the fold procedure on their rows only: imputation, scaling, selection, RidgeCV), then scores the
held-out wafer's rows by their RMSE. Per k there are W * C(W-1, k) such pairs; when that is at most
`n_draws` every pair is drawn, else `n_draws` distinct pairs whose held-out wafers take turns (each
wafer is held out about n_draws / W times) and whose training wafers are drawn at random
(numpy.random.RandomState(seed)). At k = W-1 the draws are the folds of LOWO.

Selection inside a draw leaves whole wafers out when the training wafers are 3 or more, else whole
dies (as validate._selection_units does for LOWO), whatever the scheme of `config`.

The pool path: `make_wafer_curve_batches` -> `run_wafer_curve_batch` [process] per batch ->
`wafer_curve_result(parts)`; `wafer_curve` runs the same draws in the calling thread and gives the same
frame.

    make_wafer_curve_batches(data, config, n_draws=20, seed=0, n_batches=1) -> List[WaferCurveBatch]
    run_wafer_curve_batch(batch) -> pd.DataFrame       # one row per draw of the batch
    wafer_curve_result(parts: Sequence[pd.DataFrame]) -> pd.DataFrame
    wafer_curve(data, config, n_draws=20, seed=0, cancel=None, progress=None) -> pd.DataFrame
"""
import itertools
import time
from dataclasses import dataclass
from math import factorial
from typing import Callable, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from .errors import Cancelled, MlError
from .validate import PreparedData, ValidationConfig, _apply, _fit_steps, _join

CURVE_COLUMNS = ["k", "rmse_mean", "rmse_lo", "rmse_hi", "n", "dies_mean"]
DRAW_COLUMNS = ["draw", "k", "held_out", "train_wafers", "n_train_dies", "n_train_rows", "n_test_rows", "rmse"]
CURVE_LO_Q = 10.0       # rmse_lo and rmse_hi: the 10th and 90th percentile of the draws' RMSE
CURVE_HI_Q = 90.0


@dataclass
class WaferCurveBatch:
    """Opaque and picklable: the prepared arrays once, the wafer of each row, and the draws of this
    batch as (draw id, k, held-out wafer code, training wafer codes)."""
    X: np.ndarray
    y: np.ndarray
    config: ValidationConfig
    wafer_codes: np.ndarray
    wafer_names: List[str]
    selection_groups: Optional[np.ndarray]
    draws: List[Tuple[int, int, int, Tuple[int, ...]]]
    names: Optional[List[str]] = None       # the feature names (SelectionConfig.keep, decision D-32)


def _comb(a: int, b: int) -> int:
    return factorial(a) // (factorial(b) * factorial(a - b)) if 0 <= b <= a else 0


def _wafers(data: PreparedData, config: ValidationConfig) -> Tuple[np.ndarray, List[str]]:
    keys = getattr(data, "keys", None)
    if keys is not None and len(keys):
        labels = _join([keys["LOTID"].to_numpy(dtype=object), keys["WAFERID"].to_numpy(dtype=object)])
    elif str(config.scheme).upper() == "LOWO":
        labels = np.asarray(data.groups, dtype=object)
    else:
        raise MlError("A wafer curve needs the columns LOTID and WAFERID.")
    codes, uniq = pd.factorize(pd.Series(labels, dtype=object), sort=False)
    return np.asarray(codes, dtype=np.int64), [str(u) for u in uniq]


def _draws(W: int, n_draws: int, seed: int) -> List[Tuple[int, int, int, Tuple[int, ...]]]:
    if int(n_draws) < 1:
        raise MlError("A wafer curve needs at least 1 draw per size (n_draws=%d)." % int(n_draws))
    rs = np.random.RandomState(int(seed))
    out = []
    for k in range(1, W):
        pairs = W * _comb(W - 1, k)
        if pairs <= n_draws:
            for h in range(W):
                others = [w for w in range(W) if w != h]
                for s in itertools.combinations(others, k):
                    out.append((k, h, tuple(int(v) for v in s)))
            continue
        order = rs.permutation(W)
        got = set()
        j = 0
        while len(got) < n_draws:
            h = int(order[j % W])
            others = np.array([w for w in range(W) if w != h])
            s = tuple(sorted(int(v) for v in rs.choice(others, size=k, replace=False)))
            if (h, s) not in got:        # pairs > n_draws, so a new pair is always found
                got.add((h, s))
                out.append((k, h, s))
                j += 1
    return [(i, k, h, s) for i, (k, h, s) in enumerate(out)]


def make_wafer_curve_batches(data: PreparedData, config: ValidationConfig, n_draws: int = 20, seed: int = 0,
                             n_batches: int = 1) -> List[WaferCurveBatch]:
    """The draws of `wafer_curve(data, config, n_draws, seed)` dealt round-robin into at most
    `n_batches` batches (so each holds small and large k alike); none is empty."""
    codes, names = _wafers(data, config)
    W = len(names)
    if W < 2:
        raise MlError("A wafer curve needs at least 2 wafers with TEM; this data has %d." % W)
    draws = _draws(W, int(n_draws), seed)
    nb = max(1, min(int(n_batches), len(draws)))
    return [WaferCurveBatch(X=data.X, y=data.y, config=config, wafer_codes=codes, wafer_names=names,
                            selection_groups=getattr(data, "selection_groups", None), draws=draws[b::nb],
                            names=list(data.feature_names))
            for b in range(nb)]


def _row_sets(codes: np.ndarray, W: int) -> List[np.ndarray]:
    order = np.argsort(codes, kind="stable")
    bounds = np.searchsorted(codes[order], np.arange(W + 1))
    return [order[bounds[w]:bounds[w + 1]] for w in range(W)]


def _one_draw(batch: WaferCurveBatch, rows: List[np.ndarray], draw) -> dict:
    i, k, h, s = draw
    train = np.sort(np.concatenate([rows[w] for w in s]))
    test = rows[h]
    sg = batch.selection_groups
    fit = _fit_steps(batch.X[train], batch.y[train], batch.config, None if sg is None else sg[train],
                     batch.wafer_codes[train], names=getattr(batch, "names", None))
    pred = _apply(fit, batch.X[test], batch.config.standardize)
    err = pred - batch.y[test]
    return {"draw": int(i), "k": int(k), "held_out": batch.wafer_names[h],
            "train_wafers": ";".join(batch.wafer_names[w] for w in s),
            "n_train_dies": int(np.unique(sg[train]).size) if sg is not None else 0,
            "n_train_rows": int(train.size), "n_test_rows": int(test.size),
            "rmse": float(np.sqrt(np.mean(err * err))) if err.size else float("nan")}


def run_wafer_curve_batch(batch: WaferCurveBatch) -> pd.DataFrame:
    """[process] One row per draw of the batch (DRAW_COLUMNS)."""
    rows = _row_sets(batch.wafer_codes, len(batch.wafer_names))
    return pd.DataFrame([_one_draw(batch, rows, d) for d in batch.draws], columns=DRAW_COLUMNS)


def wafer_curve_result(parts: Sequence[pd.DataFrame]) -> pd.DataFrame:
    """Join the batches' frames (any order): one row per k with rmse_mean, rmse_lo and rmse_hi (10th
    and 90th percentile of the draws), n (draws) and dies_mean (training dies, mean over the draws).
    attrs['draws'] holds every draw (DRAW_COLUMNS), sorted by draw."""
    frames = [p for p in parts if p is not None and len(p)]
    draws = (pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=DRAW_COLUMNS))
    draws = draws.sort_values("draw", kind="mergesort").reset_index(drop=True)
    out = []
    for k, g in draws.groupby("k", sort=True, observed=True):
        r = g["rmse"].to_numpy(dtype=float)
        r = r[np.isfinite(r)]
        out.append({"k": int(k), "rmse_mean": float(r.mean()) if r.size else float("nan"),
                    "rmse_lo": float(np.percentile(r, CURVE_LO_Q)) if r.size else float("nan"),
                    "rmse_hi": float(np.percentile(r, CURVE_HI_Q)) if r.size else float("nan"),
                    "n": int(len(g)), "dies_mean": float(g["n_train_dies"].to_numpy(dtype=float).mean())})
    table = pd.DataFrame(out, columns=CURVE_COLUMNS)
    table.attrs["draws"] = draws
    return table


def wafer_curve(data: PreparedData, config: ValidationConfig, n_draws: int = 20, seed: int = 0,
                cancel: Optional[Callable[[], bool]] = None,
                progress: Optional[Callable[[float, str], None]] = None) -> pd.DataFrame:
    """[thread] [process] RMSE on a held-out wafer against the number k of training wafers: k,
    rmse_mean, rmse_lo, rmse_hi, n, dies_mean (see the module text). `cancel` is checked before each
    draw (Cancelled is raised, nothing is returned); `progress(fraction, message)`."""
    batch = make_wafer_curve_batches(data, config, n_draws=n_draws, seed=seed, n_batches=1)[0]
    rows = _row_sets(batch.wafer_codes, len(batch.wafer_names))
    total = len(batch.draws)
    last = [0.0]
    out = []
    for j, d in enumerate(batch.draws):
        if cancel is not None and cancel():
            raise Cancelled()
        out.append(_one_draw(batch, rows, d))
        if progress is not None:
            now = time.perf_counter()
            if j + 1 == total or now - last[0] >= 0.05:
                last[0] = now
                progress((j + 1) / float(total), "draw %d of %d (k = %d)" % (j + 1, total, d[1]))
    if cancel is not None and cancel():
        raise Cancelled()
    return wafer_curve_result([pd.DataFrame(out, columns=DRAW_COLUMNS)])
