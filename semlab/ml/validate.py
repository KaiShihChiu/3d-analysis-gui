"""Leave-one-group-out validation of RidgeCV (contracts 2.2).

LOFO is Leave-One-Site(FoV)-Out (groups by SITE), LODO Leave-One-Die-Out, LOWO Leave-One-Wafer-Out.
Everything computed from data (median imputation, scaling, feature selection, alpha) is computed on
the training rows of a fold only; the held-out group is first looked at when it is predicted.

`run_validation` is the reference path in one thread. The application splits the same work with
`make_fold_batches` / `run_fold_batch` (process pool) / `fit_final_model` / `combine`, which give the
same numbers.
"""
import time
import warnings
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from .errors import Cancelled, MlError
from .select import PRUNE_FLOOR, PRUNE_MIN_UNITS, SelectionConfig, _top_feature, select_features

SCHEMES = ("LOFO", "LODO", "LOWO")
LEVELS = ("STR", "DIE")
DEFAULT_ALPHAS = tuple(float(a) for a in np.logspace(-3, 3, 13))
SITE_SCOPES = ("wafer", "number")
ALPHA_BY = ("scheme", "rows")
MIN_STD = 1e-12

_SCHEME_COLUMNS = {
    "LOWO": ("LOTID", "WAFERID"),
    "LODO": ("LOTID", "WAFERID", "XINDEX", "YINDEX"),
}


# --------------------------------------------------------------------------------------------- groups

def _first_order(codes: np.ndarray, labels: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """(codes, labels) renumbered so that the labels are distinct and in the order the rows first show
    them. `codes` are non-negative indices into `labels`, which may repeat a string."""
    codes = np.asarray(codes, dtype=np.int64)
    c, u = pd.factorize(codes, sort=False)                      # the used labels, in row order
    lab = np.asarray(labels, dtype=object)[np.asarray(u, dtype=np.int64)]
    m, lu = pd.factorize(pd.Series(lab, dtype=object), sort=False)   # equal strings become one label
    out = np.empty(len(lu), dtype=object)
    out[:] = list(lu)
    return np.asarray(m, dtype=np.int64)[np.asarray(c, dtype=np.int64)], out


def _number_labels(v: np.ndarray, as_int: bool) -> np.ndarray:
    """The label of each value of v as _label_strings gives it (as_int: the column is finite and
    integer-valued throughout)."""
    if as_int:
        return v.astype(np.int64).astype(str).astype(object)
    out = np.empty(len(v), dtype=object)
    for i, x in enumerate(v):
        if not np.isfinite(x):
            out[i] = "nan"
        elif float(x).is_integer():
            out[i] = str(int(x))
        else:
            out[i] = repr(float(x))
    return out


def _label_codes(s: pd.Series) -> Tuple[np.ndarray, np.ndarray]:
    """(codes, labels) of a key column: labels[codes] are _label_strings(s), the labels distinct and in
    the order of the rows. Each distinct value is turned into a string once (E-316: turning every row
    of a 119,000-row column into a string held the GIL 90 ms)."""
    if isinstance(s.dtype, pd.CategoricalDtype):
        cats = _label_strings(pd.Series(s.cat.categories))
        codes = np.asarray(s.cat.codes, dtype=np.int64)
        lab = np.append(np.asarray(cats, dtype=object), np.array(["nan"], dtype=object))
        return _first_order(np.where(codes >= 0, codes, len(cats)), lab)
    if pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s):
        v = np.asarray(s.astype("float64"), dtype=float)
        as_int = bool(np.isfinite(v).all() and (v == np.round(v)).all())
        c, u = pd.factorize(v, sort=False)          # NaN gets code -1
        u = np.asarray(u, dtype=float)
        lab = np.append(_number_labels(u, as_int), np.array(["nan"], dtype=object))
        c = np.asarray(c, dtype=np.int64)
        return _first_order(np.where(c >= 0, c, len(u)), lab)
    if s.dtype == object and pd.api.types.infer_dtype(s, skipna=False) == "string":
        # every value a str: equal values are equal labels, so the distinct values are found first
        c, u = pd.factorize(s, sort=False)
        return _first_order(c, pd.Series(np.asarray(u, dtype=object), dtype=object).astype(str).to_numpy(dtype=object))
    lab = s.astype(str).to_numpy(dtype=object)
    c, u = pd.factorize(pd.Series(lab, dtype=object), sort=False)
    return _first_order(c, np.asarray(u, dtype=object))


def _label_strings(s: pd.Series) -> np.ndarray:
    """Values of a key column as strings; integer-valued numbers without a trailing '.0'. A categorical
    column is labelled by its categories' own values, so it gives the labels of the same column as plain
    values (float categories 3.0 give '3', as a float column does); unused categories never appear."""
    codes, labels = _label_codes(s)
    return labels[codes]


def _join_codes(parts: Sequence[Tuple[np.ndarray, np.ndarray]]) -> Tuple[np.ndarray, np.ndarray]:
    """(codes, labels) of the labels of `parts` joined by '|' row by row (labels[codes] equal _join of
    the parts' strings): the pairs of codes are numbered and each distinct pair is joined once."""
    codes, labels = parts[0]
    for c2, l2 in parts[1:]:
        n2 = max(1, len(l2))
        key = codes * n2 + np.asarray(c2, dtype=np.int64)         # < n_rows * n2: no overflow
        c, u = pd.factorize(key, sort=False)
        u = np.asarray(u, dtype=np.int64)
        lab = np.asarray(labels, dtype=object)[u // n2] + "|" + np.asarray(l2, dtype=object)[u % n2]
        codes, labels = _first_order(c, lab)
    return codes, labels


def _join(parts: Sequence[np.ndarray]) -> np.ndarray:
    out = np.asarray(parts[0], dtype=object)
    for p in parts[1:]:
        out = out + "|" + np.asarray(p, dtype=object)
    return out


def group_labels(df: pd.DataFrame, scheme: str, site_scope: str = "wafer") -> np.ndarray:
    """One string label per row of df: the group a row belongs to under `scheme`."""
    scheme_u = str(scheme).upper()
    if scheme_u not in SCHEMES:
        raise MlError("Unknown validation scheme %r (use LOFO, LODO or LOWO)." % (scheme,))
    if site_scope not in SITE_SCOPES:
        raise MlError("Unknown site scope %r (use 'wafer' or 'number')." % (site_scope,))
    if scheme_u == "LOFO":
        cols = ("SITE",) if site_scope == "number" else ("LOTID", "WAFERID", "SITE")
    else:
        cols = _SCHEME_COLUMNS[scheme_u]
    missing = [c for c in cols if c not in df.columns]
    if missing:
        raise MlError("%s needs the column(s) %s, which the table does not have."
                      % (scheme_u, ", ".join(missing)))
    n = len(df)
    if n == 0:
        return np.empty(0, dtype=object)
    codes, uniq = _join_codes([_label_codes(df[c]) for c in cols])
    labels = uniq[codes]
    if scheme_u == "LOFO":
        site = np.asarray(pd.to_numeric(df["SITE"], errors="coerce").astype("float64"), dtype=float)
        no_site = ~np.isfinite(site) | (site == -1)
        for pos in np.flatnonzero(no_site):
            labels[pos] = "?%d" % pos
    return labels


# ------------------------------------------------------------------------------------- dataclasses

@dataclass
class ValidationConfig:
    scheme: str = "LODO"
    alphas: Tuple[float, ...] = DEFAULT_ALPHAS
    standardize: bool = True
    max_missing: float = 0.2             # a feature with a larger NaN fraction is dropped before validation
    site_scope: str = "wafer"
    selection: SelectionConfig = field(default_factory=SelectionConfig)
    level: str = "STR"                   # the level the model is trained at (LEVELS)
    # How each fit chooses its alpha (decision D-30): 'scheme' leaves out the unit the scheme holds out
    # (wafers under LOWO when the training rows hold 3 or more, else dies, else rows), 'rows' is
    # RidgeCV's own leave-one-row-out. A record stored before this field read back as 'rows'.
    alpha_by: str = "scheme"
    # The feature TEM corresponds to (decision D-32): the baselines gain a ridge on it alone.
    main_feature: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        sel = self.selection
        return {
            "alpha_by": str(self.alpha_by),
            "main_feature": None if self.main_feature is None else str(self.main_feature),
            "level": str(self.level),
            "scheme": str(self.scheme),
            "alphas": [float(a) for a in self.alphas],
            "standardize": bool(self.standardize),
            "max_missing": float(self.max_missing),
            "site_scope": str(self.site_scope),
            "selection": {
                "method": str(sel.method),
                "max_features": None if sel.max_features is None else int(sel.max_features),
                "corr_prune": float(sel.corr_prune),
                "k_grid": [int(k) for k in sel.k_grid],
                "n_features": None if getattr(sel, "n_features", None) is None else int(sel.n_features),
                "keep": [str(f) for f in getattr(sel, "keep", ()) or ()],
                "prune": bool(getattr(sel, "prune", True)),
                "prune_floor": float(getattr(sel, "prune_floor", PRUNE_FLOOR)),
                "nested_rank": bool(getattr(sel, "nested_rank", True)),
            },
        }

    @staticmethod
    def from_dict(d: Dict[str, Any]) -> "ValidationConfig":
        d = dict(d or {})
        s = dict(d.get("selection") or {})
        base = SelectionConfig()
        mf = s.get("max_features", base.max_features)
        nf = s.get("n_features", None)
        sel = SelectionConfig(
            method=str(s.get("method", base.method)),
            max_features=None if mf is None else int(mf),
            corr_prune=float(s.get("corr_prune", base.corr_prune)),
            k_grid=tuple(int(k) for k in s.get("k_grid", base.k_grid)),
            n_features=None if nf is None else int(nf),
            keep=tuple(str(f) for f in s.get("keep") or ()),
            # stored before decision D-34: auto did not prune
            prune=bool(s.get("prune", False)),
            prune_floor=float(s.get("prune_floor", PRUNE_FLOOR)),
            # stored before decision D-36: one ranking on all training rows
            nested_rank=bool(s.get("nested_rank", False)),
        )
        mf_main = d.get("main_feature")
        return ValidationConfig(
            alpha_by=str(d.get("alpha_by") or "rows"),        # stored before D-30: alpha was chosen by rows
            main_feature=None if mf_main is None else str(mf_main),
            scheme=str(d.get("scheme", "LODO")),
            alphas=tuple(float(a) for a in d.get("alphas", DEFAULT_ALPHAS)),
            standardize=bool(d.get("standardize", True)),
            max_missing=float(d.get("max_missing", 0.2)),
            site_scope=str(d.get("site_scope", "wafer")),
            selection=sel,
            level=str(d.get("level") or "STR"),
        )


@dataclass
class CrossLevel:
    """The model scored at the level it was not trained at (contracts 2.2, Two levels)."""
    level: str                  # the level evaluated at
    how: str                    # 'aggregate' (trained STR, scored DIE) | 'apply' (trained DIE, scored STR)
    metrics: Dict[str, float]   # r2, rmse, mae, bias, pearson_r, n_rows, n_groups
    predictions: pd.DataFrame   # row (position in the other frame), group, y, y_pred, residual
    warnings: List[str]
    # how='apply' only (NaN for 'aggregate'): plain facts shown beside the score, never a warning.
    spread: float = float("nan")    # median over the selected features of sd(STR values) / sd(DIE training values)
    outside: float = float("nan")   # share of the STR feature values outside the training dies' range


@dataclass
class PreparedData:
    X: np.ndarray               # float64, (n_rows, n_features), NaN allowed
    y: np.ndarray               # float64, no NaN
    feature_names: List[str]
    groups: np.ndarray          # labels of group_labels for the kept rows
    row_index: np.ndarray       # positions of the kept rows in the frame given
    dropped_features: Dict[str, str]    # name -> reason ('missing 34 %', 'constant', 'not numeric')
    n_dropped_rows: int                 # rows without a target or without any feature value
    # The die of each kept row (LOTID|WAFERID|XINDEX|YINDEX), or None when the frame has no die
    # columns. Selection inside a fold leaves out whole dies of the training rows (select_features).
    selection_groups: Optional[np.ndarray] = None
    # The die key of each kept row (die_keys), or None without die columns; used by the levels.
    dies: Optional[np.ndarray] = None
    # level, target, n_dies, n_wafers, max_sites_per_die: facts for the warnings of combine.
    info: Dict[str, Any] = field(default_factory=dict)
    # Under LOWO the wafer code of each kept row (decision D-25): selection inside a fold then leaves
    # whole wafers out when the training rows hold at least 3 of them (else whole dies), because a
    # feature constant within a wafer looks predictive to a score that keeps the wafer's other dies.
    selection_outer: Optional[np.ndarray] = None
    # LOTID, WAFERID, XINDEX, YINDEX of the kept rows as label strings (None without die columns):
    # what fit_final_model records as the model's training wafers and dies.
    keys: Optional[pd.DataFrame] = None


@dataclass
class FoldBatch:
    """Opaque and picklable: the prepared arrays (once per batch), the config and the folds."""
    X: np.ndarray
    y: np.ndarray
    names: List[str]
    config: ValidationConfig
    folds: List[Tuple[str, np.ndarray]]     # (group label, test row positions)
    selection_groups: Optional[np.ndarray] = None
    # Trained DIE with `other`: the STR rows of this batch's held-out dies (_CrossRows), else None.
    cross: Optional["_CrossRows"] = None
    selection_outer: Optional[np.ndarray] = None     # PreparedData.selection_outer


@dataclass
class FoldResult:
    group: str
    test_index: np.ndarray      # positions into PreparedData rows
    y_true: np.ndarray
    y_pred: np.ndarray
    n_train: int
    alpha: float
    selected: List[str]
    train_rmse: float
    # Trained DIE with `other`: the fold's model on the STR rows of its held-out dies.
    cross_index: Optional[np.ndarray] = None    # positions in the other frame
    cross_pred: Optional[np.ndarray] = None
    cross_outside: int = 0      # of those rows' selected feature values, how many lie outside the
    cross_values: int = 0       # training dies' range, and how many there are
    # The fold's model (decision D-14): per selected feature, in the order chosen.
    coef: np.ndarray = field(default_factory=lambda: np.zeros(0))       # in the features' own units
    coef_std: np.ndarray = field(default_factory=lambda: np.zeros(0))   # for standardised inputs
    intercept: float = float("nan")
    # The baseline of the fold: the one-feature ridge of its best single feature (largest |r| with y
    # among the training rows), its predictions of the test rows, and the training mean.
    single_feature: Optional[str] = None
    single_pred: Optional[np.ndarray] = None
    train_mean: float = float("nan")
    notes: List[str] = field(default_factory=list)     # what selection said (pool smaller than k, ...)
    # With a main feature (decision D-32): the fold's one-feature ridge on it, on the test rows.
    main_pred: Optional[np.ndarray] = None
    # The alpha at an end of the grid: 'lower' / 'upper' ('' inside it) and the inner error's trend
    # there, 'flat' / 'falling' ('' when not at an end or not computable); the note is in `notes`.
    alpha_end: str = ""
    alpha_trend: str = ""
    # Decision D-34 (auto): the top k chosen before pruning (0 when auto did not score), the features
    # pruning dropped (in order) and the inner MSE of the top k and of what was kept (NaN without auto).
    k_ranked: int = 0
    pruned: List[str] = field(default_factory=list)
    inner_before: float = float("nan")
    inner_after: float = float("nan")


@dataclass
class _CrossRows:
    """STR rows of `other` a DIE-level fold predicts: positions, features (in the PreparedData
    feature order) and, per fold group, the indices into these arrays."""
    pos: np.ndarray
    X: np.ndarray
    by_group: Dict[str, np.ndarray]


def _num_or_none(v) -> Optional[float]:
    v = float(v)
    return v if np.isfinite(v) else None


def _recipe_fields(v) -> Dict[str, str]:
    """One care area's image record as plain text: digest, fingerprint, recipe, and `pixel_mode` when the record has one
    (records kept before the bit depth was recorded have none: unknown, `recipe.check_prediction`)."""
    out = {"digest": str(v.get("digest") or ""), "fingerprint": str(v.get("fingerprint") or ""),
           "recipe": str(v.get("recipe") or "")}
    if v.get("pixel_mode"):
        out["pixel_mode"] = str(v["pixel_mode"])
    return out


@dataclass
class FinalModel:
    features: List[str]         # the selected features, in order
    coef: np.ndarray            # per feature, in the feature's own units
    coef_std: np.ndarray        # per feature, for standardised inputs (comparable sizes)
    intercept: float
    alpha: float
    impute: np.ndarray          # the median used for a missing value, per feature
    x_mean: np.ndarray
    x_scale: np.ndarray
    level: str = "STR"
    # per feature, over the training rows (NaN ignored): the range predict_report checks against
    x_min: np.ndarray = field(default_factory=lambda: np.zeros(0))
    x_max: np.ndarray = field(default_factory=lambda: np.zeros(0))
    # what it was trained on (decision D-25): (lot, wafer) and (lot, wafer, x, y), sorted; empty for a
    # model stored before they were kept, or trained on a table without the die columns
    train_wafers: List[Tuple[str, str]] = field(default_factory=list)
    train_dies: List[Tuple[str, str, int, int]] = field(default_factory=list)
    # its alpha at an end of the grid: 'lower' / 'upper' ('' inside it), the trend of the error there
    # ('flat' / 'falling') and the sentence saying so ('' inside the grid or for an older model)
    alpha_end: str = ""
    alpha_trend: str = ""
    alpha_note: str = ""
    # Decision D-34, as on FoldResult, plus the sentence saying what pruning did ('' when auto did not
    # prune or for an older model)
    k_ranked: int = 0
    pruned: List[str] = field(default_factory=list)
    inner_before: float = float("nan")
    inner_after: float = float("nan")
    prune_note: str = ""
    # Decision D-58 (the image recipe): per care area the digest and the fingerprint text of the settings its `IMG_`
    # features were made under, and the recipe's name or "": {carearea: {"digest", "fingerprint", "recipe"}}. Empty for a
    # model with no image feature and for a model trained before this wave (`semlab.ml.recipe.record_words` tells which).
    image_recipes: Dict[str, Dict[str, str]] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "image_recipes": {str(ca): _recipe_fields(v) for ca, v in dict(self.image_recipes or {}).items()},
            "k_ranked": int(self.k_ranked),
            "pruned": [str(f) for f in self.pruned],
            "inner_before": _num_or_none(self.inner_before),
            "inner_after": _num_or_none(self.inner_after),
            "prune_note": str(self.prune_note),
            "alpha_end": str(self.alpha_end),
            "alpha_trend": str(self.alpha_trend),
            "alpha_note": str(self.alpha_note),
            "train_wafers": [[str(l), str(w)] for l, w in self.train_wafers],
            "train_dies": [[str(l), str(w), int(x), int(y)] for l, w, x, y in self.train_dies],
            "x_min": [float(v) for v in np.asarray(self.x_min, dtype=float)],
            "x_max": [float(v) for v in np.asarray(self.x_max, dtype=float)],
            "level": str(self.level),
            "features": [str(f) for f in self.features],
            "coef": [float(v) for v in np.asarray(self.coef, dtype=float)],
            "coef_std": [float(v) for v in np.asarray(self.coef_std, dtype=float)],
            "intercept": float(self.intercept),
            "alpha": float(self.alpha),
            "impute": [float(v) for v in np.asarray(self.impute, dtype=float)],
            "x_mean": [float(v) for v in np.asarray(self.x_mean, dtype=float)],
            "x_scale": [float(v) for v in np.asarray(self.x_scale, dtype=float)],
        }

    @staticmethod
    def from_dict(d: Dict[str, Any]) -> "FinalModel":
        def arr(key):
            return np.asarray(d.get(key) or [], dtype=float)
        return FinalModel(
            features=[str(f) for f in d.get("features") or []],
            coef=arr("coef"), coef_std=arr("coef_std"),
            intercept=float(d.get("intercept", 0.0)), alpha=float(d.get("alpha", float("nan"))),
            impute=arr("impute"), x_mean=arr("x_mean"), x_scale=arr("x_scale"),
            level=str(d.get("level") or "STR"),
            x_min=arr("x_min"), x_max=arr("x_max"),     # empty for a model stored before they existed
            train_wafers=[(str(t[0]), str(t[1])) for t in d.get("train_wafers") or []],
            train_dies=[(str(t[0]), str(t[1]), int(t[2]), int(t[3])) for t in d.get("train_dies") or []],
            alpha_end=str(d.get("alpha_end") or ""), alpha_trend=str(d.get("alpha_trend") or ""),
            alpha_note=str(d.get("alpha_note") or ""),
            k_ranked=int(d.get("k_ranked") or 0),
            pruned=[str(f) for f in d.get("pruned") or []],
            inner_before=float(d["inner_before"]) if d.get("inner_before") is not None else float("nan"),
            inner_after=float(d["inner_after"]) if d.get("inner_after") is not None else float("nan"),
            prune_note=str(d.get("prune_note") or ""),
            image_recipes={str(ca): _recipe_fields(v) for ca, v in dict(d.get("image_recipes") or {}).items()},
        )


