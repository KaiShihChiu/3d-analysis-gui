"""Least squares of the target on chosen features, with a held-out score.

The model is `target = intercept + sum(weight * feature) + effect of the category + effect of the
group`, fitted on the rows that have the target and every chosen feature. A share of those rows is
held out and scored with the fitted weights.

The work is cut in three so that it can leave the window's process, say how far it is and be
stopped:

- `plan_fit(tables, ...)` decides which features take part and cuts the rows into blocks. Cheap: it
  copies nothing (a block holds views).
- `fit_block(block)` reduces one block to the sums the fit needs (X'X, X'y, ...). A top-level
  function of plain data: a process pool runs it, one call per block, and a caller reports progress
  and stops between two blocks.
- `fit_solve(plan, parts)` adds the sums up and solves. Top level too.

`fit(tables, ...)` runs the three in one process, with `progress` and `cancelled` callables.

What the result says besides the weights: a feature that repeats another (`redundant`), one that is
missing in most rows or never changes (`left_out`), which features carry the target
(`informative`), and how many rows of each group took part. Too few rows is a `UserError`.
"""
import math

from app.errors import UserError, need_numpy

BLOCK_ROWS = 20000          # rows per block
SPARSE_SHARE = 0.5          # a feature missing in more than this share of the rows is left out
REDUNDANT_R = 0.98          # |correlation| above which the later of two features is left out
T_INFORMATIVE = 4.0         # |weight / its standard error| from which a feature is called informative
SAMPLE_MAX = 4000           # held-out rows kept for the charts
SHARES = (0.1, 0.2, 0.25, 0.3, 0.5)


def _view(values):
    np = need_numpy()
    if values is None:
        return None
    if isinstance(values, np.ndarray):
        return values
    code = getattr(values, "typecode", "")
    if code == "d":
        return np.frombuffer(values, dtype=np.float64) if len(values) else np.zeros(0)
    if code == "i":
        return np.frombuffer(values, dtype=np.intc) if len(values) else np.zeros(0, dtype=np.intc)
    return np.asarray(values)


class Group(object):
    """The rows of one group as `plan_fit` reads them: `name`, `n_rows`, `column(name)` (the
    values of a feature or of the target, NaN for a missing one; None when the group has no such
    column), `missing` ({name: count}, may be empty), `category_codes` with `category_names` (or
    None). The data layer's table has the same attributes and is passed as it is; this class is
    for plain columns."""

    def __init__(self, name, columns, category_codes=None, category_names=None, missing=None):
        self.name = name
        self.columns = dict(columns)
        self.n_rows = len(next(iter(self.columns.values()))) if self.columns else 0
        self.category_codes = category_codes
        self.category_names = list(category_names) if category_names else [""]
        self.missing = dict(missing or {})

    def column(self, name):
        return self.columns.get(name)


