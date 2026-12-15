"""Every combination of the pool's features, each scored like a validation run (contracts 2.3,
"A fixed number of features, a per-fold record, and every combination"; decision D-14).

A subset's numbers equal `run_validation` with `selection.method="none"` on exactly those features:
the same folds, the rows that have at least one of its features, the median imputation, mean and
scale of the fold's training rows, RidgeCV's alpha chosen by its leave-one-row-out error inside each
fold. What does not depend on the subset (the fold's medians, its imputed and centred columns) is
built once per fold for all features; subsets are then scored in stacks in closed form (one small
eigendecomposition of X_S'X_S per subset serves every alpha), never refitted by sklearn.

The leave-one-row-out error of a subset needs one pass over the fold's training rows per alpha (the
leverage of every row); that pass is what the time of a large run is made of.
"""
import itertools
import time
import warnings
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from .errors import Cancelled, MlError
from .select import _BATCH_MAX_BYTES, _chol_solve_batched
from .validate import (MIN_STD, PreparedData, ValidationConfig, _ALPHA_TIE, _alpha_units, _codes,
                       _group_folds)

NOTE = ("The best of many subsets is picked by the same folds that score it, so its score is optimistic; "
        "the honest number is a run whose selection happens inside each fold (Auto, Forward, Best).")
COLUMNS = ["features", "k", "r2", "rmse", "mae", "bias", "alpha", "rank"]


@dataclass
class CombinationConfig:
    sizes: Tuple[int, ...] = (1, 2, 3)        # subset sizes to score
    must_include: Tuple[str, ...] = ()        # features every subset holds (they count in its size)
    max_combinations: int = 20000


def _comb(n: int, k: int) -> int:
    if k < 0 or k > n:
        return 0
    out = 1
    for i in range(k):
        out = out * (n - i) // (i + 1)
    return out


def count_combinations(n_features: int, config: CombinationConfig) -> int:
    """How many subsets `config` asks for out of a pool of `n_features` (must_include counted in)."""
    n_must = len(set(str(f) for f in (config.must_include or ())))
    rest = int(n_features) - n_must
    total = 0
    for s in sorted(set(int(s) for s in config.sizes)):
        if s >= max(1, n_must):
            total += _comb(rest, s - n_must)
    return int(total)


def _subsets(names: Sequence[str], config: CombinationConfig) -> List[np.ndarray]:
    """One (count, size) array of column indices per size, each subset in pool order."""
    pos = {n: k for k, n in enumerate(names)}
    must = []   # type: List[int]
    for f in config.must_include or ():
        if str(f) not in pos:
            raise MlError("The feature %r to include in every subset is not in the pool." % (f,))
        if pos[str(f)] not in must:
            must.append(pos[str(f)])
    rest = [k for k in range(len(names)) if k not in must]
    out = []
    for s in sorted(set(int(s) for s in config.sizes)):
        if s < max(1, len(must)) or s - len(must) > len(rest):
            continue
        rows = [sorted(must + list(c)) for c in itertools.combinations(rest, s - len(must))]
        out.append(np.array(rows, dtype=np.int64).reshape(-1, s))
    return out


def _check_count(data: PreparedData, combos: CombinationConfig) -> int:
    m = len(data.feature_names)
    count = count_combinations(m, combos)
    if count > int(combos.max_combinations):
        raise MlError("%d subsets asked for (%d features, sizes %s): more than the cap of %d. Choose fewer "
                      "features or sizes." % (count, m, ", ".join(str(int(s)) for s in combos.sizes),
                                              int(combos.max_combinations)))
    if count == 0:
        raise MlError("No subset of the pool (%d features) has the sizes asked." % m)
    return count


