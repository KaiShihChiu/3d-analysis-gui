"""Where a site's csv positions lie on its image (decisions D-50 step 2 and D-51; plan item W8-data-placement).

One arithmetic, called by the image viewer (builder-ui), the placement score (builder-ml) and the Workspace:

    pixel = A @ (p - c) + image centre + offset + site offset

- p: a csv position (WAFERXREL, WAFERYREL), in the csv's own unit (um or mm; y grows up, as a wafer map is drawn);
- c: the site's reference point, `site_centre`: the middle of the extent of the site's positions in that care area
  (the owner, third round: a csv position is the centre of its structure; the middle of the extent is the point the
  fixture's truth uses, it does not move when a position inside the site is missing, and it is the point the
  proposals put on the image's centre);
- A = turn @ flip @ [[scale_x, 0], [0, -scale_y]] (`Placement.matrix`): the csv's x to the image's columns and its y
  up the image, then the flip on the image ('x' mirrors the columns, 'y' the rows), then the turn, counterclockwise
  as seen on the image, in degrees;
- image centre: ((W - 1) / 2, (H - 1) / 2); pixels are (col, row) of pixel centres, (0, 0) the centre of the
  top-left pixel, row growing down;
- offset: the care area's (`Placement.offset_x/_y`), site offset: one site's own (a stage shift), both in pixels.

Proposals (`scale_candidates`, `fit_two_points`) are computed here from numbers only: no image content is read, and
nothing is stored by the program (the user stores a placement with `Workspace.set_placement`).

numpy and the standard library only; no import of the rest of semlab but errors and images' PixelSize."""
import math
from dataclasses import dataclass, field
from typing import List, Optional, Sequence, Tuple, Union

import numpy as np

from .errors import DataError
from .images import PixelSize
from .schema import WAFERXREL, WAFERYREL

FLIPS = ("none", "x", "y")
NM_PER_UNIT = {"um": 1e3, "mm": 1e6}          # the csv units the owner names (D-50 answer 2)
UNITS = ("um", "mm")
DEFAULT_NM_PER_PX = (1.0, 0.5)                # the owner's pixel sizes when the file states none (D-50 answer 2)
MIN_PITCH_PX = 2.0                            # positions closer than this many pixels are too fine to be the scale
# a two-point fit's turn within this many degrees of a multiple of 90 is that multiple: far below what two clicks
# give (one pixel over 2000 is 0.03 degrees), above what pixels written to 1e-4 px over 100 px leave (6e-5 degrees)
SNAP_DEG = 1e-3


