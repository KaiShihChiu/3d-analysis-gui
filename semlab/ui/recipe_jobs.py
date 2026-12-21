"""The image recipe's jobs and words for the Image features tab, step 5 "Recipe and batch" (W11-ui-recipe, D-58).

Thread jobs (`fn(ctx, ws, ...)`, nothing of Tk): the recipe list and what a recipe holds, keep / rename / delete, the plan of
a batch (which csv run, which already hold the recipe's features, which are refused and why), the preparation of one csv (the
recipe put on it, `semlab.ml.csvjob.CsvJob` built from its images) and the storing of what `semlab.ml.apply_to_csv` found, in
the order builder-ml's handoff gives: the placement and the direction, the refined points, the pooled proof, the per-site
verdicts (`missing_image_gates` merged in), the position features. The heavy part, `apply_to_csv`, runs in the process pool
(module-level in semlab.ml); no module-level import of semlab.data / semlab.ml here (the layering test).
"""
from typing import Any, Dict, List, Optional, Sequence, Tuple

MADE_BY = "recipe batch (Image features tab)"
STATES = ("done", "refused", "cancelled", "already holds")
# the words of a state that is not a result of the job
CANCELLED_WORDS = "Cancelled before this csv was finished: nothing of it was kept."


# ------------------------------------------------------------------------------------------------ the recipes
def recipe_rows(ctx: Any, ws: Any, carearea: Optional[str]) -> List[Dict[str, Any]]:
    """The kept recipes of the care area (None: every one), each as a plain row."""
    df = ws.recipes(carearea if carearea else None)
    out = []
    for r in df.itertuples():
        out.append({"name": str(r.name), "carearea": str(r.carearea), "digest": str(r.digest), "from": str(r.made_from),
                    "at": str(r.made_at), "structure": str(r.structure), "channels": str(r.channels),
                    "norm": str(r.norm), "n_rois": int(r.n_rois), "n_tables": int(r.n_tables), "n_uses": int(r.n_uses)})
    return out


def _fmt(v: Any) -> str:
    if v is None:
        return "found by the program"
    if isinstance(v, float):
        return ("%g" % v)
    return str(v)


def _box(b: Any) -> str:
    if not b:
        return "the whole image"
    return "(%s)" % ", ".join("%d" % int(v) for v in b)


def detail_lines(r: Any, users: Dict[str, List[str]]) -> List[str]:
    """What the recipe holds, in words (a list of lines), and what it does not."""
    from semlab.ui import images_jobs as ij
    fp = r.fingerprint
    pl = fp.get("placing") or {}
    rf = fp.get("refine") or {}
    ft = fp.get("features") or {}
    lines = []
    kind = {"lines": "Lines between bars", "grid": "Grid", "placed": "the placed points"}.get(str(fp.get("structure")),
                                                                                           str(fp.get("structure")))
    chan = ij.channel_label(fp.get("channel")) if fp.get("channel") else "none"
    lines.append("Structure: %s; channel %s; care area %s." % (kind, chan, r.carearea or "(none)"))
    if pl.get("roi_x") is not None or pl.get("roi_y") is not None:
        size = pl.get("image_size")
        lines.append("Placing: ROI of the x profile %s, of the y profile %s, drawn on %s images; polarity x %s, y %s; check "
                     "feature %s; pixel size %s." % (_box(pl.get("roi_x")), _box(pl.get("roi_y")),
                                                     "%d x %d" % tuple(size) if size else "?", pl.get("polarity_x") or "-",
                                                     pl.get("polarity_y") or "-", pl.get("check") or "-",
                                                     "%s nm" % _fmt(pl.get("pixel_nm")) if pl.get("pixel_nm") else
                                                     "automatic"))
    else:
        lines.append("Placing: check feature %s; pixel size %s." % (pl.get("check") or "-", "%s nm" % _fmt(
            pl.get("pixel_nm")) if pl.get("pixel_nm") else "automatic"))
    point = {"peak": "the peak top", "centre": "the geometric centre"}.get(rf.get("point"), rf.get("point") or "-")
    lines.append("Refining: point %s; strip half width %s px; least match %s; least height %s; centre level %s; smoothing "
                 "%s px; x pitch %s." % (point, _fmt(rf.get("strip_half")), _fmt(rf.get("min_match")),
                                         _fmt(rf.get("min_amp")), _fmt(rf.get("centre_level")), _fmt(rf.get("smooth_px")),
                                         _fmt(rf.get("x_pitch")) if rf.get("x_pitch") is not None else "found"))
    rois = ft.get("rois") or {}
    lines.append("Features: %d ROIs (%s); norm %s; %s." % (
        len(rois), ", ".join(sorted(rois)[:6]) + (" ..." if len(rois) > 6 else ""), ft.get("norm") or "raw",
        "differences and ratios of %d pairs" % len(ft.get("pairs") or []) if ft.get("pairs") else
        "no differences or ratios"))
    lines.append("Not in the recipe: the offset, the direction and the proof; each csv finds them again.")
    nt, nm = len(users.get("tables", [])), len(users.get("models", []))
    lines.append("Used by %d model%s and %d stored table%s." % (nm, "" if nm == 1 else "s", nt, "" if nt == 1 else "s"))
    return lines