@dataclass
class CombinationBatch:
    """Opaque and picklable: the prepared arrays once, the folds and this batch's subsets."""
    X: np.ndarray
    y: np.ndarray
    names: List[str]
    config: ValidationConfig
    folds: List[Tuple[str, np.ndarray]]
    subsets: List[np.ndarray]
    selection_groups: Optional[np.ndarray] = None   # the dies (PreparedData.selection_groups)
    selection_outer: Optional[np.ndarray] = None    # the wafers under LOWO


def make_combination_batches(data: PreparedData, config: ValidationConfig, combos: CombinationConfig,
                             n_batches: int) -> List[CombinationBatch]:
    """Split the subsets into at most `n_batches` batches of near equal work. Refuses (MlError, with
    the count) a request above `combos.max_combinations` before any work."""
    _check_count(data, combos)
    subsets = _subsets(data.feature_names, combos)
    folds = _group_folds(data.groups)
    flat = [row for s in subsets for row in s]
    n = max(1, min(int(n_batches), len(flat)))
    parts = [[] for _ in range(n)]   # type: List[List[np.ndarray]]
    for i, row in enumerate(flat):      # round-robin: every batch gets the same mix of sizes
        parts[i % n].append(row)
    out = []
    for p in parts:
        if not p:
            continue
        by_size = {}   # type: Dict[int, List[np.ndarray]]
        for row in p:
            by_size.setdefault(len(row), []).append(row)
        out.append(CombinationBatch(X=data.X, y=data.y, names=list(data.feature_names), config=config,
                                    folds=folds, subsets=[np.array(by_size[k], dtype=np.int64)
                                                          for k in sorted(by_size)],
                                    selection_groups=getattr(data, "selection_groups", None),
                                    selection_outer=getattr(data, "selection_outer", None)))
    return out


def run_combination_batch(batch: CombinationBatch) -> pd.DataFrame:
    """[process] Score every subset of a batch: features, k, r2, rmse, mae, bias, alpha (no rank yet;
    rank_combinations joins the batches)."""
    return _evaluate(batch.X, batch.y, batch.names, batch.config, batch.folds, batch.subsets,
                     sel_groups=getattr(batch, "selection_groups", None),
                     sel_outer=getattr(batch, "selection_outer", None))


def rank_combinations(parts: Sequence[pd.DataFrame]) -> pd.DataFrame:
    """The batches' frames as one table: rank 1 is the lowest RMSE (ties: fewer features, then the
    names), sorted by rank; attrs['note'] says why the best is optimistic."""
    parts = [p for p in parts if p is not None and len(p)]
    table = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=COLUMNS[:-1])
    rmse = table["rmse"].to_numpy(dtype=float)
    order = np.lexsort((table["features"].to_numpy(dtype=object).astype(str),
                        table["k"].to_numpy(dtype=np.int64),
                        np.where(np.isfinite(rmse), rmse, np.inf)))
    table = table.iloc[order].reset_index(drop=True)
    table["rank"] = np.arange(1, len(table) + 1, dtype=np.int64)
    table = table[COLUMNS]
    table.attrs["note"] = NOTE
    return table


def evaluate_combinations(data: PreparedData, config: ValidationConfig, combos: CombinationConfig,
                          cancel: Optional[Callable[[], bool]] = None,
                          progress: Optional[Callable[[float, str], None]] = None) -> pd.DataFrame:
    """[thread] [process] Every subset of the pool of the sizes asked: one row per subset with
    features (';'-joined, in pool order), k, r2, rmse, mae, bias, alpha (median over folds) and rank
    (1 is the lowest RMSE), sorted by rank. More than `combos.max_combinations`: MlError with the
    count, before any work. `config` gives the scheme's folds (through `data`), alphas and
    standardize; its selection is not used (each subset is a run with selection none)."""
    _check_count(data, combos)
    subsets = _subsets(data.feature_names, combos)
    folds = _group_folds(data.groups)
    table = _evaluate(data.X, data.y, list(data.feature_names), config, folds, subsets,
                      cancel=cancel, progress=progress, sel_groups=getattr(data, "selection_groups", None),
                      sel_outer=getattr(data, "selection_outer", None))
    return rank_combinations([table])


