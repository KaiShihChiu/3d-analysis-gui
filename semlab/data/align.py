"""The alignment search between one SEM feature and a TEM dataset (contracts 1.5).

A SEM series is a row or a column of the position grid; the TEM series is the dataset's structures in
ORD order. Every (series, direction, offset) is a candidate, scored by the squared correlation of its
pairs, centred per die when several dies take part."""
import functools
import json
from dataclasses import asdict, dataclass, field, replace
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import as_strided

from .errors import AlignmentError, ProgressThrottle, check_cancel
from .features import (LAYOUTS_ATTR, LocationGroup, PositionGrid, add_local_coords, check_one_carearea,
                       features_in_carearea, location_groups, position_grid)
from .schema import (COL, DIE_KEYS, LOTID, ORD, ROW, STRUCTURE, TEM, WAFERID, WAFERXREL, WAFERYREL, XINDEX,
                     XLOCAL, YINDEX, YLOCAL)

TIE = 1e-9
CLOSE = 0.02
MIN_OVERLAP = 3      # positions; with two pairs a die's centred r is always +-1
FEW_PAIRS = 8
MANY_CANDIDATES = 100
PAIR_COLUMNS = [LOTID, WAFERID, XINDEX, YINDEX, STRUCTURE, ORD, ROW, COL, XLOCAL, YLOCAL, TEM, "SEM"]
BY_DIE_COLUMNS = DIE_KEYS + ["axis", "index", "reverse", "offset", "r2", "n_pairs", "agrees", "r2_chance",
                             "determined"]
CHANCE_ALPHA = 0.05
PILE_UP_SEARCH = 4.0   # W6-data-sample: a die's points over its occupied cells (median) that says the grid merges
#                        positions (two sites or two readings of a position give 2; csv of two layouts 10 and more)


@dataclass(frozen=True)
class SeriesAnchor:
    """Where a series alignment sits in the die (W3-data-grid-anchor, E-140), in die-relative coordinates
    (WAFERXREL - pitch * XINDEX; see PositionGrid.origin_x): `line` is the y of the row (the x of the
    column), `start` the coordinate along it of series position `offset` (the position TEM structure 1
    pairs with when forward, the last structure when reversed; extrapolated by `step` when it lies past the
    end of the series), `step` the spacing of the positions along the series, `tol_line` / `tol_along` how
    far a line or a position of another frame may lie and still be this one."""
    line: float
    start: float
    step: float
    tol_line: float
    tol_along: float


ANCHOR_SHARE = 0.25   # a stored line or position matches within a quarter of its spacing to the next


@dataclass(frozen=True)
class AlignmentSpec:
    kind: str = "series"
    axis: str = "row"
    index: int = 0
    reverse: bool = False
    offset: int = 0
    # E-140: index and offset are ordinals of the grid of one frame; the anchor names the same structures on
    # any frame of the care area (resolve_spec). Not part of equality or hashing: two specs that resolve to
    # the same series and offset on a grid pair the same positions there.
    anchor: Optional[SeriesAnchor] = field(default=None, compare=False)

    @property
    def anchored(self) -> bool:
        """True for one value per die and for a series spec that carries its anchor."""
        return self.kind == "die" or self.anchor is not None

    def label(self) -> str:
        """The spec in the numbers of the grid it was found or resolved on ('Row 7, forward, offset +2')."""
        if self.kind == "die":
            return "One value per die"
        name = "Row" if self.axis == "row" else "Column"
        off = "%+d" % self.offset if self.offset else "0"
        return "%s %d, %s, offset %s" % (name, self.index, "reversed" if self.reverse else "forward", off)

    def place_label(self) -> str:
        """The spec in die-relative coordinates, the same on every selection of the care area:
        'Row at y 2.95, forward, first TEM structure at x 1.40'; a spec stored before anchors existed:
        its label() and ' (made before anchors: check)'."""
        if self.kind == "die":
            return "One value per die"
        a = self.anchor
        if a is None:
            return "%s (made before anchors: check)" % self.label()
        if self.axis == "row":
            name, across, along = "Row", "y", "x"
        else:
            name, across, along = "Column", "x", "y"
        return "%s at %s %s, %s, %s TEM structure at %s %s" % (
            name, across, _coord_text(a.line, a.tol_line), "reversed" if self.reverse else "forward",
            "last" if self.reverse else "first", along, _coord_text(a.start, a.tol_along))

    def to_json(self) -> str:
        d = {"kind": self.kind, "axis": self.axis, "index": int(self.index), "reverse": bool(self.reverse),
             "offset": int(self.offset)}
        if self.anchor is not None:
            d["anchor"] = asdict(self.anchor)
        return json.dumps(d, sort_keys=True)

    @staticmethod
    def from_json(text: str) -> "AlignmentSpec":
        d = json.loads(text)
        anchor = None
        a = d.get("anchor")
        if isinstance(a, dict):
            try:
                anchor = SeriesAnchor(line=float(a["line"]), start=float(a["start"]), step=float(a["step"]),
                                      tol_line=float(a["tol_line"]), tol_along=float(a["tol_along"]))
            except (KeyError, TypeError, ValueError):
                anchor = None
        return AlignmentSpec(kind=str(d.get("kind", "series")), axis=str(d.get("axis", "row")),
                             index=int(d.get("index", 0)), reverse=bool(d.get("reverse", False)),
                             offset=int(d.get("offset", 0)), anchor=anchor)


def _coord_text(v: float, tol: float) -> str:
    """A coordinate with as many decimals as its tolerance asks for (0.06 -> 2 decimals)."""
    d = 3
    if np.isfinite(tol) and tol > 0:
        d = int(min(6, max(0, np.ceil(-np.log10(tol)))))
    return "%.*f" % (d, v)


# ----------------------------------------------------------------------------------- anchors (E-140)

def _series_coords(grid: PositionGrid, axis: str, index: int):
    """(cells, the line's die-relative coordinate, the cells' coordinates along it, line spacing)."""
    return _coords_from_cells(grid, axis, index, grid.series_cells(axis, index))


def _coords_from_cells(grid: PositionGrid, axis: str, index: int, cells):
    """(cells, line, positions along it, step, tol_line, tol_along) of one series of `grid`."""
    if axis == "row":
        lines = grid.row_coords()
        along = grid.col_coords()[[c for _, c in cells]]
    else:
        lines = grid.col_coords()
        along = grid.row_coords()[[r for r, _ in cells]]
    along = np.asarray(along, dtype=np.float64)
    line = float(lines[int(index)])
    gaps = np.abs(np.delete(lines, int(index)) - line)
    spacing = float(gaps.min()) if len(gaps) else float("inf")
    step = float(np.median(np.diff(along))) if len(along) >= 2 else 0.0
    tol_l = grid.tol_y if axis == "row" else grid.tol_x
    tol_a = grid.tol_x if axis == "row" else grid.tol_y
    near = min(spacing, step) if step > 0 else spacing
    tol_line = max(float(tol_l), ANCHOR_SHARE * near) if np.isfinite(near) else float(tol_l)
    tol_along = max(float(tol_a), ANCHOR_SHARE * step)
    return cells, line, along, step, tol_line, tol_along