@dataclass
class ReferenceCheck:
    """Decision D-36: the validated model against one feature alone, the main feature when the run has
    one (its baseline 'main_feature:<f>'), else the best single feature ('best_single:<f>'). Both are
    out of fold on the same rows; the difference is paired over the held-out groups."""
    not_better: bool            # the model's RMSE is not below the reference's (relative margin 1e-9)
    reference: str              # 'main_feature' or 'best_single'
    feature: str                # the reference's feature
    model_rmse: float
    reference_rmse: float
    diff_mse: float             # model MSE - reference MSE (> 0: the model is worse)
    se_diff_mse: float          # SE of diff_mse paired over the held-out groups; NaN under 10 groups
    n_groups: int

    def to_dict(self) -> Dict[str, Any]:
        return {"not_better": bool(self.not_better), "reference": str(self.reference),
                "feature": str(self.feature), "model_rmse": _num_or_none(self.model_rmse),
                "reference_rmse": _num_or_none(self.reference_rmse), "diff_mse": _num_or_none(self.diff_mse),
                "se_diff_mse": _num_or_none(self.se_diff_mse), "n_groups": int(self.n_groups)}

    @staticmethod
    def from_dict(d: Optional[Dict[str, Any]]) -> Optional["ReferenceCheck"]:
        if not d:
            return None

        def num(key):
            v = d.get(key)
            return float(v) if v is not None else float("nan")
        return ReferenceCheck(not_better=bool(d.get("not_better", False)), reference=str(d.get("reference") or ""),
                              feature=str(d.get("feature") or ""), model_rmse=num("model_rmse"),
                              reference_rmse=num("reference_rmse"), diff_mse=num("diff_mse"),
                              se_diff_mse=num("se_diff_mse"), n_groups=int(d.get("n_groups") or 0))


REFERENCE_MIN_GROUPS = 10      # no standard error of the paired difference from fewer groups (R-88)


@dataclass
class ValidationResult:
    scheme: str
    config: ValidationConfig
    n_rows: int
    n_groups: int
    n_features_in: int
    metrics: Dict[str, float]           # r2, rmse, mae, bias, pearson_r, train_rmse, rmse_fold_mean, rmse_fold_std
    predictions: pd.DataFrame           # row, group, y, y_pred, residual
    folds: pd.DataFrame                 # group, n_train, n_test, alpha, n_selected, rmse, train_rmse
    selection: pd.DataFrame             # feature, frequency, in_final, coef, coef_std
    final_model: FinalModel
    dropped_features: Dict[str, str]
    warnings: List[str]
    duration_s: float
    level: str = "STR"
    cross: Optional[CrossLevel] = None   # None when no frame of the other level was given
    # decision D-14: one row per fold and offered feature (group, feature, selected, rank, coef, coef_std)
    fold_features: pd.DataFrame = field(default_factory=lambda: pd.DataFrame(
        columns=["group", "feature", "selected", "rank", "coef", "coef_std"]))
    # name ('mean', 'best_single:<feature>'), r2, rmse, mae
    baselines: pd.DataFrame = field(default_factory=lambda: pd.DataFrame(columns=["name", "r2", "rmse", "mae"]))
    # r2_lo, r2_hi, rmse_lo, rmse_hi, level (0.95), n_boot: bootstrap over groups; NaN under 3 groups
    ci: Dict[str, float] = field(default_factory=dict)
    # decision D-25: the group of the largest fold RMSE (metrics['rmse_fold_max']); None without folds
    worst_group: Optional[str] = None
    # decision D-36: the model against the main feature alone (else the best single feature); None when
    # the run has neither baseline
    reference_check: Optional[ReferenceCheck] = None


@dataclass
class LevelComparison:
    scheme: str
    table: pd.DataFrame     # 4 rows: trained, evaluated, r2, rmse, mae, bias, n_rows, n_groups
    str_result: ValidationResult
    die_result: ValidationResult
    messages: List[str]


def die_keys(df: pd.DataFrame) -> np.ndarray:
    """'LOTID|WAFERID|XINDEX|YINDEX' per row (the LODO labels)."""
    return group_labels(df, "LODO")


def _level_of(config: ValidationConfig) -> str:
    level = str(getattr(config, "level", "STR") or "STR").upper()
    if level not in LEVELS:
        raise MlError("Unknown level %r (use STR or DIE)." % (getattr(config, "level", None),))
    return level


# ----------------------------------------------------------------------------------------- prepare

def _numeric_column(s: pd.Series) -> Optional[np.ndarray]:
    """float64 values of a column, or None when it holds text that is not a number."""
    if pd.api.types.is_bool_dtype(s) or pd.api.types.is_numeric_dtype(s):
        v = np.array(s.astype("float64"), dtype=np.float64)
    else:
        conv = pd.to_numeric(s, errors="coerce")
        if bool((conv.isna() & s.notna()).any()):
            return None
        v = np.array(conv.astype("float64"), dtype=np.float64)
    v[~np.isfinite(v)] = np.nan
    return v


