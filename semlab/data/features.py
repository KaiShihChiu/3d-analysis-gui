"""Care areas, location groups, die-local coordinates and the position grid (contracts 1.3)."""
import hashlib
from dataclasses import dataclass, field
from typing import List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from .errors import AlignmentError, DataError
from .schema import (CAREAREA, COL, DIE_KEYS, LOTID, MOVE_FEATURES, ROW, SITE, SOURCE, SOURCEID, SRCROW, WAFERID,
                     WAFERXREL, WAFERYREL, XINDEX, XLOCAL, YINDEX, YLOCAL, is_position_feature, map_text,
                     normalize_carearea, sort_careareas)

AGG_HOWS = ("mean", "median", "std", "min", "max", "count")


# ----------------------------------------------------------------------------------------------- care areas

def expand_careareas(df: pd.DataFrame, features: Sequence[str], mode: str = "filter",
                     carearea: Optional[str] = None) -> Tuple[pd.DataFrame, List[str]]:
    features = list(features)
    if mode == "ignore":
        return df, features
    if CAREAREA in df.columns:
        areas_col = map_text(df[CAREAREA], normalize_carearea)  # D-29: '1.0' and '1' are one care area
    else:
        areas_col = pd.Series([""] * len(df), index=df.index)
    areas = sort_careareas(areas_col.unique().tolist())
    if mode == "filter":
        if carearea is None:
            if len(areas) > 1:
                raise DataError("The data has %d care areas (%s): pick one." % (len(areas), ", ".join(areas)))
            if not areas:
                return df.iloc[0:0].copy(), features
            carearea = areas[0]
        out = df.loc[(areas_col == normalize_carearea(carearea)).to_numpy()].reset_index(drop=True)
        return out, features
    if mode == "pivot":
        if len(areas) <= 1:
            return df, features
        out = df.drop(columns=[f for f in features if f in df.columns])
        names = []
        new_cols = {}
        for f in features:
            if f not in df.columns:
                continue
            vals = df[f].to_numpy(dtype=np.float64)
            for a in areas:
                name = "%s@%s" % (f, a)
                new_cols[name] = np.where((areas_col == a).to_numpy(), vals, np.nan)
                names.append(name)
        out = pd.concat([out, pd.DataFrame(new_cols, index=df.index)], axis=1)
        return out, names
    raise DataError("Unknown care area mode %r (filter, pivot or ignore)." % (mode,))


def check_one_carearea(df: Optional[pd.DataFrame], features: Sequence[str] = (), what: str = "This step") -> None:
    """Decision D-27: alignment and training take one care area (one landing energy) at a time. Raises
    DataError naming the care areas when `df` holds more than one distinct CAREAREA, and for pivoted
    feature names (`<feature>@<carearea>`, `expand_careareas(mode="pivot")`)."""
    if df is not None and CAREAREA in df.columns and len(df):
        areas = sort_careareas(normalize_carearea(a) for a in df[CAREAREA].unique().tolist())
        if len(areas) > 1:
            raise DataError("%s takes one care area at a time (each is another landing energy, measuring other "
                            "positions); the data has %d: %s. Filter it first (expand_careareas, mode 'filter')."
                            % (what, len(areas), ", ".join(a if a else "(none)" for a in areas)))
    pivoted = [str(f) for f in features if "@" in str(f)]
    if pivoted:
        raise DataError("%s takes one care area at a time: %s %s a pivoted care-area name (%s); use the filtered "
                        "frame and its feature names." % (what, ", ".join(pivoted[:5]),
                                                          "is" if len(pivoted) == 1 else "are",
                                                          "<feature>@<care area>"))


# ------------------------------------------------------------------------------------------- 1-D clustering

def auto_tol(values: np.ndarray) -> float:
    v = np.asarray(values, dtype=np.float64)
    v = v[np.isfinite(v)]
    if len(v) == 0:
        return 1e-9
    return max(0.02 * float(v.max() - v.min()), 1e-9)


SPLIT_RATIO = 4.0         # neighbouring gaps this far apart separate jitter from spacing
WEAK_SPLIT_RATIO = 2.0    # ... or this far, when the medians of the two kinds differ by MEDIAN_RATIO
MEDIAN_RATIO = 16.0
FLAT_SHARE = 0.02
# W6-data-sample: the gap rule's version, named in the facts files' keys with the constants above. 2: a split whose
# medians differ MEDIAN_RATIO times is also accepted under WEAK_SPLIT_RATIO when its clusters are positions (no die,
# in one care area, has more points in one cluster than its points over the clusters, rounded up). The line of 600
# at 0.015 with jitter 0.005 on one wafer of 25 dies in one care area: the boundary ratio is 1.18 to 1.83 (p1, p99
# over 200 seeds), the medians 20 times apart, the clusters positions in every seed.
GAP_RULE = 2


def _span(v: np.ndarray) -> float:
    v = v[np.isfinite(v)]
    return float(v.max() - v.min()) if len(v) else 0.0


def die_codes(df: pd.DataFrame) -> Optional[Tuple[np.ndarray, int]]:
    """(one integer per row naming its die and care area, number of dies), or None when the frame has
    no die columns. A die measured in two care areas holds each position twice; one (die, care area)
    holds it once, which is what bounds the number of clusters."""
    keys = [k for k in DIE_KEYS if k in df.columns]
    if XINDEX not in keys or YINDEX not in keys or len(df) == 0:
        return None
    codes = df.groupby(keys, sort=False, observed=True).ngroup().to_numpy(dtype=np.int64)
    n_dies = int(codes.max()) + 1   # ngroup numbers the groups 0..n-1
    if CAREAREA in df.columns:
        codes = df.groupby(keys + [CAREAREA], sort=False, observed=True).ngroup().to_numpy(dtype=np.int64)
    return codes, n_dies


def gap_tolerance(values: np.ndarray, other_span: float = 0.0,
                  dies: Optional[Tuple[np.ndarray, int]] = None) -> float:
    """The automatic clustering tolerance of one axis, decided from the gaps (contracts 1.3).

    1. Flat axis: span under 2 % of the larger of the two spans (or under 1e-9): one cluster.
    2. Gap split: sort the gaps between consecutive distinct values; at the largest ratio between two
       neighbouring sorted gaps, split when the ratio is at least 4 (or at least 2 when the median gap
       above is 16 times the median gap below); the tolerance is the geometric mean of the two gaps.
       A split may not make more clusters than one die (in one care area) has points, when the dies are
       known (`dies` is the pair die_codes returns): that keeps
       the tiny gaps between near-equal jitter values from passing for a jitter/spacing boundary.
       Under the ratio 2 (GAP_RULE 2), with die keys of at least two dies: the split is accepted when the medians
       differ 16 times and its clusters are positions (no die, in one care area, has more points in one cluster
       than its points over the clusters, rounded up): one wafer of the 600-line in one care area.
    3. No split: values that repeat exactly, or a single die, mean the gaps are spacings: half the
       smallest gap. Otherwise one cluster.
    The value returned for one cluster is the span itself (no gap exceeds it)."""
    v = np.asarray(values, dtype=np.float64)
    fin = np.isfinite(v)
    v = v[fin]
    if len(v) < 2:
        return 1e-9
    return _gap_tol(v, fin, None, other_span, dies)