def anchor_spec(spec: AlignmentSpec, grid: PositionGrid) -> AlignmentSpec:
    """`spec` (in the numbers of `grid`) with its SeriesAnchor: where its line and its start lie in
    die-relative coordinates. One value per die, or a grid without an origin (its points had no wafer
    coordinates), gives `spec` back as it is. AlignmentError when the grid has no such series."""
    if spec.kind != "series" or not grid.has_origin:
        return spec
    return _anchored(spec, grid, _series_coords(grid, spec.axis, spec.index))


def _anchored(spec: AlignmentSpec, grid: PositionGrid, coords) -> AlignmentSpec:
    return replace(spec, anchor=_anchor_at(coords, spec.offset))


def _anchor_at(coords, offset: int) -> SeriesAnchor:
    """The anchor of series position `offset` of one series (`coords` from _coords_from_cells)."""
    _cells, line, along, step, tol_line, tol_along = coords
    m = len(along)
    o = int(offset)
    if 0 <= o < m:
        start = float(along[o])
    elif o < 0:
        start = float(along[0] + o * step)
    else:
        start = float(along[-1] + (o - (m - 1)) * step)
    return SeriesAnchor(line=line, start=start, step=step, tol_line=tol_line, tol_along=tol_along)


def resolve_spec(spec: AlignmentSpec, grid: PositionGrid) -> AlignmentSpec:
    """`spec` in the numbers of `grid` (E-140): the row (column) whose die-relative coordinate lies within
    the anchor's tolerance of its line, and the offset of the position nearest its start, the anchor kept.
    A spec without an anchor (one value per die, or stored before anchors) is given back as it is.
    AlignmentError, naming the coordinate and the nearest line or position, when `grid` has none there."""
    if spec.kind != "series" or spec.anchor is None:
        return spec
    a = spec.anchor
    name, across, along_w = ("row", "y", "x") if spec.axis == "row" else ("column", "x", "y")
    if spec.axis not in ("row", "col"):
        raise AlignmentError("Axis must be 'row' or 'col', not %r." % (spec.axis,))
    if not grid.has_origin:
        raise AlignmentError("The %s at %s %s cannot be found: this grid's points carry no wafer coordinates "
                             "(WAFERXREL, WAFERYREL, XINDEX, YINDEX)." % (name, across, _coord_text(a.line, a.tol_line)))
    lines = grid.row_coords() if spec.axis == "row" else grid.col_coords()
    if len(lines) == 0:
        raise AlignmentError("The grid has no %s: the %s at %s %s is not there."
                             % (name + "s", name, across, _coord_text(a.line, a.tol_line)))
    k = int(np.argmin(np.abs(lines - a.line)))
    if abs(lines[k] - a.line) > a.tol_line:
        raise AlignmentError(
            "No %s at %s %s (within %s) in this grid: the nearest is %s %d at %s %s; this grid's %ss run from "
            "%s %s to %s." % (name, across, _coord_text(a.line, a.tol_line), _coord_text(a.tol_line, a.tol_line),
                              name, k, across, _coord_text(lines[k], a.tol_line), name, across,
                              _coord_text(lines.min(), a.tol_line), _coord_text(lines.max(), a.tol_line)))
    cells, _line, along = _series_coords(grid, spec.axis, k)[:3]
    m = len(along)
    if m == 0:
        raise AlignmentError("The %s at %s %s has no position in this grid." % (name, across, _coord_text(a.line, a.tol_line)))
    step = a.step if a.step > 0 else (float(np.median(np.diff(along))) if m >= 2 else 0.0)
    lo, hi = float(along[0]), float(along[-1])
    if a.start < lo - a.tol_along and step > 0:
        q = int(np.round((a.start - lo) / step))
        miss = abs(lo + q * step - a.start)
    elif a.start > hi + a.tol_along and step > 0:
        q = (m - 1) + int(np.round((a.start - hi) / step))
        miss = abs(hi + (q - (m - 1)) * step - a.start)
    else:
        q = int(np.argmin(np.abs(along - a.start)))
        miss = abs(float(along[q]) - a.start)
    if miss > a.tol_along:
        j = int(np.argmin(np.abs(along - a.start)))
        raise AlignmentError(
            "No position at %s %s (within %s) on the %s at %s %s: the nearest is at %s %s."
            % (along_w, _coord_text(a.start, a.tol_along), _coord_text(a.tol_along, a.tol_along), name, across,
               _coord_text(a.line, a.tol_line), along_w, _coord_text(float(along[j]), a.tol_along)))
    return replace(spec, index=k, offset=int(q))


@dataclass
class Candidate:
    spec: AlignmentSpec
    r2: float
    r2_raw: float
    n_pairs: int
    n_dies: int
    slope: float
    intercept: float
    series_length: int
    tem_length: int
    r2_chance: float = float("nan")   # the R2 the best of n_candidates reaches by luck (contracts 1.5)


@dataclass
class AlignmentResult:
    feature: str
    candidates: List[Candidate]
    best: Optional[Candidate]
    by_die: pd.DataFrame
    grid: PositionGrid
    n_dies_with_tem: int
    n_candidates: int
    messages: List[str]


# ------------------------------------------------------------------------------------------ preparation

