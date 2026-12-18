"""The Model tab's work off the Tk thread (ui.md section 6; contracts 1.6, 2.2, 2.3, 2.5).

Every function whose first argument is `ctx` is a thread job (semlab.runtime). The heavy numerical
work runs in the process pool through module-level functions of semlab.ml (`run_fold_batch`,
`fit_final_model`, `run_combination_batch`, `run_permutation_batch`, `observed_r2`); the functions
here prepare their batches and join their results, and turn every result into plain lists the tab
only has to draw (`view_of`).

Nothing here imports tkinter. semlab.data, semlab.ml, numpy and pandas are imported inside the
functions (the window is up before they load).
"""
import datetime
import math
import os
from typing import Any, Dict, List, Optional, Sequence, Tuple

from semlab.ui.project import die_label, wafer_label

LEVELS = ("STR", "DIE", "Compare")
SCHEMES = ("LOFO", "LODO", "LOWO")
SCHEME_TEXT = {"LOFO": "leave one site out", "LODO": "leave one die out", "LOWO": "leave one wafer out"}
# what each validation answers, in the owner's words (D-25; contracts 2.2)
SCHEME_QUESTION = {"LOWO": "a wafer the model never saw", "LODO": "another die of the wafers it knows",
                   "LOFO": "another site"}
SCHEME_ORDER = ("LOWO", "LODO", "LOFO")     # the owner's case first
METHODS = [("none", "None"), ("auto", "Auto"), ("forward", "Forward"), ("best", "Best subset")]
ALPHA_SETS = ("Default", "Wide", "Typed")
# D-30 (ValidationConfig.alpha_by): the validation's groups, or RidgeCV's leave-one-row-out
ALPHA_BY = [("scheme", "the validation's groups"), ("rows", "single rows (RidgeCV)")]
DIE_MIN = 3                 # a DIE-level model needs at least this many dies with TEM (contracts 2.2)
BEST_MAX_SUBSETS = 5000     # 'best' scores at most this many subsets per fold, else it is forward
BEST_DEFAULT_MAX = 4
LONG_ROWS = 5000            # above this many rows the combination count says it takes minutes
COMBO_CAP = 20000


def wide_alphas() -> Tuple[float, ...]:
    return tuple(float(10.0 ** (-5 + 10.0 * i / 24.0)) for i in range(25))


def default_alphas() -> Tuple[float, ...]:
    return tuple(float(10.0 ** (-3 + 6.0 * i / 12.0)) for i in range(13))


def parse_alphas(text: str) -> Tuple[float, ...]:
    """A typed alpha list ("0.1, 1, 10"): positive numbers; ValueError with the reason otherwise."""
    out = []
    for part in text.replace(";", ",").replace(" ", ",").split(","):
        part = part.strip()
        if not part:
            continue
        v = float(part)
        if not (v > 0 and math.isfinite(v)):
            raise ValueError("an alpha must be a positive number, not %s" % part)
        out.append(v)
    if not out:
        raise ValueError("type at least one alpha")
    return tuple(sorted(set(out)))


def count_subsets(n: int, sizes: Sequence[int], n_must: int = 0) -> int:
    """What `semlab.ml.count_combinations` gives, without importing it (the Tk thread shows the count
    as the user types)."""
    rest = int(n) - int(n_must)
    total = 0
    for s in sorted(set(int(s) for s in sizes)):
        if s >= max(1, n_must) and 0 <= s - n_must <= rest:
            total += math.comb(rest, s - n_must)
    return int(total)


def best_subsets(n_pool: int, k: Optional[int]) -> int:
    """How many subsets 'Best subset' scores in each fold (sizes 1..4 without k)."""
    sizes = [int(k)] if k else list(range(1, BEST_DEFAULT_MAX + 1))
    return count_subsets(n_pool, sizes)


def _fmt(v: Any, nd: int = 3) -> str:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return "-"
    if f != f:
        return "-"
    return ("%%.%dg" % nd) % f if abs(f) >= 1e-3 or f == 0 else "%.2e" % f


def _f2(v: Any) -> str:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return "-"
    return "-" if f != f else "%.2f" % f


# ------------------------------------------------------------------------------------ readiness

def readiness(ctx: Any, ws: Any, tem_cache: Any, store: Any, prep: Any, sem_id: int,
              tem_id: Optional[int]) -> Dict[str, Any]:
    """What the Setup pane needs before anything is built: the groups and whether each is aligned,
    the dies and wafers with TEM in this csv, sites per die, whether the TEM dataset has structures,
    and the next experiment name."""
    from semlab.ui.project import resolved_alignments
    out = {"sem_id": sem_id, "tem_id": tem_id, "sem_name": prep.name, "tem_name": "",
           "groups": [], "dies_with_tem": 0, "wafers_with_tem": 0, "sites": 0, "max_sites_per_die": 0,
           "one_per_die": False, "structures": 0, "n_tem_values": 0, "per_wafer": [],
           "collection": getattr(prep, "collection", None),
           # D-41, D-45: what a wafer of the SEM data at hand is ('dataset': each csv; 'ids': lot + wafer id)
           "wafer_by": str(getattr(prep, "wafer_by", "ids") or "ids")}   # type: Dict[str, Any]
    resolved = {}
    if tem_id is not None:
        tem = tem_cache.get(ws, tem_id, prep.dataset_id)
        names = ws.tem_datasets()
        hit = names.loc[names["id"] == tem_id]
        out["tem_name"] = str(hit.iloc[0]["name"]) if len(hit) else str(tem_id)
        keys = [(str(a), str(b), int(c), int(d)) for a, b, c, d in
                tem[["LOTID", "WAFERID", "XINDEX", "YINDEX"]].itertuples(index=False)]
        per_die = {}
        for k in keys:
            per_die[k] = per_die.get(k, 0) + 1
        mine = set(prep.dies)
        dies = sorted(k for k in per_die if k in mine)
        out["dies_with_tem"] = len(dies)
        out["wafers_with_tem"] = len(set((k[0], k[1]) for k in dies))
        out["n_tem_values"] = int(sum(per_die[k] for k in dies))
        out["structures"] = int(tem["STRUCTURE"].nunique()) if "STRUCTURE" in tem.columns else 0
        out["one_per_die"] = bool(per_die) and max(per_die.values()) == 1
        if dies and "SITE" in prep.df.columns:
            import pandas as pd
            df = prep.df
            key = pd.MultiIndex.from_frame(df[["LOTID", "WAFERID", "XINDEX", "YINDEX"]].astype(
                {"LOTID": str, "WAFERID": str, "XINDEX": int, "YINDEX": int}))
            sub = df.loc[key.isin(dies), ["LOTID", "WAFERID", "XINDEX", "YINDEX", "SITE"]]
            out["sites"] = int(sub[["LOTID", "WAFERID", "SITE"]].drop_duplicates().shape[0])
            out["max_sites_per_die"] = int(sub.groupby(["LOTID", "WAFERID", "XINDEX", "YINDEX"], observed=True)["SITE"]
                                           .nunique().max()) if len(sub) else 0
        resolved, _pair, overrides = resolved_alignments(ws, prep, tem_id)
        # Training dies (D-25): one row per wafer of the SEM data at hand
        src = getattr(prep, "wafer_source", {}) or {}
        for w in sorted(set(tuple(x) for x in prep.wafers)):
            wd = [k for k in dies if (k[0], k[1]) == w]
            out["per_wafer"].append({
                "wafer": w, "source": src.get(w, (None, prep.name))[1], "dies_tem": len(wd),
                "aligned": bool(wd) and bool(resolved or overrides.get(w)),
                "rows_str": int(sum(per_die[k] for k in wd)), "rows_die": len(wd)})
    from semlab.ui.project import group_labels, main_feature_of
    labels = group_labels(ws, prep, tem_id)          # D-31 words (semlab.data.label_groups)
    for g in prep.groups:
        ra = resolved.get(g.key)
        out["groups"].append({"key": g.key, "name": g.name, "features": list(g.features),
                              # E-149: a stored alignment is named the same on every selection
                              "aligned": ra is not None, "label": ra.spec.place_label() if ra else "",
                              "words": labels.get(g.key, "")})
    out["labels"] = labels
    # E-408 (contracts 1.3): the csv of the collection read different grids; no alignment is searched on them
    from semlab.ui.project import layout_note_of
    out["layout_note"] = layout_note_of(getattr(getattr(prep, "facts", None), "warnings", None) or [],
                                        getattr(prep, "warnings", None) or [], getattr(prep, "groups", None) or [])
    out["main"] = main_feature_of(ws, tem_id, getattr(prep, "area", None))       # D-32
    out["features"] = list(prep.features)            # every feature of the care area (D-31)
    out["carearea"] = getattr(prep, "carearea", None)
    out["area"] = getattr(prep, "area", out["carearea"])
    out["next_name"] = next_name(store, out["carearea"])
    return out


