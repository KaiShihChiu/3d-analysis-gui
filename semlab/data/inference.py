"""The inference output (contracts 1.6, decision D-28): one row per row of the original csv, in the
care area the model was trained on, with every column of the file that is not a feature (its own header,
its own text), then the predictions, the ground truth where the die has TEM, and where the row sits."""
import os
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from . import _csvio
from .align import AlignmentSpec, resolve_spec
from .dataset import _GroupData, _by_spec, _n_for, _ordinal, _prep_sem, _prep_tem, _sem_points, _wafer_mask
from .errors import AlignmentError, ConditionError, DataError, ProgressThrottle, check_cancel
from .rows import WHERE_ATTR, carried_where, cells_in, rows_words, where_key, where_of, where_sets
from .features import LOCAL_FRAME, add_local_coords, position_grid
from .schema import (CAREAREA, COL, DIE_KEYS, LOTID, ORD, ROW, SOURCEID, SRCROW, STRUCTURE, TEM, WAFERID, XINDEX,
                     XLOCAL, YINDEX, YLOCAL, map_text, normalize_carearea, sort_careareas, to_float)

TEM_PRED = "TEM_PRED"
TEM_PRED_DIE = "TEM_PRED_DIE"
TEM_DIE = "TEM_DIE"
RESIDUAL = "RESIDUAL"
RESIDUAL_DIE = "RESIDUAL_DIE"
HAS_TEM = "HAS_TEM"
SEEN = "SEEN"
SOURCE_COL = "SOURCE"
# the columns appended after the file's own, always in this order (contracts 1.6, D-28)
APPENDED = [TEM_PRED, TEM_PRED_DIE, TEM, TEM_DIE, RESIDUAL, RESIDUAL_DIE, STRUCTURE, ORD, ROW, COL, HAS_TEM, SEEN,
            SOURCE_COL]
ORIG_SUFFIX = "_orig"


def _keys(frame: pd.DataFrame) -> pd.DataFrame:
    out = pd.DataFrame({LOTID: frame[LOTID].astype(str).to_numpy(), WAFERID: frame[WAFERID].astype(str).to_numpy(),
                        XINDEX: pd.to_numeric(frame[XINDEX]).to_numpy().astype(np.int64),
                        YINDEX: pd.to_numeric(frame[YINDEX]).to_numpy().astype(np.int64)})
    return out


def _lookup(left: pd.DataFrame, right: pd.DataFrame, on: List[str], cols: List[str]) -> pd.DataFrame:
    """`right[cols]` for each row of `left` (left order kept; NaN where none); right is unique on `on`."""
    m = left[on].reset_index(drop=True).merge(right[on + cols], on=on, how="left")
    return m[cols]


# W3-data-predict-time: the joins of the output are made on die numbers. Each frame's rows get the number of their
# die (the dies as _keys spells them, numbered in the order they first come), and a join on the die keys becomes a
# join of a few hundred dies plus an integer lookup per row (it was a merge on two text and two integer columns of
# 118,890 rows, seven times a csv).

def _die_ids(frame: pd.DataFrame) -> Tuple[np.ndarray, pd.DataFrame]:
    """(each row's die number, the dies: DIE_KEYS as _keys spells them, one row per number, in the order the
    rows first name them). Two raw keys _keys spells alike are one die."""
    n = len(frame)
    if n == 0:
        return np.zeros(0, dtype=np.int64), _keys(frame.iloc[:0]) if all(c in frame.columns for c in DIE_KEYS) \
            else pd.DataFrame({c: [] for c in DIE_KEYS})
    code = np.zeros(n, dtype=np.int64)
    span = 1
    for c in DIE_KEYS:
        k, u = pd.factorize(frame[c])
        w = len(u) + 1                   # -1 (a missing key) is a value of its own here
        span *= w
        if span > 2 ** 62:               # cannot happen with real dies; read them the long way
            whole = _keys(frame)
            ids = whole.groupby(DIE_KEYS, sort=False, observed=True).ngroup().to_numpy(dtype=np.int64)
            return ids, whole.drop_duplicates(DIE_KEYS).reset_index(drop=True)
        code = code * w + (np.asarray(k, dtype=np.int64) + 1)
    # numbered in the order of first appearance by a hash (np.unique's sort held the GIL 42 ms on 238,000 rows)
    inv, u = pd.factorize(code)
    inv = np.asarray(inv, dtype=np.int64)
    first = np.empty(len(u), dtype=np.int64)
    first[inv[::-1]] = np.arange(n - 1, -1, -1, dtype=np.int64)     # the last write is the first row
    raw = _keys(frame.iloc[first])
    canon = raw.groupby(DIE_KEYS, sort=False, observed=True).ngroup().to_numpy(dtype=np.int64)
    return canon[inv], raw.drop_duplicates(DIE_KEYS).reset_index(drop=True)


