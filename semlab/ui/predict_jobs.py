"""The thread jobs of the Predict page (ui.md 8 "Predict", decisions D-12, D-25, D-28).

A trained model is applied to SEM data of the project: the wafers it was trained on and the ones it
never saw. `predict_job` returns plain data and the inference output frame (no Tk object crosses);
`save_output_job` writes it. Nothing here imports tkinter; semlab.data / semlab.ml / numpy / pandas are
imported inside the functions (tests/ui/test_layering.py).
"""
from typing import Any, Dict, List, Optional, Sequence, Tuple

DIE_KEYS = ["LOTID", "WAFERID", "XINDEX", "YINDEX"]
OUTSIDE_AMBER = 0.05             # a wafer with more feature values outside the trained range is amber
SEEN_WORDS = {"train": "training die", "wafer": "other die of a training wafer", "new": "unseen wafer",
              "unknown": "not known (the model does not know its training dies)"}


class Refused(Exception):
    """The model cannot be applied to this target; `fix` names the tab that fixes it ('alignment') or ''."""

    def __init__(self, text: str, fix: str = "") -> None:
        Exception.__init__(self, text)
        self.text = text
        self.fix = fix


def model_info(ctx: Any, store: Any, exp_id: int) -> Dict[str, Any]:
    """What the Predict page needs of an experiment: the model, its level and care area, the TEM dataset
    it was trained against, the wafers and dies it was trained on."""
    rec = store.get(int(exp_id))
    data = dict(rec.data or {})
    tem = data.get("tem_dataset") or {}
    model = dict(rec.model or {})
    sem = data.get("sem_collection") or data.get("sem_dataset") or {}
    # ui.md 7: a model with image features needs its set's values at the sites it predicts
    im = data.get("image_feature_set") if isinstance(data.get("image_feature_set"), dict) else None
    img_frame = None
    if im and any(str(f).startswith("IMG_") for f in model.get("features") or []):
        try:
            img_frame = store.load_image_features(int(im["id"]))
        except Exception:  # noqa: BLE001 - the set was deleted: predict_job refuses, naming it
            img_frame = None
    return {"image_set": im, "image_features": img_frame,
            "exp_id": int(rec.id), "name": str(rec.name), "level": str(model.get("level") or rec.level or "STR"),
            "model": model, "carearea": data.get("carearea"), "tem_id": tem.get("id"),
            "die_features": str(data.get("die_features") or "all"), "trained_on": str(sem.get("name", "")),
            "features": list(model.get("features") or []), "scheme": str(rec.scheme),
            "rmse": float((rec.metrics or {}).get("rmse", float("nan"))),
            "train_wafers": [tuple(w) for w in model.get("train_wafers") or []],
            "n_train_dies": len(model.get("train_dies") or [])}


def _rmse(y: Any, p: Any) -> float:
    import numpy as np
    y = np.asarray(y, dtype=float)
    p = np.asarray(p, dtype=float)
    ok = np.isfinite(y) & np.isfinite(p)
    return float(np.sqrt(np.mean((y[ok] - p[ok]) ** 2))) if ok.any() else float("nan")


def score_parts(frame: Any) -> List[Dict[str, Any]]:
    """RMSE against TEM split by SEEN (contracts 2.2: a score is validation only where SEEN is not
    'train'): one dict per kind present, {seen, rmse, n_dies, n_rows}. `frame` has LOTID, WAFERID,
    XINDEX, YINDEX, TEM, TEM_PRED, SEEN."""
    import numpy as np
    out = []
    if not len(frame):
        return out
    has = np.isfinite(frame["TEM"].to_numpy(dtype=float)) & np.isfinite(frame["TEM_PRED"].to_numpy(dtype=float))
    f = frame.loc[has]
    for kind in ("new", "wafer", "train", "unknown"):
        part = f.loc[f["SEEN"].astype(str).to_numpy() == kind]
        if not len(part):
            continue
        out.append({"seen": kind, "rmse": _rmse(part["TEM"], part["TEM_PRED"]), "n_rows": int(len(part)),
                    "n_dies": int(len(part[DIE_KEYS].drop_duplicates()))})
    return out


