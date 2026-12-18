"""The thread jobs of the Experiments tab (ui.md 8): the list with its search text, the detail of one
run (Summary, Parity, Features, Folds, Settings, Data), Compare, Export, Delete, the notes and tags, and
the settings that "Load settings into Model" restores.

Every function runs in a thread job and returns plain data (no Tk object crosses); semlab.ml / pandas
are imported inside the functions (tests/ui/test_layering.py).
"""
import json
import math
import os
import re
import threading
from typing import Any, Dict, List, Optional, Sequence

_BITS = {}          # type: Dict[Any, Dict[str, Any]]   (db, id, created_at) -> what a record adds to the list
_LOCK = threading.Lock()


def _num(v: Any) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return float("nan")


def fmt(v: Any, nd: int = 3) -> str:
    x = _num(v)
    return "" if x != x else ("%." + str(nd) + "g") % x


def _when(text: Any) -> str:
    return str(text or "").replace("T", " ")[:16]


def _size(n: Any) -> str:
    try:
        n = float(n)
    except (TypeError, ValueError):
        return ""
    for unit in ("bytes", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return ("%d %s" % (n, unit)) if unit == "bytes" else "%.1f %s" % (n, unit)
        n /= 1024.0
    return ""


def _mtime(t: Any) -> str:
    import datetime
    try:
        return datetime.datetime.fromtimestamp(float(t)).strftime("%Y-%m-%d %H:%M")
    except (TypeError, ValueError, OSError, OverflowError):
        return ""


def wafer_text(w: Any) -> str:
    """A stored wafer as the user reads it, "LOT01 / W02" or its csv's display name (D-49, `project.wafer_label`),
    whatever form the record kept it in."""
    from semlab.ui.project import wafer_label
    if isinstance(w, dict):
        lot, waf = w.get("lot") or w.get("LOTID") or "", w.get("wafer") or w.get("WAFERID") or ""
        return wafer_label(lot, waf) if (lot or waf) else str(w)
    if isinstance(w, (list, tuple)) and len(w) >= 2:
        return wafer_label(w[0], w[1])
    parts = str(w).split("|")
    return wafer_label(parts[0], parts[1]) if len(parts) == 2 else str(w).replace("|", " / ")


def _sem_names(data: Dict[str, Any]) -> List[str]:
    out = []
    c = data.get("sem_collection")
    if c:
        out.append(str(c.get("name") or ""))
        out += [str(m.get("name") or "") for m in data.get("sem_members") or []]
    s = data.get("sem_dataset")
    if s:
        out.append(str(s.get("name") or ""))
    return [x for x in out if x]


def _record_bits(store: Any, exp_id: int, created_at: str, tem_names: Dict[int, str]) -> Dict[str, Any]:
    key = (store.db_path, int(exp_id), str(created_at))
    with _LOCK:
        hit = _BITS.get(key)
    if hit is None:
        rec = store.get(int(exp_id))
        data = rec.data or {}
        feats = list(dict.fromkeys([str(f) for f in data.get("pool") or []] +
                                   [str(f) for f in (rec.model or {}).get("features") or []]))
        sems = _sem_names(data)
        tem = data.get("tem_dataset") or {}
        hit = {"sem": sems[0] if sems else "", "sems": sems, "features": feats,
               "tem_id": tem.get("id"), "pair": data.get("pair"), "carearea": data.get("carearea"),
               "selection_method": str((rec.config.get("selection") or {}).get("method", ""))}
        with _LOCK:
            _BITS[key] = hit
    out = dict(hit)
    out["tem"] = tem_names.get(int(hit["tem_id"]), "") if hit.get("tem_id") is not None else ""
    return out


def search_text(r: Dict[str, Any]) -> str:
    """What the filter matches (ui.md 8): name, tags, notes, dataset names and feature names."""
    parts = [str(r.get("name", "")), str(r.get("tags", "")), str(r.get("notes", "")), str(r.get("tem", "")),
             " ".join(r.get("sems") or []), " ".join(r.get("features") or []), str(r.get("model", "")),
             "#%s" % r.get("id", ""), str(r.get("scheme", "")), str(r.get("level", "")), str(r.get("selection", ""))]
    return " ".join(parts).lower()


def matches(r: Dict[str, Any], text: str) -> bool:
    words = [w for w in str(text or "").lower().split() if w]
    s = r.get("search") or search_text(r)
    return all(w in s for w in words)


def list_job(ctx: Any, store: Any, ws: Any = None) -> List[Dict[str, Any]]:
    """The runs, each with "model" (the registered versions it became, ui.md 8b), "sem", "tem",
    "features", "pair" and "search" (what the filter matches)."""
    df = store.list()
    rows = [dict(r) for r in df.to_dict(orient="records")]
    names = {}      # type: Dict[int, str]
    tem_names = {}  # type: Dict[int, str]
    if ws is not None:
        from semlab.ui.models_jobs import experiment_models
        try:
            names = experiment_models(ctx, ws)
        except Exception:  # noqa: BLE001 - a database without the registry's tables yet
            names = {}
        try:
            t = ws.tem_datasets()
            tem_names = {int(i): str(n) for i, n in zip(t["id"], t["name"])}
        except Exception:  # noqa: BLE001 - no TEM table yet
            tem_names = {}
    in_group = {}   # type: Dict[int, str]
    try:
        for g in store.groups():          # one read of the groups: "image comparison, A of 3 runs" (W11-ui-group)
            for m in g.members:
                in_group[int(m["exp_id"])] = "%s, %s of %d runs" % (g.kind, m["role"], len(g.members))
    except Exception:  # noqa: BLE001 - a store without groups (an old build)
        in_group = {}
    for r in rows:
        ctx.check()
        r["model"] = names.get(int(r["id"]), "")
        r["group"] = in_group.get(int(r["id"]), "")
        try:
            r.update(_record_bits(store, int(r["id"]), str(r["created_at"]), tem_names))
        except Exception:  # noqa: BLE001 - deleted in between: listed without the extras
            r.update({"sem": "", "sems": [], "features": [], "tem": "", "pair": None})
        r["search"] = search_text(r)
    return rows


def order_runs(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Newest first, the two runs of one Compare run as neighbours (ui.md 8)."""
    rows = sorted(rows, key=lambda r: -int(r["id"]))
    by_id = {int(r["id"]): r for r in rows}
    out, done = [], set()
    for r in rows:
        i = int(r["id"])
        if i in done:
            continue
        out.append(r)
        done.add(i)
        p = r.get("pair")
        if p is not None and int(p) in by_id and int(p) not in done:
            out.append(by_id[int(p)])
            done.add(int(p))
    return out


# ------------------------------------------------------------------------------------ one run

def _alpha_line(model: Dict[str, Any], config: Dict[str, Any]) -> str:
    a = _num(model.get("alpha"))
    alphas = [float(x) for x in config.get("alphas") or []]
    grid = (" of %d values, %s to %s" % (len(alphas), fmt(min(alphas)), fmt(max(alphas)))) if alphas else ""
    end = model.get("alpha_end") or ""
    s = "Ridge alpha %s (grid%s)" % (fmt(a), grid)
    if end:
        s += ", at the %s end of the grid%s" % (end, (", error %s there" % model["alpha_trend"])
                                                 if model.get("alpha_trend") else "")
    by = {"scheme": "the validation's groups", "rows": "single rows (RidgeCV)"}.get(str(config.get("alpha_by")), "")
    if by:
        s += "; chosen by %s" % by
    return s + "."


def selection_line(config: Dict[str, Any], model: Dict[str, Any], n_in: int) -> str:
    """What the selection did: the method, the features kept, and (D-34) what pruning dropped."""
    sel = config.get("selection") or {}
    method = str(sel.get("method", ""))
    k = len(model.get("features") or [])
    words = {"none": "none (every feature of the pool)", "auto": "auto", "forward": "forward",
             "best": "best subset"}.get(method, method)
    s = "Selection %s: %d of %d features kept" % (words, k, n_in)
    if sel.get("n_features"):
        s += " (asked for %d)" % int(sel["n_features"])
    if sel.get("keep"):
        s += "; always kept: %s" % ", ".join(sel["keep"])
    s += "."
    note = str(model.get("prune_note") or "")
    if note:
        s += " " + note
    elif model.get("k_ranked") and model.get("pruned"):
        s += " Auto chose the top %d by correlation, then dropped %d: %s." % (
            int(model["k_ranked"]), len(model["pruned"]), ", ".join(model["pruned"]))
    return s


def _settings_lines(config: Dict[str, Any], data: Dict[str, Any]) -> List[str]:
    sel = config.get("selection") or {}
    alphas = [float(a) for a in config.get("alphas") or []]
    lines = ["Level: %s" % config.get("level", "STR"),
             "Validation: %s%s" % (", ".join(data.get("schemes") or [config.get("scheme", "")]),
                                   (" (sites: %s)" % config["site_scope"]) if "LOFO" in str(config.get("scheme"))
                                   else ""),
             "Selection: %s%s%s" % (sel.get("method", ""),
                                    (", %d features" % int(sel["n_features"])) if sel.get("n_features") else "",
                                    (", at most %d" % int(sel["max_features"])) if sel.get("max_features") else ""),
             "Auto sizes tried: %s" % ", ".join(str(k) for k in sel.get("k_grid") or []),
             "Pruning after auto (D-34): %s%s" % ("on" if sel.get("prune") else "off",
                                                  (", floor %g %%" % (100 * float(sel["prune_floor"])))
                                                  if sel.get("prune") and sel.get("prune_floor") is not None else ""),
             "Ranking for auto (D-36): %s" % ("redone inside each inner fold" if sel.get("nested_rank")
                                              else "once on all training rows (before D-36)"),
             "Correlated features: one of two with |r| above %s dropped" % fmt(sel.get("corr_prune")),
             "Always kept: %s" % (", ".join(sel.get("keep") or []) or "none"),
             "Main feature: %s" % (config.get("main_feature") or "none"),
             "Alphas: %d values from %s to %s" % (len(alphas), fmt(min(alphas)), fmt(max(alphas))) if alphas
             else "Alphas: none stored",
             "Alpha chosen by: %s" % {"scheme": "the validation's groups", "rows": "single rows (RidgeCV)"}.get(
                 str(config.get("alpha_by")), str(config.get("alpha_by"))),
             "Standardised inputs: %s" % ("yes" if config.get("standardize", True) else "no"),
             "A feature with more than %s %% missing is dropped" % fmt(100 * _num(config.get("max_missing", 0.2))),
             "DIE features: %s" % (data.get("die_features") or "-")]
    lines.append("")
    lines.append("Stored configuration (json):")
    lines.append(json.dumps(config, indent=1, sort_keys=True))
    return lines


def _data_lines(data: Dict[str, Any], tem_name: str, model: Dict[str, Any]) -> List[str]:
    from semlab.data import AlignmentSpec
    from semlab.ui.project import csv_label

    def today(name: Any) -> str:
        # D-49: the record keeps the csv's own name; its display name of today stands beside it
        shown = csv_label(name=name) if name else ""
        return "%s (shown as %s)" % (name, shown) if shown and shown != str(name) else str(name)
    lines = []
    c = data.get("sem_collection")
    if c:
        lines.append("SEM data: the collection %s, %d csv:" % (c.get("name"), len(data.get("sem_members") or [])))
        for m in data.get("sem_members") or []:
            lines.append("   %s   %s   %s%s" % (today(m.get("name")), _size(m.get("size")), _mtime(m.get("mtime")),
                                                ("   (%s / %s)" % (m["lot"], m["wafer"])) if m.get("lot") else ""))
    s = data.get("sem_dataset")
    if s:
        lines.append("SEM data: %s   %s   %s" % (today(s.get("name")), _size(s.get("size")), _mtime(s.get("mtime"))))
        if s.get("path"):
            lines.append("   %s" % s["path"])
    # D-41, D-45: what a wafer was for this run (a record made before W5 says nothing: lot + wafer id then)
    wb = data.get("wafer_by")
    lines.append("A wafer is: %s" % ({"dataset": "each csv (the wafers are named by their csv)",
                                      "ids": "lot + wafer id"}.get(str(wb), "lot + wafer id (recorded before W5)")
                                     if wb else "lot + wafer id (not recorded: before W5)"))
    tem = data.get("tem_dataset") or {}
    lines.append("TEM dataset: %s (id %s)" % (tem_name or "?", tem.get("id")))
    lines.append("Care area: %s (%s)" % (data.get("carearea"), data.get("carearea_mode") or "filter"))
    from semlab.ui.rows import record_lines
    lines.extend(record_lines(data))      # D-44: the Rows line's conditions (contracts 2.5 data["where"])
    al = data.get("alignments") or {}
    if al:
        lines.append("Alignments (by group):")
        for k, v in sorted(al.items()):
            try:
                spec = AlignmentSpec.from_json(v if isinstance(v, str) else json.dumps(v))
                lines.append("   %s: %s  (%s)" % (k, spec.place_label(), spec.label()))
            except Exception:  # noqa: BLE001 - a spec this version cannot read: shown as stored
                lines.append("   %s: %s" % (k, v))
    else:
        lines.append("Alignments: none (one value per die)")
    im = data.get("image_feature_set")
    if isinstance(im, dict) and im:
        from semlab.ui.images_jobs import settings_words
        lines.append("Image features: the set %s (#%s), %d column%s used, one value per site; settings: %s" % (
            im.get("name"), im.get("id"), len(im.get("columns") or []), "" if len(im.get("columns") or []) == 1 else "s",
            settings_words(im.get("config") or {}, im.get("channels") or [])))
    else:
        lines.append("Image features: none")
    pool = data.get("pool") or []
    lines.append("Features offered (%d): %s" % (len(pool), ", ".join(pool)))
    tw = model.get("train_wafers") or data.get("training_wafers") or []
    lines.append("Wafers trained on (%d): %s" % (len(tw), ", ".join(wafer_text(w) for w in tw)))
    ex = data.get("excluded_wafers") or []
    if ex:
        lines.append("Wafers left out: %s" % ", ".join(wafer_text(w) for w in ex))
    dies = model.get("train_dies") or []
    if dies:
        from semlab.ui.project import xy_label
        lines.append("Dies trained on (%d): %s" % (len(dies), ", ".join(
            "%s / %s %s" % (d[0], d[1], xy_label(int(d[2]), int(d[3]))) for d in dies)))
    lines.append("Rows: %s" % data.get("n_rows", ""))
    if data.get("pair") is not None:
        lines.append("Compared with #%s (the other level of the same Compare run)" % data["pair"])
    return lines


def detail_job(ctx: Any, store: Any, ws: Any, exp_id: int) -> Dict[str, Any]:
    """Everything the detail pages of one run show, as plain lists and arrays."""
    from semlab.ui.tabs.model_jobs import group_label, parity_of
    rec = store.get(int(exp_id))
    ex = store.extras(int(exp_id))
    m = rec.metrics or {}
    model = rec.model or {}
    config = rec.config or {}
    data = rec.data or {}
    ci = all(math.isfinite(_num(m.get(k))) for k in ("r2_lo", "r2_hi", "rmse_lo", "rmse_hi"))
    from semlab.ui.words import count
    head = "%s  %s   R2 %s%s   RMSE %s%s   MAE %s   %s in %s" % (
        rec.level, rec.scheme, fmt(m.get("r2"), 3), (" [%s, %s]" % (fmt(m["r2_lo"], 2), fmt(m["r2_hi"], 2))) if ci else "",
        fmt(m.get("rmse")), (" [%s, %s]" % (fmt(m["rmse_lo"]), fmt(m["rmse_hi"]))) if ci else "", fmt(m.get("mae")),
        count(int(_num(m.get("n_rows", 0)) or 0), "row"), count(int(_num(m.get("n_groups", 0)) or 0), "group"))
    lines = [head]
    if rec.cross:
        cm = rec.cross.get("metrics") or {}
        lines.append("At the other level (%s, %s): R2 %s   RMSE %s" % (
            rec.cross.get("level"), "as die means" if rec.cross.get("how") == "aggregate" else "applied to structures",
            fmt(cm.get("r2")), fmt(cm.get("rmse"))))
    if math.isfinite(_num(m.get("rmse_fold_max"))):
        lines.append("Per held-out group: RMSE mean %s, worst %s%s" % (
            fmt(m.get("rmse_fold_mean")), fmt(m.get("rmse_fold_max")),
            (" (%s)" % group_label(ex["worst_group"])) if ex.get("worst_group") else ""))
    try:
        b = store.baselines(int(exp_id))
        # the Model tab's words (model_jobs.summary_lines, W3-ui-tabs-f)
        rows = [(str(r["name"]), r["rmse"]) for r in b.to_dict(orient="records")]
        main = next((nm.split(":", 1)[-1] for nm, _v in rows if nm.startswith("main_feature")), None)
        base = ["%s alone: RMSE %s" % (main, fmt(v)) for nm, v in rows if nm.startswith("main_feature")]
        base += ["best single, %s: RMSE %s" % (nm.split(":", 1)[-1], fmt(v)) for nm, v in rows
                 if nm.startswith("best_single") and nm.split(":", 1)[-1] != main]
        base += ["no feature: RMSE %s" % fmt(v) for nm, v in rows if nm == "mean"]
        if base:
            lines.append("Against: " + ";  ".join(base))
    except Exception:  # noqa: BLE001 - an older run without baselines
        pass
    n_in = int(_num(m.get("n_features_in", len(data.get("pool") or []))) or 0)
    lines.append(selection_line(config, model, n_in))
    lines.append(_alpha_line(model, config))
    lines.append("Duration %.1f s; saved %s." % (rec.duration_s, _when(rec.created_at)))
    v = rec.versions or {}
    lines.append("Versions: " + ", ".join("%s %s" % (k, v[k]) for k in sorted(v) if v[k]))
    from semlab.ui.tabs.model_jobs import dropped_words, readable_keys
    warn = [readable_keys(w) for w in ex.get("warnings") or []]
    if ex.get("dropped_features"):
        warn += dropped_words(ex["dropped_features"])
    # the features of the final model selected in under half the folds (D-34's warning), from the record
    weak = [str(f["feature"]) for f in rec.features or []
            if f.get("in_final") and _num(f.get("frequency")) < 0.5]
    if weak and not any("half" in w for w in warn):
        warn.append("Selected in under half of the folds, kept in the final model: %s" % ", ".join(weak))
    tem_name = ""
    try:
        t = ws.tem_datasets() if ws is not None else None
        tid = (data.get("tem_dataset") or {}).get("id")
        if t is not None and tid is not None:
            hit = t.loc[t["id"].astype(int) == int(tid)]
            tem_name = str(hit["name"].iloc[0]) if len(hit) else ""
    except Exception:  # noqa: BLE001 - shown without its name
        tem_name = ""
    pred = store.predictions(int(exp_id))
    parity = parity_of(pred)
    from semlab.ui.tabs.model_jobs import run_dies
    radius = run_dies(pred)          # W7: the Radius page (its WAFERRADIUS stored since W7)
    sel_rows = []
    for f in rec.features or []:
        # walk5: the final model's coefficient in the feature's own units (the formula's) and per one
        # standard deviation of the feature (the bars'), named apart; then the folds' mean and sd
        sel_rows.append([str(f.get("feature")), "yes" if f.get("in_final") else "",
                         100.0 * _num(f.get("frequency")), _num(f.get("rank_mean")), _num(f.get("coef")),
                         _num(f.get("coef_std")), _num(f.get("coef_mean")),
                         _num(f.get("coef_sd")), 100.0 * _num(f.get("sign_agreement"))])
    feats = [str(f) for f in model.get("features") or []]
    cstd = [float(x) for x in model.get("coef_std") or []]
    craw = [float(x) for x in model.get("coef") or []]
    freq = {str(f.get("feature")): _num(f.get("frequency")) for f in rec.features or []}
    from semlab.ui.tabs.model_jobs import fold_table_last_selected
    folds = fold_table_last_selected(store.folds(int(exp_id)))
    fold_rows = [list(r) for r in folds.itertuples(index=False)] if len(folds) else []
    return {"id": rec.id, "name": rec.name, "scheme": rec.scheme, "level": rec.level, "created_at": rec.created_at,
            "summary": lines, "warnings": warn, "parity": parity, "radius": radius, "metrics": dict(m),
            "selection": sel_rows, "bars": {"labels": feats, "values": cstd, "coef": craw,
                                            "secondary": [freq.get(f, float("nan")) for f in feats]},
            "selection_line": selection_line(config, model, n_in),
            "fold_columns": [str(c) for c in folds.columns], "fold_rows": fold_rows,
            "settings": _settings_lines(config, data), "data": _data_lines(data, tem_name, model),
            "notes": rec.notes, "tags": list(rec.tags), "config": config, "pool": list(data.get("pool") or []),
            "features": feats, "coef": [float(x) for x in model.get("coef") or []],
            # D-36 (E-194): (line, action) when the model does not beat one feature alone, else None
            "reference": _reference(ex.get("reference_check")), "reference_check": ex.get("reference_check")}


def _reference(rc: Any) -> Any:
    from semlab.ui.tabs.model_jobs import reference_words
    return reference_words(rc if isinstance(rc, dict) else None)


# ------------------------------------------------------------------------------------ compare

class Differs(str):
    """A cell of a Compare row whose values differ between the runs (drawn amber)."""


COMPARE_ROWS = [("R2", "metric", "r2", 3), ("RMSE", "metric", "rmse", 3), ("MAE", "metric", "mae", 3),
                ("Cross-level R2", "cross", "r2", 3), ("Cross-level RMSE", "cross", "rmse", 3),
                ("Main feature alone RMSE", "metric", "main_feature_rmse", 3),
                ("Rows", "metric", "n_rows", 6), ("Groups", "metric", "n_groups", 6),
                ("Features offered", "metric", "n_features_in", 6)]


def compare_job(ctx: Any, store: Any, ids: Sequence[int]) -> Dict[str, Any]:
    """Compare (ui.md 8): one column per run, one row per metric and setting, differences marked; the
    parity plots overlaid (one colour per run); the selected features side by side."""
    import numpy as np
    from semlab.ui.tabs.model_jobs import parity_of
    recs = [store.get(int(i)) for i in ids]
    heads = ["#%d %s" % (r.id, r.name) for r in recs]
    rows = []

    def add(label: str, values: List[str]) -> None:
        same = len(set(values)) <= 1
        rows.append([label] + [v if same else Differs(v) for v in values])

    add("Level", [r.level for r in recs])
    add("Validation", [r.scheme for r in recs])
    for label, where, key, nd in COMPARE_ROWS:
        vals = []
        for r in recs:
            src = (r.cross or {}).get("metrics", {}) if where == "cross" else (r.metrics or {})
            vals.append(fmt(src.get(key), nd))
        if any(vals):
            add(label, vals)
    add("Features kept", [str(len((r.model or {}).get("features") or [])) for r in recs])
    add("Selection", [str((r.config.get("selection") or {}).get("method", "")) for r in recs])
    add("Alpha", [fmt((r.model or {}).get("alpha")) for r in recs])
    add("Alpha chosen by", [str(r.config.get("alpha_by", "")) for r in recs])
    add("Main feature", [str(r.config.get("main_feature") or "") for r in recs])
    add("SEM data", [", ".join(_sem_names(r.data or {})[:1]) for r in recs])
    add("Care area", [str((r.data or {}).get("carearea")) for r in recs])
    add("Wafers trained on", [str(len((r.model or {}).get("train_wafers") or [])) for r in recs])
    add("Dies trained on", [str(len((r.model or {}).get("train_dies") or [])) for r in recs])
    add("Duration (s)", ["%.1f" % r.duration_s for r in recs])
    ys, yps, groups, labels = [], [], [], []
    for r, h in zip(recs, heads):
        p = parity_of(store.predictions(int(r.id)))
        ys.append(p["y"])
        yps.append(p["y_pred"])
        groups += [h] * p["n"]
        labels += ["%s  %s" % (h, s) for s in p["labels"]]
    feats = []
    for r in recs:
        for f in (r.model or {}).get("features") or []:
            if f not in feats:
                feats.append(str(f))
    frows = []
    for f in feats:
        vals = []
        for r in recs:
            mf = [str(x) for x in (r.model or {}).get("features") or []]
            vals.append(fmt((r.model or {}).get("coef_std", [])[mf.index(f)], 4) if f in mf else "")
        # a feature some runs kept and others did not: its name is marked
        frows.append([Differs(f) if ("" in vals and any(vals)) else f] + vals)
    return {"ids": [int(r.id) for r in recs], "heads": heads, "rows": rows,
            "parity": {"y": np.concatenate(ys) if ys else np.zeros(0), "y_pred": np.concatenate(yps) if yps else np.zeros(0),
                       "groups": groups, "labels": labels, "n": len(groups)},
            "features": frows}


# ------------------------------------------------------------------------------------ changes

def update_job(ctx: Any, store: Any, exp_id: int, notes: Optional[str], tags: Optional[Sequence[str]]) -> Dict[str, Any]:
    store.update(int(exp_id), notes=notes, tags=tags)
    return {"id": int(exp_id), "notes": notes, "tags": list(tags) if tags is not None else None}


def parse_tags(text: str) -> List[str]:
    out = []
    for t in re.split(r"[,;]", str(text or "")):
        t = t.strip()
        if t and t not in out:
            out.append(t)
    return out


def _safe(name: str) -> str:
    s = re.sub(r"[^A-Za-z0-9._-]+", "_", str(name)).strip("_")
    return s[:60] or "run"


def finite_json(o: Any) -> Any:
    """A copy of `o` that strict JSON can hold: NaN and the infinities become None, numpy scalars and
    arrays plain numbers and lists, tuples lists, other objects their text."""
    import math
    if o is None or isinstance(o, (bool, str)):
        return o
    if isinstance(o, int):
        return o
    if isinstance(o, float):
        return o if math.isfinite(o) else None
    if isinstance(o, dict):
        return {str(k): finite_json(v) for k, v in o.items()}
    if isinstance(o, (list, tuple, set)):
        return [finite_json(v) for v in o]
    if hasattr(o, "tolist"):                 # numpy array or scalar
        return finite_json(o.tolist())
    if hasattr(o, "item"):
        return finite_json(o.item())
    return str(o)


def export_job(ctx: Any, store: Any, ids: Sequence[int], folder: str) -> List[str]:
    """Export (ui.md 8): one JSON per run (the whole record, its warnings and fold table) and its
    predictions csv, into `folder`; progress per run, cancellable between runs."""
    os.makedirs(folder, exist_ok=True)
    paths = []
    n = len(ids)
    for k, i in enumerate(ids):
        ctx.check()
        ctx.progress(float(k) / max(1, n), "exporting #%d (%d of %d)" % (int(i), k + 1, n))
        rec = store.get(int(i))
        ex = store.extras(int(i))
        base = "experiment_%d_%s" % (rec.id, _safe(rec.name))
        d = {"id": rec.id, "name": rec.name, "created_at": rec.created_at, "scheme": rec.scheme, "level": rec.level,
             "metrics": rec.metrics, "config": rec.config, "data": rec.data, "features": rec.features,
             "model": rec.model, "versions": rec.versions, "notes": rec.notes, "tags": rec.tags,
             "duration_s": rec.duration_s, "cross": rec.cross, "warnings": ex.get("warnings"),
             "dropped_features": ex.get("dropped_features"), "worst_group": ex.get("worst_group"),
             "predictions_csv": base + "_predictions.csv"}
        p = os.path.join(folder, base + ".json")
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            # walk5: strict JSON: every non-finite number is null, wherever it sits (allow_nan=False
            # raises if one were missed rather than writing a bare NaN)
            json.dump(finite_json(d), fh, indent=1, allow_nan=False)
        os.replace(tmp, p)
        paths.append(p)
        c = os.path.join(folder, base + "_predictions.csv")
        store.predictions(int(i)).to_csv(c + ".tmp", index=False, encoding="utf-8", float_format="%.17g")
        os.replace(c + ".tmp", c)
        paths.append(c)
    ctx.progress(1.0, "exported %d run%s" % (n, "" if n == 1 else "s"))
    return paths


def delete_job(ctx: Any, store: Any, ids: Sequence[int]) -> Dict[str, Any]:
    """Delete runs; a registered model's version keeps its model (contracts 2.6, ExperimentStore.delete). Returns {"ids":
    the deleted, "effects": the words of what happened to each group a run was in (`store.delete`'s GroupEffect)}."""
    done = []
    effects = []
    for i in ids:
        ctx.check()
        eff = store.delete(int(i))
        done.append(int(i))
        if eff is not None:
            effects.append(str(eff.words))
    return {"ids": done, "effects": effects}


def settings_job(ctx: Any, store: Any, ws: Any, exp_id: int) -> Dict[str, Any]:
    """What "Load settings into Model" restores: the context (SEM data, TEM dataset, care area), the
    Model tab's setup and pool, and what cannot be restored, named (a csv no longer registered...)."""
    from semlab.ui.project import collection_key
    rec = store.get(int(exp_id))
    cfg, data = rec.config or {}, rec.data or {}
    missing = []
    context = {}    # type: Dict[str, Any]
    sems = ws.sem_datasets()
    sem_ids = set(int(i) for i in sems["id"]) if len(sems) else set()
    c = data.get("sem_collection")
    s = data.get("sem_dataset")
    if c:
        cols = ws.sem_collections()          # All SEM csv (id 0) among them
        cids = set(int(i) for i in cols["id"]) if len(cols) else set()
        if int(c["id"]) in cids:
            context["sem_dataset"] = collection_key(int(c["id"]))
        else:
            missing.append("the SEM collection %s is no longer in the project" % c.get("name"))
        gone = [m.get("name") for m in data.get("sem_members") or [] if int(m.get("id", -1)) not in sem_ids]
        if gone:
            missing.append("csv no longer registered: %s" % ", ".join(str(g) for g in gone))
    elif s:
        if int(s["id"]) in sem_ids:
            context["sem_dataset"] = int(s["id"])
        else:
            missing.append("the csv %s is no longer registered" % s.get("name"))
    tid = (data.get("tem_dataset") or {}).get("id")
    if tid is not None:
        t = ws.tem_datasets()
        if len(t) and int(tid) in set(int(i) for i in t["id"]):
            context["tem_dataset"] = int(tid)
        else:
            missing.append("the TEM dataset (id %s) was deleted" % tid)
    if data.get("carearea") is not None:
        context["carearea"] = data.get("carearea")
    sel = cfg.get("selection") or {}
    level = "Compare" if data.get("pair") is not None else str(cfg.get("level") or "STR")
    setup = {"level": level, "schemes": list(data.get("schemes") or [str(rec.scheme).split(" ")[-1]]),
             "site_scope": str(cfg.get("site_scope") or "wafer"), "method": str(sel.get("method") or "auto"),
             "n_features": sel.get("n_features"), "alphas": [float(a) for a in cfg.get("alphas") or []],
             "alpha_by": str(cfg.get("alpha_by") or "scheme"), "keep_main": bool(sel.get("keep")),
             "prune": bool(sel.get("prune", False)),      # D-34: stored before it, auto did not prune
             # D-36 (E-195): stored before it, auto ranked once on all training rows
             "nested_rank": bool(sel.get("nested_rank", False)),
             "die_features": str(data.get("die_features") or "all")}
    # ui.md 7: the image feature set the run used: restored when it is still saved, else named as gone
    image_set = None
    im = data.get("image_feature_set")
    if isinstance(im, dict) and im.get("id") is not None:
        sets = store.image_feature_sets()
        if len(sets) and int(im["id"]) in set(int(i) for i in sets["id"]):
            image_set = {"id": int(im["id"]), "name": str(im.get("name") or "")}
        else:
            missing.append("the image feature set %s (#%s) was deleted" % (im.get("name"), im.get("id")))
    from semlab.ui.rows import clean_where
    return {"exp_id": rec.id, "name": rec.name, "context": context, "setup": setup, "image_set": image_set,
            "where": clean_where(data.get("where")),      # D-44: the Rows line (a record without it: every row)
            "pool": [str(f) for f in data.get("pool") or []], "missing": missing,
            "excluded_wafers": [wafer_text(w) for w in data.get("excluded_wafers") or []]}