def _die_map(src: pd.DataFrame, dst: pd.DataFrame) -> np.ndarray:
    """For each die of `src` (a _die_ids dies frame) its number in `dst`, -1 where `dst` has no such die."""
    if not len(src):
        return np.zeros(0, dtype=np.int64)
    if not len(dst):
        return np.full(len(src), -1, dtype=np.int64)
    at = pd.MultiIndex.from_frame(dst[DIE_KEYS]).get_indexer(pd.MultiIndex.from_frame(src[DIE_KEYS]))
    return np.asarray(at, dtype=np.int64)


def _code_of(cols: List[np.ndarray], spans: List[Tuple[int, int]]) -> np.ndarray:
    out = np.zeros(len(cols[0]), dtype=np.int64)
    for a, (lo, w) in zip(cols, spans):
        out = out * w + (np.asarray(a, dtype=np.int64) - lo)
    return out


def _match(left: List[np.ndarray], right: List[np.ndarray]) -> np.ndarray:
    """The row of `right` equal to each row of `left` on integer columns (right unique on them), -1 where none.
    A left value outside right's range matches nothing."""
    n = len(left[0])
    if n == 0 or len(right[0]) == 0:
        return np.full(n, -1, dtype=np.int64)
    spans, ok = [], np.ones(n, dtype=bool)
    for a, b in zip(left, right):
        lo, hi = int(np.min(b)), int(np.max(b))
        spans.append((lo, hi - lo + 1))
        ok &= (a >= lo) & (a <= hi)
    size = 1
    for _lo, w in spans:
        size *= w
    if size > 2 ** 62:
        raise DataError("The output's keys are out of range.")
    at = np.full(n, -1, dtype=np.int64)
    if ok.any():
        idx = pd.Index(_code_of(right, spans)).get_indexer(_code_of([a[ok] for a in left], spans))
        at[ok] = idx
    return at


def _match_ids(left: List[np.ndarray], right_ids: np.ndarray, right_rest: List[np.ndarray]) -> np.ndarray:
    """_match with the right rows' die numbers first: right rows of a die the left does not hold (-1) are left
    out (they could repeat on the other columns); the index is into the whole right."""
    keep = np.flatnonzero(right_ids >= 0)
    if not len(keep):
        return np.full(len(left[0]), -1, dtype=np.int64)
    at = _match(left, [right_ids[keep]] + [np.asarray(a)[keep] for a in right_rest])
    return np.where(at >= 0, keep[np.clip(at, 0, None)], -1)


def _take(values: np.ndarray, at: np.ndarray, fill) -> np.ndarray:
    """values[at], `fill` where at is -1."""
    if not len(values):
        return np.full(len(at), fill, dtype=values.dtype if fill == -1 else np.float64)
    return np.where(at >= 0, values[np.clip(at, 0, None)], fill)


def _ids_in(frame: pd.DataFrame, dies: pd.DataFrame) -> np.ndarray:
    """Each row's die number in `dies` (a _die_ids dies frame), -1 for a die `dies` does not hold."""
    own, own_dies = _die_ids(frame)
    m = _die_map(own_dies, dies)
    return m[own] if len(own) else own


def _by_die(values: np.ndarray, ids: np.ndarray, n_dies: int, how: str) -> np.ndarray:
    """One value per die number 0..n_dies-1 from the rows (ids -1 left out): the mean of the finite values as
    pandas' groupby mean gives it (NaN without one), or the first row's value ('first', as drop_duplicates)."""
    on = ids >= 0
    if how == "first":
        out = np.full(n_dies, np.nan, dtype=object) if values.dtype == object else np.full(n_dies, np.nan)
        if on.any():
            u, first = np.unique(ids[on], return_index=True)
            out[u] = values[on][first]
        return out
    out = np.full(n_dies, np.nan)
    if on.any():
        s = pd.Series(np.asarray(values, dtype=np.float64)[on]).groupby(ids[on], observed=True).mean()
        out[s.index.to_numpy(dtype=np.int64)] = s.to_numpy(dtype=np.float64)
    return out


