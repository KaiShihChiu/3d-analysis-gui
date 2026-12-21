"""The jobs of the Images tab's page "Features at the positions" (W8-ui-position-features part C; D-50 part C, D-51,
D-53; contracts 1.7 "Image features at the positions, kept" and 2.7 `semlab.ml.posfeat`).

Thread jobs (`fn(ctx, ...)`) read and write the workspace and build the process jobs of semlab.ml; nothing here
touches a widget. semlab.data and semlab.ml do not import each other: the window hands the ROI set between them as its
dict, the feature table as it is.

- `book_job`: what the page offers for one csv: its care areas, sites, channels, and per care area the placement and
  its unit, the proof (`placement_accepted`), the ROI set kept, the refined sets and the feature table kept (or why it
  does not hold);
- `mean_job`: the mean structure of the care area at its stored refined points (the best point at its middle pixel),
  as a picture, with the placement's pixels per nm;
- `roiset_of`: the ROI set of boxes drawn on that picture (`roi_from_pixels`), `boxes_px`: a kept set drawn back;
- `feature_build_job` (the request of `position_features`, the images read here), `store_features_job` (kept with
  `set_position_features`; the correlation request built), `rows_job` (the tables' rows).
"""
from typing import Any, Dict, List, Optional, Sequence, Tuple

MEAN_CONTRAST_DEFAULT = (0.0, 100.0)    # the mean structure's picture: its own range, as before the slider (W15 C)
NORMS = (("raw", "Raw gray levels"), ("ref_sub", "Less the reference ROI"),
         ("ref_scale", "Less the reference, over its spread"), ("ratio", "Ratios of the pairs only"))
MADE_BY = "semlab.ml.posfeat 1 (Images tab)"


class Refused(Exception):
    """A refusal said in words (nothing failed): the page shows it where the result would stand."""


def _stale_words(ws: Any, did: int, ca: str) -> Dict[str, Any]:
    """The feature table kept for csv `did` and care area `ca`: holds, stale (why: the placement, the ROI set, the
    refinement, an image, ...), or none."""
    try:
        st = ws.position_features(int(did), ca)
    except Exception as e:  # noqa: BLE001 - said, not fatal
        return {"kept": False, "stale": "", "words": "The kept features cannot be read: %s" % e, "columns": 0}
    if st is None:
        return {"kept": False, "stale": "", "words": "No features kept for care area %s yet." % (ca or "(none)"),
                "columns": 0}
    return {"kept": True, "stale": str(st.stale or ""), "columns": len(st.columns), "n_rows": int(st.n_rows),
            "words": str(st.words or "") or ("%d features at %d positions kept (%s)." % (
                len(st.columns), int(st.n_rows), st.set_at))}


def book_job(ctx: Any, ws: Any, did: int) -> Dict[str, Any]:
    """What the page offers for csv `did` (see the module)."""
    from semlab.ui import placing_jobs as pj
    b = pj.book_job(ctx, ws, int(did))
    per = {}
    try:
        rs = ws.refined_sets(int(did))
    except Exception:  # noqa: BLE001 - no refinement table: none refined
        rs = None
    for ca in b["careareas"]:
        ctx.check()
        p = b["placements"].get(ca)
        proof = ws.placement_accepted(int(did), ca) if p is not None else None
        refined = None
        if rs is not None and len(rs):
            sel = rs.loc[rs["carearea"] == ca]
            if len(sel):
                use = sel.loc[sel["used"]] if sel["used"].any() else sel
                r = use.iloc[0]
                refined = {"channel": str(r["channel"]), "stale": str(r["stale"] or ""),
                           "n_positions": int(r["n_positions"])}
        per[ca] = {"placement": p, "unit_nm": None if p is None else getattr(p, "unit_nm", None),
                   "accepted": bool(proof.accepted) if proof is not None else False,
                   "proof_words": str(proof.words) if proof is not None else
                   "No placement stored for care area %s: place the positions first (Place)." % (ca or "(none)"),
                   "roiset": ws.roi_set(ca), "refined": refined, "kept": _stale_words(ws, int(did), ca)}
    b["areas"] = per
    return b