def next_name(store: Any, carearea: Any = None) -> str:
    """ridge-<care area>-<date>-NN, NN one more than the runs saved today (D-27: a model is trained on
    one care area, and its name says which)."""
    today = datetime.date.today().isoformat()
    n = 0
    if store is not None:
        try:
            lst = store.list()
            n = int(sum(1 for c in lst["created_at"] if str(c).startswith(today)))
        except Exception:  # noqa: BLE001
            n = 0
    from semlab.ui.project import carearea_name
    ca = carearea_name(carearea)       # D-29: CA500 for a number, LE500 as written
    return "ridge-%s%s-%02d" % (ca + "-" if ca else "", today, n + 1)


def readiness_lines(facts: Optional[Dict[str, Any]], level: str, schemes: Sequence[str], die_features: str,
                    has_sem: bool, has_tem: bool) -> List[Dict[str, Any]]:
    """The checklist above Run: [{"text", "ok", "fix"}], `fix` the tab that fixes a missing line."""
    lines = [{"text": "SEM dataset picked", "ok": has_sem, "fix": "registry"},
             {"text": "TEM dataset picked", "ok": has_tem, "fix": "registry"}]
    if not facts or not has_sem or not has_tem:
        return lines
    aligned = [g["name"] for g in facts["groups"] if g["aligned"]]
    needs_alignment = level in ("STR", "Compare") or die_features == "aligned"
    if needs_alignment:
        # D-31: one aligned group (the anchor) is what the STR level needs; every other feature of the
        # care area enters too, so no count of groups that "are not aligned" is shown
        lay = facts.get("layout_note") or ""
        tip = ""
        if aligned:
            text = "TEM positions aligned (%s)" % ", ".join(aligned)
        elif lay:       # E-408: why, and what to do, not "not aligned yet" alone
            # W6-ui-scope-rows: its short form on the line (the whole note filled the card at 1280x775), the
            # whole in the tooltip of "more..." and in the Alignment tab
            from semlab.ui.project import layout_words
            text = "The TEM positions cannot be aligned on these SEM data: %s" % layout_words(lay)
            tip = lay[:1].upper() + lay[1:]
        else:
            text = "The TEM positions are not aligned yet"
        line = {"text": text, "ok": bool(aligned), "fix": "alignment"}
        if tip:
            line["tip"] = tip
        lines.append(line)
    d = facts["dies_with_tem"]
    need = DIE_MIN if level in ("DIE", "Compare") else 2
    where = "this csv" if facts.get("collection") is None else "these SEM data"
    lines.append({"text": "%d dies with TEM in %s (on %d wafers)" % (d, where, facts["wafers_with_tem"])
                  + ("" if d >= need else "; %s needs at least %d" % (level, need)),
                  "ok": d >= need, "fix": "registry"})
    counts = {"LOFO": facts["sites"], "LODO": d, "LOWO": facts["wafers_with_tem"]}
    units = {"LOFO": "sites", "LODO": "dies", "LOWO": "wafers"}
    for s in schemes:
        lines.append({"text": "%s: %d %s to hold out" % (s, counts[s], units[s]) + ("" if counts[s] >= 2 else
                                                                                 " (needs at least 2)"),
                      "ok": counts[s] >= 2, "fix": "registry"})
    if not schemes:
        lines.append({"text": "Tick at least one validation scheme", "ok": False, "fix": None})
    return lines


def level_refusal(facts: Optional[Dict[str, Any]], level: str) -> str:
    """Why a level cannot be chosen on this data, or ""."""
    if not facts or facts.get("tem_id") is None:
        return ""
    if level in ("STR", "Compare") and facts["one_per_die"]:
        return "This TEM dataset has one value per die: there is no structure-level TEM to train %s on." % (
            "a structure model" if level == "STR" else "or compare")
    if level in ("DIE", "Compare") and facts["dies_with_tem"] < DIE_MIN:
        return "A DIE-level model needs at least %d dies with TEM (this data has %d)." % (
            DIE_MIN, facts["dies_with_tem"])
    return ""


# ------------------------------------------------------------------------------------ the tables

def facts_kw(prep: Any) -> Dict[str, Any]:
    """`{"facts": prep.facts}` for a table of the dies with TEM read with the collection's facts
    (`project.prepare_training`, E-279), else nothing: the builders then do what they did. D-48: under the data
    scope's Rows condition `where` goes with them (facts built under a condition are refused without it; the
    rows of `prep.df` are already the kept ones, so the builders' filter keeps them all)."""
    facts = getattr(prep, "facts", None)
    out = {"facts": facts} if facts is not None and getattr(prep, "few", False) else {}   # type: Dict[str, Any]
    where = getattr(prep, "where", None)
    if where:
        out["where"] = dict(where)
    return out