def plan_fit(tables, target, features, validation=0.25, seed=0, block_rows=BLOCK_ROWS):
    """(plan, blocks) for a fit of `target` on `features` over `tables` (one per group: see
    `Group`). A feature missing in more than SPARSE_SHARE of the rows is left out here, and named
    in `plan["left_out"]`. Raises `UserError` when nothing can be fitted.
    """
    np = need_numpy()
    features = [f for i, f in enumerate(features) if f != target and f not in features[:i]]
    if not features:
        raise UserError("No feature is chosen", "Choose at least one feature to fit the target on")
    tables = [t for t in tables if t.n_rows > 0]
    n_rows = sum(t.n_rows for t in tables)
    if n_rows == 0:
        raise UserError("There are no rows to fit", "Load a folder of tables first")
    validation = min(0.9, max(0.0, float(validation)))
    views = []
    for t in tables:
        views.append(dict((name, _view(t.column(name))) for name in [target] + features))
    kept, left_out = [], []
    for f in features:
        missing = 0
        for t, v in zip(tables, views):
            if v[f] is None:
                missing += t.n_rows
            elif f in t.missing:
                missing += t.missing[f]
            else:
                missing += int(np.count_nonzero(~np.isfinite(v[f])))
        share = missing / float(n_rows)
        if share >= 1.0:
            left_out.append({"feature": f, "reason": "no_values", "share": 1.0})
        elif share > SPARSE_SHARE:
            left_out.append({"feature": f, "reason": "sparse", "share": share})
        else:
            kept.append(f)
    if not kept:
        raise UserError("Every chosen feature is missing in more than half of the rows",
                        "Choose other features, or another group")
    categories = sorted(set(n for t in tables for n in t.category_names or [""]))
    plan = {"target": target, "chosen": list(features), "features": kept, "left_out": left_out,
            "categories": categories, "groups": [t.name for t in tables],
            "validation": validation, "seed": int(seed), "n_rows": n_rows}
    spans = []
    for g, t in enumerate(tables):
        for start in range(0, t.n_rows, max(1, int(block_rows))):
            spans.append((g, start, min(t.n_rows, start + int(block_rows))))
    cap = max(20, int(math.ceil(SAMPLE_MAX / float(len(spans)))))
    blocks = []
    for index, (g, a, b) in enumerate(spans):
        t, v = tables[g], views[g]
        codes = _view(t.category_codes)
        blocks.append({
            "plan": plan, "index": index, "group": g, "n": b - a,
            "y": None if v[target] is None else v[target][a:b],
            "x": [None if v[f] is None else v[f][a:b] for f in kept],
            "cat": None if codes is None else codes[a:b],
            "cat_names": list(t.category_names or [""]),
            "sample": cap,
        })
    plan["n_blocks"] = len(blocks)
    return plan, blocks


def _width(plan):
    return 1 + len(plan["features"]) + max(0, len(plan["categories"]) - 1) + max(0, len(plan["groups"]) - 1)


def _sums(np, x, y):
    return {"n": int(y.size), "xtx": x.T.dot(x), "xty": x.T.dot(y), "yty": float(y.dot(y)),
            "sy": float(y.sum())}


