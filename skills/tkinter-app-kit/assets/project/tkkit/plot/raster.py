"""Many marks as one image: 200,000 points, 50 lines of 600 vertices or 30,000 cells cost Tk one
canvas item to paint instead of one item each.

Tk paints an oval in about 0.02 ms and a wide line through a slow pen, so a canvas of 5,000 ovals
takes 100 ms to draw and as long again every time the window is exposed. Above
`style.raster_threshold` marks a chart therefore stamps them into an RGB buffer here and shows the
buffer as one photo. The image is opaque, with the plot's background and grid lines painted in:
Tk builds a clip region for every transparent run of a photo, which took over a second for a
sparse RGBA image of a plot.

Needs numpy for the buffers; Pillow only for lines (`lines_photo`). A photo is made with Pillow
when it is there and through Tk's own PPM reader when it is not (`photo_from_rgb`).
"""
import math
from typing import Any, List, Optional, Sequence, Tuple

from . import _num
from .palette import hex_to_rgb
from .style import DEFAULT

STAMP_BUDGET = 3000000
"""Points x marker area (pixels written) one raster may cost: the radius of very many points is
capped so that 200,000 points stay inside the 150 ms budget."""


def marker_offsets(shape: str, r: float, stroke: float = 1.0) -> List[Tuple[int, int]]:
    """The pixel offsets (dx, dy) a marker of `shape` and radius `r` covers around its centre.
    Shapes: circle, square, diamond, triangle, hollow (a ring), ringed (a dot inside a ring), cross.
    An unknown shape is a circle; every shape covers at least the centre pixel."""
    r = max(0.5, float(r))
    stroke = max(1.0, float(stroke))
    big = r * (1.3 if shape in ("ringed", "diamond") else 1.0)
    R = int(math.ceil(big))
    out = []
    for dy in range(-R, R + 1):
        for dx in range(-R, R + 1):
            d2 = dx * dx + dy * dy
            if shape == "square":
                hit = abs(dx) <= 0.9 * r and abs(dy) <= 0.9 * r
            elif shape == "diamond":
                hit = abs(dx) + abs(dy) <= 1.25 * r
            elif shape == "triangle":      # apex up; the edges fall from (0, -r) to (+-r, r * 0.8)
                hit = -r <= dy <= 0.8 * r and abs(dx) <= (dy + r) / 1.8 + 0.3
            elif shape == "hollow":
                hit = (r - stroke) ** 2 - 0.35 < d2 <= r * r + 0.35
            elif shape == "ringed":
                hit = d2 <= (0.5 * r) ** 2 + 0.35 or (big - stroke) ** 2 - 0.35 < d2 <= big * big + 0.35
            elif shape == "cross":
                hit = abs(abs(dx) - abs(dy)) <= (stroke - 1.0) / 2.0 + 0.01 and max(abs(dx), abs(dy)) <= r
            else:
                hit = d2 <= r * r + 0.35
            if hit:
                out.append((dx, dy))
    return out or [(0, 0)]


def cap_radius(r: float, n_points: int) -> float:
    """`r` no larger than `STAMP_BUDGET` allows for `n_points` (never under 1 pixel)."""
    if n_points <= 0:
        return r
    return max(1.0, min(r, math.sqrt(STAMP_BUDGET / (math.pi * n_points))))


SHADE_FROM = 4
"""A series is shaded by density when its densest place holds at least this many points (in a
cell and its eight neighbours). Under it there is no structure to show, and shading would only
turn the series' colour into a pale tint of it that the legend does not show."""


def _pack(np, color) -> Any:
    """A colour as one little-endian uint32 whose bytes in memory are r, g, b, 255: from "#rrggbb",
    from (r, g, b), or from a colour that is packed already (what `density_shade` gives for a
    series without overlap), which is returned as it is."""
    if isinstance(color, str):
        r, g, b = hex_to_rgb(color)
    elif isinstance(color, (int, np.integer)) or getattr(color, "shape", None) == ():
        return np.uint32(int(color))
    else:
        r, g, b = color
    return np.uint32(int(r) | (int(g) << 8) | (int(b) << 16) | (255 << 24))