def prepare_xy(df: pd.DataFrame, features: Sequence[str], config: ValidationConfig,
               target: str = "TEM") -> PreparedData:
    """The rows and features a model can use, with their group labels (contracts 2.2)."""
    if target not in df.columns:
        raise MlError("The table has no target column %r." % (target,))
    labels_all = group_labels(df, config.scheme, config.site_scope)
    n_all = len(df)
    yv = _numeric_column(df[target])
    if yv is None:
        raise MlError("The target column %r is not numeric." % (target,))
    has_y = np.isfinite(yv)
    # Too few groups or dies is said first: with one die every feature is also constant.
    n_groups_y = len(pd.unique(np.asarray(labels_all[has_y], dtype=object)))
    if n_groups_y < 2:
        raise MlError("Only %d %s group is left; leave-one-group-out needs at least 2."
                      % (n_groups_y, str(config.scheme).upper()))
    if _level_of(config) == "DIE":
        if all(c in df.columns for c in _SCHEME_COLUMNS["LODO"]):
            n_dies_y = len(pd.unique(np.asarray(group_labels(df, "LODO")[has_y], dtype=object)))
        else:
            n_dies_y = int(has_y.sum())
        if n_dies_y < 3:
            raise MlError("A DIE-level model needs at least 3 dies with TEM; this data has %d." % n_dies_y)

    names = []   # type: List[str]
    seen = set()
    for f in features:
        f = str(f)
        if f not in seen and f != target:
            seen.add(f)
            names.append(f)

    dropped = {}   # type: Dict[str, str]
    cols = []
    kept_names = []
    n_y = int(has_y.sum())
    for f in names:
        if f not in df.columns:
            dropped[f] = "not in table"
            continue
        v = _numeric_column(df[f])
        if v is None:
            dropped[f] = "not numeric"
            continue
        vy = v[has_y]
        miss = float(np.isnan(vy).mean()) if n_y else 1.0
        if miss > config.max_missing:
            dropped[f] = "missing %d %%" % int(round(miss * 100))
            continue
        valid = vy[~np.isnan(vy)]
        if valid.size == 0 or float(valid.max() - valid.min()) == 0.0:
            dropped[f] = "constant"
            continue
        cols.append(v)
        kept_names.append(f)

    if not kept_names:
        raise MlError("No usable feature is left (every feature was dropped: %s)."
                      % (", ".join("%s: %s" % kv for kv in dropped.items()) or "none was given"))
    X_all = np.column_stack(cols)
    keep = has_y & np.isfinite(X_all).any(axis=1)
    rows = np.flatnonzero(keep)
    if rows.size == 0:
        raise MlError("No row has both a target value and a feature value.")
    groups = np.asarray(labels_all[rows], dtype=object)
    n_groups = len(pd.unique(groups))
    if n_groups < 2:
        raise MlError("Only %d %s group is left; leave-one-group-out needs at least 2."
                      % (n_groups, str(config.scheme).upper()))
    level = _level_of(config)
    has_die = all(c in df.columns for c in _SCHEME_COLUMNS["LODO"])
    dies = np.asarray(group_labels(df, "LODO")[rows], dtype=object) if has_die else None
    n_dies = len(pd.unique(dies)) if dies is not None else int(rows.size if level == "DIE" else 0)
    if level == "DIE" and n_dies < 3:
        raise MlError("A DIE-level model needs at least 3 dies with TEM; this data has %d." % n_dies)
    info = {"level": level, "target": target, "n_dies": int(n_dies)}   # type: Dict[str, Any]
    if dies is not None:
        wafers = group_labels(df, "LOWO")[rows]
        info["n_wafers"] = int(len(pd.unique(wafers)))
        if "SITE" in df.columns:
            site = pd.Series(np.asarray(pd.to_numeric(df["SITE"], errors="coerce"))[rows])
            # dies are label strings (never categorical); observed=True all the same (pandas 2.0.3)
            info["max_sites_per_die"] = int(site.groupby(pd.Series(dies), observed=True).nunique().max())
    sel_labels = dies if dies is not None else groups
    sel_codes, _ = pd.factorize(pd.Series(sel_labels, dtype=object), sort=False)
    outer = None
    keys = None
    if dies is not None:
        keys = pd.DataFrame({c: np.asarray(_label_strings(df[c]), dtype=object)[rows]
                             for c in _SCHEME_COLUMNS["LODO"]}, columns=list(_SCHEME_COLUMNS["LODO"]))
        if str(config.scheme).upper() == "LOWO":
            outer = np.asarray(pd.factorize(pd.Series(groups, dtype=object), sort=False)[0], dtype=np.int64)
    return PreparedData(
        selection_outer=outer,
        keys=keys,
        X=np.ascontiguousarray(X_all[rows], dtype=np.float64),
        y=np.ascontiguousarray(yv[rows], dtype=np.float64),
        feature_names=kept_names,
        groups=groups,
        row_index=rows.astype(np.int64),
        dropped_features=dropped,
        n_dropped_rows=int(n_all - rows.size),
        selection_groups=np.asarray(sel_codes, dtype=np.int64),
        dies=dies,
        info=info,
    )


# --------------------------------------------------------------------------------------- one fold

@dataclass
class _Fit:
    cols: List[int]             # indices into the columns given, selected, in order
    impute: np.ndarray          # per selected column
    mean: np.ndarray
    scale: np.ndarray
    coef_std: np.ndarray        # on the transformed (scaled when standardize) inputs
    intercept_t: float          # intercept on the transformed inputs
    alpha: float
    train_rmse: float
    notes: List[str] = field(default_factory=list)
    # the best single feature (largest |r| with y): column index, its median, mean, scale, and the
    # one-feature ridge on the transformed column (coef, intercept); None without a usable column
    single: Optional[Tuple[int, float, float, float, float, float]] = None
    main: Optional[Tuple[int, float, float, float, float, float]] = None    # the same for the main feature
    # the alpha at an end of the grid: (end 'lower'/'upper', trend 'flat'/'falling'/'', the note)
    edge: Optional[Tuple[str, str, str]] = None
    # decision D-34: what auto's pruning did (select_features' info, the dropped columns as indices into
    # the columns given); None when auto did not score
    prune: Optional[Dict[str, Any]] = None


# At an end of the grid, the inner error is "flat" when the next value inwards is within this share of it
# (relative MSE); otherwise it was still falling toward the end and the search stopped there.
ALPHA_FLAT = 1e-3
_EDGE_NOTE = "The chosen alpha ("


def _alpha_edge(alpha: float, grid: Sequence[float], mse: Optional[np.ndarray], Xs: np.ndarray,
                y: np.ndarray) -> Optional[Tuple[str, str, str]]:
    """(end, trend, note) when `alpha` is the lowest or the highest value of the grid (3 or more
    values), else None. The trend compares the inner error at the end with that at the next value
    inwards: within ALPHA_FLAT (relative) it is 'flat' (alpha does not matter there), else 'falling'
    (the search stopped at the end, not where the error turned). `mse` is the error per grid value the
    alpha was chosen from (alpha_by='scheme'); None takes RidgeCV's leave-one-row-out error at the two
    values. '' when it cannot be computed."""
    g = np.asarray(grid, dtype=float)
    u = np.unique(g[np.isfinite(g)])
    if u.size < 3 or not np.isfinite(alpha):
        return None
    if np.isclose(alpha, u[0], rtol=1e-9, atol=0.0):
        end, a_end, a_nb = "lower", float(u[0]), float(u[1])
    elif np.isclose(alpha, u[-1], rtol=1e-9, atol=0.0):
        end, a_end, a_nb = "upper", float(u[-1]), float(u[-2])
    else:
        return None
    e = np.full(2, np.inf)
    if mse is not None:
        mse = np.asarray(mse, dtype=float)
        for j, a in enumerate((a_end, a_nb)):
            hit = np.flatnonzero(np.isclose(g, a, rtol=1e-9, atol=0.0))
            if hit.size:
                e[j] = float(mse[int(hit[0])])
    elif Xs.shape[1]:
        from .select import row_mse_alphas
        e = row_mse_alphas(Xs, y, [a_end, a_nb])
    which = "lowest" if end == "lower" else "highest"
    head = "%s%.4g) is the %s of the grid" % (_EDGE_NOTE, a_end, which)
    if not (np.isfinite(e).all() and e[0] >= 0.0):
        return end, "", head + "; its inner error could not be compared with the next value."
    r_end, r_nb = float(np.sqrt(e[0])), float(np.sqrt(e[1]))
    nums = "inner RMSE %.4g at %.4g, %.4g at %.4g" % (r_nb, a_nb, r_end, a_end)
    if e[1] - e[0] <= ALPHA_FLAT * max(e[0], 1e-300):
        why = ("alpha does not matter at that end (the fit is close to plain least squares)" if end == "lower"
               else "more shrinkage would change little")
        return end, "flat", "%s, where the inner error is flat (%s): %s." % (head, nums, why)
    why = ("less shrinkage is asked for; a grid reaching lower alphas may fit better" if end == "lower"
           else "more shrinkage is asked for (the model wants to lean less on its features); a grid reaching "
                "higher alphas may fit better")
    return end, "falling", "%s and the inner error was still falling toward it (%s): %s." % (head, nums, why)


def _ridge1_groups(x: np.ndarray, y: np.ndarray, codes: np.ndarray,
                   alphas: Sequence[float]) -> Tuple[float, float]:
    """The one-column ridge (coef, intercept) with the alpha whose leave-one-GROUP-out error is lowest
    (first of equal), from per-group sums gathered by bincount: no call per group (decision D-30)."""
    a = np.asarray(alphas, dtype=float)
    xm, ym = float(x.mean()), float(y.mean())
    xc, yc = x - xm, y - ym
    G = int(codes.max()) + 1
    N = np.bincount(codes, minlength=G).astype(float)
    sx = np.bincount(codes, xc, G)
    sy = np.bincount(codes, yc, G)
    sxx = np.bincount(codes, xc * xc, G)
    sxy = np.bincount(codes, xc * yc, G)
    syy = np.bincount(codes, yc * yc, G)
    Nn, Sx, Sy, Sxx, Sxy = (N.sum() - N, sx.sum() - sx, sy.sum() - sy, sxx.sum() - sxx, sxy.sum() - sxy)
    with np.errstate(divide="ignore", invalid="ignore"):
        det = Nn[None, :] * (Sxx[None, :] + a[:, None]) - (Sx * Sx)[None, :]            # (na, G)
        b1 = (Nn * Sxy - Sx * Sy)[None, :] / det
        b0 = (Sy[None, :] - b1 * Sx[None, :]) / Nn[None, :]
        sse = (syy[None, :] - 2.0 * (b0 * sy[None, :] + b1 * sxy[None, :])
               + b0 * b0 * N[None, :] + 2.0 * b0 * b1 * sx[None, :] + b1 * b1 * sxx[None, :])
        mse = sse.sum(axis=1) / float(x.size)
    mse = np.where(np.isfinite(mse), mse, np.inf)
    g = float(sxx.sum())
    coef = float(sxy.sum()) / (g + float(a[_first_min(mse)]))
    return coef, ym - coef * xm


def _alpha_units(config: "ValidationConfig", sel_groups: Optional[np.ndarray], sel_outer: Optional[np.ndarray],
                 n: int, notes: List[str]) -> Optional[np.ndarray]:
    """What the choice of alpha leaves out on these training rows (decision D-30): None for single rows
    (alpha_by='rows', or too few groups), else the group label of each row: the wafers under LOWO when
    they are 3 or more, else the dies when they are 3 or more (and not one row each)."""
    by = str(getattr(config, "alpha_by", "scheme") or "scheme").lower()
    if by not in ALPHA_BY:
        raise MlError("Unknown alpha_by %r (use 'scheme' or 'rows')." % (by,))
    if by == "rows":
        return None
    n_w = None
    if sel_outer is not None and len(sel_outer):
        n_w = int(np.unique(sel_outer).size)
        if n_w >= 3:
            return sel_outer
    n_d = int(np.unique(sel_groups).size) if sel_groups is not None and len(sel_groups) else 0
    if 3 <= n_d < n:
        if n_w is not None:
            notes.append("The choice of alpha left out dies, not wafers: the training rows hold only %d wafer%s."
                         % (n_w, "" if n_w == 1 else "s"))
        return sel_groups
    if sel_groups is not None and n_d < n:
        notes.append("The choice of alpha left out single rows, not dies: the training rows hold only %d die%s."
                     % (n_d, "" if n_d == 1 else "s"))
    return None       # one row per die (DIE level): leaving a die out is leaving a row out


def _merge_notes(notes: List[str]) -> List[str]:
    """One note when selection and the choice of alpha fell back for the same reason."""
    out = list(notes)
    for prefix in ("dies, not wafers", "single rows, not dies"):
        s = [x for x in out if x.startswith("Selection left out " + prefix)]
        a = [x for x in out if x.startswith("The choice of alpha left out " + prefix)]
        if s and a and s[0].split(":", 1)[1] == a[0].split(":", 1)[1]:
            out[out.index(s[0])] = "Selection and the choice of alpha left out " + s[0][len("Selection left out "):]
            out.remove(a[0])
    return out


_ALPHA_TIE = 1e-10


def _first_min(mse: np.ndarray) -> int:
    """The first alpha whose error is the lowest up to 1e-10 of it: two exact routes to the same
    errors (the fit and the combination table) then choose the same alpha where the curve is flat."""
    mse = np.asarray(mse, dtype=float)
    ok = np.isfinite(mse)
    if not ok.any():
        return 0
    best = float(mse[ok].min())
    return int(np.flatnonzero(ok & (mse <= best + _ALPHA_TIE * abs(best)))[0])


def _codes(labels: np.ndarray) -> np.ndarray:
    return pd.factorize(pd.Series(labels, dtype=object), sort=False)[0].astype(np.int64)


def _ridge1(x: np.ndarray, y: np.ndarray, alphas: Sequence[float]) -> Tuple[float, float]:
    """RidgeCV(alphas) on one column, in closed form: (coef, intercept). The alpha is the first with
    the lowest leave-one-row-out error, as RidgeCV chooses it."""
    n = x.shape[0]
    xm, ym = float(x.mean()), float(y.mean())
    xc, yc = x - xm, y - ym
    u = xc * xc
    g = float(u.sum())
    xy = float(xc @ yc)
    a = np.asarray(alphas, dtype=float)
    b = xy / (g + a)                                                    # (na,)
    d = 1.0 / (g + a)
    c = 1.0 / n
    h_max = c + float(u.max()) * float(d.max()) if n else 1.0
    if h_max < _SERIES_MAX_LEVERAGE:
        # Many rows: 1/(1-h)^2 = sum_p (p+1) h^p converges fast (h < 0.01; the terms beyond p = 8 are
        # below 1e-17 of the sum), and with h = c + d u every term is a combination of the moments
        # sum y^2 u^q, sum y x u^q, sum u^(q+1): one pass over the rows for all alphas.
        P = 1
        while P < _SERIES_TERMS and (P + 2) * h_max ** (P + 1) >= 1e-17:
            P += 1
        U = np.empty((n, P + 1))
        U[:, 0] = 1.0
        for q in range(1, P + 1):
            np.multiply(U[:, q - 1], u, out=U[:, q])
        A, B, C = np.matmul(np.stack([yc * yc, yc * xc, u]), U)              # one product for all moments
        mom = A[None, :] - 2.0 * b[:, None] * B[None, :] + (b * b)[:, None] * C[None, :]   # (na, P+1)
        total = np.zeros(a.size)
        for p in range(P + 1):
            s = np.zeros(a.size)
            for j in range(p + 1):
                s += _BINOM[p][j] * c ** (p - j) * d ** j * mom[:, j]
            total += (p + 1) * s
        mse = total / n
    else:
        h = c + u[:, None] * d[None, :]
        with np.errstate(divide="ignore", invalid="ignore"):
            res = (yc[:, None] - xc[:, None] * b[None, :]) / (1.0 - h)
            mse = np.mean(res * res, axis=0)
    mse = np.where(np.isfinite(mse), mse, np.inf)
    coef = float(b[int(np.argmin(mse))])
    return coef, ym - coef * xm