def detail_job(ctx: Any, ws: Any, name: str) -> Dict[str, Any]:
    r = ws.recipe(name)
    if r is None:
        raise ValueError("There is no recipe named %r." % name)
    users = ws.recipe_users(r)
    return {"name": r.name, "lines": detail_lines(r, users), "users": users}


def keep_job(ctx: Any, ws: Any, name: str, did: int, ca: Optional[str]) -> Dict[str, Any]:
    r = ws.keep_recipe(name, int(did), ca, made_by=MADE_BY)
    return {"name": r.name, "digest": r.digest}


def keep_check_job(ctx: Any, ws: Any, did: int, ca: Optional[str]) -> Dict[str, Any]:
    """Whether the csv can be kept as a recipe now (the store's words when not)."""
    fn = ws.fingerprint_now(int(did), ca)
    if not fn.has_table:
        return {"ok": False, "why": "The csv keeps no image features in care area %s: compute them (Position features) "
                                    "before keeping a recipe." % (fn.carearea or "(none)")}
    if not fn.made_under_these:
        return {"ok": False, "why": str(fn.words)}
    return {"ok": True, "why": "", "digest": fn.digest}


def rename_job(ctx: Any, ws: Any, name: str, new: str) -> str:
    return ws.rename_recipe(name, new).name


def delete_job(ctx: Any, ws: Any, name: str) -> bool:
    return bool(ws.delete_recipe(name))


# ------------------------------------------------------------------------------------------------ which csv
def csv_choices_job(ctx: Any, ws: Any, carearea: Optional[str]) -> Dict[str, Any]:
    """Every SEM csv with its care areas, and the collections with their members: {"csv": [{id, name, careareas, rows,
    same}], "collections": [(name, [ids])]}. `same`: the csv has the care area."""
    from semlab.ui.project import csv_label
    sem = ws.sem_datasets()
    out = []
    for r in sem.itertuples():
        cas = [str(c) for c in (r.careareas or [])]
        out.append({"id": int(r.id), "name": csv_label(int(r.id)), "careareas": cas,
                    "rows": None if getattr(r, "n_rows", None) is None else int(r.n_rows),
                    "same": (not carearea) or carearea in cas})
    colls = []
    try:
        cl = ws.sem_collections()
        for r in cl.itertuples():
            if bool(r.builtin) or int(r.n_members or 0) < 1:
                continue
            colls.append((str(r.name), [int(m) for m in (r.members or [])]))
    except Exception:  # noqa: BLE001 - a workspace without collections still lists its csv
        pass
    return {"csv": out, "collections": colls}