def _gap_tol(v: np.ndarray, fin: np.ndarray, u: Optional[np.ndarray], other_span: float,
             dies: Optional[Tuple[np.ndarray, int]]) -> float:
    """gap_tolerance on the finite values `v` (`fin` their mask in the input; `u` their sorted distinct
    values when the caller has them, else computed here)."""
    if len(v) < 2:
        return 1e-9
    span = float(v.max() - v.min())
    larger = max(span, float(other_span))
    if span < 1e-9 or span < FLAT_SHARE * larger:
        return max(span, 1e-9)
    if u is None:
        u = np.unique(v)
    gs = np.sort(np.diff(u))
    if dies is not None:
        d = np.asarray(dies[0])[fin]
        n_dies = int(dies[1])
        max_per_die = int(np.bincount(d - d.min()).max())
    else:
        n_dies, max_per_die = 1, len(v)
    if len(gs) >= 2:
        lo = gs[:-1]
        ratios = np.where(lo > 0, gs[1:] / np.where(lo > 0, lo, 1.0), np.inf)
        clusters = len(gs) - np.arange(len(ratios))  # splitting above gs[i] leaves len(gs) - i clusters
        allowed = clusters <= max_per_die
        if allowed.any():
            r = np.where(allowed, ratios, 0.0)
            i = int(np.argmax(r))
            ok = r[i] >= SPLIT_RATIO
            if not ok and r[i] >= WEAK_SPLIT_RATIO:
                ok = float(np.median(gs[i + 1:])) >= MEDIAN_RATIO * float(np.median(gs[:i + 1]))
            elif not ok and r[i] > 1.0 and n_dies >= 2:
                # GAP_RULE 2: under the weak ratio, the medians apart and every cluster a position
                ok = (float(np.median(gs[i + 1:])) >= MEDIAN_RATIO * float(np.median(gs[:i + 1]))
                      and _clusters_are_positions(v, d, float(np.sqrt(gs[i] * gs[i + 1])), max_per_die))
            if ok:
                return float(np.sqrt(gs[i] * gs[i + 1]))
    if len(u) < 0.5 * len(v) or n_dies <= 1:
        return float(0.5 * gs[0])
    return span