@dataclass(frozen=True)
class Placement:
    """How the csv positions of a site lie on its image (per SEM csv and care area; `Workspace.set_placement`).

    scale_x, scale_y: pixels per csv unit along the csv's x and y; rotation: degrees, counterclockwise as seen on the
    image (the viewer's buttons give multiples of 90, the two-point fit any angle); flip: 'none', 'x' (the image's
    columns mirrored) or 'y' (its rows mirrored), applied before the turn; offset_x, offset_y: pixels from the image's
    centre to the site's reference point (`site_centre`); set_by, set_at: who stored it (free text, 'user' by default)
    and when (ISO time), '' on a placement not stored; unit_nm (W8-data-pos-features): nanometres per csv unit (1000
    for um, 1e6 for mm; `NM_PER_UNIT`), None when not known. The unit is not part of the arithmetic (pixels per csv
    unit are), so a change of it alone makes nothing placed stale; the ROIs in nm read it."""
    scale_x: float
    scale_y: float
    rotation: float = 0.0
    flip: str = "none"
    offset_x: float = 0.0
    offset_y: float = 0.0
    set_by: str = ""
    set_at: str = ""
    unit_nm: Optional[float] = None

    @property
    def unit(self) -> str:
        """'um' or 'mm' when unit_nm is one of NM_PER_UNIT, '' otherwise."""
        for u, v in NM_PER_UNIT.items():
            if self.unit_nm is not None and float(self.unit_nm) == v:
                return u
        return ""

    def matrix(self) -> np.ndarray:
        """A, 2 x 2: A @ (p - c) is the pixel step from the reference point (see the module's text)."""
        return placement_matrix(self.scale_x, self.scale_y, self.rotation, self.flip)

    def check(self) -> "Placement":
        """self, or DataError saying what cannot be used."""
        for name in ("scale_x", "scale_y"):
            v = getattr(self, name)
            if not (isinstance(v, (int, float, np.floating, np.integer)) and math.isfinite(float(v)) and float(v) > 0):
                raise DataError("A placement's %s is a positive number of pixels per csv unit, not %r." % (name, v))
        for name in ("rotation", "offset_x", "offset_y"):
            v = getattr(self, name)
            if not (isinstance(v, (int, float, np.floating, np.integer)) and math.isfinite(float(v))):
                raise DataError("A placement's %s is a number, not %r." % (name, v))
        if self.flip not in FLIPS:
            raise DataError("A placement's flip is one of %s, not %r." % (", ".join(FLIPS), self.flip))
        if self.unit_nm is not None:
            unit_nm_of(self.unit_nm)
        return self

    def to_dict(self) -> dict:
        return {"scale_x": float(self.scale_x), "scale_y": float(self.scale_y), "rotation": float(self.rotation),
                "flip": str(self.flip), "offset_x": float(self.offset_x), "offset_y": float(self.offset_y),
                "set_by": str(self.set_by), "set_at": str(self.set_at),
                "unit_nm": None if self.unit_nm is None else float(self.unit_nm)}

    @staticmethod
    def from_dict(d: dict) -> "Placement":
        u = d.get("unit_nm")
        return Placement(float(d["scale_x"]), float(d["scale_y"]), float(d.get("rotation", 0.0)),
                         str(d.get("flip", "none")), float(d.get("offset_x", 0.0)), float(d.get("offset_y", 0.0)),
                         str(d.get("set_by", "") or ""), str(d.get("set_at", "") or ""),
                         None if u is None else float(u))


def unit_nm_of(unit) -> float:
    """Nanometres per csv unit of `unit`: 'um', 'mm' (NM_PER_UNIT) or a positive number of nanometres; DataError
    otherwise."""
    if isinstance(unit, str):
        u = unit.strip().lower().replace("µm", "um").replace("μm", "um")
        if u in NM_PER_UNIT:
            return float(NM_PER_UNIT[u])
        try:
            unit = float(u)
        except ValueError:
            raise DataError("A csv unit is one of %s or nanometres per unit, not %r." % (", ".join(UNITS), unit))
    try:
        v = float(unit)
    except (TypeError, ValueError):
        raise DataError("A csv unit is one of %s or nanometres per unit, not %r." % (", ".join(UNITS), unit))
    if not (math.isfinite(v) and v > 0):
        raise DataError("Nanometres per csv unit is a positive number (1000 for um, 1e6 for mm), not %r." % (unit,))
    return v


def _turn(rotation: float) -> Tuple[float, float]:
    """(cos, sin) of a turn in degrees; exact for multiples of 90 (no 6e-17 left over)."""
    q = float(rotation) / 90.0
    if abs(q - round(q)) < 1e-12:
        return [(1.0, 0.0), (0.0, 1.0), (-1.0, 0.0), (0.0, -1.0)][int(round(q)) % 4]
    t = math.radians(float(rotation))
    return math.cos(t), math.sin(t)


def placement_matrix(scale_x: float, scale_y: float, rotation: float = 0.0, flip: str = "none") -> np.ndarray:
    """A = turn @ flip @ [[scale_x, 0], [0, -scale_y]] (pixels per csv unit; see the module's text)."""
    if flip not in FLIPS:
        raise DataError("A flip is one of %s, not %r." % (", ".join(FLIPS), flip))
    base = np.array([[float(scale_x), 0.0], [0.0, -float(scale_y)]])
    f = {"none": np.eye(2), "x": np.diag([-1.0, 1.0]), "y": np.diag([1.0, -1.0])}[flip]
    c, s = _turn(rotation)
    rot = np.array([[c, s], [-s, c]])        # (col, row) with row down: +90 sends the image's right to its top
    return rot @ f @ base