def plan_job(ctx: Any, ws: Any, name: str, dids: Sequence[int], skip_holding: bool) -> Dict[str, Any]:
    """What a batch of `dids` would do: per csv `kind` 'run' | 'holds' | 'refused' and its words, and the care area's ROI set
    when the recipe's is another one (`replace`: the tables of other csv that go stale)."""
    from semlab.data.posfeat import roiset_digest
    r = ws.recipe(name)
    if r is None:
        raise ValueError("There is no recipe named %r." % name)
    rows = []
    for did in dids:
        ctx.check()
        d = int(did)
        fit = ws.recipe_fits(r, d)
        if not fit.ok:
            words = fit.words
            if fit.kind == "image size":
                words = "another image size: " + words
            rows.append({"did": d, "kind": "refused", "words": words, "stage": "input"})
            continue
        if skip_holding:
            h = ws.recipe_holds(r, d)
            if h.holds:
                rows.append({"did": d, "kind": "holds", "words": h.words, "stage": "input"})
                continue
        rows.append({"did": d, "kind": "run", "words": "", "stage": ""})
    have = ws.roi_set_record(r.carearea)
    want = roiset_digest(r.payload["roiset"])
    stale = []
    replace = have is not None and str(have.digest) != want
    if replace:
        chosen = set(int(x) for x in dids)
        sets = ws.position_feature_sets()
        from semlab.ui.project import csv_label
        for t in sets.itertuples():
            if str(t.carearea) == r.carearea and str(t.roiset_digest) != want and int(t.dataset_id) not in chosen:
                stale.append(csv_label(int(t.dataset_id)))
    return {"rows": rows, "replace": replace, "stale": stale, "carearea": r.carearea, "digest": r.digest}


# ------------------------------------------------------------------------------------------------ one csv
def guess_unit_nm(frame: Any, image_size: Sequence[int], nm_per_px: float) -> float:
    """nm per csv unit (1e3 for um, 1e6 for mm): the unit under which the site's positions span about what the image shows."""
    import numpy as np
    span = 0.0
    for c in ("XLOCAL", "YLOCAL"):
        if c in frame.columns:
            v = frame[c].to_numpy(dtype=float)
            v = v[np.isfinite(v)]
            if len(v):
                span = max(span, float(v.max() - v.min()))
    fov = float(max(image_size)) * float(nm_per_px)
    if span <= 0.0:
        return 1000.0
    best = min((1000.0, 1.0e6), key=lambda u: abs(np.log10(span * u / fov)))
    return float(best)


def __getattr__(name: str) -> Any:
    """`SAY_KEYS` is the store's (`semlab.data.rois.SAY_KEYS`, ten: per axis the places left out, the shift, the start, the start
    row, the count), read when asked: a module of the UI imports semlab.data inside functions only."""
    if name == "SAY_KEYS":
        from semlab.data.rois import SAY_KEYS
        return tuple(SAY_KEYS)
    raise AttributeError("module %r has no attribute %r" % (__name__, name))


def say_kw(args: Dict[str, Any]) -> Dict[str, Any]:
    """W15: the user's say of the recipe (the lines and gaps left out, the comb shifted, where it starts and how many teeth
    keep a peak) as `CsvJob` takes it, as it is: the keys the recipe holds, none that it does not (a recipe made before the
    say has none: the fit then decides alone)."""
    from semlab.data.rois import SAY_KEYS
    return dict((k, args[k]) for k in SAY_KEYS if k in args)


