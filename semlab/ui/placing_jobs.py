"""The jobs and words of the image placement (W8-ui-image-positions; decisions D-50, D-51, D-52, D-53).

Thread jobs (`fn(ctx, ...)`) read the workspace and build the process jobs of semlab.ml; nothing here touches a widget.
semlab.data and semlab.ml do not import each other: the window hands values between them (the placement arithmetic
`semlab.data.placement`, passed to semlab.ml as `arithmetic_of(...)`).

- the folder's csv and its coverage: `link_job`, `coverage_job`, `coverage_words`;
- the viewer's positions: `positions_job` (placed_site with the current feature), `channel_load_job` (any channel,
  sumExternal included, as the viewer's loaded image);
- the placement screen: `book_job` (the csv's care areas, sites with images, channels, stored placements),
  `site_job` (one site: its image, positions, profiles, peaks, the turn proposed), `pin_job`, `fit_build_job` and
  `refine_build_job` / `score_build_job` / `score_placed_job` / `map_build_job` (process jobs' requests), `store_job`, `store_refined_job`,
  `accept_job`, `proof_words_job`.
"""
from typing import Any, Dict, List, Optional, Sequence, Tuple

LISTED = 20


# ----------------------------------------------------------------------- the structure group (W15-ui-structure-group)
# The owner saw ROW 0..30 where a feature has 30 rows: a site average sits on a row of its own at the site's centre. Every
# read of the positions a placement, a refinement, a proof or the position features stand on is cut to the positions of
# ONE structure feature (`by_feature=`), a row or column of one point left out (`leave_out_lone=`); the choice is kept
# per csv and care area (`Workspace.placing_choice`), so every job reads it itself and the rows of every read line up.

def choice_of(ws: Any, did: int, ca: Optional[str]) -> Dict[str, Any]:
    """The positions choice of csv `did` in care area `ca`, checked against the csv: {kw (the keywords of every
    positions read: by_feature=F, or group=STRUCTURE_GROUP when the csv has no structure feature, and leave_out_lone=),
    feature (the one in force; '' none), chosen (the program's default), stored (the name kept; '' none), gone (the name
    kept is no longer a feature of the csv: the default stands), lone, kept, set_at, features [{feature, group,
    layout, n_points, n_rows, n_cols, label}]}."""
    from semlab.data import STRUCTURE_GROUP
    ch = ws.placing_choice(int(did), ca)
    sf = ws.structure_features(int(did), ca)
    rows = []
    for r in sf.itertuples(index=False):
        if str(r.layout) == "site":
            continue
        rows.append({"feature": str(r.feature), "group": str(r.group), "layout": str(r.layout),
                     "n_points": int(r.n_points), "n_rows": int(r.n_rows), "n_cols": int(r.n_cols),
                     "label": "%s  %d x %d" % (r.feature, int(r.n_rows), int(r.n_cols))})
    names = [r["feature"] for r in rows]
    chosen = str(sf.attrs.get("chosen", "") or "")
    stored = str(ch.by_feature or "")
    feature = stored if stored in names else chosen
    kw = {"by_feature": feature} if feature else {"group": STRUCTURE_GROUP}
    kw["leave_out_lone"] = bool(ch.leave_out_lone)
    return {"kw": kw, "feature": feature, "chosen": chosen, "stored": stored, "gone": bool(stored and stored not in names),
            "lone": bool(ch.leave_out_lone), "kept": bool(ch.kept), "set_at": str(ch.set_at or ""), "features": rows,
            "carearea": ca, "dataset_id": int(did)}


def pos_kw(ws: Any, did: int, ca: Optional[str]) -> Dict[str, Any]:
    """The keywords every positions read of csv `did` in care area `ca` carries (`choice_of(...)["kw"]`): site_positions,
    placed_site, propose_scales, refined_points, refined_site, refined_lines_site."""
    return choice_of(ws, did, ca)["kw"]


def choice_job(ctx: Any, ws: Any, did: int, ca: Optional[str]) -> Dict[str, Any]:
    """The choice (`choice_of`) and whether what is stored was made before it: the placement's and the refined points'
    own times against the time the choice was kept (`stale_words`)."""
    out = choice_of(ws, did, ca)
    p = ws.placement(int(did), ca)
    rp = ws.refined_points(int(did), ca, align=False)
    out["placement_at"] = "" if p is None else str(p.set_at or "")
    out["refined_at"] = "" if rp is None else str(rp.set_at or "")
    out["words_stale"] = stale_words(out)
    return out


def stale_words(ch: Dict[str, Any]) -> str:
    """The sentence when the placement or the refined points kept were made before the positions choice was kept (the
    reference point of a placement is the centre of the rows read, and the rows a refinement read were another set): never
    reused silently. '' when none is kept or the choice was never changed."""
    at = str(ch.get("set_at") or "")
    if not ch.get("kept") or not at:
        return ""
    changed = bool(ch.get("changed"))       # the choice was changed in this very call: what is stored is older (clock: s)
    old = []
    if ch.get("placement_at") and (changed or str(ch["placement_at"]) < at):
        old.append("the stored placement")
    if ch.get("refined_at") and (changed or str(ch["refined_at"]) < at):
        old.append("the refined points")
    if not old:
        return ""
    verb = "was" if old == ["the stored placement"] else "were"
    return "%s %s made under another choice of positions: fit again." % (" and ".join(old).capitalize(), verb)


def keep_choice(ws: Any, did: int, ca: Optional[str]) -> None:
    """Before work read by feature is stored (a placement, refined points, position features): keep the choice in force,
    the default one included, so the stored work's fingerprint says which rows it stands on. Nothing changes (the feature
    and the lone choice are left as they are: no say is dropped); never on mere viewing."""
    if not ws.placing_choice(int(did), ca).kept:
        ws.set_placing_choice(int(did), ca)


def set_choice_job(ctx: Any, ws: Any, did: int, ca: Optional[str], by_feature: Optional[str] = None,
                   leave_out_lone: Optional[bool] = None) -> Dict[str, Any]:
    """Keep the user's choice (a change drops the say kept with the csv's ROIs: `set_placing_choice`), then read it as
    the pages need it."""
    before = choice_of(ws, did, ca)
    ws.set_placing_choice(int(did), ca, by_feature=by_feature, leave_out_lone=leave_out_lone)
    out = choice_job(ctx, ws, did, ca)
    out["changed"] = (before["feature"], before["lone"]) != (out["feature"], out["lone"])
    out["words_stale"] = stale_words(out)
    return out


# ------------------------------------------------------------------------------------------- folders and coverage

def link_job(ctx: Any, ws: Any, folder: str, dataset_id: Optional[int], proposal: bool = False) -> Tuple[Any, str]:
    """Link `folder` to csv `dataset_id` (None: to none) by hand, or back to the path's proposal."""
    return ws.set_folder_csv(folder, dataset_id, proposal=proposal)


def coverage_words(df: Any) -> Dict[str, Any]:
    """The coverage line of a folder's link ("5 channels x 8 sites, none lacking; every csv site has an image") and
    the lines a click lists (what is missing, per channel and care area)."""
    if df is None or not len(df):
        return {"line": "No image in this folder.", "notes": []}
    head = df.iloc[0]
    chans = df.loc[(df["channel"] != "") & (df["carearea"] == "")]
    n_ch = int(len(chans))
    n_sites = int(head["n_sites"])
    lack = int(head["n_lacking"])
    no_img = int(head["n_no_image"])
    line = "%d channel%s x %d site%s, %s" % (n_ch, "" if n_ch == 1 else "s", n_sites, "" if n_sites == 1 else "s",
                                             "none lacking" if not lack else "%d lacking in the csv" % lack)
    line += "; every csv site has an image" if not no_img else "; %d csv site%s without an image" % (
        no_img, "" if no_img == 1 else "s")
    notes = []

    def listed(vals: Sequence[int], n: int) -> str:
        s = ", ".join(str(int(v)) for v in vals)
        return s + (" and %d more" % (n - len(vals)) if n > len(vals) else "")
    for _i, r in df.iterrows():
        what = ("every channel" if not r["channel"] else "channel %s" % r["channel"])
        if r["carearea"]:
            what += ", care area %s" % r["carearea"]
        bits = ["%d images of %d sites" % (int(r["n_images"]), int(r["n_sites"]))]
        if int(r["n_lacking"]):
            bits.append("sites the csv lacks: %s" % listed(r["lacking"], int(r["n_lacking"])))
        if int(r["n_no_image"]):
            bits.append("csv sites with no image: %s" % listed(r["no_image"], int(r["n_no_image"])))
        notes.append("%s: %s" % (what, "; ".join(bits)))
    note = str(df.attrs.get("note", "") or "")
    if note:
        notes.append(note)
    return {"line": line, "notes": notes, "n_channels": n_ch, "n_sites": n_sites, "n_lacking": lack,
            "n_no_image": no_img}


def coverage_job(ctx: Any, ws: Any, folder: str) -> Dict[str, Any]:
    """What the link of `folder` covers (`folder_coverage`), in words; a folder linked to no csv says so."""
    f = ws.image_folders()
    row = f.loc[f["folder"] == folder]
    if not len(row) or row["dataset_id"].iloc[0] is None:
        return {"folder": folder, "linked": False, "line": "Not linked to a csv: pick its csv above.", "notes": []}
    ctx.check()
    df = ws.folder_coverage(folder)
    out = coverage_words(df)
    out.update({"folder": folder, "linked": True, "dataset_id": int(df.attrs.get("dataset_id"))})
    return out


def folders_csv_job(ctx: Any, ws: Any) -> Dict[str, Any]:
    """{folder: (dataset_id or None, dataset_source, dataset_name)} and the project's csv [(id, name)]."""
    f = ws.image_folders()
    links = {}
    for r in f.itertuples(index=False):
        did = r.dataset_id
        links[str(r.folder)] = (None if did is None else int(did), str(r.dataset_source or "none"),
                                str(r.dataset_name or ""))
    d = ws.sem_datasets()
    csvs = [(int(i), str(n)) for i, n in zip(d["id"], d["name"])] if len(d) else []
    return {"links": links, "csvs": csvs}


# ------------------------------------------------------------------------------------------------- the viewer

def channel_load_job(ctx: Any, ws: Any, folder: str, site: int, channel: str, path: str) -> Dict[str, Any]:
    """The viewer's image of a channel: a file read as `images_jobs.view_load_job` does; sumExternal (a derived
    channel, no file) read with `read_channel`, the mean of the four Topography images (first read: four files)."""
    from semlab.ui import images_jobs as ij
    if path:
        return ij.view_load_job(ctx, path)
    import numpy as np
    arr = ws.read_channel(int(site), channel, folder=folder)
    ctx.check()
    step = 1
    while arr.size / float(step * step) > ij.VIEW_SAMPLE_PX:
        step += 1
    sample = arr[::step, ::step] if step > 1 else arr
    return {"path": derived_path(folder, site, channel), "arr": np.ascontiguousarray(arr), "sample": sample,
            "step": step, "shape": tuple(arr.shape)}


def derived_path(folder: str, site: int, channel: str) -> str:
    """The viewer's key of a derived channel (no file): '<folder>|site <n>|<channel>'."""
    return "%s|site %d|%s" % (folder, int(site), channel)