def positions_xy(positions) -> np.ndarray:
    """An (n, 2) float array of csv positions: from an array-like (n, 2), or a frame with WAFERXREL and WAFERYREL
    (`Workspace.site_positions`)."""
    if hasattr(positions, "columns"):
        if WAFERXREL not in positions.columns or WAFERYREL not in positions.columns:
            raise DataError("The positions need the columns %s and %s." % (WAFERXREL, WAFERYREL))
        return np.column_stack([np.asarray(positions[WAFERXREL], dtype=np.float64),
                                np.asarray(positions[WAFERYREL], dtype=np.float64)])
    a = np.asarray(positions, dtype=np.float64)
    if a.ndim == 1 and a.shape[0] == 2:
        a = a.reshape(1, 2)
    if a.ndim != 2 or a.shape[1] != 2:
        raise DataError("Positions are n x 2 (x, y), not of shape %s." % (a.shape,))
    return a


def site_centre(positions) -> Tuple[float, float]:
    """The site's reference point: the middle of the extent of its positions ((min + max) / 2 of x and of y, NaN
    cells left out), in csv units. Pass the site's positions of one care area, every row of it."""
    xy = positions_xy(positions)
    ok = np.isfinite(xy).all(axis=1)
    if not ok.any():
        raise DataError("A site with no position has no centre.")
    lo, hi = xy[ok].min(axis=0), xy[ok].max(axis=0)
    return float((lo[0] + hi[0]) / 2.0), float((lo[1] + hi[1]) / 2.0)


def image_centre(image_size: Sequence[float]) -> np.ndarray:
    """((W - 1) / 2, (H - 1) / 2) of an image of `image_size` (width, height), as Pillow's `size` gives it."""
    w, h = _size(image_size)
    return np.array([(w - 1) / 2.0, (h - 1) / 2.0])


def _size(image_size) -> Tuple[float, float]:
    try:
        w, h = float(image_size[0]), float(image_size[1])
    except (TypeError, ValueError, IndexError):
        raise DataError("An image size is (width, height) in pixels, not %r." % (image_size,))
    if not (w > 0 and h > 0):
        raise DataError("An image size is (width, height) in pixels, not %r." % (image_size,))
    return w, h


def _origin(placement: Placement, image_size, site_offset) -> np.ndarray:
    so = (0.0, 0.0) if site_offset is None else (float(site_offset[0]), float(site_offset[1]))
    return image_centre(image_size) + np.array([float(placement.offset_x) + so[0], float(placement.offset_y) + so[1]])


def place(positions, placement: Placement, image_size: Sequence[float], centre: Sequence[float],
          site_offset: Optional[Sequence[float]] = None) -> np.ndarray:
    """The pixels (n x 2: col, row of pixel centres) of csv positions under `placement` on an image of `image_size`
    (width, height); `centre`: the site's reference point (`site_centre` of the site's every position in that care
    area; pass it, since a part of the site has another middle); `site_offset`: the site's own offset in pixels
    (`Workspace.site_offsets`), None for none. NaN positions give NaN pixels."""
    xy = positions_xy(positions)
    a = placement.matrix()
    c = np.array([float(centre[0]), float(centre[1])])
    return (xy - c) @ a.T + _origin(placement, image_size, site_offset)