def _own_cells(prep: pd.DataFrame, aligned, owner: np.ndarray, rowv: np.ndarray, colv: np.ndarray) -> None:
    """E-155: on a collection, ROW and COL of each row become the numbers of its member csv's own grid, the
    same as in the output of that csv alone. The structure a row is paired with (ORD) is found on the frame's
    grid before this, against the predict table's frame numbers; only the written cell numbers change. Per
    member: its local coordinates from its own die pitch (add_local_coords on its rows alone, as loading the
    csv alone does), then per aligned group that placed rows of it, position_grid of the group's points in
    that member (the csv alone's tolerance from its own gaps). In place on rowv / colv."""
    if SOURCEID not in prep.columns or not len(prep) or not (owner >= 0).any():
        return
    src = prep[SOURCEID].to_numpy(dtype=np.int64)
    members = np.unique(src[owner >= 0])
    if len(np.unique(src)) < 2:
        return   # one member: the frame's grid is its own
    for did in members:
        pos = np.flatnonzero(src == did)
        mine = prep.iloc[pos].drop(columns=[XLOCAL, YLOCAL]).reset_index(drop=True)
        mine.attrs.pop(LOCAL_FRAME, None)     # its own pitch, as the csv alone (not a collection's carried frame)
        mine, _ = add_local_coords(mine)
        own = owner[pos]
        rv, cv = rowv[pos], colv[pos]
        for gi in np.unique(own[own >= 0]):
            pts, _grid = position_grid(_sem_points(mine, aligned[int(gi)], []))
            at = pts.index.to_numpy()
            sel = own[at] == gi
            rv[at[sel]] = pts[ROW].to_numpy(dtype=np.int64)[sel]
            cv[at[sel]] = pts[COL].to_numpy(dtype=np.int64)[sel]
        rowv[pos], colv[pos] = rv, cv


class _Placed(object):
    """What build_predict_table read of its frame (W3-data-predict-time): the frame as _prep_sem made it (XLOCAL,
    YLOCAL, the die keys as text and integers), the features, the location groups and each aligned group's
    _GroupData (its points with ROW and COL, its grid). `inference_output(predict_table=)` reads them instead of
    computing them again when it is given the same frame object (`of`), all of whose rows are in the care area."""

    def __init__(self, df: pd.DataFrame, features: List[str], sem: pd.DataFrame, groups, data) -> None:
        import weakref
        self._ref = weakref.ref(df)
        self.n_rows = int(len(df))
        self.columns = tuple(df.columns)
        self.features = list(features)
        self.sem = sem
        self.groups = list(groups)
        self.data = dict(data)

    def of(self, df: pd.DataFrame, features: List[str]) -> bool:
        return self._ref() is df and len(df) == self.n_rows and tuple(df.columns) == self.columns and \
            [f for f in features if f in df.columns] == self.features


def _placed_of(predict_table, df: pd.DataFrame, features) -> Optional[_Placed]:
    placed = getattr(predict_table, "_placed", None) if predict_table is not None else None
    if isinstance(placed, _Placed) and placed.of(df, list(features)):
        return placed
    return None


def _structure_names(ordv: np.ndarray, names: Dict[int, str], pstruct: Dict[int, str]) -> np.ndarray:
    """STRUCTURE per row: the TEM dataset's name of its ordinal, else the predicted frame's, '' off the series."""
    if not len(ordv):
        return np.zeros(0, dtype=object)
    u, inv = np.unique(ordv, return_inverse=True)
    words = np.array([names.get(int(o_), pstruct.get(int(o_), "")) if o_ >= 0 else "" for o_ in u], dtype=object)
    return words[inv.reshape(-1)]