def pitch_of_points(positions: Any, refined_px: Any, found: Any) -> Tuple[float, float]:
    """The pitch on the image (along its x, along its y) from the refined points themselves: per csv row (and per
    column) the mean of its found points; the median step between neighbouring rows (columns) along the image axis
    it runs on. The csv's own spacing is approximate (the owner): the image's structures say the pitch."""
    import numpy as np
    pts = np.asarray(refined_px, dtype=float)
    ok = np.asarray(found, dtype=bool) & np.isfinite(pts).all(axis=1)
    out = [float("nan"), float("nan")]
    for lab in ("ROW", "COL"):
        v = positions[lab].to_numpy()
        keys = sorted(set(int(k) for k in v[ok] if int(k) >= 0))
        if len(keys) < 2:
            continue
        means = np.array([pts[ok & (v == k)].mean(axis=0) for k in keys])
        steps = np.abs(np.diff(means, axis=0)) / np.maximum(np.diff(np.array(keys, dtype=float)), 1.0)[:, None]
        med = np.median(steps, axis=0)
        ax = int(np.argmax(med))
        out[ax] = float(med[ax])
    if not out[0] == out[0]:
        out[0] = out[1]
    if not out[1] == out[1]:
        out[1] = out[0]
    return out[0], out[1]


def mean_job(ctx: Any, ws: Any, did: int, ca: str, crop: int) -> Dict[str, Any]:
    """The mean structure of care area `ca` at its stored refined points, the best point of every structure at its
    middle pixel (`origin`): {mean, picture, origin, channel, matrix, unit_nm, pitch, px_per_nm (x, y), size}."""
    import numpy as np
    from semlab.ml.profiles import roi_profiles
    from semlab.ml.refine import mean_structure
    p = ws.placement(int(did), ca)
    if p is None:
        raise Refused("No placement stored for care area %s: place the positions first (Place)." % (ca or "(none)"))
    from semlab.ui.placing_jobs import pos_kw
    pkw = pos_kw(ws, int(did), ca)              # W15: the structure feature's rows, as the Place page read them
    rp = ws.refined_points(int(did), ca, **pkw)
    if rp is None or not rp.sites:
        raise Refused("No refined points kept for care area %s: refine them first (Place, Refine)." % (ca or "(none)"))
    ch = rp.channel
    imgs, pts = [], []
    sites = sorted(int(s) for s in rp.sites)
    pitch = None
    for i, s in enumerate(sites):                           # a loop over the sites (images)
        ctx.check()
        r = rp.sites[s]
        found = np.asarray(r.found, dtype=bool) & np.isfinite(np.asarray(r.refined_px, dtype=float)).all(axis=1)
        if not found.any():
            continue
        imgs.append(ws.read_channel(int(s), ch, dataset_id=int(did), crop_bottom=int(crop or 0)))
        pts.append(np.asarray(r.refined_px, dtype=float)[found])
        if pitch is None:
            pitch = pitch_of_points(ws.site_positions(int(did), int(s), carearea=ca, **pkw), r.refined_px, r.found)
        ctx.progress((i + 1) / float(len(sites)), "site %d" % s)
    if not imgs:
        raise Refused("No refined point was found on any site of care area %s." % (ca or "(none)"))
    pol = roi_profiles(imgs[0]).polarity_guess
    ms = mean_structure(imgs, pts, pitch, pol, None, ch)
    from semlab.ui.placing_jobs import structure_picture
    a = np.asarray(p.matrix(), dtype=float)
    unit = getattr(p, "unit_nm", None)
    ppn = None
    if unit:
        q = np.abs(a) / float(unit)
        ppn = (float(q[0].max()), float(q[1].max()))
    return {"mean": ms, "picture": structure_picture(ms), "origin": tuple(float(v) for v in ms.origin),
            "channel": ch, "matrix": a, "unit_nm": unit, "pitch": pitch, "px_per_nm": ppn,
            "size": (int(ms.image.shape[1]), int(ms.image.shape[0])), "n_used": int(ms.n_used),
            "carearea": ca, "dataset_id": int(did)}


