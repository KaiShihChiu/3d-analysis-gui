"""The Images tab's work off the Tk thread (ui.md 7; contracts 1.7, 2.4). Thread jobs take `ctx` first;
the process-map functions are semlab.data / semlab.ml functions bound with functools.partial.

No module-level import of semlab.data/ml, numpy or pandas (tests/ui/test_layering.py).
"""
import os
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

# ------------------------------------------------------------------------------------- channels (D-15)

_TOPO = re.compile(r"^topo(\d+)$", re.I)


def channel_label(channel: str) -> str:
    """How the owner names a channel, the ONE function every screen goes through (D-59): BSE for `internal`,
    SE <N> for `topo<N>`, SumEx for `sumExternal`, else its own name. The stored names do not change."""
    c = str(channel or "")
    if c.lower() == "internal":
        return "BSE"
    if c.lower() == "sumexternal":
        return "SumEx"
    m = _TOPO.match(c)
    if m:
        return "SE %d" % int(m.group(1))
    return c or "-"


def channel_labels(channels: List[str]) -> List[str]:
    """The labels of several channels, each told apart: two channels that would both read "SE 1"
    (`topo1` from one rule, `TOPO1` from another) carry their own name in brackets."""
    labels = [channel_label(c) for c in channels]
    seen = {}   # type: Dict[str, int]
    for lab in labels:
        seen[lab] = seen.get(lab, 0) + 1
    return [lab if seen[lab] == 1 or lab == str(c) else "%s (%s)" % (lab, c)
            for c, lab in zip(channels, labels)]


def channel_tip(channel: str, path: str = "") -> str:
    """The word of the file name the channel comes from (the tooltip of its button); SumEx names its file when
    the scan wrote it (`path`), else says it is the mean of the four Topography images."""
    c = str(channel or "")
    if c.lower() == "sumexternal":
        if path:
            return "SumEx: the file %s (the mean of the four Topography images)" % os.path.basename(path)
        return "SumEx: the mean of the four Topography images (no file yet: read from the four)"
    if c.lower() == "internal":
        return "BSE: files named with Internal"
    m = _TOPO.match(c)
    if m:
        return "SE %d: files named with Topography%d" % (int(m.group(1)), int(m.group(1)))
    return "%s: named by the project's own image pattern" % c


def channel_order(channel: str) -> Tuple[int, int, str]:
    c = str(channel or "")
    if c.lower() == "internal":
        return (0, 0, c)
    if c.lower() == "sumexternal":
        return (3, 0, c)
    m = _TOPO.match(c)
    if m:
        return (1, int(m.group(1)), c)
    return (2, 0, c.lower())


def folder_label(lot: str, wafer: str, folder: str) -> str:
    """"LOT01 / W03", or "(no wafer) scans\\x" with the last two parts of the path."""
    if wafer:
        from semlab.ui.project import wafer_label      # D-49: the csv's display name when it has one
        return wafer_label(lot, wafer)
    parts = [p for p in re.split(r"[\\/]+", str(folder)) if p]
    return "(no wafer) %s" % "\\".join(parts[-2:])


# -------------------------------------------------------------------------------------- the overview

def overview_job(ctx: Any, ws: Any) -> Dict[str, Any]:
    """The image folders with lot, wafer, count and whether the wafer was guessed; the channels the
    registered images have (with counts); the files found that match no pattern; the known wafers."""
    folders = ws.image_folders()
    imgs = ws.images()
    ctx.check()
    rows = []
    for r in folders.itertuples(index=False):
        folder, n, lot, wafer, source = r[0], int(r[1]), str(r[2] or ""), str(r[3] or ""), str(r[4] or "")
        if n <= 0:
            continue
        did = r[5] if len(r) > 5 else None
        rows.append({"folder": str(folder), "n": n, "lot": lot, "wafer": wafer,
                     "guessed": bool(wafer) and source != "user", "source": source,
                     "label": folder_label(lot, wafer, str(folder)),
                     # D-50 (W8-ui-image-positions): the csv the folder belongs to, and how ('none', 'path', 'user')
                     "dataset_id": None if did is None or did != did else int(did),
                     "dataset_name": str(r[6] or "") if len(r) > 6 else "",
                     "dataset_source": str(r[8] or "none") if len(r) > 8 else "none"})
    counts = {}   # type: Dict[str, int]
    if len(imgs):
        for ch, n in imgs.groupby("channel", observed=True).size().items():
            counts[str(ch)] = int(n)
    channels = sorted(counts, key=channel_order)
    unmatched = 0
    try:
        um = ws.files(kind="image_unmatched")
        unmatched = int((um["status"] != "missing").sum()) if len(um) else 0
    except Exception:  # noqa: BLE001 - only the empty state's count
        unmatched = 0
    w = ws.wafers()
    known = sorted(set((str(a), str(b)) for a, b in zip(w["LOTID"], w["WAFERID"]))) if len(w) else []
    d = ws.sem_datasets()
    csvs = [(int(i), str(nm)) for i, nm in zip(d["id"], d["name"])] if len(d) else []
    return {"folders": rows, "channels": [(c, lab, counts[c]) for c, lab in zip(channels, channel_labels(channels))],
            "csvs": csvs, "n_images": int(len(imgs)), "unmatched": unmatched, "known": known,
            "lots": sorted(set(a for a, _ in known) - {""}), "wafers": sorted(set(b for _, b in known) - {""})}


