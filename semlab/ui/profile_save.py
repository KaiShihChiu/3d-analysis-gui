"""W13-profile-export (decision D-61): the point in use of the lines kind, marked, and "Save profile..." (a profile the user
can keep and read without the application; only the owner runs real images, so this is how the owner judges the algorithm).

Pure parts and thread jobs, no widget (the page is `tabs/placing_save.py`):

- the words of the point in use ("peak top (default)", "geometric centre (chosen by you)") and the marker colours shared with
  the image's layers and both profile views;
- `marker_positions`: where the lines stand on a projection (the point in use, the other point, the lines not found), one
  mark per csv row (y projection) or csv column (x projection);
- `plan_job`: the files a save writes, which of them exist;
- `save_site_job`: one site read on its own (one image at a time, `SiteImages`), its profile csv (x and y), its rows of
  the one `positions_<csv>_<care area>.csv`, the optional image with the markers, and what the page needs to draw the two
  profile PNGs on the Tk thread (`profile_series`, `render_profile`: semlab.plot's LineChart and its `render_image`); the
  PNG encoder runs in a job (`save_png`), the image with the markers is Pillow's own and is written in the site's job.

Nothing here imports numpy, pandas, PIL or semlab.plot at module level (tests/ui/test_layering.py).
"""
import os
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

POINTS = ("peak", "centre")
POINT_NAMES = {"peak": "peak top", "centre": "geometric centre"}
POINT_RGB = {"peak": (64, 192, 255), "centre": (232, 89, 12)}     # the peak top: a blue dot, the centre: an orange square
LOST_RGB = (240, 62, 62)                                          # not found: a red cross
# in the saved PNGs the same hues, darker where a thin line has to stand out on white
INK = {"peak": "#1c7ed6", "centre": "#e8590c", "lost": "#e03131"}
PROFILE_INK, RAW_INK = "#3c4b5c", "#9aa7b5"
DEFAULT_MIN_MATCH, DEFAULT_MIN_AMP = 0.5, 0.3

POSITION_COLUMNS = ("csv", "care_area", "site", "row", "col", "csv_x", "csv_y", "csv_local_x", "csv_local_y",
                    "csv_pixel_x", "csv_pixel_y", "level2_pixel_x", "level2_pixel_y", "peak_top_x", "peak_top_y",
                    "centre_x", "centre_y", "point_in_use", "x", "y", "found", "match", "height", "reason")
PNG_SIZE = (1200, 400)          # the chart's size; export_png at scale 2 writes 2400 x 800


# --------------------------------------------------------------------------------------------- the words

def point_words(point: str, chosen: bool) -> str:
    """'peak top (default)' until the user switches; 'geometric centre (chosen by you)' (also 'peak top (chosen by you)' when
    the user put it back: the default is what nobody chose)."""
    name = POINT_NAMES.get(point, str(point))
    return "%s (default)" % name if point == "peak" and not chosen else "%s (chosen by you)" % name


def best_words(point: str, chosen: bool) -> str:
    """The Refine row's label, short because its room is (the row under it says "Best point"): 'peak top (default)', 'centre
    (chosen by you)'; the whole sentence ('Best point: geometric centre (chosen by you)') stands in the tip and the files."""
    name = "centre" if point == "centre" else POINT_NAMES.get(point, str(point))
    return "%s (default)" % name if point == "peak" and not chosen else "%s (chosen by you)" % name


def legend_words(point: str) -> str:
    """The three kinds of marker in words (the best-point label's tip and the image PNG's legend)."""
    other = "centre" if point == "peak" else "peak"
    shape = {"peak": "dot", "centre": "square"}
    return ("%s (%s) is the point in use; the %s (%s) is the other point, fainter; a red cross is a line not found, "
            "at its csv position" % (POINT_NAMES[point].capitalize(), shape[point], POINT_NAMES[other], shape[other]))


def faint(rgb: Sequence[int], share: float = 0.55) -> Tuple[int, int, int]:
    """`rgb` washed towards white (the other point)."""
    return tuple(int(round(v + (255 - v) * share)) for v in rgb)        # type: ignore


def hex_of(rgb: Sequence[int]) -> str:
    return "#%02x%02x%02x" % (int(rgb[0]), int(rgb[1]), int(rgb[2]))