def restretch_mean_job(ctx: Any, mean: Any, lo: float, hi: float, key: Any = None) -> Dict[str, Any]:
    """[thread] The mean structure's picture again between the `lo` and `hi` percentiles (the picture only)."""
    from semlab.ui.placing_jobs import structure_picture
    return {"image": structure_picture(mean, lo, hi), "lo": float(lo), "hi": float(hi), "key": key}


def patch_nm(mean: Dict[str, Any]) -> Tuple[float, float]:
    """The mean structure's picture in nm (width, height): the patch every ROI must lie in."""
    w, h = mean["size"]
    kx, ky = mean["px_per_nm"]
    return float(w) / kx, float(h) / ky


def roiset_of(mean: Dict[str, Any], boxes: Sequence[Tuple[str, Sequence[float]]], reference: str = "",
              pairs: bool = False) -> Any:
    """The RoiSet of `boxes` [(name, (c0, r0, c1, r1) drawn on the mean's picture, pixel edges as MarkedImage gives
    them)] relative to the best point (the picture's origin), in nm along the csv's axes; `pairs`: a difference and a
    ratio of every two boxes in their order. MlError when the set cannot be used (its problems said)."""
    from semlab.ml.posfeat import RoiSet, roi_from_pixels
    if not mean.get("unit_nm"):
        raise Refused("The csv's unit is not known (um or mm): store the placement with its unit first (Place).")
    ox, oy = mean["origin"]
    rois = []
    for name, b in boxes:
        rel = (float(b[0]) - 0.5 - ox, float(b[1]) - 0.5 - oy, float(b[2]) - 0.5 - ox, float(b[3]) - 0.5 - oy)
        rois.append(roi_from_pixels(str(name), rel, mean["matrix"], float(mean["unit_nm"])))
    names = [str(n) for n, _b in boxes]
    prs = tuple((names[i], names[j]) for i in range(len(names)) for j in range(i + 1, len(names))) if pairs else ()
    rs = RoiSet(str(mean["carearea"]), patch_nm(mean), tuple(rois), reference if reference in names else "", prs)
    return rs.check()


def boxes_px(mean: Dict[str, Any], roiset: Dict[str, Any]) -> List[Tuple[str, Tuple[float, float, float, float]]]:
    """A kept ROI set drawn back on the mean's picture: [(name, (c0, r0, c1, r1) pixel edges)]."""
    from semlab.ml.posfeat import RoiSet
    if not roiset or not mean.get("unit_nm"):
        return []
    rs = RoiSet.from_dict(roiset)
    ox, oy = mean["origin"]
    out = []
    for rp in rs.to_pixels(mean["matrix"], float(mean["unit_nm"])):
        c0, r0, c1, r1 = rp.span_px
        out.append((rp.name, (c0 + ox + 0.5, r0 + oy + 0.5, c1 + ox + 0.5, r1 + oy + 0.5)))
    return out


def keep_roiset_job(ctx: Any, ws: Any, ca: str, roiset: Any) -> Dict[str, Any]:
    rec = ws.set_roi_set(ca, roiset.to_dict(), made_by="Images tab")
    return {"carearea": ca, "digest": str(rec.digest), "roiset": roiset.to_dict()}