def site_channels_job(ctx: Any, ws: Any, folder: str, site: int) -> List[Tuple[str, str]]:
    """[(channel, path)] of a site in a folder, sumExternal last with path '' when the site has its four
    Topography images (the channel buttons: D-50 answer 4)."""
    from semlab.ui import images_jobs as ij
    pairs = ij.site_channels_job(ctx, ws, folder, site)
    try:
        sc = ws.site_channels(int(site), folder=folder)
    except Exception:  # noqa: BLE001 - only the derived channel's button
        return pairs
    have = set(c for c, _p in pairs)
    for r in sc.itertuples(index=False):
        if bool(r.derived) and bool(r.available) and str(r.channel) not in have:
            # the scan's file (SumEx_Site_<N>.tiff) when it stands: read as any image; else derived from four files
            pairs.append((str(r.channel), str(r.path or "")))
    return pairs


MARK_RGB = (255, 212, 59)      # the markers' colour without a feature (amber)


def positions_job(ctx: Any, ws: Any, folder: str, site: int, feature: Optional[str],
                  carearea: Optional[str] = None) -> Dict[str, Any]:
    """The positions of `site` placed on its image by the stored placement of its care area, with the values of
    `feature` when the csv has it: {px (n x 2), rgb (n x 3 viridis of the values, or one colour), values, rows,
    cols, xlocal, ylocal, srcrow, words, carearea, feature, lo, hi}. A site under two care areas takes `carearea`
    (the context's). A folder linked to no csv, no placement: words, no px."""
    import numpy as np
    f = ws.image_folders()
    row = f.loc[f["folder"] == folder]
    out = {"px": np.zeros((0, 2)), "rgb": MARK_RGB, "values": None, "words": "", "carearea": "", "feature": None,
           "site": int(site), "folder": folder}
    if not len(row) or row["dataset_id"].iloc[0] is None:
        out["words"] = "Positions: this folder is linked to no csv (Folders: pick its csv)."
        return out
    did = int(row["dataset_id"].iloc[0])
    out["dataset_id"] = did
    feats = []
    try:
        kw = pos_kw(ws, did, carearea)          # the rows the placement was made on (W15: the structure feature's)
    except Exception:  # noqa: BLE001 - a care area the csv lacks here: the first read says it
        kw = {}
    if feature:
        try:
            ws.site_positions(did, int(site), features=[feature])
            feats = [feature]
        except Exception:  # noqa: BLE001 - a feature the csv lacks: the markers are drawn in one colour
            feats = []
    try:
        df = ws.placed_site(did, int(site), features=feats or None, refined=True, **kw)
    except Exception as e:  # noqa: BLE001 - said in the viewer's line
        df = None
        if carearea is not None:
            try:
                df = ws.placed_site(did, int(site), carearea=carearea, features=feats or None, refined=True,
                                    **pos_kw(ws, did, carearea))
            except Exception:  # noqa: BLE001 - the first error is the one said
                df = None
        if df is None:
            out["words"] = "Positions: %s" % e
            return out
    ctx.check()
    out["carearea"] = str(df.attrs.get("carearea", ""))
    if not len(df):
        out["words"] = "Positions: %s" % (df.attrs.get("note") or "the csv has no row of this site")
        return out
    px = np.column_stack([df["image_x"].to_numpy(float), df["image_y"].to_numpy(float)])
    out.update({"px": px, "rows": df["ROW"].to_numpy(), "cols": df["COL"].to_numpy(),
                "xlocal": df["XLOCAL"].to_numpy(float), "ylocal": df["YLOCAL"].to_numpy(float),
                "srcrow": df["SRCROW"].to_numpy()})
    if "refined_x" in df.columns:
        rx = np.column_stack([df["refined_x"].to_numpy(float), df["refined_y"].to_numpy(float)])
        if np.isfinite(rx).any():
            out["refined"] = rx
    if feats:
        v = df[feats[0]].to_numpy(float)
        out["values"] = v
        out["feature"] = feats[0]
        fin = v[np.isfinite(v)]
        out["lo"], out["hi"] = (float(fin.min()), float(fin.max())) if len(fin) else (None, None)
        from semlab.plot.palette import sequential_rgb
        out["rgb"] = sequential_rgb(v, out["lo"], out["hi"])
    p = df.attrs.get("placement")
    proof = df.attrs.get("proof")
    out["words"] = "%d positions of care area %s placed (%s)%s" % (
        len(df), out["carearea"] or "(none)", placement_words(p), "" if proof is None else "; " + proof.words)
    return out


def placement_words(p: Any) -> str:
    if p is None:
        return "no placement"
    unit = getattr(p, "unit", "") or "csv unit"
    k = scale_text(float(p.scale_x))
    if abs(float(p.scale_y) - float(p.scale_x)) > 1e-6 * abs(float(p.scale_x)):
        k = "%s (x) and %s (y)" % (k, scale_text(float(p.scale_y)))
    return "%s px per %s, turn %g, flip %s, offset (%.1f, %.1f) px" % (
        k, unit, float(p.rotation), p.flip, float(p.offset_x), float(p.offset_y))


UNIT_NM = {"um": 1000.0, "mm": 1.0e6}


def scale_text(k: float) -> str:
    """Pixels per csv unit as a person reads it, never an exponent: '1,999,760', '1,000', '28.5', '0.0412'."""
    k = float(k)
    if not k == k:
        return "-"
    if abs(k) >= 1000.0:
        return "{:,.0f}".format(k)
    if abs(k) >= 10.0:
        return "%.1f" % k
    if k == 0.0:
        return "0"
    return ("%.4f" % k).rstrip("0").rstrip(".") if abs(k) >= 1e-4 else "%.3g" % k


def scale_value(text: str) -> float:
    """The number a scale field holds (its thousands separators and spaces ignored)."""
    return float(str(text).replace(",", "").replace(" ", "").replace("_", ""))


def scale_tip(k: float, unit: str) -> str:
    """The scale in every unit a person may think in: '1,999,760 px per mm = 2.000 px per nm (0.500 nm per px)'."""
    k = float(k)
    if unit in UNIT_NM and k > 0:
        per_nm = k / UNIT_NM[unit]
        return "%s px per %s = %.3f px per nm (%.3f nm per px)" % (scale_text(k), unit, per_nm, 1.0 / per_nm)
    return "%s px per csv unit (the csv's unit is not known: um or mm)" % scale_text(k)


# ----------------------------------------------------------------------------------------- the placement screen

def book_job(ctx: Any, ws: Any, dataset_id: int) -> Dict[str, Any]:
    """What the placement screen of csv `dataset_id` offers: its care areas, per care area the sites that have rows
    there and an image in the csv's folders, the channels (sumExternal last), the stored placements and sites' own
    offsets per care area."""
    sites = ws.csv_sites(int(dataset_id))
    ctx.check()
    imgs = ws.images(dataset_id=int(dataset_id))
    have = set(int(s) for s in imgs["site"]) if len(imgs) else set()
    by_ca = {}      # type: Dict[str, List[int]]
    for s, areas in zip(sites["SITE"].tolist(), sites["careareas"].tolist()):
        for a in areas:
            if int(s) in have:
                by_ca.setdefault(str(a), []).append(int(s))
    from semlab.data.schema import sort_careareas
    areas = sort_careareas(list(by_ca))
    chans = ws.image_channels(dataset_id=int(dataset_id))
    placements, offsets = {}, {}
    for a in areas:
        placements[a] = ws.placement(int(dataset_id), a)
        so = ws.site_offsets(int(dataset_id), a)
        offsets[a] = {int(s): (float(x), float(y)) for s, x, y in zip(so["site"], so["offset_x"], so["offset_y"])}
    return {"dataset_id": int(dataset_id), "careareas": areas,
            "sites": {a: sorted(set(v)) for a, v in by_ca.items()}, "channels": list(chans),
            "placements": placements, "offsets": offsets}


CONTRAST_DEFAULT = (1.0, 99.0)      # the site picture's contrast range (percentiles), as the Images viewer's


def _stretched(arr: Any, lo: float = 1.0, hi: float = 99.0) -> Any:
    """The 8-bit picture of `arr` between its `lo` and `hi` percentiles (any depth: the array is float32 first; a
    16-bit image is stretched by its own percentiles). The picture only: no profile, fit or feature reads it."""
    from semlab.ui import images_jobs as ij
    step = 1
    while arr.size / float(step * step) > ij.VIEW_SAMPLE_PX:
        step += 1
    sample = arr[::step, ::step] if step > 1 else arr
    return ij.stretch(arr, sample, float(lo), float(hi))


def restretch_job(ctx: Any, arr: Any, lo: float, hi: float, key: Any = None) -> Dict[str, Any]:
    """[thread] The site picture again at another contrast range (`key`: what the page asked it for, handed back)."""
    return {"image": _stretched(arr, lo, hi), "lo": float(lo), "hi": float(hi), "key": key}


def site_job(ctx: Any, ws: Any, dataset_id: int, site: int, carearea: str, channel: str, crop: int,
             roi: Optional[Sequence[int]], polarity: Optional[str], typed_nm: Optional[float] = None,
             lines: Optional[Sequence[Any]] = None, contrast: Sequence[float] = CONTRAST_DEFAULT) -> Dict[str, Any]:
    """One site for the placement screen: the channel's image (data bar cut off; its display copy), the file's size
    (before the crop), the site's positions in the care area, the profiles of the ROI with their peaks (bright or
    dark: `polarity`, None the program's guess) and the turn the profiles propose (at the typed pixel size
    `typed_nm` when the user typed one, else the file's own when its tags state one)."""
    import numpy as np
    arr = ws.read_channel(int(site), channel, dataset_id=int(dataset_id), crop_bottom=int(crop or 0))
    ctx.check()
    pos = ws.site_positions(int(dataset_id), int(site), carearea=carearea, **pos_kw(ws, int(dataset_id), carearea))
    size = (int(arr.shape[1]), int(arr.shape[0]) + int(crop or 0))
    out = {"site": int(site), "carearea": carearea, "channel": channel, "crop": int(crop or 0), "arr": arr,
           "size": size, "positions": pos, "display": _stretched(arr, contrast[0], contrast[1]),
           "contrast": (float(contrast[0]), float(contrast[1])),
           # W15: the sentence of what was left out of the grid and where the left-out points are (drawn faint)
           "lone_note": str(pos.attrs.get("lone_note", "") or ""),
           "lone_points": [tuple(float(v) for v in p) for p in (pos.attrs.get("lone_points") or [])],
           "feature": str(pos.attrs.get("feature", "") or "")}
    out.update(site_pixel_size(ws, int(dataset_id), int(site)))
    ctx.check()
    out.update(profile_of(arr, roi, polarity, pos, (float(typed_nm),) if typed_nm else out["pixel_sizes"]))
    out["n_rows"] = int(len(np.unique(pos["ROW"].to_numpy()[pos["ROW"].to_numpy() >= 0]))) if len(pos) else 0
    out["n_cols"] = int(len(np.unique(pos["COL"].to_numpy()[pos["COL"].to_numpy() >= 0]))) if len(pos) else 0
    if lines is not None:
        # the structure Lines between bars (D-57): the profiles of its two ROIs and a polarity per axis
        out["lines"] = lines_profile_of(arr, *lines)
    return out