SCORE_WORDS = {"new": "unseen wafers with TEM", "wafer": "other dies of the training wafers",
               "train": "training dies", "unknown": "dies with TEM"}


def score_line(parts: Sequence[Dict[str, Any]], level: str) -> str:
    """ "unseen wafers with TEM: RMSE 0.44 (2 dies); training dies: RMSE 0.31 (not validation)" (ui.md 8)."""
    if not parts:
        return "No die of this target has TEM: nothing to score against (the predictions stand alone)."
    bits = []
    for p in parts:
        unit = "%d die%s" % (p["n_dies"], "" if p["n_dies"] == 1 else "s")
        if level == "STR":
            unit += ", %d structures" % p["n_rows"]
        b = "%s: RMSE %.3g (%s)" % (SCORE_WORDS.get(p["seen"], p["seen"]), p["rmse"], unit)
        if p["seen"] == "train":
            b += " (not validation)"
        bits.append(b)
    return "; ".join(bits)


def model_notes(notes: List[str], used: List[str], offered: List[str]) -> List[str]:
    """The notes that concern the model: a note naming features of the csv of which none is the model's
    ("EDGE_RGH_L1, EDGE_LWR_L1 (G2, 2 features) are not measured at the TEM positions" for a model of
    GLR_* features) is left out (W3-ui-tabs-f); group keys read as the owner reads them."""
    import re
    from semlab.ui.tabs.model_jobs import readable_keys
    used_set = set(used)
    others = set(offered) - used_set
    out = []
    for n in notes:
        s = str(n)
        words = set(re.findall(r"[A-Za-z0-9_]+", s))
        if not (words & used_set) and (words & others):
            continue
        out.append(readable_keys(s))
    return out


def _seen_text(kind: str, n_trained: int, n_dies: int) -> str:
    if kind == "trained":
        return "trained (%d of %d dies)" % (n_trained, n_dies)
    return str(kind)


def frame_columns(frame: Any) -> List[Any]:
    """The columns of the output as arrays a VirtualTable reads row by row without strings made in
    advance: text as object arrays, numbers (and Int64 with gaps) as float64 with NaN."""
    import numpy as np
    import pandas as pd
    cols = []
    for c in frame.columns:
        s = frame[c]
        if pd.api.types.is_numeric_dtype(s.dtype) and not pd.api.types.is_bool_dtype(s.dtype):
            cols.append(pd.to_numeric(s, errors="coerce").to_numpy(dtype=np.float64, na_value=np.nan))
        else:
            cols.append(s.astype(object).where(s.notna(), "").to_numpy(dtype=object))
    return cols


def _join_images(pdf: Any, site_img: Any, img_feats: Sequence[str], set_name: str, csv_name: str) -> Tuple[Any, str]:
    """The prediction rows with the image columns joined by lot, wafer and site. Rows whose site has no
    image of the set are refused (dropped, with their count and the reason), never filled silently
    (ui.md 7); every row refused is a Refused."""
    from semlab.data import join_site_features
    j = join_site_features(pdf, site_img[["LOTID", "WAFERID", "SITE"] + list(img_feats)])
    no = j[list(img_feats)].isna().any(axis=1).to_numpy()
    n_no = int(no.sum())
    sites = int(j.loc[no, ["LOTID", "WAFERID", "SITE"]].drop_duplicates().shape[0]) if n_no else 0
    if n_no == len(j):
        raise Refused("No site of %s has images of the set %s (%d rows): the model's image features cannot be "
                      "read there, so no row is predicted." % (csv_name, set_name, n_no))
    text = ""
    if n_no:
        text = ("%d rows of %d sites refused: their sites have no images of the set %s, which the model's image "
                "features need (not filled)." % (n_no, sites, set_name))
        j = j.loc[~no].reset_index(drop=True)
    return j, text