def feature_build_job(ctx: Any, ws: Any, did: int, ca: str, channels: Sequence[str], norm: str, crop: int,
                      name: str) -> Dict[str, Any]:
    """The request of `position_features`: refused (Refused, the proof's words) while no placement proof is accepted;
    every site of the stored refined set with its placed points, refined points, found flags and images."""
    import numpy as np
    from semlab.ml.posfeat import FeatureJob, FeatureSite, RoiSet
    from semlab.ui.placing_jobs import placed
    proof = ws.placement_accepted(int(did), ca)
    if not proof.accepted:
        raise Refused(str(proof.words))
    rsd = ws.roi_set(ca)
    if not rsd:
        raise Refused("No ROI set kept for care area %s: draw the ROIs on the mean structure and keep them." % ca)
    p = ws.placement(int(did), ca)
    if not getattr(p, "unit_nm", None):
        raise Refused("The csv's unit is not known (um or mm): store the placement with its unit first (Place).")
    from semlab.ui.placing_jobs import pos_kw
    pkw = pos_kw(ws, int(did), ca)              # W15: the structure feature's rows, as the Place page read them
    rp = ws.refined_points(int(did), ca, **pkw)
    if rp is None or not rp.sites:
        raise Refused("No refined points kept for care area %s: refine them first (Place, Refine)." % ca)
    if rp.stale:
        raise Refused("The refined points of care area %s no longer hold: %s" % (ca, rp.stale))
    offs = ws.site_offsets(int(did), ca)
    own = {int(s): (float(x), float(y)) for s, x, y in zip(offs["site"], offs["offset_x"], offs["offset_y"])}
    from semlab.ui.siteimage import SiteImages, must_say, size_of
    files = SiteImages(ws, int(did), int(crop or 0))      # functions: the feature step reads each file (E-615)
    sites = []
    order = sorted(int(s) for s in rp.sites)
    for i, s in enumerate(order):                         # a loop over the sites (images)
        ctx.check()
        r = rp.sites[s]
        pos = ws.site_positions(int(did), int(s), carearea=ca, **pkw)
        imgs = {}
        size = None
        for ch in channels:
            try:
                a = files.get(int(s), ch)
                if size is None:
                    size = size_of(a, int(crop or 0))
            except Exception as e:  # noqa: BLE001 - a channel the site lacks: its values NaN ('no_image')
                if must_say(e):                          # a SumEx file not kept: builder-data's sentence, as it is
                    raise
                continue
            imgs[ch] = a
        if size is None:
            continue
        sites.append(FeatureSite(int(s), pos["SRCROW"].to_numpy(), placed(pos, p, size, own.get(int(s))),
                                 np.asarray(r.refined_px, dtype=float), np.asarray(r.found, dtype=bool), imgs))
        ctx.progress((i + 1) / float(len(order)), "site %d" % s)
    if not sites:
        raise Refused("No site of care area %s has an image of the channels asked." % ca)
    job = FeatureJob(sites, list(channels), RoiSet.from_dict(rsd), np.asarray(p.matrix(), dtype=float),
                     float(p.unit_nm), proof, norm, True, name)
    return {"job": job, "refined": str(rp.digest), "dataset_id": int(did), "carearea": ca}


def store_features_job(ctx: Any, ws: Any, did: int, ca: str, pf: Any, refined: str) -> Dict[str, Any]:
    """Keep the features (`set_position_features`) and build the correlation request against the csv's own
    features of the same rows."""
    import pandas as pd
    from semlab.ml.posfeat import CorrelationJob
    from semlab.ui.placing_jobs import csv_features
    from semlab.ui.placing_jobs import keep_choice
    keep_choice(ws, did, ca)                    # W15: the rows the features were read on are fingerprinted
    st = ws.set_position_features(int(did), ca, pf.table, signature=pf.signature, refined=refined, made_by=MADE_BY)
    ctx.check()
    feats = csv_features(ws, int(did), ca)
    parts = []
    from semlab.ui.placing_jobs import pos_kw
    pkw = pos_kw(ws, int(did), ca)
    for s in sorted(set(int(v) for v in pf.table["SITE"].tolist())):
        fr = ws.site_positions(int(did), int(s), carearea=ca, features=feats, **pkw)
        parts.append(fr[["SRCROW"] + feats])
    csv = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame({"SRCROW": []})
    return {"stored": st, "corr": CorrelationJob(pf.table, csv, list(feats)), "kept": _stale_words(ws, int(did), ca)}


def _f(v: Any, fmt: str = "%.3f") -> str:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return str(v)
    return "-" if x != x else fmt % x