def site_pixel_size(ws: Any, dataset_id: int, site: int) -> Dict[str, Any]:
    """E-527 (D-56): the pixel size the site's files state in their tags (`image_pixel_size`; the channels of a site
    share one frame, the first file that states one), as `pin`'s `pixel_sizes` ((nm per px,) or None: the owner's
    1 and 0.5 nm per px) and a note for the user."""
    from semlab.data import DataError, image_pixel_size
    try:
        imgs = ws.images(dataset_id=int(dataset_id))
        paths = [str(p) for p, s in zip(imgs["path"], imgs["site"]) if int(s) == int(site)] if len(imgs) else []
    except Exception:  # noqa: BLE001 - no list of files: the owner's sizes stand
        paths = []
    note = ""
    for p in paths[:8]:
        try:
            ps = image_pixel_size(p)
        except (DataError, OSError):
            continue
        if ps.known:
            return {"pixel_sizes": (float(ps.x_nm),), "pixel_note": ps.note}
        note = note or ps.note
    return {"pixel_sizes": None, "pixel_note": note}


def profile_of(arr: Any, roi: Optional[Sequence[int]], polarity: Optional[str], pos: Any,
               pixel_sizes: Optional[Sequence[float]] = None) -> Dict[str, Any]:
    """The profiles of `roi` of `arr`, their peaks under `polarity` (None: the guess) and the turn proposed (its
    scale with `pixel_sizes`, the file's pixel size when known; None: the owner's 1 and 0.5 nm per px)."""
    from semlab.ml.profiles import profile_peaks, propose_orientation, roi_profiles
    prof = roi_profiles(arr, roi)
    pol = polarity if polarity in ("bright", "dark") else prof.polarity_guess
    py = profile_peaks(prof.y, pol, prof.y_start)
    px = profile_peaks(prof.x, pol, prof.x_start)
    orient = None
    if pos is not None and len(pos) and (py.found or px.found):
        orient = propose_orientation(py, px, pos, pixel_sizes=pixel_sizes)
    return {"profiles": prof, "polarity": pol, "guess": prof.polarity_guess, "peaks_y": py, "peaks_x": px,
            "orientation": orient, "roi": tuple(int(v) for v in prof.roi)}


def profile_job(ctx: Any, arr: Any, roi: Optional[Sequence[int]], polarity: Optional[str], pos: Any,
                pixel_sizes: Optional[Sequence[float]] = None) -> Dict[str, Any]:
    return profile_of(arr, roi, polarity, pos, pixel_sizes)


def pin_job(ctx: Any, peaks_y: Any, peaks_x: Any, positions: Any, row_px: float, col_px: float, index: int,
            size: Sequence[int], rotation: float, flip: str, decide_flip: bool = True,
            pixel_sizes: Optional[Sequence[float]] = None, typed_nm: Optional[float] = None) -> Any:
    """`semlab.ml.profiles.pin` of the user's pick (the y profile's peak, the x profile's, the csv position whose
    row and column they are), with the turn proposed or set; `pixel_sizes`: the file's pixel size when known.

    `typed_nm` (the owner's answer to D-56: the user may type the pixel size): it wins over the candidates and the
    fit. The pick is fitted with it as the only candidate; where the fit cannot tell it from its own it is taken
    there, else the pick is pinned again at its scale (csv in the unit nearest the fit) and the sentence says both:
    "Typed 0.8 nm/px gives 1,250 px per um; the fit reads 1,003 px per um +/- 2.4 %". Never refused."""
    import dataclasses
    import math
    import semlab.data.placement as arith
    from semlab.ml.profiles import NM_PER_UNIT, OneScale, pin
    args = (peaks_y, peaks_x, positions, float(row_px), float(col_px), int(index), size, arith, float(rotation),
            str(flip), decide_flip)
    if typed_nm is None:
        return pin(*args, pixel_sizes=pixel_sizes)
    t = float(typed_nm)
    p = pin(*args, pixel_sizes=(t,))
    s = p.scale
    if s is None or s.candidate is not None or not (s.fitted == s.fitted and s.fitted > 0):
        if s is not None and s.candidate is not None:
            words = "Typed %s nm/px gives %s px per %s; the fit reads %s px per %s%s (taken: within the fit's " \
                    "error)." % (_num(t), scale_text(s.px_per_unit), s.candidate[1], scale_text(s.fitted),
                                 s.candidate[1], _se(s.se_rel))
            s2 = dataclasses.replace(s, words=words)
            return dataclasses.replace(p, scale=s2, words=[w for w in p.words if w != s.words] + [words])
        return p
    unit = min(NM_PER_UNIT, key=lambda u: abs(math.log(NM_PER_UNIT[u] / t / s.fitted)))
    k = NM_PER_UNIT[unit] / t
    p2 = pin(*args, scale=k)
    words = "Typed %s nm/px gives %s px per %s; the fit reads %s px per %s%s (%+.1f %% from the typed: kept, " \
            "as typed)." % (_num(t), scale_text(k), unit, scale_text(s.fitted), unit, _se(s.se_rel),
                            100.0 * (s.fitted / k - 1.0))
    s2 = OneScale(float(k), float(s.fitted), float(s.se_rel), tuple(s.by_axis), (t, unit), words)
    return dataclasses.replace(p2, scale=s2, words=[w for w in p2.words] + [words])


def _num(v: float) -> str:
    return ("%.4f" % float(v)).rstrip("0").rstrip(".")


def _se(se_rel: float) -> str:
    return " +/- %.2f %%" % (100.0 * se_rel) if se_rel == se_rel else ""


def placed(positions: Any, placement: Any, size: Sequence[int], site_offset: Optional[Sequence[float]] = None) -> Any:
    """The pixels of a site's positions under `placement` (the one arithmetic: semlab.data.placement.place)."""
    from semlab.data.placement import place, site_centre
    if positions is None or not len(positions):
        import numpy as np
        return np.zeros((0, 2))
    return place(positions, placement, size, site_centre(positions), site_offset)


def placed_job(ctx: Any, positions: Any, placement: Any, size: Sequence[int],
               site_offset: Optional[Sequence[float]] = None) -> Any:
    return placed(positions, placement, size, site_offset)


def two_points_job(ctx: Any, positions: Any, idx: Sequence[int], pixels: Sequence[Sequence[float]],
                   size: Sequence[int], flip: str, site_offset: Optional[Sequence[float]] = None) -> Any:
    """The placement that sends two clicked positions to two clicked pixels (`fit_two_points`)."""
    import numpy as np
    from semlab.data.placement import fit_two_points, positions_xy, site_centre
    xy = positions_xy(positions)[[int(i) for i in idx]]
    return fit_two_points(xy, np.asarray(pixels, dtype=float), size, site_centre(positions), flip=flip,
                          site_offset=site_offset)


def _site_inputs(ctx: Any, ws: Any, did: int, ca: str, sites: Sequence[int], channel: str,
                 crop: int) -> List[Tuple[int, Any, Any]]:
    """(site, image, positions) per site. The image is a function that reads the file in the step that needs it
    (`semlab.ml.lazyimg`, E-615 and E-622: every job's steps take one, sumExternal too)."""
    from semlab.ui.siteimage import SiteImages
    files = SiteImages(ws, int(did), int(crop or 0))
    out = []
    n = max(1, len(sites))
    kw = pos_kw(ws, int(did), ca)                       # W15: the structure feature's positions, every read alike
    for i, s in enumerate(sites):                       # a loop over the sites (images)
        ctx.check()
        arr = files.get(int(s), channel)
        pos = ws.site_positions(int(did), int(s), carearea=ca, **kw)
        out.append((int(s), arr, pos))
        ctx.progress((i + 1) / float(n), "site %d" % int(s))
    return out


def fit_build_job(ctx: Any, ws: Any, did: int, ca: str, sites: Sequence[int], channel: str, crop: int,
                  placement: Any, size: Sequence[int], roi: Optional[Sequence[int]], polarity: str) -> Any:
    """`fit_sites`' request for the other sites of the care area (their images read here)."""
    import semlab.data.placement as arith_mod
    from semlab.ml.profiles import SiteInput, SitesJob, arithmetic_of
    inputs = [SiteInput(s, arr, pos) for s, arr, pos in _site_inputs(ctx, ws, did, ca, sites, channel, crop)]
    return SitesJob(placement, (int(size[0]), int(size[1])), None if roi is None else tuple(int(v) for v in roi),
                    polarity, inputs, arithmetic_of(arith_mod))


def refine_build_job(ctx: Any, ws: Any, did: int, ca: str, channel: str, crop: int, placement: Any,
                     size: Sequence[int], offsets: Dict[int, Sequence[float]], grids: Dict[int, Any],
                     pitch: Sequence[float], polarity: str, best_point: Optional[Sequence[float]],
                     lines: Optional[Dict[str, Any]] = None,
                     measured: Optional[Dict[int, Any]] = None) -> Any:
    """`refine_positions`' request: every site with a level-2 grid (the pinned one and the fitted ones), its image,
    the csv's positions placed (level 1) and their SRCROW. `lines` ({strip_half, point, centre_by}): the kind
    `lines` (D-57), each position with its csv row."""
    import numpy as np
    from semlab.ml.refine import RefineJob, RefineSite
    sites = sorted(int(s) for s in grids)
    out = []
    for s, arr, pos in _site_inputs(ctx, ws, did, ca, sites, channel, crop):
        csv_px = placed(pos, placement, size, offsets.get(s))
        g = np.asarray(grids[s], dtype=np.float64)
        if g.shape != csv_px.shape:
            continue
        m = (measured or {}).get(s)         # W15 round 6: a position placed by the grid is not read (found False, kept there)
        out.append(RefineSite(s, arr, g, csv_px, pos["SRCROW"].to_numpy(),
                              pos["ROW"].to_numpy() if lines is not None else None,
                              None if m is None or len(m) != len(g) else np.asarray(m, dtype=bool)))
    extra = {} if lines is None else {"kind": "lines", "strip_half": float(lines["strip_half"]),
                                      "point": str(lines["point"]), "centre_by": str(lines.get("centre_by", "mean"))}
    for k in ("min_match", "min_amp", "centre_level", "smooth_px"):      # the Advanced row's (None: today's)
        if lines is not None and lines.get(k) is not None:
            extra[k] = float(lines[k])
    if lines is not None:
        for k in ("polarity_x", "polarity_y"):
            if lines.get(k):
                extra[k] = str(lines[k])
        if lines.get("x_pitch") is not None:
            extra["x_pitch"] = float(lines["x_pitch"])
    return RefineJob(out, (float(pitch[0]), float(pitch[1])), polarity,
                     None if best_point is None else (float(best_point[0]), float(best_point[1])),
                     np.asarray(placement.matrix(), dtype=np.float64), channel, **extra)