# --------------------------------------------------------------------------------------------- where the lines stand

def marker_positions(m: Dict[str, Any], axis: str, point: str) -> Dict[str, Any]:
    """The marks of one site on its projection. `m`: a site of the page's lines set ({peak, centre (n x 2), found, rc: (ROW, COL)
    or None}). The y projection reads the y of the points and groups them by csv ROW, the x projection the x and the csv COL
    (the same row has the same height in every column, a profile is pooled over them): one mark per group, the median of the
    group's found lines. {use, other, lost: sorted pixel arrays}; a group with no line found gives one `lost` mark at the
    csv's own (level-2) position, which is where a line not found stays."""
    import numpy as np
    c = 1 if axis == "y" else 0
    use = np.asarray(m[point], dtype=np.float64).reshape(-1, 2)
    oth = np.asarray(m["centre" if point == "peak" else "peak"], dtype=np.float64).reshape(-1, 2)
    found = np.asarray(m["found"], dtype=bool)
    rc = m.get("rc")
    n = len(found)
    key = None
    if rc is not None:
        k = np.asarray(rc[0] if axis == "y" else rc[1])
        if len(k) == n:
            key = k.astype(np.int64)
    if key is None or (key < 0).all():
        key = np.round(use[:, c] * 2).astype(np.int64)          # no grid cell: one group per half pixel
    u, o, lost = [], [], []
    for g in np.unique(key):
        idx = np.flatnonzero(key == g)
        f = idx[found[idx] & np.isfinite(use[idx, c])]
        if len(f):
            u.append(float(np.median(use[f, c])))
            v = oth[f, c]
            v = v[np.isfinite(v)]
            if len(v):
                o.append(float(np.median(v)))
        else:
            v = use[idx, c]
            v = v[np.isfinite(v)]
            if len(v):
                lost.append(float(np.median(v)))
    return {"use": np.sort(np.asarray(u)), "other": np.sort(np.asarray(o)), "lost": np.sort(np.asarray(lost))}


def reason_of(found: bool, match: float, amp: float, kind: int, args: Dict[str, Any]) -> str:
    """Why a line is not found, in words ('' when found)."""
    if found:
        return ""
    if kind < 0 or match != match:
        return "no level-2 point: the comb of the csv's lines did not reach this line"
    least_m = args.get("min_match")
    least_a = args.get("min_amp")
    lm = DEFAULT_MIN_MATCH if least_m is None else float(least_m)
    la = DEFAULT_MIN_AMP if least_a is None else float(least_a)
    if match < lm:
        return "match %.2f is under the least match %.2f" % (match, lm)
    if amp == amp and amp < la:
        return "height %.2f is under the least height %.2f" % (amp, la)
    return "not found"


# --------------------------------------------------------------------------------------------- file names

def safe(text: Any) -> str:
    """A piece of a file name: the csv's shown name, the care area. No path separator, no space, nothing Windows refuses."""
    s = re.sub(r'[\\/:*?"<>|\s]+', "_", str(text)).strip("._")
    return s or "x"


def names_of(csv: str, ca: str, sites: Sequence[int], with_image: bool) -> Dict[str, Any]:
    """The file names of a save: {positions, sites: {site: {x_csv, y_csv, x_png, y_png, image}}}; each carries the csv's
    name, the care area and the site."""
    stem = "%s_%s" % (safe(csv), safe(ca or "none"))
    out = {"positions": "positions_%s.csv" % stem, "sites": {}}
    for s in sites:
        base = "%s_site%d" % (stem, int(s))
        d = {"x_csv": "profile_%s_x.csv" % base, "y_csv": "profile_%s_y.csv" % base,
             "x_png": "profile_%s_x.png" % base, "y_png": "profile_%s_y.png" % base}
        if with_image:
            d["image"] = "image_%s.png" % base
        out["sites"][int(s)] = d
    return out


def all_names(names: Dict[str, Any]) -> List[str]:
    out = [names["positions"]]
    for s in sorted(names["sites"]):
        out.extend(names["sites"][s][k] for k in sorted(names["sites"][s]))
    return out


