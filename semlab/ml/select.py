"""Automatic feature selection inside one training fold (contracts 2.3).

`select_features` sees imputed and scaled *train* rows only; the validation code calls it once per
fold, so the held-out group never influences what is selected.
"""
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from .errors import MlError

METHODS = ("none", "auto", "forward", "best")
FORWARD_DEFAULT_MAX = 20
BEST_DEFAULT_MAX = 4        # 'best' without n_features tries the sizes 1 .. max_features (default 4)
BEST_MAX_SUBSETS = 5000     # more subsets than this: 'best' is 'forward', with a note
AUTO_TOLERANCE = 0.02       # keep the smallest k whose LOO error is within 2 % of the lowest
FORWARD_MIN_GAIN = 0.01     # stop forward selection when the best addition gains less than 1 %
# Decision D-34: after auto picks the top k, features are dropped one at a time while the inner error
# stays within one standard error of the lowest inner error seen; the margin is never below
# PRUNE_FLOOR (relative MSE), and with fewer than PRUNE_MIN_UNITS held-out units the floor alone is used.
PRUNE_FLOOR = 0.02
PRUNE_MIN_UNITS = 10       # the one-standard-error rule is read on 10 or more folds; fewer: the floor
# W3-ml-e25-fold: the nested prune repeats its fixed-order pass until a pass drops nothing. False gives
# the single pass of D-36 as first built (kept for tests and probes that show the difference).
_PRUNE_REPEAT = True


@dataclass
class SelectionConfig:
    method: str = "auto"                 # 'none' | 'auto' | 'forward' | 'best'
    max_features: Optional[int] = None   # cap on what is kept; None: no cap beyond the method's own
    corr_prune: float = 0.98             # |r| above which one of two features is dropped (auto, forward, best)
    k_grid: Tuple[int, ...] = (1, 2, 3, 5, 8, 12, 20, 30)   # sizes tried by 'auto'
    n_features: Optional[int] = None     # exactly this many (auto, forward, best); fewer only when the
                                         # pool is smaller after pruning
    # Features every fold keeps whatever the method (decision D-32: the main feature), counted in
    # n_features and max_features; more names than those: all of them are kept, with a note.
    keep: Tuple[str, ...] = ()
    # Decision D-34 (auto only, not with n_features): prune the chosen top k backwards, dropping the
    # feature whose removal costs least while the inner error stays within max(one standard error over
    # the held-out units, prune_floor x the lowest inner error) of the lowest inner error seen.
    prune: bool = True
    prune_floor: float = PRUNE_FLOOR
    # Decision D-36 (auto only, not with n_features): the inner error that chooses k and that pruning
    # reads is that of the whole ranking: for each held-out unit the |r| ranking is redone on the other
    # units, so a unit never helps choose the features it scores. False: one ranking on all training
    # rows, as before D-36 (a record stored before D-36 reads back False).
    nested_rank: bool = True


def _abs_corr_with(X: np.ndarray, y: np.ndarray) -> np.ndarray:
    """|Pearson r| of every column of X with y; 0 where a column or y has no spread."""
    xc = X - X.mean(axis=0)
    yc = y - y.mean()
    num = xc.T @ yc
    den = np.sqrt((xc * xc).sum(axis=0)) * np.sqrt(float(yc @ yc))
    with np.errstate(divide="ignore", invalid="ignore"):
        r = np.where(den > 1e-300, num / np.where(den > 1e-300, den, 1.0), 0.0)
    r = np.abs(r)
    r[~np.isfinite(r)] = 0.0
    return r


def _rank(X: np.ndarray, y: np.ndarray) -> List[int]:
    """Columns by |r| with y, descending; ties keep the given order."""
    r = _abs_corr_with(X, y)
    return [int(i) for i in np.argsort(-r, kind="stable")]


def _prune(X: np.ndarray, order: Sequence[int], threshold: float) -> List[int]:
    """Walk `order` and drop a column whose |r| with an already kept column exceeds `threshold`."""
    order = list(order)
    if len(order) <= 1 or threshold is None or threshold >= 1.0:
        return order
    sub = X[:, order]
    xc = sub - sub.mean(axis=0)
    norm = np.sqrt((xc * xc).sum(axis=0))
    safe = np.where(norm > 1e-300, norm, 1.0)
    z = xc / safe
    z[:, norm <= 1e-300] = 0.0
    corr = np.abs(z.T @ z)
    kept_pos = []   # positions into `order`
    for pos in range(len(order)):
        if kept_pos and float(corr[pos, kept_pos].max()) > threshold:
            continue
        kept_pos.append(pos)
    return [order[p] for p in kept_pos]


def _ridgecv_loo_mse(X: np.ndarray, y: np.ndarray, alphas: Sequence[float]) -> float:
    """Leave-one-out mean squared error of RidgeCV(alphas) on (X, y): -best_score_."""
    from sklearn.linear_model import RidgeCV
    model = RidgeCV(alphas=tuple(float(a) for a in alphas)).fit(X, y)
    return float(-model.best_score_)


def loo_mse_fast(X: np.ndarray, y: np.ndarray, alphas: Sequence[float]) -> float:
    """The same number as `_ridgecv_loo_mse` (RidgeCV's efficient leave-one-out with an unpenalised
    intercept, best alpha of the grid), computed with one SVD for the whole grid. Used by `forward`,
    which scores many candidate sets; tests/ml prove it equals RidgeCV's -best_score_."""
    n = X.shape[0]
    yc = y - y.mean()
    if X.shape[1] == 0:
        return float(np.mean((yc * n / (n - 1.0)) ** 2))
    xc = X - X.mean(axis=0)
    u, s, _ = np.linalg.svd(xc, full_matrices=False)
    s2 = s * s
    a = np.asarray(alphas, dtype=float)
    d = s2[None, :] / (s2[None, :] + a[:, None])            # (n_alpha, r)
    uy = u.T @ yc                                           # (r,)
    fitted = u @ (d * uy[None, :]).T                        # (n, n_alpha)
    h = 1.0 / n + (u * u) @ d.T                             # (n, n_alpha)
    with np.errstate(divide="ignore", invalid="ignore"):
        res = (yc[:, None] - fitted) / (1.0 - h)
    mse = np.mean(res * res, axis=0)
    mse = mse[np.isfinite(mse)]
    if mse.size == 0:
        return float("inf")
    return float(mse.min())


def _baseline_loo_mse(y: np.ndarray) -> float:
    n = y.shape[0]
    yc = y - y.mean()
    return float(np.mean((yc * n / (n - 1.0)) ** 2))


