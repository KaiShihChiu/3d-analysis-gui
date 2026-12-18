"""Are image features better than the csv's own? One comparison, three runs on the same rows and folds (decision D-58,
requirement R4; plan item W11-ml-recipe).

- **A**: the csv features the user chose, as they are.
- **B** (replace): the same, with each chosen csv feature replaced by the image feature it is paired with (the pairs the
  user makes; the check feature against the image feature of the highest screen r is the caller's default).
- **C** (add): A together with the chosen image features (left out when `add` is False).

**The same rows**: the rows where every feature of every variant (and the target) has a value: one n, said, and the rows
lost to it are counted. The same folds: the validation scheme of the caller's config (LODO or LOWO, the Model tab's own
setting) on those rows, so the held-out groups are the same; the same config and seed (the bootstrap of the intervals uses
the same resamples of the groups for each variant, so the intervals are paired).

**The table**: per variant RMSE and R2 with the bootstrap interval `run_validation` already gives (over the held-out
groups); per fold the RMSE of each variant and the difference B minus A and C minus A, with how many folds improved (a
lower RMSE).

**The sentence**: the rule is the 95 % interval of the mean per-fold RMSE difference (Student t on k - 1 degrees of
freedom, the differences paired by fold). The difference exceeds the folds' spread when that interval does not hold 0;
then the sentence says which way. When it does hold 0 the sentence says that no difference is shown. With fewer than
`MIN_FOLDS` (5) folds the sentence says that it cannot be told. A mean of fold RMSE is a different thing from the pooled RMSE
the table shows (a fold with few rows weighs as much), so the sentence names the mean it tested.

**The warning**: when the ROI set the image features come from was chosen on a TEM screen over the wafers validated on
(`roi_chosen_on_tem`), the same TEM chose the features and scores them: the comparison favours B and C and the sentence says
so. Choosing the ROIs inside the folds is not in this wave.

semlab.data is not imported; the frame is the model table (the csv features and the image features as columns). numpy,
pandas and scipy only."""
import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from .errors import Cancelled, MlError
from .validate import ValidationConfig, ValidationResult, run_validation

MIN_FOLDS = 5               # fewer folds than this: the difference cannot be told from the spread
LEVEL = 0.95
RULE = ("the 95 %% interval of the mean per-fold RMSE difference (paired by fold, Student t on %d degrees of freedom) "
        "does not hold 0")

TEM_WARNING = ("The image features' ROI set was chosen on a TEM screen over the wafers validated on: the same TEM chose "
               "the features and now scores them, so B and C are favoured by the choice. The comparison is honest only when "
               "the ROIs are chosen on other wafers (or inside the folds, which this version does not do).")


@dataclass
class Comparison:
    """`compare_with_images`' answer. `n` (rows every variant ran on), `n_dropped` (rows of the frame with a TEM value that
    a variant lacked a feature value on), `scheme`, `n_folds`, `features` ({'A': [...], 'B': [...], 'C': [...]}), `results`
    ({variant: ValidationResult}, to be saved as experiments linked as one comparison), `table` (variant, features, n,
    rmse, rmse_lo, rmse_hi, r2, r2_lo, r2_hi), `folds` (group, n_test, rmse_A, rmse_B, rmse_C, diff_B, diff_C: the
    difference is the variant minus A), `tests` (variant B/C: mean_diff, se, lo, hi, k, improved, exceeds: True / False /
    None when it cannot be told), `verdicts` ({variant: the sentence}), `sentence` (all verdicts), `rule`, `tem_warning`
    ('' or the warning), `words` (the rows' sentence first)."""
    n: int
    n_dropped: int
    scheme: str
    n_folds: int
    features: Dict[str, List[str]]
    results: Dict[str, ValidationResult]
    table: pd.DataFrame
    folds: pd.DataFrame
    tests: pd.DataFrame
    verdicts: Dict[str, str]
    sentence: str
    rule: str
    tem_warning: str
    words: List[str] = field(default_factory=list)


def _unique(names: Sequence[str]) -> List[str]:
    out: List[str] = []
    for n in names:
        if n not in out:
            out.append(n)
    return out


