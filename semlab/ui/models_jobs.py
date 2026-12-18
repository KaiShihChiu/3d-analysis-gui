"""The thread jobs of the Models tab and of "Register model..." (ui.md 8b, D-26, contracts 2.6).

A registered model is the run the user chose to keep, under a name, with versions (`semlab.ml.ModelRegistry`,
same database and root as the experiment store). Every function here runs in a thread job and returns
plain data (no Tk object crosses, R-24's sibling rule); semlab.ml / pandas are imported inside the
functions (tests/ui/test_layering.py).
"""
import os
import threading
from typing import Any, Dict, List, Optional

STYLE_LABELS = [("text", "Text"), ("excel", "Excel"), ("python", "Python"), ("standardised", "Standardised")]
STAGE_WORDS = {"in_use": "in use", "candidate": "candidate", "archived": "archived"}
EMPTY = "No model is registered yet. Select a run in Experiments and choose Register model."

_REGISTRIES = {}    # type: Dict[str, Any]
_LOCK = threading.Lock()


def registry_of(ws: Any) -> Any:
    """The ModelRegistry of a workspace (one per database; its connections are per thread)."""
    from semlab.ml import ModelRegistry
    key = os.path.normcase(os.path.abspath(ws.db_path))
    with _LOCK:
        reg = _REGISTRIES.get(key)
        if reg is None:
            reg = _REGISTRIES[key] = ModelRegistry(ws.db_path, ws.root)
        return reg


def _num(v: Any) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return float("nan")


def _int_or_none(v: Any) -> Optional[int]:
    try:
        if v is None or v != v:
            return None
        return int(v)
    except (TypeError, ValueError):
        return None


def version_text(name: str, version: Any) -> str:
    return "%s v%d" % (name, int(version))


# ------------------------------------------------------------------------------------ lists

def list_models(ctx: Any, ws: Any) -> List[Dict[str, Any]]:
    """One dict per registered model: name, shown (the version in use, else the latest), stage, level,
    rmse, carearea, n_versions, in_use, latest."""
    reg = registry_of(ws)
    df = reg.models()
    out = []
    for r in df.to_dict(orient="records"):
        in_use = _int_or_none(r.get("in_use"))
        shown = in_use if in_use is not None else int(r["latest"])
        out.append({"name": str(r["name"]), "n_versions": int(r["n_versions"]), "in_use": in_use,
                    "latest": int(r["latest"]), "shown": shown, "stage": "in_use" if in_use is not None else
                    _stage_of(reg, str(r["name"]), shown), "level": str(r.get("level") or "STR"),
                    "rmse": _num(r.get("rmse")), "carearea": str(r.get("carearea") or ""),
                    "updated_at": str(r.get("updated_at") or "")})
    return out


def _stage_of(reg: Any, name: str, version: int) -> str:
    try:
        return str(reg.get(name, version).stage)
    except Exception:  # noqa: BLE001 - deleted in between
        return ""


def experiment_models(ctx: Any, ws: Any) -> Dict[int, str]:
    """{experiment id: "cd_top v3"} for the Experiments table's Model column (ui.md 8b)."""
    reg = registry_of(ws)
    out = {}    # type: Dict[int, str]
    for name in reg.models()["name"]:
        for r in reg.versions(str(name)).to_dict(orient="records"):
            e = _int_or_none(r.get("experiment_id"))
            if e is not None:
                out[e] = version_text(str(name), r["version"]) if e not in out else out[e] + ", " + \
                    version_text(str(name), r["version"])
    return out


def model_names(ctx: Any, ws: Any) -> List[Dict[str, Any]]:
    """The registered names with their latest version, for the Register dialog's "New version of"."""
    return [{"name": m["name"], "latest": m["latest"]} for m in list_models(ctx, ws)]


# ------------------------------------------------------------------------------------ one model