def empty_text(n_images: int, unmatched: int) -> str:
    """ui.md 7, word for word."""
    if n_images:
        return ""
    if unmatched:
        return "%d image files were found but their names match no pattern." % unmatched
    return ("No images registered. Add a folder that holds Internal_Site_<N>_.tiff or "
            "Topography<k>_Site_<N>.tiff files.")


def sites_job(ctx: Any, ws: Any, folders: Sequence[str], channel: Optional[str]) -> Dict[str, Any]:
    """The images of the selected folders (and of one channel, or all), in folder, site, channel
    order, as plain lists for the grid."""
    imgs = ws.images(channel=channel) if channel else ws.images()
    ctx.check()
    if folders:
        imgs = imgs.loc[imgs["folder"].isin(list(folders))]
    out = {"path": [str(x) for x in imgs["path"]], "site": [int(x) for x in imgs["site"]],
           "channel": [str(x) for x in imgs["channel"]], "lot": [str(x) for x in imgs["LOTID"]],
           "wafer": [str(x) for x in imgs["WAFERID"]], "name": [str(x) for x in imgs["name"]],
           "folder": [str(x) for x in imgs["folder"]]}
    out["n"] = len(out["path"])
    return out


def set_wafer_job(ctx: Any, ws: Any, folders: Sequence[str], lot: str, wafer: str) -> int:
    for f in folders:
        ctx.check()
        ws.set_folder_wafer(f, lot, wafer)
    return len(folders)


def site_channels_job(ctx: Any, ws: Any, folder: str, site: int) -> List[Tuple[str, str]]:
    """[(channel, path)] of one site in one folder, in channel order (the viewer's channel switch)."""
    imgs = ws.images()
    sub = imgs.loc[(imgs["folder"] == folder) & (imgs["site"] == int(site))]
    pairs = [(str(c), str(p)) for c, p in zip(sub["channel"], sub["path"])]
    return sorted(pairs, key=lambda cp: channel_order(cp[0]))


# ------------------------------------------------------------------------------------------ the viewer

VIEW_SAMPLE_PX = 2000000      # above this many pixels the contrast percentiles come from a reduced copy


def view_load_job(ctx: Any, path: str) -> Dict[str, Any]:
    """[thread] The image as a float array, and the copy its contrast percentiles are taken from: the
    whole image, or every k-th pixel of each axis when it is large (`reduced` says so)."""
    from semlab.data import load_image_array
    from semlab.data.images import image_mode
    from semlab.data.recipe import depth_word
    arr = load_image_array(path)
    mode = image_mode(path)                  # the file's header (cached): W12, the depth is said beside the size
    ctx.check()
    n = int(arr.size)
    step = 1
    while n // (step * step) > VIEW_SAMPLE_PX:
        step += 1
    sample = arr[::step, ::step] if step > 1 else arr
    return {"path": path, "arr": arr, "sample": sample, "step": step, "shape": tuple(arr.shape),
            "depth": depth_word(mode) if mode else ""}


