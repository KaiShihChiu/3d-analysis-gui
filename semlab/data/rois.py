"""The two placing ROIs of a csv, kept per csv and care area (decision D-57, the owner's second and third rounds: "the x
and the y projection should belong to different ROIs", "keep them; other csv can share this ROI too"; plan item
W10-data-rois; E-544).

A ROI is (left, top, right, bottom) in image pixels (builder-ml's `LinesJob.roi_x` / `roi_y`), drawn on an image of a size
(width, height) that is kept with them. None for a projection is "no ROI drawn: the whole image" (the data bar cut off by
the caller). Set (`Workspace.set_rois`), read (`rois`), cleared (`clear_rois`), copied to named csv (`copy_rois`), and
proposed from another csv of the project (`propose_rois`, stored only by `take_rois`). A change of the ROIs makes the
refined points of the kind lines that were read with the other ones stale (said in their words)."""
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .errors import DataError

Roi = Tuple[int, int, int, int]
STATES = ("own", "proposed", "none", "other size", "no image")


@dataclass
class RoiRecord:
    """The ROIs kept for one csv and care area. `roi_x`, `roi_y`: (left, top, right, bottom) or None (the whole image);
    `image_size`: (width, height) they were drawn on; `taken_from`: the csv they were copied or taken from ('' when drawn
    here); `words`: one sentence for the user."""
    dataset_id: int
    carearea: str
    roi_x: Optional[Roi]
    roi_y: Optional[Roi]
    image_size: Tuple[int, int]
    set_at: str
    made_by: str = ""
    taken_from: str = ""
    words: str = ""

    def pair(self) -> Tuple[Optional[Roi], Optional[Roi]]:
        return (self.roi_x, self.roi_y)

    def same_as(self, other: "RoiRecord") -> bool:
        return self.pair() == other.pair() and tuple(self.image_size) == tuple(other.image_size)


@dataclass
class RoiProposal:
    """What `propose_rois` says for one csv and care area. `state`: 'own' (it has its own: nothing is proposed),
    'proposed' (`record`: the ROIs of csv `from_name`, not stored until `take_rois`), 'none' (no csv of the project
    keeps ROIs in this care area), 'other size' (some do, on images of another size: `others` lists (name, (w, h))),
    'no image' (this csv's image size could not be read: pass image_size=). `words` say it."""
    dataset_id: int
    carearea: str
    state: str
    image_size: Tuple[int, int]
    record: Optional[RoiRecord]
    from_dataset_id: Optional[int]
    from_name: str
    others: List[Tuple[str, Tuple[int, int]]]
    words: str

    @property
    def proposed(self) -> bool:
        return self.state == "proposed"


def size_of(image_size) -> Tuple[int, int]:
    try:
        w, h = int(image_size[0]), int(image_size[1])
    except (TypeError, ValueError, IndexError):
        raise DataError("An image size is (width, height) in pixels, not %r." % (image_size,))
    if w < 1 or h < 1 or w != float(image_size[0]) or h != float(image_size[1]):
        raise DataError("An image size is (width, height) in whole pixels, not %r." % (image_size,))
    return w, h


def roi_of(roi, size: Tuple[int, int], which: str) -> Optional[Roi]:
    """`roi` as four whole numbers (left, top, right, bottom) inside an image of `size`, or None. DataError naming the
    projection: not four numbers, not whole, left >= right or top >= bottom, outside the image."""
    if roi is None:
        return None
    try:
        vals = [float(v) for v in roi]
    except (TypeError, ValueError):
        raise DataError("The %s ROI is (left, top, right, bottom) in pixels, not %r." % (which, roi))
    if len(vals) != 4 or any(v != v or v != round(v) for v in vals):
        raise DataError("The %s ROI is four whole pixel numbers (left, top, right, bottom), not %r." % (which, roi))
    left, top, right, bottom = [int(v) for v in vals]
    if left >= right or top >= bottom:
        raise DataError("The %s ROI has no area (left %d, top %d, right %d, bottom %d)." % (which, left, top, right, bottom))
    if left < 0 or top < 0 or right > size[0] or bottom > size[1]:
        raise DataError("The %s ROI (%d, %d, %d, %d) reaches outside the %d x %d image." % (
            which, left, top, right, bottom, size[0], size[1]))
    return left, top, right, bottom


def text_of(roi: Optional[Roi]) -> str:
    return "the whole image" if roi is None else "(%d, %d, %d, %d)" % roi


def held_words(r: RoiRecord) -> str:
    out = "ROIs of care area %s drawn on a %d x %d image: x projection %s, y projection %s" % (
        r.carearea or "(none)", r.image_size[0], r.image_size[1], text_of(r.roi_x), text_of(r.roi_y))
    if r.taken_from:
        out += "; taken from csv %s" % r.taken_from
    return out + " (%s)." % r.set_at


def changed_words(ca: str, at: str, then: Dict[str, Any], now: Optional[RoiRecord]) -> str:
    """Why a set read with the ROIs `then` ({'x': roi or None, 'y': ...}) is stale now ('' when it holds)."""
    area = ca or "(none)"
    tx = None if then.get("x") is None else tuple(int(v) for v in then["x"])
    ty = None if then.get("y") is None else tuple(int(v) for v in then["y"])
    nx, ny = (None, None) if now is None else now.pair()
    if (tx, ty) == (nx, ny):
        return ""
    parts = []
    if tx != nx:
        parts.append("x projection %s, now %s" % (text_of(tx), text_of(nx)))
    if ty != ny:
        parts.append("y projection %s, now %s" % (text_of(ty), text_of(ny)))
    return "the placing ROIs of care area %s changed after the points were found (%s): %s" % (area, at, "; ".join(parts))


def roi_json(roi: Optional[Roi]) -> str:
    return "" if roi is None else ",".join(str(v) for v in roi)


def roi_from(text: str) -> Optional[Roi]:
    if not text:
        return None
    a, b, c, d = [int(v) for v in str(text).split(",")]
    return a, b, c, d