def _per_point(color) -> bool:
    """True for an array of packed colours, one per point; False for one colour of any form."""
    return getattr(color, "shape", ()) not in ((), None) and not isinstance(color, (str, tuple, list))


MIX_SEED = 0x9E3779B97F4A7C15
"""The multiplier of the hash that orders the points of mixed series (`mix_series`)."""
TIER_RATIO = 64
"""A series with this many times fewer points than the largest of its layer is drawn in a layer
of its own, over it (`size_tiers`)."""


def size_tiers(sizes: Sequence[int], ratio: int = TIER_RATIO) -> List[List[int]]:
    """The series of one marker shape as layers, bottom first, by their numbers of points
    `sizes`: [[indices of the first layer], [of the next] ...], empty series left out. A layer
    holds the series within `ratio` of its largest; the smaller ones are the next layer, by the
    same rule. Series of like size share a layer and are mixed (`mix_series`); a series of a few
    points beside one of thousands lies over it whole, because a layer is stamped after the one
    under it, so a handful of points is never buried."""
    left = [i for i, n in enumerate(sizes) if n > 0]
    out = []
    while left:
        top = max(sizes[i] for i in left)
        out.append([i for i in left if sizes[i] * ratio > top])
        left = [i for i in left if sizes[i] * ratio <= top]
    return out


def mix_series(np, parts: Sequence[Sequence[Any]]) -> Tuple[Any, Any, Any]:
    """(px, py, packed colours per point) of several series as ONE layer in a mixed drawing order,
    so that where their clouds overlap no series simply covers the others. `parts` holds one
    (px, py, colour[, ids]) per series: pixel positions, one colour ("#rrggbb" or packed) or an
    array of packed colours per point (`density_shade`), and optionally the points' identities
    (their index in the caller's data: the order then stays the same when the view moves).

    The order: every point gets a key from a hash of its identity (no random state: the same
    points give the same picture every time), and the points are drawn by ascending key. A series
    with fewer points than the largest has its keys raised (key ** (n / n_largest)), which is
    weighted sampling: in a place where two series overlap, each is on top in proportion to the
    share of ITS OWN points that lie there, not to its raw count: a cloud of 5,000 points in the
    middle of one of 100,000 keeps about half of the pixels both cover. (A series far smaller
    still is not mixed but laid over the others: `size_tiers`.)"""
    sizes = [len(p[0]) for p in parts]
    n_max = max(sizes) if sizes else 0
    xs, ys, cols, keys = [], [], [], []
    for k, p in enumerate(parts):
        n = sizes[k]
        if not n:
            continue
        xs.append(np.asarray(p[0], dtype=float))
        ys.append(np.asarray(p[1], dtype=float))
        color = p[2]
        cols.append(np.asarray(color, dtype="<u4") if _per_point(color)
                    else np.full(n, _pack(np, color), dtype="<u4"))
        ids = np.asarray(p[3]) if len(p) > 3 and p[3] is not None else np.arange(n)
        h = (ids.astype(np.uint64) + np.uint64(7919 * (k + 1))) * np.uint64(MIX_SEED)
        key = (h >> np.uint64(48)).astype(np.uint16)
        if n < n_max:
            raised = np.power(key.astype(np.float32) * np.float32(1.0 / 65535.0), np.float32(n / float(n_max)))
            key = (raised * np.float32(65535.0)).astype(np.uint16)
        keys.append(key)
    if not xs:
        empty = np.zeros(0, dtype=float)
        return empty, empty, np.zeros(0, dtype="<u4")
    # 16-bit keys: numpy sorts them by radix
    order = np.argsort(np.concatenate(keys), kind="stable")
    return np.concatenate(xs)[order], np.concatenate(ys)[order], np.concatenate(cols)[order]