_SERIES_MAX_LEVERAGE = 0.01
_SERIES_TERMS = 8
_BINOM = [[1.0]]
for _p in range(1, _SERIES_TERMS + 1):
    _BINOM.append([1.0] + [_BINOM[-1][_j - 1] + _BINOM[-1][_j] for _j in range(1, _p)] + [1.0])


def _best_single_col(Xt: np.ndarray, y: np.ndarray, standardized: bool) -> int:
    """The column with the largest |r| with y (first of equal). Standardised columns have mean 0 and
    sd 1, so |r| is |X'(y - mean)| up to one factor: one product instead of a centred copy."""
    if standardized:
        r = np.abs(Xt.T @ (y - y.mean()))
        r[~np.isfinite(r)] = 0.0
        return int(np.argmax(r))
    return _top_feature(Xt, y)


def _selection_units(config: ValidationConfig, sel_groups: Optional[np.ndarray],
                     sel_outer: Optional[np.ndarray], notes: List[str]) -> Optional[np.ndarray]:
    """The groups selection leaves out on these training rows: the wafers (`sel_outer`, LOWO) when
    they hold at least 3, else the dies; a note says when it falls back."""
    method = str(getattr(config.selection, "method", "auto")).lower()
    if method == "none" or (method == "auto" and getattr(config.selection, "n_features", None) is not None):
        return sel_groups           # nothing is scored

    n_w = None
    if sel_outer is not None and len(sel_outer):
        n_w = int(np.unique(sel_outer).size)
        if n_w >= 3:
            return sel_outer
    n_d = int(np.unique(sel_groups).size) if sel_groups is not None and len(sel_groups) else None
    rows_out = n_d is not None and n_d < 3 and _level_of(config) == "STR"
    if rows_out:
        notes.append("Selection left out single rows, not dies: the training rows hold only %d die%s."
                     % (n_d, "" if n_d == 1 else "s"))
    elif n_w is not None:
        notes.append("Selection left out dies, not wafers: the training rows hold only %d wafer%s."
                     % (n_w, "" if n_w == 1 else "s"))
    return sel_groups


def _fit_steps(X: np.ndarray, y: np.ndarray, config: ValidationConfig,
               sel_groups: Optional[np.ndarray] = None, sel_outer: Optional[np.ndarray] = None,
               names: Optional[Sequence[str]] = None) -> _Fit:
    """Steps 2 to 5 of the fold procedure on the given (training) rows only. `sel_groups` are the
    dies of those rows and `sel_outer` (LOWO) their wafers; select_features leaves out the wafers when
    there are 3 or more, else the dies, and so does the choice of alpha under alpha_by='scheme'.
    `names` (of X's columns) finds SelectionConfig.keep and the main feature."""
    from sklearn.linear_model import RidgeCV

    notes = []   # type: List[str]
    a_units = _alpha_units(config, sel_groups, sel_outer, X.shape[0], notes)
    a_codes = _codes(a_units) if a_units is not None else None
    sel_groups = _selection_units(config, sel_groups, sel_outer, notes)
    notes[:] = _merge_notes(notes)
    n, m = X.shape
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)     # all-NaN column: median 0.0 below
        med = np.nanmedian(X, axis=0) if n else np.zeros(m)
    med = np.where(np.isfinite(med), med, 0.0)
    Xi = np.where(np.isnan(X), med[None, :], X)
    mean = Xi.mean(axis=0)
    std = Xi.std(axis=0)
    usable = np.flatnonzero(std >= MIN_STD)
    if usable.size == 0 or n < 2:
        ymean = float(y.mean()) if n else 0.0
        return _Fit([], np.zeros(0), np.zeros(0), np.ones(0), np.zeros(0), ymean, float("nan"),
                    float(np.sqrt(np.mean((y - ymean) ** 2))) if n else float("nan"), notes=notes)
    if config.standardize:
        Xt = (Xi[:, usable] - mean[usable]) / std[usable]
    else:
        Xt = Xi[:, usable]
    pos = {}   # type: Dict[str, int]
    if names is not None:
        pos = {str(names[int(u)]): j for j, u in enumerate(usable)}      # name -> column of Xt
    keep = []
    for f in getattr(config.selection, "keep", ()) or ():
        if str(f) in pos:
            keep.append(pos[str(f)])
        elif names is not None:
            notes.append("The feature to keep %s is not usable here (missing, constant or not offered)." % f)
    sel_info = {}   # type: Dict[str, Any]
    chosen = select_features(Xt, y, config.selection, config.alphas, groups=sel_groups, notes=notes, keep=keep,
                             info=sel_info)
    prune = None
    if sel_info:
        prune = dict(sel_info)
        prune["pruned"] = [int(usable[c]) for c in sel_info.get("pruned", [])]
    Xs = Xt[:, chosen]
    alphas = tuple(float(a) for a in config.alphas)
    grid_mse = None
    if a_codes is not None:
        # decision D-30: the alpha whose leave-one-unit-out error is lowest (first of equal), then the
        # ridge with that alpha alone (RidgeCV on a one-value grid is that ridge)
        from .select import _GroupLoo
        mse = _GroupLoo(Xs, y, a_codes, alphas).mse_alphas(list(range(Xs.shape[1])))
        if np.isfinite(mse).any():
            grid_mse = mse
            alphas = [alphas[_first_min(mse)]]      # a list: sklearn writes into a one-alpha grid
    model = RidgeCV(alphas=alphas).fit(Xs, y)
    edge = _alpha_edge(float(model.alpha_), config.alphas, grid_mse, Xs, y)
    if edge is not None:
        notes.append(edge[2])
    fitted = model.predict(Xs)
    cols = [int(usable[c]) for c in chosen]

    def one(col: int) -> Tuple[int, float, float, float, float, float]:
        if a_codes is not None:
            c1, i1 = _ridge1_groups(Xt[:, col], y, a_codes, config.alphas)
        else:
            c1, i1 = _ridge1(Xt[:, col], y, config.alphas)
        u = int(usable[col])
        return (u, float(med[u]), float(mean[u]), float(std[u]), c1, i1)
    single = one(_best_single_col(Xt, y, config.standardize))
    main = None
    mf = getattr(config, "main_feature", None)
    if mf is not None and str(mf) in pos:
        main = one(pos[str(mf)])
    return _Fit(
        cols=cols,
        impute=med[cols],
        mean=mean[cols],
        scale=std[cols],
        coef_std=np.asarray(model.coef_, dtype=float).ravel(),
        intercept_t=float(model.intercept_),
        alpha=float(model.alpha_),
        train_rmse=float(np.sqrt(np.mean((y - fitted) ** 2))),
        notes=notes,
        single=single,
        main=main,
        edge=edge,
        prune=prune,
    )


def _own_units(fit: _Fit, standardize: bool) -> Tuple[np.ndarray, np.ndarray, float]:
    """(coef in the features' own units, coef for standardised inputs, intercept in own units)."""
    sd = fit.scale
    if standardize:
        coef = fit.coef_std / sd
        coef_std = fit.coef_std.copy()
        intercept = fit.intercept_t - float(np.sum(coef * fit.mean))
    else:
        coef = fit.coef_std.copy()
        coef_std = coef * sd
        intercept = fit.intercept_t
    return np.asarray(coef, dtype=float), np.asarray(coef_std, dtype=float), float(intercept)


def _apply_single(fit: _Fit, X: np.ndarray, standardize: bool, which: str = "single") -> np.ndarray:
    one = fit.single if which == "single" else fit.main
    if one is None:
        return np.full(X.shape[0], fit.intercept_t)
    col, med, mean, scale, coef, icpt = one
    x = X[:, col]
    x = np.where(np.isnan(x), med, x)
    if standardize:
        x = (x - mean) / scale
    return icpt + coef * x


def _apply(fit: _Fit, X: np.ndarray, standardize: bool) -> np.ndarray:
    if not fit.cols:
        return np.full(X.shape[0], fit.intercept_t)
    Xs = X[:, fit.cols]
    Xs = np.where(np.isnan(Xs), fit.impute[None, :], Xs)
    if standardize:
        Xs = (Xs - fit.mean) / fit.scale
    return fit.intercept_t + Xs @ fit.coef_std


def _run_fold(X, y, names, config, group, test_index, sel_groups=None, cross=None, sel_outer=None) -> FoldResult:
    test_index = np.asarray(test_index, dtype=np.int64)
    train = np.ones(X.shape[0], dtype=bool)
    train[test_index] = False
    fit = _fit_steps(X[train], y[train], config, None if sel_groups is None else sel_groups[train],
                     None if sel_outer is None else sel_outer[train], names=names)
    y_pred = _apply(fit, X[test_index], config.standardize)   # step 6: first look at the test rows
    c_index, c_pred, c_out, c_all = None, None, 0, 0
    if cross is not None:
        idx = cross.by_group.get(str(group))
        if idx is None:
            idx = np.zeros(0, dtype=np.int64)
        Xo = cross.X[idx]
        c_index = cross.pos[idx].astype(np.int64)
        c_pred = np.asarray(_apply(fit, Xo, config.standardize), dtype=float)
        if fit.cols and idx.size:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", RuntimeWarning)
                lo = np.nanmin(X[train][:, fit.cols], axis=0)
                hi = np.nanmax(X[train][:, fit.cols], axis=0)
            vals = Xo[:, fit.cols]
            ok = ~np.isnan(vals)
            c_all = int(ok.sum())
            c_out = int((ok & ((vals < lo[None, :]) | (vals > hi[None, :]))).sum())
    coef, coef_std, intercept = _own_units(fit, config.standardize)
    y_train = y[train]
    return FoldResult(
        coef=coef, coef_std=coef_std, intercept=intercept,
        single_feature=None if fit.single is None else names[fit.single[0]],
        single_pred=np.asarray(_apply_single(fit, X[test_index], config.standardize), dtype=float),
        main_pred=(None if fit.main is None else
                   np.asarray(_apply_single(fit, X[test_index], config.standardize, "main"), dtype=float)),
        train_mean=float(y_train.mean()) if y_train.size else float("nan"),
        notes=list(fit.notes),
        cross_index=c_index, cross_pred=c_pred, cross_outside=c_out, cross_values=c_all,
        group=str(group),
        test_index=test_index,
        y_true=y[test_index].copy(),
        y_pred=np.asarray(y_pred, dtype=float),
        n_train=int(train.sum()),
        alpha=fit.alpha,
        selected=[names[c] for c in fit.cols],
        train_rmse=fit.train_rmse,
        alpha_end="" if fit.edge is None else fit.edge[0],
        alpha_trend="" if fit.edge is None else fit.edge[1],
        **_prune_fields(fit, names),
    )


def _prune_fields(fit: _Fit, names: Sequence[str]) -> Dict[str, Any]:
    """k_ranked, pruned (names), inner_before, inner_after of a fit (decision D-34)."""
    p = fit.prune
    if not p:
        return {"k_ranked": 0, "pruned": [], "inner_before": float("nan"), "inner_after": float("nan")}
    return {"k_ranked": int(p.get("k_ranked", 0)), "pruned": [str(names[c]) for c in p.get("pruned", [])],
            "inner_before": float(p.get("inner_before", float("nan"))),
            "inner_after": float(p.get("inner_after", float("nan")))}


def _prune_note(fit: _Fit, names: Sequence[str]) -> str:
    """The sentence under the selected features: what auto chose and what pruning dropped."""
    p = fit.prune
    if not p:
        return ""
    k = int(p.get("k_ranked", 0))
    dropped = [str(names[c]) for c in p.get("pruned", [])]
    # decision D-36: say that k was scored with the ranking redone without each held-out unit
    top = "the top %d by correlation" % k + (" (scored with the ranking redone without each held-out unit)"
                                             if p.get("nested") else "")
    if not dropped:
        return ("Auto chose %s; pruning dropped none (each would have raised the inner "
                "error by more than the margin)." % top) if p.get("rule") else ""
    units = int(p.get("n_units", 0))
    floor = "%g %%" % (100.0 * float(p.get("floor", PRUNE_FLOOR)))
    if p.get("rule") == "se":
        how = "one standard error (of the difference, paired over %d held-out units)" % units
    elif units >= PRUNE_MIN_UNITS:
        how = ("the floor of %s of the lowest inner error (one standard error of the difference over %d units "
               "is smaller)" % (floor, units))
    else:
        how = "the floor of %s of the lowest inner error (%d held-out units are too few for a standard error)" % (
            floor, units)
    return ("Auto chose %s, then dropped %d that did not lower the inner error by more "
            "than %s: %s (inner RMSE %.4g -> %.4g)."
            % (top, len(dropped), how, ", ".join(dropped), np.sqrt(float(p.get("inner_before", np.nan))),
               np.sqrt(float(p.get("inner_after", np.nan)))))


def _group_folds(groups: np.ndarray) -> List[Tuple[str, np.ndarray]]:
    """(label, row positions) per group, groups in the order they first appear."""
    codes, uniques = pd.factorize(pd.Series(groups, dtype=object), sort=False)
    order = np.argsort(codes, kind="stable")
    bounds = np.searchsorted(codes[order], np.arange(len(uniques) + 1))
    return [(str(uniques[k]), order[bounds[k]:bounds[k + 1]].astype(np.int64))
            for k in range(len(uniques))]


def _die_to_group(data: PreparedData) -> Optional[Dict[str, str]]:
    """die key -> fold group, or None when some die is split over several groups (or no die keys)."""
    if data.dies is None:
        return None
    s = pd.DataFrame({"die": data.dies, "group": data.groups}).drop_duplicates()
    if s["die"].duplicated().any():
        return None
    return dict(zip(s["die"].astype(str), s["group"].astype(str)))


def _other_target(data: PreparedData) -> str:
    return str(data.info.get("target", "TEM")) if getattr(data, "info", None) else "TEM"