def read_model(ctx: Any, ws: Any, name: str, version: Optional[int]) -> Dict[str, Any]:
    """What the Models tab shows of one version: its facts, the versions of its name (newest first),
    the coefficient table and its summary line. `version` None: the one in use, else the latest."""
    from semlab.ml import coefficient_table
    from semlab.ml import FinalModel
    reg = registry_of(ws)
    v = reg.get(name, version)
    model = FinalModel.from_dict(v.model)
    vs = reg.versions(name)
    versions = []
    for r in vs.to_dict(orient="records")[::-1]:
        versions.append({"version": int(r["version"]), "stage": str(r["stage"]), "created_at": str(r["created_at"]),
                         "experiment_id": _int_or_none(r.get("experiment_id")), "level": str(r["level"]),
                         "scheme": str(r["scheme"]), "n_features": int(r["n_features"]),
                         "n_wafers": int(r["n_wafers"]), "n_dies": int(r["n_dies"]), "r2": _num(r["r2"]),
                         "rmse": _num(r["rmse"]), "note": str(r.get("note") or ""), "alpha": _num(r.get("alpha"))})
    coef = coefficient_table(model)
    rows = [[str(r["feature"]), _num(r["coefficient"]), _num(r["coefficient_standardised"]), _num(r["impute"]),
             _num(r["train_min"]), _num(r["train_max"])] for r in coef.to_dict(orient="records")]
    rmse = _num(v.metrics.get("rmse"))
    n_w, n_d = len(model.train_wafers or []), len(model.train_dies or [])
    alpha = _num(getattr(model, "alpha", float("nan")))
    summary = "%s level, ridge alpha %s, %d feature%s. %s RMSE %s (%d wafer%s, %d die%s). A missing feature is " \
              "replaced by its training median." % (
                  v.level, ("%.3g" % alpha) if alpha == alpha else "unknown", len(model.features),
                  "" if len(model.features) == 1 else "s", v.scheme or "Validation",
                  ("%.3g" % rmse) if rmse == rmse else "-", n_w, "" if n_w == 1 else "s", n_d, "" if n_d == 1 else "s")
    if v.carearea:
        summary += " Valid for care area %s only." % v.carearea
    from semlab.ui.rows import clean_where, where_text
    w = clean_where((v.data or {}).get("where"))
    if w:            # D-44: a model trained on the rows a condition kept says which
        summary += " Trained on the rows where %s." % where_text(w).replace("; ", " and ")
    return {"name": v.name, "version": int(v.version), "stage": v.stage, "level": v.level, "scheme": v.scheme,
            "created_at": v.created_at, "experiment_id": v.experiment_id, "note": v.note, "carearea": v.carearea,
            "metrics": dict((k, _num(x)) for k, x in (v.metrics or {}).items() if not isinstance(x, (dict, list))),
            "features": list(model.features), "versions": versions, "coefficients": rows, "summary": summary,
            "kind": str(getattr(model, "kind", "ridge") or "ridge")}


def plain_formula(full: str) -> str:
    """The formula without its comment lines: what Copy formula puts on the clipboard."""
    return "\n".join(ln for ln in str(full).splitlines() if not ln.lstrip().startswith("#")).strip("\n")


def _split_terms(expr: str) -> List[str]:
    """The terms of a formula's right side: split before each " + " / " - " outside brackets (the
    standardised style's "(x - mean)" stays whole)."""
    out, depth, start, i = [], 0, 0, 0
    while i < len(expr):
        ch = expr[i]
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        elif depth == 0 and expr.startswith((" + ", " - "), i) and i > start:
            out.append(expr[start:i].strip())
            start = i + 1
        i += 1
    out.append(expr[start:].strip())
    return [t for t in out if t]


def layout_formula(plain: str, style: str, per_line: bool) -> str:
    """The formula on one line (the default: it pastes into one cell) or one term per line (W3-ui-
    experiments: the switch beside "full precision"); the box and the copy change together. Only spaces
    and line breaks change, so `evaluate_formula` reads both the same."""
    text = " ".join(ln.strip() for ln in str(plain).splitlines() if ln.strip())
    py = style == "python"
    if py and text.endswith(")") and "= (" in text:
        lhs, rest = text.split("= (", 1)
        text = lhs + "= " + rest[:-1].strip()
    if not per_line:
        return text
    if style == "excel":
        lhs, rhs = "=", text[1:] if text.startswith("=") else text
    elif " = " in text:
        lhs, rhs = text.split(" = ", 1)
        lhs += " ="
    else:
        return text
    terms = _split_terms(rhs)
    if len(terms) <= 1:
        return text
    pad = "    "
    body = "\n".join([pad + terms[0]] + [pad + t for t in terms[1:]])
    if py:
        return "%s (\n%s\n)" % (lhs, body)
    if style == "excel":
        return "=" + terms[0] + "".join("\n" + pad + t for t in terms[1:])
    return "%s %s%s" % (lhs, terms[0], "".join("\n" + pad + t for t in terms[1:]))


def csv_names(source: List[str], name_map: Any, features: List[str]) -> Dict[str, str]:
    """{model feature: the csv's own column name} for the features the project's name map renamed in a
    csv with these source columns (ui.md 8b "Names as in [csv]")."""
    from semlab.data.semcsv import rename_features
    try:
        renamed = rename_features([str(c) for c in source], name_map)
    except Exception:  # noqa: BLE001 - two columns on one name: this csv cannot be named
        return {}
    want = set(str(f) for f in features)
    return {new: src for src, new in renamed.items() if new != src and new in want}