def csv_features(ws: Any, did: int, ca: str) -> List[str]:
    """The csv's own features in a care area (the collection facts of the csv alone), the `GLR_*` first."""
    facts = ws.collection_facts(ws.one_csv_collection(int(did)), carearea=ca)
    from semlab.data import image_feature_kind
    # the csv's own measurements only: IMG_DX / IMG_DY and the features at the positions ride in the load too
    # (contracts 1.7), and an image feature is no check of a placement nor a partner of itself
    feats = [str(f) for f in facts.features if not image_feature_kind(str(f))]
    return sorted(feats, key=lambda f: (not f.upper().startswith("GLR_"), f))


def score_build_job(ctx: Any, ws: Any, did: int, ca: str, channel: str, crop: int, placement: Any,
                    size: Sequence[int], offsets: Dict[int, Sequence[float]], refined: Any, pitch: Sequence[float],
                    check: Optional[str], taken_in: Dict[int, Any]) -> Any:
    """`placement_score`'s request at the refined points (`refined`: RefineResult), the csv's GLR_ features (all of
    its features when it has none) as the candidates; a position the user took in counts as found."""
    import numpy as np
    from semlab.ml.placescore import ScoreJob, ScoreSite
    feats = csv_features(ws, did, ca)
    glr = [f for f in feats if f.upper().startswith("GLR_")]
    use = glr or feats
    by = {int(r.site): r for r in refined.sites}
    out = []
    kw = pos_kw(ws, int(did), ca)
    for s, arr, pos in _site_inputs(ctx, ws, did, ca, sorted(by), channel, crop):
        r = by[s]
        frame = ws.site_positions(int(did), int(s), carearea=ca, features=use, **kw)
        vals = frame[use].to_numpy(dtype=np.float64)
        found = np.asarray(r.found, dtype=bool).copy()
        for i in taken_in.get(s, ()):
            if 0 <= int(i) < len(found):
                found[int(i)] = True
        out.append(ScoreSite(s, arr, np.asarray(r.refined_px, dtype=np.float64), vals, found,
                             placed(pos, placement, size, offsets.get(s)), frame["SRCROW"].to_numpy()))
    return ScoreJob(out, list(use), (float(pitch[0]), float(pitch[1])), check=check or None, channel=channel)


def score_placed_job(ctx: Any, ws: Any, did: int, ca: str, channel: str, crop: int, placement: Any,
                     size: Sequence[int], offsets: Dict[int, Sequence[float]], sites: Sequence[int],
                     pitch: Sequence[float], check: Optional[str]) -> Any:
    """`placement_score`'s request at the placed points of every site (no refinement yet: every position counts)."""
    import numpy as np
    from semlab.ml.placescore import ScoreJob, ScoreSite
    feats = csv_features(ws, did, ca)
    glr = [f for f in feats if f.upper().startswith("GLR_")]
    use = glr or feats
    out = []
    kw = pos_kw(ws, int(did), ca)
    for s, arr, pos in _site_inputs(ctx, ws, did, ca, sorted(int(x) for x in sites), channel, crop):
        frame = ws.site_positions(int(did), int(s), carearea=ca, features=use, **kw)
        pts = placed(pos, placement, size, offsets.get(s))
        out.append(ScoreSite(s, arr, np.asarray(pts, dtype=np.float64), frame[use].to_numpy(dtype=np.float64),
                             np.ones(len(pts), dtype=bool), pts, frame["SRCROW"].to_numpy()))
    return ScoreJob(out, list(use), (float(pitch[0]), float(pitch[1])), check=check or None, channel=channel)


def map_build_job(ctx: Any, ws: Any, did: int, ca: str, channel: str, crop: int, placement: Any,
                  size: Sequence[int], offsets: Dict[int, Sequence[float]], sites: Sequence[int],
                  pitch: Sequence[float], feature: str, found: Dict[int, Any]) -> Any:
    """`offset_map`'s request (refinement off: it asks about the placement)."""
    import numpy as np
    import semlab.data.placement as arith_mod
    from semlab.data.placement import positions_xy, site_centre
    from semlab.ml.placescore import MapSite, OffsetMapJob
    from semlab.ml.profiles import arithmetic_of
    out = []
    kw = pos_kw(ws, int(did), ca)
    for s, arr, pos in _site_inputs(ctx, ws, did, ca, sorted(int(x) for x in sites), channel, crop):
        frame = ws.site_positions(int(did), int(s), carearea=ca, features=[feature], **kw)
        f = found.get(s)
        out.append(MapSite(s, arr, positions_xy(pos), frame[feature].to_numpy(dtype=np.float64), offsets.get(s),
                           None if f is None else np.asarray(f, dtype=bool), site_centre(pos)))
    return OffsetMapJob(out, placement, (int(size[0]), int(size[1])), arithmetic_of(arith_mod),
                        (float(pitch[0]), float(pitch[1])), feature, channel=channel)


# ------------------------------------------------------------------------------- the flip the profiles cannot tell

FLIP_WAYS = ("none", "x", "y", "both")      # relative to the turn: both = the turn and 180 more, no flip
FLIP_SHUFFLES = 200                          # shuffles per way for its chance (four ways of one site: seconds)
FLIP_MIN_SHARE = 0.5                         # a way whose comb leaves more than half the positions off the peaks: not
#                                              a candidate (it does not fit the image at this pick)


def flip_way(turn: float, way: str) -> Tuple[float, str]:
    """(rotation, flip) of one of FLIP_WAYS about `turn` (0 or 90: the turn the profiles proposed or the user set)."""
    t = float(turn) % 180.0
    if way == "both":
        return (t + 180.0) % 360.0, "none"
    return t, ("none" if way == "none" else way)


def way_of(rotation: float, flip: str) -> str:
    """The FLIP_WAYS name of a (rotation, flip) about its own turn (0 or 90)."""
    import numpy as np
    from semlab.data.placement import Placement
    a = np.sign(np.round(np.asarray(Placement(1.0, 1.0, float(rotation), str(flip), 0.0, 0.0).matrix(), dtype=float),
                         9))
    for w in FLIP_WAYS:
        r, f = flip_way(float(rotation), w)
        b = np.sign(np.round(np.asarray(Placement(1.0, 1.0, r, f, 0.0, 0.0).matrix(), dtype=float), 9))
        if np.array_equal(a, b):
            return w
    return "none"   # pragma: no cover - the four cover every axis-aligned way


def flip_build_job(ctx: Any, ws: Any, did: int, ca: str, site: int, data: Dict[str, Any], picks: Dict[str, Any],
                   turn: float, check: Optional[str], turn_told: bool = True,
                   pixel_sizes: Optional[Sequence[float]] = None) -> Dict[str, Any]:
    """The request of `flip_scores` for the site on screen: its image, peaks, positions, the pick, and the csv's
    gray-level features (all of its features when it has no GLR_) as the candidates of the check. `turn_told`: False
    while the profiles could not tell the turn (0 or 90) and the user has not set it (E-523: no flip is proposed)."""
    import numpy as np
    feats = csv_features(ws, did, ca)
    glr = [f for f in feats if f.upper().startswith("GLR_")]
    use = glr or feats
    ctx.check()
    frame = ws.site_positions(int(did), int(site), carearea=ca, features=use, **pos_kw(ws, int(did), ca))
    py, px = data["peaks_y"], data["peaks_x"]
    a = px.pitch_px if px.found else py.pitch_px
    b = py.pitch_px if py.found else px.pitch_px
    return {"site": int(site), "arr": data["arr"], "peaks_y": py, "peaks_x": px, "positions": data["positions"],
            "row": float(picks["row"]), "col": float(picks["col"]), "index": int(picks["index"]),
            "size": tuple(int(v) for v in data["size"]), "turn": float(turn), "features": list(use),
            "values": frame[use].to_numpy(dtype=np.float64), "pitch": (float(a), float(b)),
            "check": check if check in use else None, "turn_told": bool(turn_told),
            "pixel_sizes": pixel_sizes if pixel_sizes is not None else data.get("pixel_sizes")}