def prepare_job(ctx: Any, ws: Any, name: str, did: int, crop: int, replace_roi_set: bool = True) -> Dict[str, Any]:
    """Put the recipe on csv `did` (`apply_recipe`: its placing ROIs and the care area's ROI set) and build the job
    `apply_to_csv` takes: every site of the care area, its image of the channel (None: the site has none), the check feature's
    values at its positions. A csv the recipe does not fit comes back refused (`refused`, the words)."""
    import numpy as np
    import semlab.data.placement as arith_mod
    from semlab.data.errors import DataError
    from semlab.ml.csvjob import CsvJob, CsvSite
    from semlab.ml.posfeat import RoiSet
    from semlab.ml.profiles import arithmetic_of
    r = ws.recipe(name)
    if r is None:
        raise ValueError("There is no recipe named %r." % name)
    fit = ws.recipe_fits(r, int(did))
    if not fit.ok:
        return {"refused": ("another image size: " if fit.kind == "image size" else "") + fit.words, "stage": "input"}
    try:
        applied = ws.apply_recipe(r, int(did), made_by=MADE_BY, replace_roi_set=bool(replace_roi_set))
    except DataError as e:
        return {"refused": str(e), "stage": "input"}
    args = applied.arguments
    ca = r.carearea
    channel = str(args.get("channel") or "")
    chans = [str(c) for c in (args.get("channels") or [])] or ([channel] if channel else [])
    check = str(args.get("check") or "")
    if not check:
        return {"refused": "The recipe names no check feature: the gate has nothing to score against.", "stage": "input"}
    sites = ws.csv_sites(int(did))
    nums = sorted(int(s) for s, areas in zip(sites["SITE"].tolist(), sites["careareas"].tolist()) if ca in list(areas))
    out = []
    size = None
    first = None
    n = max(1, len(nums))
    from semlab.ui.siteimage import SiteImages, must_say, size_of
    files = SiteImages(ws, int(did), int(crop or 0))      # the images are read by the job's steps (E-615), one at a time
    from semlab.ui.placing_jobs import pos_kw
    # W15: the rows of the recipe's own choice of positions (`apply_recipe` put it on the csv), the rows the stored
    # refined points of `lines_model_from_stored(rp, rc)` are read over
    pkw = pos_kw(ws, int(did), ca)
    for i, s in enumerate(nums):                          # a loop over the sites (images)
        ctx.check()
        frame = ws.site_positions(int(did), int(s), carearea=ca, features=[check], **pkw)
        imgs = {}
        for ch in sorted(set(chans + ([channel] if channel else []))):
            try:
                a = files.get(int(s), ch)
                if size is None:
                    size = size_of(a, int(crop or 0))
            except Exception as e:  # noqa: BLE001 - a channel the site lacks: no image of it
                if must_say(e):                          # a SumEx file not kept: builder-data's sentence, as it is
                    raise
                continue
            imgs[ch] = a
        if first is None:
            first = frame
        out.append(CsvSite(int(s), frame, frame["SRCROW"].to_numpy(), frame[check].to_numpy(dtype=np.float64),
                           imgs.get(channel), imgs))
        ctx.progress((i + 1) / float(n), "site %d" % int(s))
    if size is None:
        return {"refused": "No site of csv %s has an image of the channels %s." % (r.made_from, ", ".join(chans)),
                "stage": "input"}
    pr = r.payload.get("rois")
    nm = args.get("nm_per_px")
    unit = ws.placement(int(did), ca)
    unit_nm = float(unit.unit_nm) if unit is not None and getattr(unit, "unit_nm", None) else guess_unit_nm(
        first, size, nm or 1.0)
    extra = dict(args.get("args") or {})
    kw = {"roi_x": None if pr is None or pr.get("x") is None else tuple(int(v) for v in pr["x"]),
          "roi_y": None if pr is None or pr.get("y") is None else tuple(int(v) for v in pr["y"]),
          "polarity_x": str(args.get("polarity_x") or "dark"), "polarity_y": str(args.get("polarity_y") or "bright"),
          "pixel_sizes": [float(nm)] if nm else None, "x_pitch": args.get("x_pitch"),
          # as typed (E-601): None stays automatic, a typed 0 stays 0; the store keeps the typed ones (`typed=`)
          "smooth_px": args.get("smooth_px"),
          "strip_half": float(args.get("strip_half") or 4.0), "point": str(args.get("point") or "peak"),
          "min_match": args.get("min_match"), "min_amp": args.get("min_amp"), "centre_level": args.get("centre_level"),
          "refined_only": bool(args.get("refined_only", True)), "norm": str(args.get("norm") or "raw"),
          "expect_size": None if pr is None else tuple(int(v) for v in pr["image_size"])}
    for k in ("window", "rounds", "centre_by"):
        if k in extra:
            kw[k] = extra[k]
    kw.update(say_kw(args))
    csv_name = str(ws.sem_datasets().set_index("id").loc[int(did), "name"])
    job = CsvJob(csv_name, ca, out, size,
                 arithmetic_of(arith_mod), unit_nm, check, RoiSet.from_dict(args["roiset"]), chans, channel, **kw)
    return {"job": job, "applied": applied.words, "stale": int(applied.n_tables_stale), "replaced": applied.roi_set_replaced,
            "channel": channel, "channels": chans, "unit_nm": unit_nm, "x_pitch": kw["x_pitch"],
            "typed": {"smooth_px": kw["smooth_px"], "polarity_x": kw["polarity_x"], "polarity_y": kw["polarity_y"],
                      "x_pitch": kw["x_pitch"]}}