def csv_names_job(ctx: Any, ws: Any, features: List[str]) -> List[Dict[str, Any]]:
    """The SEM csv of the project whose own column names differ from the model's feature names:
    [{"id", "name", "names": {feature: csv name}}] (empty when the name map renamed nothing)."""
    from semlab.data.semcsv import sniff_csv
    nm = ws.name_map()
    if nm.is_empty():
        return []
    out = []
    for r in ws.sem_datasets().to_dict(orient="records"):
        ctx.check()
        try:
            sn = sniff_csv(str(r["path"]), n_rows=5)
            source = list(sn.roles.features) if sn.roles is not None else []
        except Exception:  # noqa: BLE001 - a file gone or unreadable is not offered
            continue
        names = csv_names(source, nm, features)
        if names:
            out.append({"id": int(r["id"]), "name": str(r["name"]), "names": names})
    return out


def formula_job(ctx: Any, ws: Any, name: str, version: int, style: str, digits: Optional[int],
                per_line: bool = False, names: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """{"full": with the comment lines, "plain": without, "error": ""}; a model that is not linear gives
    the reason in "error" (the page greys with it, ui.md 8b). `per_line`: one term per line (else one
    line); `names`: {feature: the csv's own name} ("Names as in [csv]")."""
    from semlab.ml import MlError
    try:
        full = registry_of(ws).formula(name, version, style=style, digits=digits, names=names or None)
    except MlError as exc:
        return {"full": "", "plain": "", "error": str(exc), "style": style, "digits": digits, "per_line": per_line}
    plain = layout_formula(plain_formula(full), style, per_line)
    notes = [ln for ln in str(full).splitlines() if ln.lstrip().startswith("#")]
    return {"full": "\n".join(notes + [plain]), "plain": plain, "error": "", "style": style, "digits": digits,
            "per_line": per_line, "names": dict(names or {})}


def history_job(ctx: Any, ws: Any, name: Optional[str]) -> List[Dict[str, Any]]:
    """The append-only history, newest first; name None: the project's whole history."""
    df = registry_of(ws).history(name)
    return [{"at": str(r["at"]), "name": str(r["name"]), "version": _int_or_none(r["version"]),
             "event": str(r["event"]), "detail": str(r["detail"] or ""),
             "experiment_id": _int_or_none(r["experiment_id"])} for r in df.to_dict(orient="records")]


def diff_job(ctx: Any, ws: Any, name: str, version: int, against: Optional[int]) -> Dict[str, Any]:
    """ModelRegistry.diff as plain data: the lines of the comparison and its tables."""
    d = registry_of(ws).diff(name, int(version), against)
    coefs = [[str(r["feature"]), _num(r["before"]), _num(r["after"]), _num(r["change"])]
             for r in d["coefficients"].to_dict(orient="records")]
    metrics = [[str(r["metric"]), _num(r["before"]), _num(r["after"])] for r in d["metrics"].to_dict(orient="records")]
    lines = ["v%d against v%d" % (d["version"], d["against"])]
    lines.append("Features added: %s; removed: %s" % (", ".join(d["features_added"]) or "none",
                                                     ", ".join(d["features_removed"]) or "none"))
    wa = ", ".join("/".join(map(str, w)) for w in d["wafers_added"]) or "none"
    wr = ", ".join("/".join(map(str, w)) for w in d["wafers_removed"]) or "none"
    lines.append("Wafers added: %s; removed: %s; dies %d -> %d" % (wa, wr, d["n_dies"][0], d["n_dies"][1]))
    lines.append("Intercept %.6g -> %.6g; alpha %.3g -> %.3g" % (d["intercept"][0], d["intercept"][1],
                                                                 d["alpha"][0], d["alpha"][1]))
    for k in ("level", "scheme", "carearea", "main_feature", "alpha_by"):
        if k in d:
            lines.append("%s: %s -> %s" % (k.replace("_", " ").capitalize(), d[k][0], d[k][1]))
    return {"version": int(d["version"]), "against": int(d["against"]), "lines": lines, "coefficients": coefs,
            "metrics": metrics}


# ------------------------------------------------------------------------------------ changes

def register_job(ctx: Any, ws: Any, exp_id: int, name: str, note: str, in_use: bool) -> Dict[str, Any]:
    reg = registry_of(ws)
    v = reg.register(int(exp_id), name, note=note or "", stage="in_use" if in_use else "candidate")
    _register_uses(ws, reg, v.name, int(v.version))
    return {"name": v.name, "version": int(v.version), "stage": v.stage, "exp_id": int(exp_id)}


def _register_uses(ws: Any, reg: Any, name: str, version: Optional[int]) -> None:
    """W11-ui-recipe C: the digests of a registered model's image features are in use: the recipe with that digest is not
    deleted while the model stays (`image_uses` gives what to hand to the store)."""
    for used_by, digest, ca in reg.image_uses(name, version):
        ws.register_digest_use(digest, used_by, ca)


def _unregister_uses(ws: Any, reg: Any, name: str, version: Optional[int]) -> None:
    for used_by, digest, _ca in reg.image_uses(name, version):
        ws.unregister_digest_use(digest, used_by)


def stage_job(ctx: Any, ws: Any, name: str, version: int, stage: str) -> Dict[str, Any]:
    registry_of(ws).set_stage(name, int(version), stage)
    return {"name": name, "version": int(version), "stage": stage}


def rename_job(ctx: Any, ws: Any, name: str, new_name: str) -> str:
    reg = registry_of(ws)
    _unregister_uses(ws, reg, name, None)            # the registrations are by "<name> v<version>"
    try:
        reg.rename(name, new_name)
    except Exception:
        _register_uses(ws, reg, name, None)
        raise
    _register_uses(ws, reg, str(new_name).strip(), None)
    return str(new_name).strip()


def delete_job(ctx: Any, ws: Any, name: str, version: Optional[int]) -> str:
    reg = registry_of(ws)
    _unregister_uses(ws, reg, name, version)
    try:
        reg.delete(name, version)
    except Exception:
        _register_uses(ws, reg, name, version)
        raise
    return name


def note_job(ctx: Any, ws: Any, name: str, version: int, note: str) -> str:
    registry_of(ws).update(name, int(version), note=note)
    return note


def export_job(ctx: Any, ws: Any, name: str, version: int, folder: Optional[str]) -> List[str]:
    return list(registry_of(ws).export(name, int(version), folder))


def coefficients_csv_job(ctx: Any, ws: Any, name: str, version: int, path: str) -> str:
    """Save csv of the Coefficients page: coefficient_table, every number in full."""
    from semlab.ml import FinalModel, coefficient_table
    tab = coefficient_table(FinalModel.from_dict(registry_of(ws).get(name, int(version)).model))
    tmp = path + ".tmp"
    tab.to_csv(tmp, index=False, encoding="utf-8", float_format="%.17g")
    os.replace(tmp, path)
    return path


def coefficients_tsv(rows: List[List[Any]]) -> str:
    """Copy table: tab-separated with the header, every number in full (repr), for a spreadsheet."""
    head = ["feature", "coefficient", "coefficient_standardised", "impute", "train_min", "train_max"]
    out = ["\t".join(head)]
    for r in rows:
        out.append("\t".join([str(r[0])] + ["" if x != x else repr(float(x)) for x in r[1:]]))
    return "\n".join(out) + "\n"


# ------------------------------------------------------------------------------------ Check and Predict

def _sem_key(data: Dict[str, Any]) -> Optional[int]:
    from semlab.ui.project import collection_key
    c = data.get("sem_collection") or {}
    if c.get("id") is not None:
        return collection_key(int(c["id"]))
    s = data.get("sem_dataset") or {}
    return int(s["id"]) if s.get("id") is not None else None


def check_job(ctx: Any, ws: Any, tables: Any, tem_cache: Any, name: str, version: int, text: str) -> Dict[str, Any]:
    """Check (ui.md 8b): the copied text applied to the training table with `evaluate_formula`, against the
    model's own prediction on the same rows. The training table is rebuilt from what the version was fed
    (its SEM data, care area, TEM dataset and the alignments resolved now), on the training dies; rows with
    a missing feature are left out (the formula does not impute). Returns the largest difference."""
    import numpy as np
    from semlab.data import build_die_table, build_predict_table
    from semlab.ml import FinalModel, MlError, evaluate_formula, predict
    from semlab.ui.project import prepare_training, resolved_alignments
    v = registry_of(ws).get(name, int(version))
    model = FinalModel.from_dict(v.model)
    data = dict(v.data or {})
    key = _sem_key(data)
    tem_id = (data.get("tem_dataset") or {}).get("id")
    if key is None or tem_id is None:
        return {"error": "The version does not say which SEM data and TEM dataset it was trained on.", "n": 0}
    ctx.progress(0.1, "Loading the training data")
    try:
        # the training dies all have TEM: a collection is read on the TEM dataset's dies only, the Model
        # tab's table (contracts 1.8: the same rows, value for value), not every member stacked
        prep = prepare_training(ctx, ws, tables, tem_cache, key, data.get("carearea"), tem_id,
                                where=data.get("where"))      # D-44: the rows the model was trained on
    except Exception as exc:  # noqa: BLE001 - the csv may be gone
        return {"error": "The training data cannot be loaded: %s" % exc, "n": 0}
    missing = [f for f in model.features if f not in prep.features]
    if missing:
        return {"error": "The training data no longer has %s." % ", ".join(missing), "n": 0}
    tem = tem_cache.get(ws, int(tem_id), key)
    resolved, _pair, overrides = resolved_alignments(ws, prep, int(tem_id))
    aligns = {k: r.spec for k, r in resolved.items()}
    ctx.check()
    ctx.progress(0.4, "Building the training table")
    from semlab.ui.tabs.model_jobs import facts_kw
    fk = facts_kw(prep)      # E-279: the collection's facts the dies-with-TEM table was read with
    if v.level == "DIE":
        df = build_die_table(prep.df, list(prep.features), tem, die_features=str(data.get("die_features") or "all"),
                             alignments=aligns, wafer_alignments=overrides, **fk).df
    else:
        df = build_predict_table(prep.df, list(prep.features), aligns, overrides, positions="series", tem=tem,
                                 **fk).df
    dies = set((str(a), str(b), int(c), int(d)) for a, b, c, d in (model.train_dies or []))
    if dies and len(df):
        keys = list(zip(df["LOTID"].astype(str), df["WAFERID"].astype(str), df["XINDEX"].astype(int),
                        df["YINDEX"].astype(int)))
        df = df.loc[np.array([k in dies for k in keys], dtype=bool)]
    if "TEM" in df.columns:
        df = df.loc[np.isfinite(df["TEM"].to_numpy(dtype=float))]
    X = np.column_stack([df[f].to_numpy(dtype=float) for f in model.features]) if model.features else \
        np.zeros((len(df), 0))
    full = np.all(np.isfinite(X), axis=1) if len(df) else np.zeros(0, dtype=bool)
    df = df.loc[full]
    if not len(df):
        return {"error": "No training row without a missing feature was found to check against.", "n": 0}
    ctx.progress(0.8, "Applying the formula")
    try:
        got = evaluate_formula(text, df)
    except MlError as exc:
        return {"error": "The copied text cannot be read as a formula: %s" % exc, "n": int(len(df))}
    own = predict(model, df)
    diff = np.abs(np.asarray(got, dtype=float) - np.asarray(own, dtype=float))
    worst = float(np.nanmax(diff)) if diff.size else float("nan")
    return {"error": "", "n": int(len(df)), "max_diff": worst, "n_dies": int(len(df[["LOTID", "WAFERID", "XINDEX",
                                                                                    "YINDEX"]].drop_duplicates()))}


def check_text(c: Dict[str, Any]) -> str:
    """"Check: the largest difference from the model's own prediction is 3.6e-15 (384 training rows)."""
    if c.get("error"):
        return "Check: " + c["error"]
    d = c["max_diff"]
    word = "0" if d == 0 else "%.2g" % d
    return "Check: the largest difference from the model's own prediction is %s (%d training rows, %d dies)." % (
        word, c["n"], c["n_dies"])


def version_model_info(ctx: Any, ws: Any, name: str, version: Optional[int]) -> Dict[str, Any]:
    """What the Predict page needs (predict_jobs.model_info's keys) of a registered version."""
    v = registry_of(ws).get(name, version)
    data = dict(v.data or {})
    tem = data.get("tem_dataset") or {}
    model = dict(v.model or {})
    sem = data.get("sem_collection") or data.get("sem_dataset") or {}
    label = version_text(v.name, v.version)
    return {"exp_id": v.experiment_id, "name": label, "model_label": label,
            "level": str(model.get("level") or v.level or "STR"), "model": model, "carearea": data.get("carearea"),
            "tem_id": tem.get("id"), "die_features": str(data.get("die_features") or "all"),
            "trained_on": str(sem.get("name", "")), "features": list(model.get("features") or []),
            "scheme": str(v.scheme), "rmse": _num((v.metrics or {}).get("rmse")),
            "train_wafers": [tuple(w) for w in model.get("train_wafers") or []],
            "n_train_dies": len(model.get("train_dies") or []),
            "wafer_by": data.get("wafer_by"),     # D-41, D-45: the experiment's (None before W5)
            "where": data.get("where")}           # D-44: the Rows line's conditions (Predict does not apply them)