class _RowLoo:
    """Leave-one-row-out MSE of RidgeCV(alphas) (best alpha, unpenalised intercept) for any column
    subset, from one centring and one feature-by-feature Gram matrix per fold. Per subset: an
    eigendecomposition of its k-by-k Gram block and one n-by-k projection; never an n-by-n matrix.
    Equals RidgeCV's -best_score_ (tests/ml/test_select.py)."""

    def __init__(self, X: np.ndarray, y: np.ndarray, alphas: Sequence[float]) -> None:
        self.n = X.shape[0]
        self.Xc = X - X.mean(axis=0)
        self.yc = y - y.mean()
        self.G = self.Xc.T @ self.Xc
        self.Xty = self.Xc.T @ self.yc
        self.a = np.asarray(alphas, dtype=float)

    def _res2(self, cols: Sequence[int]) -> np.ndarray:
        """Squared leave-one-row-out residuals (n, n_alpha) of the ridge on `cols`."""
        n = self.n
        cols = list(cols)
        if not cols:
            r = self.yc * n / (n - 1.0)
            return np.repeat((r * r)[:, None], self.a.size, axis=1)
        lam, V = np.linalg.eigh(self.G[np.ix_(cols, cols)])
        lam = np.clip(lam, 0.0, None)
        Z = self.Xc[:, cols] @ V                                # (n, k)
        zy = V.T @ self.Xty[cols]                               # (k,)
        w = 1.0 / (lam[None, :] + self.a[:, None])              # (n_alpha, k)
        fitted = Z @ (w * zy[None, :]).T                        # (n, n_alpha)
        h = 1.0 / n + (Z * Z) @ w.T                             # (n, n_alpha)
        with np.errstate(divide="ignore", invalid="ignore"):
            res = (self.yc[:, None] - fitted) / (1.0 - h)
        return res * res

    def score(self, cols: Sequence[int]) -> float:
        n = self.n
        if n < 3:
            return float("inf")
        cols = list(cols)
        if not cols:
            return _baseline_loo_mse(self.yc)
        mse = np.mean(self._res2(cols), axis=0)
        mse = mse[np.isfinite(mse)]
        return float(mse.min()) if mse.size else float("inf")

    def unit_errors(self, cols: Sequence[int]) -> Tuple[float, np.ndarray, np.ndarray]:
        """(MSE at the best alpha, the squared error of each held-out row there, the rows' weights 1/n)."""
        n = self.n
        w = np.full(n, 1.0 / max(1, n))
        if n < 3:
            return float("inf"), np.full(n, np.inf), w
        r2 = self._res2(cols)
        mse = np.mean(r2, axis=0)
        ok = np.isfinite(mse)
        if not ok.any():
            return float("inf"), np.full(n, np.inf), w
        i = int(np.flatnonzero(ok)[np.argmin(mse[ok])])
        return float(mse[i]), r2[:, i].copy(), w

    def drop_one_units(self, cols: Sequence[int]) -> Tuple[np.ndarray, np.ndarray]:
        """For each j of `cols`: the score of `cols` without j and its squared error per row at its best
        alpha ((k,), (k, n)), as score_many_units of the k subsets, from one batched inverse per alpha:
        with A = X_S'X_S + alpha I and U = X_S A^-1, dropping j changes the fit by -U[:, j] beta_j / A^-1_jj
        and the leverage by -U[:, j]^2 / A^-1_jj."""
        cols = list(cols)
        k = len(cols)
        n = self.n
        if n < 3 or k == 0:
            return np.full(k, np.inf), np.full((k, n), np.inf)
        Xs = self.Xc[:, cols]
        Gs = self.G[np.ix_(cols, cols)]
        b = self.Xty[cols]
        best = np.full(k, np.inf)
        units = np.full((k, n), np.inf)
        per = max(1, int(_BATCH_MAX_BYTES // max(1, 4 * n * k * 8)))
        for s in range(0, self.a.size, per):
            al = self.a[s:s + per]
            A = Gs[None, :, :] + al[:, None, None] * np.eye(k)[None, :, :]
            Ainv = _chol_solve_batched(A[:, None, :, :], np.broadcast_to(np.eye(k), A.shape).copy())
            beta = Ainv @ b                                                       # (na', k)
            U = np.matmul(Xs[None, :, :], Ainv)                                   # (na', n, k), one product
            fitted = beta @ Xs.T                                                  # (na', n)
            h = 1.0 / n + (U * Xs[None, :, :]).sum(axis=2)
            djj = np.diagonal(Ainv, axis1=1, axis2=2)                             # (na', k)
            with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
                # dropping j: fit - U_j beta_j / d_j, leverage h - U_j^2 / d_j
                num = U * (beta / djj)[:, None, :]                                # (na', n, k)
                num += (self.yc[None, :] - fitted)[:, :, None]                    # residual after the drop
                U *= U
                U /= djj[:, None, :]
                U += (1.0 - h)[:, :, None]                                        # 1 - leverage after the drop
                num /= U                                                          # the LOO residual
                num *= num
                r2 = num
                m = r2.mean(axis=1)                                               # (na', k)
            m = np.where(np.isfinite(m), m, np.inf)
            for q in range(al.size):        # a handful of alphas; numpy elementwise only
                better = m[q] < best
                best = np.where(better, m[q], best)
                units[better] = r2[q][:, better].T
        return best, units

    def score_many_units(self, combos: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        """score_many, and each subset's squared error per held-out row at its best alpha (c, n)."""
        combos = np.asarray(combos, dtype=np.int64)
        c, k = combos.shape
        n = self.n
        if n < 3 or k == 0:
            m = np.full((c, n), np.inf) if n < 3 else np.repeat(self.unit_errors([])[1][None, :], c, axis=0)
            return m.mean(axis=1) if n else np.full(c, np.inf), m
        per = max(1, int(_BATCH_MAX_BYTES // max(1, 3 * self.a.size * k * n * 8)))
        out = np.empty(c)
        units = np.empty((c, n))
        for s in range(0, c, per):
            out[s:s + per], units[s:s + per] = _row_loo_many(self.Xc, self.yc, self.G, self.Xty, self.a,
                                                            combos[s:s + per], units=True)
        return out, units

    def score_many(self, combos: np.ndarray) -> np.ndarray:
        """score() of every row of `combos` (c, k), in stacks that fit _BATCH_MAX_BYTES."""
        combos = np.asarray(combos, dtype=np.int64)
        c, k = combos.shape
        if self.n < 3:
            return np.full(c, np.inf)
        if k == 0:
            return np.full(c, _baseline_loo_mse(self.yc))
        per = max(1, int(_BATCH_MAX_BYTES // max(1, 3 * self.a.size * k * self.n * 8)))
        out = np.empty(c)
        for s in range(0, c, per):
            out[s:s + per] = _row_loo_many(self.Xc, self.yc, self.G, self.Xty, self.a, combos[s:s + per])
        return out

    def start_forward(self) -> Optional["_KernelForward"]:
        """The kernel-form forward search for few rows (the dies of a DIE-level fold), else None."""
        if self.n > _KERNEL_MAX_ROWS or self.n < 3:
            return None
        return _KernelForward(self)


# Above this many rows forward scores one set at a time (an n-by-n kernel per alpha would be too large).
_KERNEL_MAX_ROWS = 1500


class _KernelForward:
    """Forward selection's leave-one-row-out scores in kernel form, for few rows.

    With centred X_S and A = X_S X_S' + alpha I, the ridge hat matrix with an unpenalised intercept is
    H = 11'/n + I - alpha A^-1, so the leave-one-out residual is alpha (A^-1 y)_i / (alpha A^-1_ii - 1/n)
    (y centred). A^-1 is kept for every alpha and updated by Sherman-Morrison when a column joins the
    set; all candidates of a step are scored by one rank-one update each, in one product. No
    decomposition at all: tiny LAPACK calls are what a busy multithreaded BLAS makes slow.
    Exact, like _RowLoo.score (tests/ml/test_select.py)."""

    def __init__(self, base: "_RowLoo") -> None:
        self.Xc = base.Xc
        self.yc = base.yc
        self.a = base.a
        n = base.n
        self.n = n
        self.Ainv = np.eye(n)[None, :, :] / self.a[:, None, None]      # (na, n, n), empty set

    def scores(self, cands: Sequence[int]) -> np.ndarray:
        """The score of the current set plus c, for every c of `cands`."""
        X = self.Xc[:, list(cands)]                                   # (n, C)
        a = self.a[:, None, None]
        u = np.matmul(self.Ainv, X[None, :, :])                       # (na, n, C): A^-1 x_c
        s = 1.0 + np.einsum("nc,anc->ac", X, u)                       # (na, C)
        a0y = np.matmul(self.Ainv, self.yc)                           # (na, n)
        diag0 = np.diagonal(self.Ainv, axis1=1, axis2=2)              # (na, n)
        uty = np.einsum("anc,n->ac", u, self.yc)
        ainv_y = a0y[:, :, None] - u * (uty / s)[:, None, :]
        ainv_d = diag0[:, :, None] - u * u / s[:, None, :]
        with np.errstate(divide="ignore", invalid="ignore"):
            res = a * ainv_y / (a * ainv_d - 1.0 / self.n)
        mse = np.mean(res * res, axis=1)                              # (na, C)
        mse = np.where(np.isfinite(mse), mse, np.inf)
        return mse.min(axis=0)

    def add(self, c: int) -> None:
        x = self.Xc[:, c]
        u = np.matmul(self.Ainv, x)                                   # (na, n)
        s = 1.0 + u @ x                                               # (na,)
        self.Ainv = self.Ainv - u[:, :, None] * u[:, None, :] / s[:, None, None]


# Per-group statistics take n_groups * m * m floats; beyond this many bytes the row score is used.
_GROUP_STATS_MAX_BYTES = 256 * 1024 * 1024
# One batched solve holds n_alpha * n_groups * (k+1)^2 floats; beyond this the alphas go one by one.
_BATCH_MAX_BYTES = 64 * 1024 * 1024


def _chol_batched(M: np.ndarray) -> np.ndarray:
    """Lower Cholesky factors of a stack of small symmetric matrices (..., K, K), in plain numpy; a
    pivot that is not positive gives NaN (see _chol_solve_batched). With more rows than columns
    (..., K + r, K), the lower K columns of [[A], [B]] (A symmetric K x K): L of A and below it
    B L^-T, i.e. the rows (L^-1 b)' of each row b of B."""
    K = M.shape[-1]
    R = M.shape[-2]
    L = np.zeros_like(M)
    for j in range(K):
        lj = L[..., j, :j]
        d = M[..., j, j] - np.einsum("...k,...k->...", lj, lj)
        tol = 1e-12 * np.abs(M[..., j, j]) + 1e-300
        dj = np.sqrt(np.where(d > tol, d, np.nan))
        L[..., j, j] = dj
        if j + 1 < R:
            L[..., j + 1:, j] = (M[..., j + 1:, j] - np.einsum("...ik,...k->...i", L[..., j + 1:, :j], lj)) \
                / dj[..., None]
    return L


def _chol_rows(M: np.ndarray) -> np.ndarray:
    """_chol_batched of a stack (..., K + r, K), the pivots' sums of squares carried along instead of
    summed again at each column (one product per column instead of two: this runs once per fold on a
    stack of rows by alphas, where the call count, not the arithmetic, sets the time)."""
    R, K = M.shape[-2:]
    L = np.zeros_like(M)
    s = np.zeros(M.shape[:-2] + (K,))
    ar = np.arange(K)
    tol = 1e-12 * np.abs(M[..., ar, ar]) + 1e-300
    for j in range(K):
        d = M[..., j, j] - s[..., j]
        dj = np.sqrt(np.where(d > tol[..., j], d, np.nan))
        L[..., j, j] = dj
        if j + 1 < R:
            if j:
                col = (M[..., j + 1:, j] - np.einsum("...ik,...k->...i", L[..., j + 1:, :j], L[..., j, :j])) \
                    / dj[..., None]
            else:
                col = M[..., 1:, 0] / dj[..., None]
            L[..., j + 1:, j] = col
            if j + 1 < K:
                s[..., j + 1:] += col[..., :K - j - 1] ** 2
    return L


def _forward_rows(L: np.ndarray, X: np.ndarray) -> np.ndarray:
    """L^-1 applied to columns: L (..., K, K) lower, X (..., K, n) -> (..., K, n)."""
    K = L.shape[-1]
    lead = np.broadcast(L[..., 0, 0], X[..., 0, 0]).shape
    Z = np.empty(lead + (K, X.shape[-1]))
    for j in range(K):
        acc = X[..., j, :]
        if j:
            acc = acc - np.einsum("...l,...ln->...n", L[..., j, :j], Z[..., :j, :])
        Z[..., j, :] = acc / L[..., j, j][..., None]
    return Z


def _row_loo_many(Xc: np.ndarray, yc: np.ndarray, G: np.ndarray, Xty: np.ndarray, a: np.ndarray,
                  combos: np.ndarray, units: bool = False):
    """Leave-one-row-out MSE of RidgeCV (best alpha of `a`, unpenalised intercept) of every subset in
    `combos` (c, k), from the centred columns, their Gram matrix and X'y, all subsets in one stack:
    with M = X_S'X_S + alpha I = LL' and z_i = L^-1 x_i, the leverage is 1/n + |z_i|^2 and the fit
    z_i' L^-1 X_S'y. Equals _RowLoo.score per subset; plain numpy, no LAPACK call per subset."""
    combos = np.asarray(combos, dtype=np.int64)
    c, k = combos.shape
    n = Xc.shape[0]
    na = a.size
    Gs = G[combos[:, :, None], combos[:, None, :]]                       # (c, k, k)
    M = Gs[:, None, :, :] + a[None, :, None, None] * np.eye(k)[None, None, :, :]
    L = _chol_batched(M)                                                 # (c, na, k, k)
    b = np.broadcast_to(Xty[combos][:, None, :, None], (c, na, k, 1))
    q = _forward_rows(L, b)[..., 0]                                      # (c, na, k)
    Xs = np.transpose(Xc[:, combos], (1, 2, 0))                          # (c, k, n)
    Z = _forward_rows(L, Xs[:, None, :, :])                              # (c, na, k, n)
    h = 1.0 / n + np.einsum("cakn,cakn->can", Z, Z)
    fitted = np.einsum("cakn,cak->can", Z, q)
    with np.errstate(divide="ignore", invalid="ignore"):
        res = (yc[None, None, :] - fitted) / (1.0 - h)
        mse = np.mean(res * res, axis=2)                                 # (c, na)
    mse = np.where(np.isfinite(mse), mse, np.inf)
    if not units:
        return mse.min(axis=1)
    i = np.argmin(mse, axis=1)                                           # (c,) the first lowest alpha
    r = res[np.arange(c), i]                                             # (c, n)
    return mse.min(axis=1), r * r


def row_mse_alphas(X: np.ndarray, y: np.ndarray, alphas: Sequence[float]) -> np.ndarray:
    """The leave-one-row-out MSE of the ridge on all columns of X for each alpha given (inf where it
    cannot be computed): RidgeCV's own error curve. Called once per fit (not per candidate): one
    k-square eigh, one n-by-k projection that every alpha reads, as _RowLoo.score does."""
    n, k = X.shape
    a = np.asarray(alphas, dtype=float)
    if n < 3 or k == 0:
        return np.full(a.size, np.inf)
    Xc = X - X.mean(axis=0)
    yc = y - y.mean()
    lam, V = np.linalg.eigh(Xc.T @ Xc)
    lam = np.clip(lam, 0.0, None)
    Z = Xc @ V                                                  # (n, k)
    zy = Z.T @ yc                                               # (k,)
    w = 1.0 / (lam[None, :] + a[:, None])                       # (n_alpha, k)
    fitted = Z @ (w * zy[None, :]).T                            # (n, n_alpha)
    h = 1.0 / n + (Z * Z) @ w.T                                 # (n, n_alpha)
    with np.errstate(divide="ignore", invalid="ignore"):
        res = (yc[:, None] - fitted) / (1.0 - h)
        mse = np.mean(res * res, axis=0)
    return np.where(np.isfinite(mse), mse, np.inf)


def _chol_solve_batched(M: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Solve M x = b for a stack of small symmetric positive definite matrices (..., K, K), b (..., K).

    Plain numpy (a loop over K, vectorised over the stack): a multithreaded BLAS spends far more time
    waking its threads than working on matrices this small, many times over when the machine is busy
    (measured: one 41-square LAPACK solve 1.08 ms with OpenBLAS threads, 0.01 ms with one thread; this
    function solves 49 of them in about 1 ms either way). A pivot that is not positive gives NaN."""
    K = M.shape[-1]
    L = np.zeros_like(M)
    for j in range(K):
        lj = L[..., j, :j]
        d = M[..., j, j] - np.einsum("...k,...k->...", lj, lj)
        tol = 1e-12 * np.abs(M[..., j, j]) + 1e-300
        dj = np.sqrt(np.where(d > tol, d, np.nan))
        L[..., j, j] = dj
        if j + 1 < K:
            L[..., j + 1:, j] = (M[..., j + 1:, j] - np.einsum("...ik,...k->...i", L[..., j + 1:, :j], lj)) \
                / dj[..., None]
    z = np.empty_like(b)
    for j in range(K):
        z[..., j] = (b[..., j] - np.einsum("...k,...k->...", L[..., j, :j], z[..., :j])) / L[..., j, j]
    x = np.empty_like(b)
    for j in range(K - 1, -1, -1):
        x[..., j] = (z[..., j] - np.einsum("...k,...k->...", L[..., j + 1:, j], x[..., j + 1:])) / L[..., j, j]
    return x


class _GroupLoo:
    """Leave-one-GROUP-out MSE of ridge (unpenalised intercept, best alpha of the grid) for any column
    subset, computed exactly from per-group sufficient statistics (X_g'X_g, X_g'y_g, sums), so a
    candidate set costs n_alpha batched (k+1)-square solves per group and nothing of size n.

    Used inside a training fold with the dies as groups: a feature constant within a die (an image
    feature joined by site, a die aggregate) can then only score by predicting dies it has not seen,
    whereas a leave-one-row-out score lets the 599 other rows of the same die vouch for it."""

    def __init__(self, X: np.ndarray, y: np.ndarray, groups: np.ndarray, alphas: Sequence[float]) -> None:
        n, m = X.shape
        self.n = n
        self.a = np.asarray(alphas, dtype=float)
        Xc = X - X.mean(axis=0)
        yc = y - y.mean()
        _, codes = np.unique(np.asarray(groups), return_inverse=True)
        order = np.argsort(codes, kind="stable")
        sc = codes[order]
        n_groups = int(sc[-1]) + 1 if n else 0
        bounds = np.searchsorted(sc, np.arange(n_groups + 1))
        self.n_groups = n_groups
        A = np.empty((n_groups, m, m))
        S = np.empty((n_groups, m))
        B = np.empty((n_groups, m))
        Ys = np.empty(n_groups)
        C = np.empty(n_groups)
        for g in range(n_groups):
            rows = order[bounds[g]:bounds[g + 1]]
            xg = Xc[rows]
            yg = yc[rows]
            A[g] = xg.T @ xg
            S[g] = xg.sum(axis=0)
            B[g] = xg.T @ yg
            Ys[g] = yg.sum()
            C[g] = yg @ yg
        self.A, self.S, self.B, self.Ys, self.C = A, S, B, Ys, C
        self.N = np.diff(bounds).astype(float)

    def score(self, cols: Sequence[int]) -> float:
        mse = self.mse_alphas(cols)
        mse = mse[np.isfinite(mse)]
        return float(mse.min()) if mse.size else float("inf")

    def mse_alphas(self, cols: Sequence[int]) -> np.ndarray:
        """The leave-one-group-out MSE of the ridge on `cols` for every alpha of the grid (inf where
        it cannot be computed): what alpha_by='scheme' chooses the alpha from (decision D-30)."""
        sse = self._sse_alphas(cols)
        with np.errstate(invalid="ignore", over="ignore"):
            mse = sse.sum(axis=1) / self.n
        return np.where(np.isfinite(mse), mse, np.inf)

    def unit_errors(self, cols: Sequence[int]) -> Tuple[float, np.ndarray, np.ndarray]:
        """(MSE at the best alpha, each held-out group's mean squared error m_g there, the weights
        w_g = n_g / n): the MSE is sum_g w_g m_g."""
        sse = self._sse_alphas(cols)
        with np.errstate(invalid="ignore", over="ignore"):
            mse = sse.sum(axis=1) / self.n
        ok = np.isfinite(mse)
        w = self.N / float(self.n)
        if not ok.any():
            return float("inf"), np.full(self.n_groups, np.inf), w
        i = int(np.flatnonzero(ok)[np.argmin(mse[ok])])
        return float(mse[i]), sse[i] / self.N, w

    def score_many_units(self, combos: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        """score_many, and each subset's m_g per held-out group at its best alpha (c, G)."""
        return self._score_many(combos, units=True)

    def drop_one_units(self, cols: Sequence[int]) -> Tuple[np.ndarray, np.ndarray]:
        """For each j of `cols`: the score of `cols` without j and its m_g per group at its best alpha,
        ((k,), (k, G)), exactly as score_many_units of the k subsets, from one batched inverse of the
        leave-one-group-out normal equations: dropping variable j from M beta = R gives
        beta - Minv[:, j] beta_j / Minv[j, j]."""
        cols = list(cols)
        k = len(cols)
        k1 = k + 1
        G = self.n_groups
        aug = np.empty((G, k1, k1))
        aug[:, 0, 0] = self.N
        sg = self.S[:, cols]
        aug[:, 0, 1:] = sg
        aug[:, 1:, 0] = sg
        aug[:, 1:, 1:] = self.A[:, cols][:, :, cols]
        bg = np.empty((G, k1))
        bg[:, 0] = self.Ys
        bg[:, 1:] = self.B[:, cols]
        M = aug.sum(axis=0)[None, :, :] - aug
        R = bg.sum(axis=0)[None, :] - bg
        pen = np.ones(k1)
        pen[0] = 0.0
        P = np.diag(pen)
        idx = np.arange(1, k1)
        na = self.a.size
        per = max(1, int(_BATCH_MAX_BYTES // max(1, 3 * G * k * k1 * 8)))
        mse = np.full((na, k), np.inf)
        sse_all = np.empty((na, G, k))
        for s in range(0, na, per):
            al = self.a[s:s + per]
            Ma = M[None, :, :, :] + al[:, None, None, None] * P[None, None, :, :]     # (na', G, K, K)
            eye = np.broadcast_to(np.eye(k1), Ma.shape).copy()
            Minv = _chol_solve_batched(Ma[:, :, None, :, :], eye)                   # rows of M^-1
            beta = np.einsum("agij,gj->agi", Minv, R)                                 # (na', G, K)
            djj = Minv[:, :, idx, idx]                                                # (na', G, k)
            coef = beta[:, :, idx] / djj
            # beta without j, for every j: (na', G, k, K)
            bd = beta[:, :, None, :] - np.transpose(Minv[:, :, :, idx], (0, 1, 3, 2)) * coef[..., None]
            t = np.einsum("agjp,gpq->agjq", bd, aug)
            sse = (self.C[None, :, None] - 2.0 * np.einsum("agjp,gp->agj", bd, bg)
                   + np.einsum("agjq,agjq->agj", t, bd))
            sse_all[s:s + per] = sse
            with np.errstate(invalid="ignore", over="ignore"):
                m = sse.sum(axis=1) / self.n
            mse[s:s + per] = np.where(np.isfinite(m), m, np.inf)
        i = np.argmin(mse, axis=0)                                                    # (k,)
        units = sse_all[i, :, np.arange(k)] / self.N[None, :]                         # (k, G)
        return mse[i, np.arange(k)], units

    def _sse_alphas(self, cols: Sequence[int]) -> np.ndarray:
        """Per alpha and held-out group, the squared error of the group's rows (n_alpha, G)."""
        cols = list(cols)
        k1 = len(cols) + 1
        G = self.n_groups
        aug = np.empty((G, k1, k1))
        aug[:, 0, 0] = self.N
        if cols:
            sg = self.S[:, cols]
            aug[:, 0, 1:] = sg
            aug[:, 1:, 0] = sg
            aug[:, 1:, 1:] = self.A[:, cols][:, :, cols]
        bg = np.empty((G, k1))
        bg[:, 0] = self.Ys
        if cols:
            bg[:, 1:] = self.B[:, cols]
        M = aug.sum(axis=0)[None, :, :] - aug                   # statistics without group g
        R = bg.sum(axis=0)[None, :] - bg
        pen = np.ones(k1)
        pen[0] = 0.0                                            # the intercept is not penalised
        P = np.diag(pen)
        if self.a.size * G * k1 * k1 * 8 <= _BATCH_MAX_BYTES:
            chunks = [np.arange(self.a.size)]
        else:
            chunks = [np.arange(i, i + 1) for i in range(self.a.size)]
        out = np.full((self.a.size, G), np.inf)
        for ix in chunks:
            alphas = self.a[ix]
            Ma = M[None, :, :, :] + alphas[:, None, None, None] * P[None, None, :, :]   # (na, G, K, K)
            beta = _chol_solve_batched(Ma, np.broadcast_to(R, (alphas.size,) + R.shape).copy())
            quad = np.einsum("agi,agi->ag", beta, np.einsum("gij,agj->agi", aug, beta))
            out[ix] = self.C[None, :] - 2.0 * np.einsum("agi,gi->ag", beta, bg) + quad
        return out

    def score_many(self, combos: np.ndarray) -> np.ndarray:
        """score() of every row of `combos` (c, k), all subsets of a stack in one batched solve."""
        return self._score_many(combos, units=False)

    def _score_many(self, combos: np.ndarray, units: bool):
        combos = np.asarray(combos, dtype=np.int64)
        c, k = combos.shape
        if k == 0:
            m0, mg0, _ = self.unit_errors([])
            if units:
                return np.full(c, m0), np.repeat(mg0[None, :], c, axis=0)
            return np.full(c, self.score([]))
        k1 = k + 1
        G = self.n_groups
        na = self.a.size
        per = max(1, int(_BATCH_MAX_BYTES // max(1, 4 * na * G * k1 * k1 * 8)))
        pen = np.ones(k1)
        pen[0] = 0.0
        P = np.diag(pen)
        out = np.empty(c)
        m_units = np.empty((c, G)) if units else None
        for s in range(0, c, per):
            cb = combos[s:s + per]
            cc = cb.shape[0]
            aug = np.empty((cc, G, k1, k1))
            aug[:, :, 0, 0] = self.N[None, :]
            sg = np.transpose(self.S[:, cb], (1, 0, 2))                        # (cc, G, k)
            aug[:, :, 0, 1:] = sg
            aug[:, :, 1:, 0] = sg
            aug[:, :, 1:, 1:] = np.transpose(self.A[:, cb[:, :, None], cb[:, None, :]], (1, 0, 2, 3))
            bg = np.empty((cc, G, k1))
            bg[:, :, 0] = self.Ys[None, :]
            bg[:, :, 1:] = np.transpose(self.B[:, cb], (1, 0, 2))
            M = aug.sum(axis=1)[:, None, :, :] - aug                           # (cc, G, K, K)
            R = bg.sum(axis=1)[:, None, :] - bg
            Ma = M[:, None] + self.a[None, :, None, None, None] * P             # (cc, na, G, K, K)
            beta = _chol_solve_batched(Ma, np.broadcast_to(R[:, None], (cc, na, G, k1)).copy())
            quad = np.einsum("cagi,cagi->cag", beta, np.einsum("cgij,cagj->cagi", aug, beta))
            sse = self.C[None, None, :] - 2.0 * np.einsum("cagi,cgi->cag", beta, bg) + quad
            mse = sse.sum(axis=2) / self.n                                      # (cc, na)
            mse = np.where(np.isfinite(mse), mse, np.inf)
            out[s:s + cc] = mse.min(axis=1)
            if units:
                i = np.argmin(mse, axis=1)                                      # the first lowest alpha
                m_units[s:s + cc] = sse[np.arange(cc), i] / self.N[None, :]
        return (out, m_units) if units else out


def _scorer(X: np.ndarray, y: np.ndarray, alphas: Sequence[float], groups: Optional[np.ndarray]):
    """The group score when there are groups worth leaving out, else the row score."""
    if groups is not None:
        groups = np.asarray(groups)
        n, m = X.shape
        n_groups = len(np.unique(groups)) if n else 0
        if 3 <= n_groups <= n // 2 and n_groups * (m + 1) * (m + 1) * 8 <= _GROUP_STATS_MAX_BYTES:
            return _GroupLoo(X, y, groups, alphas)
    return _RowLoo(X, y, alphas)


# ------------------------------------------------------------------ decision D-36: the ranking per unit

_VAR_REL_TOL = 1e-12        # a variance from sums below this share of the raw sum of squares is 0 (R-81)


def _abs_corr_from_sums(sx, sxx, sxy, sy, syy, n_other) -> np.ndarray:
    """|Pearson r| per unit and column from the sums over the OTHER units' rows: sx, sxx, sxy (U, m),
    sy, syy, n_other (U,). 0 where a column or y has no spread there (relative tolerance, R-81)."""
    nn = np.maximum(n_other, 1.0)[:, None]
    with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
        cov = sxy - sx * sy[:, None] / nn
        vx = sxx - sx * sx / nn
        vy = (syy - sy * sy / nn[:, 0])[:, None]
        ok = (vx > _VAR_REL_TOL * np.abs(sxx) + 1e-300) & (vy > _VAR_REL_TOL * np.abs(syy)[:, None] + 1e-300)
        r = np.where(ok, np.abs(cov) / np.sqrt(np.where(ok, vx * vy, 1.0)), 0.0)
    r[~np.isfinite(r)] = 0.0
    return r


def _x_dup(X: np.ndarray, threshold: Optional[float]) -> Optional[np.ndarray]:
    """(m, m) bool: |r| between two columns above corr_prune, over all the rows given. It reads X only,
    never y, so a held-out unit's rows taking part in it say nothing about its target."""
    if threshold is None or threshold >= 1.0 or X.shape[1] <= 1:
        return None
    xc = X - X.mean(axis=0)
    norm = np.sqrt((xc * xc).sum(axis=0))
    safe = np.where(norm > 1e-300, norm, 1.0)
    z = xc / safe
    z[:, norm <= 1e-300] = 0.0
    return np.abs(z.T @ z) > threshold


def _unit_pools(r: np.ndarray, dup: Optional[np.ndarray], keep: Sequence[int], cap: int) -> np.ndarray:
    """Per unit (rows of r, the |r| of each column on the other units): `_pool` of that unit, its first
    `cap` columns, -1 where its pool is shorter. `keep` first, then by |r| (ties in column order), a
    column dropped when it duplicates (dup) one kept before it, exactly as `_pool` walks one ranking."""
    U, m = r.shape
    keep = [int(c) for c in keep]
    key = r.copy()
    key[:, keep] = -np.inf                           # keep is placed first below, in its own order
    rest = np.argsort(-key, axis=1, kind="stable")[:, :m - len(keep)]
    order = np.concatenate([np.broadcast_to(np.asarray(keep, dtype=np.int64), (U, len(keep))), rest], axis=1)
    out = np.full((U, cap), -1, dtype=np.int64)
    if cap <= 0 or U == 0:
        return out
    cnt = np.zeros(U, dtype=np.int64)
    is_keep = np.zeros(m, dtype=bool)
    is_keep[keep] = True
    blocked = np.zeros((U, m), dtype=bool)
    ar = np.arange(U)
    for p in range(m):                               # elementwise over all units at once
        c = order[:, p]
        free = ~blocked[ar, c] if dup is not None else np.ones(U, dtype=bool)
        take = (is_keep[c] | free) & (cnt < cap)
        out[ar[take], cnt[take]] = c[take]
        cnt += take
        if dup is not None:
            walk = free & (cnt <= cap)               # what the walk keeps blocks its duplicates
            blocked[walk] |= dup[c[walk]]
        if (cnt >= cap).all():
            break
    return out


def _best_alpha(sse: np.ndarray, n: int) -> Tuple[float, int]:
    """(MSE, alpha index) of the first lowest finite MSE of the per-alpha totals sse (na, U), as
    _GroupLoo.unit_errors; (inf, -1) when none is finite."""
    with np.errstate(invalid="ignore", over="ignore"):
        mse = sse.sum(axis=1) / float(n)
    ok = np.isfinite(mse)
    if not ok.any():
        return float("inf"), -1
    i = int(np.flatnonzero(ok)[np.argmin(mse[ok])])
    return float(mse[i]), i


class _NestedGroups:
    """Decision D-36 on the group score: per held-out group u, a column set S_u of its own (from the
    ranking on the other groups), scored exactly by leave-one-group-out from _GroupLoo's per-group
    statistics, all groups in one batched solve. A set is a row of `sets` (U, K), -1 for no column."""

    def __init__(self, base: "_GroupLoo") -> None:
        G, m = base.S.shape
        self.n, self.m, self.U = base.n, m, G
        self.a = base.a
        aug = np.zeros((G, m + 2, m + 2))           # index 0 the intercept, m + 1 an empty column
        aug[:, 0, 0] = base.N
        aug[:, 0, 1:m + 1] = base.S
        aug[:, 1:m + 1, 0] = base.S
        aug[:, 1:m + 1, 1:m + 1] = base.A
        bg = np.zeros((G, m + 2))
        bg[:, 0] = base.Ys
        bg[:, 1:m + 1] = base.B
        self.aug, self.bg, self.C, self.N = aug, bg, base.C, base.N
        self.T = aug.sum(axis=0)
        self.Rt = bg.sum(axis=0)
        self.w = base.N / float(base.n)
        diag = np.einsum("gii->gi", base.A)
        tot = lambda v: v.sum(axis=0)[None] - v                                  # noqa: E731
        self.r = _abs_corr_from_sums(tot(base.S), tot(diag), tot(base.B), tot(base.Ys), tot(base.C),
                                     base.n - base.N)

    def _gather(self, sets: np.ndarray):
        U, K = sets.shape
        idx = np.empty((U, K + 1), dtype=np.int64)
        idx[:, 0] = 0
        idx[:, 1:] = np.where(sets >= 0, sets + 1, self.m + 1)
        aug = self.aug[np.arange(U)[:, None, None], idx[:, :, None], idx[:, None, :]]
        M = self.T[idx[:, :, None], idx[:, None, :]] - aug
        bg = self.bg[np.arange(U)[:, None], idx]
        R = self.Rt[idx] - bg
        uu, pp = np.nonzero(sets < 0)
        M[uu, pp + 1, pp + 1] = 1.0                 # an empty column: beta 0, decoupled from the rest
        return aug, bg, M, R

    def errors(self, sets: np.ndarray) -> Tuple[float, np.ndarray]:
        """(inner MSE at the best alpha, each unit's MSE there) of the per-unit sets."""
        aug, bg, M, R = self._gather(sets)
        U, K1 = R.shape
        P = np.diag(np.r_[0.0, np.ones(K1 - 1)])
        na = self.a.size
        per = max(1, int(_BATCH_MAX_BYTES // max(1, 2 * U * K1 * K1 * 8)))
        sse = np.empty((na, U))
        for s in range(0, na, per):          # a handful of alpha chunks; plain-numpy batched solves
            al = self.a[s:s + per]
            Ma = M[None] + al[:, None, None, None] * P[None, None]
            beta = _chol_solve_batched(Ma, np.broadcast_to(R, (al.size,) + R.shape).copy())
            quad = np.einsum("agi,agi->ag", beta, np.einsum("gij,agj->agi", aug, beta))
            sse[s:s + per] = self.C[None, :] - 2.0 * np.einsum("agi,gi->ag", beta, bg) + quad
        mse, i = _best_alpha(sse, self.n)
        if i < 0:
            return mse, np.full(U, np.inf)
        return mse, sse[i] / self.N


class _NestedRows:
    """Decision D-36 on the row score: per held-out row i a column set S_i (from the ranking on the
    other rows). Its leave-one-row-out residual is that of the ridge of S_i on all rows, read through
    the leverage; rows of one set share one inverse per alpha (all distinct sets in one batched solve)."""

    def __init__(self, base: "_RowLoo") -> None:
        self.n, self.a = base.n, base.a
        n, m = base.Xc.shape
        self.m, self.U = m, n
        self.Xe = np.concatenate([base.Xc, np.zeros((n, 1))], axis=1)      # column m: an empty column
        Ge = np.zeros((m + 1, m + 1))
        Ge[:m, :m] = base.G
        self.Ge = Ge
        self.be = np.r_[base.Xty, 0.0]
        self.yc = base.yc
        self.w = np.full(n, 1.0 / max(1, n))
        X = base.Xc
        y = base.yc
        self.r = _abs_corr_from_sums(-X, np.diag(base.G)[None, :] - X * X, base.Xty[None, :] - X * y[:, None],
                                     -y, float(y @ y) - y * y, np.full(n, n - 1.0))

    def _sets(self, sets: np.ndarray):
        """The distinct sets (c, K) with the empty column for -1, each row's set id, the lower Cholesky
        factor L of X_S'X_S + alpha I (c, na, K, K) and q = L^-1 X_S'y (c, na, K). A leading block of L
        is the factor of the leading columns, so one factor serves every prefix of a set."""
        se = np.where(sets >= 0, sets, self.m)
        uniq, inv = np.unique(se, axis=0, return_inverse=True)
        inv = np.asarray(inv).reshape(-1)
        c, K = uniq.shape
        Gs = self.Ge[uniq[:, :, None], uniq[:, None, :]]                      # (c, K, K)
        cc, pp = np.nonzero(uniq == self.m)
        Gs[cc, pp, pp] = 1.0                       # the empty column: beta 0, decoupled from the rest
        A = Gs[:, None] + self.a[None, :, None, None] * np.eye(K)[None, None]  # (c, na, K, K)
        L = _chol_batched(A)
        q = _forward_rows(L, np.broadcast_to(self.be[uniq][:, None, :, None], (c, self.a.size, K, 1)))[..., 0]
        return uniq, inv, L, q

    def _blocks(self, inv: np.ndarray, Ainv: np.ndarray, beta: np.ndarray):
        """(rows, their Ainv, their beta) blocks: the rows of the most common set share one inverse (a
        product per alpha), the others carry their own, in chunks that fit _BATCH_MAX_BYTES."""
        c, na, K = beta.shape
        top = int(np.argmax(np.bincount(inv, minlength=c)))
        main = np.flatnonzero(inv == top)
        rest = np.flatnonzero(inv != top)
        out = []
        per = max(1, int(_BATCH_MAX_BYTES // max(1, 3 * na * K * 8)))
        for s in range(0, main.size, per):
            out.append((main[s:s + per], Ainv[top], beta[top]))
        per = max(1, int(_BATCH_MAX_BYTES // max(1, 3 * na * K * K * 8)))
        for s in range(0, rest.size, per):
            r = rest[s:s + per]
            out.append((r, Ainv[inv[r]], beta[inv[r]]))
        return out

    def errors(self, sets: np.ndarray) -> Tuple[float, np.ndarray]:
        """(inner MSE at the best alpha, each row's squared leave-one-out residual there) of the per-row
        sets: r_i = (y_i - x_i' beta_S) / (1 - 1/n - x_i' A_S^-1 x_i), S the set of row i."""
        return self.prefix_errors(sets, [sets.shape[1]])[0]

    def prefix_errors(self, sets: np.ndarray, ks: Sequence[int]) -> List[Tuple[float, np.ndarray]]:
        """errors(sets[:, :k]) for every k of ks, from one factor per distinct set: with z = L^-1 x_i
        and q = L^-1 X_S'y, the first k columns give the leverage 1/n + sum_{j<k} z_j^2 and the fit
        sum_{j<k} z_j q_j (as _row_loo_many)."""
        K = sets.shape[1]
        kk = np.minimum(np.asarray(list(ks), dtype=np.int64), K) - 1
        na = self.a.size
        n = self.n
        sse = np.empty((kk.size, na, n))
        se = np.where(sets >= 0, sets, self.m)
        n_sets = len(np.unique(se, axis=0))
        if 2 * n_sets > n and n * na * (K + 2) * (K + 2) * 8 <= _BATCH_MAX_BYTES:
            # most rows hold a set of their own (few rows, as dies at DIE level): one partial Cholesky
            # per row of [[X_S'X_S + alpha I], [X_S'y]', [x_i]'] gives L, q and z in one pass
            M = np.empty((n, na, K + 2, K))
            M[:, :, :K, :] = self.Ge[se[:, :, None], se[:, None, :]][:, None]
            rr, pp = np.nonzero(se == self.m)
            M[rr, :, pp, pp] = 1.0                  # the empty column: beta 0, decoupled from the rest
            ar = np.arange(K)
            M[:, :, ar, ar] += self.a[None, :, None]
            M[:, :, K, :] = self.be[se][:, None, :]
            M[:, :, K + 1, :] = self.Xe[np.arange(n)[:, None], se][:, None, :]
            L = _chol_rows(M)                                                   # (n, na, K + 2, K)
            Z = np.transpose(L[:, :, K + 1, :], (1, 2, 0))                      # (na, K, n)
            zq = Z * np.transpose(L[:, :, K, :], (1, 2, 0))
            with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
                h = 1.0 / n + np.cumsum(Z * Z, axis=1)[:, kk, :]
                fit = np.cumsum(zq, axis=1)[:, kk, :]
                res = (self.yc[None, None, :] - fit) / (1.0 - h)
            sse[:] = np.transpose(res * res, (1, 0, 2))
            return self._per_k(sse)
        uniq, inv, L, q = self._sets(sets)
        with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
            for rows, Lr, qr in self._blocks(inv, L, q):          # row chunks, elementwise and einsum
                x = self.Xe[rows[:, None], uniq[inv[rows]]]       # (r, K)
                if Lr.ndim == 3:                                   # one set for these rows
                    Z = _forward_rows(Lr, x.T[None, :, :])         # (na, K, r)
                    zq = Z * qr[:, :, None]
                else:
                    Z = np.transpose(_forward_rows(Lr, x[:, None, :, None])[..., 0], (1, 2, 0))
                    zq = Z * np.transpose(qr, (1, 2, 0))
                h = 1.0 / self.n + np.cumsum(Z * Z, axis=1)[:, kk, :]          # (na, nk, r)
                fit = np.cumsum(zq, axis=1)[:, kk, :]
                res = (self.yc[rows][None, None, :] - fit) / (1.0 - h)
                sse[:, :, rows] = np.transpose(res * res, (1, 0, 2))
        return self._per_k(sse)

    def _per_k(self, sse: np.ndarray) -> List[Tuple[float, np.ndarray]]:
        sse = np.where(np.isfinite(sse), sse, np.inf)
        out = []
        for j in range(sse.shape[0]):
            mse, i = _best_alpha(sse[j], self.n)
            out.append((mse, sse[j][i] if i >= 0 else np.full(self.n, np.inf)))
        return out


def _nested(X, y, alphas, groups):
    """The D-36 engine over the units `_scorer` leaves out (groups, else rows)."""
    base = _scorer(X, y, alphas, groups)
    return _NestedGroups(base) if isinstance(base, _GroupLoo) else _NestedRows(base)


def _select_none(X, y, config, keep=()) -> List[int]:
    m = X.shape[1]
    if config.max_features is None or config.max_features >= m:
        return list(range(m))
    cap = max(1, int(config.max_features), len(keep))
    return _first(keep, _rank(X, y))[:cap]


def _first(keep: Sequence[int], order: Sequence[int]) -> List[int]:
    """`keep` in its order, then `order` without them."""
    ks = set(keep)
    return list(keep) + [c for c in order if c not in ks]


def _pool(X, y, config, keep) -> List[int]:
    """The candidates: `keep` first (never pruned), then the rest by |r| with y, a column dropped when
    its |r| with an earlier one (kept ones included) exceeds corr_prune."""
    pruned = _prune(X, _first(keep, _rank(X, y)), config.corr_prune)
    return _first(keep, pruned)


def _note_keep(notes, keep, k: Optional[int], what: str = "n_features") -> None:
    if notes is not None and k is not None and len(keep) > k:
        notes.append("%d features are to be kept, more than the %s asked (%d): all %d are kept."
                     % (len(keep), what, k, len(keep)))


def _exact_k(config) -> Optional[int]:
    k = getattr(config, "n_features", None)
    if k is None:
        return None
    k = int(k)
    if k < 1:
        raise MlError("n_features must be at least 1 (it is %d)." % k)
    return k


def _note_short_pool(notes, k: int, m: int) -> None:
    if notes is not None and m < k:
        notes.append("Asked for %d features, but the pool holds %d after pruning: %d are kept." % (k, m, m))


def _select_auto(X, y, config, alphas, groups=None, notes=None, keep=(), info=None) -> List[int]:
    ranked = _pool(X, y, config, keep)
    nk = len(keep)
    k_exact = _exact_k(config)
    if k_exact is not None:
        _note_short_pool(notes, k_exact, len(ranked))
        _note_keep(notes, keep, k_exact)
        return ranked[:max(k_exact, nk)]
    if getattr(config, "nested_rank", False) and X.shape[0] >= 3:
        return _auto_nested(X, y, config, alphas, groups, keep, ranked, notes, info)
    chosen, scorer, best_cols, best_err, err_k = _auto_prefix(X, y, config, alphas, groups, keep, ranked, notes)
    if info is not None:
        info.update({"k_ranked": len(chosen), "pruned": [], "inner_before": err_k, "inner_after": err_k,
                     "margin": float("nan"), "se": float("nan"), "n_units": 0, "rule": "", "nested": False})
    if scorer is None or not getattr(config, "prune", True) or len(chosen) <= max(1, nk):
        return chosen
    if not np.isfinite(best_err) or not np.isfinite(err_k):
        return chosen
    lowest, base_u, w = scorer.unit_errors(best_cols)

    def drop(cur, cand):
        pos = np.array([cur.index(d) for d in cand], dtype=np.int64)
        sc, units = scorer.drop_one_units(cur)          # every column of cur dropped in turn, batched
        return np.asarray(sc, dtype=float)[pos], units[pos]
    return _prune_backward(drop, chosen, keep, lowest, base_u, w, err_k,
                           float(getattr(config, "prune_floor", PRUNE_FLOOR)), info)


def _auto_nested(X, y, config, alphas, groups, keep, ranked, notes, info) -> List[int]:
    """Decision D-36: auto with the ranking redone per held-out unit.

    For each size k of the grid, the inner error is the leave-one-unit-out error of the pipeline 'rank
    by |r| (keep first, duplicates dropped), take the first k': unit u is predicted by the ridge on the
    first k of the ranking made WITHOUT unit u. k is chosen from those errors going up the grid (a
    larger k must lower the error by more than the paired standard error, see below); the model's
    features are then the first k of the ranking on all training rows, which is that same pipeline
    applied to every row it may use. Pruning (D-34, `_prune_ranked`) drops a feature j from the
    pipeline: every unit's set loses j where it holds it (no other feature takes its place), and the
    final set loses j; the margin is read from those honest per-unit errors."""
    nk = len(keep)
    nan = float("nan")
    m = len(ranked)
    cap = m if config.max_features is None else max(1, min(m, int(config.max_features)))
    if config.max_features is not None:
        _note_keep(notes, keep, cap, "max_features")
    cap = max(cap, nk)
    ks = sorted({int(k) for k in config.k_grid if max(1, nk) <= int(k) <= cap} | {cap})
    eng = _nested(X, y, alphas, groups)
    pools = _unit_pools(eng.r, _x_dup(X, config.corr_prune), keep, ks[-1])
    if isinstance(eng, _NestedRows):                 # rows: one factor per pool serves every size
        got = eng.prefix_errors(pools, ks)
    else:                                            # groups: one batched solve over all units per size
        got = [eng.errors(pools[:, :k]) for k in ks]
    errs = [e for e, _ in got]
    units = [u for _, u in got]
    errs_a = np.asarray(errs, dtype=float)
    finite = np.isfinite(errs_a)
    if info is not None:
        info.update({"k_ranked": ks[0], "pruned": [], "inner_before": nan, "inner_after": nan, "margin": nan,
                     "se": nan, "n_units": 0, "rule": "", "nested": True,
                     "k_errors": [(int(k), float(e)) for k, e in zip(ks, errs)]})
    if not finite.any():
        return ranked[:ks[0]]
    w = eng.w
    use_se = w.size >= PRUNE_MIN_UNITS
    # Up the grid from the smallest size: a larger k replaces the current one only when its inner error
    # is lower by more than max(the paired standard error of the two, AUTO_TOLERANCE x the current
    # error); under PRUNE_MIN_UNITS units by the tolerance alone. A large k whose low error is noise
    # (its per-unit differences vary) does not win, and does not pull the choice down to k = 1 either.
    ic = int(np.flatnonzero(finite)[0])
    for i in range(ic + 1, len(ks)):
        e = float(errs_a[i])
        if not np.isfinite(e):
            continue
        cur = float(errs_a[ic])
        se = _paired_se(units[i], units[ic], w) if use_se else 0.0
        if e < cur - max(se, AUTO_TOLERANCE * abs(cur)):
            ic = i
    k = ks[ic]
    chosen = ranked[:k]
    err_k = float(errs_a[ic])
    if info is not None:
        info.update({"k_ranked": len(chosen), "inner_before": err_k, "inner_after": err_k,
                     "k_rule": "se" if use_se else "floor"})
    if not getattr(config, "prune", True) or len(chosen) <= max(1, nk):
        return chosen
    return _prune_ranked(eng, pools[:, :k].copy(), chosen, keep, err_k, units[ic], err_k,
                         float(getattr(config, "prune_floor", PRUNE_FLOOR)), info)


def _paired_se(units_a: np.ndarray, units_b: np.ndarray, w: np.ndarray) -> float:
    """Standard error of the difference of two inner MSEs, paired over the held-out units (D-34):
    sqrt(U / (U - 1) * sum_u w_u^2 (d_u - D)^2), d_u = a_u - b_u, D = sum_u w_u d_u; 0 if not finite."""
    U = w.size
    if U < 2:
        return 0.0
    with np.errstate(invalid="ignore", over="ignore"):
        d = units_a - units_b
        D = float(d @ w)
        se = float(np.sqrt(U / (U - 1.0) * (((d - D) ** 2) @ (w * w))))
    return se if np.isfinite(se) else 0.0


def _prune_ranked(eng, sets: np.ndarray, chosen: List[int], keep: Sequence[int], lowest: float,
                  base_u: np.ndarray, err_k: float, floor: float, info: Optional[dict]) -> List[int]:
    """Decision D-34 under D-36: passes up the chosen top k from its last feature (keep excepted), in
    that fixed order, repeated until a whole pass drops nothing (D-34: features are dropped WHILE the
    smaller set stays within the margin). Feature j is dropped when the inner error of the pipeline
    without j (every unit's set loses j where it holds it; no other feature takes its place) stays
    within the margin of the lowest inner error seen: max(paired standard error over the units, floor x
    lowest), the floor alone under PRUNE_MIN_UNITS units. A test only accepts or refuses one drop, in
    the fixed order: the inner error never picks the best of many subsets (a search that finds noise
    subsets fitting the held-out units by chance: seen in D-36's probe, inner MSE 0.305 -> 0.101 with
    16 noise features, fold RMSE 1.59). A single pass left noise features that were tested while other
    noise was still in the set and became droppable once it was gone (per_wafer seeds, W3-ml-e25-fold:
    58 of 240 selections kept a zero feature after one pass, 20 after the repeat)."""
    if not np.isfinite(lowest) or not np.isfinite(err_k):
        return chosen
    w = eng.w
    U = int(w.size)
    use_se = U >= PRUNE_MIN_UNITS
    keepset = set(int(c) for c in keep)
    cur = list(chosen)
    cur_err = err_k
    dropped = []   # type: List[int]
    margins = []   # type: List[float]
    n_se = 0
    passes = 0
    tested = {}    # type: Dict[int, int]   feature -> the len(dropped) at its last refused test
    while True:
        passes += 1
        n_before = len(dropped)
        for j in reversed(list(cur)):
            if j in keepset or len(cur) <= 1:
                continue
            if tested.get(j) == len(dropped):        # refused against these very sets: the same answer
                continue
            trial = sets.copy()
            trial[trial == j] = -1
            e, u = eng.errors(trial)
            if not np.isfinite(e):
                tested[j] = len(dropped)
                continue
            floor_m = max(0.0, floor) * abs(lowest)
            se = _paired_se(u, base_u, w) if use_se else 0.0
            margin = max(se, floor_m)
            if e > lowest + margin:
                tested[j] = len(dropped)
                continue
            dropped.append(j)
            margins.append(margin)
            n_se += int(use_se and se > floor_m)
            cur.remove(j)
            sets = trial
            cur_err = float(e)
            if cur_err < lowest:
                lowest, base_u = cur_err, u
        if not _PRUNE_REPEAT or len(dropped) == n_before or len(cur) <= 1:
            break
    if info is not None:
        info.update({"pruned": dropped, "inner_after": cur_err, "floor": float(floor), "n_units": U,
                     "margin": float(max(margins)) if margins else float("nan"),
                     "rule": ("se" if n_se else "floor") if use_se else "floor", "passes": passes})
    return cur


def _prune_backward(drop, chosen: List[int], keep: Sequence[int], lowest: float, base_u: np.ndarray,
                    w: np.ndarray, err_k: float, floor: float, info: Optional[dict],
                    on_drop=None) -> List[int]:
    """Decision D-34: drop, one at a time, a feature whose removal keeps the inner error within the
    margin of the lowest inner error seen (of those, the one whose removal leaves the lowest error).

    The margin is one standard error of the DIFFERENCE between the smaller set and the lowest set,
    paired over the held-out units (groups; rows for the row score): with d_u = m_u(smaller) - m_u(lowest)
    per unit, weights w_u = n_u / n and D = sum_u w_u d_u (the difference of the two inner MSEs),
    se = sqrt(U / (U - 1) * sum_u w_u^2 (d_u - D)^2). Paired, because what makes held-out units differ
    (a wafer's offset that no feature explains) is common to both sets and is no evidence about the
    feature. The margin is never below `floor` x the lowest error; with fewer than PRUNE_MIN_UNITS
    units it is that floor alone. `keep` is never dropped and one feature always stays. Each step
    scores its candidates in one batched call: drop(cur, cand) -> (inner MSE, per-unit errors (c, U)) of
    each candidate removed; on_drop(j), when given, is told each feature dropped. `lowest`, `base_u` and
    `w` are the lowest inner error seen, its per-unit errors and the units' weights."""
    if not np.isfinite(lowest) or not np.isfinite(err_k):
        return chosen
    U = int(w.size)
    use_se = U >= PRUNE_MIN_UNITS
    keepset = set(int(c) for c in keep)
    cur = list(chosen)
    cur_err = err_k
    dropped = []   # type: List[int]
    margins = []   # type: List[float]
    n_se = 0
    while len(cur) > 1:
        cand = [c for c in cur if c not in keepset]
        if not cand:
            break
        sc, units = drop(cur, cand)
        sc = np.where(np.isfinite(sc), np.asarray(sc, dtype=float), np.inf)
        floor_m = max(0.0, floor) * abs(lowest)
        if use_se:
            with np.errstate(invalid="ignore", over="ignore"):
                d = units - base_u[None, :]
                D = d @ w
                se = np.sqrt(U / (U - 1.0) * (((d - D[:, None]) ** 2) @ (w * w)))
            se = np.where(np.isfinite(se), se, 0.0)
            margin = np.maximum(se, floor_m)
        else:
            se = np.zeros(sc.size)
            margin = np.full(sc.size, floor_m)
        ok = sc <= lowest + margin
        if not ok.any():
            break
        j = int(np.flatnonzero(ok)[np.argmin(sc[ok])])
        dropped.append(cand[j])
        margins.append(float(margin[j]))
        n_se += int(use_se and se[j] > floor_m)
        cur = [c for c in cur if c != cand[j]]
        if on_drop is not None:
            on_drop(cand[j])
        cur_err = float(sc[j])
        if cur_err < lowest:
            lowest, base_u = cur_err, units[j].copy()
    if info is not None:
        info.update({"pruned": dropped, "inner_after": cur_err, "floor": float(floor), "n_units": U,
                     "margin": float(max(margins)) if margins else float("nan"),
                     "rule": ("se" if n_se else "floor") if use_se else "floor"})
    return cur


def _auto_prefix(X, y, config, alphas, groups, keep, ranked, notes=None):
    """auto before pruning: (the chosen top k, the scorer or None when nothing was scored, the columns
    of the lowest-scoring prefix, its error, the error of the chosen prefix)."""
    nk = len(keep)
    nan = float("nan")
    m = len(ranked)
    cap = m if config.max_features is None else max(1, min(m, int(config.max_features)))
    if config.max_features is not None:
        _note_keep(notes, keep, cap, "max_features")
    cap = max(cap, nk)
    if X.shape[0] < 3:
        return ranked[:max(1, nk)], None, [], nan, nan
    ks = sorted({int(k) for k in config.k_grid if max(1, nk) <= int(k) <= cap} | {cap})
    scorer = _scorer(X, y, alphas, groups)
    kernel = scorer.start_forward() if hasattr(scorer, "start_forward") else None
    errors = []
    if kernel is not None:          # few rows: grow the prefix one column at a time, no decomposition
        want = set(ks)
        for i in range(ks[-1]):
            if i + 1 in want:
                errors.append(float(kernel.scores([ranked[i]])[0]))
            kernel.add(ranked[i])
    else:
        for k in ks:
            errors.append(scorer.score(ranked[:k]))
    errs = np.asarray(errors, dtype=float)
    finite = np.isfinite(errs)
    if not finite.any():
        return ranked[:ks[0]], None, [], nan, nan
    ib = int(np.flatnonzero(finite)[np.argmin(errs[finite])])
    best = float(errs[ib])
    limit = best + AUTO_TOLERANCE * abs(best)
    for k, e in zip(ks, errs):
        if np.isfinite(e) and e <= limit:
            return ranked[:k], scorer, ranked[:ks[ib]], best, float(e)
    return ranked[:ks[0]], None, [], nan, nan   # not reached


def _select_forward(X, y, config, alphas, groups=None, notes=None, cap_override=None, keep=()) -> List[int]:
    pool = _pool(X, y, config, keep)
    nk = len(keep)
    candidates = pool[nk:]
    k_exact = _exact_k(config)
    if k_exact is not None:
        _note_short_pool(notes, k_exact, len(pool))
        _note_keep(notes, keep, k_exact)
        cap = k_exact
    elif cap_override is not None:
        cap = int(cap_override)
    else:
        cap = FORWARD_DEFAULT_MAX if config.max_features is None else max(1, int(config.max_features))
        if config.max_features is not None:
            _note_keep(notes, keep, cap, "max_features")
    cap = max(cap, nk)
    if X.shape[0] < 3:
        return pool[:cap if k_exact is not None else max(1, nk)]
    scorer = _scorer(X, y, alphas, groups)
    chosen = list(keep)   # type: List[int]
    current = scorer.score(chosen)
    kernel = scorer.start_forward() if hasattr(scorer, "start_forward") else None
    if kernel is not None:
        for c in chosen:
            kernel.add(c)
    while candidates and len(chosen) < cap:
        best_err, best_col = None, None
        if kernel is not None:
            errs = kernel.scores(candidates)
            k = int(np.argmin(errs))                     # first of equal errors, as the loop below
            best_err, best_col = float(errs[k]), candidates[k]
        else:
            for c in candidates:
                e = scorer.score(chosen + [c])
                if best_err is None or e < best_err:
                    best_err, best_col = e, c
        if k_exact is None and chosen and not (best_err < current * (1.0 - FORWARD_MIN_GAIN)):
            break
        chosen.append(best_col)
        candidates.remove(best_col)
        current = best_err
        if kernel is not None:
            kernel.add(best_col)
    return chosen


def _n_subsets(m: int, sizes: Sequence[int]) -> int:
    from math import factorial

    def comb(a, b):
        return factorial(a) // (factorial(b) * factorial(a - b)) if 0 <= b <= a else 0
    return int(sum(comb(m, s) for s in sizes))


def best_subsets(m: int, sizes: Sequence[int]) -> List[np.ndarray]:
    """Every subset of range(m) of each size, one (count, size) array per size, in lexical order."""
    import itertools
    out = []
    for s in sizes:
        if 1 <= s <= m:
            out.append(np.array(list(itertools.combinations(range(m), s)), dtype=np.int64).reshape(-1, s))
    return out


def _select_best(X, y, config, alphas, groups=None, notes=None, keep=()) -> List[int]:
    full = _pool(X, y, config, keep)
    nk = len(keep)
    pool = full[nk:]                       # every subset is `keep` plus a subset of these
    m = len(pool)
    k_exact = _exact_k(config)
    if k_exact is not None:
        _note_short_pool(notes, k_exact, len(full))
        _note_keep(notes, keep, k_exact)
        sizes = [min(max(k_exact, nk), len(full))]
    else:
        top = BEST_DEFAULT_MAX if config.max_features is None else max(1, int(config.max_features))
        if config.max_features is not None:
            _note_keep(notes, keep, top, "max_features")
        sizes = list(range(max(1, nk), max(min(top, len(full)), nk) + 1))
    rest_sizes = [s - nk for s in sizes]
    count = _n_subsets(m, rest_sizes)
    if count > BEST_MAX_SUBSETS:
        if notes is not None:
            notes.append("Best subset would score %d subsets (more than %d): forward selection was used "
                         "instead." % (count, BEST_MAX_SUBSETS))
        return _select_forward(X, y, config, alphas, groups, None, cap_override=max(sizes), keep=keep)
    if X.shape[0] < 3:
        return full[:max(1, sizes[0])]
    scorer = _scorer(X, y, alphas, groups)
    pool_arr = np.asarray(pool, dtype=np.int64)
    keep_arr = np.asarray(list(keep), dtype=np.int64)
    best_err, best = None, None
    for s in rest_sizes:
        if s == 0:
            combos = np.zeros((1, 0), dtype=np.int64)
        else:
            parts = best_subsets(m, [s])
            if not parts:
                continue
            combos = parts[0]
        sets = np.concatenate([np.broadcast_to(keep_arr, (combos.shape[0], nk)), pool_arr[combos]], axis=1)
        errs = np.asarray(scorer.score_many(sets))
        j = int(np.argmin(errs))           # the first of equal scores, in lexical order
        if best_err is None or errs[j] < best_err:
            best_err, best = float(errs[j]), [int(c) for c in sets[j]]
    return best if best else full[:1]


def select_features(X: np.ndarray, y: np.ndarray, config: SelectionConfig,
                    alphas: Sequence[float], groups: Optional[np.ndarray] = None,
                    notes: Optional[List[str]] = None, keep: Sequence[int] = (),
                    info: Optional[dict] = None) -> List[int]:
    """Indices of the columns of X to keep, most useful first, never empty (contracts 2.3).

    X is imputed and scaled train data (no NaN), y the train target. `groups` (optional, one label per
    row; the validation passes the dies of the training rows): `auto` and `forward` then score a
    candidate set by leaving out one whole group at a time instead of one row, so a feature that is
    constant within a group is not credited with skill it does not have. Without groups (or with fewer
    than 3, or about one row per group) the score is RidgeCV's leave-one-row-out error.

    `config.n_features = k` keeps exactly k (auto: the first k of the pruned ranking; forward: adds
    until k, no early stop; best: the lowest-scoring subset of size k); fewer only when the pruned
    pool is smaller. `notes`, when given, receives sentences about such departures (pool smaller than
    k, best falling back to forward).

    `auto` (without n_features) then prunes the chosen top k backwards (decision D-34, `config.prune`).
    `info`, when given (a dict), receives for auto: k_ranked (the top k before pruning), pruned (the
    columns dropped, in order), inner_before / inner_after (the inner MSE of the top k and of what is
    kept), margin, se, n_units and rule ('se' or 'floor': which set the margin), nested (D-36), and with
    nested_rank: k_errors ([(k, inner MSE)] per size of the grid) and k_rule ('se' or 'floor').

    `config.nested_rank` (decision D-36, default True): auto's inner error is that of the ranking redone
    without each held-out unit (`_auto_nested`); False is auto as it was before D-36."""
    X = np.asarray(X, dtype=float)
    y = np.asarray(y, dtype=float)
    if X.ndim != 2 or X.shape[1] == 0:
        raise MlError("No feature is left to select from.")
    if groups is not None and len(groups) != X.shape[0]:
        raise MlError("select_features: %d group labels for %d rows." % (len(groups), X.shape[0]))
    method = (config.method or "auto").lower()
    kp = []   # type: List[int]
    for c in keep or ():
        c = int(c)
        if not 0 <= c < X.shape[1]:
            raise MlError("select_features: column %d to keep is not among the %d columns." % (c, X.shape[1]))
        if c not in kp:
            kp.append(c)
    # `keep` (decision D-32): none keeps them first under a cap; auto ranks them first and scores
    # only sizes that hold them all; forward starts from them; best scores keep + every subset of the rest.
    if method == "none":
        out = _select_none(X, y, config, kp)
    elif method == "auto":
        out = _select_auto(X, y, config, alphas, groups, notes, keep=kp, info=info)
    elif method == "forward":
        out = _select_forward(X, y, config, alphas, groups, notes, keep=kp)
    elif method == "best":
        out = _select_best(X, y, config, alphas, groups, notes, keep=kp)
    else:
        raise MlError("Unknown selection method %r (use one of %s)." % (config.method, ", ".join(METHODS)))
    if not out:
        out = _rank(X, y)[:1]
    return [int(i) for i in out]


def _top_feature(X: np.ndarray, y: np.ndarray) -> int:
    """The column with the largest |r| with y (the best single feature of a fold)."""
    return int(_rank(X, y)[0])
