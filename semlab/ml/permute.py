"""The permutation test: could the out-of-fold score be chance? (contracts 2.3, decision D-14.)

The validation of `config` is rerun with the target shuffled over the kept rows
(numpy.random.RandomState(seed)), `n` times; the p-value is (1 + number of null R2 >= observed) / (1 + n).
The features, the groups and the folds stay as they are: only the link between rows and targets is
broken, so a model that finds structure in a shuffled target is finding chance.
"""
import time
from dataclasses import dataclass
from typing import Callable, List, Optional, Sequence, Tuple

import numpy as np

from .errors import Cancelled, MlError
from .validate import PreparedData, ValidationConfig, _group_folds, _run_fold


@dataclass
class PermutationResult:
    observed_r2: float
    null_r2: np.ndarray        # one out-of-fold R2 per permutation
    p_value: float             # (1 + number of null >= observed) / (1 + n)
    n: int


@dataclass
class PermutationBatch:
    """Opaque and picklable: the prepared arrays once, the folds, and the row orders of this batch's
    permutations (one row of `perms` per permutation)."""
    X: np.ndarray
    y: np.ndarray
    names: List[str]
    config: ValidationConfig
    folds: List[Tuple[str, np.ndarray]]
    selection_groups: Optional[np.ndarray]
    perms: np.ndarray
    selection_outer: Optional[np.ndarray] = None     # PreparedData.selection_outer (LOWO)


def _oof_r2(X, y, names, config, folds, sel_groups, sel_outer=None) -> float:
    pred = np.empty(y.shape[0])
    for g, idx in folds:
        pred[idx] = _run_fold(X, y, names, config, g, idx, sel_groups, None, sel_outer).y_pred
    sst = float(np.sum((y - y.mean()) ** 2))
    if sst <= 0:
        return float("nan")
    return 1.0 - float(np.sum((pred - y) ** 2)) / sst


def _permutations(n_rows: int, n: int, seed: int) -> np.ndarray:
    if int(n) < 1:
        raise MlError("A permutation test needs at least 1 permutation (n=%d)." % int(n))
    rs = np.random.RandomState(int(seed))
    dtype = np.int32 if n_rows < 2 ** 31 else np.int64
    return np.array([rs.permutation(n_rows) for _ in range(int(n))], dtype=dtype)


def make_permutation_batches(data: PreparedData, config: ValidationConfig, n: int = 200, seed: int = 0,
                             n_batches: int = 1) -> List[PermutationBatch]:
    """The `n` permutations of `permutation_test(data, config, n, seed)`, in the same order, split into
    at most `n_batches` batches. The results of run_permutation_batch, concatenated in batch order,
    are its null_r2."""
    perms = _permutations(data.y.shape[0], n, seed)
    folds = _group_folds(data.groups)
    k = max(1, min(int(n_batches), perms.shape[0]))
    return [PermutationBatch(X=data.X, y=data.y, names=list(data.feature_names), config=config, folds=folds,
                             selection_groups=data.selection_groups, perms=p,
                             selection_outer=getattr(data, "selection_outer", None))
            for p in np.array_split(perms, k) if p.shape[0]]


def run_permutation_batch(batch: PermutationBatch) -> np.ndarray:
    """[process] The out-of-fold R2 of every permutation of the batch, in order."""
    return np.array([_oof_r2(batch.X, batch.y[p], batch.names, batch.config, batch.folds, batch.selection_groups,
                             getattr(batch, "selection_outer", None))
                     for p in batch.perms], dtype=float)


def observed_r2(data: PreparedData, config: ValidationConfig) -> float:
    """[process] The out-of-fold R2 of the validation of `config` on the true target (equals
    run_validation's metrics['r2'])."""
    return _oof_r2(data.X, data.y, list(data.feature_names), config, _group_folds(data.groups),
                   data.selection_groups, getattr(data, "selection_outer", None))


def permutation_result(observed: float, null_r2: Sequence[float]) -> PermutationResult:
    """The result from the observed R2 and the null R2 of every permutation (a NaN null counts as
    not reaching the observed score)."""
    null = np.asarray(null_r2, dtype=float).ravel()
    n = int(null.size)
    hits = int(np.sum(np.where(np.isfinite(null), null, -np.inf) >= observed)) if np.isfinite(observed) else n
    return PermutationResult(observed_r2=float(observed), null_r2=null, p_value=(1.0 + hits) / (1.0 + n), n=n)


def permutation_test(data: PreparedData, config: ValidationConfig, n: int = 200, seed: int = 0,
                     cancel: Optional[Callable[[], bool]] = None,
                     progress: Optional[Callable[[float, str], None]] = None) -> PermutationResult:
    """[thread] [process] Rerun the validation of `config` with y shuffled over the kept rows, `n`
    times, and compare the observed out-of-fold R2 with them. `cancel` is checked before each
    permutation (Cancelled is raised, nothing is returned); `progress(fraction, message)`."""
    perms = _permutations(data.y.shape[0], n, seed)
    folds = _group_folds(data.groups)
    names = list(data.feature_names)
    total = perms.shape[0] + 1
    last = [0.0]

    def report(done, msg, force=False):
        if progress is None:
            return
        now = time.perf_counter()
        if force or now - last[0] >= 0.05:
            last[0] = now
            progress(min(1.0, done / float(total)), msg)

    if cancel is not None and cancel():
        raise Cancelled()
    outer = getattr(data, "selection_outer", None)
    obs = _oof_r2(data.X, data.y, names, config, folds, data.selection_groups, outer)
    report(1, "observed score")
    null = np.empty(perms.shape[0])
    for i, p in enumerate(perms):
        if cancel is not None and cancel():
            raise Cancelled()
        null[i] = _oof_r2(data.X, data.y[p], names, config, folds, data.selection_groups, outer)
        report(i + 2, "permutation %d of %d" % (i + 1, perms.shape[0]))
    if cancel is not None and cancel():
        raise Cancelled()
    report(total, "done", force=True)
    return permutation_result(obs, null)