def fit_block(block):
    """The sums of one block: rows, rows with the target, rows used (the target and every feature
    present), X'X, X'y, y'y and sum(y) of the rows fitted on and of the rows held out, and a sample
    of the held-out rows for the charts."""
    np = need_numpy()
    plan = block["plan"]
    n_feat = len(plan["features"])
    cats, groups = plan["categories"], plan["groups"]
    width = _width(plan)
    out = {"index": block["index"], "group": block["group"], "n": block["n"], "labelled": 0, "used": 0,
           "train": None, "held": None, "sample_x": None, "sample_y": None}
    y = block["y"]
    if y is None:
        return out
    ok = np.isfinite(y)
    out["labelled"] = int(np.count_nonzero(ok))
    if any(x is None for x in block["x"]):
        return out
    for x in block["x"]:
        ok &= np.isfinite(x)
    rows = np.flatnonzero(ok)
    m = int(rows.size)
    out["used"] = m
    if m == 0:
        return out
    design = np.zeros((m, width))
    design[:, 0] = 1.0
    for j, x in enumerate(block["x"]):
        design[:, 1 + j] = x[rows]
    if len(cats) > 1 and block["cat"] is not None:
        to_global = np.array([cats.index(name) for name in block["cat_names"]], dtype=np.intp)
        code = to_global[block["cat"][rows]]
        for c in range(1, len(cats)):
            design[code == c, n_feat + c] = 1.0
    if len(groups) > 1 and block["group"] > 0:
        design[:, n_feat + max(0, len(cats) - 1) + block["group"]] = 1.0
    target = np.ascontiguousarray(y[rows])
    rng = np.random.RandomState((plan["seed"] * 1000003 + block["index"] * 7919 + 12345) % (2 ** 32))
    held = rng.random_sample(m) < plan["validation"]
    out["train"] = _sums(np, design[~held], target[~held])
    out["held"] = _sums(np, design[held], target[held])
    n_held = int(np.count_nonzero(held))
    if n_held:
        step = max(1, n_held // int(block["sample"]))
        out["sample_x"] = design[held][::step][:int(block["sample"])]
        out["sample_y"] = target[held][::step][:int(block["sample"])]
    return out


def _total(np, parts, which, width):
    total = {"n": 0, "xtx": np.zeros((width, width)), "xty": np.zeros(width), "yty": 0.0, "sy": 0.0}
    for p in parts:
        s = p.get(which)
        if s is None:
            continue
        total["n"] += s["n"]
        total["xtx"] += s["xtx"]
        total["xty"] += s["xty"]
        total["yty"] += s["yty"]
        total["sy"] += s["sy"]
    return total


def fit_solve(plan, parts):
    """The fit from the blocks' sums. Returns a dict of plain values (see the module text and the
    keys below). Raises `UserError` when too few rows have the target and every chosen feature."""
    np = need_numpy()
    features, cats, groups = plan["features"], plan["categories"], plan["groups"]
    n_feat = len(features)
    width = _width(plan)
    parts = sorted((p for p in parts if p is not None), key=lambda p: p["index"])
    train = _total(np, parts, "train", width)
    held = _total(np, parts, "held", width)
    n, n_held = train["n"], held["n"]
    used = sum(p["used"] for p in parts)
    labelled = sum(p["labelled"] for p in parts)
    if labelled == 0:
        raise UserError("No row has a value of %s" % plan["target"],
                        "Choose another target, or a group whose rows have it")
    if n < 3:
        raise UserError("Too few rows for this fit: %d of %d rows have %s and every chosen feature"
                        % (used, plan["n_rows"], plan["target"]),
                        "Choose fewer features, or a group with more complete rows")

    mean = train["xtx"][0] / n                              # the mean of every design column
    y_mean = train["sy"] / n
    sxx = train["xtx"] - n * np.outer(mean, mean)
    sxy = train["xty"] - n * mean * y_mean
    syy = max(0.0, train["yty"] - n * y_mean * y_mean)
    var = np.clip(np.diag(sxx) / n, 0.0, None)
    scale = np.maximum(1.0, mean * mean)
    alive = var > 1e-12 * scale
    alive[0] = False

    left_out = list(plan["left_out"])
    redundant = []
    active = []
    for j in range(1, 1 + n_feat):
        name = features[j - 1]
        if not alive[j]:
            left_out.append({"feature": name, "reason": "constant", "share": 0.0})
            continue
        copy_of = None
        for i in active:
            r = sxx[i, j] / math.sqrt(sxx[i, i] * sxx[j, j])
            if abs(r) > REDUNDANT_R:
                copy_of = (features[i - 1], float(r))
                break
        if copy_of is not None:
            redundant.append({"feature": name, "copy_of": copy_of[0], "correlation": copy_of[1]})
        else:
            active.append(j)
    n_active_features = len(active)
    active += [j for j in range(1 + n_feat, width) if alive[j]]
    if n_active_features == 0:
        raise UserError("None of the chosen features changes over the rows that can be fitted",
                        "Choose other features, or another group")
    needed = len(active) + 3
    if n < needed:
        raise UserError("Too few rows for this fit: %d rows to fit %d weights on (%d of %d rows have %s "
                        "and every chosen feature)" % (n, len(active) + 1, used, plan["n_rows"], plan["target"]),
                        "Choose fewer features, or a group with more complete rows")

    idx = np.array(active, dtype=np.intp)
    d = 1.0 / np.sqrt(np.diag(sxx)[idx])
    inv = np.linalg.pinv(sxx[np.ix_(idx, idx)] * np.outer(d, d), hermitian=True) * np.outer(d, d)
    beta = inv.dot(sxy[idx])
    sse = max(0.0, syy - float(beta.dot(sxy[idx])))
    dof = n - len(active) - 1
    sigma2 = sse / dof
    stderr = np.sqrt(np.clip(np.diag(inv) * sigma2, 0.0, None))
    weights = np.zeros(width)
    weights[idx] = beta
    weights[0] = y_mean - float(mean[idx].dot(beta))
    errors = np.zeros(width)
    errors[idx] = stderr

    def t_of(j):
        if errors[j] > 0.0:
            return float(weights[j] / errors[j])
        return float("inf") if weights[j] else 0.0

    table, informative = [], []
    by_reason = dict((entry["feature"], entry) for entry in left_out)
    by_copy = dict((entry["feature"], entry) for entry in redundant)
    for name in plan["chosen"]:
        row = {"feature": name, "weight": None, "stderr": None, "t": None, "status": "weak", "detail": None}
        if name in by_reason:
            row["status"] = by_reason[name]["reason"]
            row["detail"] = by_reason[name]["share"]
        elif name in by_copy:
            row["status"] = "redundant"
            row["detail"] = by_copy[name]["copy_of"]
        else:
            j = 1 + features.index(name)
            row["weight"], row["stderr"], row["t"] = float(weights[j]), float(errors[j]), t_of(j)
            if abs(row["t"]) >= T_INFORMATIVE:
                row["status"] = "informative"
                informative.append(name)
        table.append(row)

    result = {
        "target": plan["target"],
        "chosen": list(plan["chosen"]),
        "features": [features[j - 1] for j in active[:n_active_features]],
        "intercept": float(weights[0]),
        "weights": dict((r["feature"], r["weight"]) for r in table if r["weight"] is not None),
        "stderr": dict((r["feature"], r["stderr"]) for r in table if r["weight"] is not None),
        "t": dict((r["feature"], r["t"]) for r in table if r["weight"] is not None),
        "informative": informative,
        "redundant": redundant,
        "left_out": left_out,
        "table": table,
        "category_effect": dict([(cats[0], 0.0)] + [(cats[c], float(weights[n_feat + c]))
                                                    for c in range(1, len(cats))]),
        "group_effect": dict([(groups[0], 0.0)] + [(groups[g], float(weights[n_feat + max(0, len(cats) - 1) + g]))
                                                   for g in range(1, len(groups))]),
        "n_rows": plan["n_rows"], "n_labelled": labelled, "n_used": used, "n_train": n, "n_held": n_held,
        "used_by_group": dict((name, [0, 0]) for name in groups),
        "validation": plan["validation"],
        "noise": math.sqrt(sigma2),
        "r2_train": (1.0 - sse / syy) if syy > 0.0 else None,
        "rmse_train": math.sqrt(sse / n),
        "r2_held": None, "rmse_held": None,
        "measured": [], "predicted": [], "residuals": [],
    }
    for p in parts:
        pair = result["used_by_group"][groups[p["group"]]]
        pair[0] += p["used"]
        pair[1] += p["n"]
    if n_held >= 1:
        sse_held = max(0.0, held["yty"] - 2.0 * float(weights.dot(held["xty"]))
                       + float(weights.dot(held["xtx"]).dot(weights)))
        result["rmse_held"] = math.sqrt(sse_held / n_held)
        sst_held = held["yty"] - held["sy"] * held["sy"] / n_held
        if n_held >= 2 and sst_held > 0.0:
            result["r2_held"] = 1.0 - sse_held / sst_held
    for p in parts:
        if p.get("sample_x") is None:
            continue
        predicted = p["sample_x"].dot(weights)
        result["measured"].extend(float(v) for v in p["sample_y"])
        result["predicted"].extend(float(v) for v in predicted)
    result["residuals"] = [m - q for m, q in zip(result["measured"], result["predicted"])]
    return result


def fit(tables, target, features, validation=0.25, seed=0, progress=None, cancelled=None,
        block_rows=BLOCK_ROWS):
    """The whole fit in this process. `progress(fraction, (done, total))` after each block;
    `cancelled()` is asked before each block and a true answer ends the fit: None is returned."""
    plan, blocks = plan_fit(tables, target, features, validation=validation, seed=seed, block_rows=block_rows)
    parts = []
    for i, block in enumerate(blocks):
        if cancelled is not None and cancelled():
            return None
        parts.append(fit_block(block))
        if progress is not None:
            progress((i + 1) / float(len(blocks)), (i + 1, len(blocks)))
    if cancelled is not None and cancelled():
        return None
    return fit_solve(plan, parts)