def build_tables(ctx: Any, ws: Any, tem_cache: Any, prep: Any, sem_id: int, tem_id: int, level: str,
                 die_features: str, schemes: Sequence[str], site_scope: str,
                 excluded: Sequence[Sequence[str]] = (), image_set: Optional[Dict[str, Any]] = None,
                 pool: Sequence[str] = ()) -> Dict[str, Any]:
    """The modelling tables of the run: STR (`build_model_table`) and DIE (`build_die_table`), each
    when the level needs it or as the other level for the cross score; the schemes that coincide on
    the table of the level trained; the alignments used, as json. `excluded`: wafers whose "use" is
    unticked in Training dies (D-25): their TEM does not enter, so they can be predicted as unseen.

    W3-ui-few-dies: for a collection with a TEM dataset `prep` is the Model tab's training table
    (`project.prepare_training`, `prep.few`): the rows of the TEM dataset's dies only, read by
    `load_sem_collection(dies=)`, which decides the features, groups and grids on the whole members. The
    STR table is then the whole load's, value for value, and the DIE table holds the dies with TEM only
    (the whole load's DIE table also has a row, TEM empty, for every other die; nothing here or in
    semlab.ml reads those rows). Unticking a wafer takes its TEM out, not its rows: one load serves every
    choice of wafers. What that load read whole (`prep.few_notes`) is said with the run's notes."""
    from semlab.data import build_die_table, build_model_table
    from semlab.ui.project import resolved_alignments
    ctx.progress(None, "building the modelling table")
    tem = tem_cache.get(ws, tem_id, prep.dataset_id)
    excluded = [tuple(str(x) for x in w) for w in (excluded or [])]
    if excluded:
        import pandas as pd
        key = pd.MultiIndex.from_frame(tem[["LOTID", "WAFERID"]].astype(str))
        tem = tem.loc[~key.isin(excluded)]
    resolved, _pair, overrides = resolved_alignments(ws, prep, tem_id)
    aligns = {k: r.spec for k, r in resolved.items()}
    feats = list(prep.features)
    per_die = tem.groupby(["LOTID", "WAFERID", "XINDEX", "YINDEX"], observed=True).size()
    one_per_die = bool(len(per_die)) and int(per_die.max()) == 1
    out = {"str": None, "die": None, "aligns": {k: s.to_json() for k, s in aligns.items()},
           "unaligned": [g.name for g in prep.groups if g.key not in aligns],
           "notes": list(getattr(prep, "few_notes", None) or []),
           "few": bool(getattr(prep, "few", False)), "sem_rows": int(len(prep.df))}   # type: Dict[str, Any]
    # E-279 (contracts 1.6 `facts=`): a dies-with-TEM table is built with the collection's facts it was
    # read with, so its grids, groups and positions are the whole collection's; nothing from df.attrs
    fk = facts_kw(prep)
    if aligns and not one_per_die:
        out["str"] = build_model_table(prep.df, feats, tem, aligns, overrides, **fk)
    ctx.check()
    if level in ("DIE", "Compare") or out["str"] is not None:
        try:
            out["die"] = build_die_table(prep.df, feats, tem, die_features=die_features,
                                         alignments=aligns, wafer_alignments=overrides, **fk)
        except Exception as exc:  # noqa: BLE001 - the DIE table is only the other level of an STR run
            if level in ("DIE", "Compare"):
                raise
            out["notes"].append("No die-level score: %s" % exc)
    ctx.check()
    # D-44: under a Rows condition the TEM values on rows it did not keep have no SEM value at all; they
    # leave the table (they are not "missing" features of the rows kept)
    where = getattr(prep, "where", None)
    if where:
        from semlab.ui.rows import where_text
        for lv in ("str", "die"):
            n = drop_unkept(out[lv])
            if n and (lv == "die") == (level == "DIE"):
                out["notes"].append("%d TEM value%s on rows the condition %s does not keep left out"
                                    % (n, "" if n == 1 else "s", where_text(where)))
    # ui.md 7: a ticked image set enters by lot, wafer and site, as one value per site
    out["str"] = join_image_set(out["str"], image_set, pool)
    out["die"] = join_image_set(out["die"], image_set, pool)
    out["image_record"] = image_record(image_set, pool)
    trained = "DIE" if level == "DIE" else "STR"
    t = out["die"] if trained == "DIE" else out["str"]
    if t is None:
        from semlab.ml import MlError
        raise MlError("No location group is aligned for this csv and TEM dataset: align one in the "
                      "Alignment tab." if trained == "STR" else "No die-level table could be built.")
    out["plan"], out["scheme_note"] = scheme_plan(t.df, schemes, site_scope, trained)
    if level == "Compare" and out["die"] is not None:
        die_plan, _ = scheme_plan(out["die"].df, schemes, site_scope, "DIE")
        keep = set(tuple(p) for p in die_plan)
        out["plan"] = [p for p in out["plan"] if tuple(p) in keep] or die_plan
    out["n_rows"] = int(t.df["TEM"].notna().sum())
    out["n_rows_str"] = int(out["str"].df["TEM"].notna().sum()) if out["str"] is not None else 0
    out["n_rows_die"] = int(out["die"].df["TEM"].notna().sum()) if out["die"] is not None else 0
    out["report"] = dict(t.report)
    # D-25 / contracts 2.5: the wafers that gave rows, and the ones left out by the user
    rows = t.df.loc[t.df["TEM"].notna()]
    tw = []
    if len(rows) and "LOTID" in rows.columns:
        for (lot, waf), g in rows.groupby(["LOTID", "WAFERID"], sort=True, observed=True):
            tw.append({"lot": str(lot), "wafer": str(waf), "n_dies": int(g[["XINDEX", "YINDEX"]].drop_duplicates().shape[0]),
                       "n_rows": int(len(g))})
    out["training_wafers"] = tw
    out["excluded_wafers"] = [list(w) for w in excluded]
    # W7: the radius on the wafer of each die (mean WAFERRADIUS of the rows read), saved with the predictions
    from semlab.ui.predict_jobs import die_radius_map
    out["die_radius"] = die_radius_map(prep.df, getattr(prep, "area", None))
    return out


IMAGE_ENTERS = "one value per site"