def _cross_plan(data: PreparedData, config: ValidationConfig,
                other: Optional[pd.DataFrame]) -> Tuple[Optional[str], Optional[_CrossRows], List[str]]:
    """How the other level is scored: ('aggregate' | 'apply' | None, the STR rows for 'apply', warnings)."""
    if other is None:
        return None, None, []
    level = _level_of(config)
    target = _other_target(data)
    missing = [c for c in _SCHEME_COLUMNS["LODO"] + (target,) if c not in other.columns]
    if missing:
        raise MlError("The frame of the other level lacks the column(s) %s." % ", ".join(missing))
    if data.dies is None:
        raise MlError("A score at the other level needs the die columns LOTID, WAFERID, XINDEX, YINDEX.")
    if level == "DIE" and str(config.scheme).upper() == "LOFO" and "SITE" in other.columns:
        sites = pd.Series(np.asarray(pd.to_numeric(other["SITE"], errors="coerce"))).groupby(
            pd.Series(die_keys(other)), observed=True).nunique()
        if len(sites) and int(sites.max()) > 1:
            raise MlError("At DIE level LOFO needs one site per die (it is then LODO); some dies here have "
                          "%d sites. Use LODO or LOWO." % int(sites.max()))
    die_group = _die_to_group(data)
    if die_group is None:
        return None, None, ["A die-level score needs folds of whole dies; %s here splits dies, so no "
                            "score at the other level is given." % str(config.scheme).upper()]
    if level == "STR":
        return "aggregate", None, []
    miss_f = [f for f in data.feature_names if f not in other.columns]
    if miss_f:
        raise MlError("The structure-level frame lacks the model's feature(s): %s." % ", ".join(miss_f))
    yv = _numeric_column(other[target])
    cols = []
    for f in data.feature_names:
        v = _numeric_column(other[f])
        if v is None:
            v = np.array(pd.to_numeric(other[f], errors="coerce").astype("float64"), dtype=np.float64)
            v[~np.isfinite(v)] = np.nan
        cols.append(v)
    Xo = np.column_stack(cols) if cols else np.zeros((len(other), 0))
    keys = die_keys(other)
    grp = np.array([die_group.get(str(k)) for k in keys], dtype=object)
    use = np.isfinite(yv) & np.isfinite(Xo).any(axis=1) & np.array([g is not None for g in grp], dtype=bool)
    pos = np.flatnonzero(use)
    by_group = {g: np.asarray(ix, dtype=np.int64) for g, ix in _group_folds(grp[pos])} if pos.size else {}
    return "apply", _CrossRows(pos=pos.astype(np.int64), X=np.ascontiguousarray(Xo[pos]), by_group=by_group), []


def _batch_cross(cross: Optional[_CrossRows], groups: Sequence[str]) -> Optional[_CrossRows]:
    """The part of the cross rows a batch's folds need."""
    if cross is None:
        return None
    parts = [cross.by_group[g] for g in groups if g in cross.by_group]
    take = np.concatenate(parts) if parts else np.zeros(0, dtype=np.int64)
    by_group, start = {}, 0
    for g in groups:
        if g in cross.by_group:
            k = cross.by_group[g].size
            by_group[g] = np.arange(start, start + k, dtype=np.int64)
            start += k
    return _CrossRows(pos=cross.pos[take], X=np.ascontiguousarray(cross.X[take]), by_group=by_group)


def make_fold_batches(data: PreparedData, config: ValidationConfig, n_batches: int,
                      other: Optional[pd.DataFrame] = None) -> List[FoldBatch]:
    """Split the groups into at most `n_batches` batches of near equal size, none empty. With `other`
    at DIE level, each batch also carries the STR rows of its held-out dies."""
    folds = _group_folds(data.groups)
    _, cross, _ = _cross_plan(data, config, other)
    n = max(1, min(int(n_batches), len(folds)))
    out = []
    for part in np.array_split(np.arange(len(folds)), n):
        if part.size == 0:
            continue
        mine = [folds[int(i)] for i in part]
        out.append(FoldBatch(X=data.X, y=data.y, names=list(data.feature_names), config=config,
                             folds=mine, selection_groups=data.selection_groups,
                             cross=_batch_cross(cross, [g for g, _ in mine]),
                             selection_outer=getattr(data, "selection_outer", None)))
    return out


def run_fold_batch(batch: FoldBatch) -> List[FoldResult]:
    """[process] Run every fold of a batch."""
    sg = getattr(batch, "selection_groups", None)
    cr = getattr(batch, "cross", None)
    so = getattr(batch, "selection_outer", None)
    return [_run_fold(batch.X, batch.y, batch.names, batch.config, g, idx, sg, cr, so) for g, idx in batch.folds]


def _int_or_none(s: str) -> Optional[int]:
    try:
        v = float(s)
    except (TypeError, ValueError):
        return None
    return int(v) if np.isfinite(v) and v == int(v) else None


def _trained_on(data: PreparedData) -> Tuple[List[Tuple[str, str]], List[Tuple[str, str, int, int]]]:
    """(train_wafers, train_dies) of the prepared rows, sorted; empty without die columns."""
    keys = getattr(data, "keys", None)
    if keys is None or not len(keys):
        return [], []
    u = keys.drop_duplicates()
    wafers = sorted(set(zip(u["LOTID"].astype(str), u["WAFERID"].astype(str))))
    dies = []
    for lot, waf, xs, ys in zip(u["LOTID"].astype(str), u["WAFERID"].astype(str), u["XINDEX"], u["YINDEX"]):
        x, y = _int_or_none(xs), _int_or_none(ys)
        if x is not None and y is not None:
            dies.append((lot, waf, x, y))
    return wafers, sorted(set(dies))


def fit_final_model(data: PreparedData, config: ValidationConfig,
                    image_recipes: Optional[Dict[str, Dict[str, str]]] = None) -> FinalModel:
    """[process] Steps 2 to 5 on all rows, converted back to the features' own units; the model
    records the wafers and dies of those rows (train_wafers, train_dies) and, when given, the image recipe record
    (`semlab.ml.recipe.image_recipe_record`: per care area the digest and fingerprint of its `IMG_` features)."""
    fit = _fit_steps(data.X, data.y, config, getattr(data, "selection_groups", None),
                     getattr(data, "selection_outer", None), names=data.feature_names)
    names = [data.feature_names[c] for c in fit.cols]
    coef, coef_std, intercept = _own_units(fit, config.standardize)
    if fit.cols:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            x_min = np.nanmin(data.X[:, fit.cols], axis=0)
            x_max = np.nanmax(data.X[:, fit.cols], axis=0)
    else:
        x_min = x_max = np.zeros(0)
    wafers, dies = _trained_on(data)
    return FinalModel(features=names, coef=coef, coef_std=coef_std,
                      intercept=float(intercept), alpha=fit.alpha, impute=fit.impute.copy(),
                      x_mean=fit.mean.copy(), x_scale=fit.scale.copy(), level=_level_of(config),
                      x_min=np.asarray(x_min, dtype=float), x_max=np.asarray(x_max, dtype=float),
                      train_wafers=wafers, train_dies=dies,
                      alpha_end="" if fit.edge is None else fit.edge[0],
                      alpha_trend="" if fit.edge is None else fit.edge[1],
                      alpha_note="" if fit.edge is None else fit.edge[2],
                      prune_note=_prune_note(fit, data.feature_names),
                      image_recipes={str(ca): dict(v) for ca, v in dict(image_recipes or {}).items()},
                      **_prune_fields(fit, data.feature_names))


def predict(model: FinalModel, df: pd.DataFrame) -> np.ndarray:
    """Impute with the model's medians, then intercept + X @ coef."""
    missing = [f for f in model.features if f not in df.columns]
    if missing:
        raise MlError("The table lacks the model's feature(s): %s." % ", ".join(missing))
    n = len(df)
    if not model.features:
        return np.full(n, float(model.intercept))
    cols = []
    for f in model.features:
        v = _numeric_column(df[f])
        if v is None:
            v = np.array(pd.to_numeric(df[f], errors="coerce").astype("float64"), dtype=np.float64)
            v[~np.isfinite(v)] = np.nan
        cols.append(v)
    X = np.column_stack(cols)
    X = np.where(np.isnan(X), np.asarray(model.impute, dtype=float)[None, :], X)
    return float(model.intercept) + X @ np.asarray(model.coef, dtype=float)


OUTSIDE_WARN_SHARE = 0.05


def predict_report(model: FinalModel, df: pd.DataFrame,
                   train_range: Optional[Tuple[Sequence[float], Sequence[float]]] = None,
                   level: Optional[str] = None, image_check: Optional[Any] = None) -> Dict[str, Any]:
    """What a prediction on `df` rests on: `n_rows`, `n_imputed` (rows with at least one of the
    model's features missing, filled with the training median), `n_imputed_values`, `outside`
    ({'per_feature': {feature: share}, 'overall': share} of the present values outside the training
    range), `missing_features` (model features the frame lacks), `warnings`, and (decision D-25)
    `where` (one row per wafer of df, in order of appearance: LOTID, WAFERID, kind 'trained' |
    'unseen' | 'unknown', n_dies, n_rows, n_dies_trained, outside) and `seen` (an array in row order:
    'train' a training die, 'wafer' another die of a training wafer, 'new' a die of an unseen wafer,
    'unknown' when the model does not know its training dies). A score against TEM is a validation
    only on rows whose `seen` is not 'train'.

    `train_range` is (x_min, x_max) per model feature; None takes the model's own. `level` is the
    level of `df`: when it differs from the model's level (a STR model on DIE rows, a DIE model on STR
    rows) values outside the range are expected and no warning is given; when it is the model's level
    (or None) more than 5 % of the values outside gives a warning.

    `image_check` (D-58): `semlab.ml.recipe.check_prediction`'s answer for the csv of `df`; its warnings (a model
    without a digest) are added to `warnings` and its plain data is `image` (the recipe and digest beside the model, the csv
    predicted and refused, the dies the per-site gate left out); without it the report has no `image` key."""
    feats = list(model.features)
    missing = [f for f in feats if f not in df.columns]
    n = int(len(df))
    if train_range is None:
        lo = np.asarray(getattr(model, "x_min", np.zeros(0)), dtype=float)
        hi = np.asarray(getattr(model, "x_max", np.zeros(0)), dtype=float)
    else:
        lo = np.asarray(train_range[0], dtype=float)
        hi = np.asarray(train_range[1], dtype=float)
    has_range = lo.size == len(feats) and hi.size == len(feats)
    per = {}   # type: Dict[str, float]
    n_out = n_all = 0
    imputed_rows = np.zeros(n, dtype=bool)
    n_imp_values = 0
    row_out = np.zeros(n, dtype=np.int64)       # per row: values outside the range, values present
    row_ok = np.zeros(n, dtype=np.int64)
    for k, f in enumerate(feats):
        if f in missing:
            imputed_rows[:] = True
            n_imp_values += n
            continue
        v = _numeric_column(df[f])
        if v is None:
            v = np.array(pd.to_numeric(df[f], errors="coerce").astype("float64"), dtype=np.float64)
            v[~np.isfinite(v)] = np.nan
        nan = np.isnan(v)
        imputed_rows |= nan
        n_imp_values += int(nan.sum())
        ok = ~nan
        if has_range:
            out = ok & ((v < lo[k]) | (v > hi[k]))
            per[f] = float(out.sum()) / float(ok.sum()) if ok.any() else float("nan")
            n_out += int(out.sum())
            n_all += int(ok.sum())
            row_out += out
            row_ok += ok
        else:
            per[f] = float("nan")
    overall = float(n_out) / float(n_all) if n_all else float("nan")
    warn = []   # type: List[str]
    same_level = level is None or str(level).upper() == str(getattr(model, "level", "STR")).upper()
    if missing:
        warn.append("The table lacks the model's feature(s) %s." % ", ".join(missing))
    if same_level and np.isfinite(overall) and overall > OUTSIDE_WARN_SHARE:
        worst = sorted(((s, f) for f, s in per.items() if np.isfinite(s) and s > 0), reverse=True)[:3]
        warn.append("%.0f %% of the feature values lie outside the range the model was trained on (most: %s); "
                    "its predictions there are extrapolations."
                    % (100.0 * overall, ", ".join("%s %.0f %%" % (f, 100.0 * s) for s, f in worst)))
    if not has_range and feats:
        warn.append("The model carries no training range (stored before it was kept): 'outside' is not known.")
    where, seen = _where(model, df, row_out, row_ok, has_range, warn)
    if same_level and len(where):
        far = where[np.asarray(where["outside"], dtype=float) > OUTSIDE_WARN_SHARE]
        if 0 < len(far) < len(where):           # every wafer outside: the overall warning says it
            warn.append("Wafer%s with more than %.0f %% of the values outside the training range: %s."
                        % ("s" if len(far) > 1 else "", 100.0 * OUTSIDE_WARN_SHARE,
                           ", ".join("%s|%s (%.0f %%)" % (r.LOTID, r.WAFERID, 100.0 * r.outside)
                                     for r in far.head(8).itertuples())
                           + (", ..." if len(far) > 8 else "")))
    out = {
        "n_rows": n,
        "n_imputed": int(imputed_rows.sum()),
        "n_imputed_values": int(n_imp_values),
        "outside": {"per_feature": per, "overall": overall},
        "missing_features": missing,
        "warnings": warn,
        "where": where,
        "seen": seen,
    }
    if image_check is not None:
        warn.extend(w for w in image_check.warnings if w not in warn)
        warn.extend(image_check.left_out_words)
        out["image"] = image_check.to_dict()
    return out


WHERE_COLUMNS = ["LOTID", "WAFERID", "kind", "n_dies", "n_rows", "n_dies_trained", "outside"]
SEEN_VALUES = ("train", "wafer", "new", "unknown")