def density_shade(np, px, py, color: str, w: float, h: float, cell: float = 4.0, ordered: bool = True):
    """(packed colours per point, drawing order) for points of one colour at pixels (px, py) in a
    w by h area: each point is shaded by how many lie around it (a count over `cell`-pixel bins,
    smoothed over 3 by 3), lighter when alone and darker where many overlap, in its own hue, so a
    dense cloud shows its structure instead of a solid mass. The order draws the densest last
    (`ordered` False: no order is made, None is returned in its place; `mix_series` makes its own).
    With no overlap worth showing (the densest place holds fewer than `SHADE_FROM` points: a
    series of a few points, a thin scatter, or none) the single colour, packed, and None: such a
    series is drawn in its own colour, as the legend shows it. Both `stamp_points` and
    `mix_series` take a packed colour as they take "#rrggbb". Only for colours that name a
    series: a colour that encodes a value must never be shaded."""
    n = len(px)
    if n == 0:
        return _pack(np, color), None
    gw = max(1, int(math.ceil(w / cell)) + 1)
    gh = max(1, int(math.ceil(h / cell)) + 1)
    gx = np.clip((px / cell).astype(np.int64), 0, gw - 1)
    gy = np.clip((py / cell).astype(np.int64), 0, gh - 1)
    counts = np.bincount(gy * gw + gx, minlength=gw * gh).reshape(gh, gw)
    pad = np.pad(counts, 1, mode="constant")
    smooth = np.zeros_like(counts)
    for dy in (0, 1, 2):
        for dx in (0, 1, 2):
            smooth += pad[dy:dy + gh, dx:dx + gw]
    d = smooth[gy, gx]
    dmax = int(d.max())
    if dmax < SHADE_FROM:
        return _pack(np, color), None
    # the shade depends on the count alone: one colour per possible count, then one lookup per point
    # (the logarithm and the blend per point took a third of a draw of 400,000 points)
    levels = np.arange(dmax + 1, dtype=np.float64)
    levels[0] = 1.0
    t = (np.log(levels) / math.log(dmax))[:, None]
    c = np.array(hex_to_rgb(color), dtype=np.float32)[None, :]
    light = c + (255.0 - c) * 0.55
    dark = c * 0.45
    rgb = np.clip(light * (1.0 - t) + dark * t, 0, 255).astype(np.uint32)
    shades = (rgb[:, 0] | (rgb[:, 1] << 8) | (rgb[:, 2] << 16) | np.uint32(255 << 24)).astype("<u4")
    # 16-bit keys: numpy sorts them by radix, a quarter of the time of sorting the 64-bit counts
    if not ordered:
        return shades[d], None
    return shades[d], np.argsort(np.minimum(d, 65535).astype(np.uint16), kind="stable")


def stamp_points(np, w: int, h: int, layers: Sequence[Tuple[Any, Any, Any, List[Tuple[int, int]]]],
                 bg: str, grid_x: Sequence[float] = (), grid_y: Sequence[float] = (),
                 grid_color: str = DEFAULT.grid, grid_w: int = 1, how: Optional[str] = None) -> bytes:
    """The RGB bytes (w x h x 3) of an opaque image: the background, grid lines at pixel columns
    `grid_x` and rows `grid_y`, then every layer's points. A layer is (px, py, colour, offsets):
    pixel positions as numpy arrays relative to the image, a "#rrggbb" colour or an array of packed
    colours per point (`density_shade`), and the marker's offsets (`marker_offsets`). Later layers
    and, inside a layer, later points lie on top, exactly: a pixel has the colour of the last
    point whose marker covers it (`_stamp_ordered`; stamping the marker's parts one after the
    other for all points, as was done before, let a neighbour's later part cover a later point,
    so that the order held only between points at one pixel). Points outside the image are left
    out. `how`: "pairs" or "dilate" forces one of the two ways the order is kept (a test compares
    them); None takes the cheaper for the number of points."""
    w, h = max(1, int(w)), max(1, int(h))
    R = 2
    for layer in layers:
        for dx, dy in layer[3]:
            R = max(R, abs(dx) + 1, abs(dy) + 1)
    W2, H2 = w + 2 * R, h + 2 * R
    buf = np.full(W2 * H2, _pack(np, bg), dtype="<u4")
    grid = buf.reshape(H2, W2)
    gcol = _pack(np, grid_color)
    for gx in grid_x:
        c = int(round(gx)) + R
        if R <= c < W2 - R:
            grid[R:H2 - R, c:min(c + grid_w, W2 - R)] = gcol
    for gy in grid_y:
        c = int(round(gy)) + R
        if R <= c < H2 - R:
            grid[c:min(c + grid_w, H2 - R), R:W2 - R] = gcol
    for px, py, color, offsets in layers:
        qx = np.round(np.asarray(px, dtype=float)).astype(np.int64) + R
        qy = np.round(np.asarray(py, dtype=float)).astype(np.int64) + R
        keep = (qx >= R) & (qx < W2 - R) & (qy >= R) & (qy < H2 - R)
        per_point = _per_point(color)
        if not keep.all():
            qx, qy = qx[keep], qy[keep]
            if per_point:
                color = color[keep]
        if not len(qx):
            continue
        flat = qy * W2 + qx
        if per_point:
            _stamp_ordered(np, buf, W2, H2, flat, color, offsets, how)
        else:                               # one colour: every order gives the same picture
            col = _pack(np, color)
            for dx, dy in offsets:
                buf[flat + (dy * W2 + dx)] = col
    arr = buf.view(np.uint8).reshape(H2, W2, 4)[R:R + h, R:R + w, :3]
    return np.ascontiguousarray(arr).tobytes()