def plan_job(ctx: Any, folder: str, csv: str, ca: str, sites: Sequence[int], with_image: bool) -> Dict[str, Any]:
    """What a save would write into `folder`, and which of those files are there already (the page asks once)."""
    if not os.path.isdir(folder):
        raise OSError("The folder %r does not exist." % os.path.basename(str(folder).rstrip("\\/")))
    names = names_of(csv, ca, sites, with_image)
    every = all_names(names)
    ctx.check()
    return {"names": names, "files": every, "existing": [n for n in every if os.path.exists(os.path.join(folder, n))],
            "folder": folder}


# --------------------------------------------------------------------------------------------- one site

def _f(v: Any) -> str:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return ""
    return "" if x != x else "%.6g" % x


def _align(pos: Any, m: Dict[str, Any]) -> Any:
    """For each line of the model the index of its row in `pos` (-1 where the csv has none): by SRCROW when the model keeps it,
    else row for row."""
    import numpy as np
    n = len(m["found"])
    src = m.get("srcrow")
    if src is None or "SRCROW" not in getattr(pos, "columns", []):
        idx = np.full(n, -1, dtype=np.int64)
        k = min(n, len(pos))
        idx[:k] = np.arange(k)
        return idx
    where = dict((int(s), i) for i, s in enumerate(pos["SRCROW"].to_numpy()))
    return np.array([where.get(int(s), -1) for s in np.asarray(src)], dtype=np.int64)


def positions_rows(spec: Dict[str, Any], site: int, m: Dict[str, Any], pos: Any, csv_px: Any,
                   level2: Any) -> List[List[str]]:
    """One row per line asked for (the csv's rows of the site): the numbers are the lines set's (`peak`, `centre`, `match`,
    `amp`, `found`), the csv's own coordinates and pixels beside them."""
    import numpy as np
    n = len(m["found"])
    idx = _align(pos, m)
    point = spec["point"]
    use = np.asarray(m[point], dtype=np.float64)
    pk, ce = np.asarray(m["peak"], dtype=np.float64), np.asarray(m["centre"], dtype=np.float64)
    nan = float("nan")
    rc = m.get("rc")
    rows = []
    for i in range(n):
        j = int(idx[i])
        have = j >= 0
        row, col = (int(rc[0][i]), int(rc[1][i])) if rc is not None and i < len(rc[0]) else (
            (int(pos["ROW"].iloc[j]), int(pos["COL"].iloc[j])) if have else (-1, -1))
        g = (lambda name: float(pos[name].iloc[j]) if have and name in pos.columns else nan)
        cp = csv_px[j] if csv_px is not None and have and j < len(csv_px) else (nan, nan)
        l2 = level2[i] if level2 is not None and i < len(level2) else (nan, nan)
        f = bool(m["found"][i])
        amp = float(m["amp"][i]) if "amp" in m and i < len(m["amp"]) else nan
        kind = int(m["kind"][i]) if "kind" in m and i < len(m["kind"]) else 0
        if not f and (l2 is None or not np.isfinite(l2).all()) and np.isfinite(use[i]).all():
            l2 = use[i]                      # a line not found stays at level 2: the point in use is it
        rows.append([spec["csv"], spec["ca"], str(int(site)), str(row), str(col), _f(g("WAFERXREL")), _f(g("WAFERYREL")),
                     _f(g("XLOCAL")), _f(g("YLOCAL")), _f(cp[0]), _f(cp[1]), _f(l2[0]), _f(l2[1]), _f(pk[i, 0]),
                     _f(pk[i, 1]), _f(ce[i, 0]), _f(ce[i, 1]), POINT_NAMES[point], _f(use[i, 0]), _f(use[i, 1]),
                     "yes" if f else "no", _f(m["match"][i]), _f(amp),
                     reason_of(f, float(m["match"][i]), amp, kind, spec.get("args") or {})])
    return rows