def stretch(arr: Any, sample: Any, lo: float, hi: float) -> Any:
    """The 8-bit image stretched between the `lo` and `hi` percentiles of `sample`."""
    import numpy as np
    from PIL import Image
    a = np.asarray(arr, dtype=np.float32)
    s = np.asarray(sample, dtype=np.float32)
    fin = s[np.isfinite(s)]
    if not fin.size:
        return Image.fromarray(np.zeros(a.shape, dtype=np.uint8))
    plo, phi = np.percentile(fin, [float(lo), float(hi)])
    if not phi > plo:
        out = np.where(np.isfinite(a), 128, 0).astype(np.uint8)
        return Image.fromarray(out)
    scaled = (np.where(np.isfinite(a), a, plo) - plo) * (255.0 / (phi - plo))
    return Image.fromarray(np.clip(scaled + 0.5, 0, 255).astype(np.uint8))


def stretch_job(ctx: Any, loaded: Dict[str, Any], lo: float, hi: float) -> Dict[str, Any]:
    img = stretch(loaded["arr"], loaded["sample"], lo, hi)
    return {"path": loaded["path"], "image": img, "lo": lo, "hi": hi}


def contrast_words(loaded: Optional[Dict[str, Any]]) -> str:
    if not loaded:
        return ""
    h, w = loaded["shape"][:2]
    if loaded.get("depth"):                  # W12: "2000 x 2000 px, 16-bit"
        w_h = "%d x %d px, %s" % (w, h, loaded["depth"])
    else:
        w_h = "%d x %d px" % (w, h)
    if loaded["step"] > 1:
        return ("%s; contrast from every %d-th pixel of each axis (a large image), recomputed off "
                "the window's thread" % (w_h, loaded["step"]))
    return "%s; contrast from every pixel, recomputed off the window's thread" % w_h


def site_careareas(ws: Any, folder: str, site: int) -> List[str]:
    """The care areas site `site` has rows in, in the csv the image folder is linked to ([] when it is linked to
    none or the csv lacks the site)."""
    try:
        f = ws.image_folders()
        row = f.loc[f["folder"] == folder]
        if not len(row) or row["dataset_id"].iloc[0] is None or row["dataset_id"].iloc[0] != row["dataset_id"].iloc[0]:
            return []
        cs = ws.csv_sites(int(row["dataset_id"].iloc[0]))
    except Exception:  # noqa: BLE001 - only a better sentence; the plain one stands without it
        return []
    out = []        # type: List[str]
    for s, areas in zip(cs["SITE"].tolist(), cs["careareas"].tolist()):
        if int(s) == int(site):
            out.extend(str(a) for a in areas if str(a) not in out)
    return out


def site_info_job(ctx: Any, ws: Any, tables: Any, tem_cache: Any, sem_key: Any, carearea: Any, tem_id: Any,
                  feature: Any, lot: str, wafer: str, site: int, folder: Optional[str] = None) -> str:
    """What the csv knows about the site: its die (D-23), the current feature's value, the TEM of the
    die when its feature's group is aligned; or that the csv has no row for it."""
    from semlab.ui.project import prepare_table, resolved_alignments, table_wafers, xy_label
    where = "site %d of %s %s" % (int(site), lot or "(no lot)", wafer or "(no wafer)")
    if sem_key is None:
        return "Site %d: pick SEM data to see what its csv knows" % int(site)
    if not wafer:
        return "Site %d: its folder has no wafer yet (Lot, Wafer, Set)" % int(site)
    prep = prepare_table(ctx, ws, tables, sem_key, carearea)
    df = prep.df
    rows = df.iloc[0:0]
    if "SITE" in df.columns:
        # D-45: the folder names the csv's own lot and wafer; the table may name it by its csv
        for tl, tw in table_wafers(prep, lot, wafer):
            rows = df.loc[(df["LOTID"].astype(str) == tl) & (df["WAFERID"].astype(str) == tw)
                          & (df["SITE"] == int(site))]
            if len(rows):
                lot, wafer = tl, tw
                break
    if not len(rows):
        areas = site_careareas(ws, folder, int(site)) if folder else []
        if carearea and areas and str(carearea) not in areas:
            # the site is another care area's (D-27: one care area per site in the owner's data); say so, not "no row"
            return ("Site %d of %s %s is care area %s's; the top bar shows care area %s (pick %s there for the "
                    "site's row)" % (int(site), lot or "(no lot)", wafer or "(no wafer)", " and ".join(areas),
                                     carearea, areas[0]))
        return "No SEM row for %s" % where
    x, y = int(rows["XINDEX"].iloc[0]), int(rows["YINDEX"].iloc[0])
    parts = ["Site %d: die %s" % (int(site), xy_label(x, y))]
    if feature and feature in rows.columns:
        v = rows[feature].dropna()
        if len(v) == 1:
            parts.append("%s %.4g" % (feature, float(v.iloc[0])))
        elif len(v) > 1:
            parts.append("%s %.4g (mean of %d positions)" % (feature, float(v.mean()), len(v)))
        else:
            parts.append("%s empty" % feature)
    if tem_id is not None:
        try:
            tem = tem_cache.get(ws, int(tem_id), sem_key)
            d = tem.loc[(tem["LOTID"].astype(str) == str(lot)) & (tem["WAFERID"].astype(str) == str(wafer))
                        & (tem["XINDEX"] == x) & (tem["YINDEX"] == y)]
            g = prep.group_of.get(feature) if feature else None
            aligned = g is not None and g.key in resolved_alignments(ws, prep, int(tem_id))[0]
            if not len(d):
                parts.append("no TEM for this die")
            elif aligned:
                vals = ["%s %.4g" % (s, float(t)) for s, t in zip(d["STRUCTURE"], d["TEM"])]
                parts.append("TEM " + ", ".join(vals[:4]) + (" ..." if len(vals) > 4 else ""))
            else:
                parts.append("TEM measured here (%d values), the feature's group not aligned" % len(d))
        except Exception:  # noqa: BLE001 - the line keeps what it has
            pass
    return "   ".join(parts)