def rows_job(ctx: Any, what: str, df: Any) -> List[Tuple[Any, ...]]:
    """The rows of the correlation table ('corr': image_feature, against, feature, r, n, n_sites, chance, above) or
    of the jump table ('jump': feature, share, expected, n, n_sites, jumps), as text, sorted as the tables are."""
    out = []
    if df is None or not len(df):
        return out
    if what == "corr":
        for r in df.itertuples(index=False):
            partner = str(r.feature) if str(r.against) == "csv" else "%s %s" % (r.against, r.feature)
            out.append((str(r.image_feature), partner, _f(r.r, "%+.3f"), int(r.n), _f(r.chance),
                        "yes" if bool(r.above) else ""))
    else:
        for r in df.itertuples(index=False):
            out.append((str(r.feature), _f(r.share), _f(r.expected), int(r.n), "jumps" if bool(r.jumps) else ""))
    return out


# -- W9-ui-tem-correlations: the image features and the csv's own (reference rows) against TEM, on the same rows

TEM_SENTENCE = ("A screen, not a proof: an ROI chosen by this number is judged by the Model tab's validation "
                "(LOWO, LODO, LOFO).")
POINT_READ = {"peak": "peak top", "centre": "geometric centre"}


def check_feature(ws: Any, did: int, ca: str, tem_id: Optional[int] = None) -> str:
    """The csv feature the placement worked with ('' when none is told): the one the TEM alignment in use was found
    with, else the lines' direction was decided against, else the accepted placement score was made against
    (W10-ui-polish: the placement score may use another feature than the direction and the alignment do)."""
    from semlab.ui.placing_jobs import csv_features
    feats = csv_features(ws, int(did), ca)
    check = ""
    for ask in ("alignment", "direction", "proof"):
        try:
            if ask == "proof":
                pr = ws.placement_proof(int(did), ca)
                check = str(pr.check or "") if pr is not None else ""
            elif ask == "direction":
                d = ws.direction(int(did), ca)
                check = str(d.check or "") if d is not None else ""
            elif tem_id is not None:
                rows = ws.alignment_rows(int(tem_id), int(did), ca)
                named = [str(f) for f in rows["feature"].tolist() if str(f) in feats] if len(rows) else []
                check = named[0] if named else ""
        except Exception:  # noqa: BLE001 - none kept under this ask: the next
            check = ""
        if check in feats:
            return check
    return ""


def reference_features(ws: Any, did: int, ca: str, tem_id: Optional[int] = None) -> List[str]:
    """The csv's own features that stand as reference rows: the check feature first (`check_feature`), then the other
    GL columns in the csv's order."""
    from semlab.ui.placing_jobs import csv_features
    feats = csv_features(ws, int(did), ca)
    gl = [f for f in feats if f.upper().startswith("GL")]
    check = check_feature(ws, int(did), ca, tem_id)
    out = [check] if check else []
    return out + [f for f in gl if f not in out]


def short_reason(reason: str) -> str:
    """The few words a cell says when there is no TEM to compare with (the whole reason stands under the table)."""
    r = str(reason or "")
    for lead, short in (("No TEM is chosen", "no TEM chosen"), ("No alignment is in use", "no alignment"),
                        ("The TEM dataset has no value", "TEM of another csv"),
                        ("The alignment in use places no TEM", "no TEM on a row"), ("No row has a value", "no common row")):
        if r.startswith(lead):
            return short
    return "no TEM rows" if r else ""