def predict_job(ctx: Any, ws: Any, tables: Any, tem_cache: Any, info: Dict[str, Any], sem_key: int) -> Dict[str, Any]:
    """Apply the experiment's final model to the SEM data `sem_key` (a csv or a collection) in the model's
    care area: the predictions at every position (`positions="all"`), where each wafer stands (trained
    or unseen, share of values outside the trained range, RMSE where it has TEM), the dies of every wafer
    for the map, and the inference output (D-28). Raises Refused with what is missing."""
    import numpy as np
    import pandas as pd
    from semlab.data import DataError, build_die_table, build_predict_table, inference_output
    from semlab.ml import FinalModel, predict, predict_report
    from semlab.ui.project import carearea_text, prepare_table, resolved_alignments
    model = FinalModel.from_dict(info["model"])
    level = str(info.get("level") or model.level or "STR")
    ca = info.get("carearea")
    tem_id = info.get("tem_id")
    ctx.progress(0.0, "Loading the target")
    prep = prepare_table(ctx, ws, tables, int(sem_key), ca)
    ctx.check()
    if ca not in (None, "") and str(prep.area) != str(ca):
        raise Refused("%s has no rows in the model's care area %s (it has %s): a model is applied only to "
                      "the care area it was trained on (D-27)." % (prep.name, carearea_text(ca), carearea_text(prep.area)))
    img_feats = [f for f in model.features if str(f).startswith("IMG_") and f not in prep.features]
    site_img = None
    if img_feats:
        im = info.get("image_set") or {}
        if info.get("image_features") is None:
            raise Refused("The model uses image features (%s) of the set %s, which is no longer saved: it cannot "
                          "be applied." % (", ".join(img_feats[:3]) + (", ..." if len(img_feats) > 3 else ""),
                                           im.get("name", "?")))
        from semlab.ml import site_feature_table
        idx = ws.images().rename(columns={"site": "SITE"})[["path", "LOTID", "WAFERID", "SITE", "channel"]]
        site_img = site_feature_table(info["image_features"], idx)
        gone = [f for f in img_feats if f not in site_img.columns]
        if gone:
            raise Refused("The image set %s has no column %s." % (im.get("name", "?"), ", ".join(gone)))
        if level == "DIE":
            raise Refused("This DIE-level model uses image features (one value per site): it is applied at the "
                          "structure level only.")
    missing = [f for f in model.features if f not in prep.features and f not in img_feats]
    if missing:
        raise Refused("%s lacks the model's feature%s %s: the model cannot be applied to it."
                      % (prep.name, "s" if len(missing) > 1 else "", ", ".join(missing)))
    if tem_id is None:
        raise Refused("The experiment names no TEM dataset: its alignment is not known.")
    ctx.progress(0.1, "Alignments")
    resolved, _pair, overrides = resolved_alignments(ws, prep, int(tem_id))
    aligns = {k: r.spec for k, r in resolved.items()}
    need = sorted({prep.group_of[f].name for f in model.features if f in prep.group_of})
    if not aligns and level == "STR":
        raise Refused("%s has no alignment of the TEM positions for this model's TEM dataset (the features %s "
                      "are in %s): align it in the Alignment tab, then predict."
                      % (prep.name, ", ".join(model.features[:4]) + (", ..." if len(model.features) > 4 else ""),
                         ", ".join(need) or "no group"), fix="alignment")
    tem = tem_cache.get(ws, int(tem_id))
    ctx.check()
    ctx.progress(0.2, "Building the prediction table (every position)")
    try:
        table = build_predict_table(prep.df, list(prep.features), aligns, overrides, positions="all", tem=tem)
    except DataError as exc:
        raise Refused("%s: %s" % (prep.name, exc), fix="alignment" if "align" in str(exc).lower() else "")
    ctx.check()
    pdf = table.df
    warnings = list((table.report or {}).get("warnings") or [])
    if site_img is not None:
        pdf, refused = _join_images(pdf, site_img, img_feats, (info.get("image_set") or {}).get("name", "?"), prep.name)
        if refused:
            warnings.insert(0, refused)
    ctx.progress(0.35, "Predicting")
    pdf = pdf.assign(TEM_PRED=predict(model, pdf))
    die_pred = None
    if level == "DIE":
        die = build_die_table(prep.df, list(prep.features), tem, die_features=info.get("die_features") or "all",
                              alignments=aligns, wafer_alignments=overrides)
        ddf = die.df.assign(TEM_PRED=predict(model, die.df))
        rep = predict_report(model, ddf, level="DIE")
        ddf = ddf.assign(SEEN=rep["seen"])
        die_pred = ddf[DIE_KEYS + ["TEM_PRED"]]
        seen_rows = predict_report(model, pdf, level="STR")["seen"]
        score_frame = ddf
    else:
        rep = predict_report(model, pdf, level="STR")
        seen_rows = rep["seen"]
        score_frame = None
    pdf["SEEN"] = seen_rows
    warnings += [w for w in rep["warnings"] if w not in warnings]
    if score_frame is None:
        # the STR score: the structures of the TEM series (TEM is filled there only)
        score_frame = pdf.loc[pd.to_numeric(pdf["ORD"]).to_numpy() >= 0]
    ctx.check()
    # dies per wafer, for the map: the die's prediction (mean along the TEM series, or the DIE model's)
    if die_pred is not None:
        dies = score_frame[DIE_KEYS + ["TEM_PRED", "TEM", "SEEN"]].rename(columns={"TEM_PRED": "pred", "TEM": "tem"})
    else:
        s = pdf.loc[pd.to_numeric(pdf["ORD"]).to_numpy() >= 0]
        if not len(s):
            s = pdf
        dies = s.groupby(DIE_KEYS, as_index=False, observed=True, sort=False).agg(
            pred=("TEM_PRED", "mean"), tem=("TEM", "mean"), SEEN=("SEEN", "first"))
    where = rep["where"]
    by_wafer = {}   # type: Dict[Any, Dict[str, Any]]
    for (lot, waf), g in dies.groupby(["LOTID", "WAFERID"], observed=True, sort=False):
        by_wafer[(str(lot), str(waf))] = {
            "x": g["XINDEX"].to_numpy(dtype=float), "y": g["YINDEX"].to_numpy(dtype=float),
            "pred": g["pred"].to_numpy(dtype=float), "tem": g["tem"].to_numpy(dtype=float),
            "seen": g["SEEN"].astype(str).tolist()}
    rmse_w = {}
    sf = score_frame
    if len(sf):
        ok = np.isfinite(sf["TEM"].to_numpy(dtype=float)) & np.isfinite(sf["TEM_PRED"].to_numpy(dtype=float))
        for (lot, waf), g in sf.loc[ok].groupby(["LOTID", "WAFERID"], observed=True, sort=False):
            rmse_w[(str(lot), str(waf))] = (_rmse(g["TEM"], g["TEM_PRED"]), int(len(g[DIE_KEYS].drop_duplicates())))
    wafers = []
    for r in where.itertuples(index=False):
        k = (str(r.LOTID), str(r.WAFERID))
        rm = rmse_w.get(k)
        wafers.append({"wafer": k, "kind": str(r.kind), "seen": _seen_text(str(r.kind), int(r.n_dies_trained), int(r.n_dies)),
                       "n_dies": int(r.n_dies), "n_dies_trained": int(r.n_dies_trained), "outside": float(r.outside),
                       "rmse": rm[0] if rm else float("nan"), "n_tem_dies": rm[1] if rm else 0})
    parts = score_parts(sf)
    ctx.progress(0.5, "The inference output: reading the csv again")
    try:
        out = inference_output(prep.table, pdf, die_predicted=die_pred, tem=tem, alignments=aligns,
                               wafer_alignments=overrides,
                               extra={"MODEL": info.get("model_label") or "%s (#%d)" % (info["name"], int(info["exp_id"])),
                                      "LEVEL": level},
                               cancel=ctx.cancelled, carearea=prep.area,
                               progress=lambda f, m="": ctx.progress(0.5 + 0.45 * (f or 0.0), m or "The inference output"))
    except DataError as exc:
        raise Refused("The inference output of %s cannot be made: %s" % (prep.name, exc))
    ctx.check()
    warnings += [w for w in (out.attrs.get("warnings") or []) if w not in warnings]
    warnings = model_notes(warnings, list(model.features), list(prep.features))
    ctx.progress(0.97, "Preparing the table")
    added = set(_appended()) | {"MODEL", "LEVEL"}
    has_tem = out["HAS_TEM"].fillna(0).to_numpy(dtype=np.int64) == 1 if "HAS_TEM" in out.columns else \
        np.zeros(len(out), dtype=bool)
    unseen = out["SEEN"].astype(str).to_numpy() == "new" if "SEEN" in out.columns else np.zeros(len(out), dtype=bool)
    n_sources = int(out["SOURCE"].nunique()) if "SOURCE" in out.columns else 1
    n_dies = int(len(pdf[DIE_KEYS].drop_duplicates()))
    n_tem_dies = int(len(pdf.loc[np.isfinite(pdf["TEM"].to_numpy(dtype=float)), DIE_KEYS].drop_duplicates()))
    n_unseen = sum(1 for w in wafers if w["kind"] == "unseen")
    return {
        "sem_key": int(sem_key), "name": prep.name, "carearea": prep.area, "level": level,
        "wafers": wafers, "dies": by_wafer, "score": parts, "score_line": score_line(parts, level),
        "warnings": warnings, "frame": out, "columns": [str(c) for c in out.columns],
        "added": [str(c) for c in out.columns if str(c) in added],
        "cols": frame_columns(out), "has_tem": has_tem, "unseen": unseen,
        "counts": {"csv": n_sources, "rows": int(len(out)), "dies": n_dies, "tem_dies": n_tem_dies,
                   "unseen_wafers": n_unseen, "wafers": len(wafers)},
        "n_imputed": int(rep.get("n_imputed", 0)), "outside": float((rep.get("outside") or {}).get("overall", float("nan"))),
    }