def flip_scores(req: Dict[str, Any]) -> Dict[str, Any]:
    """[process] D-51's score at the comb for the four ways the profiles cannot tell apart (flip none, x, y, both
    about the turn): each way pinned at the same pick (`pin`, decide_flip off), the gray level read at its grid points
    (level 2) against the csv's features of the site. The check is the one given, else the feature that reaches the
    highest |r| in any way (its chance: the highest of the ways' best-candidate chance). Told apart when the best way
    leads the second by WAY_GAP (the offset map's rule) and is above chance; otherwise "cannot tell". Nothing is
    chosen: the user picks (the page offers the four).

    E-523: a feature that cannot tell neighbours apart (at its best way, the grid moved one pitch along x or y reaches
    an |r| within NEIGHBOUR_GAP of the grid's own: the score's "cannot tell neighbours apart") is never the check; and
    while the turn is not told (`turn_told` False) the four numbers are shown but no flip is proposed: the words say
    the turn must be settled first."""
    import numpy as np
    import semlab.data.placement as arith
    from semlab.ml.placescore import NEIGHBOUR_GAP, WAY_GAP, ScoreJob, ScoreSite, placement_score
    from semlab.ml.profiles import pin
    n = len(req["positions"])
    a_px, b_px = (float(v) for v in req["pitch"])
    shifts = ((a_px, 0.0), (-a_px, 0.0), (0.0, b_px), (0.0, -b_px))
    rows = []
    for way in FLIP_WAYS:
        rot, fl = flip_way(req["turn"], way)
        row = {"way": way, "rotation": rot, "flip": fl, "n_on": 0, "ranking": {}, "chance": float("nan"),
               "why": ""}
        try:
            p = pin(req["peaks_y"], req["peaks_x"], req["positions"], req["row"], req["col"], req["index"],
                    req["size"], arith, rot, fl, False, pixel_sizes=req.get("pixel_sizes"))
        except Exception as e:  # noqa: BLE001 - a way the pick cannot take is said, not fatal
            row["why"] = str(e)
            rows.append(row)
            continue
        g = np.asarray(p.grid_px, dtype=np.float64)
        ok = np.isfinite(g).all(axis=1)
        row["n_on"] = int(ok.sum())
        if row["n_on"] < max(3, FLIP_MIN_SHARE * n):
            row["why"] = "the comb leaves %d of %d positions without a peak" % (n - row["n_on"], n)
            rows.append(row)
            continue
        sc = placement_score(ScoreJob([ScoreSite(req["site"], req["arr"], g, req["values"], ok)], req["features"],
                                      req["pitch"], check=req["check"], shuffles=FLIP_SHUFFLES, seed=0))
        row["ranking"] = {f.name: float(f.r) for f in sc.ranking}
        row["chance"] = float(sc.chance)
        # one pitch away along x and y in this way: the best |r| of each feature there (its neighbours)
        nb = {}     # type: Dict[str, float]
        for dx, dy in shifts:
            gs = g + np.array([dx, dy])
            oks = np.isfinite(gs).all(axis=1)
            if int(oks.sum()) < 3:
                continue
            try:
                s2 = placement_score(ScoreJob([ScoreSite(req["site"], req["arr"], gs, req["values"], oks)],
                                              req["features"], req["pitch"], shuffles=1, seed=0))
            except Exception:  # noqa: BLE001 - a shift off the image reads nothing: no neighbour there
                continue
            for f in s2.ranking:
                if f.r == f.r:
                    nb[f.name] = max(nb.get(f.name, 0.0), abs(float(f.r)))
        row["neighbour"] = nb
        rows.append(row)
    scored = [r for r in rows if r["ranking"]]

    def blind(f: str) -> bool:
        """The feature cannot tell neighbours apart: at its best way, one pitch away is within NEIGHBOUR_GAP."""
        have = [r for r in scored if r["ranking"].get(f) == r["ranking"].get(f) and f in r["ranking"]]
        if not have:
            return False
        top = max(have, key=lambda r: abs(r["ranking"][f]))
        near = top.get("neighbour", {}).get(f)
        return near is not None and near >= abs(top["ranking"][f]) - NEIGHBOUR_GAP

    names = sorted(set().union(*[set(r["ranking"]) for r in scored])) if scored else []
    blinds = [f for f in names if blind(f)]
    check = req["check"]
    given_blind = check is not None and check in blinds
    if check is None and scored:
        # the feature that tells the ways apart best: the largest lead of its best way over its second (a smooth
        # feature reaches a high |r| every way and tells nothing), among those that tell neighbours apart
        def lead(f: str) -> float:
            v = sorted([abs(r["ranking"][f]) for r in scored if f in r["ranking"] and r["ranking"][f] ==
                        r["ranking"][f]] + [0.0] * (len(FLIP_WAYS) - len(scored)), reverse=True)
            return (v[0] - v[1]) if len(v) > 1 else (v[0] if v else 0.0)
        able = [f for f in names if f not in blinds]
        check = max(able, key=lead) if able else None
    for r in rows:
        v = r["ranking"].get(check) if check else None
        r["score"] = abs(float(v)) if v is not None and v == v else float("nan")
    fin = sorted((r for r in rows if r["score"] == r["score"]), key=lambda r: -r["score"])
    chance = max([r["chance"] for r in scored if r["chance"] == r["chance"]] or [float("nan")])
    best = fin[0]["way"] if fin else None
    margin = (fin[0]["score"] - (fin[1]["score"] if len(fin) > 1 else 0.0)) if fin else float("nan")
    told = bool(fin) and margin >= WAY_GAP and fin[0]["score"] > chance and not given_blind and \
        bool(req.get("turn_told", True))
    nums = ", ".join("%s %s" % (r["way"], ("%.2f" % r["score"]) if r["score"] == r["score"] else "-") for r in rows)
    skipped = ("; %s cannot tell neighbours apart, so not used" % ", ".join(blinds[:3]) +
               (" and %d more" % (len(blinds) - 3) if len(blinds) > 3 else "")) if blinds and not given_blind else ""
    if scored and check is None:
        words = ("Flip at the comb: cannot tell: every feature of the csv cannot tell neighbours apart (%s), so "
                 "none can tell the flip; pick it by hand." % ", ".join(blinds[:3]))
    elif given_blind:
        words = ("Flip at the comb, |r| of %s: %s; cannot tell: %s cannot tell neighbours apart, so it cannot tell "
                 "the flip (pick another check feature)." % (check, nums, check))
    elif fin and not req.get("turn_told", True):
        words = ("Flip at the comb, |r| of %s: %s at turn %g; no flip proposed: the turn is not told (the profiles "
                 "cannot tell 0 from 90): settle it first (Turn 0 ok if it is right, or Turn 90; the flips are scored again)%s." % (
                     check, nums, float(req["turn"]) % 180.0, skipped))
    elif not fin:
        words = "Flip at the comb: no way could be scored (%s)." % "; ".join(
            "%s: %s" % (r["way"], r["why"]) for r in rows if r["why"])
    elif told:
        words = "Flip at the comb, |r| of %s: %s; %s leads by %.2f (rule %.2f, chance %.2f)%s: pick it." % (
            check, nums, best, margin, WAY_GAP, chance, skipped)
    else:
        words = "Flip at the comb, |r| of %s: %s; cannot tell: %s leads by %.2f, under the rule's %.2f%s%s." % (
            check, nums, best, margin, WAY_GAP, "" if fin[0]["score"] > chance else
            " and not above chance %.2f" % chance, skipped)
    return {"site": req["site"], "turn": req["turn"], "turn_told": bool(req.get("turn_told", True)),
            "blind": blinds, "check": check, "ways": rows, "best": best,
            "margin": float(margin), "rule": float(WAY_GAP), "chance": float(chance), "told": told, "words": words}


def store_job(ctx: Any, ws: Any, did: int, ca: str, placement: Any, set_by: str, offsets: Dict[int, Any],
              pinned: Optional[int], unit: Optional[str] = None) -> Dict[str, Any]:
    """"Use for this csv and care area": the placement, and each site's own offset (the pinned site's cleared: the
    placement is its own)."""
    keep_choice(ws, did, ca)
    p = ws.set_placement(int(did), ca, placement, set_by=set_by, unit_nm=unit or None)
    done = {}
    for s, off in sorted(offsets.items()):
        if off is None:
            continue
        done[int(s)] = ws.set_site_offset(int(did), int(s), (float(off[0]), float(off[1])), carearea=ca,
                                          set_by=set_by)
    if pinned is not None and int(pinned) not in done:
        ws.clear_site_offset(int(did), int(pinned), carearea=ca)
    return {"placement": p, "offsets": done}


def with_lines_extra(result: Any, columns: Optional[Sequence[Any]], sites: Sequence[int],
                     x_pitch: Optional[float]) -> Any:
    """`result` (a RefineResult of the kind lines) with the keys the store keeps beside builder-ml's (E-562): `x_pitch`
    in use and `columns` {site: LinesFit.columns[i]}; the `lines` stays builder-ml's fields, as a mapping."""
    import dataclasses
    L = getattr(result, "lines", None)
    if L is None:
        return result
    d = dict((f.name, getattr(L, f.name)) for f in dataclasses.fields(L))
    if x_pitch is not None and x_pitch == x_pitch:
        d["x_pitch"] = float(x_pitch)
    if columns:
        d["columns"] = dict((int(s), c) for s, c in zip(sites, columns) if c is not None)
    return dataclasses.replace(result, lines=d)


def store_refined_job(ctx: Any, ws: Any, did: int, ca: str, result: Any, channel: str,
                      offsets: Dict[int, Any], columns: Optional[Sequence[Any]] = None,
                      column_sites: Sequence[int] = (), x_pitch: Optional[float] = None,
                      typed: Optional[Dict[str, Any]] = None) -> Any:
    by = ("semlab.ml.fswrefine 1 (Images tab)" if getattr(result, "lines", None) is not None
          else "semlab.ml.refine 1 (Images tab)")
    keep_choice(ws, did, ca)
    result = with_lines_extra(result, columns, column_sites, x_pitch)
    # `typed` (E-601; the kind lines): the settings as typed, None for automatic, kept in place of what the result used
    return ws.set_refined(int(did), ca, result, channel=channel,
                          site_offsets={int(s): o for s, o in offsets.items() if o is not None}, made_by=by,
                          typed=dict(typed) if typed and getattr(result, "lines", None) is not None else None)


def lines_stale_job(ctx: Any, ws: Any, did: int, ca: str, channel: Optional[str]) -> str:
    """Why the kept refined points of the lines kind are stale ('' when they hold or none are kept)."""
    rp = ws.refined_points(int(did), ca, channel=channel, align=False)        # no alignment: no rows read
    return "" if rp is None else str(rp.stale or "")


def accept_job(ctx: Any, ws: Any, did: int, ca: str, score: Any, offset_map: Any, channel: str) -> Any:
    """"Accept this placement": the proof kept with the score and the map, at the refined points of `channel`."""
    ws.set_placement_proof(int(did), ca, score, offset_map, accepted_by="user", channel=channel, refined=channel,
                           made_by="Images tab")
    return ws.placement_accepted(int(did), ca)


def proof_words_job(ctx: Any, ws: Any, did: int, ca: str) -> Any:
    return ws.placement_accepted(int(did), ca)


def map_picture(offset_map: Any, way: int) -> Any:
    """The offset map of one way (turn and flip) as an RGB picture (viridis, r from 0 to 1 of |r|), one pixel per
    cell, rows down as dy grows: drawn in a MarkedImage with the peak marked."""
    import numpy as np
    from PIL import Image
    from semlab.plot.palette import sequential_rgb
    r = np.abs(np.asarray(offset_map.r[int(way)], dtype=np.float64))
    rgb = sequential_rgb(r.ravel(), 0.0, 1.0).reshape(r.shape + (3,))
    return Image.fromarray(np.ascontiguousarray(rgb.astype(np.uint8)), "RGB")


def structure_picture(mean: Any, lo_pct: float = 0.0, hi_pct: float = 100.0) -> Any:
    """The mean structure as a gray picture: its own range (0 - 100 %), or between the `lo_pct` and `hi_pct`
    percentiles of its pixels (W15 C: the contrast slider of the Position features page)."""
    import numpy as np
    from PIL import Image
    a = np.asarray(mean.image, dtype=np.float64)
    fin = a[np.isfinite(a)]
    if not len(fin):
        lo, hi = 0.0, 1.0
    elif (float(lo_pct), float(hi_pct)) == (0.0, 100.0):
        lo, hi = float(fin.min()), float(fin.max())
    else:
        lo, hi = (float(v) for v in np.percentile(fin, [float(lo_pct), float(hi_pct)]))
    out = np.clip((np.nan_to_num(a, nan=lo) - lo) / ((hi - lo) or 1.0) * 255.0, 0, 255).astype(np.uint8)
    return Image.fromarray(out, "L")


# ------------------------------------------------------------------------------- lines between bars (D-57, W10)
# The structure Lines between bars: two ROIs (one per projection), a polarity per axis, the direction of the csv's
# axes against the image, both best points (peak top, geometric centre) kept by one refinement. Thread jobs read
# and write the workspace and build the requests of semlab.ml.fswlines / semlab.ml.fswrefine (process jobs).

POL_X, POL_Y = "dark", "bright"     # the csv's columns are the dark gaps of the x profile, its rows the bright lines
STRIP_MIN, STRIP_MAX, STRIP_DEFAULT = 1, 12, 4
POINTS = ("peak", "centre")
POINT_WORDS = {"peak": "Peak top", "centre": "Geometric centre"}


def lines_args_key(roi_x: Any, roi_y: Any, pol_x: str, pol_y: str, x_pitch: Any = None, smooth_px: Any = None) -> tuple:
    """The arguments a read of the lines kind's profiles was asked with, as one comparable tuple (ROIs as int tuples)."""
    def box(r: Any) -> Any:
        return None if r is None else tuple(int(v) for v in r)
    return (box(roi_x), box(roi_y), str(pol_x), str(pol_y), None if x_pitch is None else float(x_pitch),
            None if smooth_px is None else float(smooth_px))