def _row_predictions(sem: pd.DataFrame, features, predicted: pd.DataFrame, t, n: int, names: Dict[int, str],
                     alignments, wafer_alignments, warnings: List[str], placed: Optional[_Placed] = None,
                     row_dies: Optional[Tuple[np.ndarray, pd.DataFrame]] = None,
                     pred_ids: Optional[np.ndarray] = None) -> pd.DataFrame:
    """Per row of `sem` (its order): TEM_PRED, ORD, ROW, COL, STRUCTURE of the structure the row belongs to.
    `placed`: build_predict_table's reading of the same rows (sem's index from 0); `row_dies`: _die_ids(sem)."""
    N = len(sem)
    pred = np.full(N, np.nan)
    ordv = np.full(N, -1, dtype=np.int64)
    rowv = np.full(N, -1, dtype=np.int64)
    colv = np.full(N, -1, dtype=np.int64)
    done = np.zeros(N, dtype=bool)
    out = pd.DataFrame({TEM_PRED: pred})
    if N == 0 or not (alignments or wafer_alignments):
        out[ORD], out[ROW], out[COL] = ordv, rowv, colv
        out[STRUCTURE] = ""
        return out
    alignments = dict(alignments or {})
    wafer_alignments = dict(wafer_alignments or {})
    if placed is not None:
        prep, groups = placed.sem, placed.groups
    else:
        prep, _feats, groups = _prep_sem(sem, features)
        prep = prep.reset_index(drop=True)
    aligned = [g for g in groups if g.key in alignments or any(g.key in d for d in wafer_alignments.values())]
    rid, dies = row_dies if row_dies is not None else _die_ids(prep)
    wafers = list(dies[[LOTID, WAFERID]].drop_duplicates().itertuples(index=False, name=None))
    nd = len(dies)
    # the predicted frame on the rows' die numbers (a die no row has is left out: it places nothing)
    pid = pred_ids if pred_ids is not None else _ids_in(predicted, dies)
    pord = pd.to_numeric(predicted[ORD]).to_numpy().astype(np.int64)
    ptp = pd.to_numeric(predicted[TEM_PRED], errors="coerce").to_numpy(dtype=np.float64)
    by_cell = None
    if ROW in predicted.columns and COL in predicted.columns:
        prow = pd.to_numeric(predicted[ROW]).to_numpy().astype(np.int64)
        pcol = pd.to_numeric(predicted[COL]).to_numpy().astype(np.int64)
        on = (prow >= 0) & (pid >= 0)
        k = pd.DataFrame({"d": pid[on], "r": prow[on], "c": pcol[on], TEM_PRED: ptp[on], ORD: pord[on]})
        by_cell = k.groupby(["d", "r", "c"], as_index=False, sort=False, observed=True).agg(
            **{TEM_PRED: (TEM_PRED, "mean"), ORD: (ORD, "first")})
    on = (pord >= 0) & (pid >= 0)
    by_ord = pd.DataFrame({"d": pid[on], ORD: pord[on], TEM_PRED: ptp[on]}).groupby(
        ["d", ORD], as_index=False, sort=False, observed=True)[TEM_PRED].mean()
    owner = np.full(N, -1, dtype=np.int64)   # the aligned group that placed each row
    for gi, g in enumerate(aligned):
        gd = placed.data.get(g.key) if placed is not None else None
        if gd is None:
            gd = _GroupData(prep, g, None, None)
        pts = gd.pts  # index: rows of prep
        idx = pts.index.to_numpy()
        fresh = ~done[idx]
        if not fresh.any():
            continue
        r = pts[ROW].to_numpy(dtype=np.int64)[fresh]
        c = pts[COL].to_numpy(dtype=np.int64)[fresh]
        idx = idx[fresh]
        rowv[idx], colv[idx] = r, c
        done[idx] = True
        owner[idx] = gi
        d = rid[idx]
        if gi == 0 and by_cell is not None:  # the anchor: the prediction of its own cell
            at = _match([d, r, c], [by_cell[k].to_numpy(dtype=np.int64) for k in ("d", "r", "c")])
            pred[idx] = _take(by_cell[TEM_PRED].to_numpy(dtype=np.float64), at, np.nan)
            ordv[idx] = _take(by_cell[ORD].to_numpy(dtype=np.int64), at, -1)
            continue
        # another aligned group: the structure its position is paired with, by its own spec per wafer
        o = np.full(len(idx), -1, dtype=np.int64)
        for sp, ws in _by_spec(g.key, wafers, alignments, wafer_alignments):
            if sp.kind != "series":
                continue
            try:
                sp = resolve_spec(sp, gd.grid)   # E-140: the structures the stored spec names, on this grid
                cells = gd.grid.series_cells(sp.axis, sp.index)
            except AlignmentError:
                continue
            m = len(cells)
            nsp = _n_for(sp, n, m)
            width = max(gd.grid.n_cols, 1)
            at = pd.Index([a * width + b for a, b in cells]).get_indexer(r * width + c)
            sel = (at >= 0) & (_wafer_mask(dies, ws)[d] if nd else np.zeros(len(d), dtype=bool))
            ordp = _ordinal(sp, np.clip(at, 0, None), nsp)
            o = np.where(sel & (ordp >= 0) & (ordp < nsp), ordp, o)
        at = _match([d, o], [by_ord["d"].to_numpy(dtype=np.int64), by_ord[ORD].to_numpy(dtype=np.int64)])
        got = _take(by_ord[TEM_PRED].to_numpy(dtype=np.float64), at, np.nan)
        pred[idx] = np.where(o >= 0, got, np.nan)
        ordv[idx] = o
    out[TEM_PRED] = pred
    _own_cells(prep, aligned, owner, rowv, colv)
    out[ORD], out[ROW], out[COL] = ordv, rowv, colv
    pstruct = {}
    if STRUCTURE in predicted.columns:
        ps = predicted[STRUCTURE].astype(str).to_numpy()
        on = (pord >= 0) & (ps != "")
        if on.any():
            u, first = np.unique(pord[on], return_index=True)
            pstruct = {int(o_): str(s_) for o_, s_ in zip(u, ps[on][first])}
    out[STRUCTURE] = _structure_names(ordv, names, pstruct)
    return out


def _read_text(path: str) -> pd.DataFrame:
    """The file's data rows as text, its own headers (deduplicated the way the loader reads them)."""
    _cols, delim, enc, _ = _csvio.read_head(path, 0)
    return pd.read_csv(path, sep=delim, encoding=enc, dtype=str, keep_default_na=False, na_filter=False,
                       skip_blank_lines=True)


# W3-data-predict-time: rows of the file read per call of the parser. Each block keeps only its care area's rows
# (the peak), and only the columns written are made text: the longest GIL hold of the read was 88 ms with every
# column, 24 ms with the 10 written ones (238,000 rows; 8,192-row blocks 18 ms but 0.405 s against 0.335 s)
TEXT_CHUNK_ROWS = 65536