def variant_features(csv_features: Sequence[str], image_features: Sequence[str],
                     pairs: Optional[Sequence[Tuple[str, str]]] = None, add: bool = True) -> Dict[str, List[str]]:
    """{'A': csv_features, 'B': csv_features with each paired csv feature replaced by its image feature, 'C': A plus the
    image features (not when `add` is False)}. `pairs` None: the i-th image feature replaces the i-th csv feature."""
    a = _unique([str(f) for f in csv_features])
    img = _unique([str(f) for f in image_features])
    if not a:
        raise MlError("Choose at least one csv feature to compare against.")
    if not img:
        raise MlError("Choose at least one image feature to compare with.")
    if pairs is None:
        pairs = list(zip(a, img))
    pm = {}
    for c, i in pairs:
        if str(c) not in a:
            raise MlError("The pair (%s, %s) names a csv feature that is not among the chosen ones." % (c, i))
        if str(i) not in img:
            raise MlError("The pair (%s, %s) names an image feature that is not among the chosen ones." % (c, i))
        pm[str(c)] = str(i)
    if not pm:
        raise MlError("No csv feature is paired with an image feature: B would equal A.")
    out = {"A": a, "B": _unique([pm.get(f, f) for f in a])}
    if add:
        out["C"] = _unique(a + img)
    return out


def _interval(d: np.ndarray) -> Tuple[float, float, float, float]:
    """(mean, se, lo, hi) of the paired differences, a Student-t interval of the mean (NaN under 2)."""
    k = len(d)
    mean = float(np.mean(d)) if k else float("nan")
    if k < 2:
        return mean, float("nan"), float("nan"), float("nan")
    from scipy import stats
    se = float(np.std(d, ddof=1)) / math.sqrt(k)
    t = float(stats.t.ppf(0.5 + LEVEL / 2.0, k - 1))
    return mean, se, mean - t * se, mean + t * se


def _verdict(v: str, a_rmse: float, v_rmse: float, d: np.ndarray, lo, hi, mean, k: int, exceeds: Optional[bool]) -> str:
    what = {"B": "B (the image features in place of the csv ones)", "C": "C (the csv and the image features together)"}[v]
    head = "%s against A: RMSE %.3f against %.3f" % (what, v_rmse, a_rmse)
    improved = int((d < 0).sum())
    folds = "%d of %d folds have a lower RMSE" % (improved, k)
    if exceeds is None:
        return "%s; %s; with %d folds (under %d) the difference cannot be told from the folds' spread." % (
            head, folds, k, MIN_FOLDS)
    ci = "mean per-fold difference %+.3f, 95 %% interval %+.3f to %+.3f" % (mean, lo, hi)
    if not exceeds:
        return "%s; %s; %s: the interval holds 0, so no difference is shown." % (head, folds, ci)
    return "%s; %s; %s: the difference exceeds the folds' spread, %s." % (
        head, folds, ci, "the image features give the lower error" if mean < 0 else
        "the image features give the higher error")


