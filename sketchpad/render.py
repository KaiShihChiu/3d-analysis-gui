"""A sheet as a picture file, drawn from its shapes with Pillow (never from the screen, so
sending needs no visible window). The same shapes the window draws, in the sheet's own units.

A shape is a dict: kind (pen | line | rect | ellipse | text | dim | roi | point), pts (a flat
list of sheet coordinates), gray (0..4, index into GRAYS), fill (bool), text.
"""
from PIL import Image, ImageDraw, ImageFont

from .store import GRAYS, GRID, MARK, PLANES, SHEET_H, SHEET_W

CAPTION_H = 44
# what runs along the sheet and what runs up it, written in two corners of every sheet
AXES = {"XY": ("x", "y"), "XZ": ("x", "z"), "YZ": ("y", "z"),
        "PX": ("position along x", "gray level"), "PY": ("position along y", "gray level")}
_FONTS = {}


def axis_words(plane) -> list:
    """[(x, y, text, anchor)] in sheet units: the two axis names of the plane."""
    across, up = AXES[plane]
    return [(SHEET_W - 12, SHEET_H - 10, across + "  →", "se"), (12, 8, "↑  " + up, "nw")]


def font(size):
    if size not in _FONTS:
        for name in ("msjh.ttc", "segoeui.ttf", "arial.ttf", "DejaVuSans.ttf"):   # the first also holds Chinese
            try:
                _FONTS[size] = ImageFont.truetype(name, size)
                break
            except OSError:
                continue
        else:
            _FONTS[size] = ImageFont.load_default()
    return _FONTS[size]


def grid_color(background) -> str:
    """A grid line a little lighter than a dark sheet and a little darker than a light one."""
    v = int(GRAYS[background][1:3], 16)
    v = v + 26 if v < 128 else v - 26
    return "#%02x%02x%02x" % (v, v, v)


def axis_color(background) -> str:
    """The colour of the axis names: readable on the sheet, quieter than a drawn shape."""
    v = int(GRAYS[background][1:3], 16)
    v = v + 110 if v < 128 else v - 110
    return "#%02x%02x%02x" % (v, v, v)


def box(pts):
    x0, y0, x1, y1 = pts[:4]
    return [min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)]


def caption(case, plane) -> str:
    words = dict(PLANES)[plane].replace("  ", " ")
    scale = str(case.get("nm_per_grid", "")).strip()
    return "%s  |  %s  |  %s" % (case.get("title", ""), words,
                                 "1 square = %s nm" % scale if scale else "scale not given")


def sheet_image(case, plane, layer=None) -> Image.Image:
    """The sheet as the owner sees it: the paint (layer, a gray picture, when there is one),
    the grid, the shapes and marks, and a caption."""
    background = case["background"][plane]
    img = Image.new("RGB", (SHEET_W, SHEET_H + CAPTION_H), GRAYS[background])
    if layer is not None:
        img.paste(layer.convert("RGB"), (0, 0))
    d = ImageDraw.Draw(img)
    g = grid_color(background)
    for x in range(0, SHEET_W + 1, GRID):
        d.line([x, 0, x, SHEET_H], fill=g)
    for y in range(0, SHEET_H + 1, GRID):
        d.line([0, y, SHEET_W, y], fill=g)
    for x, y, text, anchor in axis_words(plane):
        w = d.textlength(text, font=font(20))
        d.text((x - w, y - 26) if anchor == "se" else (x, y), text, fill=axis_color(background),
               font=font(20))
    for s in case["sheets"][plane]:
        draw_shape(d, s)
    d.rectangle([0, SHEET_H, SHEET_W, SHEET_H + CAPTION_H], fill="#ffffff")
    d.text((12, SHEET_H + 10), caption(case, plane), fill="#111111", font=font(20))
    return img


def draw_shape(d, s) -> None:
    kind, pts = s["kind"], s["pts"]
    color = GRAYS[s.get("gray", 3)]
    if kind == "pen" and len(pts) >= 4:
        d.line(pts, fill=color, width=4, joint="curve")
    elif kind == "line":
        d.line(pts[:4], fill=color, width=4)
    elif kind == "rect":
        d.rectangle(box(pts), fill=color if s.get("fill") else None, outline=color, width=4)
    elif kind == "ellipse":
        d.ellipse(box(pts), fill=color if s.get("fill") else None, outline=color, width=4)
    elif kind == "text":
        d.text(pts[:2], s.get("text", ""), fill=MARK, font=font(24))
    elif kind == "dim":
        x0, y0, x1, y1 = pts[:4]
        d.line([x0, y0, x1, y1], fill=MARK, width=2)
        for x, y in ((x0, y0), (x1, y1)):
            d.ellipse([x - 5, y - 5, x + 5, y + 5], fill=MARK)
        d.text(((x0 + x1) / 2 + 8, (y0 + y1) / 2 - 30), s.get("text", ""), fill=MARK, font=font(24))
    elif kind == "roi":
        b = box(pts)
        d.rectangle(b, outline=MARK, width=2)
        d.text((b[0] + 6, b[1] + 4), s.get("text", ""), fill=MARK, font=font(22))
    elif kind == "point":
        x, y = pts[:2]
        d.line([x - 16, y, x + 16, y], fill=MARK, width=3)
        d.line([x, y - 16, x, y + 16], fill=MARK, width=3)
        d.ellipse([x - 9, y - 9, x + 9, y + 9], outline=MARK, width=3)
        if s.get("text"):
            d.text((x + 14, y + 8), s["text"], fill=MARK, font=font(22))


def describe(case, plane) -> list:
    """The sheet in words, one line per shape that carries words or numbers (for the reader of
    the notification: what the picture's marks say, which a picture alone can hide)."""
    out = []
    for s in case["sheets"][plane]:
        if s["kind"] in ("text", "dim", "roi", "point") and (s.get("text") or s["kind"] == "point"):
            out.append("%s %s at %s" % (s["kind"], repr(s.get("text", "")),
                                         [int(round(v)) for v in s["pts"][:4]]))
    return out