def _read_kept(path: str, skip: set, keep_of) -> Tuple[pd.DataFrame, np.ndarray, int]:
    """(the file's data rows that `keep_of` keeps, as text, without the columns in `skip`; their row numbers among
    the file's data rows; the number of data rows). The same cells as `_read_text` then the selection: the parser
    reads only the columns written (a feature with values is never written, D-28), a block of rows at a time,
    and each block keeps its rows of the care area. `keep_of(block, first_row)` -> bool mask of the block's rows."""
    _cols, delim, enc, _ = _csvio.read_head(path, 0)
    opts = dict(sep=delim, encoding=enc, dtype=str, keep_default_na=False, na_filter=False, skip_blank_lines=True)
    header = list(pd.read_csv(path, nrows=0, **opts).columns)
    use = [i for i, c in enumerate(header) if c not in skip]
    want = [header[i] for i in use]
    parts, rows, n = [], [], 0
    try:
        if len(use) == len(header):
            reader = pd.read_csv(path, chunksize=TEXT_CHUNK_ROWS, **opts)
        else:
            reader = pd.read_csv(path, usecols=use, chunksize=TEXT_CHUNK_ROWS, **opts)
        with reader:
            for block in reader:
                if list(block.columns) != want:
                    raise ValueError("columns")
                keep = np.asarray(keep_of(block, n), dtype=bool)
                rows.append(np.flatnonzero(keep) + n)
                n += len(block)
                parts.append(block if keep.all() else block.loc[keep])
    except (ValueError, pd.errors.ParserError):
        # a file the column read does not read like the whole read (ragged rows): read it whole, as before
        text = _read_text(path)
        keep = np.asarray(keep_of(text, 0), dtype=bool)
        return text.loc[keep, [c for c in text.columns if c not in skip]].reset_index(drop=True), \
            np.flatnonzero(keep), int(len(text))
    if not parts:
        return pd.DataFrame({c: pd.Series([], dtype=object) for c in want}), np.zeros(0, dtype=np.int64), 0
    # one frame of its own (a block's row selection would be a view: the columns added to it later warn)
    text = pd.concat(parts, ignore_index=True)
    return text, np.concatenate(rows).astype(np.int64), n


def _has_number(cells: np.ndarray, missing=(-999.0,)) -> bool:
    """True when a cell of the text reads as a number that is not a missing value (load_sem_csv's default)."""
    v = to_float(pd.Series(cells, dtype=object)).to_numpy()
    ok = np.isfinite(v)
    for mv in missing:
        ok &= ~(np.abs(v - mv) <= 1e-9)
    return bool(ok.any())


def _check_stamp(stamp: Tuple[str, int, int], name: str) -> str:
    path, size, mtime = stamp
    if not path:
        raise DataError("The file of %s is not known: load the csv again to write its inference output." % name)
    try:
        st = os.stat(path)
    except OSError:
        raise DataError("%s cannot be read again for the inference output: %s is not there." % (name, path))
    if int(size) >= 0 and (int(st.st_size) != int(size) or int(st.st_mtime_ns) != int(mtime)):
        raise DataError("%s changed since it was loaded (size %d -> %d bytes, or its modification time): the "
                        "rows would not match; load it again first." % (name, int(size), int(st.st_size)))
    return path