PAIR_NS, DILATE_NS = 6.0, 0.3
"""What the two ways of `_stamp_ordered` cost, in nanoseconds: per point and marker pixel written
as a pair, and per image pixel and marker pixel of a dilation (measured; they only choose)."""
PAIR_CHUNK = 100000


def _stamp_ordered(np, buf, W2: int, H2: int, flat, colors, offsets, how: Optional[str] = None) -> None:
    """Stamp points with a colour each into `buf` (W2 x H2, flat) so that a pixel gets the colour
    of the LAST point whose marker covers it. `flat` are the points' centre pixels (inside the
    margin, so no marker leaves the buffer), in drawing order.

    Two ways with the same result. "pairs": every (point, marker pixel) pair is written in the
    points' order, a marker at a time; costs by points x marker pixels. "dilate": the index of the
    last point centred on each pixel is written once, then spread over the marker's shape as a
    running maximum of shifted images; costs by image pixels x marker pixels, whatever the number
    of points, and is the cheaper one from some hundred thousand points on a large canvas."""
    n, k = len(flat), len(offsets)
    if how is None:
        how = "dilate" if W2 * H2 * (k + 4) * DILATE_NS < n * k * PAIR_NS else "pairs"
    if how == "pairs":
        offs = np.asarray([dy * W2 + dx for dx, dy in offsets], dtype=flat.dtype)
        for a in range(0, n, PAIR_CHUNK):
            buf[(flat[a:a + PAIR_CHUNK, None] + offs[None, :]).ravel()] = np.repeat(colors[a:a + PAIR_CHUNK], k)
        return
    last = np.full(W2 * H2, -1, dtype=np.int32)
    last[flat] = np.arange(n, dtype=np.int32)       # ascending: the last point centred on a pixel stays
    centre = last.reshape(H2, W2)
    top = np.full((H2, W2), -1, dtype=np.int32)
    for dx, dy in offsets:                          # the pixel at (x + dx, y + dy) is covered from (x, y)
        y0, y1 = max(0, dy), H2 + min(0, dy)
        x0, x1 = max(0, dx), W2 + min(0, dx)
        part = top[y0:y1, x0:x1]
        np.maximum(part, centre[y0 - dy:y1 - dy, x0 - dx:x1 - dx], out=part)
    covered = top >= 0
    buf.reshape(H2, W2)[covered] = colors[top[covered]]


