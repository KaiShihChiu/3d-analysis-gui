"""The Model tab's page "Compare with image features" (W11-ui-recipe D, D-58, requirement R4): its thread jobs and words.

Thread jobs (`fn(ctx, ...)`, nothing of Tk; semlab.data, semlab.ml, numpy and pandas are imported inside the functions):

- `screen_job`: the modelling table of the data at hand (the csv features and the image features at the positions as columns)
  and each image feature's screen r against TEM (|Pearson r| over the rows with both), the default pair's source.
- `compare_job`: the three runs A (the csv features as they are), B (each paired csv feature replaced by its image feature)
  and C (A with the image features), `semlab.ml.compare_with_images` on the same rows and folds, and the three kept as
  experiments of one comparison group (`save_group`).

The group: the three runs are one stored group (`store.save_group`, W11-ui-group; read back with `store.group_of(id)`), and
still carry the tag "comparison <group>" and `data["comparison"] = {"group", "variant", "variants"}` (an old store's runs are
read through them). No `link_pair`.
"""
import datetime
from typing import Any, Dict, List, Optional, Sequence, Tuple

from semlab.ui.tabs import model_jobs as mj

TEM_COLUMN = "TEM"


def image_position_features(features: Sequence[str]) -> List[str]:
    """The names among `features` that are image features at the csv's positions (kind 'position')."""
    from semlab.data import image_feature_kind
    return [str(f) for f in features if str(f).startswith("IMG_") and image_feature_kind(str(f)) == "position"]


def _table(ctx: Any, ws: Any, tem_cache: Any, prep: Any, sem_id: int, tem_id: int, site_scope: str,
           excluded: Sequence[Sequence[str]], img_set: Any, pool: Sequence[str], scheme: str) -> Tuple[Any, Dict[str, Any]]:
    t = mj.build_tables(ctx, ws, tem_cache, prep, sem_id, tem_id, "STR", "all", [scheme], site_scope, excluded, img_set,
                        list(pool))
    tbl = t.get("str")
    if tbl is None:
        from semlab.ml import MlError
        raise MlError("There is no structure-level table to compare on: the TEM dataset has no alignment for the csv features "
                      "(Alignment tab), or it holds one value per die.")
    return tbl, t


def screen_job(ctx: Any, ws: Any, tem_cache: Any, prep: Any, sem_id: int, tem_id: int, site_scope: str,
               excluded: Sequence[Sequence[str]], img_set: Any, image_features: Sequence[str],
               csv_features: Sequence[str]) -> Dict[str, Any]:
    """{feature: |r| with TEM} of the image features and the csv's own, over the rows of the model table that have the
    feature and a TEM value; `n`: the rows with a TEM value."""
    import numpy as np
    import pandas as pd
    feats = [str(f) for f in list(image_features) + list(csv_features)]
    tbl, _t = _table(ctx, ws, tem_cache, prep, sem_id, tem_id, site_scope, excluded, img_set, feats, "LOWO")
    df = tbl.df
    y = pd.to_numeric(df[TEM_COLUMN], errors="coerce").to_numpy(dtype=np.float64)
    out = {}
    for f in feats:
        if f not in df.columns:
            continue
        x = pd.to_numeric(df[f], errors="coerce").to_numpy(dtype=np.float64)
        ok = np.isfinite(x) & np.isfinite(y)
        if int(ok.sum()) >= 5 and float(np.std(x[ok])) > 0.0 and float(np.std(y[ok])) > 0.0:
            out[f] = abs(float(np.corrcoef(x[ok], y[ok])[0, 1]))
    return {"r": out, "n": int(np.isfinite(y).sum())}