# ------------------------------------------------------------------------------------------ extraction

def extract_items(paths: Sequence[str], config_dict: Dict[str, Any]) -> Any:
    """The map's function for Extract: image_stats and image_vector of one path, each failure kept with
    its reason (semlab.runtime.mapcall.call_each)."""
    from functools import partial
    from semlab.ml import ImageFeatureConfig, image_stats, image_vector
    from semlab.runtime.mapcall import call_each
    cfg = ImageFeatureConfig.from_dict(config_dict)
    fns = []
    if cfg.stats:
        fns.append(partial(image_stats, config=cfg))
    if int(cfg.pca_components) > 0:
        fns.append(partial(image_vector, config=cfg))
    return partial(call_each, tuple(fns))


def assemble_job(ctx: Any, paths: Sequence[str], results: Sequence[Any], config_dict: Dict[str, Any]) -> Any:
    """[thread] The map's per-image outputs into an ImageFeatureResult (the PCA is fitted here)."""
    from semlab.ml import ImageFeatureConfig, assemble_image_features
    cfg = ImageFeatureConfig.from_dict(config_dict)
    stats, vecs, reasons = [], [], {}
    for p, r in zip(paths, results):
        s = v = None
        why = ""
        if r is None:
            why = "the worker could not read it"
        else:
            k = 0
            if cfg.stats:
                ok, val = r[k]
                k += 1
                s = val if ok else None
                why = why or ("" if ok else str(val))
            if int(cfg.pca_components) > 0:
                ok, val = r[k]
                v = val if ok else None
                why = why or ("" if ok else str(val))
        stats.append(s)
        vecs.append(v)
        if why:
            reasons[p] = why
    ctx.check()
    res = assemble_image_features(paths, stats, vecs, cfg)
    for p in list(res.failed):
        if p in reasons:
            res.failed[p] = reasons[p]
    return res


def save_set_job(ctx: Any, store: Any, name: str, result: Any, config_dict: Dict[str, Any],
                 replace_id: Optional[int] = None) -> int:
    """Save the set; with `replace_id`, the older set of that name is deleted after the new one is in."""
    from semlab.ml import ImageFeatureConfig
    ctx.check()
    set_id = store.save_image_features(name, result, ImageFeatureConfig.from_dict(config_dict))
    if replace_id is not None:
        try:
            store.delete_image_features(int(replace_id))
        except Exception:  # noqa: BLE001 - the new set is saved; the old one may be gone already
            pass
    return set_id


def unique_name(names: Sequence[str], base: str) -> str:
    taken = set(names)
    if base not in taken:
        return base
    k = 2
    while "%s (%d)" % (base, k) in taken:
        k += 1
    return "%s (%d)" % (base, k)


def next_set_name(names: Sequence[str]) -> str:
    k = 1
    taken = set(names)
    while "imgfeat-%02d" % k in taken:
        k += 1
    return "imgfeat-%02d" % k