# ------------------------------------------------------------------------------------------- core

def _group_mse(Xk: np.ndarray, yc: np.ndarray, w: Optional[np.ndarray], order: np.ndarray, starts: np.ndarray,
               a: np.ndarray) -> np.ndarray:
    """Leave-one-group-out MSE (c, na) of the ridge with an unpenalised intercept, for a stack of
    subsets: Xk (c, k, n) the scaled columns (0 on rows a subset drops), yc (c, n), w (c, n) or None,
    the training rows sorted by group (`order`) and each group's first position (`starts`). The
    per-group sums come from np.add.reduceat, the k+1 systems of every group and alpha from one batched
    Cholesky: the same numbers as select._GroupLoo.mse_alphas, which the fit uses (decision D-30)."""
    c, k, n = Xk.shape
    Xo = Xk[:, :, order]
    yo = np.asarray(yc)[:, order]
    wo = np.ones((c, n)) if w is None else w[:, order].astype(float)
    G = starts.size
    k1 = k + 1
    aug = np.empty((c, G, k1, k1))
    aug[:, :, 0, 0] = np.add.reduceat(wo, starts, axis=1)
    S = np.add.reduceat(Xo, starts, axis=2)                                   # (c, k, G)
    aug[:, :, 0, 1:] = np.transpose(S, (0, 2, 1))
    aug[:, :, 1:, 0] = np.transpose(S, (0, 2, 1))
    for i in range(k):
        for j in range(i, k):
            v = np.add.reduceat(Xo[:, i, :] * Xo[:, j, :], starts, axis=1)  # (c, G): elementwise, no BLAS
            aug[:, :, 1 + i, 1 + j] = v
            aug[:, :, 1 + j, 1 + i] = v
    bg = np.empty((c, G, k1))
    bg[:, :, 0] = np.add.reduceat(yo, starts, axis=1)
    bg[:, :, 1:] = np.transpose(np.add.reduceat(Xo * yo[:, None, :], starts, axis=2), (0, 2, 1))
    C = np.add.reduceat(yo * yo, starts, axis=1)                              # (c, G)
    M = aug.sum(axis=1)[:, None] - aug
    R = bg.sum(axis=1)[:, None] - bg
    pen = np.ones(k1)
    pen[0] = 0.0
    P = np.diag(pen)
    out = np.empty((c, a.size))
    for ai in range(a.size):            # one batched solve per alpha keeps the stack small
        beta = _chol_solve_batched(M + a[ai] * P, R.copy())                   # (c, G, k1)
        quad = np.einsum("cgi,cgi->cg", beta, np.einsum("cgij,cgj->cgi", aug, beta))
        sse = C - 2.0 * np.einsum("cgi,cgi->cg", beta, bg) + quad
        out[:, ai] = sse.sum(axis=1)
    nk = aug[:, :, 0, 0].sum(axis=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        out = out / np.where(nk > 0, nk, 1.0)[:, None]
    return np.where(np.isfinite(out), out, np.inf)


def _stack(Xr: np.ndarray, ytr: np.ndarray, cb: np.ndarray, w: Optional[np.ndarray], a: np.ndarray,
           standardize: bool, Xq: np.ndarray, grp: Optional[Tuple[np.ndarray, np.ndarray]] = None):
    """RidgeCV(a) as `_fit_steps` runs it (selection none), for a stack of subsets `cb` (c, k) of the
    columns of Xr (the fold's training rows, imputed with the fold's medians and centred at the fold's
    means); `w` (c, n) marks the rows each subset keeps (None: all). Xq (n_test, m): the test rows,
    imputed and centred the same way. Returns (alpha (c,), predictions (c, n_test), usable (c,)):
    usable is False where a column is constant over the kept rows (the caller treats those apart)."""
    c, k = cb.shape
    n = Xr.shape[0]
    Xs = np.transpose(Xr[:, cb], (1, 2, 0))                           # (c, k, n)
    if w is None:
        nk = np.full(c, float(n))
        s = Xs.mean(axis=2)
        Xk = Xs - s[:, :, None]
        ym = np.full(c, float(ytr.mean()))
        yc = np.broadcast_to(ytr[None, :] - ym[:, None], (c, n))
    else:
        wf = w.astype(float)
        nk = wf.sum(axis=1)
        safe = np.where(nk > 0, nk, 1.0)
        s = np.einsum("ckn,cn->ck", Xs, wf) / safe[:, None]
        Xk = (Xs - s[:, :, None]) * wf[:, None, :]
        ym = (wf @ ytr) / safe
        yc = (ytr[None, :] - ym[:, None]) * wf
    sd = np.sqrt(np.einsum("ckn,ckn->ck", Xk, Xk) / np.where(nk > 0, nk, 1.0)[:, None])
    usable = np.all(sd >= MIN_STD, axis=1) & (nk >= 2)
    scale = np.where(sd > 0, sd, 1.0) if standardize else np.ones_like(sd)
    Xk = Xk / scale[:, :, None]
    if grp is not None:     # decision D-30: alpha by leaving out the scheme's unit, as _fit_steps
        mse_g = _group_mse(Xk, yc, w, grp[0], grp[1], a)
    G = np.matmul(Xk, np.transpose(Xk, (0, 2, 1)))                    # (c, k, k)
    Xty = np.matmul(Xk, yc[:, :, None])[..., 0]                       # (c, k)
    # One eigendecomposition per subset serves every alpha: with G = V diag(lam) V' and Z = V'X_S,
    # the leverage is 1/n + sum_j Z_j^2 / (lam_j + alpha) and the fit sum_j Z_j (V'X'y)_j / (lam_j + alpha).
    lam, V = np.linalg.eigh(G)
    lam = np.clip(lam, 0.0, None)
    Z = np.matmul(np.transpose(V, (0, 2, 1)), Xk)                     # (c, k, n)
    zy = np.matmul(np.transpose(V, (0, 2, 1)), Xty[:, :, None])[..., 0]
    W = 1.0 / (lam[:, None, :] + a[None, :, None])                    # (c, na, k)
    if grp is not None:
        best = mse_g.min(axis=1)                  # validate._first_min, row-wise
        ok = np.isfinite(mse_g) & (mse_g <= (best + _ALPHA_TIE * np.abs(best))[:, None])
        j = np.where(ok.any(axis=1), ok.argmax(axis=1), 0)
    else:
        inv_n = 1.0 / np.where(nk > 0, nk, 1.0)
        h = inv_n[:, None, None] + np.matmul(W, Z * Z)                # (c, na, n)
        fitted = np.matmul(W * zy[:, None, :], Z)
        with np.errstate(divide="ignore", invalid="ignore"):
            res = (yc[:, None, :] - fitted) / (1.0 - h)
            if w is not None:
                res = np.where(w[:, None, :], res, 0.0)
            mse = np.einsum("can,can->ca", res, res) * inv_n[:, None]
        mse = np.where(np.isfinite(mse), mse, np.inf)
        j = np.argmin(mse, axis=1)                # the first of equal errors, as RidgeCV chooses
    rows = np.arange(c)
    coef = np.matmul(V, (W[rows, j] * zy)[:, :, None])[..., 0]       # (c, k)
    Xt = (np.transpose(Xq[:, cb], (1, 2, 0)) - s[:, :, None]) / scale[:, :, None]
    pred = ym[:, None] + np.einsum("ck,ckn->cn", coef, Xt)
    return a[j], pred, usable


class _Acc:
    """Per subset: sums over the predicted rows of every fold, and the alpha of every fold."""

    def __init__(self, c: int, n_folds: int) -> None:
        self.sse = np.zeros(c)
        self.se = np.zeros(c)
        self.sae = np.zeros(c)
        self.n = np.zeros(c, dtype=np.int64)
        self.alpha = np.full((c, n_folds), np.nan)

    def add(self, i: int, f: int, err: np.ndarray, alpha: float) -> None:
        self.sse[i] += float(err @ err)
        self.se[i] += float(err.sum())
        self.sae[i] += float(np.abs(err).sum())
        self.n[i] += err.size
        self.alpha[i, f] = alpha


def _per_chunk(k: int, n: int, na: int) -> int:
    return max(1, int(_BATCH_MAX_BYTES // max(1, (na * (k + 4) + 4 * k + 2) * n * 8)))


def _evaluate(X: np.ndarray, y: np.ndarray, names: List[str], config: ValidationConfig,
              folds: List[Tuple[str, np.ndarray]], subsets: List[np.ndarray],
              cancel: Optional[Callable[[], bool]] = None,
              progress: Optional[Callable[[float, str], None]] = None,
              sel_groups: Optional[np.ndarray] = None, sel_outer: Optional[np.ndarray] = None) -> pd.DataFrame:
    n, m = X.shape
    a = np.asarray(config.alphas, dtype=float)
    standardize = bool(config.standardize)
    nan = np.isnan(X)
    any_nan = bool(nan.any())
    accs = [_Acc(s.shape[0], len(folds)) for s in subsets]
    total = len(folds)
    last = [0.0]
    for fi, (g, test) in enumerate(folds):
        if cancel is not None and cancel():
            raise Cancelled()
        train = np.ones(n, dtype=bool)
        train[test] = False
        tr = np.flatnonzero(train)
        Xtr = X[tr]
        ytr = y[tr]
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            med = np.nanmedian(Xtr, axis=0) if tr.size else np.zeros(m)
        med = np.where(np.isfinite(med), med, 0.0)
        Xi = np.where(np.isnan(Xtr), med[None, :], Xtr)
        mu = Xi.mean(axis=0) if tr.size else np.zeros(m)
        Xr = np.ascontiguousarray(Xi - mu)
        Xq = np.where(np.isnan(X[test]), med[None, :], X[test]) - mu
        yt = y[test]
        nan_tr = nan[tr] if any_nan else None
        nan_te = nan[test] if any_nan else None
        units = _alpha_units(config, None if sel_groups is None else sel_groups[tr],
                             None if sel_outer is None else sel_outer[tr], tr.size, [])
        grp = None
        if units is not None:
            codes = _codes(units)
            order = np.argsort(codes, kind="stable")
            grp = (order, np.searchsorted(codes[order], np.arange(int(codes.max()) + 1)))
        for si, s in enumerate(subsets):
            c, k = s.shape
            acc = accs[si]
            per = _per_chunk(k, tr.size, a.size)
            pieces = []
            if any_nan:
                # subsets that keep every training row go without the row mask (the cheaper path)
                # (only rows with a missing value can drop out: the masks are built on those rows)
                r_tr = np.flatnonzero(nan_tr.any(axis=1))
                r_te = np.flatnonzero(nan_te.any(axis=1))
                d_tr = np.all(nan_tr[r_tr][:, s], axis=2).T                      # (c, |r_tr|) dropped
                d_te = np.all(nan_te[r_te][:, s], axis=2).T
                full = ~d_tr.any(axis=1)
                for sel, masked in ((np.flatnonzero(full), False), (np.flatnonzero(~full), True)):
                    for st in range(0, sel.size, per):
                        ix = sel[st:st + per]
                        w = None
                        if masked:
                            w = np.ones((ix.size, tr.size), dtype=bool)
                            w[:, r_tr] = ~d_tr[ix]
                        kt = None
                        if d_te[ix].any():
                            kt = np.ones((ix.size, yt.size), dtype=bool)
                            kt[:, r_te] = ~d_te[ix]
                        pieces.append((ix, w, kt))
            else:
                for st in range(0, c, per):
                    pieces.append((np.arange(st, min(c, st + per)), None, None))
            for ix, w, kt in pieces:
                cb = s[ix]
                alpha, pred, usable = _stack(Xr, ytr, cb, w, a, standardize, Xq, grp)
                E = pred - yt[None, :]
                if kt is None:
                    cnt = np.full(cb.shape[0], yt.size, dtype=np.int64)
                else:
                    E = np.where(kt, E, 0.0)
                    cnt = kt.sum(axis=1)
                ok = usable & (cnt > 0)              # cnt 0: the fold does not exist for this subset
                acc.sse[ix] += np.where(ok, np.einsum("cn,cn->c", E, E), 0.0)
                acc.se[ix] += np.where(ok, E.sum(axis=1), 0.0)
                acc.sae[ix] += np.where(ok, np.abs(E).sum(axis=1), 0.0)
                acc.n[ix] += np.where(ok, cnt, 0)
                acc.alpha[ix, fi] = np.where(ok, alpha, np.nan)
                for j in np.flatnonzero(~usable):
                    _apart(Xr, ytr, cb[j], None if w is None else w[j], a, standardize, Xq, yt,
                           None if kt is None else kt[j], acc, int(ix[j]), fi, grp)
        if progress is not None:
            now = time.perf_counter()
            if now - last[0] >= 0.05 or fi + 1 == total:
                last[0] = now
                progress((fi + 1) / float(total), "fold %d of %d" % (fi + 1, total))
    if cancel is not None and cancel():
        raise Cancelled()
    rows = []
    for si, s in enumerate(subsets):
        acc = accs[si]
        for i in range(s.shape[0]):
            yk = y[~np.all(nan[:, s[i]], axis=1)] if any_nan else y
            sst = float(np.sum((yk - yk.mean()) ** 2)) if yk.size else 0.0
            nn = int(acc.n[i])
            fa = acc.alpha[i]
            rows.append({
                "features": ";".join(names[j] for j in s[i]),
                "k": int(s.shape[1]),
                "r2": 1.0 - acc.sse[i] / sst if (sst > 0 and nn) else float("nan"),
                "rmse": float(np.sqrt(acc.sse[i] / nn)) if nn else float("nan"),
                "mae": float(acc.sae[i] / nn) if nn else float("nan"),
                "bias": float(acc.se[i] / nn) if nn else float("nan"),
                "alpha": float(np.median(fa[np.isfinite(fa)])) if np.isfinite(fa).any() else float("nan"),
            })
    return pd.DataFrame(rows, columns=COLUMNS[:-1])


def _apart(Xr, ytr, cols, w, a, standardize, Xq, yt, kt, acc, i, fi, grp=None) -> None:
    """A subset with a column constant over its kept training rows: as `_fit_steps`, that column is
    left out (and with none left, or fewer than 2 rows, the fold predicts the training mean)."""
    keep = np.ones(Xr.shape[0], dtype=bool) if w is None else w
    yk = ytr[keep]
    te = np.ones(Xq.shape[0], dtype=bool) if kt is None else kt
    if not te.any():
        return
    cols = np.asarray(cols, dtype=np.int64)
    Xs = Xr[keep][:, cols]
    sd = Xs.std(axis=0) if yk.size else np.zeros(cols.size)
    use = cols[sd >= MIN_STD]
    if use.size == 0 or yk.size < 2:
        ym = float(yk.mean()) if yk.size else 0.0
        acc.add(i, fi, np.full(int(te.sum()), ym) - yt[te], float("nan"))
        return
    alpha, pred, _ = _stack(Xr, ytr, use[None, :], None if w is None else w[None, :], a, standardize, Xq, grp)
    acc.add(i, fi, pred[0][te] - yt[te], float(alpha[0]))