def compare_with_images(df: pd.DataFrame, csv_features: Sequence[str], image_features: Sequence[str],
                        config: Optional[ValidationConfig] = None,
                        pairs: Optional[Sequence[Tuple[str, str]]] = None, target: str = "TEM", add: bool = True,
                        roi_chosen_on_tem: bool = False, cancel=None, progress=None) -> Comparison:
    """Run A, B and (with `add`) C on the same rows and folds (the module says how). `df`: the model table with the csv
    features, the image features and `target`; `config`: the validation (scheme LODO or LOWO as the user set it; selection
    as set: the variants differ in their features only); `pairs`: (csv feature, image feature) as `variant_features`;
    `roi_chosen_on_tem`: the caller says whether the ROI set was chosen on a TEM screen over the wafers validated on.
    `cancel`, `progress`: plain callables. Raises MlError for a name the frame lacks, and Cancelled."""
    cfg = config if config is not None else ValidationConfig()
    feats = variant_features(csv_features, image_features, pairs, add)
    allf = _unique([f for fs in feats.values() for f in fs])
    miss = [f for f in allf if f not in df.columns]
    if miss:
        raise MlError("The table has no column %s." % ", ".join(miss[:5]))
    if target not in df.columns:
        raise MlError("The table has no target column %r." % (target,))
    ys = pd.to_numeric(df[target], errors="coerce").to_numpy(dtype=np.float64)
    with_y = np.isfinite(ys)
    have = np.ones(len(df), dtype=bool)
    for f in allf:
        v = pd.to_numeric(df[f], errors="coerce").to_numpy(dtype=np.float64)
        have &= np.isfinite(v)
    same = have & with_y
    n, n_y = int(same.sum()), int(with_y.sum())
    if n < 3:
        raise MlError("Only %d rows have a value of every feature of every variant and a TEM value (of %d with TEM): "
                      "nothing to compare on." % (n, n_y))
    data = df.loc[same].reset_index(drop=True)
    words = ["Every variant ran on the same %d rows: those where all %d features of the variants and the TEM value are "
             "present%s." % (n, len(allf), "" if n == n_y else " (%d of the %d rows with a TEM value lack one)" % (
                 n_y - n, n_y))]
    results: Dict[str, ValidationResult] = {}
    names = list(feats)
    for k, v in enumerate(names):
        if cancel is not None and cancel():
            raise Cancelled("The comparison was cancelled.")

        def sub(f, text, k=k, v=v):
            if progress is not None:
                progress((k + f) / float(len(names)), "variant %s: %s" % (v, text))
        results[v] = run_validation(data, feats[v], cfg, target=target, cancel=cancel, progress=sub)
        sub(1.0, "done")
    base = results["A"]
    groups = [str(g) for g in base.folds["group"]]
    for v in names[1:]:
        if [str(g) for g in results[v].folds["group"]] != groups:
            raise MlError("Variant %s was validated on other folds than A (%d against %d groups)." % (
                v, len(results[v].folds), len(groups)))      # pragma: no cover - the rows and the scheme are the same
    fold = pd.DataFrame({"group": groups, "n_test": base.folds["n_test"].to_numpy(dtype=np.int64)})
    for v in names:
        fold["rmse_" + v] = results[v].folds["rmse"].to_numpy(dtype=np.float64)
    for v in names[1:]:
        fold["diff_" + v] = fold["rmse_" + v] - fold["rmse_A"]
    rows = []
    for v in names:
        r = results[v]
        ci = r.ci or {}
        rows.append({"variant": v, "features": ", ".join(feats[v]), "n": int(r.n_rows), "rmse": float(r.metrics["rmse"]),
                     "rmse_lo": float(ci.get("rmse_lo", np.nan)), "rmse_hi": float(ci.get("rmse_hi", np.nan)),
                     "r2": float(r.metrics["r2"]), "r2_lo": float(ci.get("r2_lo", np.nan)),
                     "r2_hi": float(ci.get("r2_hi", np.nan))})
    table = pd.DataFrame(rows, columns=["variant", "features", "n", "rmse", "rmse_lo", "rmse_hi", "r2", "r2_lo", "r2_hi"])
    k = len(groups)
    tests, verdicts = [], {}
    for v in names[1:]:
        d = fold["diff_" + v].to_numpy(dtype=np.float64)
        mean, se, lo, hi = _interval(d)
        exceeds = None if k < MIN_FOLDS else bool(not (lo <= 0.0 <= hi))
        tests.append({"variant": v, "mean_diff": mean, "se": se, "lo": lo, "hi": hi, "k": k,
                      "improved": int((d < 0).sum()), "exceeds": exceeds})
        verdicts[v] = _verdict(v, float(results["A"].metrics["rmse"]), float(results[v].metrics["rmse"]), d, lo, hi, mean,
                               k, exceeds)
    tdf = pd.DataFrame(tests, columns=["variant", "mean_diff", "se", "lo", "hi", "k", "improved", "exceeds"])
    tdf["exceeds"] = tdf["exceeds"].astype(object)
    rule = "A difference exceeds the folds' spread when " + (RULE % max(1, k - 1)) + \
           "; under %d folds it is not told." % MIN_FOLDS
    warn = TEM_WARNING if roi_chosen_on_tem else ""
    sentence = " ".join(verdicts[v] for v in names[1:]) + " " + rule + (" " + warn if warn else "")
    words.append("%s validation, %d folds (%s)." % (str(cfg.scheme).upper(), k, ", ".join(groups[:6]) +
                                                    (" ..." if k > 6 else "")))
    return Comparison(n, n_y - n, str(cfg.scheme).upper(), k, feats, results, table, fold, tdf, verdicts, sentence, rule,
                      warn, words)