def _where(model: FinalModel, df: pd.DataFrame, row_out: np.ndarray, row_ok: np.ndarray, has_range: bool,
           warn: List[str]) -> Tuple[pd.DataFrame, np.ndarray]:
    """Per wafer of df: trained (the model has training dies on it) or unseen, its dies, rows,
    training dies and share of values outside the training range; per row SEEN: 'train' (a training
    die), 'wafer' (another die of a training wafer), 'new' (a die of an unseen wafer), 'unknown'."""
    n = len(df)
    seen = np.asarray(SEEN_VALUES, dtype=object)[np.full(n, 3, dtype=np.int64)]      # 'unknown'
    if not all(c in df.columns for c in ("LOTID", "WAFERID")):
        warn.append("The table has no LOTID and WAFERID: which wafers the model has seen is not known.")
        return pd.DataFrame(columns=WHERE_COLUMNS), seen
    # Every key is kept as (codes, distinct labels): a label is made and looked up once per distinct
    # wafer or die, never once per row (E-316).
    lot_c, lot_l = _label_codes(df["LOTID"])
    waf_c, waf_l = _label_codes(df["WAFERID"])
    codes, uniq = _join_codes([(lot_c, lot_l), (waf_c, waf_l)])        # the wafers, in order of the rows
    has_xy = all(c in df.columns for c in ("XINDEX", "YINDEX"))
    if has_xy:
        d_codes, d_uniq = _join_codes([(codes, uniq), _label_codes(df["XINDEX"]), _label_codes(df["YINDEX"])])
    else:
        d_codes, d_uniq = codes, uniq
    t_wafers = list(getattr(model, "train_wafers", None) or [])
    t_dies = list(getattr(model, "train_dies", None) or [])
    known = bool(t_wafers)
    if not known:
        warn.append("This model does not know its training dies (it was stored before they were kept): "
                    "every row is 'unknown', not 'new'.")
    tw = pd.Series(["%s|%s" % (l, w) for l, w in t_wafers], dtype=object)
    td = pd.Series(["%s|%s|%d|%d" % (l, w, x, y) for l, w, x, y in t_dies], dtype=object)
    w_trained = pd.Series(uniq, dtype=object).isin(tw).to_numpy(dtype=bool)
    if known:
        # an index into SEEN_VALUES per row, then one take: filling an object array row by row is slower
        if has_xy:
            d_train = pd.Series(d_uniq, dtype=object).isin(td).to_numpy(dtype=bool)
            which = np.where(w_trained[codes], np.where(d_train[d_codes], 0, 1), 2)
        else:
            which = np.where(w_trained[codes], 3, 2)
        seen = np.asarray(SEEN_VALUES, dtype=object)[which]
    G = len(uniq)
    if G == 0:
        return pd.DataFrame(columns=WHERE_COLUMNS), seen
    n_rows = np.bincount(codes, minlength=G)
    if has_xy:
        # distinct (wafer, die label) pairs per wafer; a die label names one wafer unless labels hold '|'
        pairs = np.asarray(pd.unique(codes * max(1, len(d_uniq)) + d_codes), dtype=np.int64)
        n_dies = np.bincount(pairs // max(1, len(d_uniq)), minlength=G)
    else:
        n_dies = np.zeros(G, np.int64)
    out_w = np.bincount(codes, weights=row_out, minlength=G)
    ok_w = np.bincount(codes, weights=row_ok, minlength=G)
    with np.errstate(divide="ignore", invalid="ignore"):
        share = np.where(ok_w > 0, out_w / np.where(ok_w > 0, ok_w, 1.0), np.nan) if has_range \
            else np.full(G, np.nan)
    per_wafer_dies = {}   # type: Dict[str, int]
    for l, w, _, _ in t_dies:
        k = "%s|%s" % (l, w)
        per_wafer_dies[k] = per_wafer_dies.get(k, 0) + 1
    # codes number the wafers in the order the rows first show them: a wafer's first row is where the
    # running maximum of the codes rises
    top = np.maximum.accumulate(codes)
    first_pos = np.flatnonzero(np.r_[True, top[1:] > top[:-1]])
    kind = np.array([("trained" if w_trained[g] else "unseen") if known else "unknown"
                     for g in range(G)], dtype=object)
    where = pd.DataFrame({
        "LOTID": lot_l[lot_c[first_pos]], "WAFERID": waf_l[waf_c[first_pos]], "kind": kind,
        "n_dies": n_dies.astype(np.int64), "n_rows": n_rows.astype(np.int64),
        "n_dies_trained": np.array([per_wafer_dies.get(str(u), 0) for u in uniq], dtype=np.int64),
        "outside": share.astype(float),
    }, columns=WHERE_COLUMNS)
    return where, seen


# ---------------------------------------------------------------------------------------- combine

def _metrics(y: np.ndarray, yp: np.ndarray) -> Dict[str, float]:
    err = yp - y
    sse = float(np.sum(err ** 2))
    sst = float(np.sum((y - y.mean()) ** 2)) if y.size else 0.0
    r2 = 1.0 - sse / sst if sst > 0 else float("nan")
    if y.size > 1 and np.std(y) > 0 and np.std(yp) > 0:
        pr = float(np.corrcoef(y, yp)[0, 1])
    else:
        pr = float("nan")
    return {
        "r2": float(r2),
        "rmse": float(np.sqrt(np.mean(err ** 2))) if y.size else float("nan"),
        "mae": float(np.mean(np.abs(err))) if y.size else float("nan"),
        "bias": float(np.mean(err)) if y.size else float("nan"),
        "pearson_r": pr,
    }


def _constant_within_groups(X: np.ndarray, codes: Optional[np.ndarray]) -> np.ndarray:
    """Per column: True when every group (die) holds a single value of it (NaN ignored) and the groups
    are not single rows. Such a feature is die-level: an image feature joined by site, a die mean."""
    m = X.shape[1]
    if codes is None or X.shape[0] == 0:
        return np.zeros(m, dtype=bool)
    codes = np.asarray(codes)
    order = np.argsort(codes, kind="stable")
    sc = codes[order]
    starts = np.flatnonzero(np.r_[True, sc[1:] != sc[:-1]])
    if starts.size * 2 > X.shape[0]:      # about one row per group: nothing to tell apart
        return np.zeros(m, dtype=bool)
    Xs = X[order]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        hi = np.fmax.reduceat(Xs, starts, axis=0)
        lo = np.fmin.reduceat(Xs, starts, axis=0)
    spread = hi - lo
    return np.all(~(spread > 0), axis=0)


def combine(data: PreparedData, config: ValidationConfig, folds: Sequence[FoldResult],
            final_model: FinalModel, duration_s: float = 0.0,
            other: Optional[pd.DataFrame] = None) -> ValidationResult:
    """Gather the folds (any order) into the result: predictions, metrics, fold table, selection, and
    with `other` (the frame of the other level) the cross-level score."""
    n = int(data.y.shape[0])
    folds = list(folds)
    seen = np.zeros(n, dtype=np.int64)
    for f in folds:
        seen[np.asarray(f.test_index, dtype=np.int64)] += 1
    if n and (seen != 1).any():
        raise MlError("The fold results do not cover every row exactly once (%d rows missing, %d repeated)."
                      % (int((seen == 0).sum()), int((seen > 1).sum())))
    order = {g: k for k, (g, _) in enumerate(_group_folds(data.groups))}
    folds.sort(key=lambda f: order.get(f.group, len(order)))

    y_pred = np.empty(n, dtype=float)
    grp = np.empty(n, dtype=object)
    for f in folds:
        idx = np.asarray(f.test_index, dtype=np.int64)
        y_pred[idx] = f.y_pred
        grp[idx] = f.group
    y = data.y
    predictions = pd.DataFrame({
        "row": np.asarray(data.row_index, dtype=np.int64),
        "group": grp,
        "y": y.astype(float),
        "y_pred": y_pred,
        "residual": y - y_pred,
    })

    fold_rmse = np.array([float(np.sqrt(np.mean((f.y_pred - f.y_true) ** 2))) for f in folds], dtype=float)
    fold_bias = np.array([float(np.mean(f.y_pred - f.y_true)) if len(f.y_true) else float("nan")
                          for f in folds], dtype=float)
    die_codes = (pd.factorize(pd.Series(data.dies, dtype=object), sort=False)[0]
                 if data.dies is not None else None)
    if die_codes is not None:
        n_test_dies = [int(np.unique(die_codes[np.asarray(f.test_index, dtype=np.int64)]).size) for f in folds]
    elif _level_of(config) == "DIE":
        n_test_dies = [len(f.test_index) for f in folds]       # a row is a die
    else:
        n_test_dies = [0] * len(folds)                          # no die columns: not known
    folds_df = pd.DataFrame({
        "group": [f.group for f in folds],
        "n_train": np.array([f.n_train for f in folds], dtype=np.int64),
        "n_test": np.array([len(f.test_index) for f in folds], dtype=np.int64),
        "n_test_dies": np.array(n_test_dies, dtype=np.int64),
        "alpha": np.array([f.alpha for f in folds], dtype=float),
        "alpha_end": [str(getattr(f, "alpha_end", "") or "") for f in folds],
        "alpha_trend": [str(getattr(f, "alpha_trend", "") or "") for f in folds],
        "n_selected": np.array([len(f.selected) for f in folds], dtype=np.int64),
        "rmse": fold_rmse,
        "train_rmse": np.array([f.train_rmse for f in folds], dtype=float),
        "bias": fold_bias,
        "selected": [";".join(f.selected) for f in folds],
        # decision D-34: auto's top k before pruning, what pruning dropped, the inner MSE before and after
        "k_ranked": np.array([int(getattr(f, "k_ranked", 0) or 0) for f in folds], dtype=np.int64),
        "pruned": [";".join(getattr(f, "pruned", None) or []) for f in folds],
        "inner_before": np.array([float(getattr(f, "inner_before", np.nan)) for f in folds], dtype=float),
        "inner_after": np.array([float(getattr(f, "inner_after", np.nan)) for f in folds], dtype=float),
    }, columns=["group", "n_train", "n_test", "n_test_dies", "alpha", "alpha_end", "alpha_trend", "n_selected",
                "rmse", "train_rmse", "bias", "selected", "k_ranked", "pruned", "inner_before", "inner_after"])

    metrics = _metrics(y, y_pred)
    tr = np.asarray(folds_df["train_rmse"], dtype=float)
    metrics["train_rmse"] = float(np.nanmean(tr)) if np.isfinite(tr).any() else float("nan")
    metrics["rmse_fold_mean"] = float(fold_rmse.mean()) if fold_rmse.size else float("nan")
    metrics["rmse_fold_std"] = float(fold_rmse.std()) if fold_rmse.size else float("nan")
    worst = int(np.argmax(fold_rmse)) if fold_rmse.size else None
    metrics["rmse_fold_max"] = float(fold_rmse[worst]) if worst is not None else float("nan")
    worst_group = folds[worst].group if worst is not None else None

    fold_features = _fold_features(data.feature_names, folds)
    final_pos = {name: k for k, name in enumerate(final_model.features)}
    selection = _selection_table(data.feature_names, folds, fold_features, final_model)

    later = []   # type: List[str]
    baselines = _baselines(data, folds, metrics, later, config)
    if getattr(config, "main_feature", None) is not None:
        # decision D-32: the number a model is read against, on the result itself (the UI draws a
        # result before it is saved); NaN when the main feature had no baseline in this run
        mrow = baselines[baselines["name"].astype(str).str.startswith("main_feature:")]
        metrics["main_feature_r2"] = float(mrow["r2"].iloc[0]) if len(mrow) else float("nan")
        metrics["main_feature_rmse"] = float(mrow["rmse"].iloc[0]) if len(mrow) else float("nan")
    ci = _bootstrap_ci(predictions, later)
    warn = []   # type: List[str]
    n_groups = len(order)
    if n_groups < 5:
        warn.append("Only %d groups: the out-of-fold scores rest on very few held-out sets." % n_groups)
    n_feat = len(data.feature_names)
    over = sum(1 for f in folds if n_feat > f.n_train)
    if over:
        warn.append("More features (%d) than training rows in %d fold(s)." % (n_feat, over))
    if np.isfinite(metrics["r2"]) and metrics["r2"] < 0:
        warn.append("Out-of-fold R2 is below 0: the model predicts worse than the mean.")
    warn.extend(_edge_warnings(config.alphas, folds, final_model))
    level = _level_of(config)
    info = getattr(data, "info", None) or {}
    n_dies = int(info.get("n_dies", 0))
    if level == "DIE" and 0 < n_dies < 8:
        warn.append("%d dies: %d points; this score means little." % (n_dies, n_dies))
    if level == "STR" and data.dies is not None and n_dies >= 2:
        single = 0
        for f in folds:
            held = len(pd.unique(data.dies[np.asarray(f.test_index, dtype=np.int64)]))
            if n_dies - held <= 1:
                single += 1
        if single == len(folds):
            warn.append("Each fold trains on one die (only %d dies have TEM): the scores say how well one "
                        "die predicts another, not how the model generalises." % n_dies)
        elif single:
            warn.append("%d fold(s) train on a single die." % single)
    if (data.dies is not None and n_dies >= 2 and int(info.get("n_wafers", 0)) == n_dies
            and int(info.get("max_sites_per_die", 1)) <= 1):
        warn.append("LOFO, LODO and LOWO form the same folds here: each wafer has one die with TEM and "
                    "each die one site.")
    die_level = (_constant_within_groups(data.X, getattr(data, "selection_groups", None))
                 if level == "STR" else np.zeros(len(data.feature_names), dtype=bool))
    in_final_die = [n for k, n in enumerate(data.feature_names) if die_level[k] and n in final_pos]
    if in_final_die:
        n_dies = len(np.unique(data.selection_groups))
        warn.append("%d selected feature(s) take one value per die (%s): they can only tell dies apart, so "
                    "their effect rests on %d dies, not on %d rows. Selection judged them by leaving whole "
                    "dies out." % (len(in_final_die), ", ".join(in_final_die[:6]) +
                                   (", ..." if len(in_final_die) > 6 else ""), n_dies, n))
    if str(config.scheme).upper() == "LOWO" and worst is not None and max(n_test_dies) > 0:
        lo_d, hi_d = min(n_test_dies), max(n_test_dies)
        if hi_d >= 3 * max(1, lo_d):
            warn.append("The wafers hold %d to %d dies with TEM: the pooled score leans on the largest. Each wafer "
                        "counts once in the mean RMSE per wafer (%.4g) and in the worst (%.4g, %s)."
                        % (lo_d, hi_d, metrics["rmse_fold_mean"], metrics["rmse_fold_max"], worst_group))
        if n_test_dies[worst] == 1 and hi_d > 1:
            warn.append("The worst wafer (%s) has one die with TEM (%d rows): its RMSE is that die's."
                        % (worst_group, len(folds[worst].test_index)))
    warn.extend(_unstable_warnings(folds, final_model, config))
    no_feat = sum(1 for f in folds if not f.selected)
    if no_feat:
        warn.append("%d fold(s) had no usable feature and predicted the training mean." % no_feat)
    note_count = {}   # type: Dict[str, int]
    for f in folds:
        for s in getattr(f, "notes", None) or []:
            if s.startswith(_EDGE_NOTE):
                continue                # counted per end by _edge_warnings; the numbers differ per fold
            note_count[s] = note_count.get(s, 0) + 1
    for s, c in note_count.items():
        warn.append("%s (%d of %d folds)" % (s.rstrip("."), c, len(folds)) + ".")
    k_asked = getattr(config.selection, "n_features", None)
    if (k_asked is not None and str(config.selection.method).lower() != "none"
            and len(final_model.features) < int(k_asked) and not any(s.startswith("Asked for") for s in note_count)):
        warn.append("Asked for %d features; the final model keeps %d (the pool is smaller after pruning)."
                    % (int(k_asked), len(final_model.features)))
    warn.extend(later)

    return ValidationResult(
        scheme=str(config.scheme).upper(),
        config=config,
        n_rows=n,
        n_groups=n_groups,
        n_features_in=n_feat,
        metrics=metrics,
        predictions=predictions,
        folds=folds_df,
        selection=selection,
        final_model=final_model,
        dropped_features=dict(data.dropped_features),
        warnings=warn,
        duration_s=float(duration_s),
        level=level,
        cross=_cross_level(data, config, folds, predictions, other, warn, final_model),
        fold_features=fold_features,
        baselines=baselines,
        ci=ci,
        worst_group=worst_group,
        reference_check=_reference_check(data, folds, y_pred, baselines, config),
    )


def _reference_check(data: PreparedData, folds: Sequence[FoldResult], y_pred: np.ndarray,
                     baselines: pd.DataFrame, config: ValidationConfig) -> Optional[ReferenceCheck]:
    """Decision D-36: is the model's out-of-fold RMSE below that of one feature alone (the main
    feature's baseline when there is one, else the best single feature's)? The SE of the MSE difference
    is paired over the fold groups: d_g = mean over group g of (e_model^2 - e_ref^2), weights n_g / n."""
    names = baselines["name"].astype(str) if len(baselines) else pd.Series([], dtype=object)
    row, kind = None, ""
    for prefix in ("main_feature:", "best_single:"):
        hit = baselines[names.str.startswith(prefix)] if len(baselines) else baselines
        if len(hit):
            row, kind = hit.iloc[0], prefix[:-1]
            break
    if row is None:
        return None
    feature = str(row["name"]).split(":", 1)[1]
    n = int(data.y.shape[0])
    ref = np.empty(n)
    for f in folds:
        idx = np.asarray(f.test_index, dtype=np.int64)
        p = getattr(f, "main_pred", None) if kind == "main_feature" else getattr(f, "single_pred", None)
        if p is None:
            p = np.full(idx.size, float(getattr(f, "train_mean", np.nan)))
        ref[idx] = p
    y = data.y
    d = (y_pred - y) ** 2 - (ref - y) ** 2
    model_rmse = float(np.sqrt(np.mean((y_pred - y) ** 2))) if n else float("nan")
    ref_rmse = float(row["rmse"])
    codes, uniq = pd.factorize(pd.Series(data.groups, dtype=object), sort=False)
    G = len(uniq)
    se = float("nan")
    if G >= REFERENCE_MIN_GROUPS and n:
        cnt = np.bincount(codes, minlength=G).astype(float)
        dg = np.bincount(codes, weights=d, minlength=G) / cnt
        w = cnt / n
        D = float(dg @ w)
        se = float(np.sqrt(G / (G - 1.0) * (((dg - D) ** 2) @ (w * w))))
    same = bool(folds) and all(list(f.selected) == [feature] for f in folds)
    not_better = (not same) and np.isfinite(model_rmse) and not model_rmse < ref_rmse * (1.0 - 1e-9)
    return ReferenceCheck(not_better=bool(not_better), reference=kind, feature=feature, model_rmse=model_rmse,
                          reference_rmse=ref_rmse, diff_mse=float(np.mean(d)) if n else float("nan"),
                          se_diff_mse=se, n_groups=G)


def _unstable_warnings(folds: Sequence[FoldResult], final_model: FinalModel,
                       config: ValidationConfig) -> List[str]:
    """Decision D-34: one warning per feature of the final model that fewer than half of the folds
    selected (only when the method selects: not under 'none')."""
    if str(getattr(config.selection, "method", "auto")).lower() == "none" or not folds:
        return []
    n_f = len(folds)
    out = []
    for name in final_model.features:
        c = sum(1 for f in folds if name in f.selected)
        if 2 * c < n_f:
            out.append("%s is in the final model but was selected in %d of %d folds: its place in the formula "
                       "rests on the rows of this run, not on what the folds agree on." % (name, c, n_f))
    return out


def _edge_warnings(grid: Sequence[float], folds: Sequence[FoldResult], final_model: FinalModel) -> List[str]:
    """One warning per end of the alpha grid that folds chose, with the count and what the inner error
    did there, and one for the final model's alpha: an end is where the search stopped, not
    necessarily where the error turned."""
    out = []   # type: List[str]
    g = np.asarray(grid, dtype=float)
    g = g[np.isfinite(g)]
    n_f = len(folds)
    for end in ("upper", "lower"):
        at = [f for f in folds if getattr(f, "alpha_end", "") == end]
        if not at or not g.size:
            continue
        value = float(g.max() if end == "upper" else g.min())
        fall = sum(1 for f in at if f.alpha_trend == "falling")
        flat = sum(1 for f in at if f.alpha_trend == "flat")
        more, way = (("more", "higher") if end == "upper" else ("less", "lower"))
        s = "The chosen alpha is the %s of the grid (%.4g) in %d of %d folds" % (
            "highest" if end == "upper" else "lowest", value, len(at), n_f)
        falling_txt = ("%s shrinkage is asked for%s, and a grid reaching %s alphas may fit better"
                       % (more, " (the model wants to lean less on its features)" if end == "upper" else "", way))
        flat_txt = ("alpha does not matter at that end (the fit is close to plain least squares), so it needs "
                    "no wider grid" if end == "lower" else "more shrinkage would change little")
        if fall == len(at):
            s += "; the inner error was still falling toward it in %s: %s." % (
                "all %d" % fall if fall > 1 else "it", falling_txt)
        elif flat == len(at):
            s += "; the inner error is flat there in %s: %s." % ("all %d" % flat if flat > 1 else "it", flat_txt)
        else:
            parts = []
            if fall:
                parts.append("still falling toward it in %d (%s)" % (fall, falling_txt))
            if flat:
                parts.append("flat there in %d (%s)" % (flat, flat_txt))
            if len(at) - fall - flat:
                parts.append("not comparable in %d" % (len(at) - fall - flat))
            s += "; the inner error was " + "; ".join(parts) + "."
        out.append(s)
    note = str(getattr(final_model, "alpha_note", "") or "")
    if note:
        out.append("Final model: " + note[0].lower() + note[1:])
    return out


def _fold_features(names: Sequence[str], folds: Sequence[FoldResult]) -> pd.DataFrame:
    """One row per fold and offered feature: selected, rank (1 first, NaN when not), coef, coef_std."""
    m = len(names)
    pos = {name: k for k, name in enumerate(names)}
    n_f = len(folds)
    selected = np.zeros((n_f, m), dtype=bool)
    rank = np.full((n_f, m), np.nan)
    coef = np.full((n_f, m), np.nan)
    coef_std = np.full((n_f, m), np.nan)
    for i, f in enumerate(folds):
        fc = np.asarray(getattr(f, "coef", np.zeros(0)), dtype=float)
        fs = np.asarray(getattr(f, "coef_std", np.zeros(0)), dtype=float)
        for r, s in enumerate(f.selected):
            k = pos.get(s)
            if k is None:
                continue
            selected[i, k] = True
            rank[i, k] = r + 1
            if r < fc.size:
                coef[i, k] = fc[r]
            if r < fs.size:
                coef_std[i, k] = fs[r]
    return pd.DataFrame({
        "group": np.repeat(np.array([f.group for f in folds], dtype=object), m),
        "feature": np.tile(np.array(list(names), dtype=object), n_f),
        "selected": selected.ravel(),
        "rank": rank.ravel(),
        "coef": coef.ravel(),
        "coef_std": coef_std.ravel(),
    }, columns=["group", "feature", "selected", "rank", "coef", "coef_std"])


def _selection_table(names: Sequence[str], folds: Sequence[FoldResult], ff: pd.DataFrame,
                     final_model: FinalModel) -> pd.DataFrame:
    """feature, frequency, in_final, coef, coef_std (final model), and over the selecting folds
    rank_mean, coef_mean, coef_sd (population sd) and sign_agreement (share whose coef has the final
    model's sign; NaN when the final model does not hold the feature)."""
    m = len(names)
    n_f = len(folds)
    final_pos = {name: k for k, name in enumerate(final_model.features)}
    sel = ff["selected"].to_numpy(dtype=bool).reshape(n_f, m) if n_f else np.zeros((0, m), dtype=bool)
    rank = ff["rank"].to_numpy(dtype=float).reshape(n_f, m) if n_f else np.zeros((0, m))
    coef = ff["coef"].to_numpy(dtype=float).reshape(n_f, m) if n_f else np.zeros((0, m))
    count = sel.sum(axis=0)
    rows = []
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        for j, name in enumerate(names):
            k = final_pos.get(name)
            c = coef[sel[:, j], j]
            fin = float(final_model.coef[k]) if k is not None else float("nan")
            rows.append({
                "feature": name,
                "frequency": count[j] / float(max(1, n_f)),
                "in_final": k is not None,
                "coef": fin,
                "coef_std": float(final_model.coef_std[k]) if k is not None else float("nan"),
                "rank_mean": float(np.mean(rank[sel[:, j], j])) if count[j] else float("nan"),
                "coef_mean": float(np.mean(c)) if c.size else float("nan"),
                "coef_sd": float(np.std(c)) if c.size else float("nan"),
                "sign_agreement": (float(np.mean(np.sign(c) == np.sign(fin)))
                                   if c.size and k is not None and np.isfinite(fin) else float("nan")),
            })
    cols = ["feature", "frequency", "in_final", "coef", "coef_std", "rank_mean", "coef_mean", "coef_sd",
            "sign_agreement"]
    selection = pd.DataFrame(rows, columns=cols)
    if len(selection):
        selection["_abs"] = selection["coef_std"].abs().fillna(-1.0)
        selection = selection.sort_values(["frequency", "_abs"], ascending=[False, False], kind="mergesort")
        selection = selection.drop(columns="_abs").reset_index(drop=True)
    return selection


def _baselines(data: PreparedData, folds: Sequence[FoldResult], metrics: Dict[str, float],
               warn: List[str], config: Optional[ValidationConfig] = None) -> pd.DataFrame:
    """'mean' (each fold predicts its training mean), 'best_single:<feature>' (each fold's
    one-feature ridge of its best single feature; named after the feature most folds chose) and, with
    config.main_feature (decision D-32), 'main_feature:<feature>': each fold's ridge on it alone. The
    one-feature ridges choose alpha by the run's rule (alpha_by)."""
    n = int(data.y.shape[0])
    y = data.y
    p_mean = np.empty(n)
    p_single = np.empty(n)
    chosen = {}   # type: Dict[str, int]
    for f in folds:
        idx = np.asarray(f.test_index, dtype=np.int64)
        tm = getattr(f, "train_mean", float("nan"))
        if not np.isfinite(tm):
            mask = np.ones(n, dtype=bool)
            mask[idx] = False
            tm = float(y[mask].mean()) if mask.any() else float("nan")
        p_mean[idx] = tm
        sp = getattr(f, "single_pred", None)
        p_single[idx] = sp if sp is not None else tm
        sf = getattr(f, "single_feature", None)
        if sf is not None:
            chosen[sf] = chosen.get(sf, 0) + 1
    plan = [("mean", p_mean), ("best_single", p_single)]
    mf = None if config is None else getattr(config, "main_feature", None)
    if mf is not None:
        if str(mf) not in list(data.feature_names):
            why = data.dropped_features.get(str(mf))
            warn.append("The main feature %s is not among this run's features%s: no main-feature baseline."
                        % (mf, " (dropped: %s)" % why if why else ""))
        else:
            p_main = np.empty(n)
            short = 0
            for f in folds:
                idx = np.asarray(f.test_index, dtype=np.int64)
                mp = getattr(f, "main_pred", None)
                if mp is None:
                    short += 1
                    mp = p_mean[idx]
                p_main[idx] = mp
            if short:
                warn.append("The main feature %s could not be used in %d fold(s) (constant there); those folds "
                            "predict the training mean in its baseline." % (mf, short))
            plan.append(("main_feature:%s" % mf, p_main))
    rows = []
    for name, pred in plan:
        if name == "best_single":
            if not chosen:
                continue
            top = sorted(chosen.items(), key=lambda kv: (-kv[1], list(data.feature_names).index(kv[0])
                                                         if kv[0] in data.feature_names else 0))[0][0]
            name = "best_single:%s" % top
        m = _metrics(y, pred)
        rows.append({"name": name, "r2": m["r2"], "rmse": m["rmse"], "mae": m["mae"]})
    table = pd.DataFrame(rows, columns=["name", "r2", "rmse", "mae"])
    single = table[table["name"].str.startswith("best_single")]
    if len(single) and np.isfinite(metrics.get("rmse", np.nan)):
        s_rmse = float(single["rmse"].iloc[0])
        if not metrics["rmse"] < s_rmse * (1.0 - 1e-9):      # the same model by two routes is not "below"
            warn.append("The model's RMSE (%.4g) is not below that of the best single feature (%.4g, %s): "
                        "the other features add nothing out of fold."
                        % (metrics["rmse"], s_rmse, single["name"].iloc[0].split(":", 1)[1]))
    main = table[table["name"].str.startswith("main_feature:")]
    if len(main) and np.isfinite(metrics.get("rmse", np.nan)) and \
            not metrics["rmse"] < float(main["rmse"].iloc[0]) * (1.0 - 1e-9):
        warn.append("The model's RMSE (%.4g) is not below that of the main feature alone (%.4g, %s)."
                    % (metrics["rmse"], float(main["rmse"].iloc[0]), main["name"].iloc[0].split(":", 1)[1]))
    return table


CI_N_BOOT = 2000
CI_LEVEL = 0.95
_SST_REL_TOL = 1e-12


def _bootstrap_ci(predictions: pd.DataFrame, warn: List[str], n_boot: int = CI_N_BOOT,
                  seed: int = 0) -> Dict[str, float]:
    """2.5th and 97.5th percentile of R2 and RMSE over resamples of the groups (with their
    out-of-fold predictions); rows are never resampled one by one. NaN under 3 groups."""
    out = {"r2_lo": float("nan"), "r2_hi": float("nan"), "rmse_lo": float("nan"), "rmse_hi": float("nan"),
           "level": CI_LEVEL, "n_boot": float(n_boot)}
    codes, uniques = pd.factorize(pd.Series(predictions["group"].to_numpy(), dtype=object), sort=False)
    G = len(uniques)
    if G < 3:
        warn.append("No bootstrap interval: it resamples the groups, and there are only %d (it needs 3)." % G)
        return out
    y = predictions["y"].to_numpy(dtype=float)
    e = predictions["y_pred"].to_numpy(dtype=float) - y
    stats = np.column_stack([np.bincount(codes, minlength=G).astype(float),
                             np.bincount(codes, weights=e * e, minlength=G),
                             np.bincount(codes, weights=y, minlength=G),
                             np.bincount(codes, weights=y * y, minlength=G)])        # (G, 4)
    rs = np.random.RandomState(seed)
    draws = rs.randint(0, G, size=(n_boot, G))
    tot = np.empty((n_boot, 4))
    step = max(1, int(4_000_000 // max(1, G)))
    for s in range(0, n_boot, step):
        tot[s:s + step] = stats[draws[s:s + step]].sum(axis=1)
    N, sse, sy, syy = tot[:, 0], tot[:, 1], tot[:, 2], tot[:, 3]
    with np.errstate(divide="ignore", invalid="ignore"):
        sst = syy - sy * sy / N
        # A resample of one die drawn several times (a one-die wafer at DIE level) has equal TEM values:
        # its sst is rounding noise (measured 1.6e-16 of syy, giving r2_lo = -7e11), so it has no R2.
        r2 = np.where(sst > _SST_REL_TOL * np.abs(syy), 1.0 - sse / sst, np.nan)
        rmse = np.sqrt(sse / N)
    lo_q, hi_q = 100.0 * (1 - CI_LEVEL) / 2, 100.0 * (1 - (1 - CI_LEVEL) / 2)
    single = float(G) ** (1 - G)            # chance that a resample holds one group G times
    if single * 100.0 >= 1.0:
        warn.append("The interval rests on %d groups: %.0f %% of its resamples hold one group only, so its ends "
                    "are close to the score of a single group." % (G, 100.0 * single))
    no_r2 = float(np.mean(~np.isfinite(r2)))
    if no_r2 > 0.005:
        warn.append("%.0f %% of the resamples have no R2 (all their TEM values are equal) and are left out of the "
                    "R2 interval." % (100.0 * no_r2))
    if np.isfinite(r2).any():
        out["r2_lo"], out["r2_hi"] = (float(v) for v in np.nanpercentile(r2, [lo_q, hi_q]))
    out["rmse_lo"], out["rmse_hi"] = (float(v) for v in np.nanpercentile(rmse, [lo_q, hi_q]))
    return out


def _cross_metrics(y: np.ndarray, yp: np.ndarray, groups: np.ndarray) -> Dict[str, float]:
    m = _metrics(y, yp)
    m["n_rows"] = float(len(y))
    m["n_groups"] = float(len(pd.unique(groups))) if len(groups) else 0.0
    return m


def _cross_frame(rows, groups, y, yp) -> pd.DataFrame:
    df = pd.DataFrame({"row": np.asarray(rows, dtype=np.int64), "group": np.asarray(groups, dtype=object),
                       "y": np.asarray(y, dtype=float), "y_pred": np.asarray(yp, dtype=float)},
                      columns=["row", "group", "y", "y_pred"])
    df["residual"] = df["y"] - df["y_pred"]
    return df.sort_values("row", kind="mergesort").reset_index(drop=True)


def _cross_level(data: PreparedData, config: ValidationConfig, folds: List[FoldResult],
                 predictions: pd.DataFrame, other: Optional[pd.DataFrame],
                 warn: List[str], final_model: Optional[FinalModel] = None) -> Optional[CrossLevel]:
    """The score at the level the model was not trained at; warnings about it go into `warn` too."""
    if other is None:
        return None
    how, cross_rows, plan_warn = _cross_plan(data, config, other)
    warn.extend(plan_warn)
    if how is None:
        return None
    target = _other_target(data)
    y_other = _numeric_column(other[target])
    if y_other is None:
        raise MlError("The target column %r of the other frame is not numeric." % target)
    cw = []   # type: List[str]
    if how == "aggregate":
        # trained STR, scored DIE: a die's prediction is the mean of its out-of-fold STR predictions
        p = pd.DataFrame({"die": data.dies, "group": predictions["group"].to_numpy(),
                          "y_pred": predictions["y_pred"].to_numpy()})
        per_die = p.groupby("die", sort=False, observed=True).agg(y_pred=("y_pred", "mean"), group=("group", "first"))
        keys = pd.Series(die_keys(other)).astype(str)
        ok = np.isfinite(y_other) & keys.isin(per_die.index).to_numpy()
        pos = np.flatnonzero(ok)
        hit = per_die.loc[keys.iloc[pos].to_numpy()]
        frame = _cross_frame(pos, hit["group"].to_numpy(), y_other[pos], hit["y_pred"].to_numpy())
        level = "DIE"
    else:
        # trained DIE, scored STR: each fold's own model on the STR rows of its held-out dies
        if any(f.cross_index is None for f in folds):
            raise MlError("The fold results carry no structure-level predictions: give other= to "
                          "make_fold_batches as well as to combine.")
        rows = np.concatenate([np.asarray(f.cross_index, dtype=np.int64) for f in folds]) if folds else np.zeros(0)
        yp = np.concatenate([np.asarray(f.cross_pred, dtype=float) for f in folds]) if folds else np.zeros(0)
        grp = np.concatenate([np.full(len(f.cross_index), f.group, dtype=object) for f in folds]) if folds \
            else np.zeros(0, dtype=object)
        frame = _cross_frame(rows, grp, y_other[rows.astype(np.int64)], yp)
        n_out = sum(f.cross_outside for f in folds)
        n_all = sum(f.cross_values for f in folds)
        outside = float(n_out) / float(n_all) if n_all else float("nan")
        spread = _spread(data, cross_rows, final_model, folds)
        level = "STR"
    metrics = _cross_metrics(frame["y"].to_numpy(), frame["y_pred"].to_numpy(), frame["group"].to_numpy())
    if len(frame) == 0:
        cw.append("No row of the other level could be scored (no die with TEM there and a prediction here).")
    warn.extend(cw)
    if how == "aggregate":
        spread = outside = float("nan")
    return CrossLevel(level=level, how=how, metrics=metrics, predictions=frame, warnings=cw,
                      spread=spread, outside=outside)


def _spread(data: PreparedData, cross: Optional[_CrossRows], final_model: Optional[FinalModel],
            folds: Sequence[FoldResult]) -> float:
    """Median over the selected features (the final model's; else those any fold chose) of
    sd(STR values scored) / sd(DIE training values)."""
    if cross is None or cross.X.shape[0] == 0:
        return float("nan")
    names = list(final_model.features) if final_model is not None and final_model.features else []
    if not names:
        seen = []
        for f in folds:
            for s in f.selected:
                if s not in seen:
                    seen.append(s)
        names = seen
    pos = {n: k for k, n in enumerate(data.feature_names)}
    ratios = []
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        for name in names:
            k = pos.get(name)
            if k is None:
                continue
            sd_die = float(np.nanstd(data.X[:, k]))
            sd_str = float(np.nanstd(cross.X[:, k]))
            if sd_die > 0 and np.isfinite(sd_str):
                ratios.append(sd_str / sd_die)
    return float(np.median(ratios)) if ratios else float("nan")


# ------------------------------------------------------------------------------------- reference

def run_validation(df: pd.DataFrame, features: Sequence[str], config: ValidationConfig,
                   target: str = "TEM", cancel: Optional[Callable[[], bool]] = None,
                   progress: Optional[Callable[[float, str], None]] = None,
                   other: Optional[pd.DataFrame] = None,
                   image_recipes: Optional[Dict[str, Dict[str, str]]] = None) -> ValidationResult:
    """prepare_xy, every fold in this thread, fit_final_model, combine. `df` is the frame of
    `config.level`; `other`, when given, the frame of the other level of the same run; `image_recipes`, when given, the
    record `recipe.image_recipe_record` made (kept on the final model)."""
    t0 = time.perf_counter()
    data = prepare_xy(df, features, config, target=target)
    folds = _group_folds(data.groups)
    _, cross, _ = _cross_plan(data, config, other)
    total = len(folds) + 1
    last = [0.0]

    def report(done, msg, force=False):
        if progress is None:
            return
        now = time.perf_counter()
        if force or now - last[0] >= 0.05:
            last[0] = now
            progress(min(1.0, done / float(total)), msg)

    results = []
    for k, (g, idx) in enumerate(folds):
        if cancel is not None and cancel():
            raise Cancelled()
        results.append(_run_fold(data.X, data.y, data.feature_names, config, g, idx, data.selection_groups,
                                 cross, data.selection_outer))
        report(k + 1, "fold %d of %d" % (k + 1, len(folds)))
    if cancel is not None and cancel():
        raise Cancelled()
    final = fit_final_model(data, config, image_recipes)
    result = combine(data, config, results, final, duration_s=time.perf_counter() - t0, other=other)
    report(total, "done", force=True)
    return result


# ---------------------------------------------------------------------------------- two levels

def _rows_with_tem(result: ValidationResult, at: str) -> set:
    """Positions in the DIE frame (at='DIE') or the STR frame (at='STR') a result scored."""
    if result.level == at:
        return set(int(r) for r in result.predictions["row"])
    return set(int(r) for r in result.cross.predictions["row"]) if result.cross is not None else set()


def compare_levels(str_result: ValidationResult, die_result: ValidationResult) -> LevelComparison:
    """The four-way table of one scheme: trained STR or DIE, evaluated at STR and at DIE."""
    if str(str_result.level).upper() != "STR" or str(die_result.level).upper() != "DIE":
        raise MlError("compare_levels takes an STR-level result and a DIE-level result, in that order.")
    if str_result.cross is None or die_result.cross is None:
        raise MlError("Both results need a score at the other level (run them with other=...).")
    if str(str_result.scheme).upper() != str(die_result.scheme).upper():
        raise MlError("The two results were validated under different schemes (%s and %s)."
                      % (str_result.scheme, die_result.scheme))
    die_rows_s, die_rows_d = _rows_with_tem(str_result, "DIE"), _rows_with_tem(die_result, "DIE")
    if die_rows_s != die_rows_d:
        raise MlError("The two results were not run on the same dies with TEM (%d and %d dies)."
                      % (len(die_rows_s), len(die_rows_d)))
    cells = [
        ("STR", "STR", str_result.metrics, str_result.n_rows, str_result.n_groups),
        ("STR", "DIE", str_result.cross.metrics, None, None),
        ("DIE", "DIE", die_result.metrics, die_result.n_rows, die_result.n_groups),
        ("DIE", "STR", die_result.cross.metrics, None, None),
    ]
    rows = []
    for trained, evaluated, m, n_rows, n_groups in cells:
        rows.append({
            "trained": trained, "evaluated": evaluated,
            "r2": float(m.get("r2", float("nan"))), "rmse": float(m.get("rmse", float("nan"))),
            "mae": float(m.get("mae", float("nan"))), "bias": float(m.get("bias", float("nan"))),
            "n_rows": int(n_rows if n_rows is not None else m.get("n_rows", 0)),
            "n_groups": int(n_groups if n_groups is not None else m.get("n_groups", 0)),
        })
    table = pd.DataFrame(rows, columns=["trained", "evaluated", "r2", "rmse", "mae", "bias", "n_rows", "n_groups"])
    t = {(r["trained"], r["evaluated"]): r for r in rows}
    ss, ds, dd, sd = t[("STR", "STR")], t[("DIE", "STR")], t[("DIE", "DIE")], t[("STR", "DIE")]
    messages = [
        "Structure-level RMSE goes from %.4g (trained on structure TEM) to %.4g (trained on die means), "
        "R2 from %.3f to %.3f: that is what is lost at structure level with only die means."
        % (ss["rmse"], ds["rmse"], ss["r2"], ds["r2"]),
        "Die-level RMSE is %.4g for the die model and %.4g for the structure model averaged per die "
        "(R2 %.3f and %.3f)." % (dd["rmse"], sd["rmse"], dd["r2"], sd["r2"]),
    ]
    return LevelComparison(scheme=str(str_result.scheme).upper(), table=table, str_result=str_result,
                           die_result=die_result, messages=messages)