def inference_output(sem, predicted: pd.DataFrame, die_predicted: Optional[pd.DataFrame] = None,
                     tem: Optional[pd.DataFrame] = None,
                     alignments: Optional[Dict[str, AlignmentSpec]] = None,
                     wafer_alignments=None, extra: Optional[Dict[str, Any]] = None,
                     cancel=None, progress=None, carearea: Optional[str] = None,
                     predict_table=None, where=None) -> pd.DataFrame:
    """One row per row of the original csv in the model's care area (contracts 1.6, D-28); on a collection
    one block per member, in member order. `predicted`: build_predict_table's frame with TEM_PRED (and,
    when the caller has it, SEEN per row, taken per die). `carearea`: the model's; None is the frame's
    only one. ROW and COL are the cell numbers of each row's own csv grid (E-155: a member's rows read the
    same as in the output of that csv alone, whatever else was selected); `predicted` keeps the numbers of
    the frame `sem` is (build_predict_table on the same frame), which only place the predictions.
    `predict_table` (W3-data-predict-time): the ModelTable build_predict_table returned for `sem.df` itself
    (the same frame object, every row in the care area, automatic tolerances, no facts): its local coordinates,
    groups and grids are read instead of computed again; the output is the same. Any other table is not read.
    `where` (D-48, W6-data-where-tidy): {column: values}, the scope's rows condition. The output then holds only the
    rows of the care area that `filter_rows(sem.df, where)` keeps (tested on the loaded frame, the project's column
    names), in the same order; the feature columns left out are those with a value in those rows. `sem.df` may be
    read under the same condition or with every row; read under another one (`attrs[WHERE_ATTR]`) it raises
    ConditionError naming both; a column the rows lack raises DataError. None or {}: every row of the care area,
    the output of before. attrs: warnings, columns_by_source (source -> its output columns), carearea; under a
    condition also WHERE_ATTR (`where_key`) and rows_not_kept (the care area's rows of the files the condition
    leaves out; the warning on other care areas counts only those)."""
    report = ProgressThrottle(progress)
    check_cancel(cancel)
    df = sem.df
    extra = dict(extra or {})
    warnings = []
    if TEM_PRED not in predicted.columns:
        raise DataError("The predicted frame has no %s column." % TEM_PRED)
    sets = where_sets(where)
    if sets:
        carried = carried_where(df)
        if carried and where_of(carried) != where_of(sets):
            raise ConditionError("inference_output: the rows were read on %s, and the output is asked on %s: read "
                                 "them under the same condition." % (rows_words(carried), rows_words(sets)))
        missing = [c for c in sets if c not in df.columns]
        if missing:
            raise DataError("where names %s, which the rows do not have." % ", ".join(missing))
    areas_col = map_text(df[CAREAREA], normalize_carearea) if CAREAREA in df.columns else \
        pd.Series([""] * len(df), index=df.index)
    areas = sort_careareas(areas_col.unique().tolist())
    if carearea is None:
        if len(areas) > 1:
            raise DataError("The csv has %d care areas (%s): name the one the model was trained on."
                            % (len(areas), ", ".join(areas)))
        ca = areas[0] if areas else ""
    else:
        ca = normalize_carearea(carearea)
    in_ca = (areas_col == ca).to_numpy()
    if in_ca.all() and isinstance(df.index, pd.RangeIndex) and df.index.start == 0 and df.index.step == 1:
        sub = df          # every row (one csv, one care area): read as it is, not copied
    else:
        sub = df.loc[in_ca].reset_index(drop=True)
    t, n, names = _prep_tem(tem)
    report(0.05, "Placing the predictions on the csv rows")
    placed = _placed_of(predict_table, df, list(sem.features)) if sub is df else None
    rid, dies = _die_ids(sub)
    nd = len(dies)
    pid = _ids_in(predicted, dies)
    per = _row_predictions(sub, list(sem.features), predicted, t, n, names, alignments, wafer_alignments, warnings,
                           placed=placed, row_dies=(rid, dies), pred_ids=pid)
    check_cancel(cancel)
    # die values: one per die of the rows, then per row by its die number (W3-data-predict-time)
    if die_predicted is not None:
        dpv = _by_die(pd.to_numeric(die_predicted[TEM_PRED], errors="coerce").to_numpy(dtype=np.float64),
                      _ids_in(die_predicted, dies), nd, "mean")
    else:
        o = pd.to_numeric(predicted[ORD]).to_numpy()
        on = (o >= 0) & ((o < n) if n > 0 else True)
        dpv = _by_die(pd.to_numeric(predicted[TEM_PRED], errors="coerce").to_numpy(dtype=np.float64),
                      np.where(on, pid, -1), nd, "mean")
    ordv = per[ORD].to_numpy(dtype=np.int64)
    if t is not None and len(t) and len(sub):
        tid = _ids_in(t, dies)
        tdie = _by_die(t[TEM].to_numpy(dtype=np.float64), tid, nd, "mean")
        # TEM per (die, ORD): the mean of its values, read at each row's (die, ORD)
        tk = t[ORD].to_numpy(dtype=np.int64)
        has = tid >= 0
        tstr = pd.DataFrame({"d": tid[has], ORD: tk[has], TEM: t[TEM].to_numpy(dtype=np.float64)[has]}).groupby(
            ["d", ORD], as_index=False, sort=False, observed=True)[TEM].mean()
        at = _match([rid, ordv], [tstr["d"].to_numpy(dtype=np.int64), tstr[ORD].to_numpy(dtype=np.int64)])
        tv = _take(tstr[TEM].to_numpy(dtype=np.float64), at, np.nan)
        tem_v = np.where(ordv >= 0, tv, np.nan)
        tdv = tdie[rid]
    else:
        tem_v = np.full(len(sub), np.nan)
        tdv = np.full(len(sub), np.nan)
    pred_die = dpv[rid] if len(sub) else np.zeros(0)
    pv = per[TEM_PRED].to_numpy(dtype=np.float64)
    vals = pd.DataFrame({TEM_PRED: pv, TEM_PRED_DIE: pred_die, TEM: tem_v, TEM_DIE: tdv, RESIDUAL: tem_v - pv,
                         RESIDUAL_DIE: tdv - pred_die, STRUCTURE: per[STRUCTURE].to_numpy()})
    for c, v in ((ORD, ordv), (ROW, per[ROW].to_numpy(dtype=np.int64)), (COL, per[COL].to_numpy(dtype=np.int64))):
        vals[c] = pd.arrays.IntegerArray(np.where(v >= 0, v, 0).astype(np.int64), v < 0)
    vals[HAS_TEM] = pd.arrays.IntegerArray(np.isfinite(tdv).astype(np.int64), np.zeros(len(tdv), dtype=bool))
    if SEEN in predicted.columns and len(sub):
        sv = _by_die(predicted[SEEN].astype(str).to_numpy().astype(object), pid, nd, "first")
        vals[SEEN] = pd.Series(sv[rid], dtype=object).fillna("").astype(str).to_numpy()
    else:
        vals[SEEN] = ""
    vals[SRCROW] = sub[SRCROW].to_numpy(dtype=np.int64) if SRCROW in sub.columns else np.arange(len(sub))
    src_of = sub[SOURCEID].to_numpy(dtype=np.int64) if SOURCEID in sub.columns else None
    if SRCROW not in sub.columns:
        raise DataError("The table has no %s column: it was loaded before the inference output existed; load "
                        "the csv again." % SRCROW)
    # D-48 (W6-data-where-tidy): under a condition only the kept rows are written. Every value above is per row or
    # per die of the loaded rows, so it is computed as without one and the rows the condition leaves out are dropped
    # here; `fsub` is what the feature columns are judged on (the rows written)
    fsub = sub
    srcrow_loaded = vals[SRCROW].to_numpy()          # every loaded row of the care area, kept or not
    src_loaded = src_of
    if sets:
        kept = np.ones(len(sub), dtype=bool)
        for col, allowed in sets.items():
            kept &= cells_in(sub[col], allowed)
        if not kept.all():
            vals = vals.loc[kept].reset_index(drop=True)
            src_of = src_of[kept] if src_of is not None else None
            fsub = sub.loc[kept]

    # the files, read again as text. A feature column of a file is left out only where it has a value in the
    # rows written; one with no valid value there (all empty or -999) is the file's column, written back as
    # it is (D-28: no column of the file is lost unless it is a feature with values)
    source_names = dict(getattr(sem, "source_names", {}) or {})
    in_frame = {}   # source column -> project column of the frame
    for p in sem.features:
        if p in sub.columns:
            in_frame[source_names.get(p, p)] = p
    other_feats = {s for p, s in source_names.items() if s not in in_frame} | \
        {p for p in sem.features if p not in sub.columns and p not in source_names}
    # the feature columns with a value, per source (one column at a time: a short hold of the GIL each)
    fcols = list(in_frame.values())
    if src_of is None or not len(fsub):
        one = {p for p in fcols if bool(fsub[p].notna().any())}
        filled_of = {None: one}
    else:
        codes, uniq = pd.factorize(src_of)
        filled_of = {int(u): set() for u in uniq}
        for p in fcols:
            got = np.zeros(len(uniq), dtype=bool)
            nn = fsub[p].notna().to_numpy()
            if nn.any():
                got[np.unique(codes[nn])] = True
            for j in np.flatnonzero(got):
                filled_of[int(uniq[j])].add(p)

    def with_values(did) -> set:
        """Source names of the frame's feature columns with a value in this source's rows."""
        mine = filled_of.get(None) if src_of is None else filled_of.get(int(did))
        if mine is None:
            return set()
        return {s for s, p in in_frame.items() if p in mine}
    sources = list(sem.sources) or [(-1, os.path.splitext(os.path.basename(sem.path))[0])]
    files = list(getattr(sem, "files", []) or [])
    blocks, by_source = [], {}
    roles = sem.roles
    n_other = 0
    n_not_kept = 0
    srcrow_all = vals[SRCROW].to_numpy()
    for i, (did, name) in enumerate(sources):
        check_cancel(cancel)
        report(0.1 + 0.85 * i / float(max(len(sources), 1)), "Reading %s again" % name)
        stamp = files[i] if i < len(files) else (sem.path, -1, -1)
        path = _check_stamp(stamp, name)
        loaded = srcrow_all if src_of is None else srcrow_all[src_of == did]
        how = {"n_ca": 0}

        def in_ca(block, first, how=how, loaded_all=(srcrow_loaded if src_loaded is None
                                                      else srcrow_loaded[src_loaded == did])):
            if roles is not None and roles.carearea and roles.carearea in block.columns:
                how["ca"] = True
                return map_text(block[roles.carearea], normalize_carearea).to_numpy() == ca
            if ca == "":
                return np.ones(len(block), dtype=bool)
            how["rows"] = True       # the care area column is not found again: the loaded rows
            return np.isin(np.arange(first, first + len(block)), loaded_all)

        def keep_of(block, first, loaded=loaded, how=how):
            m = in_ca(block, first)
            if sets:
                # D-48: the rows of the care area the condition keeps (those of the frame kept, by row number)
                if first == 0:
                    how["n_ca"] = 0          # _read_kept's whole read after a block read starts again at 0
                how["n_ca"] += int(np.count_nonzero(m))
                m = m & np.isin(np.arange(first, first + len(block)), loaded)
            return m
        drop = with_values(did)
        block, rows_here, n_text = _read_kept(path, set(drop), keep_of)
        if how.get("rows"):
            warnings.append("%s: its care area column is not found again; only its loaded rows are written." % name)
        if sets:
            n_other += int(n_text - how["n_ca"])
            n_not_kept += int(how["n_ca"] - len(rows_here))
        else:
            n_other += int(n_text - len(rows_here))
        for c in other_feats:   # features not in the frame (left out of a collection): read from the text
            if c in block.columns and _has_number(block[c].to_numpy()):
                drop.add(c)
        cols = [c for c in block.columns if c not in drop]
        if len(cols) != len(block.columns):
            block = block[cols]
        if len(loaded) == len(rows_here) and np.array_equal(loaded, rows_here):
            # each loaded row once, in the file's order (one csv as loaded): the values as they stand
            app = vals if src_of is None else vals.loc[src_of == did]
        else:
            mine = vals if src_of is None else vals.loc[src_of == did]
            mine = mine.set_index(SRCROW)
            mine = mine.loc[~mine.index.duplicated()]
            app = mine.reindex(rows_here)
        clash = [c for c in cols if c in APPENDED or c in extra]
        if clash:
            block = block.rename(columns={c: c + ORIG_SUFFIX for c in clash})
            warnings.append("%s has column%s %s: renamed %s." % (name, "s" if len(clash) > 1 else "",
                                                                 ", ".join(clash),
                                                                 ", ".join(c + ORIG_SUFFIX for c in clash)))
        for c in APPENDED:
            if c == SOURCE_COL:
                block[c] = name
            elif c in (STRUCTURE, SEEN):
                block[c] = app[c].fillna("").astype(str).to_numpy()
            elif c in (ORD, ROW, COL, HAS_TEM):
                block[c] = app[c].astype("Int64").array
            else:
                block[c] = app[c].to_numpy(dtype=np.float64)
        for k, v in extra.items():
            block[str(k)] = v
        blocks.append(block)
        by_source[name] = list(block.columns)
    report(0.97, "Putting the output together")
    if len(blocks) == 1:
        out = blocks[0]
    else:
        out = pd.concat(blocks, ignore_index=True, sort=False)
    if n_other:
        warnings.append("%d row(s) of other care areas are not in the output (care area %s, decision D-27)."
                        % (n_other, ca or "(none)"))
    out.attrs["warnings"] = warnings
    out.attrs["columns_by_source"] = by_source
    out.attrs["carearea"] = ca
    if sets:
        out.attrs[WHERE_ATTR] = where_key(sets)
        out.attrs["rows_not_kept"] = n_not_kept
    report(1.0, "Inference output: %d rows" % len(out), force=True)
    return out