def tem_build_job(ctx: Any, ws: Any, did: int, ca: str, tem_id: Optional[int], where: Any = None) -> Dict[str, Any]:
    """The table of the csv's features and the kept image features against TEM, all on the same rows (`tem_common_rows`
    under the alignment in use; nothing is searched). {meta, job}: `job` the `CorrelationJob` of those rows (None when
    no row has TEM and every column: the `reason` says why), `meta` what the page shows (the rows' order, the point each
    image feature is read at, the one n, the alignment's words, the scope's Rows condition `where` it was read under:
    W14-ui-follow-ups, D-48). A condition that keeps no row, or names a column the csv lacks, raises the data layer's
    sentence (WorkspaceError, DataError): the page shows it as it is."""
    import numpy as np
    import pandas as pd
    from semlab.data import WorkspaceError
    from semlab.ml.posfeat import CorrelationJob
    from semlab.ui.project import where_kw
    from semlab.ui.rows import clean_where, where_words
    wk = where_kw(where)
    refs = reference_features(ws, int(did), ca, tem_id)
    check = check_feature(ws, int(did), ca, tem_id)
    note, img, point, structure = "", [], "", ""
    try:
        rp = ws.refined_points(int(did), ca, align=False)       # only the structure and the point are named here
    except Exception:  # noqa: BLE001 - none kept: no point to name
        rp = None
    if rp is not None:
        structure = str(rp.structure)
        point = POINT_READ.get(str(rp.point), "refined point") if structure == "lines" else "refined point"
    try:
        pf = ws.position_features(int(did), ca)
    except Exception as e:  # noqa: BLE001 - said
        pf, note = None, "The image features cannot be read: %s" % e
    if pf is None and not note:
        note = "No image features are kept for care area %s (Compute features)." % (ca or "(none)")
    elif pf is not None and pf.stale:
        note = "The image features kept no longer hold: %s" % pf.stale
    elif pf is not None:
        img = [str(c) for c in pf.columns if str(c) not in ("SRCROW", "SITE")]
        if pf.refined_point and structure == "lines":
            point = POINT_READ.get(str(pf.refined_point), point)
    ctx.check()
    cols = refs + img
    tr = None
    if cols:
        try:
            tr = ws.tem_common_rows(tem_id, int(did), cols, ca, **wk)
        except WorkspaceError as e:
            if img:
                note, img = str(e), []
                cols = list(refs)
                tr = ws.tem_common_rows(tem_id, int(did), cols, ca, **wk) if cols else None
            else:
                raise
    if tr is None:
        s = ws.tem_by_row(tem_id, int(did), ca, **wk)
        meta_reason, n, align, warn = str(s.attrs["reason"]) or "The csv has no feature to compare with TEM.", 0, \
            list(s.attrs["alignment"]), list(s.attrs["warnings"])
        counts, with_tem = {}, {}
        said = where_words(where)
    else:
        meta_reason, n, align, warn = str(tr.reason), int(tr.n), list(tr.alignment), list(tr.warnings)
        counts, with_tem = dict(tr.counts), dict(tr.with_tem)
        said = str(tr.where_words)
    meta = {"dataset_id": int(did), "carearea": ca, "tem_id": tem_id, "refs": refs, "check": check, "img": img, "cols": cols,
            "n": n, "reason": meta_reason if n == 0 else "", "alignment": align, "warnings": warn, "note": note,
            "point": point, "structure": structure, "counts": counts, "with_tem": with_tem,
            "where": clean_where(where), "where_words": said}
    job = None
    if tr is not None and n > 0:
        rows = tr.rows
        f = pd.DataFrame({"SRCROW": rows.index.to_numpy(dtype=np.int64), "SITE": np.zeros(len(rows), dtype=np.int64)})
        for c in cols:
            f[c] = rows[c].to_numpy(dtype=np.float64)
        meta["spread"] = dict((c, bool(np.nanstd(rows[c].to_numpy(dtype=np.float64)) > 0)) for c in cols)
        job = CorrelationJob(f, pd.DataFrame({"SRCROW": f["SRCROW"].to_numpy()}), [],
                             tem=pd.Series(rows["TEM"].to_numpy(dtype=np.float64), index=rows.index),
                             tem_validated=np.zeros(len(f), dtype=bool), image_features=list(cols), pool="all")
    return {"meta": meta, "job": job}


EMPTY_NO_TEM = "Choose a TEM in the data scope: the features against it come here"
EMPTY_NO_ROW = 'The Rows condition keeps no row of this csv: change or clear "Rows" in the data scope'
EMPTY_NO_COLUMN = 'The Rows condition names a column this csv lacks: change or clear "Rows" in the data scope'


