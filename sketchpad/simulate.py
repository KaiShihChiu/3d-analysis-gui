"""What a drawn top view would look like as a SEM image, and its two projections.

The model is the plain one, three numbers the owner tunes by eye until the picture looks like
what the instrument shows:

    blur_nm   the beam's spot: a Gaussian of this sigma smooths every boundary
    edge      the bright rim a secondary-electron image has at a step: the slope of the drawn
              gray levels, added at this strength (1 = as bright as the whole gray range)
    noise     shot noise: a Gaussian of this sd, as a part of the whole gray range

Only what is drawn as structure counts (pen, line, box, ellipse); labels, dimensions, regions
and the best point are marks about the picture, not part of it.
"""
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

from . import render
from .store import GRAYS, GRID, SHEET_H, SHEET_W

DEFAULTS = {"blur_nm": 2.0, "edge": 0.5, "noise": 0.05}
LIMITS = {"blur_nm": (0.0, 200.0), "edge": (0.0, 3.0), "noise": (0.0, 1.0)}
STRUCTURE = ("pen", "line", "rect", "ellipse")
FALLBACK_NM = 10.0          # one grid square, when the owner gave no scale
STRIP = 180                 # the room of a projection beside the picture
CAPTION_H = 44


def settings(case) -> dict:
    """The three numbers of the case, each inside its limits; a missing or unreadable one is
    the default."""
    out = {}
    for key, default in DEFAULTS.items():
        try:
            value = float(case.get("sem", {}).get(key, default))
        except (TypeError, ValueError):
            value = default
        low, high = LIMITS[key]
        out[key] = min(high, max(low, value)) if value == value else default
    return out


def nm_per_unit(case) -> tuple:
    """(nm per sheet unit, whether the owner gave the scale)."""
    try:
        nm = float(str(case.get("nm_per_grid", "")).strip())
    except ValueError:
        nm = 0.0
    given = nm > 0
    return (nm if given else FALLBACK_NM) / float(GRID), given


def structure(case, plane="XY", layer=None) -> np.ndarray:
    """The drawn gray levels alone, 0..1, one value per sheet unit (no grid, no marks): the
    paint when there is some (layer, a gray picture), with the drawn shapes over it."""
    level = int(GRAYS[case["background"][plane]][1:3], 16)
    img = Image.new("RGB", (SHEET_W, SHEET_H), (level, level, level))
    if layer is not None:
        img.paste(layer.convert("RGB"), (0, 0))
    d = ImageDraw.Draw(img)
    for s in case["sheets"][plane]:
        if s["kind"] in STRUCTURE:
            render.draw_shape(d, s)
    return np.asarray(img.convert("L"), dtype=np.float32) / 255.0


def simulate(case, plane="XY", seed=0, layer=None) -> np.ndarray:
    """The top view as a SEM image: uint8, SHEET_H x SHEET_W. The same case and seed give the
    same picture."""
    s = settings(case)
    base = structure(case, plane, layer)
    sigma = s["blur_nm"] / nm_per_unit(case)[0]
    img = ndimage.gaussian_filter(base, sigma) if sigma > 0 else base.copy()
    if s["edge"] > 0:
        soft = ndimage.gaussian_filter(base, max(sigma, 1.0))
        gy, gx = np.gradient(soft)
        slope = np.hypot(gx, gy)
        top = float(slope.max())
        if top > 0:
            img = img + s["edge"] * slope / top
    if s["noise"] > 0:
        rng = np.random.RandomState(seed)
        img = img + s["noise"] * rng.standard_normal(img.shape).astype(np.float32)
    return (np.clip(img, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)


def band(case, plane="XY") -> tuple:
    """(x0, y0, x1, y1, name) the projections are taken over: the whole sheet, or the region
    the owner named "profile ..." (any other region is a place a feature is read from)."""
    for s in case["sheets"][plane]:
        if s["kind"] == "roi" and s.get("text", "").strip().lower().startswith("profile"):
            x0, y0, x1, y1 = [int(round(v)) for v in render.box(s["pts"])]
            x0, x1 = max(0, x0), min(SHEET_W, x1)
            y0, y1 = max(0, y0), min(SHEET_H, y1)
            if x1 - x0 >= 2 and y1 - y0 >= 2:
                return x0, y0, x1, y1, s["text"].strip()
    return 0, 0, SHEET_W, SHEET_H, "the whole sheet"


def projections(case, img, plane="XY") -> tuple:
    """(along x, along y): the mean gray level of each column and of each row of the band,
    as the placing screen takes them. Each is as long as the sheet; outside the band is NaN."""
    x0, y0, x1, y1, _ = band(case, plane)
    part = img[y0:y1, x0:x1].astype(np.float64)
    along_x = np.full(SHEET_W, np.nan)
    along_y = np.full(SHEET_H, np.nan)
    along_x[x0:x1] = part.mean(axis=0)
    along_y[y0:y1] = part.mean(axis=1)
    return along_x, along_y


def words(case) -> str:
    s = settings(case)
    per_unit, given = nm_per_unit(case)
    return "beam blur %g nm, edge glow %g, noise %g; %g nm per pixel%s" % (
        s["blur_nm"], s["edge"], s["noise"], round(per_unit, 4),
        "" if given else " (no scale given: one square taken as %g nm)" % FALLBACK_NM)


def picture(case, img=None, plane="XY") -> Image.Image:
    """The simulated image with its projection along x under it and along y beside it, the
    owner's marks drawn over it, and the three numbers in a line of words."""
    if img is None:
        img = simulate(case, plane)
    out = Image.new("RGB", (SHEET_W + STRIP, SHEET_H + STRIP + CAPTION_H), "#ffffff")
    out.paste(Image.fromarray(img, "L").convert("RGB"), (0, 0))
    d = ImageDraw.Draw(out)
    for s in case["sheets"][plane]:
        if s["kind"] not in STRUCTURE:
            render.draw_shape(d, s)
    x0, y0, x1, y1, name = band(case, plane)
    along_x, along_y = projections(case, img, plane)
    room = STRIP - 24
    xs = [(x, SHEET_H + 12 + room * (1.0 - along_x[x] / 255.0)) for x in range(x0, x1)]
    ys = [(SHEET_W + 12 + room * along_y[y] / 255.0, y) for y in range(y0, y1)]
    d.line([0, SHEET_H, SHEET_W + STRIP, SHEET_H], fill="#c5cad3")
    d.line([SHEET_W, 0, SHEET_W, SHEET_H + STRIP], fill="#c5cad3")
    if len(xs) > 1:
        d.line(xs, fill="#1d4ed8", width=2)
    if len(ys) > 1:
        d.line(ys, fill="#1d4ed8", width=2)
    d.text((SHEET_W + 10, SHEET_H + 10), "mean gray\nover\n" + name[:18], fill="#111111", font=render.font(16))
    d.text((12, SHEET_H + STRIP + 10), "%s  |  as a SEM image  |  %s" % (case.get("title", ""), words(case)),
           fill="#111111", font=render.font(18))
    return out