def compare_job(ctx: Any, ws: Any, store: Any, tem_cache: Any, prep: Any, sem_id: int, tem_id: int, carearea: Any,
                scheme: str, cfg: Dict[str, Any], csv_features: Sequence[str], pairs: Sequence[Tuple[str, str]],
                add: bool, roi_chosen_on_tem: bool, site_scope: str, excluded: Sequence[Sequence[str]], img_set: Any,
                name: str, notes: str, tem_name: str, n_tem_values: int, wafer_by: str) -> Dict[str, Any]:
    """The comparison and its three experiments. Returns {table [(variant, features, n, rmse, lo, hi, r2, lo, hi)], folds
    [(group, n_test, rmse_A, rmse_B, rmse_C, diff_B, diff_C)], tests, sentence, tem_warning, words, scheme, n, n_dropped,
    n_folds, exp_ids {variant: id}, group, rule}."""
    from semlab.ml import ValidationConfig, compare_with_images
    imgs = [i for _c, i in pairs]
    pool = list(dict.fromkeys(list(csv_features) + imgs))
    tbl, t = _table(ctx, ws, tem_cache, prep, sem_id, tem_id, site_scope, excluded, img_set, pool, scheme)
    ctx.check()
    config = ValidationConfig.from_dict(cfg)
    comp = compare_with_images(tbl.df, list(csv_features), imgs, config, pairs=[(c, i) for c, i in pairs],
                               target=TEM_COLUMN, add=bool(add), roi_chosen_on_tem=bool(roi_chosen_on_tem),
                               cancel=ctx.cancelled, progress=lambda f, m="": ctx.progress(0.05 + 0.85 * float(f), m))
    ctx.check()
    ctx.progress(0.92, "Keeping the three runs as experiments")
    data = mj.data_dict(None, prep, sem_id, tem_id, carearea, t, "all", pool)
    data["tem_dataset"]["name"] = tem_name
    data["tem_dataset"]["n_values"] = int(n_tem_values)
    data["wafer_by"] = str(wafer_by or "ids")
    ids = save_group(store, comp, data, name, notes, scheme, used_row_labels(tbl.df, pool, TEM_COLUMN))
    # the table's warnings: the collection load's (`prep.warnings`; a mixed-unit collection names the csv multiplied by 1000)
    table_warnings = [mj.readable_keys(str(w)) for w in dict.fromkeys(list(getattr(prep, "warnings", None) or []) +
                                                                      list(getattr(tbl, "warnings", None) or []))]
    table = [(r.variant, str(r.features), int(r.n), float(r.rmse), float(r.rmse_lo), float(r.rmse_hi), float(r.r2),
              float(r.r2_lo), float(r.r2_hi)) for r in comp.table.itertuples(index=False)]
    cols = ["group", "n_test"] + [c for c in comp.folds.columns if c.startswith("rmse_") or c.startswith("diff_")]
    folds = [tuple(r) for r in comp.folds[cols].itertuples(index=False)]
    tests = [dict(zip(comp.tests.columns, r)) for r in comp.tests.itertuples(index=False)]
    return {"table": table, "fold_columns": cols, "folds": folds, "tests": tests, "sentence": (comp.sentence.replace(comp.tem_warning, "").strip() if comp.tem_warning else comp.sentence),
            "tem_warning": comp.tem_warning, "words": list(comp.words), "scheme": comp.scheme, "n": int(comp.n),
            "n_dropped": int(comp.n_dropped), "n_folds": int(comp.n_folds), "exp_ids": ids, "rule": comp.rule,
            "features": {k: list(v) for k, v in comp.features.items()},
            "group": "comparison %s" % ids.get("group", ""), "group_id": ids.get("group_id"),
            "table_warnings": table_warnings}


def used_row_labels(df: Any, features: Sequence[str], target: str) -> List[str]:
    """The labels of the rows `compare_with_images` used (a value of every feature and of the target), in order: the
    table's identifying columns joined, for `rows_digest`."""
    import numpy as np
    import pandas as pd
    ok = np.isfinite(pd.to_numeric(df[target], errors="coerce").to_numpy(dtype=np.float64))
    for f in features:
        if f in df.columns:
            ok &= np.isfinite(pd.to_numeric(df[f], errors="coerce").to_numpy(dtype=np.float64))
    cols = [c for c in ("LOTID", "WAFERID", "XINDEX", "YINDEX", "SITE", "SRCROW", "STRUCTURE") if c in df.columns]
    sub = df.loc[ok]
    if not cols:
        return [str(i) for i in sub.index]
    return ["|".join(str(v) for v in r) for r in sub[cols].itertuples(index=False)]


def save_group(store: Any, comp: Any, data: Dict[str, Any], name: str, notes: str, scheme: str,
               labels: Sequence[str] = ()) -> Dict[str, Any]:
    """Keep A, B and C as experiments named "<name> A" ... and as one stored group (`store.save_group`, kind "image
    comparison", roles A, B, C, the shared facts: validation, n, rows digest, sentence). The tag "comparison <group>" and
    `data["comparison"]` stay (an old store's runs are read through them); no `link_pair`. Returns {variant: exp_id,
    "group": the group's key, "group_id": the stored group's id}."""
    from semlab.ml import rows_digest
    group = "%s %s" % (name, datetime.datetime.now().strftime("%Y%m%d-%H%M%S"))
    variants = list(comp.results)
    ids = {}   # type: Dict[str, Any]
    for v in variants:
        d = dict(data)
        d["comparison"] = {"group": group, "variant": v, "variants": variants, "scheme": scheme,
                           "features": list(comp.features[v]), "n": int(comp.n)}
        d["pool"] = list(comp.features[v])
        ids[v] = store.save("%s %s" % (name, v), comp.results[v], d, notes=notes,
                            tags=["comparison", "comparison %s" % group])
    ids["group"] = group
    ids["group_id"] = store.save_group(
        group, "image comparison", dict((v, ids[v]) for v in variants), validation=comp.scheme or scheme, n=int(comp.n),
        rows_digest=rows_digest(list(labels)), sentence=comp.sentence,
        facts={"features": dict((v, list(comp.features[v])) for v in variants)})
    return ids


def variant_rows(table: Sequence[Sequence[Any]]) -> List[Tuple[str, ...]]:
    """The table's cells as the page shows them: variant, features (the shown channel names), RMSE and R2 each with its
    interval."""
    from semlab.ui.tabs.posfeat_page import short_text

    def one(v: float, lo: float, hi: float, fmt: str) -> str:
        if v != v:
            return ""
        s = fmt % v
        return s if lo != lo or hi != hi else "%s [%s, %s]" % (s, fmt % lo, fmt % hi)
    return [(str(r[0]), short_text(r[1]), one(r[3], r[4], r[5], "%.3f"), one(r[6], r[7], r[8], "%.3f")) for r in table]