class _Prepared(object):
    """Dense arrays of the dies present in both inputs: M (dies x occupied cells), T (dies x structures)."""

    def __init__(self, points, tem, grid, die):
        for c in DIE_KEYS + [ROW, COL, "value"]:
            if c not in points.columns:
                raise AlignmentError("The SEM points have no %s column (use position_grid's output)." % c)
        for c in DIE_KEYS + [ORD, TEM]:
            if c not in tem.columns:
                raise AlignmentError("The TEM values have no %s column (use the long form)." % c)
        self.n = int(pd.to_numeric(tem[ORD]).max()) + 1 if len(tem) else 0
        pts = _norm_keys(points)
        tv = _norm_keys(tem)
        if die is not None:
            lot, waf, xi, yi = str(die[0]), str(die[1]), int(die[2]), int(die[3])
            pts = pts.loc[(pts[LOTID] == lot) & (pts[WAFERID] == waf) & (pts[XINDEX] == xi) & (pts[YINDEX] == yi)]
            tv = tv.loc[(tv[LOTID] == lot) & (tv[WAFERID] == waf) & (tv[XINDEX] == xi) & (tv[YINDEX] == yi)]
        common = pts[DIE_KEYS].drop_duplicates().merge(tv[DIE_KEYS].drop_duplicates(), on=DIE_KEYS)
        self.dies = common.sort_values(DIE_KEYS, kind="mergesort").reset_index(drop=True)
        self.D = len(self.dies)
        self.dies["_d"] = np.arange(self.D, dtype=np.int64)
        self.grid = grid
        cells = grid.cells
        self.width = max(grid.n_cols, 1)
        codes = cells[ROW].to_numpy(dtype=np.int64) * self.width + cells[COL].to_numpy(dtype=np.int64)
        self.cell_index = {int(c): k for k, c in enumerate(codes)}
        self.K = len(codes)
        self.struct_names = {}
        if STRUCTURE in tem.columns and len(tem):
            s = tem[[ORD, STRUCTURE]].drop_duplicates(ORD)
            self.struct_names = dict(zip(s[ORD].astype(int).tolist(), s[STRUCTURE].astype(str).tolist()))
        D, K, n = self.D, self.K, self.n
        self.M = np.full((D, K), np.nan)
        self.T = np.full((D, n), np.nan)
        self.sem_die_mean = np.full(D, np.nan)
        self.n_points = np.zeros(D, dtype=np.int64)    # the finite SEM points of each die
        if D == 0:
            return
        p = pts.merge(self.dies, on=DIE_KEYS)
        val = p["value"].to_numpy(dtype=np.float64)
        d = p["_d"].to_numpy(dtype=np.int64)
        fin = np.isfinite(val)
        sums = np.bincount(d[fin], weights=val[fin], minlength=D)
        cnts = np.bincount(d[fin], minlength=D)
        with np.errstate(invalid="ignore", divide="ignore"):
            self.sem_die_mean = np.where(cnts > 0, sums / np.maximum(cnts, 1), np.nan)
        self.n_points = cnts
        r = p[ROW].to_numpy(dtype=np.int64)
        c = p[COL].to_numpy(dtype=np.int64)
        code = r * self.width + c
        k = pd.Series(code).map(self.cell_index).to_numpy(dtype=np.float64)
        ok = fin & (r >= 0) & (c >= 0) & np.isfinite(k)
        if ok.any() and K:
            flat = d[ok] * K + k[ok].astype(np.int64)
            s = np.bincount(flat, weights=val[ok], minlength=D * K)
            n_ = np.bincount(flat, minlength=D * K)
            with np.errstate(invalid="ignore", divide="ignore"):
                self.M = np.where(n_ > 0, s / np.maximum(n_, 1), np.nan).reshape(D, K)
        if n:
            t = tv.merge(self.dies, on=DIE_KEYS)
            o = pd.to_numeric(t[ORD]).to_numpy(dtype=np.int64)
            tval = t[TEM].to_numpy(dtype=np.float64)
            ok = np.isfinite(tval) & (o >= 0) & (o < n)
            flat = t["_d"].to_numpy(dtype=np.int64)[ok] * n + o[ok]
            s = np.bincount(flat, weights=tval[ok], minlength=D * n)
            n_ = np.bincount(flat, minlength=D * n)
            with np.errstate(invalid="ignore", divide="ignore"):
                self.T = np.where(n_ > 0, s / np.maximum(n_, 1), np.nan).reshape(D, n)

    def points_per_cell(self) -> float:
        """The median over the dies of a die's points over its occupied cells (1 when each point has its cell)."""
        occ = np.isfinite(self.M).sum(axis=1)
        ok = occ > 0
        if not ok.any():
            return 1.0
        return float(np.median(self.n_points[ok] / occ[ok]))

    def single_position(self) -> bool:
        """True when a die holds one occupied cell (median over the dies): nothing to search."""
        if self.D == 0 or self.K == 0:
            return True
        per_die = np.isfinite(self.M).sum(axis=1)
        return bool(np.median(per_die) <= 1)

    def series_matrix(self, cells: List[Tuple[int, int]]) -> np.ndarray:
        idx = [self.cell_index.get(r * self.width + c, -1) for r, c in cells]
        out = np.full((self.D, len(cells)), np.nan)
        for j, k in enumerate(idx):
            if k >= 0:
                out[:, j] = self.M[:, k]
        return out