def image_set_job(ctx: Any, store: Any, ws: Any, prep: Any, tem_cache: Any, tem_id: Any, set_id: int,
                  name: str, meta: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """A saved image feature set as the Model tab takes it (ui.md 7, contracts 2.4): its site table
    (LOTID, WAFERID, SITE, IMG_<channel>_<feature>), its columns, and how many training dies of the
    SEM data at hand have images (the readiness line)."""
    from semlab.ui.images_jobs import set_info, site_table_of_set
    from semlab.ui.project import to_table_spelling
    site = to_table_spelling(prep, site_table_of_set(store, ws, int(set_id)))   # D-45: the table's wafers
    ctx.check()
    cols = [c for c in site.columns if c not in ("LOTID", "WAFERID", "SITE")]
    info = set_info(store, int(set_id))
    out = {"id": int(set_id), "name": str(name), "site": site, "columns": cols, "config": info["config"],
           "channels": list((meta or {}).get("channels") or []), "n_sites": int(len(site)),
           "dies_with": 0, "dies_tem": 0}
    if tem_id is not None and len(site) and "SITE" in prep.df.columns:
        tem = tem_cache.get(ws, int(tem_id), prep.dataset_id)
        tdies = set((str(a), str(b), int(c), int(d)) for a, b, c, d in
                    tem[["LOTID", "WAFERID", "XINDEX", "YINDEX"]].drop_duplicates().itertuples(index=False))
        df = prep.df[["LOTID", "WAFERID", "XINDEX", "YINDEX", "SITE"]].drop_duplicates()
        have = set((str(a), str(b), int(s)) for a, b, s in site[["LOTID", "WAFERID", "SITE"]].itertuples(index=False))
        dies, with_img = set(), set()
        for a, b, x, y, s in df.itertuples(index=False):
            k = (str(a), str(b), int(x), int(y))
            if k in tdies:
                dies.add(k)
                if (str(a), str(b), int(s)) in have:
                    with_img.add(k)
        out["dies_tem"], out["dies_with"] = len(dies), len(with_img)
        out["tem_dies"], out["img_dies"] = sorted(dies), sorted(with_img)
    return out


MAX_MISSING = 0.2     # semlab.ml ValidationConfig.max_missing: a feature missing on more rows is dropped


def image_readiness(img: Optional[Dict[str, Any]], excluded: Sequence[Sequence[str]] = ()) -> Optional[Dict[str, Any]]:
    """The readiness line of a ticked image set: how many training dies have images and what happens to
    the others. A die without images enters with each image column at the training median while the
    columns miss at most MAX_MISSING of the rows; above that the ridge drops them (ml validate), which
    the line says, with the remedy (untick the wafers without images under Training dies)."""
    if not img:
        return None
    if not img["columns"]:
        return {"text": "Image set %s has no feature column" % img["name"], "ok": False, "fix": "images"}
    ex = set(tuple(str(x) for x in w) for w in excluded or ())
    tem = [k for k in img.get("tem_dies", []) if (k[0], k[1]) not in ex]
    have = set(tuple(k) for k in img.get("img_dies", []))
    d = len(tem) if "tem_dies" in img else img["dies_tem"]
    n = sum(1 for k in tem if tuple(k) in have) if "tem_dies" in img else img["dies_with"]
    if n == 0:
        return {"text": "Image set %s: no training die with TEM has images (its sites are not in the set)"
                % img["name"], "ok": False, "fix": "images"}
    text = "Image set %s: %d of %d training dies have images" % (img["name"], n, d)
    miss = 1.0 - n / float(max(1, d))
    if n < d and miss <= MAX_MISSING:
        text += "; the other %d enter with each image column at its training median" % (d - n)
    elif n < d:
        text += ("; the image columns would miss %d %% of the training rows, over the %d %% a feature may miss, "
                 "so the run would drop them: untick the wafers without images under Training dies"
                 % (int(round(miss * 100)), int(MAX_MISSING * 100)))
    return {"text": text, "ok": True, "fix": None}


def drop_unkept(table: Any) -> int:
    """Drops, in place, the rows of a modelling table with no feature value at all (TEM on rows a Rows
    condition did not keep, D-44); the number dropped. None or a table without features: 0."""
    if table is None or not len(getattr(table, "df", ())):
        return 0
    feats = [f for f in table.features if f in table.df.columns]
    if not feats:
        return 0
    empty = table.df[feats].isna().all(axis=1)
    n = int(empty.sum())
    if n:
        table.df = table.df.loc[~empty]
    return n


def join_image_set(table: Any, img: Optional[Dict[str, Any]], pool: Sequence[str]) -> Any:
    """The modelling table with the image columns of the pool joined by lot, wafer and site
    (semlab.data.join_site_features); the table as it is when none is ticked or it has no SITE."""
    if table is None or not img:
        return table
    cols = [c for c in img["columns"] if c in set(pool)]
    if not cols or "SITE" not in table.df.columns:
        return table
    import copy
    from semlab.data import join_site_features
    site = img["site"][["LOTID", "WAFERID", "SITE"] + cols]
    t = copy.copy(table)
    t.df = join_site_features(table.df, site)
    t.features = list(table.features) + [c for c in cols if c not in table.features]
    rep = dict(getattr(table, "report", None) or {})
    enters = dict(rep.get("enters") or {})
    enters.update({c: "image" for c in cols})
    rep["enters"] = enters
    t.report = rep
    return t


def image_record(img: Optional[Dict[str, Any]], pool: Sequence[str]) -> Optional[Dict[str, Any]]:
    """data["image_feature_set"] of a run (contracts 2.5): the set, its settings and the columns used."""
    if not img:
        return None
    used = [c for c in img["columns"] if c in set(pool)]
    if not used:
        return None
    return {"id": int(img["id"]), "name": img["name"], "config": dict(img.get("config") or {}),
            "channels": list(img.get("channels") or []), "columns": used, "n_sites": int(img.get("n_sites", 0))}


def scheme_plan(df: Any, schemes: Sequence[str], site_scope: str, level: str) -> Tuple[List[List[str]], str]:
    """The ticked schemes as runs: schemes whose groups split the rows with TEM into the same sets are
    one run (ui.md: "LOFO and LODO are the same on this data: one site per die"). At DIE level LOFO is
    kept only when every die has one site (it is then LODO)."""
    import numpy as np
    import pandas as pd
    from semlab.ml import group_labels
    rows = df.loc[df["TEM"].notna()]
    schemes = [s for s in SCHEMES if s in schemes]
    note = []
    if level == "DIE" and "LOFO" in schemes:
        sites = rows.groupby(["LOTID", "WAFERID", "XINDEX", "YINDEX"], observed=True)["SITE"].nunique() if "SITE" in rows else None
        if sites is not None and len(sites) and int(sites.max()) > 1:
            schemes.remove("LOFO")
            note.append("LOFO is left out at DIE level: dies here have several sites")
    codes = {}
    for s in schemes:
        lab = pd.Series(np.asarray(group_labels(rows, s, site_scope), dtype=object))
        codes[s] = pd.factorize(lab, sort=False)[0]
    plan = []      # type: List[List[str]]
    for s in schemes:
        for p in plan:
            a, b = codes[p[0]], codes[s]
            na, nb = len(set(a.tolist())), len(set(b.tolist()))
            if na == nb and len(set(zip(a.tolist(), b.tolist()))) == na:
                p.append(s)
                break
        else:
            plan.append([s])
    for p in plan:
        if len(p) > 1:
            why = ("one site per die" if set(p) >= {"LOFO", "LODO"} and len(p) == 2 else
                   "one die per wafer" if set(p) == {"LODO", "LOWO"} else "the same groups")
            note.append("%s are the same on this data: %s" % (" and ".join(p), why))
    return plan, "; ".join(note)


def plan_label(schemes: Sequence[str]) -> str:
    return " = ".join(schemes)


# ------------------------------------------------------------------------------------ one run

def prepare_run(ctx: Any, table: Any, other: Any, features: Sequence[str], config: Any,
                n_batches: int) -> Dict[str, Any]:
    """prepare_xy and the fold batches of one scheme at one level."""
    from semlab.ml import make_fold_batches, prepare_xy
    ctx.progress(None, "preparing %s" % config.scheme)
    data = prepare_xy(table.df, list(features), config)
    ctx.check()
    note = ""
    if other is not None:
        # the cross score needs every feature of the pool in the other level's table: a DIE model that
        # averages the whole die uses groups that are not aligned, which have no structure-level rows
        missing = [f for f in data.feature_names if f not in other.df.columns]
        if missing:
            note = ("No score on the %s table: %d feature%s of the pool %s no TEM there (%s), the groups "
                    "that are not aligned" % ("structure" if config.level == "DIE" else "die-mean", len(missing),
                                              "" if len(missing) == 1 else "s",
                                              "has" if len(missing) == 1 else "have", ", ".join(missing[:4])
                                              + (", ..." if len(missing) > 4 else "")))
            other = None
    batches = make_fold_batches(data, config, n_batches, other=other.df if other is not None else None)
    return {"data": data, "batches": batches, "n_folds": int(sum(len(b.folds) for b in batches)),
            "other": other, "note": note}


def image_record_job(ctx: Any, ws: Any, dataset_ids: Sequence[int], carearea: str, features: Sequence[str]
                     ) -> Dict[str, Dict[str, str]]:
    """What a model trained on `features` keeps of its image features (W11-ui-recipe C; `FinalModel.image_recipes`): per
    care area the digest, the fingerprint text and the recipe's name. {} when no feature is an image feature of the
    csv's positions (a move or an image set carries no digest). The store's answer on the csv trained on: when they do not
    all hold their features under one digest, `MlError` with the words that name the csv which differ (the run says it
    and trains nothing)."""
    from semlab.data import fingerprint_text, image_feature_kind
    from semlab.ml import TrainedUnder, image_recipe_record
    pos = [str(f) for f in features if str(f).startswith("IMG_") and image_feature_kind(str(f)) == "position"]
    if not pos:
        return {}
    dids = [int(d) for d in dataset_ids]
    ag = ws.fingerprint_agreement(dids, carearea, pos)
    text, name = "", ""
    if ag.ok and ag.digest:
        now = ws.fingerprint_now(dids[0], carearea)
        fp = now.table_fingerprint or now.fingerprint
        text = fingerprint_text(fp) if fp else ""
        rec = ws.recipe_for_digest(ag.digest, carearea)
        name = "" if rec is None else str(rec.name)
    return image_recipe_record(pos, [TrainedUnder(str(carearea), ag, text, name)])


def _keys_of(df: Any, rows: Any) -> Dict[str, Any]:
    import numpy as np
    idx = np.asarray(rows, dtype=np.int64)
    out = {}
    # W7-ui-fit-and-radius: WAFERRADIUS too, so a stored run draws its dies against the wafer radius (the Radius
    # page) without the original table; the store writes every column of the predictions (contracts 2.5)
    for c in ("LOTID", "WAFERID", "XINDEX", "YINDEX", "STRUCTURE", "SITE", "WAFERRADIUS"):
        if c in df.columns:
            out[c] = df[c].to_numpy()[idx]
    return out


def _with_keys(pred: Any, df: Any, die_radius: Optional[Dict[Any, float]] = None) -> Any:
    """predictions with the key columns of each row added (contracts 2.5); WAFERRADIUS from `die_radius`
    ({(lot, wafer, x, y): radius}, `build_tables`) when the table has no such column (W7)."""
    p = pred.copy()
    for c, v in _keys_of(df, p["row"].to_numpy()).items():
        p[c] = v
    if die_radius and "WAFERRADIUS" not in p.columns and all(k in p.columns for k in DIE_COLS):
        import numpy as np
        out = np.full(len(p), np.nan)
        for i, (a, b, c, d) in enumerate(p[DIE_COLS].itertuples(index=False)):
            try:
                out[i] = die_radius.get((str(a), str(b), int(c), int(d)), np.nan)
            except (TypeError, ValueError):   # a die index that is not a number
                pass
        p["WAFERRADIUS"] = out
    return p


def finish_run(ctx: Any, store: Any, name: str, label: str, data: Any, config: Any, fold_lists: Sequence[Any],
               final: Any, duration_s: float, table: Any, other: Any, data_dict: Dict[str, Any],
               notes: str, wafer: Any = None, die_radius: Optional[Dict[Any, float]] = None) -> Dict[str, Any]:
    """combine, the key columns, the save: one experiment (contracts 2.5); its drawing data."""
    from semlab.ml import combine
    ctx.progress(None, "saving %s" % label)
    folds = [f for part in fold_lists for f in part]
    result = combine(data, config, folds, final, duration_s=duration_s,
                     other=other.df if other is not None else None)
    result.scheme = label
    result.predictions = _with_keys(result.predictions, table.df, die_radius)
    if result.cross is not None and other is not None:
        result.cross.predictions = _with_keys(result.cross.predictions, other.df, die_radius)
    d = dict(data_dict)
    d["n_rows"] = int(result.n_rows)
    d["features_in"] = list(data.feature_names)
    d["schemes"] = label.split(" = ")
    exp_id = store.save(name, result, d, notes=notes)
    return {"exp_id": exp_id, "name": name, "label": label, "level": result.level, "result": result,
            "view": view_of(result, table, other, wafer), "pool": list(data_dict.get("pool", [])),
            "config": config}


def summary_lines(result: Any) -> Tuple[str, str, str]:
    """(the score line, the baselines line, the cross note) of a result (ui.md 'What the score is worth')."""
    m = result.metrics
    ci = result.ci or {}
    has_ci = all(math.isfinite(float(ci.get(k, float("nan")))) for k in ("r2_lo", "r2_hi", "rmse_lo", "rmse_hi"))
    r2 = "R2 %s" % _f2(m.get("r2")) + (" [%s, %s]" % (_f2(ci["r2_lo"]), _f2(ci["r2_hi"])) if has_ci else "")
    rmse = "RMSE %s" % _fmt(m.get("rmse")) + (" [%s, %s]" % (_fmt(ci["rmse_lo"]), _fmt(ci["rmse_hi"]))
                                              if has_ci else "")
    line = "%s  %s   %s   %s   MAE %s   n %d" % (result.level, result.scheme, r2, rmse, _fmt(m.get("mae")),
                                                  int(result.n_rows))
    if result.cross is not None:
        c = result.cross.metrics
        what = "as die means" if result.cross.how == "aggregate" else "applied to structures"
        line += "   |   %s  R2 %s  RMSE %s  n %d" % (what, _f2(c.get("r2")), _fmt(c.get("rmse")),
                                                     int(c.get("n_rows", 0)))
    # W3-ui-tabs-f: short enough to stand whole at 1280 ("GLR_FSW_L0 alone: RMSE 1.26; no feature:
    # RMSE 4.01"); the best single feature only when it is not the main one
    base = []
    b = result.baselines
    best_single = main_alone = None
    main_name = single = None
    if b is not None and len(b):
        rows = [(str(r.name), float(r.rmse)) for r in b.itertuples(index=False)]
        main_name = next((nm.split(":", 1)[-1] for nm, _v in rows if nm.startswith("main_feature")), None)
        for nm, v in rows:
            if nm.startswith("main_feature"):
                # D-32: what the model must beat, the main feature alone over the same folds
                main_alone = v
                base.insert(0, "%s alone: RMSE %s" % (main_name, _fmt(v)))
            elif nm.startswith("best_single"):
                best_single = v
                single = nm.split(":", 1)[-1]
                if single != main_name:
                    base.append("best single, %s: RMSE %s" % (single, _fmt(v)))
        base.extend("no feature: RMSE %s" % _fmt(v) for nm, v in rows if nm == "mean")
    # D-25: under LOWO the pooled score follows the largest wafers: the mean and the worst held-out wafer
    if "LOWO" in str(result.scheme) and math.isfinite(float(m.get("rmse_fold_max", float("nan")))):
        worst = getattr(result, "worst_group", None)
        line += "\nPer held-out wafer: RMSE mean %s, worst %s%s" % (
            _fmt(m.get("rmse_fold_mean")), _fmt(m.get("rmse_fold_max")),
            (" (%s)" % group_label(worst)) if worst not in (None, "") else "")
    bl = ";   ".join(base)
    if main_alone is not None and not float(m.get("rmse", float("nan"))) < main_alone:
        bl += "   - the model does not beat %s alone" % main_name
    elif best_single is not None and not float(m.get("rmse", float("nan"))) < best_single:
        bl += "   - the model does not beat %s alone" % single
    del has_ci                      # no interval: the result's own warning says why, under the pages
    cross = ""
    c = result.cross
    if c is not None and c.how == "apply" and math.isfinite(float(getattr(c, "spread", float("nan")))):
        cross = ("Note: structure values spread %.1f times wider than the die means this model was trained "
                 "on; %d %% of them lie outside the training range." % (float(c.spread),
                                                                         int(round(100 * float(c.outside)))))
    return line, bl, cross


def _point_labels(pred: Any) -> List[str]:
    out = []
    cols = pred.columns
    for i in range(len(pred)):
        try:
            die = (str(pred["LOTID"].iat[i]), str(pred["WAFERID"].iat[i]), int(pred["XINDEX"].iat[i]),
                   int(pred["YINDEX"].iat[i]))
            s = die_label(die)
        except (KeyError, ValueError, TypeError):
            s = str(pred["group"].iat[i])
        if "STRUCTURE" in cols and str(pred["STRUCTURE"].iat[i]) not in ("", "nan"):
            s += " %s" % pred["STRUCTURE"].iat[i]
        out.append(s)
    return out


_KEY_RE = None


def readable_keys(text: str) -> str:
    """A sentence from semlab.ml with group keys inside ("(0.3973, LOT01|W02)") as the owner reads them
    ("(0.3973, LOT01 / W02)", a die "LOT01 / W02 (0, 1)", D-23; W3-ui-tabs-f)."""
    global _KEY_RE
    if "|" not in str(text):
        return text
    if _KEY_RE is None:
        import re
        _KEY_RE = re.compile(r"[A-Za-z0-9_.\-]+(?:\|[A-Za-z0-9_.\-]+){1,4}")
    return _KEY_RE.sub(lambda m: group_label(m.group(0)), str(text))


def dropped_words(dropped: Dict[str, str], image_set: Optional[Dict[str, Any]] = None) -> List[str]:
    """The features a run left out, as notes: a few are named one by one ("Dropped: X (missing 50 %)");
    many with the same reason make one sentence ("the 31 columns of image set bse-sample have no value
    for 50 % of the rows: left out (IMG_a ... IMG_z)"), W3-ui-tabs-f."""
    by = {}         # type: Dict[str, List[str]]
    for f, why in sorted(dropped.items()):
        by.setdefault(str(why), []).append(str(f))
    few, out = [], []
    cols = set((image_set or {}).get("columns") or [])
    for why, names in by.items():
        if len(names) <= 4:
            few += ["%s (%s)" % (f, why) for f in names]
            continue
        if cols and all(f in cols for f in names):
            what = "the %d columns of image set %s" % (len(names), image_set.get("name", ""))
        else:
            what = "%d columns" % len(names)
        if why.startswith("missing "):
            how = "have no value for %s of the rows" % why[len("missing "):]
        else:
            how = "are %s" % why
        out.append("%s %s: left out (%s ... %s)" % (what[0].upper() + what[1:], how, names[0], names[-1]))
    if few:
        out.insert(0, "Dropped: " + ", ".join(few))
    return out


def group_label(group: Any) -> str:
    """A fold group as the user reads it: `LOT01|W01|0|1` is "LOT01 / W01 (0, 1)" (D-23), `LOT01|W01` is
    "LOT01 / W01", a site adds "site N"."""
    parts = str(group).split("|")
    try:
        if len(parts) >= 4:
            s = die_label((parts[0], parts[1], int(float(parts[2])), int(float(parts[3]))))
            return s + ("".join(" site %s" % p for p in parts[4:]))
    except ValueError:
        return str(group)
    if len(parts) == 2:
        return wafer_label(parts[0], parts[1])
    return str(group)


def parity_of(pred: Any) -> Dict[str, Any]:
    import numpy as np
    labels = {}
    g = []
    for v in pred["group"]:
        k = str(v)
        if k not in labels:
            labels[k] = group_label(k)
        g.append(labels[k])
    return {"y": np.asarray(pred["y"], dtype=float), "y_pred": np.asarray(pred["y_pred"], dtype=float),
            "groups": g, "labels": _point_labels(pred), "n": int(len(pred))}


def residuals_of(pred: Any) -> Dict[str, Any]:
    """Residuals by wafer, by die, and the mean residual per die of each wafer (for a wafer map)."""
    import numpy as np
    out = {"by_wafer": ([], []), "by_die": ([], []), "maps": {}}   # type: Dict[str, Any]
    if not len(pred) or "LOTID" not in pred.columns:
        return out
    res = np.asarray(pred["residual"], dtype=float)
    lot = pred["LOTID"].astype(str).to_numpy()
    waf = pred["WAFERID"].astype(str).to_numpy()
    xi = pred["XINDEX"].to_numpy().astype(int)
    yi = pred["YINDEX"].to_numpy().astype(int)
    wkeys = sorted(set(zip(lot.tolist(), waf.tolist())))
    cats, samples = [], []
    for w in wkeys:
        m = (lot == w[0]) & (waf == w[1])
        cats.append(wafer_label(*w))
        samples.append(res[m])
    out["by_wafer"] = (cats, samples)
    dkeys = sorted(set(zip(lot.tolist(), waf.tolist(), xi.tolist(), yi.tolist())))
    cats, samples = [], []
    for d in dkeys:
        m = (lot == d[0]) & (waf == d[1]) & (xi == d[2]) & (yi == d[3])
        cats.append(die_label(d))
        samples.append(res[m])
    out["by_die"] = (cats, samples)
    for w in wkeys:
        ds = [d for d in dkeys if (d[0], d[1]) == w]
        vals = []
        for d in ds:
            m = (lot == d[0]) & (waf == d[1]) & (xi == d[2]) & (yi == d[3])
            vals.append(float(np.mean(res[m])))
        out["maps"][wafer_label(*w)] = {"x": [d[2] for d in ds], "y": [d[3] for d in ds], "values": vals,
                                        "labels": [die_label(d) for d in ds]}
    return out


def stability_of(result: Any) -> Dict[str, Any]:
    """The heat map (folds down, features across, the coefficient for standardised inputs, NaN where
    the fold did not select the feature) and the table under it."""
    import numpy as np
    ff = result.fold_features
    sel = result.selection
    feats = [str(f) for f in sel["feature"]] if len(sel) else []
    folds = [str(g) for g in result.folds["group"]] if len(result.folds) else []
    mat = np.full((len(folds), len(feats)), np.nan)
    if ff is not None and len(ff) and feats and folds:
        fi = {f: j for j, f in enumerate(feats)}
        gi = {g: i for i, g in enumerate(folds)}
        for r in ff.itertuples(index=False):
            i, j = gi.get(str(r.group)), fi.get(str(r.feature))
            if i is not None and j is not None and bool(r.selected):
                mat[i, j] = float(r.coef_std)
    rows = []
    for r in sel.to_dict(orient="records"):
        freq = float(r.get("frequency", float("nan")))
        weak = bool(r.get("in_final")) and freq < 0.5
        rows.append((str(r["feature"]), freq * 100.0, float(r.get("rank_mean", float("nan"))),
                     float(r.get("coef_mean", float("nan"))), float(r.get("coef_sd", float("nan"))),
                     float(r.get("sign_agreement", float("nan"))) * 100.0,
                     "yes" if r.get("in_final") else "", "kept, but selected in under half of the folds"
                     if weak else ""))
    return {"matrix": mat, "folds": folds, "features": feats, "rows": rows,
            "weak": [r[0] for r in rows if r[7]]}


# walk5: the Folds page's headers in words, and the D-34 columns (ranked in, pruned, inner MSE before
# and after) beside the fold's error, so they are in view at 2048 without a scroll; the long text
# columns come last
FOLD_ORDER = ("group", "n_train", "n_test", "n_test_dies", "rmse", "train_rmse", "bias", "alpha", "n_selected",
              "k_ranked", "pruned", "inner_before", "inner_after", "alpha_end", "alpha_trend", "selected")
FOLD_TITLES = {"group": "Held out", "n_train": "Train rows", "n_test": "Test rows", "n_test_dies": "Test dies",
               "rmse": "RMSE", "train_rmse": "Train RMSE", "bias": "Bias", "alpha": "Alpha",
               "n_selected": "Features", "k_ranked": "Ranked in", "pruned": "Pruned",
               "inner_before": "Inner MSE before", "inner_after": "Inner MSE after",
               "alpha_end": "Alpha at grid end", "alpha_trend": "Error trend there", "selected": "Selected"}
FOLD_TEXT = ("group", "selected", "alpha_end", "alpha_trend", "pruned")
FOLD_COUNTS = ("n_train", "n_test", "n_test_dies", "n_selected", "k_ranked")
FOLD_TEXT_MAX = 240          # px at 100 %: the widest a text column is fitted to, but the last one


def fold_table_last_selected(folds: Any) -> Any:
    """The fold table in FOLD_ORDER (unknown columns before "selected", which stays last): the D-34
    columns that follow "selected" in `result.folds` were off the right edge at 2048."""
    cols = [str(c) for c in folds.columns]
    known = [c for c in FOLD_ORDER if c in cols and c != "selected"]
    other = [c for c in cols if c not in FOLD_ORDER]
    order = known + other + (["selected"] if "selected" in cols else [])
    if order == cols:
        return folds
    return folds[order]


def fit_fold_columns(table: Any, px: Any) -> None:
    """fit_columns, then a text column other than the last is held to FOLD_TEXT_MAX: a long "pruned"
    list must not push the columns after it out of view (its cell keeps the whole text)."""
    table.fit_columns()
    cols = list(getattr(table, "columns", []) or [])
    changed = False
    for col in cols[:-1]:
        if col.key in FOLD_TEXT and col.width > px(FOLD_TEXT_MAX):
            col.width = px(FOLD_TEXT_MAX)
            changed = True
    if changed:
        table._draw_header()
        table._place_items()
        table._invalidate_cache()
        table.repaint()


def view_of(result: Any, table: Any, other: Any, wafer: Any = None) -> Dict[str, Any]:
    """Everything the Results pane draws for one result, as plain lists and arrays."""
    line, base, cross = summary_lines(result)
    sel = result.selection
    fin = sel.loc[sel["in_final"].astype(bool)] if len(sel) else sel
    order = list(fin.index)
    bars = {"labels": [str(f) for f in fin["feature"]] if len(fin) else [],
            "values": [float(v) for v in fin["coef_std"]] if len(fin) else [],
            "coef": [float(v) for v in fin["coef"]] if len(fin) else [],      # the formula's (walk5)
            "secondary": [float(v) for v in fin["frequency"]] if len(fin) else []}
    del order
    folds = fold_table_last_selected(result.folds)
    fold_rows = [tuple(r) for r in folds.itertuples(index=False)] if len(folds) else []
    view = {"summary": line, "baselines": base, "cross_note": cross, "warnings": list(result.warnings),
            "parity": parity_of(result.predictions), "residuals": residuals_of(result.predictions),
            "bars": bars, "prune_note": str(getattr(result.final_model, "prune_note", "") or ""),   # D-34
            "fold_columns": [str(c) for c in folds.columns], "fold_rows": fold_rows,
            "stability": stability_of(result), "metrics": dict(result.metrics),
            "dropped": dict(result.dropped_features), "n_rows": int(result.n_rows),
            "n_groups": int(result.n_groups), "level": result.level, "scheme": result.scheme}
    view["radius"] = run_dies(result.predictions)              # W7: the Radius page
    rc = getattr(result, "reference_check", None)              # D-36 (E-194)
    view["reference"] = rc.to_dict() if rc is not None else None
    if result.cross is not None:
        view["cross_parity"] = parity_of(result.cross.predictions)
        view["cross_metrics"] = dict(result.cross.metrics)
        view["cross_warnings"] = list(result.cross.warnings)
    return view


def relabel_views(ctx: Any, results: Sequence[Any]) -> List[Optional[Dict[str, Any]]]:
    """Thread job (D-49, W7-ui-csv-label): the parts of each run's view that name a wafer or a die (the parity's
    groups, the residuals by wafer and die and their maps, the summary's worst wafer, the cross parity), made again
    from the results the Model tab holds, under the display names of now. No table is read and no number changes;
    None for a run without its result."""
    out = []          # type: List[Optional[Dict[str, Any]]]
    for result in results:
        ctx.check()
        if result is None:
            out.append(None)
            continue
        new = {"parity": parity_of(result.predictions), "residuals": residuals_of(result.predictions),
               "summary": summary_lines(result)[0]}
        if result.cross is not None:
            new["cross_parity"] = parity_of(result.cross.predictions)
        out.append(new)
    return out


def run_dies(pred: Any) -> Dict[str, Any]:
    """A run's own dies for the Radius chart (W7-ui-fit-and-radius), from its predictions with the key columns:
    {"dies": {(lot, wafer): {"x", "y", "pred", "tem", "seen", "radius"}} (per die the mean of its rows' held-out
    prediction, TEM and WAFERRADIUS; "seen" empty: every die of a run trained), "wafers": [(lot, wafer)] in order,
    "has_radius": False for a run saved before W7 (no WAFERRADIUS stored)}."""
    import numpy as np
    out = {"dies": {}, "wafers": [], "has_radius": False}     # type: Dict[str, Any]
    if pred is None or not len(pred) or not all(c in pred.columns for c in DIE_COLS):
        return out
    has = "WAFERRADIUS" in pred.columns
    out["has_radius"] = has
    cols = {"pred": ("y_pred", "mean"), "tem": ("y", "mean")}
    if has:
        cols["radius"] = ("WAFERRADIUS", "mean")
    p = pred
    if has:
        p = pred.assign(WAFERRADIUS=pd_numeric(pred["WAFERRADIUS"]))
    g = p.groupby(DIE_COLS, observed=True, sort=True).agg(**cols).reset_index()
    for (lot, waf), d in g.groupby(["LOTID", "WAFERID"], observed=True, sort=True):
        k = (str(lot), str(waf))
        out["wafers"].append(k)
        n = len(d)
        out["dies"][k] = {"x": d["XINDEX"].to_numpy(dtype=float), "y": d["YINDEX"].to_numpy(dtype=float),
                          "pred": d["pred"].to_numpy(dtype=float), "tem": d["tem"].to_numpy(dtype=float),
                          "seen": [""] * n,
                          "radius": d["radius"].to_numpy(dtype=float) if has else np.full(n, np.nan)}
    return out


DIE_COLS = ["LOTID", "WAFERID", "XINDEX", "YINDEX"]


def pd_numeric(s: Any) -> Any:
    import pandas as pd
    return pd.to_numeric(s, errors="coerce")


def reference_words(rc: Optional[Dict[str, Any]]) -> Optional[Tuple[str, str]]:
    """Decision D-36 (E-194): (the line, the action's text) when the selected model does not beat one
    feature alone on the same held-out rows; None when it does, or the run has no such check (a run
    saved before D-36, or one without a main feature or single-feature baseline). `rc` is
    ReferenceCheck.to_dict() (NaN as None)."""
    if not rc or not rc.get("not_better") or not rc.get("feature"):
        return None
    f = str(rc["feature"])
    main = str(rc.get("reference") or "") == "main_feature"
    who = ("the main feature %s alone" % f) if main else ("the single feature %s alone" % f)
    line = "The selected model does not beat %s: RMSE %s against %s on the same held-out rows." % (
        who, _fmt(rc.get("model_rmse")), _fmt(rc.get("reference_rmse")))
    return line, ("Use the main feature alone" if main else "Use %s alone" % f)


def feature_scatter(ctx: Any, table: Any, rows: Sequence[int], feature: str) -> Dict[str, Any]:
    """One feature against TEM over the rows a result scored (a click on its bar)."""
    import numpy as np
    df = table.df
    idx = np.asarray(rows, dtype=np.int64)
    x = np.asarray(df[feature].to_numpy()[idx], dtype=float) if feature in df.columns else np.zeros(0)
    y = np.asarray(df["TEM"].to_numpy()[idx], dtype=float)
    return {"feature": feature, "x": x, "y": y}


# ------------------------------------------------------------------------------------ compare

def compare(ctx: Any, store: Any, str_run: Dict[str, Any], die_run: Dict[str, Any]) -> Dict[str, Any]:
    """The four-way table of one scheme (ui.md 'Compare levels'); the two experiments name each other."""
    from semlab.ml import compare_levels
    lc = compare_levels(str_run["result"], die_run["result"])
    store.link_pair(str_run["exp_id"], die_run["exp_id"])
    cells = {}
    for r in lc.table.to_dict(orient="records"):
        cells[(r["trained"], r["evaluated"])] = {"r2": float(r["r2"]), "rmse": float(r["rmse"]),
                                                 "n": int(r["n_rows"])}
    sv, dv = str_run["view"], die_run["view"]
    parity = {("STR", "STR"): sv["parity"], ("STR", "DIE"): sv.get("cross_parity"),
              ("DIE", "DIE"): dv["parity"], ("DIE", "STR"): dv.get("cross_parity")}
    ss, ds = cells[("STR", "STR")], cells[("DIE", "STR")]
    words = ("With only die means of TEM, structure-level RMSE goes from %s to %s." % (_fmt(ss["rmse"]),
                                                                                       _fmt(ds["rmse"])))
    return {"label": str_run["label"], "cells": cells, "parity": parity, "words": words,
            "messages": list(lc.messages), "ids": (str_run["exp_id"], die_run["exp_id"])}


# ------------------------------------------------------------------------------------ combinations

def prepare_combinations(ctx: Any, table: Any, features: Sequence[str], config: Any, sizes: Sequence[int],
                         must: Sequence[str], n_batches: int) -> Dict[str, Any]:
    """prepare_xy (selection none) and the batches; refuses above the cap with the count, before any
    work (contracts 2.3)."""
    from semlab.ml import CombinationConfig, MlError, count_combinations, make_combination_batches, prepare_xy
    data = prepare_xy(table.df, list(features), config)
    missing = [f for f in must if f not in data.feature_names]
    if missing:
        raise MlError("Always include: %s is not usable in this table (%s)." % (
            ", ".join(missing), "; ".join("%s: %s" % (f, data.dropped_features.get(f, "not in the pool"))
                                          for f in missing)))
    combos = CombinationConfig(sizes=tuple(int(s) for s in sizes), must_include=tuple(must),
                               max_combinations=COMBO_CAP)
    n = count_combinations(len(data.feature_names), combos)
    if n > COMBO_CAP:
        raise MlError("%d combinations: more than the %d this page scores. Choose smaller sizes or fewer "
                      "features." % (n, COMBO_CAP))
    if n == 0:
        raise MlError("No combination of these sizes can be made from %d features." % len(data.feature_names))
    batches = make_combination_batches(data, config, combos, n_batches)
    return {"data": data, "batches": batches, "count": n, "combos": combos, "n_rows": int(len(data.y))}


def finish_combinations(ctx: Any, store: Any, parts: Sequence[Any], name: str, data_dict: Dict[str, Any],
                        config: Any, combos: Any) -> Dict[str, Any]:
    from semlab.ml import rank_combinations
    table = rank_combinations(list(parts))
    run_id = store.save_combinations(name, table, data_dict, config, combos)
    return {"run_id": run_id, "table": table, "rows": combo_rows(table), "scatter": combo_scatter(table),
            "note": str(table.attrs.get("note", "")), "n": int(len(table))}


def combo_rows(table: Any) -> List[Tuple[Any, ...]]:
    return [(str(r.features), int(r.k), float(r.r2), float(r.rmse), float(r.mae), float(r.alpha), int(r.rank))
            for r in table.itertuples(index=False)]


def combo_scatter(table: Any) -> Dict[str, Any]:
    """RMSE against k, the best of each size marked."""
    import numpy as np
    k = table["k"].to_numpy(dtype=float)
    rmse = table["rmse"].to_numpy(dtype=float)
    best = np.zeros(len(table), dtype=bool)
    for s in np.unique(k):
        m = np.flatnonzero(k == s)
        if m.size:
            best[m[int(np.nanargmin(rmse[m]))]] = True
    return {"k": k, "rmse": rmse, "best": best, "labels": [str(f) for f in table["features"]]}


def save_csv(ctx: Any, table: Any, path: str) -> str:
    table.to_csv(path, index=False)
    return path


# ------------------------------------------------------------------------------------ permutation

def prepare_permutation(ctx: Any, table: Any, features: Sequence[str], config: Any, n: int,
                        n_batches: int) -> Dict[str, Any]:
    from semlab.ml import make_permutation_batches, prepare_xy
    data = prepare_xy(table.df, list(features), config)
    batches = make_permutation_batches(data, config, n=n, seed=0, n_batches=n_batches)
    return {"data": data, "batches": batches, "n": int(n)}


def prepare_wafer_curve(ctx: Any, table: Any, features: Sequence[str], config: Any, n_draws: int,
                        n_batches: int) -> Dict[str, Any]:
    """Wafers needed (D-25, contracts 2.2 `wafer_curve`): the draws dealt into batches for the pool."""
    from semlab.ml import make_wafer_curve_batches, prepare_xy
    data = prepare_xy(table.df, list(features), config)
    batches = make_wafer_curve_batches(data, config, n_draws=n_draws, n_batches=n_batches)
    return {"batches": batches, "n": int(sum(len(b.draws) for b in batches)),
            "n_wafers": int(len(batches[0].wafer_names)) if batches else 0}


def finish_wafer_curve(ctx: Any, parts: Sequence[Any]) -> Dict[str, Any]:
    from semlab.ml import wafer_curve_result
    t = wafer_curve_result(parts)
    return {"k": [int(v) for v in t["k"]], "mean": [float(v) for v in t["rmse_mean"]],
            "lo": [float(v) for v in t["rmse_lo"]], "hi": [float(v) for v in t["rmse_hi"]],
            "n": [int(v) for v in t["n"]], "dies": [float(v) for v in t["dies_mean"]]}


def finish_permutation(ctx: Any, store: Any, exp_id: int, observed: float, parts: Sequence[Any]) -> Dict[str, Any]:
    import numpy as np
    from semlab.ml import permutation_result
    null = np.concatenate([np.asarray(p, dtype=float).ravel() for p in parts]) if parts else np.zeros(0)
    pr = permutation_result(float(observed), null)
    store.save_permutation(exp_id, pr)
    return {"observed": float(pr.observed_r2), "null": np.asarray(pr.null_r2, dtype=float),
            "p": float(pr.p_value), "n": int(pr.n), "exp_id": exp_id}


def stored_permutation(ctx: Any, store: Any, exp_id: int) -> Optional[Dict[str, Any]]:
    import numpy as np
    pr = store.permutation(exp_id)
    if pr is None:
        return None
    return {"observed": float(pr.observed_r2), "null": np.asarray(pr.null_r2, dtype=float),
            "p": float(pr.p_value), "n": int(pr.n), "exp_id": exp_id}


# ------------------------------------------------------------------------------------ export

def export_fold_csv(ctx: Any, store: Any, exp_id: int, folder: str) -> List[str]:
    """folds.csv and fold_features.csv of a saved experiment, written to `folder`."""
    os.makedirs(folder, exist_ok=True)
    out = []
    for name, df in (("folds.csv", store.folds(exp_id)), ("fold_features.csv", store.fold_features(exp_id))):
        p = os.path.join(folder, name)
        df.to_csv(p, index=False)
        out.append(p)
    return out


def data_dict(ws: Any, prep: Any, sem_id: int, tem_id: int, carearea: Any, tables: Dict[str, Any],
              die_features: str, pool: Sequence[str]) -> Dict[str, Any]:
    """What a saved run was fed (contracts 2.5 `data`; D-25: `sem_collection`, `sem_members`,
    `training_wafers`, `excluded_wafers` when the SEM data at hand is a collection)."""
    members = []
    by_member = {}        # type: Dict[int, List[Tuple[str, str]]]
    for w, (sid, _n) in sorted(getattr(prep, "wafer_source", {}).items()):
        by_member.setdefault(int(sid), []).append(w)
    for m in getattr(prep, "member_info", None) or []:
        d = {"id": int(m["id"]), "name": m["name"], "path": m.get("path", "")}
        try:
            st = os.stat(d["path"])
            d.update({"size": int(st.st_size), "mtime": float(st.st_mtime)})
        except (OSError, TypeError, ValueError):
            pass
        ws_ = by_member.get(int(m["id"]), [])
        if ws_:
            d["lot"], d["wafer"] = ws_[0]
        members.append(d)
    out = {"tem_dataset": {"id": int(tem_id)}, "carearea": carearea,
           "carearea_mode": "filter", "alignments": dict(tables.get("aligns") or {}),
           "image_feature_set": tables.get("image_record"), "die_features": die_features, "pair": None,
           "pool": list(pool),
           "training_wafers": list(tables.get("training_wafers") or []),
           "excluded_wafers": [list(w) for w in (tables.get("excluded_wafers") or [])]}
    if getattr(prep, "collection", None) is not None:
        out["sem_collection"] = {"id": int(prep.collection), "name": prep.name}
        out["sem_members"] = members
    else:
        sem = {"id": int(sem_id), "name": prep.name}
        if members:
            sem.update({k: v for k, v in members[0].items() if k in ("path", "size", "mtime")})
        out["sem_dataset"] = sem
    return out