def _clusters_are_positions(v: np.ndarray, d: np.ndarray, tol: float, max_per_die: int) -> bool:
    """Whether clustering `v` at `tol` gives clusters that are positions: no die code of `d` (one per value) has
    more values in one cluster than ceil(max_per_die / clusters). A die measures a position once a care area, so
    on a true split every die spreads over the clusters; a split inside jitter puts a die's values together."""
    order = np.argsort(v, kind="mergesort")
    sv = v[order]
    lab = np.concatenate([[0], np.cumsum(np.diff(sv) > tol)]).astype(np.int64)
    k = int(lab[-1]) + 1
    if k < 2:
        return False
    code = np.asarray(d, dtype=np.int64)[order]
    code = code - code.min()
    n_codes = int(code.max()) + 1
    keys = lab * n_codes + code
    if k * n_codes > 8 * len(keys) + 1000000:
        most = int(np.unique(keys, return_counts=True)[1].max())
    else:
        most = int(np.bincount(keys).max())
    return most <= -(-int(max_per_die) // k)


def cluster_1d(values: np.ndarray, tol: float) -> Tuple[np.ndarray, np.ndarray]:
    """Labels (0-based, ascending with the value) and centres (mean of the members) of 1-D clusters:
    a new cluster starts where the gap to the previous sorted value exceeds `tol`. NaN gets label -1."""
    v = np.asarray(values, dtype=np.float64)
    labels = np.full(len(v), -1, dtype=np.int64)
    ok = np.isfinite(v)
    if not ok.any():
        return labels, np.zeros(0, dtype=np.float64)
    fv = v[ok]
    order = np.argsort(fv, kind="mergesort")
    sv = fv[order]
    lab_sorted = np.concatenate([[0], np.cumsum(np.diff(sv) > tol)]).astype(np.int64)
    lab = np.empty(len(fv), dtype=np.int64)
    lab[order] = lab_sorted
    labels[ok] = lab
    centres = np.bincount(lab_sorted, weights=sv) / np.bincount(lab_sorted)
    return labels, centres


def _axis_labels(values: np.ndarray, other_span: float,
                 dies: Optional[Tuple[np.ndarray, int]], lows: bool = False):
    """(labels, centres, tolerance): gap_tolerance then cluster_1d on one axis, with one sort shared by the
    two (E-181); the same numbers as calling them in turn. `lows`: also the lowest value of each cluster
    (W3-data-facts-grid: the collection's facts keep them; read off the same sort)."""
    v = np.asarray(values, dtype=np.float64)
    labels = np.full(len(v), -1, dtype=np.int64)
    ok = np.isfinite(v)
    fv = v[ok]
    if len(fv) < 2:
        tol = 1e-9
        if len(fv) == 0:
            empty = np.zeros(0, dtype=np.float64)
            return (labels, empty, tol, empty.copy()) if lows else (labels, empty, tol)
    order = np.argsort(fv, kind="mergesort")
    sv = fv[order]
    if len(fv) >= 2:
        u = sv[np.concatenate([[True], sv[1:] != sv[:-1]])]
        tol = _gap_tol(fv, ok, u, other_span, dies)
    lab_sorted = np.concatenate([[0], np.cumsum(np.diff(sv) > tol)]).astype(np.int64)
    lab = np.empty(len(fv), dtype=np.int64)
    lab[order] = lab_sorted
    labels[ok] = lab
    centres = np.bincount(lab_sorted, weights=sv) / np.bincount(lab_sorted)
    if lows:
        first = np.concatenate([[True], lab_sorted[1:] != lab_sorted[:-1]])
        return labels, centres, tol, sv[first]
    return labels, centres, tol


# --------------------------------------------------------------------------------------- local coordinates

@dataclass
class DiePitch:
    pitch_x: float
    pitch_y: float
    die_relative: bool


def _slope(idx: np.ndarray, pos: np.ndarray) -> float:
    xm = idx - idx.mean()
    den = float((xm * xm).sum())
    if den <= 0:
        return 0.0
    return float((xm * (pos - pos.mean())).sum() / den)


def _slope_safe(idx: np.ndarray, pos: np.ndarray) -> float:
    ok = np.isfinite(pos) & np.isfinite(idx)
    if ok.sum() < 2 or len(np.unique(idx[ok])) < 2:
        return 0.0
    return _slope(idx[ok], pos[ok])


def _fit_axis(pos: np.ndarray, idx: np.ndarray, other_span: float, dies: Optional[np.ndarray]) -> float:
    ok = np.isfinite(pos) & np.isfinite(idx)
    pos, idx = pos[ok], idx[ok]
    d = (dies[0][ok], dies[1]) if dies is not None else None
    if len(pos) == 0 or len(np.unique(idx)) < 2:
        return 0.0
    slope = _slope(idx, pos)
    for _ in range(2):
        local = pos - slope * idx
        # gap_tolerance then cluster_1d, with one sort shared by the two (W3-data-facts-grid: the same numbers;
        # the fit sorted 2.4 million values five times per axis on 20 csv of 238,000 rows)
        lab, cen, _tol = _axis_labels(local, other_span, d)
        slope = _slope(idx, pos - cen[lab])
    local = pos - slope * idx
    if abs(slope) * float(idx.max() - idx.min()) < gap_tolerance(local, other_span, d):
        return 0.0
    return slope


# W3-data-collection-plan (contracts 1.3, 1.8): rows of a larger frame whose local coordinates are known (a
# `load_sem_collection(dies=)` frame: the collection's facts) carry them in `df.attrs[LOCAL_FRAME]` as (pitch_x,
# pitch_y, shift_x, shift_y), shift None for an axis without a finite value. add_local_coords then gives these rows
# the whole frame's XLOCAL / YLOCAL (the same operations, so the same numbers), and position_grid's origin uses the
# pitch, which a few dies on one die row cannot measure. pandas carries attrs through copy, loc, astype, concat,
# column assignment; not through merge.
LOCAL_FRAME = "semlab_local_frame"


def known_local_frame(df: pd.DataFrame) -> Optional[Tuple[float, float, Optional[float], Optional[float]]]:
    """(pitch_x, pitch_y, shift_x, shift_y) a frame carries in its attrs (LOCAL_FRAME), else None."""
    v = getattr(df, "attrs", {}).get(LOCAL_FRAME)
    if not isinstance(v, (tuple, list)) or len(v) != 4:
        return None
    px, py, sx, sy = v
    return float(px), float(py), (None if sx is None else float(sx)), (None if sy is None else float(sy))


def add_local_coords(df: pd.DataFrame, pitch: Optional[DiePitch] = None) -> Tuple[pd.DataFrame, DiePitch]:
    known = known_local_frame(df) if pitch is None else None
    if len(df) == 0:
        out = df.copy()
        if known is not None:
            pitch = DiePitch(known[0], known[1], bool(known[0] == 0.0 and known[1] == 0.0))
        out[XLOCAL] = pd.Series([], dtype=np.float64)
        out[YLOCAL] = pd.Series([], dtype=np.float64)
        return out, pitch if pitch is not None else DiePitch(0.0, 0.0, True)
    xl, yl, pitch, _shift = _local_numbers(df, pitch, known)
    out = df.copy()
    out[XLOCAL] = xl
    out[YLOCAL] = yl
    return out, pitch


def _local_numbers(df: pd.DataFrame, pitch: Optional[DiePitch], known
                   ) -> Tuple[np.ndarray, np.ndarray, DiePitch, Tuple[Optional[float], Optional[float]]]:
    """add_local_coords' numbers without a copy of the frame (W3-data-facts-grid: the collection's facts read
    them on 2.4 million rows): (XLOCAL, YLOCAL, the pitch, the minimum taken off each axis, None where an axis
    has no finite value or the shift is the carried frame's). `df` is not empty."""
    if known is not None:
        pitch = DiePitch(known[0], known[1], bool(known[0] == 0.0 and known[1] == 0.0))
    for c in (WAFERXREL, WAFERYREL, XINDEX, YINDEX):
        if c not in df.columns:
            raise DataError("add_local_coords needs the column %s." % c)
    x = df[WAFERXREL].to_numpy(dtype=np.float64)
    y = df[WAFERYREL].to_numpy(dtype=np.float64)
    xi = df[XINDEX].to_numpy(dtype=np.float64)
    yi = df[YINDEX].to_numpy(dtype=np.float64)
    if pitch is None:
        dies = die_codes(df)
        # the span of the other axis (after a first slope) tells a flat axis from a structured one
        span_x = _span(x - _slope_safe(xi, x) * xi)
        span_y = _span(y - _slope_safe(yi, y) * yi)
        px = _fit_axis(x, xi, span_y, dies)
        py = _fit_axis(y, yi, span_x, dies)
        pitch = DiePitch(float(px), float(py), bool(px == 0.0 and py == 0.0))
    xl = x - pitch.pitch_x * xi
    yl = y - pitch.pitch_y * yi
    sx = sy = None
    if known is not None:
        # the whole frame's shift (collfacts.CollectionFacts.local: the same operations)
        if known[2] is not None:
            xl = xl - known[2]
        if known[3] is not None:
            yl = yl - known[3]
    else:
        if np.isfinite(xl).any():
            sx = float(np.nanmin(xl))
            xl = xl - sx
        if np.isfinite(yl).any():
            sy = float(np.nanmin(yl))
            yl = yl - sy
    return xl, yl, pitch, (sx, sy)


# ---------------------------------------------------------------------------------------------- the grid

@dataclass
class PositionGrid:
    row_centers: np.ndarray
    col_centers: np.ndarray
    tol_x: float
    tol_y: float
    cells: pd.DataFrame
    # W3-data-grid-anchor (E-140): the die-relative coordinate (WAFERXREL - pitch * XINDEX) of XLOCAL = 0 and
    # YLOCAL = 0 in the frame the grid was built from; NaN when the points carried no wafer coordinates. ROW
    # and COL are ordinals inside the frame's extent; row_center + origin_y is the same number for the same
    # structures on every frame of the care area.
    origin_x: float = float("nan")
    origin_y: float = float("nan")

    @property
    def n_rows(self) -> int:
        return int(len(self.row_centers))

    @property
    def n_cols(self) -> int:
        return int(len(self.col_centers))

    @property
    def has_origin(self) -> bool:
        return bool(np.isfinite(self.origin_x) and np.isfinite(self.origin_y))

    def row_coords(self) -> np.ndarray:
        """The die-relative y of each row (NaN without an origin)."""
        return np.asarray(self.row_centers, dtype=np.float64) + float(self.origin_y)

    def col_coords(self) -> np.ndarray:
        """The die-relative x of each column (NaN without an origin)."""
        return np.asarray(self.col_centers, dtype=np.float64) + float(self.origin_x)

    def series_cells(self, axis: str, index: int) -> List[Tuple[int, int]]:
        if axis == "row":
            if not 0 <= int(index) < self.n_rows:
                raise AlignmentError("Row %s is not in the grid (it has %d rows)." % (index, self.n_rows))
            sel = self.cells.loc[self.cells[ROW] == int(index)].sort_values(COL)
        elif axis == "col":
            if not 0 <= int(index) < self.n_cols:
                raise AlignmentError("Column %s is not in the grid (it has %d columns)." % (index, self.n_cols))
            sel = self.cells.loc[self.cells[COL] == int(index)].sort_values(ROW)
        else:
            raise AlignmentError("Axis must be 'row' or 'col', not %r." % (axis,))
        return [(int(r), int(c)) for r, c in zip(sel[ROW].to_numpy(), sel[COL].to_numpy())]

    def all_series(self, min_cells: int = 2) -> List[Tuple[str, int, List[Tuple[int, int]]]]:
        """Every row then every column with at least `min_cells` occupied cells (one sort per axis)."""
        out = []
        r = self.cells[ROW].to_numpy(dtype=np.int64)
        c = self.cells[COL].to_numpy(dtype=np.int64)
        if len(r) == 0:
            return out
        for axis, major, minor in (("row", r, c), ("col", c, r)):
            order = np.lexsort((minor, major))
            mj, mn = major[order], minor[order]
            starts = np.flatnonzero(np.concatenate([[True], mj[1:] != mj[:-1]]))
            ends = np.concatenate([starts[1:], [len(mj)]])
            for s, e in zip(starts, ends):
                if e - s < min_cells:
                    continue
                if axis == "row":
                    cells = [(int(mj[s]), int(k)) for k in mn[s:e]]
                else:
                    cells = [(int(k), int(mj[s])) for k in mn[s:e]]
                out.append((axis, int(mj[s]), cells))
        return out


def empty_cells() -> pd.DataFrame:
    return pd.DataFrame({ROW: pd.Series([], dtype=np.int64), COL: pd.Series([], dtype=np.int64),
                         XLOCAL: pd.Series([], dtype=np.float64), YLOCAL: pd.Series([], dtype=np.float64),
                         "n_points": pd.Series([], dtype=np.int64)})


def position_grid(points: pd.DataFrame, tol_x: Optional[float] = None,
                  tol_y: Optional[float] = None) -> Tuple[pd.DataFrame, PositionGrid]:
    for c in (XLOCAL, YLOCAL):
        if c not in points.columns:
            raise AlignmentError("The points have no %s column: run add_local_coords first." % c)
    xl = points[XLOCAL].to_numpy(dtype=np.float64)
    yl = points[YLOCAL].to_numpy(dtype=np.float64)
    # automatic tolerance per axis from the gaps (contracts 1.3); the dies bound how many clusters a split
    # may make
    if tol_x is None or tol_y is None:
        dies = die_codes(points)
        sx, sy = _span(xl), _span(yl)
    if tol_x is None:
        col_lab, col_c, tx = _axis_labels(xl, sy, dies)
    else:
        tx = float(tol_x)
        col_lab, col_c = cluster_1d(xl, tx)
    if tol_y is None:
        row_lab, row_c, ty = _axis_labels(yl, sx, dies)
    else:
        ty = float(tol_y)
        row_lab, row_c = cluster_1d(yl, ty)
    out = points.copy()
    out[ROW] = row_lab
    out[COL] = col_lab
    return out, _grid_of_labels(row_lab, col_lab, row_c, col_c, tx, ty, die_origin(points))


def _grid_of_labels(row_lab: np.ndarray, col_lab: np.ndarray, row_c: np.ndarray, col_c: np.ndarray, tx: float,
                    ty: float, origin: Tuple[float, float]) -> "PositionGrid":
    """position_grid's PositionGrid from the points' labels and the clusters' centres and tolerances."""
    ok = (row_lab >= 0) & (col_lab >= 0)
    if ok.any():
        r, c = row_lab[ok], col_lab[ok]
        code = r * max(1, len(col_c)) + c
        uniq, counts = np.unique(code, return_counts=True)
        rr = uniq // max(1, len(col_c))
        cc = uniq % max(1, len(col_c))
        cells = pd.DataFrame({ROW: rr.astype(np.int64), COL: cc.astype(np.int64),
                              XLOCAL: col_c[cc], YLOCAL: row_c[rr], "n_points": counts.astype(np.int64)})
        cells = cells.sort_values([ROW, COL]).reset_index(drop=True)
    else:
        cells = empty_cells()
    return PositionGrid(row_centers=row_c, col_centers=col_c, tol_x=tx, tol_y=ty, cells=cells,
                        origin_x=origin[0], origin_y=origin[1])


def _distinct(codes: np.ndarray) -> np.ndarray:
    """np.unique of non-negative integer codes (sorted), by marking when their range is small."""
    if len(codes) == 0 or int(codes.min()) < 0:
        return np.unique(codes)
    hi = int(codes.max()) + 1
    if hi > 8 * len(codes) + 1000000:
        return np.unique(codes)
    seen = np.zeros(hi, dtype=bool)
    seen[codes] = True
    return np.flatnonzero(seen)


def _present_counts(keys: np.ndarray) -> np.ndarray:
    """How many times each present key occurs (sorted by key), for non-negative integer keys."""
    if len(keys) == 0:
        return np.zeros(0, dtype=np.int64)
    if int(keys.min()) < 0:
        return np.unique(keys, return_counts=True)[1]
    bc = np.bincount(keys)
    return bc[bc > 0]


def _grid_labels(xl: np.ndarray, yl: np.ndarray, dies: Tuple[np.ndarray, int]) -> Tuple[np.ndarray, np.ndarray]:
    """(ROW, COL labels) of position_grid with automatic tolerances, for points whose die codes are known
    (location_groups computes them once per frame instead of once per group)."""
    sx, sy = _span(xl), _span(yl)
    col_lab = _axis_labels(xl, sy, dies)[0]
    row_lab = _axis_labels(yl, sx, dies)[0]
    return row_lab, col_lab


def _axis_origin(wafer: np.ndarray, index: np.ndarray, local: np.ndarray, pitch: Optional[float] = None) -> float:
    """The die-relative coordinate of local 0 on one axis. add_local_coords made local = wafer - p * index - c,
    so wafer - local = p * index + c exactly: a least-squares line gives c (with one distinct index, p is
    not known and is taken as 0, which is what add_local_coords did there). `pitch`: p is known (the frame's
    LOCAL_FRAME), so c is read directly, also on one distinct index."""
    ok = np.isfinite(wafer) & np.isfinite(index) & np.isfinite(local)
    if not ok.any():
        return float("nan")
    r = wafer[ok] - local[ok]
    i = index[ok]
    if pitch is not None:
        return float((r - pitch * i).mean())
    if len(np.unique(i)) < 2:
        return float(r.mean())
    im = i.mean()
    di = i - im
    p = float((di * (r - r.mean())).sum() / (di * di).sum())
    return float(r.mean() - p * im)


def die_origin(points: pd.DataFrame) -> Tuple[float, float]:
    """(origin_x, origin_y): the die-relative coordinate of XLOCAL = 0 and YLOCAL = 0 of the frame `points`
    come from, read back from WAFERXREL/WAFERYREL, XINDEX/YINDEX and XLOCAL/YLOCAL; NaN when a column is
    missing. It makes the grid's coordinates comparable between frames whose extents differ (E-140)."""
    need = (WAFERXREL, WAFERYREL, XINDEX, YINDEX, XLOCAL, YLOCAL)
    if len(points) == 0 or any(c not in points.columns for c in need):
        return float("nan"), float("nan")

    def num(c):
        return pd.to_numeric(points[c], errors="coerce").to_numpy(dtype=np.float64)

    known = known_local_frame(points)
    return (_axis_origin(num(WAFERXREL), num(XINDEX), num(XLOCAL), None if known is None else known[0]),
            _axis_origin(num(WAFERYREL), num(YINDEX), num(YLOCAL), None if known is None else known[1]))


# ----------------------------------------------------------------------------------------- per feature

def feature_points(df: pd.DataFrame, feature: str, lot: Optional[str] = None, wafer: Optional[str] = None,
                   die: Optional[Tuple[int, int]] = None) -> pd.DataFrame:
    if feature not in df.columns:
        raise DataError("There is no feature column %s." % feature)
    mask = df[feature].notna().to_numpy().copy()  # to_numpy may give a read-only view (copy-on-write)
    if lot is not None and LOTID in df.columns:
        mask &= (df[LOTID] == lot).to_numpy()
    if wafer is not None and WAFERID in df.columns:
        mask &= (df[WAFERID] == wafer).to_numpy()
    if die is not None:
        mask &= ((df[XINDEX] == int(die[0])) & (df[YINDEX] == int(die[1]))).to_numpy()
    sub = df.loc[mask]
    out = pd.DataFrame(index=range(len(sub)))
    defaults = {LOTID: "", WAFERID: "", SITE: -1, CAREAREA: ""}
    for c in (LOTID, WAFERID, XINDEX, YINDEX, SITE, CAREAREA, WAFERXREL, WAFERYREL):
        if c in sub.columns:
            out[c] = sub[c].to_numpy()
        elif c in defaults:
            out[c] = defaults[c]
        else:
            raise DataError("The table has no %s column." % c)
    for c in (XLOCAL, YLOCAL, ROW, COL):
        if c in sub.columns:
            out[c] = sub[c].to_numpy()
    out["value"] = sub[feature].to_numpy(dtype=np.float64)
    return out


def die_aggregate(df: pd.DataFrame, features: Sequence[str], how: str = "mean", where=None) -> pd.DataFrame:
    """One row per die (DIE_KEYS) with each feature aggregated by `how`. `where` (D-48): over the rows the
    condition keeps (`rows.filter_rows`; None: `df` as given)."""
    if where is not None:
        from .rows import filter_rows
        df = filter_rows(df, where)
    if how not in AGG_HOWS:
        raise DataError("Unknown aggregate %r (one of %s)." % (how, ", ".join(AGG_HOWS)))
    features = [f for f in features if f in df.columns]
    if len(df) == 0:
        return pd.DataFrame({c: [] for c in DIE_KEYS + features})
    # observed=True: a collection's LOTID/WAFERID are categorical, and pandas 2.0 would add every
    # lot x wafer x die product as an empty group (count 0, mean NaN)
    g = df.groupby(DIE_KEYS, sort=True, observed=True)[features].agg(how).reset_index()
    for c in (LOTID, WAFERID):  # plain text out: the categories of other wafers would follow the result
        if isinstance(g[c].dtype, pd.CategoricalDtype):
            g[c] = g[c].astype(str)
    return g


def series_table(points: pd.DataFrame, grid: PositionGrid, axis: str, index: int) -> pd.DataFrame:
    cells = grid.series_cells(axis, index)
    names = ["P%d" % k for k in range(len(cells))]
    for c in DIE_KEYS + [ROW, COL, "value"]:
        if c not in points.columns:
            raise AlignmentError("The points have no %s column." % c)
    base = points[DIE_KEYS].drop_duplicates().sort_values(DIE_KEYS).reset_index(drop=True)
    if len(base) == 0 or not cells:
        out = base.copy()
        for n in names:
            out[n] = pd.Series([], dtype=np.float64) if len(base) == 0 else np.nan
        return out
    width = max(grid.n_cols, 1)
    lookup = {r * width + c: k for k, (r, c) in enumerate(cells)}
    code = points[ROW].to_numpy(dtype=np.int64) * width + points[COL].to_numpy(dtype=np.int64)
    k = pd.Series(code).map(lookup).to_numpy()
    sel = np.isfinite(k.astype(np.float64))
    sub = points.loc[sel, DIE_KEYS + ["value"]].copy()
    sub["_k"] = k[sel].astype(np.int64)
    if len(sub):
        wide = sub.groupby(DIE_KEYS + ["_k"], observed=True)["value"].mean().unstack("_k")
        wide = wide.reindex(columns=range(len(cells)))
        wide.columns = names
        out = base.merge(wide.reset_index(), on=DIE_KEYS, how="left")
    else:
        out = base.copy()
        for n in names:
            out[n] = np.nan
    return out


# ----------------------------------------------------------------------------------------- location groups

GROUP_LAYOUTS = ("grid", "line", "site")
LABEL_TEM = "TEM positions"        # a group entering at the TEM positions (aligned, decision D-31)
LABEL_SITE = "site average"        # one point per site: a site-level average
LABEL_OTHER = "other positions"    # several points per site, not aligned: enters as its site's mean


@dataclass
class LocationGroup:
    key: str
    name: str
    features: List[str]
    n_rows: int
    positions_per_die: int
    kind: str                 # 'series' when positions_per_die >= 2, else 'single' (the alignment reads it)
    # D-31: what the group is, without a guess: 'grid' (several points per site on rows and columns),
    # 'line' (several points per site on one row or column), 'site' (one point per site: a site-level
    # average; a die with two sites gives it two points, so its kind can still read 'series')
    layout: str = "grid"
    label: str = LABEL_OTHER  # for the UI: 'site average' / 'other positions'; label_groups sets 'TEM positions'
    # D-35: one sentence per (feature, csv) whose cells are empty at some of the group's rows ("GLR_BSW_L0 has
    # no value at 5 of 33,100 positions of its group (first: ...); they are read as missing.")
    notes: List[str] = field(default_factory=list)


# W6-data-sample: a group's note when the csv of a collection read different grids and their stack reads a grid
# none of them has (CollectionFacts.feature_grid then refuses the search; is_layout_note finds the note)
LAYOUTS_DIFFER = "the csv do not share one layout"
PILE_UP = 2.0     # a csv whose points average this many to one (die, site, cell) of the stack's grid is merged
LAYOUTS_ATTR = "semlab_layouts_differ"   # points.attrs: the note, set by CollectionFacts on such a group's points


def is_layout_note(note: str) -> bool:
    return LAYOUTS_DIFFER in str(note)


def _names_text(names: Sequence[str], most: int = 6) -> str:
    names = list(names)
    if len(names) <= most:
        return ", ".join(names)
    return "%s and %d more" % (", ".join(names[:most]), len(names) - most)


def _layout_note(df: pd.DataFrame, m: np.ndarray, src: np.ndarray, d_only: np.ndarray, die_of_distinct: np.ndarray,
                 xm: np.ndarray, ym: np.ndarray, dies: Tuple[np.ndarray, int], features: Sequence[str],
                 shape: Tuple[int, int]) -> str:
    """The note of a group of a collection whose csv read different grids, or "" (W6-data-sample). First, with
    the labels made: a csv whose rows outnumber its distinct (die, site, cell) of the stack's grid PILE_UP times
    has its positions merged there (one pass over the group's rows; a collection of one layout stops here).
    Then each csv's own grid (its points alone, the gap rule): the note when they differ, naming the csv of each.
    `d_only`: the die code of each row of the group (one csv each); `die_of_distinct`: the die of each distinct
    (die, site, cell)."""
    s = np.asarray(src[m], dtype=np.int64)
    if len(s) == 0:
        return ""
    lo = int(s.min())
    present = np.flatnonzero(np.bincount(s - lo))
    lut = np.full(int(s.max()) - lo + 1, -1, dtype=np.int64)
    lut[present] = np.arange(len(present))
    inv = lut[s - lo]
    k = len(present)
    if k < 2:
        return ""
    rows = np.bincount(inv, minlength=k)
    of_die = np.zeros(int(d_only.max()) + 1, dtype=np.int64)
    of_die[d_only] = inv
    distinct = np.bincount(of_die[die_of_distinct], minlength=k)
    if not (rows >= PILE_UP * np.maximum(distinct, 1)).any():
        return ""
    shapes, names = [], []
    name_col = df[SOURCE].to_numpy()[m] if SOURCE in df.columns else None
    for j in range(k):
        sel = inv == j
        d = d_only[sel]
        r, c = _grid_labels(xm[sel], ym[sel], (d, int(len(np.unique(d)))))
        shapes.append((int(r.max()) + 1, int(c.max()) + 1))
        first = int(np.flatnonzero(sel)[0])
        names.append(str(name_col[first]) if name_col is not None else str(lo + present[j]))
    if len(set(shapes)) < 2:
        return ""
    parts = []
    for sh in sorted(set(shapes), key=lambda x: (-shapes.count(x), x)):
        who = [n for n, x in zip(names, shapes) if x == sh]
        parts.append("%s read%s %d x %d" % (_names_text(who), "s" if len(who) == 1 else "", sh[0], sh[1]))
    feats = ", ".join(list(features)[:3]) + (" ..." if len(features) > 3 else "")
    return ("%s: %s: %s. Together they read one grid of %d x %d, which none of them has, so no alignment is "
            "searched on it: put the csv of each layout in a collection of their own."
            % (feats, LAYOUTS_DIFFER, "; ".join(parts), shape[0], shape[1]))


def features_in_carearea(df: pd.DataFrame, features: Sequence[str], carearea: Optional[str] = None) -> List[str]:
    """The features that have at least one value in `df` (decision D-31): a feature that is empty in a care
    area belongs to another landing energy and is no candidate there. `carearea` keeps that care area's
    rows first (None: `df` is taken as filtered already)."""
    if carearea is not None and CAREAREA in df.columns and len(df):
        keep = (map_text(df[CAREAREA], normalize_carearea) == normalize_carearea(carearea)).to_numpy()
        df = df.loc[keep]
    out = []
    for f in features:
        if f in df.columns and len(df) and bool(df[f].notna().any()):
            out.append(f)
    return out


def label_groups(groups: Sequence["LocationGroup"], alignments=None, wafer_alignments=None) -> List["LocationGroup"]:
    """Set each group's `label` (D-31): 'TEM positions' for a group of kind 'series' that has an alignment
    (for all wafers or for one), else 'site average' for layout 'site', else 'other positions'. Returns the
    same groups (changed in place)."""
    alignments = alignments or {}
    wafer_alignments = wafer_alignments or {}
    for g in groups:
        specs = [alignments[g.key]] if g.key in alignments else []
        specs += [d[g.key] for d in wafer_alignments.values() if g.key in d]
        if g.kind == "series" and any(getattr(s, "kind", "series") == "series" for s in specs):
            g.label = LABEL_TEM
        elif g.layout == "site":
            g.label = LABEL_SITE
        else:
            g.label = LABEL_OTHER
    return list(groups)


def is_rider(feature: str) -> bool:
    """D-53: a move feature (IMG_DX, IMG_DY), and D-50 part C: an image feature at the positions
    (`schema.is_position_feature`): it rides on the group of the positions it was read at."""
    f = str(feature)
    return f in MOVE_FEATURES or (f.startswith("IMG_") and is_position_feature(f))


def own_features(features: Sequence[str]) -> List[str]:
    """`features` without the riders (all of them when every one is a rider): what names a group and gives its
    rows."""
    own = [f for f in features if not is_rider(f)]
    return own if own else list(features)


def group_key(features: Sequence[str]) -> str:
    """A group's key: of its features' names, the riders (D-53 moves) left out, so a group keeps its key, and its
    stored alignments, when refined points are stored or cleared."""
    return "G" + hashlib.sha1("\n".join(sorted(own_features(features))).encode("utf-8")).hexdigest()[:10]


GROUP_SHARE = 0.9   # D-35: a feature filled on at least this share of a group's rows (and inside them) is a member


def rider_flags(features: Sequence[str]) -> Optional[np.ndarray]:
    """A bool per feature, True for a rider; None when none is (the labels are then made as before D-53)."""
    flags = np.array([is_rider(f) for f in features], dtype=bool)
    return flags if flags.any() else None


def _member_labels(mask: np.ndarray, riders: Optional[np.ndarray] = None) -> List[Optional[int]]:
    """`_plain_labels` of the features that are not riders; then each rider (D-53: IMG_DX, IMG_DY, the moves of
    refined points, filled at the refined positions only) takes the label of the group whose rows hold all of its
    rows (the one with the fewest rows when several do), so it never changes a group's rows, key or grid; a rider
    whose rows no group holds is a group of its own (riders of one mask together)."""
    if riders is None or not np.any(riders):
        return _plain_labels(mask)
    riders = np.asarray(riders, dtype=bool)
    base = np.flatnonzero(~riders)
    labels = [None] * mask.shape[1]     # type: List[Optional[int]]
    for k, j in zip(base, _plain_labels(mask[:, base])):
        labels[int(k)] = j
    unions = {}
    for j in base:
        if labels[j] is not None:
            u = unions.get(labels[j])
            unions[labels[j]] = mask[:, j].copy() if u is None else (u | mask[:, j])
    sizes = {g: int(np.count_nonzero(u)) for g, u in unions.items()}
    nxt = (max(unions) + 1) if unions else 0
    own = {}
    outside = {g: ~u for g, u in unions.items()}
    by_size = sorted(unions, key=lambda g: (sizes[g], g))
    for j in np.flatnonzero(riders):                  # a loop over the riders (two moves, the position features)
        mj = mask[:, j]
        if not mj.any():
            continue
        host = None
        for g in by_size:
            if not np.any(mj & outside[g]):
                host = g
                break
        if host is None:
            k = np.packbits(mj).tobytes()
            if k not in own:
                own[k] = nxt
                nxt += 1
            host = own[k]
        labels[j] = host
    return labels


def _plain_labels(mask: np.ndarray) -> List[Optional[int]]:
    """Location groups inside one csv (D-35): a label per feature column of `mask` (rows of that csv), None
    for a feature without a value there. Features filled on exactly the same rows are one bucket; buckets
    are taken from the largest down, and one joins the first group whose rows (the union of its members')
    it covers on at least GROUP_SHARE and leaves at most 1 - GROUP_SHARE of them outside, while every
    member already in still covers GROUP_SHARE of the grown union. A few empty cells (ERR, -999, blank)
    therefore do not move a feature out of its group; a feature at a strict part of the positions (every
    second structure: 50 %) stays a group of its own."""
    n = mask.sum(axis=0)
    labels = [None] * mask.shape[1]
    present = [j for j in range(mask.shape[1]) if n[j] > 0]
    if not present:
        return labels
    packed = np.packbits(mask[:, present], axis=0)
    exact, order = {}, []
    for i, j in enumerate(present):
        k = packed[:, i].tobytes()
        if k not in exact:
            exact[k] = []
            order.append(k)
        exact[k].append(j)
    buckets = sorted((exact[k] for k in order), key=lambda b: (-int(n[b[0]]), b[0]))
    bm = [mask[:, b[0]] for b in buckets]

    def other_group_rows(rows: np.ndarray, apart_from: np.ndarray, skip: set) -> bool:
        """True when some bucket filled nowhere on `apart_from` (measured elsewhere by design) is filled on
        `rows`: the rows are another group's positions, not holes."""
        for c, mc in enumerate(bm):
            if c not in skip and not np.any(mc & apart_from) and np.any(mc & rows):
                return True
        return False

    groups = []   # [union mask, union count, smallest member count, feature indexes, bucket indexes]
    for bi, b in enumerate(buckets):
        m = bm[bi]
        nb = int(n[b[0]])
        for gi, g in enumerate(groups):
            if nb < GROUP_SHARE * g[1]:
                continue
            inter = int(np.count_nonzero(m & g[0]))
            if inter < GROUP_SHARE * g[1] or nb - inter > (1.0 - GROUP_SHARE) * g[1]:
                continue
            grown = g[1] + nb - inter
            if min(g[2], nb) < GROUP_SHARE * grown:
                continue
            # the group's rows this bucket lacks, and its rows outside the group, must not be the positions
            # of another group (a column filled on several groups' rows, such as a code on every row, is
            # not the structure group with "holes" where the other groups are)
            skip = set(g[4]) | {bi}
            if inter < g[1] and other_group_rows(g[0] & ~m, m, skip):
                continue
            if nb > inter and other_group_rows(m & ~g[0], g[0], skip):
                continue
            if grown > g[1]:
                g[0] = g[0] | m
            g[1], g[2] = grown, min(g[2], nb)
            g[3].extend(b)
            g[4].append(bi)
            for j in b:
                labels[j] = gi
            break
        else:
            groups.append([m, nb, nb, list(b), [bi]])
            for j in b:
                labels[j] = len(groups) - 1
    return labels


def _source_buckets(src: np.ndarray, mask: np.ndarray, feats: List[str]) -> List[Tuple[np.ndarray, List[str]]]:
    """Location groups of a frame, one csv or a collection's stacked members (contracts 1.3, 1.8, D-25,
    D-35): (rows, feature indexes) per group.

    A member csv that lacks a feature (features="union") leaves it NaN on all its rows, which would split
    the feature off its group, change the group key and lose the project's alignment. So features are
    grouped inside each member first (`_member_labels`), then compared member by member: two features share
    a group when, in every member holding both, they are in the same group there, and at least one member
    holds both. The group's rows are the union of its features' rows."""
    codes, uniq = pd.factorize(src)
    if len(uniq) == 1:
        rows = [slice(None)]
    else:
        order = np.argsort(codes, kind="stable")
        bounds = np.searchsorted(codes[order], np.arange(len(uniq) + 1))
        rows = [order[bounds[k]:bounds[k + 1]] for k in range(len(uniq))]
    riders = rider_flags(feats)
    per = [_member_labels(mask[r], riders) for r in rows]
    out = []
    for idx in _combine_members(per, len(feats)):
        # D-53: a group's rows are its own features' (a rider's rows are inside them, or it is a group of its own)
        own = [j for j in idx if riders is None or not riders[j]] or idx
        m = mask[:, own[0]] if len(own) == 1 else mask[:, own].any(axis=1)
        out.append((m, idx))
    return out


def _combine_members(per: Sequence[Sequence[Optional[int]]], n_feats: int) -> List[List[int]]:
    """The feature indexes of each group of a frame from its members' `_member_labels` (D-25): two features
    share a group when every member holding both has them in one group there, and one member holds both. A
    feature no member fills is in no group."""
    K = len(per)
    sig = [[per[k][j] for k in range(K)] for j in range(n_feats)]
    buckets = []  # [signature per member, feature indexes]
    for j in range(n_feats):
        if all(s is None for s in sig[j]):
            continue
        for b in buckets:
            shared = [k for k in range(K) if b[0][k] is not None and sig[j][k] is not None]
            if shared and all(b[0][k] == sig[j][k] for k in shared):
                b[0] = [b[0][k] if b[0][k] is not None else sig[j][k] for k in range(K)]
                b[1].append(j)
                break
        else:
            buckets.append([list(sig[j]), [j]])
    return [idx for _sig, idx in buckets]


def _hole_notes(df: pd.DataFrame, mask: np.ndarray, src: Optional[np.ndarray], m: np.ndarray, idx: List[int],
                feats: List[str]) -> List[str]:
    """D-35: one sentence per (feature, csv) of the group whose cells are empty at some of the group's rows
    of that csv (a csv without the feature at all is no hole: D-25)."""
    notes = []
    if src is None:
        parts = [(None, m)]
    else:
        parts = [(s, m & (src == s)) for s in pd.unique(src[m])]
    for s, rows_s in parts:
        total = int(np.count_nonzero(rows_s))
        for j in idx:
            have = mask[:, j] & rows_s
            n_have = int(np.count_nonzero(have))
            if n_have == 0 or n_have == total:
                continue
            first = int(np.flatnonzero(rows_s & ~mask[:, j])[0])
            r = df.iloc[first]
            where = "%s %s, die (%d,%d)" % (r[LOTID], r[WAFERID], int(r[XINDEX]), int(r[YINDEX]))
            if SRCROW in df.columns:
                where += ", data row %d" % (int(r[SRCROW]) + 1)
            csv = " in %s" % r[SOURCE] if src is not None and SOURCE in df.columns else ""
            k = total - n_have
            notes.append("%s%s has no value at %s of %s positions of its group (first: %s); %s read as missing."
                         % (feats[j], csv, "{:,}".format(k), "{:,}".format(total), where,
                            "they are" if k > 1 else "it is"))
    return notes


def location_groups(df: pd.DataFrame, features: Sequence[str]) -> List[LocationGroup]:
    """The location groups of `df` (contracts 1.3, D-25, D-35): features measured at the same positions.
    A feature filled on at least GROUP_SHARE of a group's rows, inside them, is a member; its empty cells
    there are missing values, said once per feature and csv in the group's `notes`."""
    return _location_groups(df, features)


def _location_groups(df: pd.DataFrame, features: Sequence[str], grids: Optional[dict] = None) -> List[LocationGroup]:
    """location_groups; `grids` (a dict, W3-data-facts-grid): filled with group key -> (PositionGrid, lowest XLOCAL
    of each column, lowest YLOCAL of each row) of the group's points, what position_grid with automatic tolerances
    gives them, read off the labels made here (the collection's facts made them again)."""
    feats = [f for f in features if f in df.columns]
    if len(df) == 0 or not feats:
        return []
    mask = df[feats].notna().to_numpy()
    multi = SOURCEID in df.columns and df[SOURCEID].nunique() > 1
    src = df[SOURCEID].to_numpy() if multi else None
    raw = _source_buckets(src if multi else np.zeros(len(df), dtype=np.int64), mask, feats)
    riders = rider_flags(feats)
    found = []
    for m, idx in raw:
        # one csv: the features in their order; a collection: the widest first (as before D-35), width being
        # the group's rows in the members that hold the feature, so a few holes do not reorder the features;
        # D-53: the riders after the group's own features, and no hole note of theirs (a position not refined
        # has no move by design)
        if multi:
            sm = src[m]
            width = {j: int(np.count_nonzero(np.isin(sm, pd.unique(src[mask[:, j]])))) for j in idx}
            idx = sorted(idx, key=lambda j: (riders is not None and bool(riders[j]), -width[j], j))
        else:
            idx = sorted(idx, key=lambda j: (riders is not None and bool(riders[j]), j))
        own = [j for j in idx if riders is None or not riders[j]] or idx
        found.append((m, [feats[j] for j in idx], _hole_notes(df, mask, src, m, own, feats)))
    if XLOCAL in df.columns and YLOCAL in df.columns:
        local = df
    else:
        local, _ = add_local_coords(df[[WAFERXREL, WAFERYREL] + DIE_KEYS])
    groups = []
    # E-181: the die and site codes once for the frame (integers), and per group only the grid's labels;
    # the tolerances and labels are those position_grid gives for the group's points
    die_only = df.groupby(DIE_KEYS, sort=False, observed=True).ngroup().to_numpy(dtype=np.int64)
    xl_all = local[XLOCAL].to_numpy(dtype=np.float64)
    yl_all = local[YLOCAL].to_numpy(dtype=np.float64)
    site_all = (pd.to_numeric(df[SITE], errors="coerce").fillna(-1).to_numpy(dtype=np.float64)
                if SITE in df.columns else np.full(len(df), -1.0))
    site_code = pd.factorize(site_all)[0].astype(np.int64)
    n_site = int(site_code.max()) + 1 if len(site_code) else 1
    origin_cols = None
    if grids is not None and all(c in df.columns for c in (WAFERXREL, WAFERYREL, XINDEX, YINDEX)):
        known = known_local_frame(df)
        origin_cols = [(pd.to_numeric(df[w], errors="coerce").to_numpy(dtype=np.float64),
                        pd.to_numeric(df[i], errors="coerce").to_numpy(dtype=np.float64), loc,
                        None if known is None else known[k])
                       for k, (w, i, loc) in enumerate(((WAFERXREL, XINDEX, xl_all), (WAFERYREL, YINDEX, yl_all)))]
    for m, members, notes in found:
        d_only = die_only[m]
        # the points carry no care area here, so a die is its own (as die_codes reads them)
        dies = (d_only, int(len(np.unique(d_only))))
        if grids is None:
            row_lab, col_lab = _grid_labels(xl_all[m], yl_all[m], dies)
        else:
            # _grid_labels' two calls, keeping what position_grid builds the grid from (die_origin as on the
            # group's rows: the same arrays, the same operations)
            xm, ym = xl_all[m], yl_all[m]
            sx, sy = _span(xm), _span(ym)
            col_lab, col_c, tx, col_lo = _axis_labels(xm, sy, dies, lows=True)
            row_lab, row_c, ty, row_lo = _axis_labels(ym, sx, dies, lows=True)
            if origin_cols is None or not m.any():
                origin = (float("nan"), float("nan"))
            else:
                origin = tuple(_axis_origin(w[m], i[m], loc[m], p) for w, i, loc, p in origin_cols)
            grids[group_key(members)] = (_grid_of_labels(row_lab, col_lab, row_c, col_c, tx, ty, origin),
                                         col_lo, row_lo)
        nr, nc = int(row_lab.max()) + 2, int(col_lab.max()) + 2   # labels from -1 (NaN coordinate)
        cell = (row_lab + 1) * nc + (col_lab + 1)
        # positions per die: distinct (ROW, COL) cells of each die, median over the dies
        K = nr * nc
        dc = _distinct(d_only * K + cell)
        per_die = _present_counts(dc // K)
        ppd = int(round(float(np.median(per_die)))) if len(per_die) else 0
        # D-31: one point per site is a site-level average, whatever the number of sites of a die
        dsc = _distinct((d_only * n_site + site_code[m]) * K + cell)
        site_of = dsc // K
        per_site = _present_counts(site_of)
        pps = float(np.median(per_site)) if len(per_site) else 0.0
        if pps <= 1.0:
            layout = "site"
        else:  # a line has one row or one column in a site: distinct rows and columns per site
            c_of = dsc % K
            n_rows_site = _present_counts(_distinct(site_of * nr + c_of // nc) // nr)
            n_cols_site = _present_counts(_distinct(site_of * nc + c_of % nc) // nc)
            narrow = np.minimum(n_rows_site, n_cols_site)
            layout = "line" if float(np.median(narrow)) <= 1.0 else "grid"
        if multi and ppd >= 2:
            # W6-data-sample: the csv of a collection whose layouts differ read one grid no csv has
            mixed = _layout_note(df, m, src, d_only, dsc // K // n_site, xl_all[m], yl_all[m], dies, members,
                                 (nr - 1, nc - 1))
            if mixed:
                notes = list(notes) + [mixed]
        groups.append(LocationGroup(key=group_key(members), name="", features=members, n_rows=int(m.sum()),
                                    positions_per_die=ppd, kind="series" if ppd >= 2 else "single",
                                    layout=layout, label=LABEL_SITE if layout == "site" else LABEL_OTHER,
                                    notes=notes))
    groups.sort(key=lambda g: (-len(own_features(g.features)), -g.n_rows, g.key))   # D-53: riders not counted
    for i, g in enumerate(groups):
        g.name = "G%d" % (i + 1)
    return groups