def write_rows(path: str, header: Sequence[str], rows: Sequence[Sequence[str]], append: bool = False) -> None:
    import csv
    with open(path, "a" if append else "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        if not append:
            w.writerow(list(header))
        w.writerows(rows)


READ_ON = "read_on"
READ_ON_NAME = "curve the peaks are read on"
READ_ON_INK = "#6e6e6e"           # W14-ui-small-fixes: darker than #8c8c8c, still lighter than the profile's slate
READ_ON_WIDTH = 1.0               # 2 px at 2400 x 800 (0.75 also 2): seen beside the raw profile, under it
READ_ON_AXIS_TITLE = "Read-on curve (detrended)"   # the right axis' title (shown only while a series is on that axis)


def read_on_curve(values: Any, axis: str, polarity: Optional[str], smooth_px: Optional[float],
                  x_pitch: Optional[float] = None) -> Any:
    """W14-ui-follow-ups C (E-638): `semlab.ml.read_curve` of a pooled profile with the arguments the refinement used (the y
    profile: `polarity_y` and the owner's smoothing; the x profile: `polarity_x` and the pitch typed by hand, else found):
    a float64 array of the profile's length (its values are on another scale than the profile: detrended, a dark profile
    turned over), NaN everywhere when no peaks can be read, None when the curve cannot be asked for."""
    import numpy as np
    from semlab.ml import read_curve
    from semlab.ml.errors import MlError
    v = np.asarray(values, dtype=np.float64)
    try:
        if axis == "y":
            return np.asarray(read_curve(v, "y", polarity, smooth_px), dtype=np.float64)
        return np.asarray(read_curve(v, "x", polarity, None, x_pitch), dtype=np.float64)
    except MlError:
        return None


def profile_rows(values: Any, start: int, nm: Optional[float], smooth_px: Optional[float],
                 read_on: Any = None) -> Tuple[List[str], List[List[str]]]:
    """The profile csv: position (pixel; nm when the pixel size is known), the value, when the user set a smoothing the
    profile smoothed by that Gaussian, and `read_on` (the curve the peaks are read on, `read_on_curve`; a column of empty
    cells when it is all NaN or None)."""
    import numpy as np
    v = np.asarray(values, dtype=np.float64)
    pos = int(start) + np.arange(len(v))
    cols = [pos.astype(np.float64)]
    head = ["position_px"]
    if nm:
        cols.append(pos * float(nm))
        head.append("position_nm")
    cols.append(v)
    head.append("value")
    if smooth_px:
        from scipy.ndimage import gaussian_filter1d
        cols.append(gaussian_filter1d(v, float(smooth_px), mode="nearest"))
        head.append("smoothed_gauss_%gpx" % float(smooth_px))
    ro = np.full(len(v), np.nan) if read_on is None or len(read_on) != len(v) else np.asarray(read_on, dtype=np.float64)
    cols.append(ro)
    head.append(READ_ON)
    return head, [[("%d" % c[i]) if k == 0 else _f(c[i]) for k, c in enumerate(cols)] for i in range(len(v))]


def stored_level2(ws: Any, spec: Dict[str, Any], site: int, m: Dict[str, Any]) -> Any:
    """W14-ui-follow-ups B (E-641): the level-2 pixels of `site` from the store, for a save with no live refinement (a
    reopened workspace): an (n x 2) array in the order of the lines set `m` (by SRCROW when the set keeps it, else row for
    row), NaN where there is none (every site of a set stored before the points were kept), None when the store holds no
    set. The store is read once per save (`spec["_level2_store"]`); a thread job."""
    import numpy as np
    got = spec.get("_level2_store")
    if got is None:
        rp = ws.refined_points(int(spec["did"]), spec["ca"], channel=spec.get("channel"), align=False)
        got = {}
        if rp is not None:
            for s, r in rp.sites.items():
                if r.level2_px is not None:
                    got[int(s)] = (np.asarray(r.srcrow, dtype=np.int64), np.asarray(r.level2_px, dtype=np.float64))
        spec["_level2_store"] = got
    if int(site) not in got:
        return None
    src, l2 = got[int(site)]
    n = len(m["found"])
    out = np.full((n, 2), np.nan)
    ms = m.get("srcrow")
    if ms is None:
        k = min(n, len(l2))
        out[:k] = l2[:k]
        return out
    where = dict((int(s), i) for i, s in enumerate(src))
    for i, s in enumerate(np.asarray(ms)):
        j = where.get(int(s), -1)
        if j >= 0:
            out[i] = l2[j]
    return out


def _font(size: int) -> Any:
    from PIL import ImageFont
    for name in ("segoeui.ttf", "arial.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except (OSError, ValueError):
            continue
    return ImageFont.load_default()


def image_png(arr: Any, m: Dict[str, Any], point: str, path: str, title: str) -> None:
    """The site's image with the markers, for the file: the point in use (dot / square), the other point fainter, a red cross
    where a line was not found; a title above and the legend under the image, never over it."""
    import numpy as np
    from PIL import Image, ImageDraw
    from semlab.ui import placing_jobs as pj
    img = pj._stretched(arr).convert("RGB")
    w, h = img.size
    d = ImageDraw.Draw(img)
    r = max(4.0, 0.0038 * max(w, h))
    lw = max(1, int(round(r / 3)))
    found = np.asarray(m["found"], dtype=bool)
    other = "centre" if point == "peak" else "peak"

    def put(pts: Any, kind: str, rgb: Sequence[int]) -> None:
        for x, y in np.asarray(pts, dtype=np.float64).reshape(-1, 2):
            if not (np.isfinite(x) and np.isfinite(y)):
                continue
            X, Y = x + 0.5, y + 0.5
            if kind == "dot":
                d.ellipse([X - r, Y - r, X + r, Y + r], fill=tuple(rgb))
            elif kind == "square":
                d.rectangle([X - r, Y - r, X + r, Y + r], fill=tuple(rgb))
            else:
                d.line([(X - r * 1.4, Y - r * 1.4), (X + r * 1.4, Y + r * 1.4)], fill=tuple(rgb), width=lw + 1)
                d.line([(X - r * 1.4, Y + r * 1.4), (X + r * 1.4, Y - r * 1.4)], fill=tuple(rgb), width=lw + 1)
    shape = {"peak": "dot", "centre": "square"}
    put(np.asarray(m[other])[found], shape[other], faint(POINT_RGB[other], 0.35))
    put(np.asarray(m[point])[found], shape[point], POINT_RGB[point])
    put(np.asarray(m[point])[~found], "cross", LOST_RGB)
    fs = max(14, int(round(0.016 * max(w, h))))
    big, small = _font(int(fs * 1.25)), _font(fs)
    top, bottom = int(fs * 2.6), int(fs * 2.4)
    out = Image.new("RGB", (w, h + top + bottom), "white")
    out.paste(img, (0, top))
    o = ImageDraw.Draw(out)
    o.text((fs, int(fs * 0.7)), title, fill=(40, 40, 40), font=big)
    y = top + h + int(fs * 0.7)
    x = fs
    for kind, rgb, text in ((shape[point], POINT_RGB[point], "%s, in use" % POINT_NAMES[point]),
                            (shape[other], faint(POINT_RGB[other], 0.35), "%s, the other point (fainter)" % POINT_NAMES[other]),
                            ("cross", LOST_RGB, "not found, at its csv position")):
        cx, cy = x + fs * 0.5, y + fs * 0.6
        if kind == "dot":
            o.ellipse([cx - fs * 0.4, cy - fs * 0.4, cx + fs * 0.4, cy + fs * 0.4], fill=tuple(rgb))
        elif kind == "square":
            o.rectangle([cx - fs * 0.4, cy - fs * 0.4, cx + fs * 0.4, cy + fs * 0.4], fill=tuple(rgb))
        else:
            o.line([(cx - fs * 0.5, cy - fs * 0.5), (cx + fs * 0.5, cy + fs * 0.5)], fill=tuple(rgb), width=3)
            o.line([(cx - fs * 0.5, cy + fs * 0.5), (cx + fs * 0.5, cy - fs * 0.5)], fill=tuple(rgb), width=3)
        o.text((x + fs * 1.3, y), text, fill=(40, 40, 40), font=small)
        x += int(fs * 1.6 + o.textlength(text, font=small) + fs * 1.5) if hasattr(o, "textlength") else int(fs * 20)
    out.save(path, "PNG")


def save_site_job(ctx: Any, ws: Any, spec: Dict[str, Any], site: int, first: bool) -> Dict[str, Any]:
    """One site of a save (a thread job: it reads the site's image alone, as `SiteImages` gives it): its two profile csv, its
    rows of the positions csv (the first site starts the file, the others append), the image with the markers when asked,
    and the data of the two profile PNGs (drawn by the page on the Tk thread: `profile_series`)."""
    import numpy as np
    from semlab.ui import placing_jobs as pj
    from semlab.ui.siteimage import SiteImages
    site = int(site)
    folder = spec["folder"]
    nm = spec["names"]["sites"][site]
    m = spec["sites"][site]
    arr = SiteImages(ws, int(spec["did"]), int(spec["crop"])).get(site, spec["channel"])()
    ctx.check()
    L = pj.lines_profile_of(arr, spec["roi_x"], spec["roi_y"], spec["pol_x"], spec["pol_y"], spec["x_pitch"],
                            spec["smooth_px"])
    ctx.check()
    px = spec["pixel_nm"]
    if px is None:
        ps = pj.site_pixel_size(ws, int(spec["did"]), site).get("pixel_sizes")
        px = float(ps[0]) if ps else None
    pos = ws.site_positions(int(spec["did"]), site, carearea=spec["ca"], **pj.pos_kw(ws, int(spec["did"]), spec["ca"]))
    size = (int(arr.shape[1]), int(arr.shape[0]) + int(spec["crop"] or 0))
    stored = spec.get("stored")
    csv_px = pj.placed(pos, stored, size, (spec.get("offsets") or {}).get(site)) if stored is not None else None
    l2 = (spec.get("level2") or {}).get(site)
    if l2 is None:                  # no live refinement of this site (a reopened workspace): the points the store kept
        l2 = stored_level2(ws, spec, site, m)
    rows = positions_rows(spec, site, m, pos, csv_px, l2)
    write_rows(os.path.join(folder, spec["names"]["positions"]), POSITION_COLUMNS, rows, append=not first)
    written = [spec["names"]["positions"]] if first else []
    charts = []
    smooth = spec["smooth_px"]
    for axis in ("x", "y"):
        if axis == "x":
            vals, start = L["x_profile"].x, L["x_profile"].x_start
        else:
            vals, start = L["y"], L["y_start"]
        if vals is None:
            continue
        if axis == "x":
            ro = read_on_curve(vals, "x", spec["pol_x"], None, spec.get("x_pitch"))
        else:
            ro = read_on_curve(vals, "y", spec["pol_y"], smooth)
        head, body = profile_rows(vals, start, px, smooth, ro)
        write_rows(os.path.join(folder, nm[axis + "_csv"]), head, body)
        written.append(nm[axis + "_csv"])
        sm = None
        if smooth:
            from scipy.ndimage import gaussian_filter1d
            sm = gaussian_filter1d(np.asarray(vals, dtype=np.float64), float(smooth), mode="nearest")
        charts.append({"axis": axis, "values": np.asarray(vals, dtype=np.float64), "start": int(start), "smoothed": sm,
                       "read_on": ro, "smooth_px": smooth, "marks": marker_positions(m, axis, spec["point"]),
                       "dark": (spec["pol_x"] if axis == "x" else spec["pol_y"]) == "dark",
                       "path": os.path.join(folder, nm[axis + "_png"]), "name": nm[axis + "_png"], "nm_per_px": px,
                       "title": "%s   care area %s   site %d   %s   %s projection   best point: %s" % (
                           spec["csv"], spec["ca"] or "(none)", site, spec["channel_label"], axis,
                           point_words(spec["point"], spec["chosen"]))})
    if spec.get("with_image"):
        image_png(arr, m, spec["point"], os.path.join(folder, nm["image"]),
                  "%s   care area %s   site %d   %s   best point: %s" % (
                      spec["csv"], spec["ca"] or "(none)", site, spec["channel_label"],
                      point_words(spec["point"], spec["chosen"])))
        written.append(nm["image"])
    ctx.check()
    n_lost = int((~np.asarray(m["found"], dtype=bool)).sum())
    return {"site": site, "charts": charts, "written": written, "n_lines": len(rows), "n_lost": n_lost,
            "words": L.get("words", "")}


# --------------------------------------------------------------------------------------------- the profile PNG (Tk thread)

def profile_series(c: Dict[str, Any], point: str) -> List[Any]:
    """The `semlab.plot.LineSeries` of one profile PNG: the profile (the raw one beside the smoothed one when the user set a
    smoothing), then the other point's stems (faint), the point in use's stems and the lines not found (dashed, over the full
    height) at their csv positions. Each is one series with a legend name carrying its count."""
    import numpy as np
    from semlab.plot import LineSeries
    v, u = c["values"], c["start"] + np.arange(len(c["values"]), dtype=np.float64)
    out = []
    if c.get("smoothed") is not None:
        out.append(LineSeries("profile (raw)", v, u, color=RAW_INK, width=0.6, emphasis=True))
        out.append(LineSeries("profile (smoothed %g px)" % float(c["smooth_px"]), c["smoothed"], u, color=PROFILE_INK,
                              width=1.0, emphasis=True))
    else:
        out.append(LineSeries("profile", v, u, color=PROFILE_INK, width=1.0, emphasis=True))
    ro = c.get("read_on")
    if ro is not None and len(ro) == len(v) and np.isfinite(np.asarray(ro, dtype=np.float64)).any():
        # its values are detrended (and turned over for a dark profile): its own scale, the chart's right axis, so the raw
        # profile keeps the left one whole
        out.append(LineSeries(READ_ON, np.asarray(ro, dtype=np.float64), u, color=READ_ON_INK, width=READ_ON_WIDTH, axis="right",
                              plain=True))
        # the chart lists emphasised series only and draws those thick: its legend entry is a series of no values (the right
        # axis' tick labels take its grey; the legend cuts a name over 28 letters), the thin line itself is the one above
        out.append(LineSeries(READ_ON_NAME, np.full(len(v), np.nan), u, color=READ_ON_INK, width=READ_ON_WIDTH, emphasis=True,
                              axis="right"))
    marks = c["marks"]
    other = "centre" if point == "peak" else "peak"

    def symbols(name: str, pos: Any, colour: str, shape: str, size: float, filled: bool) -> Any:
        """Symbols standing ON the curve at their positions (no line between them)."""
        pos = np.asarray(pos, dtype=np.float64)
        if not len(pos):
            return LineSeries("%s (0)" % name, [np.nan], [np.nan], color=colour, marker=shape, marker_size=size,
                              filled=filled, line=False)
        return LineSeries("%s (%d)" % (name, len(pos)), np.interp(pos, u, v), pos, color=colour, width=1.0, marker=shape,
                          marker_size=size, filled=filled, line=False)
    short = {"peak": "peak top", "centre": "centre"}      # the legend's room is narrow: the names stay whole
    same = (c.get("axis") == "x" and len(marks["use"]) == len(marks["other"]) and
            bool(np.allclose(marks["use"], marks["other"], atol=1e-6)))
    if same:
        # the x projection: the peak top and the centre are one point by construction (the x of a line's mark is its
        # column, the same for both): one series, said in its name
        out.append(symbols("peak top = centre in x, in use", marks["use"], INK[point], "circle", 3.2, True))
    else:
        out.append(symbols("%s, other" % short[other], marks["other"], INK[other], "circle", 5.8, False))
        out.append(symbols("%s, in use" % short[point], marks["use"], INK[point], "circle", 3.2, True))
    out.append(symbols("not found", marks["lost"], INK["lost"], "cross", 4.5, False))
    return out


def unit_words(nm: Optional[float]) -> str:
    return "pixel; 1 pixel = %g nm" % nm if nm else "pixel; the pixel size is not known"


def has_read_on(c: Dict[str, Any]) -> bool:
    """True when `profile_series` draws the read-on curve (a right axis then exists and gets its title)."""
    import numpy as np
    ro = c.get("read_on")
    return bool(ro is not None and len(ro) == len(c["values"]) and np.isfinite(np.asarray(ro, dtype=np.float64)).any())


def render_profile(chart: Any, c: Dict[str, Any], point: str) -> Any:
    """Draw one profile on `chart` (a LineChart that was never mapped, `PNG_SIZE`) and return its Pillow image
    (`Chart.render_image`, scale 2: 2400 x 800 px). Tk thread. The image
    is a separate object: `save_png` may run in a job thread."""
    nm = c.get("nm_per_px")
    chart.set_scale(1.0)
    with chart.batch():
        chart.set_series(profile_series(c, point))
        chart.set_title(c["title"])
        chart.set_axis_labels("Image %s (%s)" % ("x" if c["axis"] == "x" else "y", unit_words(nm)),
                              "Mean gray value (%s projection)" % c["axis"],
                              READ_ON_AXIS_TITLE if has_read_on(c) else "", y_right_color=READ_ON_INK)
    return chart.render_image(2)


def save_png(ctx: Any, img: Any, path: str) -> str:
    """The PNG encoder and the file write (about 200 ms): a thread job, never the Tk thread."""
    img.save(path, "PNG")
    ctx.check()
    return path