def tem_empty_text(tem_id: Optional[int], meta: Optional[Dict[str, Any]] = None, exc: Any = None,
                   where: Any = None) -> str:
    """What the empty TEM table says (W14-ui-small-fixes), by what is the case: no TEM chosen (`EMPTY_NO_TEM`); the scope's
    Rows condition keeps no row (`EMPTY_NO_ROW`) or names a column the csv lacks (`EMPTY_NO_COLUMN`), both said to change or
    clear it; any other reason is the job's own (`meta["reason"]`: no alignment in use, the TEM of another csv, no row with
    every column) or the error's."""
    from semlab.data import DataError, WorkspaceError
    if tem_id is None:
        return EMPTY_NO_TEM
    if exc is not None:
        if where and isinstance(exc, WorkspaceError):
            return EMPTY_NO_ROW
        if where and isinstance(exc, DataError):
            return EMPTY_NO_COLUMN
        return "Not read: %s" % exc
    if meta is not None and int(meta["n"]) == 0:
        return str(meta["reason"] or "No row has TEM.")
    return EMPTY_NO_TEM


def tem_rows_job(ctx: Any, meta: Dict[str, Any], df: Any) -> Dict[str, Any]:
    """The rows of the TEM table (`CorrelationTable.table` of the common rows, or none when no row has TEM): the csv's
    reference rows first (the check feature first), then the image features by |r|. [(feature, read at, r, n, chance,
    above)] as text, and the same as numbers (`numbers`) for the tests."""
    rows, nums = [], []
    got = {}
    if df is not None and len(df):
        for r in df.itertuples(index=False):
            got[str(r.image_feature)] = (float(r.r), int(r.n), float(r.chance), bool(r.above))
    why = short_reason(meta["reason"])
    n = int(meta["n"])
    imgs = sorted(meta["img"], key=lambda c: -(abs(got[c][0]) if c in got and got[c][0] == got[c][0] else -1.0))
    for c in list(meta["refs"]) + imgs:
        is_img = c in meta["img"]
        read = ("image, %s" % meta["point"] if meta["point"] else "image") if is_img else (
            "csv (check feature)" if c == meta.get("check") else "csv (reference)")
        if n == 0:
            rows.append((c, read, why, "-", "-", ""))
            nums.append((c, read, float("nan"), 0, float("nan"), False))
            continue
        r, nn, ch, above = got.get(c, (float("nan"), 0, float("nan"), False))
        if r != r:
            rows.append((c, read, "-", n, "-", "no spread" if not meta.get("spread", {}).get(c, True) else "too few"))
        else:
            rows.append((c, read, _f(r, "%+.3f"), nn, _f(ch), "yes" if above else ""))
        nums.append((c, read, r, nn, ch, above))
    return {"rows": rows, "numbers": nums}


def rows_head(meta: Dict[str, Any]) -> str:
    """The rows the table was read on, in words, and its one n: "Rows: SITE = 1, 2; n = 412" (D-48);
    "Rows: all rows of the care area; n = 412" without a condition."""
    said = "all rows of the care area" if not meta.get("where") else str(meta.get("where_words") or "")
    return "Rows: %s; n = %d" % (said, int(meta["n"]))


def tem_words(meta: Dict[str, Any]) -> str:
    """The table's head line: the rows condition and the one n (`rows_head`), or why there is none, with the alignment's
    label and what was left out. One fixed line on the page (cut, the whole in its tip)."""
    n = int(meta["n"])
    head = rows_head(meta)
    if n == 0:
        out = "%s. %s" % (head, meta["reason"] or "No TEM rows.")
    else:
        out = "%s positions with TEM" % head
        if meta["alignment"]:
            out += " (alignment: %s)" % "; ".join(str(a[1]) for a in meta["alignment"][:2])
        out += "."
    if meta["note"]:
        out += " Image features left out: %s" % meta["note"]
    if meta["warnings"] and n:
        out += " " + str(meta["warnings"][0])
    return out