def lines_profile_of(arr: Any, roi_x: Optional[Sequence[int]], roi_y: Optional[Sequence[int]], pol_x: str,
                     pol_y: str, x_pitch: Optional[float] = None, smooth_px: Optional[float] = None) -> Dict[str, Any]:
    """The profiles of the lines kind: the x projection of `roi_x` (its gaps: `pol_x`, the csv's columns), and the y
    projection of the gap columns inside `roi_y` (its lines: `pol_y`, the csv's rows). `x_pitch`, `smooth_px`: the
    Advanced row's (None: found, today's smoothing). {x_profile (Profiles), peaks_x, y (the y profile or None), y_start,
    lines (LinePeaks or None), n_gap_cols, words, asked (`lines_args_key` of the arguments given: the page compares it
    with what is in force, W15 B)}. The curves are the raw means of the pixels read (nothing taken out)."""
    out = _lines_profile_read(arr, roi_x, roi_y, pol_x, pol_y, x_pitch, smooth_px)
    out["asked"] = lines_args_key(roi_x, roi_y, pol_x, pol_y, x_pitch, smooth_px)
    return out


def _lines_profile_read(arr: Any, roi_x: Optional[Sequence[int]], roi_y: Optional[Sequence[int]], pol_x: str,
                        pol_y: str, x_pitch: Optional[float], smooth_px: Optional[float]) -> Dict[str, Any]:
    from semlab.ml import fswlines as fl
    from semlab.ml.errors import MlError
    try:
        prof, px = fl.x_gaps(arr, roi_x, pol_x, x_pitch)
    except MlError as e:                    # a pitch the profile cannot take: the profile is read as found, and says so
        out = _lines_profile_read(arr, roi_x, roi_y, pol_x, pol_y, None, smooth_px)
        out["words"] = "%s (the pitch is read as found)" % e
        return out
    out = {"x_profile": prof, "peaks_x": px, "y": None, "y_start": 0, "lines": None, "n_gap_cols": 0, "words": "",
           "roi_x": None if roi_x is None else tuple(int(v) for v in roi_x),
           "roi_y": None if roi_y is None else tuple(int(v) for v in roi_y), "pol_x": pol_x, "pol_y": pol_y}
    if not px.found:
        out["words"] = "x profile: %s" % px.words
        return out
    try:
        yp, top, ncol = fl.y_profile(arr, px.centres, px.pitch_px, roi_y)
    except MlError as e:
        out["words"] = str(e)
        return out
    lp = fl.line_peaks(yp, pol_y, top, smooth_px)
    out.update({"y": yp, "y_start": int(top), "lines": lp, "n_gap_cols": int(ncol)})
    out["words"] = "x: %s. y: %s" % (px.words, lp.words)
    # W15 B: the curve on screen is the raw mean of the pixels it says it reads: the range is named (the whole image
    # when no ROI is in force)
    h = int(arr.shape[0])
    out["words"] += " The y curve is the mean of %d gap columns, rows %d to %d of %d." % (
        int(ncol), int(top), int(top) + len(yp), h)
    return out


def lines_profile_job(ctx: Any, arr: Any, roi_x: Optional[Sequence[int]], roi_y: Optional[Sequence[int]], pol_x: str,
                      pol_y: str, x_pitch: Optional[float] = None, smooth_px: Optional[float] = None) -> Dict[str, Any]:
    return lines_profile_of(arr, roi_x, roi_y, pol_x, pol_y, x_pitch, smooth_px)


def lines_pitch(lines: Dict[str, Any]) -> Tuple[float, float]:
    """(x pitch, y pitch) of the lines kind's profiles in pixels: a gap period, a pair of lines."""
    px, lp = lines["peaks_x"], lines.get("lines")
    a = float(px.pitch_px) if px.found else float("nan")
    b = float(lp.pitch_px) if lp is not None and lp.found else float("nan")
    return a, b


# -- the direction in words

def way_text(axis: str, sign: float) -> str:
    """'same as the image' when the csv's y grows up the image (the picture's up is the csv's up: the data layer's flip
    'none', sign_y -1) or its x grows to the right; 'opposite to the image' the other way."""
    same = float(sign) < 0 if axis == "y" else float(sign) > 0
    return "same as the image" if same else "opposite to the image"


def way_tip(axis: str, sign: float) -> str:
    if axis == "y":
        return ("the csv's y grows up the image" if float(sign) < 0 else "the csv's y grows down the image, with its rows")
    return "the csv's x grows to the right" if float(sign) > 0 else "the csv's x grows to the left"


def direction_line(rec: Any) -> str:
    """'csv y: opposite to the image; csv x: same as the image' (an axis not told: 'cannot tell (shown: ...)')."""
    parts = []
    for axis, sign, dec in (("y", rec.sign_y, rec.decided_y), ("x", rec.sign_x, rec.decided_x)):
        parts.append("csv %s: %s" % (axis, way_text(axis, sign) if dec else "cannot tell (default: %s)" % way_text(
            axis, sign)))
    return "; ".join(parts)


def direction_how(rec: Any) -> str:
    """How it was decided, with the scores: the spacings, the score against the check feature (the best way's |r|
    against chance and the other ways), the user, or the words of why it cannot tell."""
    by = str(rec.by)
    if by == "user":
        return "Your choice (stored for this csv and care area; every site follows)."
    if by == "spacings":
        return "Told by the csv's spacings (stored; every site follows)."
    sc = dict(rec.scores or {})
    best = max(sc.items(), key=lambda kv: kv[1][0]) if sc else None
    if by == "score" and best is not None:
        others = [v[0] for k, v in sc.items() if k != best[0]]
        # W15 round 6: it stands beside the "Direction by" picker now (a third of the pane narrower): shorter, still whole
        return "Told by the score against %s: |r| %.2f (chance %.2f; others %.2f)." % (
            rec.check, best[1][0], best[1][1], max(others) if others else 0.0)
    why = str(rec.words or "").split(" [")[0]
    if best is not None:
        why = "Cannot tell: the best way scores |r| %.2f against %s, chance %.2f. %s" % (best[1][0], rec.check or "-",
                                                                                         best[1][1], why)
    return why or "Cannot tell which way the csv's axes run."


def counts_words(fit: Any) -> Tuple[str, bool, List[str]]:
    """The counts the csv asks of the image, as `propose_lines` found them: ('30 rows of the csv, 30 lines found; 20
    columns, 18 gaps, 2 by the grid' (the grid's share said where it is not nought), every csv row and column has a place (`positioned_all`,
    W15 round 6: a row or column with no line or gap is placed by the grid, drawn and said as such, and only a place off the
    image refuses; more found than asked is no refusal either), the warnings it said about the counts that do not)."""
    ok = bool(getattr(fit, "positioned_all", fit.placed_all))
    sums = set()
    per = []
    reads = list(fit.readings or [])
    for i, (sf, cb) in enumerate(zip(fit.sites, fit.combs)):
        if cb is None:
            continue
        cy, cx = cb
        rd = reads[i] if i < len(reads) else None
        gy, gx = (int(rd[0].n_grid), int(rd[1].n_grid)) if rd is not None else (0, 0)
        t = (int(cy.n_rows), int(cy.n_peaks), int(cx.n_rows), int(cx.n_peaks), gy, gx)
        sums.add(t)
        per.append((int(sf.site), t))
    warn = [w for w in fit.words if "the csv has" in w or "not fitted" in w or "No site" in w]
    if not per:
        return "No site was fitted.", False, warn

    def span(vals: Sequence[int]) -> str:
        lo, hi = min(vals), max(vals)
        return "%d" % lo if lo == hi else "%d to %d" % (lo, hi)

    def text(t: Tuple[int, ...], gy: str, gx: str) -> str:
        # without a row or column placed by the grid the words are what they were; with some, the count follows its axis
        rows = ("%d rows, %d lines found, %s by the grid" % (t[0], t[1], gy)) if gy else (
            "%d rows of the csv, %d lines found" % t[:2])
        cols = ("%d columns, %d gaps, %s by the grid" % (t[2], t[3], gx)) if gx else "%d columns, %d gaps" % t[2:4]
        return "%s; %s" % (rows, cols)
    base = set(t[:4] for _s, t in per)
    if len(base) == 1:
        gy = span([t[4] for _s, t in per]) if any(t[4] for _s, t in per) else ""
        gx = span([t[5] for _s, t in per]) if any(t[5] for _s, t in per) else ""
        return text(per[0][1], gy, gx), ok, warn
    return "; ".join("site %d: %s" % (s, text(t, str(t[4]) if t[4] else "", str(t[5]) if t[5] else ""))
                     for s, t in per), ok, warn


# -- the user's say on the found lines and gaps (W15-ui-free-counts)
# The csv's rows and columns need not be as many as the lines and gaps found in the ROIs: the program lays the csv's
# comb on the best run of what was found and says which found peaks are used; the user leaves a found line or gap out
# (a click) or takes it back, and shifts the comb by whole lines (four buttons). The say is numbers (places in pixels
# from the middle of the program's own comb, whole lines), the same for every site of a csv and care area.

SAY_KEYS = ("leave_out_y", "shift_y", "leave_out_x", "shift_x")
# W15 round 6 (the owner's own handle): per axis the start (the place, pixels from the reference comb's middle, of the found
# peak the comb's `start_row`-th tooth stands on) and the count of teeth that keep a measured peak. The workspace does not
# store them yet (builder-data is doing that): the page holds them, `say_stored` hands the store what it knows, and
# `say_merged` puts a stored say back beside what the page holds.
HAND_KEYS = ("start_y", "start_row_y", "count_y", "start_x", "start_row_x", "count_x")
MAX_SHIFT = 40
STATUS_WORDS = {0: "used", 1: "left out by you", 2: "found, not used"}


def empty_say() -> Dict[str, Any]:
    return {"leave_out_y": (), "shift_y": 0, "start_y": None, "start_row_y": 0, "count_y": None,
            "leave_out_x": (), "shift_x": 0, "start_x": None, "start_row_x": 0, "count_x": None}