def _safe_name(name: str) -> str:
    bad = '<>:"/\\|?*'
    return "".join("_" if ch in bad or ord(ch) < 32 else ch for ch in str(name)).strip() or "csv"


def write_inference_csv(frame: pd.DataFrame, folder: str, split: str = "source", cancel=None,
                        progress=None) -> List[str]:
    """Write the inference output: split 'source' one `<csv name>_pred.csv` per csv (its own columns),
    'one' a single `predictions.csv`. utf-8 with BOM, missing as empty cells. Returns the paths."""
    if split not in ("source", "one"):
        raise DataError("split is 'source' or 'one', not %r." % (split,))
    report = ProgressThrottle(progress)
    try:
        os.makedirs(folder, exist_ok=True)
    except OSError as e:
        raise DataError("The folder %s cannot be made: %s" % (folder, e))
    if split == "one" or SOURCE_COL not in frame.columns:
        jobs = [("predictions.csv", frame)]
    else:
        by_source = frame.attrs.get("columns_by_source") or {}
        jobs = []
        src = frame[SOURCE_COL].astype(str)
        for name in pd.unique(src):
            part = frame.loc[(src == name).to_numpy()]
            cols = by_source.get(name) or list(frame.columns)
            jobs.append(("%s_pred.csv" % _safe_name(name), part[[c for c in cols if c in part.columns]]))
    paths = []
    for i, (fname, part) in enumerate(jobs):
        check_cancel(cancel)
        report(i / float(len(jobs)), "Writing %s" % fname)
        target = os.path.join(folder, fname)
        tmp = target + ".%d.tmp" % os.getpid()
        try:
            part.to_csv(tmp, index=False, encoding="utf-8-sig", na_rep="")
            os.replace(tmp, target)
        except OSError as e:
            raise DataError("%s cannot be written: %s" % (target, e))
        finally:
            if os.path.exists(tmp):
                try:
                    os.remove(tmp)
                except OSError:
                    pass
        paths.append(target)
    report(1.0, "Wrote %d file(s)" % len(paths), force=True)
    return paths
