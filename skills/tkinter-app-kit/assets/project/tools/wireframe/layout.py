"""Where each region lies, in window pixels, at a given window size. One function, used by the
renderer (it draws these boxes) and by the density tool (it measures them), so that what the
numbers say is what the page shows.

The window: an optional context bar, the tab strip, one switch bar per navigation level below the
tab (step bar or sub-page bar), the content, the status bar. The content is split by the page's
layout: a row or column of children, fixed ones ('320px') first, the rest by weight.
"""
from tools.wireframe import schema

CONTEXT_H = 36
TABS_H = 32
SWITCH_H = 32
STATUS_H = 24
PAD = 8
GAP = 8


def content_rect(data, depth, w, h):
    """(x, y, w, h) of the area a page's layout fills, for a page at navigation depth `depth`
    (1 = directly under a tab)."""
    top = (CONTEXT_H if data.get("context_bar") else 0) + TABS_H + SWITCH_H * (depth - 1)
    return (0, top, w, max(h - top - STATUS_H, 0))


def _split(length, extents):
    """Cut `length` into len(extents) cells separated by GAP; extents as parse_extent gives them."""
    n = len(extents)
    avail = max(length - GAP * (n - 1), 0.0)
    fixed = sum(v for k, v in extents if k == "px")
    weights = sum(v for k, v in extents if k == "w")
    if fixed > avail:
        scale_fixed, rest = (avail / fixed if fixed else 0.0), 0.0
    else:
        scale_fixed, rest = 1.0, avail - fixed
    sizes = []
    for k, v in extents:
        sizes.append(v * scale_fixed if k == "px" else (rest * v / weights if weights else 0.0))
    cells, pos = [], 0.0
    for s in sizes:
        cells.append((pos, pos + s))
        pos += s + GAP
    return cells


def place(layout, rect, out=None, root=True):
    """{region id: (x, y, w, h)} of every region of `layout` inside `rect` (integers)."""
    out = {} if out is None else out
    x, y, w, h = rect
    if root:
        x, y, w, h = x + PAD, y + PAD, max(w - 2 * PAD, 0), max(h - 2 * PAD, 0)
    if schema.is_region(layout):
        out[layout["id"]] = (int(round(x)), int(round(y)), int(round(w)), int(round(h)))
        return out
    kids = layout["children"]
    cells = _split(w if layout.get("dir", "row") == "row" else h,
                   [schema.parse_extent(k.get("size")) for k in kids])
    for kid, (a, b) in zip(kids, cells):
        if layout.get("dir", "row") == "row":
            place(kid, (x + a, y, b - a, h), out, False)
        else:
            place(kid, (x, y + a, w, b - a), out, False)
    return out


def page_rects(data, path, page, w, h):
    """{region id: (x, y, w, h)} of a leaf page (given with its path from the tab) at w x h."""
    return place(page["layout"], content_rect(data, len(path), w, h))