def clean_say(say: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """`say` as `LinesJob` / `relay_lines` take it: tuples of floats and whole numbers (start a float or None, start_row a
    whole number, count a whole number or None); None or missing keys: no say."""
    s = say or {}
    out = {}    # type: Dict[str, Any]
    for a in ("y", "x"):
        out["leave_out_" + a] = tuple(float(v) for v in (s.get("leave_out_" + a) or ()))
        out["shift_" + a] = int(s.get("shift_" + a) or 0)
        st, ct = s.get("start_" + a), s.get("count_" + a)
        out["start_" + a] = None if st is None else float(st)
        out["start_row_" + a] = int(s.get("start_row_" + a) or 0)
        out["count_" + a] = None if ct is None else int(ct)
    return out


def say_is_empty(say: Optional[Dict[str, Any]]) -> bool:
    return clean_say(say) == empty_say()


def stored_keys() -> Tuple[str, ...]:
    """The parts of the say the workspace stores (`semlab.data.rois.SAY_KEYS`: four today, the start and the count when
    builder-data has made room for them)."""
    from semlab.data.rois import SAY_KEYS as STORED
    return tuple(STORED)


def say_stored(say: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """The part of `say` the workspace stores."""
    s = clean_say(say)
    return {k: s[k] for k in stored_keys() if k in s}


def say_merged(stored: Optional[Dict[str, Any]], current: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """What the store gave back (`rec.say()`) with the parts it does not keep taken from the page's own say."""
    out = clean_say(current)
    got = clean_say(stored)
    for k in stored_keys():
        if k in got:
            out[k] = got[k]
    return out


def say_start(say: Optional[Dict[str, Any]], axis: str, number: int, q_px: Sequence[float]) -> Dict[str, Any]:
    """The say with the comb started at `number` of the found lines (axis 'y') or gaps ('x') of one site, counted from the
    top / left: 1 puts the comb's first tooth on the first found peak, 3 on the third; 0 puts the SECOND tooth on the first
    found peak (the ROI misses the first row or column), -1 the third. The place is the peak's `q_px` (the number the
    leave-out stores): it holds on every site, as the peaks of every site are measured from the same reference comb."""
    s = clean_say(say)
    n = int(number)
    k = min(max(n - 1, 0), max(0, len(q_px) - 1))
    s["start_" + axis] = float(q_px[k]) if len(q_px) else None
    s["start_row_" + axis] = max(1 - n, 0)
    return s


def say_unstarted(say: Optional[Dict[str, Any]], axis: str) -> Dict[str, Any]:
    s = clean_say(say)
    s["start_" + axis], s["start_row_" + axis] = None, 0
    return s


def say_counted(say: Optional[Dict[str, Any]], axis: str, n: Optional[int], n_asked: int) -> Dict[str, Any]:
    """The say with at most `n` of the csv's rows (columns) keeping a measured line (gap); None, or all of them: no limit."""
    s = clean_say(say)
    s["count_" + axis] = None if n is None or int(n) >= int(n_asked) else max(1, int(n))
    return s


def hand_start_number(part: Dict[str, Any], say: Optional[Dict[str, Any]], axis: str) -> Optional[int]:
    """The start number a site's reading stands on, in the terms of `say_start`: the user's (from the peak nearest the start
    in the say) or the program's own (the first used peak's number less its tooth's number up the image). None: no peak."""
    q = part["q"]
    if not q:
        return None
    s = clean_say(say)
    st = s["start_" + axis]
    if st is not None:
        k = min(range(len(q)), key=lambda i: abs(q[i] - st))
        return (k + 1) - int(s["start_row_" + axis])
    used = [k for k, v in enumerate(part["status"]) if int(v) == 0]
    place = [p for p in part.get("place", []) if p == p]
    if not used or not place or part["row"][used[0]] < 0 or part["row"][used[0]] >= len(part.get("place", [])):
        return 1 if used or not part["status"] else None
    mine = part["place"][part["row"][used[0]]]
    if mine != mine:
        return None
    tooth = sum(1 for p in place if p < mine - 1e-9)
    return used[0] + 1 - tooth


def hand_count_number(part: Dict[str, Any]) -> int:
    """How many of the csv's rows (columns) keep a measured line (gap) on a site: the user's count, else what is used."""
    c = part.get("count")
    return int(c) if c is not None else int(part["n_used"])


def say_toggled(say: Dict[str, Any], axis: str, q_px: Sequence[float], status: Sequence[int], k: int) -> Dict[str, Any]:
    """The say after a click on found peak `k` of one site's reading (`axis` 'y': lines, 'x': gaps): a used or unused peak is
    left out (its `q_px` is stored), a peak the user left out is taken back (the stored number nearest its `q_px`
    goes)."""
    s = clean_say(say)
    key = "leave_out_" + axis
    cur = list(s[key])
    q = float(q_px[int(k)])
    if int(status[int(k)]) == 1:
        if cur:
            j = min(range(len(cur)), key=lambda i: abs(cur[i] - q))
            del cur[j]
    else:
        cur.append(q)
    s[key] = tuple(cur)
    return s


def say_shifted(say: Dict[str, Any], axis: str, step: int) -> Dict[str, Any]:
    """The say with the comb moved `step` more lines (axis 'y': +1 down) or gaps (axis 'x': +1 right); at most MAX_SHIFT."""
    s = clean_say(say)
    key = "shift_" + axis
    s[key] = max(-MAX_SHIFT, min(MAX_SHIFT, int(s[key]) + int(step)))
    return s


def say_store_job(ctx: Any, ws: Any, did: int, ca: str, say: Dict[str, Any], roi_x: Any, roi_y: Any,
                  size: Sequence[int]) -> Dict[str, Any]:
    """Keep the say with the csv's ROIs (`set_say`; it needs ROIs kept: when none are, the ROIs on screen, 'the whole image'
    among them, are kept first). An empty say clears it. Returns {say, rois}."""
    s = say_stored(say)                 # W15 round 6: the start and the count are the page's until the store has room for them
    rec = ws.rois(int(did), ca)
    if rec is None:
        rec = ws.set_rois(int(did), ca, roi_x, roi_y, image_size=(int(size[0]), int(size[1])), made_by="Images tab")
    if say_is_empty(s):
        ws.clear_say(int(did), ca)
    else:
        ws.set_say(int(did), ca, **s)
    rec = ws.rois(int(did), ca)
    return {"say": say_merged(rec.say(), say) if rec is not None else empty_say(), "rois": rec}


def relay_job(ctx: Any, fit: Any, say: Dict[str, Any]) -> Any:
    """[thread] The comb of every site laid again under `say` on the peaks `fit` already read (`relay_lines`): no peak search,
    no image, no direction (a change of the direction needs `propose_lines`). 0.05 to 0.25 s for 90 sites of 2000 x 1960
    px (builder-ml), so it runs off the Tk thread and is drawn when it is done."""
    from semlab.ml.fswlines import relay_lines
    ctx.check()
    return relay_lines(fit, **clean_say(say))


def say_clear_job(ctx: Any, ws: Any, did: int, ca: str) -> bool:
    """The polarity changed: the say was about other lines and gaps (`clear_say`)."""
    return bool(ws.clear_say(int(did), ca))


def found_of(fit: Any, site: Optional[int]) -> Optional[Dict[str, Any]]:
    """What `propose_lines` found on `site`, for drawing and clicking: {lines: {px, q, status, row}, gaps: {...}, words (the
    site's sentence), sites (every fitted site: the words each)} or None when the site was not fitted."""
    if fit is None or site is None:
        return None
    got, words = {}, {}
    n = 0
    for sf, rd in zip(fit.sites, fit.readings or []):
        if rd is None:
            continue
        w = str(fit.say_words[n]) if n < len(fit.say_words) else ""
        n += 1
        ry, rx = rd
        words[int(sf.site)] = w
        got[int(sf.site)] = {"lines": _axis_found(ry), "gaps": _axis_found(rx), "words": w}
    one = got.get(int(site))
    if one is None:
        return None
    one["sites"] = words
    return one


def _axis_found(rd: Any) -> Dict[str, Any]:
    place = [] if rd.place_px is None else [float(v) for v in rd.place_px]
    state = [] if rd.row_state is None else [int(v) for v in rd.row_state]
    return {"px": [float(v) for v in rd.peaks_px], "q": [float(v) for v in rd.q_px],
            "status": [int(v) for v in rd.status], "row": [int(v) for v in rd.row_of_peak], "n_found": int(rd.n_found),
            "n_asked": int(rd.n_asked), "n_used": int(rd.n_used), "n_left_out": int(rd.n_left_out),
            "n_not_used": int(rd.n_not_used), "n_no_line": int(rd.n_no_line), "shift": int(rd.shift),
            "runs": int(rd.runs), "words": str(rd.words),
            # W15 round 6: where each csv row (column) lies, and whether a line (gap) was measured there (0), the comb's
            # place by the grid (1) or none (2, off the image)
            "place": place, "state": state, "n_grid": int(rd.n_grid),
            "grid_px": [p for p, s in zip(place, state) if s == 1],
            "start": None if rd.start is None else float(rd.start), "start_row": int(rd.start_row),
            "count": None if rd.count is None else int(rd.count), "places": int(rd.places)}


def runs_words(fit: Any) -> str:
    """'3 runs fit equally: shift if this is not the one' when the lines (or gaps) of some site lie as well on more than
    one run (`AxisReading.runs`); '' when none does."""
    most = {"lines": 1, "gaps": 1}
    for rd in fit.readings or []:
        if rd is None:
            continue
        most["lines"] = max(most["lines"], int(rd[0].runs))
        most["gaps"] = max(most["gaps"], int(rd[1].runs))
    out = []
    for noun, n in most.items():
        if n > 1:
            out.append("%d runs of %s fit equally" % (n, noun))
    return ("%s: shift if this is not the one." % "; ".join(out)) if out else ""


# -- what is kept, as the page reads it

ADV_ARGS_ML =("min_match", "min_amp", "centre_level", "smooth_px", "n_under_match", "n_under_height")


def _argv(v: Any, key: str) -> Any:
    """An argument as stored or as builder-ml gives it: None stays None (a set stored before), counts as int."""
    if v is None:
        return None
    return int(v) if key.startswith("n_under") else float(v)


def lines_model_from_result(rr: Any, rc: Dict[int, Any]) -> Dict[str, Any]:
    """A refinement of the kind lines (`RefineResult`) as the page's model: per site both point sets, the kind of line,
    the match, found; the mean line of each kind; the sentence."""
    import numpy as np
    L = rr.lines
    sites = {}
    for r, p in zip(rr.sites, L.points):
        sites[int(r.site)] = {"peak": np.asarray(p.peak_px, dtype=np.float64),
                              "centre": np.asarray(p.centre_px, dtype=np.float64), "kind": np.asarray(p.kind),
                              "amp": np.asarray(p.amp, dtype=np.float64), "match": np.asarray(r.match, dtype=np.float64),
                              "found": np.asarray(r.found, dtype=bool), "srcrow": None if r.keys is None else
                              np.asarray(r.keys), "rc": rc.get(int(r.site))}
    mls = [{"kind": int(m.kind), "u": np.asarray(m.u), "profile": np.asarray(m.profile), "peak": float(m.peak),
            "centre": float(m.centre), "height": float(m.height), "n": int(m.n), "words": str(m.words)}
           for m in L.mean_lines]
    return {"point": str(L.point), "strip_half": float(L.strip_half), "centre_by": str(L.centre_by),
            "kinds": int(L.kinds), "sentence": str(L.sentence), "gap_mean": float(L.gap_mean), "gap_sd": float(L.gap_sd),
            "gap_by_kind": {int(k): tuple(v) for k, v in L.gap_by_kind.items()}, "mean_lines": mls, "sites": sites,
            "stale": "", "stored": False,
            "args": dict((k, _argv(getattr(L, k, None), k)) for k in ADV_ARGS_ML), "x_pitch": None, "columns": None}


def lines_model_from_stored(rp: Any, rc: Dict[int, Any]) -> Dict[str, Any]:
    """The same from the refined points kept in the workspace (`RefinedPoints` of the structure lines, aligned to
    site_positions' rows)."""
    import numpy as np
    d = rp.lines or {}
    sites = {}
    for s, r in rp.sites.items():
        if r.peak_px is None:
            continue
        sites[int(s)] = {"peak": np.asarray(r.peak_px, dtype=np.float64),
                         "centre": np.asarray(r.centre_px, dtype=np.float64), "kind": np.asarray(r.line_kind),
                         "amp": np.asarray(r.amp, dtype=np.float64), "match": np.asarray(r.match, dtype=np.float64),
                         "found": np.asarray(r.found, dtype=bool), "srcrow": np.asarray(r.srcrow),
                         "rc": rc.get(int(s))}
    mls = [{"kind": int(m["kind"]), "u": np.asarray(m["u"]), "profile": np.asarray(m["profile"]),
            "peak": float(m["peak"]), "centre": float(m["centre"]), "height": float(m["height"]), "n": int(m["n"]),
            "words": str(m.get("words", ""))} for m in d.get("mean_lines", [])]
    return {"point": str(rp.point), "strip_half": float(d.get("strip_half", STRIP_DEFAULT)),
            "centre_by": str(d.get("centre_by", "mean")), "kinds": int(d.get("kinds", len(mls))),
            "sentence": str(d.get("sentence", "")), "gap_mean": float(d.get("gap_mean", float("nan"))),
            "gap_sd": float(d.get("gap_sd", float("nan"))),
            "gap_by_kind": {int(k): tuple(v) for k, v in (d.get("gap_by_kind") or {}).items()}, "mean_lines": mls,
            "sites": sites, "stale": str(rp.stale or ""), "stored": True, "channel": str(rp.channel),
            "set_at": str(rp.set_at), "point_set_at": str(rp.point_set_at), "rois": d.get("rois"),
            "args": dict((k, _argv(d.get(k), k)) for k in ADV_ARGS_ML), "x_pitch": _argv(d.get("x_pitch"), "x_pitch"),
            "columns": d.get("columns") or None}


def used_of(model: Dict[str, Any], site: int, point: str) -> Any:
    """The (n x 2) points of one site at `point` ('peak' or 'centre')."""
    return model["sites"][int(site)]["peak" if point == "peak" else "centre"]


def refined_at(rr: Any, model: Dict[str, Any], point: str, matrix: Any) -> Any:
    """`rr` (a RefineResult of the kind lines) with every site's `refined_px` and moves at `point`: what the score and
    the list read after the point in use was switched (no job; the arrays are the ones the job found)."""
    import dataclasses
    import numpy as np
    inv = None
    if matrix is not None:
        a = np.asarray(matrix, dtype=np.float64)
        if a.shape == (2, 2) and abs(float(np.linalg.det(a))) > 1e-300:
            inv = np.linalg.inv(a)
    sites = []
    for r in rr.sites:
        m = model["sites"].get(int(r.site))
        if m is None:
            sites.append(r)
            continue
        used = np.asarray(m["peak" if point == "peak" else "centre"], dtype=np.float64)
        move = used - np.asarray(r.csv_px, dtype=np.float64)
        units = (move @ inv.T) if inv is not None else np.full(move.shape, np.nan)
        sites.append(dataclasses.replace(r, refined_px=used, move_px=move, move_units=units))
    return dataclasses.replace(rr, sites=sites)


def list_rows(model: Dict[str, Any], point: str, taken_in: Dict[int, Any], limit: int = 100000) -> List[Dict[str, Any]]:
    """The list of positions of part D 7, every site: row, column, kind, x, y peak, y centre, centre - peak (pixels, +
    the centre lies below), match, found ('yes', 'level 2' when the line was not found and stays at level 2, 'taken
    in'). The not found first, then in the csv's order."""
    import numpy as np
    out = []
    for s in sorted(model["sites"]):
        m = model["sites"][s]
        n = len(m["found"])
        rc = m.get("rc")
        got = taken_in.get(int(s), set())
        for i in range(n):
            f = bool(m["found"][i])
            pk, ce = m["peak"][i], m["centre"][i]
            ok = np.isfinite(pk).all() and np.isfinite(ce).all()
            row = int(rc[0][i]) if rc is not None and i < len(rc[0]) else -1
            col = int(rc[1][i]) if rc is not None and i < len(rc[1]) else -1
            out.append({"site": int(s), "index": i, "row": row, "col": col, "kind": int(m["kind"][i]),
                        "x": float(pk[0]) if ok else float("nan"), "ypeak": float(pk[1]) if ok else float("nan"),
                        "ycentre": float(ce[1]) if ok else float("nan"),
                        "gap": float(ce[1] - pk[1]) if ok and f else float("nan"),
                        "match": float(m["match"][i]), "found": f, "taken": i in got,
                        "level2": not f})
    out.sort(key=lambda r: (r["found"] or r["taken"], r["site"], r["index"]))
    return out[:limit]


# -- thread jobs

def rc_of(ws: Any, did: int, ca: str, sites: Sequence[int]) -> Dict[int, Any]:
    """{site: (ROW, COL)} of each site's positions in site_positions' row order."""
    out = {}
    kw = pos_kw(ws, int(did), ca)
    for s in sites:
        f = ws.site_positions(int(did), int(s), carearea=ca, **kw)
        out[int(s)] = (f["ROW"].to_numpy(), f["COL"].to_numpy())
    return out


def lines_book_job(ctx: Any, ws: Any, did: int, ca: str, channel: Optional[str], sites: Sequence[int],
                   size: Optional[Sequence[int]] = None) -> Dict[str, Any]:
    """What the csv and care area keep for the lines kind: the ROIs (or what the project proposes: `propose_rois`,
    never stored here), the direction, the check features (the csv's own, GL columns first), the (ROW, COL) of every
    site's positions and the refined points when they are of the kind lines."""
    rois = ws.rois(int(did), ca)
    prop = ws.propose_rois(int(did), ca, None if size is None else (int(size[0]), int(size[1]))) if rois is None else None
    ctx.check()
    direction = ws.direction(int(did), ca)
    feats = csv_features(ws, did, ca)
    ctx.check()
    rc = rc_of(ws, did, ca, sites)
    rp = ws.refined_points(int(did), ca, channel=channel, **pos_kw(ws, int(did), ca))     # the rows of rc_of's reads
    stored = lines_model_from_stored(rp, rc) if rp is not None and rp.structure == "lines" else None
    return {"rois": rois, "proposal": prop, "direction": direction, "features": feats, "rc": rc, "stored": stored,
            "grid_set": rp is not None and rp.structure != "lines", "carearea": ca, "dataset_id": int(did),
            "say": rois.say() if rois is not None else empty_say()}


def lines_build_job(ctx: Any, ws: Any, did: int, ca: str, sites: Sequence[int], channel: str, crop: int,
                    size: Sequence[int], roi_x: Optional[Sequence[int]], roi_y: Optional[Sequence[int]], pol_x: str,
                    pol_y: str, signs: Sequence[Optional[float]], check: Optional[str],
                    pixel_sizes: Optional[Sequence[float]], x_pitch: Optional[float] = None,
                    smooth_px: Optional[float] = None, say: Optional[Dict[str, Any]] = None) -> Any:
    """`propose_lines`' request for the sites of the care area, the first of `sites` the placement's own: each site's image
    (data bar cut off), its positions with the check feature's values, the ROIs, the polarity per axis, the direction
    given (`signs`: None decides), the pixel sizes, the Advanced row's x pitch by hand and smoothing (None: found,
    today's), and (W15) the user's `say` on the found lines and gaps (`empty_say`'s keys: leave_out_y / leave_out_x,
    places of found lines / gaps to leave out, shift_y / shift_x, whole lines moved)."""
    import numpy as np
    import semlab.data.placement as arith_mod
    from semlab.ml.fswlines import LinesJob, LinesSite
    from semlab.ml.profiles import arithmetic_of
    from semlab.ui.siteimage import SiteImages
    files = SiteImages(ws, int(did), int(crop or 0))
    out = []
    n = max(1, len(sites))
    kw = pos_kw(ws, int(did), ca)
    for i, s in enumerate(sites):                       # a loop over the sites (images)
        ctx.check()
        arr = files.get(int(s), channel)                # a function: the lines step reads the file (E-615)
        frame = ws.site_positions(int(did), int(s), carearea=ca, features=[check] if check else None, **kw)
        vals = frame[check].to_numpy(dtype=np.float64) if check else None
        out.append(LinesSite(int(s), arr, frame, vals))
        ctx.progress((i + 1) / float(n), "site %d" % int(s))
    sy, sx = (None if v is None else float(v) for v in signs)
    sd = clean_say(say)
    return LinesJob(out, (int(size[0]), int(size[1])), arithmetic_of(arith_mod),
                    None if roi_x is None else tuple(int(v) for v in roi_x),
                    None if roi_y is None else tuple(int(v) for v in roi_y), pol_x, pol_y, sy, sx, check or "",
                    pixel_sizes, x_pitch=None if x_pitch is None else float(x_pitch),
                    smooth_px=None if smooth_px is None else float(smooth_px), **sd)


def rois_set_job(ctx: Any, ws: Any, did: int, ca: str, roi_x: Any, roi_y: Any, size: Sequence[int]) -> Any:
    """Keep the two ROIs (both None: none kept); returns the record (None when none)."""
    if roi_x is None and roi_y is None:
        ws.clear_rois(int(did), ca)
        return None
    return ws.set_rois(int(did), ca, roi_x, roi_y, image_size=(int(size[0]), int(size[1])), made_by="Images tab")


def rois_take_job(ctx: Any, ws: Any, did: int, ca: str, size: Optional[Sequence[int]]) -> Any:
    return ws.take_rois(int(did), ca, None if size is None else (int(size[0]), int(size[1])), made_by="Images tab")


def rois_copy_job(ctx: Any, ws: Any, did: int, ca: str, to: Sequence[Any]) -> Any:
    return ws.copy_rois(int(did), ca, list(to), made_by="Images tab")


def csv_for_rois_job(ctx: Any, ws: Any, did: int, ca: str) -> List[Tuple[int, str]]:
    """The project's other SEM csv that have care area `ca`: [(id, display name)]."""
    from semlab.ui.project import csv_label
    out = []
    d = ws.sem_datasets()
    for i in d["id"].tolist():
        if int(i) == int(did):
            continue
        ctx.check()
        try:
            sites = ws.csv_sites(int(i))
        except Exception:  # noqa: BLE001 - a csv that cannot say its sites is not offered
            continue
        if any(ca in list(a) for a in sites["careareas"].tolist()):
            out.append((int(i), csv_label(int(i))))
    return out


def direction_store_job(ctx: Any, ws: Any, did: int, ca: str, direction: Any, made_by: str) -> Any:
    # builder-ml's `Direction` goes in as it is (E-554: its scores are pairs now); the user's choice is a mapping
    ws.set_direction(int(did), ca, direction, made_by=made_by)
    return ws.direction(int(did), ca)


def direction_clear_job(ctx: Any, ws: Any, did: int, ca: str) -> bool:
    return ws.clear_direction(int(did), ca)


def refined_point_job(ctx: Any, ws: Any, did: int, ca: str, point: str, channel: Optional[str]) -> Dict[str, Any]:
    """The point in use switched (a write of one field: nothing is found again), with the words of what went stale."""
    rp = ws.set_refined_point(int(did), ca, point, channel=channel)
    stale = ""
    try:
        pf = ws.position_features(int(did), ca)
        if pf is not None and pf.stale:
            stale = str(pf.stale)
    except Exception:  # noqa: BLE001 - the features' words are a note
        stale = ""
    return {"point": rp.point, "stale": str(rp.stale or ""), "features_stale": stale}