def cells_rgb(np, rgb, w: int, h: int) -> bytes:
    """The RGB bytes of a w x h image of a grid of cells: `rgb` is (rows, columns, 3) uint8 and
    every pixel takes the colour of the cell it lies in (nearest, no blending: a blended colour would
    read as a value that is not in the data)."""
    w, h = max(1, int(w)), max(1, int(h))
    nr, nc = rgb.shape[0], rgb.shape[1]
    ri = np.minimum(nr - 1, (np.arange(h) * nr) // h)
    ci = np.minimum(nc - 1, (np.arange(w) * nc) // w)
    return np.ascontiguousarray(rgb[ri][:, ci]).tobytes()


def photo_from_rgb(widget, w: int, h: int, data: bytes):
    """A Tk photo of RGB bytes for `widget`'s interpreter: through Pillow when it is installed,
    else through Tk's own PPM reader (no extra package). The caller keeps a reference to the photo
    for as long as it is shown."""
    pil = _num.pillow_or_none()
    if pil is not None:
        Image, _draw, ImageTk = pil
        img = Image.frombuffer("RGB", (int(w), int(h)), data, "raw", "RGB", 0, 1)
        return ImageTk.PhotoImage(img, master=widget)
    import tkinter as tk
    return tk.PhotoImage(master=widget, data=b"P6 %d %d 255\n" % (int(w), int(h)) + data, format="ppm")


def dash_segments(pts: Sequence[float], on: float, off: float) -> List[List[float]]:
    """The drawn pieces of a dashed polyline `pts` (x0, y0, x1, y1 ...): `on` pixels drawn, `off`
    pixels skipped, carried across the vertices."""
    segs = []
    drawing, left = True, float(on)
    for i in range(0, len(pts) - 2, 2):
        x0, y0, x1, y1 = pts[i], pts[i + 1], pts[i + 2], pts[i + 3]
        ln = math.hypot(x1 - x0, y1 - y0)
        pos = 0.0
        while pos < ln:
            step = min(left, ln - pos)
            if drawing:
                t0, t1 = pos / ln, (pos + step) / ln
                segs.append([x0 + (x1 - x0) * t0, y0 + (y1 - y0) * t0, x0 + (x1 - x0) * t1, y0 + (y1 - y0) * t1])
            pos += step
            left -= step
            if left <= 1e-9:
                drawing = not drawing
                left = float(on if drawing else off)
    return segs


def lines_photo(widget, w: int, h: int, lines: Sequence[Tuple[Sequence[float], str, float, bool]], bg: str,
                grid_x: Sequence[float] = (), grid_y: Sequence[float] = (), grid_color: str = DEFAULT.grid,
                grid_w: int = 1, dash: Tuple[float, float] = (5.0, 3.0)) -> Optional[Any]:
    """A Tk photo of polylines drawn with Pillow: the background, the grid, then every line
    (coords relative to the image as x0, y0, x1, y1 ...; colour; width in whole pixels; dashed).
    A dashed line is cut by `dash_segments` into pieces of `dash` (on, off) line widths, the same
    pieces `Chart.polyline` draws as canvas items. None when Pillow is not installed: the caller
    then draws canvas lines."""
    pil = _num.pillow_or_none()
    if pil is None:
        return None
    Image, ImageDraw, ImageTk = pil
    w, h = max(1, int(w)), max(1, int(h))
    img = Image.new("RGB", (w, h), bg)
    draw = ImageDraw.Draw(img)
    for gx in grid_x:
        draw.line([gx, 0, gx, h], fill=grid_color, width=grid_w)
    for gy in grid_y:
        draw.line([0, gy, w, gy], fill=grid_color, width=grid_w)
    for coords, color, width, dashed in lines:
        if len(coords) < 4:
            continue
        wpx = max(1, int(round(width)))
        if dashed:
            for seg in dash_segments(coords, dash[0] * wpx, dash[1] * wpx):
                draw.line(seg, fill=color, width=wpx)
        else:
            draw.line(list(coords), fill=color, width=wpx)
    return ImageTk.PhotoImage(img, master=widget)


def decimate_columns(np, px, py):
    """The indices of the vertices of a polyline that are kept when it is reduced to at most four
    per pixel column (the first, the lowest, the highest and the last of each column, in their
    order): the line drawn through them covers the same pixels as the line through all of them.
    `px` must not decrease. None when nothing would be saved (fewer than four vertices a column on
    average): the caller then draws them all."""
    n = len(px)
    if n < 8:
        return None
    col = np.floor(px).astype(np.int64)
    starts = np.concatenate(([0], np.nonzero(np.diff(col))[0] + 1))
    if len(starts) * 4 >= n:
        return None
    counts = np.diff(np.concatenate((starts, [n])))
    ends = starts + counts - 1
    lo = np.repeat(np.minimum.reduceat(py, starts), counts)
    hi = np.repeat(np.maximum.reduceat(py, starts), counts)
    idx = np.arange(n)
    first_lo = np.minimum.reduceat(np.where(py == lo, idx, n), starts)
    first_hi = np.minimum.reduceat(np.where(py == hi, idx, n), starts)
    return np.unique(np.concatenate((starts, first_lo, first_hi, ends)))