def set_info(store: Any, set_id: int) -> Dict[str, Any]:
    """The stored settings and failures of a set, through ExperimentStore.image_feature_set (E-196);
    empty fields when there is no such set."""
    try:
        s = store.image_feature_set(int(set_id))
    except Exception:  # noqa: BLE001  (MlError: no such set)
        return {"config": {}, "info": {}, "columns": []}
    return {"config": dict(s.get("config") or {}), "info": dict(s.get("info") or {}),
            "columns": list(s.get("columns") or [])}


def settings_words(config: Dict[str, Any], channels: Sequence[str] = ()) -> str:
    c = dict(config or {})
    parts = []
    if c.get("stats", True):
        parts.append("statistics and texture")
    k = int(c.get("pca_components", 0) or 0)
    if k:
        parts.append("PCA %d" % k)
    if channels:
        parts.append("channels " + ", ".join(channel_label(x) for x in channels))
    if int(c.get("crop_bottom", 0) or 0):
        parts.append("crop bottom %d px" % int(c["crop_bottom"]))
    return "; ".join(parts) or "-"


def sets_job(ctx: Any, store: Any, meta: Dict[str, Any]) -> List[Dict[str, Any]]:
    """The saved sets with date, counts and settings. `meta` is what the tab remembered of each set in
    the workspace settings (its channels and folders: the extraction config does not hold them)."""
    sets = store.image_feature_sets()
    out = []
    for r in sets.itertuples(index=False):
        ctx.check()
        info = set_info(store, int(r.id))
        m = dict((meta or {}).get(str(int(r.id))) or {})
        chans = list(m.get("channels") or [])
        inf = info["info"] or {}
        out.append({"id": int(r.id), "name": str(r.name), "created_at": str(r.created_at),
                    "n_images": int(r.n_images), "n_columns": int(r.n_columns),
                    "n_failed": int(inf.get("n_failed", 0) or 0), "failed": dict(inf.get("failed") or {}),
                    "config": info["config"], "channels": chans, "folders": list(m.get("folders") or []),
                    "settings": settings_words(info["config"], chans)})
    return out


def users_of_set(store: Any, set_id: int) -> List[str]:
    """"#12 name" of every experiment whose data names the set."""
    out = []
    lst = store.list()
    for i, name in zip(lst["id"], lst["name"]):
        try:
            d = store.get(int(i)).data or {}
        except Exception:  # noqa: BLE001
            continue
        s = d.get("image_feature_set")
        if isinstance(s, dict) and s.get("id") is not None and int(s.get("id")) == int(set_id):
            out.append("#%d %s" % (int(i), name))
    return out


def users_job(ctx: Any, store: Any, set_id: int) -> List[str]:
    return users_of_set(store, set_id)


def delete_set_job(ctx: Any, store: Any, set_id: int) -> int:
    store.delete_image_features(int(set_id))
    return int(set_id)


def pc_job(ctx: Any, store: Any, ws: Any, set_id: int) -> Dict[str, Any]:
    """PC1 and PC2 of a set's images, with the site and folder of each (the scatter's hover)."""
    f = store.load_image_features(int(set_id))
    ctx.check()
    imgs = ws.images()
    by = {str(p): (int(s), str(c), str(l), str(w)) for p, s, c, l, w in
          zip(imgs["path"], imgs["site"], imgs["channel"], imgs["LOTID"], imgs["WAFERID"])}
    paths = [str(p) for p in f["path"]]
    has = "pc1" in f.columns and "pc2" in f.columns
    labels = []
    for p in paths:
        s = by.get(p)
        labels.append("Site %d %s  %s %s" % (s[0], channel_label(s[1]), s[2], s[3]) if s else os.path.basename(p))
    return {"set_id": int(set_id), "paths": paths, "labels": labels, "has_pc": bool(has),
            "x": [float(v) for v in f["pc1"]] if has else [], "y": [float(v) for v in f["pc2"]] if has else [],
            "groups": [channel_label(by[p][1]) if p in by else "-" for p in paths]}


# ------------------------------------------------------------------------- image features in the Model tab

def site_table_of_set(store: Any, ws: Any, set_id: int) -> Any:
    """The set as one row per site: LOTID, WAFERID, SITE, IMG_<channel>_<feature> (contracts 2.4)."""
    from semlab.ml import site_feature_table
    f = store.load_image_features(int(set_id))
    idx = ws.images()
    idx = idx.rename(columns={"site": "SITE"})[["path", "LOTID", "WAFERID", "SITE", "channel"]]
    return site_feature_table(f, idx)