def unplace(pixels, placement: Placement, image_size: Sequence[float], centre: Sequence[float],
            site_offset: Optional[Sequence[float]] = None) -> np.ndarray:
    """The inverse of `place`: csv positions (n x 2, csv units) of pixels (n x 2: col, row)."""
    px = np.asarray(pixels, dtype=np.float64)
    if px.ndim == 1 and px.shape[0] == 2:
        px = px.reshape(1, 2)
    if px.ndim != 2 or px.shape[1] != 2:
        raise DataError("Pixels are n x 2 (col, row), not of shape %s." % (px.shape,))
    inv = np.linalg.inv(placement.matrix())
    c = np.array([float(centre[0]), float(centre[1])])
    return (px - _origin(placement, image_size, site_offset)) @ inv.T + c


# ------------------------------------------------------------------------------------------------- proposals

@dataclass(frozen=True)
class ScaleCandidate:
    """One scale the proposal offers (D-50 answer 2: the csv unit times the pixel size).

    unit: the csv unit read ('um', 'mm'); nm_per_px: (x, y) nanometres per pixel; pixel_source: where that size comes
    from ('fei', 'zeiss', 'imagej': the file's tag; 'typed': the user's; 'default': the owner's 1 or 0.5 nm when the
    file states none); placement: the scale with no turn, no flip and the offset that puts the site's centre on the
    image's centre (0, 0); extent_px: the site's positions' extent (x, y) in pixels; pitch_px: the spacing of
    neighbouring positions in pixels (NaN for one position); fill: how much of the image the site and one pitch
    around take (the larger of the two axes' shares, either way round); fits: the positions and half a pitch around
    each lie inside the image, either way round (a turn of 90 may come); too_fine: neighbours closer than
    MIN_PITCH_PX pixels; kept: offered (fits and not too fine, or the user's one choice); words: one line for the
    user; why: '' or why it is dropped."""
    unit: str
    nm_per_px: Tuple[float, float]
    pixel_source: str
    placement: Placement
    extent_px: Tuple[float, float]
    pitch_px: float
    fill: float
    fits: bool
    too_fine: bool
    kept: bool
    words: str
    why: str = ""

    @property
    def px_per_unit(self) -> Tuple[float, float]:
        return float(self.placement.scale_x), float(self.placement.scale_y)


@dataclass(frozen=True)
class ScaleProposal:
    """What `scale_candidates` offers for a site: `candidates` (kept, the likeliest first), `dropped` (with their
    `why`), the site's `extent` and `pitch` in csv units, the `image_size` (width, height), `pixel_size` (what the
    file states, None when not read), and `note` (one sentence on where the pixel sizes come from)."""
    candidates: List[ScaleCandidate]
    dropped: List[ScaleCandidate] = field(default_factory=list)
    extent: Tuple[float, float] = (float("nan"), float("nan"))
    pitch: float = float("nan")
    image_size: Tuple[int, int] = (0, 0)
    pixel_size: Optional[PixelSize] = None
    note: str = ""


def position_pitch(positions) -> float:
    """The spacing of neighbouring positions, in csv units: the median over positions of the distance to the nearest
    other position (NaN for fewer than two). Positions at one place (distance 0) are left out of the median."""
    xy = positions_xy(positions)
    xy = xy[np.isfinite(xy).all(axis=1)]
    n = len(xy)
    if n < 2:
        return float("nan")
    near = np.full(n, np.inf)
    for i0 in range(0, n, 512):                        # a loop over blocks of positions (memory: 512 x n)
        part = xy[i0:i0 + 512]
        d = np.hypot(part[:, None, 0] - xy[None, :, 0], part[:, None, 1] - xy[None, :, 1])
        d[d <= 0] = np.inf
        near[i0:i0 + 512] = d.min(axis=1)
    near = near[np.isfinite(near)]
    return float(np.median(near)) if len(near) else float("nan")


def _number(v: float) -> str:
    return "%.4g" % v if v == v else "?"