def _norm_keys(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out[LOTID] = out[LOTID].astype(str)
    out[WAFERID] = out[WAFERID].astype(str)
    out[XINDEX] = pd.to_numeric(out[XINDEX]).astype(np.int64)
    out[YINDEX] = pd.to_numeric(out[YINDEX]).astype(np.int64)
    return out


# ----------------------------------------------------------------------------------------------- scoring

def _tiny(ss: float, scale: float) -> bool:
    return not (ss > 1e-20 * max(scale, 1e-300))


CHUNK_ELEMENTS = 1500000   # dies x offsets x structures gathered at once


def _score_offsets(T: np.ndarray, S: np.ndarray, offsets: np.ndarray, multi: bool, min_pairs: int,
                   shift_a: float, shift_b: float) -> Dict[str, np.ndarray]:
    """Score every offset of one (series, direction) for all dies at once.

    T: TEM, dies x n (NaN where missing), S: SEM series, dies x m, both already shifted by a global
    mean (shift_a, shift_b) so that sums of squares keep their precision. TEM element i pairs with SEM
    position i + offset. Returns arrays over the offsets (r2, r2_raw, slope, intercept, n_pairs,
    n_dies, sign) and per die (r2_die, n_die, sign_die; offsets x dies), all from the same six sums
    per die and offset: count, sum A, sum B, sum A2, sum B2, sum AB."""
    D, n = T.shape
    m = S.shape[1]
    Tv = np.isfinite(T).astype(np.float64)
    Tz = np.where(Tv > 0, T, 0.0)
    T2 = Tz * Tz
    # TEM-side factors stacked so that one batched matrix product gives several sums at once
    t_v = np.ascontiguousarray(np.stack([Tv, Tz, T2], axis=2))   # D x n x 3: cnt, a, aa (against Wv)
    t_z = np.ascontiguousarray(np.stack([Tv, Tz], axis=2))       # D x n x 2: b, ab (against Wz)
    t_1 = np.ascontiguousarray(Tv[:, :, None])                   # D x n x 1: bb (against W2)
    Sv = np.zeros((D, m + 2 * n))
    Sz = np.zeros((D, m + 2 * n))
    fin = np.isfinite(S)
    Sv[:, n:n + m] = fin
    Sz[:, n:n + m] = np.where(fin, S, 0.0)
    S2 = Sz * Sz
    O = len(offsets)
    sums = {k: np.zeros((O, D)) for k in ("cnt", "a", "b", "aa", "bb", "ab")}
    step = max(1, int(CHUNK_ELEMENTS // max(1, D * n)))
    ar = np.arange(n)
    # windows of the padded series as strided views (no copy): window w starts at position w
    L = Sv.shape[1]
    views = [as_strided(a, shape=(D, L - n + 1, n), strides=(a.strides[0], a.strides[1], a.strides[1]),
                        writeable=False) for a in (Sv, Sz, S2)]
    contiguous = bool(O) and bool(np.all(np.diff(offsets) == 1))
    for s0 in range(0, O, step):
        off = offsets[s0:s0 + step]
        if contiguous:
            w0 = int(off[0]) + n
            Wv, Wz, W2 = (vw[:, w0:w0 + len(off), :] for vw in views)   # D x chunk x n
        else:
            idx = (off[:, None] + n) + ar[None, :]      # chunk x n, into the padded series
            Wv, Wz, W2 = Sv[:, idx], Sz[:, idx], S2[:, idx]
        sl = slice(s0, s0 + len(off))
        v = np.matmul(Wv, t_v)                           # D x chunk x 3
        z = np.matmul(Wz, t_z)                           # D x chunk x 2
        q = np.matmul(W2, t_1)                           # D x chunk x 1
        sums["cnt"][sl] = v[:, :, 0].T
        sums["a"][sl] = v[:, :, 1].T
        sums["aa"][sl] = v[:, :, 2].T
        sums["b"][sl] = z[:, :, 0].T
        sums["ab"][sl] = z[:, :, 1].T
        sums["bb"][sl] = q[:, :, 0].T
    cnt, sa, sb, saa, sbb, sab = (sums[k] for k in ("cnt", "a", "b", "aa", "bb", "ab"))
    with np.errstate(invalid="ignore", divide="ignore"):
        inv = np.where(cnt > 0, 1.0 / np.where(cnt > 0, cnt, 1.0), 0.0)
        cxx = np.maximum(saa - sa * sa * inv, 0.0)
        cyy = np.maximum(sbb - sb * sb * inv, 0.0)
        cxy = sab - sa * sb * inv
        die_ok = (cnt >= max(min_pairs, 2)) & (cxx > 1e-12 * saa) & (cyy > 1e-12 * sbb)
        r2_die = np.where(die_ok, cxy * cxy / np.where(die_ok, cxx * cyy, 1.0), np.nan)
        # raw pooled (no centring)
        N = cnt.sum(axis=1)
        SA, SB, SAA, SBB, SAB = sa.sum(1), sb.sum(1), saa.sum(1), sbb.sum(1), sab.sum(1)
        invN = np.where(N > 0, 1.0 / np.where(N > 0, N, 1.0), 0.0)
        rxx = np.maximum(SAA - SA * SA * invN, 0.0)
        ryy = np.maximum(SBB - SB * SB * invN, 0.0)
        rxy = SAB - SA * SB * invN
        raw_ok = (N >= 2) & (rxx > 1e-12 * SAA) & (ryy > 1e-12 * SBB)
        r2_raw = np.where(raw_ok, rxy * rxy / np.where(raw_ok, rxx * ryy, 1.0), np.nan)
        # the ranking score: centred per die, dies with fewer than 2 pairs left out (several dies)
        use = (cnt >= (2 if multi else 1)).astype(np.float64)
        n_pairs = (cnt * use).sum(1)
        n_dies = use.sum(1)
        Sxx, Syy, Sxy = (cxx * use).sum(1), (cyy * use).sum(1), (cxy * use).sum(1)
        ua, ub = (saa * use).sum(1), (sbb * use).sum(1)
        x_ok = (n_pairs >= 2) & (Sxx > 1e-12 * ua)
        slope = np.where(x_ok, Sxy / np.where(x_ok, Sxx, 1.0), np.nan)
        inv_np = np.where(n_pairs > 0, 1.0 / np.where(n_pairs > 0, n_pairs, 1.0), np.nan)
        mean_a = (sa * use).sum(1) * inv_np + shift_a
        mean_b = (sb * use).sum(1) * inv_np + shift_b
        intercept = np.where(x_ok, mean_b - slope * mean_a, np.nan)
        ok = x_ok & (n_pairs >= max(min_pairs, 2)) & (Syy > 1e-12 * ub)
        r2 = np.where(ok, Sxy * Sxy / np.where(ok, Sxx * Syy, 1.0), np.nan)
    return {"r2": r2, "r2_raw": r2_raw, "slope": slope, "intercept": intercept,
            "n_pairs": n_pairs.astype(np.int64), "n_dies": n_dies.astype(np.int64), "sign": np.sign(Sxy),
            "r2_die": r2_die, "n_die": cnt.astype(np.int64), "sign_die": np.sign(cxy)}


def _offsets(n: int, m: int, allow_partial: bool) -> List[int]:
    if allow_partial:
        return list(range(-(n - 1), m))
    if n <= m:
        return list(range(0, m - n + 1))
    return list(range(m - n, 1))


def _static_key(spec: AlignmentSpec):
    return (0 if spec.axis == "row" else 1, spec.index, 1 if spec.reverse else 0, abs(spec.offset), spec.offset)


def _compare(a, b) -> int:
    """a and b are (r2, n_pairs, static position); best first."""
    if abs(a[0] - b[0]) > TIE:
        return -1 if a[0] > b[0] else 1
    if a[1] != b[1]:
        return -1 if a[1] > b[1] else 1
    return -1 if a[2] < b[2] else (1 if a[2] > b[2] else 0)


def _sign_ok(sign: float, slope_sign: int) -> bool:
    if slope_sign == 0:
        return True
    return (sign > 0) if slope_sign > 0 else (sign < 0)


def _empty_by_die() -> pd.DataFrame:
    return pd.DataFrame({LOTID: pd.Series([], dtype=object), WAFERID: pd.Series([], dtype=object),
                         XINDEX: pd.Series([], dtype=np.int64), YINDEX: pd.Series([], dtype=np.int64),
                         "axis": pd.Series([], dtype=object), "index": pd.Series([], dtype=np.int64),
                         "reverse": pd.Series([], dtype=bool), "offset": pd.Series([], dtype=np.int64),
                         "r2": pd.Series([], dtype=np.float64), "n_pairs": pd.Series([], dtype=np.int64),
                         "agrees": pd.Series([], dtype=bool), "r2_chance": pd.Series([], dtype=np.float64),
                         "determined": pd.Series([], dtype=bool)})


def _nofit_by_die(dies: pd.DataFrame) -> pd.DataFrame:
    """One row per die with no fit (axis "", index -1, r2 NaN, agrees False)."""
    k = len(dies)
    return pd.DataFrame({LOTID: dies[LOTID].to_numpy(), WAFERID: dies[WAFERID].to_numpy(),
                         XINDEX: dies[XINDEX].to_numpy(dtype=np.int64), YINDEX: dies[YINDEX].to_numpy(dtype=np.int64),
                         "axis": np.array([""] * k, dtype=object), "index": np.full(k, -1, dtype=np.int64),
                         "reverse": np.zeros(k, dtype=bool), "offset": np.zeros(k, dtype=np.int64),
                         "r2": np.full(k, np.nan), "n_pairs": np.zeros(k, dtype=np.int64),
                         "agrees": np.zeros(k, dtype=bool), "r2_chance": np.full(k, np.nan),
                         "determined": np.zeros(k, dtype=bool)}, columns=BY_DIE_COLUMNS)


def _pearson_r2(a: np.ndarray, b: np.ndarray, min_pairs: int):
    ok = np.isfinite(a) & np.isfinite(b)
    a, b = a[ok], b[ok]
    n = len(a)
    res = {"r2": np.nan, "slope": np.nan, "intercept": np.nan, "n": n}
    if n < 2:
        return res
    da, db = a - a.mean(), b - b.mean()
    sxx, syy, sxy = float((da * da).sum()), float((db * db).sum()), float((da * db).sum())
    if _tiny(sxx, float((a * a).sum())):
        return res
    res["slope"] = sxy / sxx
    res["intercept"] = float(b.mean() - res["slope"] * a.mean())
    if n >= max(min_pairs, 2) and not _tiny(syy, float((b * b).sum())):
        res["r2"] = sxy * sxy / (sxx * syy)
    return res


# ------------------------------------------------------------------------------------------ chance level

def chance_r2(n_pairs, n_dies, n_candidates: int) -> np.ndarray:
    """The R2 the best of `n_candidates` wrong candidates reaches by luck (contracts 1.5, Chance level).

    Under no relation the centred squared correlation follows Beta(1/2, (dof - 1) / 2) with
    dof = n_pairs - n_dies (n_pairs - 1 for one die); the level is its quantile at 1 - 0.05 / n_candidates,
    1.0 when dof < 2. An approximation (neighbouring positions are not independent): a guide, not a test."""
    from scipy.stats import beta  # lazy: importing semlab.data stays light
    n_pairs = np.atleast_1d(np.asarray(n_pairs, dtype=np.float64))
    n_dies = np.broadcast_to(np.atleast_1d(np.asarray(n_dies, dtype=np.float64)), n_pairs.shape)
    dof = np.where(n_dies > 1, n_pairs - n_dies, n_pairs - 1)
    q = 1.0 - CHANCE_ALPHA / max(int(n_candidates), 1)
    out = np.ones(n_pairs.shape, dtype=np.float64)
    ok = dof >= 2
    if ok.any():
        out[ok] = beta.ppf(q, 0.5, (dof[ok] - 1.0) / 2.0)
    return out


# ------------------------------------------------------------------------------------------------ search

def _points_in_scope(points: pd.DataFrame, where, what: str) -> pd.DataFrame:
    """D-48: the points a search or its pairs read under `where`. None: the points as given (as before). A condition
    ({} for every row): points holding every column it names are filtered by it (`rows.filter_rows`); points that
    say the condition they were made under (`rows.WHERE_ATTR`: `CollectionFacts.feature_grid` / `group_points`
    under facts built with one) must say this one, else AlignmentError naming both; points that say none are
    taken as made from the rows of a read under it."""
    if where is None:
        return points
    from .errors import AlignmentConditionError
    from .rows import carried_where, filter_rows, rows_words, where_of, where_sets
    sets = where_sets(where)
    got = carried_where(points)
    if got is not None and where_of(got) != where_of(sets):
        # W6-data-where-tidy: points of every row's facts ([]) under a condition too (an AlignmentError and a
        # ValueError, naming both conditions)
        raise AlignmentConditionError("%s: the points were made on %s, not on %s: make them again under the "
                                      "condition at hand." % (what, rows_words(got), rows_words(sets)))
    if sets and got is None and all(c in points.columns for c in sets):
        return filter_rows(points, sets)
    return points


def check_only(only) -> Optional[Tuple[str, Optional[int]]]:
    """`only` of search_alignment as (axis, index) with index an int or None (D-43: every series of the axis);
    AlignmentError for anything else. None stays None (Auto)."""
    if only is None:
        return None
    try:
        axis, index = only
        axis = str(axis)
        index = None if index is None else int(index)
    except (TypeError, ValueError):
        raise AlignmentError("only must be ('row', r), ('col', c), ('row', None) or ('col', None), not %r." % (only,))
    if axis not in ("row", "col"):
        raise AlignmentError("Axis must be 'row' or 'col', not %r." % (axis,))
    return axis, index


def search_alignment(points: pd.DataFrame, tem: pd.DataFrame, grid: PositionGrid, feature: str = "",
                     min_pairs: int = 3, allow_partial: bool = False,
                     die: Optional[Tuple[str, str, int, int]] = None,
                     slope_sign: int = 0,
                     only: Optional[Tuple[str, Optional[int]]] = None,
                     where: Optional[Mapping[str, Sequence[str]]] = None) -> AlignmentResult:
    check_one_carearea(points, [feature] if feature else [], "The alignment search")  # D-27
    points = _points_in_scope(points, where, "The alignment search")                   # D-48
    if slope_sign not in (-1, 0, 1):
        raise AlignmentError("slope_sign must be -1, 0 or +1.")
    only = check_only(only)
    if only is not None and only[1] is not None:
        grid.series_cells(only[0], only[1])  # raises AlignmentError for a series the grid does not have
    min_pairs = max(int(min_pairs), 1)
    prep = _Prepared(points, tem, grid, die)
    D, n = prep.D, prep.n
    messages = []

    result_n = [0]

    def result(cands, by_die):
        return AlignmentResult(feature=feature, candidates=cands, best=cands[0] if cands else None,
                               by_die=by_die, grid=grid, n_dies_with_tem=D,
                               n_candidates=max(result_n[0], len(cands)), messages=messages)

    if n == 0:
        messages.append("The TEM dataset has no value.")
        return result([], _empty_by_die())
    if D == 0:
        messages.append("No die has both SEM points of %s and TEM values." % (feature or "this feature"))
        return result([], _empty_by_die())
    layouts = getattr(points, "attrs", {}).get(LAYOUTS_ATTR)
    if layouts:
        # W6-data-sample: the collection's csv read different grids; their stack's grid is none of them
        messages.append(str(layouts))
        return result([], _empty_by_die())

    if n == 1 or prep.K == 1 or prep.single_position():
        return _search_per_die_value(prep, feature, min_pairs, slope_sign, messages, result)

    pile = prep.points_per_cell()
    if pile >= PILE_UP_SEARCH:
        # W6-data-sample: points given without their collection's facts; the grid merges a die's positions
        messages.append("The position grid puts %.0f points of a die in one cell (median over the dies with TEM): "
                        "it merges positions, so its rows and columns are not the ones measured. If the csv do "
                        "not share one layout, align each layout in a collection of its own; else set the "
                        "tolerance." % pile)

    series = grid.all_series(2)
    multi = D > 1
    min_overlap = max(min_pairs, MIN_OVERLAP)
    if only is not None and only[1] is None:
        # D-43: every series of one axis, none of the other
        series = [t for t in series if t[0] == only[0]]
        if not any(len(t[2]) >= min_overlap for t in series):
            messages.append("Rows only: no row of the position grid has %d or more positions to align to."
                            % min_overlap if only[0] == "row" else
                            "Columns only: no column of the position grid has %d or more positions to align to."
                            % min_overlap)
            return result([], _empty_by_die())
    elif only is not None:
        series = [t for t in series if (t[0], t[1]) == only]
    if not series:
        messages.append("No row or column of the position grid has two or more positions to align to.")
        return result([], _empty_by_die())

    T = prep.T
    shift_a = float(np.nanmean(T)) if np.isfinite(T).any() else 0.0
    finite_m = np.isfinite(prep.M)
    shift_b = float(prep.M[finite_m].mean()) if finite_m.any() else 0.0
    Tsh = T - shift_a
    blocks = []  # per (series, direction): spec arrays and scores
    for axis, index, cells in series:
        S = prep.series_matrix(cells) - shift_b
        m = len(cells)
        offs = np.asarray(_offsets(n, m, allow_partial), dtype=np.int64)
        overlap = np.minimum(n, m - offs) - np.maximum(0, -offs)
        offs = offs[overlap >= min_overlap]
        if len(offs) == 0:
            continue
        for reverse in (False, True):
            st = _score_offsets(Tsh[:, ::-1] if reverse else Tsh, S, offs, multi, min_pairs, shift_a, shift_b)
            st["axis"] = np.full(len(offs), 0 if axis == "row" else 1, dtype=np.int64)
            st["index"] = np.full(len(offs), int(index), dtype=np.int64)
            st["reverse"] = np.full(len(offs), 1 if reverse else 0, dtype=np.int64)
            st["offset"] = offs
            st["m"] = np.full(len(offs), m, dtype=np.int64)
            blocks.append(st)
    if not blocks:
        messages.append("No alignment reaches %d pairs: no row or column of the position grid overlaps the "
                        "TEM series by %d or more positions." % (min_pairs, min_overlap))
        return result([], _nofit_by_die(prep.dies))
    cat = {k: np.concatenate([b_[k] for b_ in blocks], axis=0) for k in blocks[0]}
    # static order: axis (row first), index, forward first, |offset|, offset
    order = np.lexsort((cat["offset"], np.abs(cat["offset"]), cat["reverse"], cat["index"], cat["axis"]))
    cat = {k: v[order] for k, v in cat.items()}
    n_scored = len(order)
    result_n[0] = n_scored

    coords_of = {}  # (axis, index) -> the series' die-relative coordinates, for the anchors (E-140)
    by_series = {(a, i): cells for a, i, cells in series}

    has_origin = grid.has_origin

    def spec_at(j):
        axis = "row" if cat["axis"][j] == 0 else "col"
        index, offset = int(cat["index"][j]), int(cat["offset"][j])
        anchor = None
        if has_origin:
            key = (axis, index)
            if key not in coords_of:
                coords_of[key] = _coords_from_cells(grid, axis, index, by_series[key])
            anchor = _anchor_at(coords_of[key], offset)
        return AlignmentSpec("series", axis, index, bool(cat["reverse"][j]), offset, anchor)

    sign_ok = np.ones(n_scored, dtype=bool) if slope_sign == 0 else (cat["sign"] * slope_sign > 0)
    listed_idx = np.flatnonzero(np.isfinite(cat["r2"]) & sign_ok)
    # rank: r2 descending, ties within 1e-9 by n_pairs descending, then the static order
    keys = [(float(cat["r2"][j]), int(cat["n_pairs"][j]), int(j)) for j in listed_idx]
    keys.sort(key=functools.cmp_to_key(_compare))
    order_j = np.array([j for _, _, j in keys], dtype=np.int64)
    chance = chance_r2(cat["n_pairs"][order_j], cat["n_dies"][order_j], n_scored) if len(order_j) else []
    cands = [Candidate(spec=spec_at(j), r2=r2, r2_raw=float(cat["r2_raw"][j]), n_pairs=npairs,
                       n_dies=int(cat["n_dies"][j]), slope=float(cat["slope"][j]),
                       intercept=float(cat["intercept"][j]), series_length=int(cat["m"][j]),
                       tem_length=int(n), r2_chance=float(chance[k]))
             for k, (r2, npairs, j) in enumerate(keys)]
    best = cands[0] if cands else None
    best_j = keys[0][2] if keys else -1

    # each die's own best, from the same per-die sums: candidates x dies
    R = cat["r2_die"]
    P = cat["n_die"]
    if slope_sign != 0:
        R = np.where(cat["sign_die"] * slope_sign > 0, R, np.nan)
    fin = np.isfinite(R)
    Rm = np.where(fin, R, -np.inf)
    mx = Rm.max(axis=0)
    tie = fin & (Rm >= mx[None, :] - TIE)
    pick = np.argmax(np.where(tie, P, -1), axis=0)          # most pairs, then the first in static order
    has = fin.any(axis=0)
    dies_df = prep.dies
    by_die = pd.DataFrame({
        LOTID: dies_df[LOTID].to_numpy(), WAFERID: dies_df[WAFERID].to_numpy(),
        XINDEX: dies_df[XINDEX].to_numpy(dtype=np.int64), YINDEX: dies_df[YINDEX].to_numpy(dtype=np.int64),
        "axis": np.where(has, np.where(cat["axis"][pick] == 0, "row", "col"), ""),
        "index": np.where(has, cat["index"][pick], -1).astype(np.int64),
        "reverse": np.where(has, cat["reverse"][pick] == 1, False),
        "offset": np.where(has, cat["offset"][pick], 0).astype(np.int64),
        "r2": np.where(has, R[pick, np.arange(D)], np.nan),
        "n_pairs": np.where(has, P[pick, np.arange(D)], P.max(axis=0) if len(P) else 0).astype(np.int64),
        "agrees": has & (pick == best_j)}, columns=BY_DIE_COLUMNS[:-2])
    by_die["axis"] = by_die["axis"].astype(object)
    # each die's own best comes from one die's search over the same candidates: dof = its pairs - 1
    die_chance = chance_r2(by_die["n_pairs"].to_numpy(), 1, n_scored)
    by_die["r2_chance"] = np.where(has, die_chance, np.nan)
    by_die["determined"] = has & (by_die["r2"].to_numpy() >= np.where(has, die_chance, np.inf))

    # messages
    if best is None:
        messages.append("No alignment reaches %d pairs with a usable spread on both sides%s."
                        % (min_pairs, " and the chosen slope sign" if slope_sign else ""))
    else:
        if best.n_pairs < 5:
            messages.append("R2 from %d pairs can be high by chance." % best.n_pairs)
        if best.n_pairs < FEW_PAIRS and n_scored > MANY_CANDIDATES:
            messages.append("The best of %d candidates rests on %d pairs: with this many tries a high R2 "
                            "from so few pairs is likely by chance." % (n_scored, best.n_pairs))
        if len(cands) > 1 and cands[0].r2 - cands[1].r2 < CLOSE:
            messages.append("The two best alignments score within %.2f: %s (R2 %.3f) and %s (R2 %.3f)."
                            % (CLOSE, cands[0].spec.label(), cands[0].r2, cands[1].spec.label(), cands[1].r2))
        same = [c for c in cands if c.spec.axis == best.spec.axis and c.spec.index == best.spec.index]
        fwd = [c for c in same if not c.spec.reverse]
        rev = [c for c in same if c.spec.reverse]
        if fwd and rev and abs(fwd[0].r2 - rev[0].r2) < CLOSE:
            messages.append("Forward (R2 %.3f) and reversed (R2 %.3f) score alike on %s: the direction cannot "
                            "be told from this feature. Set the slope sign if you know whether it rises with TEM."
                            % (fwd[0].r2, rev[0].r2, "row %d" % best.spec.index if best.spec.axis == "row"
                               else "column %d" % best.spec.index))
        if best.r2 < best.r2_chance:
            messages.append("The best alignment (R2 %.2f) is not above what chance gives for %d candidates "
                            "and %d pairs (%.2f)." % (best.r2, n_scored, best.n_pairs, best.r2_chance))
        # an undetermined die (own best under its chance level) is not counted as disagreeing
        determined = by_die["determined"].to_numpy(dtype=bool)
        n_dis = int((determined & ~by_die["agrees"].to_numpy(dtype=bool)).sum())
        if D > 1 and n_dis * 4 > D:
            messages.append("%d of %d dies prefer a different alignment on their own." % (n_dis, D))
        n_und = int((by_die["r2"].notna().to_numpy() & ~determined).sum())
        if D > 1 and n_und:
            messages.append("%d of %d dies are undetermined: their own best is not above the chance level "
                            "for their pairs." % (n_und, D))
    n_unfit = int(by_die["r2"].isna().sum())
    if n_unfit and D > 1:
        messages.append("%d of %d dies have fewer than %d usable pairs on their own." % (n_unfit, D, min_pairs))
    return result(cands, by_die)


def _row_mean(a: np.ndarray) -> np.ndarray:
    """Mean of each row over its finite values, NaN for a row without one (no warning)."""
    if a.shape[1] == 0:
        return np.full(a.shape[0], np.nan)
    ok = np.isfinite(a)
    c = ok.sum(axis=1)
    s = np.where(ok, a, 0.0).sum(axis=1)
    return np.where(c > 0, s / np.maximum(c, 1), np.nan)


def _search_per_die_value(prep, feature, min_pairs, slope_sign, messages, result):
    tem_mean = _row_mean(prep.T)
    sem_mean = prep.sem_die_mean
    st = _pearson_r2(tem_mean, sem_mean, min_pairs)
    spec = AlignmentSpec(kind="die")
    cands = []
    if np.isfinite(st["r2"]) and _sign_ok(np.sign(st["slope"]), slope_sign):
        cands = [Candidate(spec=spec, r2=float(st["r2"]), r2_raw=float(st["r2"]), n_pairs=int(st["n"]),
                           n_dies=int(st["n"]), slope=float(st["slope"]), intercept=float(st["intercept"]),
                           series_length=int(prep.K), tem_length=int(prep.n),
                           r2_chance=float(chance_r2(int(st["n"]), 1, 1)[0]))]
    both = np.isfinite(tem_mean) & np.isfinite(sem_mean)
    rows = []
    for d in range(prep.D):
        key = prep.dies.iloc[d]
        # one value per die: a die has no fit of its own, so no chance level and not determined
        rows.append((key[LOTID], key[WAFERID], int(key[XINDEX]), int(key[YINDEX]), "", -1, False, 0, np.nan,
                     int(both[d]), bool(cands and both[d]), np.nan, False))
    by_die = pd.DataFrame(rows, columns=BY_DIE_COLUMNS).astype(
        {"index": np.int64, "offset": np.int64, "n_pairs": np.int64, "reverse": bool, "agrees": bool,
         "r2": np.float64, "r2_chance": np.float64, "determined": bool})
    messages.append("One value per die: each die's TEM mean is paired with its mean %s." % (feature or "feature value"))
    if not cands:
        messages.append("No fit: %d die(s) with both values, %d needed, with a spread on both sides%s."
                        % (int(both.sum()), min_pairs, " and the chosen slope sign" if slope_sign else ""))
    elif cands[0].n_pairs < 5:
        messages.append("R2 from %d pairs can be high by chance." % cands[0].n_pairs)
    return result(cands, by_die)


# ------------------------------------------------------------------------------------------------- pairs

def _empty_pairs() -> pd.DataFrame:
    return pd.DataFrame({LOTID: pd.Series([], dtype=object), WAFERID: pd.Series([], dtype=object),
                         XINDEX: pd.Series([], dtype=np.int64), YINDEX: pd.Series([], dtype=np.int64),
                         STRUCTURE: pd.Series([], dtype=object), ORD: pd.Series([], dtype=np.int64),
                         ROW: pd.Series([], dtype=np.int64), COL: pd.Series([], dtype=np.int64),
                         XLOCAL: pd.Series([], dtype=np.float64), YLOCAL: pd.Series([], dtype=np.float64),
                         TEM: pd.Series([], dtype=np.float64), "SEM": pd.Series([], dtype=np.float64)})


def spec_positions(spec: AlignmentSpec, n: int, m: int) -> np.ndarray:
    """For each ORD j in 0..n-1 the SEM series position it pairs with, -1 when it falls outside."""
    j = np.arange(n)
    i = (n - 1 - j) if spec.reverse else j
    p = i + int(spec.offset)
    return np.where((p >= 0) & (p < m), p, -1)


def alignment_pairs(points: pd.DataFrame, tem: pd.DataFrame, grid: PositionGrid, spec: AlignmentSpec,
                    die: Optional[Tuple[str, str, int, int]] = None,
                    where: Optional[Mapping[str, Sequence[str]]] = None) -> pd.DataFrame:
    points = _points_in_scope(points, where, "alignment_pairs")                        # D-48
    if spec.kind not in ("series", "die"):
        raise AlignmentError("Unknown alignment kind %r." % (spec.kind,))
    spec = resolve_spec(spec, grid)  # E-140: a stored spec names its structures on this grid
    prep = _Prepared(points, tem, grid, die)
    D, n = prep.D, prep.n
    if D == 0 or n == 0:
        return _empty_pairs()
    keys = prep.dies
    if spec.kind == "die":
        tm = _row_mean(prep.T)
        sm = prep.sem_die_mean
        ok = np.isfinite(tm) & np.isfinite(sm)
        out = pd.DataFrame({LOTID: keys[LOTID].to_numpy()[ok], WAFERID: keys[WAFERID].to_numpy()[ok],
                            XINDEX: keys[XINDEX].to_numpy()[ok], YINDEX: keys[YINDEX].to_numpy()[ok],
                            STRUCTURE: "", ORD: -1, ROW: -1, COL: -1, XLOCAL: np.nan, YLOCAL: np.nan,
                            TEM: tm[ok], "SEM": sm[ok]}, columns=PAIR_COLUMNS)
        return out.astype({ORD: np.int64, ROW: np.int64, COL: np.int64}).reset_index(drop=True)
    cells = grid.series_cells(spec.axis, spec.index)
    m = len(cells)
    pos = spec_positions(spec, n, m)
    S = prep.series_matrix(cells)
    d_idx, j_idx = np.meshgrid(np.arange(D), np.arange(n), indexing="ij")
    d_idx, j_idx = d_idx.ravel(), j_idx.ravel()
    p = pos[j_idx]
    inside = p >= 0
    tv = prep.T[d_idx, j_idx]
    sv = np.full(len(tv), np.nan)
    sv[inside] = S[d_idx[inside], p[inside]]
    ok = inside & np.isfinite(tv) & np.isfinite(sv)
    d_idx, j_idx, p = d_idx[ok], j_idx[ok], p[ok]
    rows = np.array([cells[k][0] for k in p], dtype=np.int64) if len(p) else np.zeros(0, dtype=np.int64)
    cols = np.array([cells[k][1] for k in p], dtype=np.int64) if len(p) else np.zeros(0, dtype=np.int64)
    out = pd.DataFrame({
        LOTID: keys[LOTID].to_numpy()[d_idx], WAFERID: keys[WAFERID].to_numpy()[d_idx],
        XINDEX: keys[XINDEX].to_numpy()[d_idx].astype(np.int64),
        YINDEX: keys[YINDEX].to_numpy()[d_idx].astype(np.int64),
        STRUCTURE: [prep.struct_names.get(int(j), "T%d" % (int(j) + 1)) for j in j_idx],
        ORD: j_idx.astype(np.int64), ROW: rows, COL: cols,
        XLOCAL: grid.col_centers[cols] if len(cols) else np.zeros(0),
        YLOCAL: grid.row_centers[rows] if len(rows) else np.zeros(0),
        TEM: tv[ok], "SEM": sv[ok]}, columns=PAIR_COLUMNS)
    if len(out) == 0:
        return _empty_pairs()
    return out.reset_index(drop=True)


# ------------------------------------------------------------------------------- the project's alignment

SIMILAR_SHARE = 0.5


@dataclass
class ResolvedAlignment:
    spec: AlignmentSpec
    origin: str        # 'pair' (this csv and TEM dataset) | 'project' | 'project-similar'
    group_key: str     # the key of the stored alignment it came from


def resolve_alignments(groups: Sequence[LocationGroup],
                       project: Dict[str, Tuple[AlignmentSpec, List[str]]],
                       pair: Dict[str, AlignmentSpec]) -> Dict[str, ResolvedAlignment]:
    """The alignment of each location group of the csv at hand (contracts 1.5, The project's alignment).

    The pair's own alignment wins; else the project's under the same group key ('project'); else the
    project's whose stored feature list shares the most features with the group, intersection over
    union at least 0.5 ('project-similar'; a tie takes the smaller key). A group with none is absent."""
    project = project or {}
    pair = pair or {}
    out = {}
    for g in groups:
        if g.key in pair:
            out[g.key] = ResolvedAlignment(spec=pair[g.key], origin="pair", group_key=g.key)
            continue
        if g.key in project:
            out[g.key] = ResolvedAlignment(spec=project[g.key][0], origin="project", group_key=g.key)
            continue
        mine = set(g.features)
        best = None  # (share, key)
        for key in sorted(project):
            feats = set(project[key][1] or [])
            union = mine | feats
            share = len(mine & feats) / float(len(union)) if union else 0.0
            if share >= SIMILAR_SHARE and (best is None or share > best[0] + 1e-12):
                best = (share, key)
        if best is not None:
            out[g.key] = ResolvedAlignment(spec=project[best[1]][0], origin="project-similar", group_key=best[1])
    return out


# ------------------------------------------------------------------------------------ the main feature

SUGGEST_COLUMNS = ["feature", "group", "r2", "r2_chance", "margin", "spec", "n_dies", "n_pairs", "kind",
                   "level", "layout"]
ONE_CELL = 1e18  # a tolerance that puts every point of a site-average group in one cell


def suggest_main_feature(df: pd.DataFrame, features: Sequence[str], tem: pd.DataFrame, top: Optional[int] = 5,
                         cancel=None, progress=None, facts=None,
                         only: Optional[Tuple[str, Optional[int]]] = None,
                         where: Optional[Mapping[str, Sequence[str]]] = None) -> pd.DataFrame:
    """The features of one care area ranked as the main feature of a TEM dataset (decision D-32).

    Runs `search_alignment` once per feature (each group's grid is built once) and ranks by the margin of
    the best candidate over its chance level (`r2 - r2_chance`), not by R2 alone; a feature without a
    candidate comes last with NaN. A site-average group (layout 'site': one point per site) is scored as
    kind 'die', one value per die against the die's TEM mean, its points taken as one cell whatever the
    number of sites; `level` 'DIE' marks it: it can be a main feature only at the DIE level.
    Columns SUGGEST_COLUMNS; `top` rows (None: all).

    `facts` (W3-data-align-facts): the collection's facts (`Workspace.collection_facts`); `df` is then any rows
    of that collection holding every row of the dies with TEM (a `dies=` load will do). The features with a
    value, the groups, XLOCAL / YLOCAL and every grid come from the facts (the whole collection), the values from
    `df`: the result equals the one on every row when `features` is the facts' feature list (`facts.filled`,
    what the Alignment tab passes); another list keeps the collection's groups, restricted to it.

    `only` (D-43): as search_alignment's, passed to every search (`Workspace.alignment_series` is the stored
    choice); a fixed series a group's grid lacks gives its features no candidate.

    `where` (D-48): the rows the condition keeps (`rows.filter_rows`; None: `df` as given), before anything is
    computed: the features with a value, the groups and every grid are those of the kept rows; `facts` then
    those of `Workspace.collection_facts(..., where=)`: facts of another condition (every row's included) raise
    ConditionError, a ValueError (W6-data-where-tidy)."""
    check_one_carearea(df, features, "suggest_main_feature")  # D-27
    from .rows import rows_in_scope
    df = rows_in_scope(df, where, facts, "suggest_main_feature")
    only = check_only(only)
    report = ProgressThrottle(progress)
    if facts is not None:
        filled = set(facts.filled)
        feats = [f for f in features if f in df.columns and f in filled]
        sem = facts.local(df) if len(df) else df
        groups = facts.groups_for(feats) if len(sem) and feats else []
    else:
        feats = features_in_carearea(df, [f for f in features if f in df.columns])
        sem = df
        if len(sem) and (XLOCAL not in sem.columns or YLOCAL not in sem.columns):
            sem, _ = add_local_coords(sem)
        groups = location_groups(sem, feats) if len(sem) and feats else []
    rows = []
    done, total = 0, max(sum(len(g.features) for g in groups), 1)
    report(0.0, "Scoring %d feature(s)" % total, force=True)
    for g in groups:
        check_cancel(cancel)
        mask = sem[list(g.features)].notna().any(axis=1).to_numpy()
        wcols = [c for c in (WAFERXREL, WAFERYREL) if c in sem.columns]  # the grid's origin (E-140)
        base = sem.loc[mask, DIE_KEYS + wcols + [XLOCAL, YLOCAL] + list(g.features)]
        if facts is not None:
            pts, grid = facts.group_points(base, g.key, site=g.layout == "site")
        elif g.layout == "site":
            pts, grid = position_grid(base, ONE_CELL, ONE_CELL)
        else:
            pts, grid = position_grid(base)
        for f in g.features:
            check_cancel(cancel)
            p = pts.loc[pts[f].notna(), DIE_KEYS + [ROW, COL]].copy()
            p["value"] = pts.loc[pts[f].notna(), f].to_numpy(dtype=np.float64)
            try:
                res = search_alignment(p, tem, grid, feature=f, only=only)
            except AlignmentError:
                if only is None or only[1] is None:
                    raise
                # D-43: a fixed series this group's grid does not have gives the feature no candidate
                res = AlignmentResult(feature=f, candidates=[], best=None, by_die=_empty_by_die(), grid=grid,
                                      n_dies_with_tem=0, n_candidates=0, messages=[])
            b = res.best
            if b is None:
                rows.append((f, g.name, np.nan, np.nan, np.nan, None, int(res.n_dies_with_tem), 0, "", "",
                             g.layout))
            else:
                rows.append((f, g.name, float(b.r2), float(b.r2_chance), float(b.r2 - b.r2_chance), b.spec,
                             int(b.n_dies), int(b.n_pairs), b.spec.kind, "DIE" if b.spec.kind == "die" else "STR",
                             g.layout))
            done += 1
            report(done / float(total), "Scored %s (%d of %d)" % (f, done, total))
    report(1.0, "Scored %d feature(s)" % done, force=True)
    if not rows:
        out = pd.DataFrame({c: pd.Series([], dtype=object) for c in SUGGEST_COLUMNS})
        for c in ("r2", "r2_chance", "margin"):
            out[c] = out[c].astype(np.float64)
        return out
    out = pd.DataFrame.from_records(rows, columns=SUGGEST_COLUMNS)
    key = out["margin"].to_numpy(dtype=np.float64)
    order = np.lexsort((np.arange(len(out)), -np.where(np.isfinite(key), key, -np.inf)))
    out = out.iloc[order].reset_index(drop=True)
    if top is not None:
        out = out.head(int(top)).reset_index(drop=True)
    return out