def _appended() -> List[str]:
    from semlab.data.inference import APPENDED
    return list(APPENDED)


def summary_text(counts: Dict[str, Any], written: Optional[int] = None) -> str:
    """ "8 csv, 240,000 rows, 400 dies; 21 dies with TEM (ground truth filled); 3 unseen wafers" (ui.md 8)."""
    from semlab.ui.words import count
    head = "%d csv, %s, %s" % (counts["csv"], count(counts["rows"], "row"), count(counts["dies"], "die"))
    t = "%s; %s with TEM (ground truth filled); %s" % (
        head, count(counts["tem_dies"], "die"), count(counts["unseen_wafers"], "unseen wafer"))
    if written is not None:
        t = "%d file%s written: %s" % (written, "" if written == 1 else "s", t)
    return t


def save_output_job(ctx: Any, frame: Any, folder: str, split: str) -> Dict[str, Any]:
    """Write the inference output (`write_inference_csv`): one file per csv or one file; progress per
    file, cancel between files (a file is written whole or not at all)."""
    from semlab.data import write_inference_csv
    paths = write_inference_csv(frame, folder, split=split, cancel=ctx.cancelled,
                                progress=lambda f, m="": ctx.progress(f, m))
    return {"paths": list(paths), "folder": folder, "split": split}