def _sizes(pixel_size, nm_per_px) -> Tuple[List[Tuple[float, float, str]], str]:
    if nm_per_px is not None:
        try:
            if isinstance(nm_per_px, (tuple, list)):
                x, y = float(nm_per_px[0]), float(nm_per_px[1])
            else:
                x = y = float(nm_per_px)
        except (TypeError, ValueError, IndexError):
            raise DataError("A pixel size is a positive number of nm per pixel, not %r." % (nm_per_px,))
        if not (math.isfinite(x) and math.isfinite(y) and x > 0 and y > 0):
            raise DataError("A pixel size is a positive number of nm per pixel, not %r." % (nm_per_px,))
        return [(x, y, "typed")], "the pixel size typed: %s nm per pixel." % (
            _number(x) if x == y else "%s x %s" % (_number(x), _number(y)))
    if pixel_size is not None and pixel_size.known:
        return [(float(pixel_size.x_nm), float(pixel_size.y_nm), pixel_size.source)], pixel_size.note
    note = "The image states no pixel size: the owner's 1 and 0.5 nm per pixel are tried."
    if pixel_size is not None and pixel_size.note:
        note = pixel_size.note + " " + note
    return [(v, v, "default") for v in DEFAULT_NM_PER_PX], note


_SOURCE_WORDS = {"fei": "the FEI tag", "zeiss": "the Zeiss tag", "imagej": "the ImageJ tag", "typed": "typed",
                 "default": "the owner's default"}


def scale_candidates(positions, image_size: Sequence[float], pixel_size: Optional[PixelSize] = None,
                     nm_per_px: Union[None, float, Sequence[float]] = None, unit: Optional[str] = None,
                     pitch: Optional[float] = None) -> ScaleProposal:
    """The scales to offer for a site whose csv `positions` (n x 2, or site_positions' frame) lie on an image of
    `image_size` (width, height) (D-50 answer 2, second round): each csv unit ('um', 'mm'; or `unit` alone) times
    each pixel size: `nm_per_px` typed by the user (a number, or (x, y)) alone; else the file's own (`pixel_size`,
    `image_pixel_size`) when it states one; else the owner's 1 and 0.5 nm per pixel.

    A candidate is dropped when the site does not fit inside the image (its positions' extent plus one pitch, half a
    pitch around the outer positions, larger than the image both ways round) or when its neighbours would be closer
    than MIN_PITCH_PX pixels. A typed pixel size with a chosen unit gives exactly that one scale, kept whatever it
    measures (its words say when it does not fit). The kept ones come the likeliest first: the one that fills the
    image most (an operator frames the structures; the owner: "the image is usually larger"). Each carries the
    placement that puts the site's centre on the image's centre (offset 0, no turn, no flip).
    `pitch`: the spacing of neighbouring positions in csv units when the caller has it, else `position_pitch`."""
    xy = positions_xy(positions)
    w, h = _size(image_size)
    ok = np.isfinite(xy).all(axis=1)
    if not ok.any():
        raise DataError("A site with no position has no scale to propose.")
    ext = xy[ok].max(axis=0) - xy[ok].min(axis=0)
    p = float(pitch) if pitch is not None else position_pitch(xy)
    if unit is not None and unit not in UNITS:
        raise DataError("A csv unit is one of %s, not %r." % (", ".join(UNITS), unit))
    sizes, note = _sizes(pixel_size, nm_per_px)
    units = [unit] if unit is not None else list(UNITS)
    one_choice = nm_per_px is not None and unit is not None
    out = []
    for u in units:
        for nx, ny, src in sizes:
            sx, sy = NM_PER_UNIT[u] / nx, NM_PER_UNIT[u] / ny
            ex, ey = float(ext[0] * sx), float(ext[1] * sy)
            pp = p * min(sx, sy) if p == p else float("nan")
            mx, my = (p * sx, p * sy) if p == p else (0.0, 0.0)
            need = (ex + mx, ey + my)
            fits = (need[0] <= w and need[1] <= h) or (need[1] <= w and need[0] <= h)
            fill = min(max(need[0] / w, need[1] / h), max(need[1] / w, need[0] / h))
            too_fine = bool(pp == pp and pp < MIN_PITCH_PX)
            pitch_nm = p * NM_PER_UNIT[u] if p == p else float("nan")
            size_words = _number(nx) if nx == ny else "%s x %s" % (_number(nx), _number(ny))
            pitch_words = ("one position" if p != p else "positions %s nm apart = %s px" % (
                _number(pitch_nm), _number(p * sx) if sx == sy else "%s x %s" % (_number(p * sx), _number(p * sy))))
            words = "csv in %s, %s nm per pixel (%s): %s; the site spans %s x %s px of the %d x %d image" % (
                u, size_words, _SOURCE_WORDS.get(src, src), pitch_words, _number(ex), _number(ey), int(w), int(h))
            why = ""
            if not fits:
                why = "the site (%s x %s px and half a pitch around) does not fit inside the %d x %d image" % (
                    _number(ex), _number(ey), int(w), int(h))
            elif too_fine:
                why = "neighbouring positions would be %s px apart, closer than %g px" % (_number(pp), MIN_PITCH_PX)
            kept = one_choice or not why
            if why and one_choice:
                words += " (%s)" % why
            pl = Placement(sx, sy, unit_nm=float(NM_PER_UNIT[u]))       # the unit travels with the scale
            out.append(ScaleCandidate(u, (nx, ny), src, pl, (ex, ey), pp, float(fill), bool(fits),
                                      too_fine, bool(kept), words, why))
    kept = sorted([c for c in out if c.kept], key=lambda c: -c.fill)
    dropped = [c for c in out if not c.kept]
    return ScaleProposal(kept, dropped, (float(ext[0]), float(ext[1])), p, (int(w), int(h)), pixel_size, note)