def _gate_rows(res: Any, missing: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """The job's verdicts and the sites that have no image of a channel, one row per site (a missing image wins)."""
    rows = {}
    for g in res.gates:
        rows[int(g.site)] = {"site": int(g.site), "verdict": g.verdict, "reason": g.reason, "score": g.score,
                             "chance": g.chance, "n": g.n, "lines_found": g.lines_found, "lines_asked": g.lines_asked,
                             "decided_by": "gate"}
    for m in missing:
        old = rows.get(int(m["site"]), {})
        row = dict(old)
        row.update({"site": int(m["site"]), "verdict": "skipped", "reason": str(m["reason"]), "decided_by": "gate"})
        rows[int(m["site"])] = row
    for s, why in res.sites_skipped.items():
        if int(s) not in rows:
            rows[int(s)] = {"site": int(s), "verdict": "skipped", "reason": str(why), "decided_by": "gate"}
    return [rows[k] for k in sorted(rows)]


def store_job(ctx: Any, ws: Any, name: str, did: int, ca: str, prep: Dict[str, Any], res: Any) -> Dict[str, Any]:
    """Keep what `apply_to_csv` found. A csv the job refused keeps nothing. Order: the placement with each site's offset and
    the direction, the refined points, the pooled proof, the per-site verdicts (`missing_image_gates` merged in), the position
    features of the sites that passed. Returns the row of the result table."""
    import numpy as np
    from semlab.ui import placing_jobs as pj
    ctx.check()
    seconds = float(res.seconds.get("total", 0.0))
    base = {"did": int(did), "state": "refused", "stage": res.stage, "reason": res.reason, "done": 0, "skipped": 0,
            "score": None, "chance": None, "found": res.lines_found, "asked": res.lines_asked,
            "worst": res.worst_site, "seconds": seconds, "skipped_sites": dict(res.sites_skipped)}
    if res.state != "done":
        return base
    job = prep["job"]
    channel = prep["channel"]
    unit = None
    cand = getattr(getattr(res.fit, "scale", None), "candidate", None)
    if cand is not None and cand[1] in ("um", "mm"):
        unit = cand[1]
    if unit is None:
        unit = "um" if abs(float(prep["unit_nm"]) - 1000.0) < 1.0 else "mm" if abs(float(prep["unit_nm"]) - 1.0e6) < 1.0 \
            else float(prep["unit_nm"])
    try:
        offs = {int(f.site): (float(f.offset[0]), float(f.offset[1])) for f in res.fit.sites
                if np.isfinite(np.asarray(f.offset, dtype=float)).all()}
        pj.store_job(ctx, ws, int(did), ca, res.fit.placement, "recipe %s" % name, offs, None, unit)
        pj.direction_store_job(ctx, ws, int(did), ca, res.fit.direction, MADE_BY)
        ctx.check()
        cols = list(getattr(res.fit, "columns", None) or [])
        csites = [int(f.site) for f in res.fit.sites]
        rp = pj.store_refined_job(ctx, ws, int(did), ca, res.refined, channel, offs, cols, csites, prep.get("x_pitch"),
                                  typed=prep.get("typed"))
        ws.set_placement_proof(int(did), ca, res.proof, None, accepted_by="auto", channel=channel,
                               refined=channel, made_by=MADE_BY)
        missing = []
        for ch in sorted(set([channel] + list(prep["channels"]))):
            missing.extend(ws.missing_image_gates(int(did), ca, ch))
        gates = _gate_rows(res, missing)
        ws.set_site_gates(int(did), ca, gates, made_by=MADE_BY)
        ctx.check()
        left = set(int(g["site"]) for g in gates if g["verdict"] == "skipped")
        pf = res.features
        ws.set_position_features(int(did), ca, pf.table, signature=pf.signature, refined=str(rp.digest), made_by=MADE_BY)
    except Exception as e:  # noqa: BLE001 - the store's words, said as the csv's refusal
        if type(e).__name__ == "Cancelled":
            raise
        base.update({"state": "refused", "stage": "store", "reason": "Nothing of the csv could be kept: %s" % e})
        return base
    skipped = dict((int(g["site"]), str(g["reason"])) for g in gates if g["verdict"] == "skipped")
    done = [int(g["site"]) for g in gates if g["verdict"] == "passed" and int(g["site"]) not in left]
    scored = [g for g in gates if g.get("score") is not None]
    p = res.proof
    base.update({"state": "done", "stage": "features", "done": len(done), "skipped": len(skipped), "skipped_sites": skipped,
                 "score": None if p is None else float(p.score), "chance": None if p is None else float(p.chance),
                 "reason": "%d of %d sites done%s" % (len(done), len(gates), "" if not skipped else ", %d skipped" % len(
                     skipped))})
    holds = ws.recipe_holds(name, int(did))
    base["holds"] = bool(holds.holds)
    base["holds_words"] = holds.words
    del scored
    return base


def holds_row(ctx: Any, ws: Any, name: str, did: int) -> Dict[str, Any]:
    """The row of a csv that already holds the recipe's features: what its kept gate says of the sites."""
    ca = ws.recipe(name).carearea
    t = ws.position_features(int(did), ca)
    sk = dict(t.skipped) if t is not None else {}
    n_pass = len(t.sites) if t is not None else 0
    h = ws.recipe_holds(name, int(did))
    score = chance = None
    pr = getattr(ws.placement_accepted(int(did), ca), "proof", None)
    if pr is not None:
        score, chance = abs(float(pr.r)), float(pr.chance)
    return {"did": int(did), "state": "already holds", "stage": "", "reason": h.words, "done": n_pass, "skipped": len(sk),
            "score": score, "chance": chance, "found": None, "asked": None, "worst": None, "seconds": 0.0,
            "skipped_sites": sk}


def skipped_rows(row: Dict[str, Any]) -> List[Tuple[int, str]]:
    return sorted((int(s), str(w)) for s, w in (row.get("skipped_sites") or {}).items())


def summary_words(rows: Sequence[Dict[str, Any]], seconds: float) -> str:
    n = len(rows)
    by = dict((s, sum(1 for r in rows if r["state"] == s)) for s in STATES)
    return "Finished: %d csv, %d done, %d refused, %d cancelled, %d already hold%s; %.1f s." % (
        n, by["done"], by["refused"], by["cancelled"], by["already holds"], "s" if by["already holds"] == 1 else "", seconds)