def fit_two_points(positions, pixels, image_size: Sequence[float], centre: Sequence[float], flip: str = "none",
                   site_offset: Optional[Sequence[float]] = None) -> Placement:
    """The placement that sends two csv positions (2 x 2) to two pixels (2 x 2: col, row) with `flip` given: one
    scale (pixels per csv unit, the same along x and y), a rotation (any angle, degrees; within SNAP_DEG of a
    multiple of 90 it is that multiple) and the care area's offset (from the image's centre to the reference point
    `centre`; `site_offset`, the site's own, is taken out). Not stored (set_by ''). DataError when the two positions
    or the two pixels coincide."""
    xy = positions_xy(positions)
    px = np.asarray(pixels, dtype=np.float64)
    if xy.shape != (2, 2) or px.shape != (2, 2) or not (np.isfinite(xy).all() and np.isfinite(px).all()):
        raise DataError("A two-point fit takes two csv positions and two pixels.")
    if flip not in FLIPS:
        raise DataError("A flip is one of %s, not %r." % (", ".join(FLIPS), flip))
    d = placement_matrix(1.0, 1.0, 0.0, flip) @ (xy[1] - xy[0])
    q = px[1] - px[0]
    dz, qz = complex(d[0], d[1]), complex(q[0], q[1])
    if abs(dz) == 0 or abs(qz) == 0:
        raise DataError("The two positions or the two pixels of a two-point fit are one place: pick two apart.")
    m = qz / dz                                     # = scale * e^(-i rotation): see placement_matrix
    k = abs(m)
    rot = -math.degrees(math.atan2(m.imag, m.real))
    q90 = rot / 90.0
    if abs(q90 - round(q90)) * 90.0 < SNAP_DEG:
        rot = 90.0 * round(q90)
    rot = ((rot + 180.0) % 360.0) - 180.0
    if rot == -180.0:
        rot = 180.0
    a = placement_matrix(k, k, rot, flip)
    c = np.array([float(centre[0]), float(centre[1])])
    so = np.zeros(2) if site_offset is None else np.array([float(site_offset[0]), float(site_offset[1])])
    off = px[0] - a @ (xy[0] - c) - image_centre(image_size) - so
    return Placement(float(k), float(k), float(rot), flip, float(off[0]), float(off[1]))
