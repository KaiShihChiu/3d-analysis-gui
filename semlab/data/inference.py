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
from .errors import AlignmentError, DataError, ProgressThrottle, check_cancel
from .features import add_local_coords, position_grid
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


def _row_predictions(sem: pd.DataFrame, features, predicted: pd.DataFrame, t, n: int, names: Dict[int, str],
                     alignments, wafer_alignments, warnings: List[str]) -> pd.DataFrame:
    """Per row of `sem` (its order): TEM_PRED, ORD, ROW, COL, STRUCTURE of the structure the row belongs to."""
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
    prep, feats, groups = _prep_sem(sem, features)
    prep = prep.reset_index(drop=True)
    aligned = [g for g in groups if g.key in alignments or any(g.key in d for d in wafer_alignments.values())]
    wafers = list(prep[[LOTID, WAFERID]].drop_duplicates().itertuples(index=False, name=None))
    p = predicted.copy()
    pk = _keys(p)
    for c in DIE_KEYS:
        p[c] = pk[c].to_numpy()
    p[ORD] = pd.to_numeric(p[ORD]).astype(np.int64)
    p[TEM_PRED] = pd.to_numeric(p[TEM_PRED], errors="coerce").astype(np.float64)
    by_cell = None
    if ROW in p.columns and COL in p.columns:
        by_cell = p.loc[p[ROW] >= 0].groupby(DIE_KEYS + [ROW, COL], as_index=False, observed=True).agg(
            **{TEM_PRED: (TEM_PRED, "mean"), ORD: (ORD, "first")})
    by_ord = p.loc[p[ORD] >= 0].groupby(DIE_KEYS + [ORD], as_index=False, observed=True)[TEM_PRED].mean()
    owner = np.full(N, -1, dtype=np.int64)   # the aligned group that placed each row
    for gi, g in enumerate(aligned):
        gd = _GroupData(prep, g, None, None)
        pts = gd.pts  # index: rows of prep
        idx = pts.index.to_numpy()
        fresh = ~done[idx]
        if not fresh.any():
            continue
        pts = pts.loc[fresh]
        idx = idx[fresh]
        r = pts[ROW].to_numpy(dtype=np.int64)
        c = pts[COL].to_numpy(dtype=np.int64)
        rowv[idx], colv[idx] = r, c
        done[idx] = True
        owner[idx] = gi
        keys = _keys(pts)
        if gi == 0 and by_cell is not None:  # the anchor: the prediction of its own cell
            keys[ROW], keys[COL] = r, c
            got = _lookup(keys, by_cell, DIE_KEYS + [ROW, COL], [TEM_PRED, ORD])
            pred[idx] = got[TEM_PRED].to_numpy(dtype=np.float64)
            ordv[idx] = got[ORD].fillna(-1).to_numpy().astype(np.int64)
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
            sel = (at >= 0) & _wafer_mask(keys, ws)
            ordp = _ordinal(sp, np.clip(at, 0, None), nsp)
            o = np.where(sel & (ordp >= 0) & (ordp < nsp), ordp, o)
        keys[ORD] = o
        got = _lookup(keys, by_ord, DIE_KEYS + [ORD], [TEM_PRED])
        pred[idx] = np.where(o >= 0, got[TEM_PRED].to_numpy(dtype=np.float64), np.nan)
        ordv[idx] = o
    out[TEM_PRED] = pred
    _own_cells(prep, aligned, owner, rowv, colv)
    out[ORD], out[ROW], out[COL] = ordv, rowv, colv
    pstruct = {}
    if STRUCTURE in p.columns:
        for o_, s_ in p.loc[(p[ORD] >= 0) & (p[STRUCTURE].astype(str) != ""), [ORD, STRUCTURE]] \
                .drop_duplicates(ORD).itertuples(index=False, name=None):
            pstruct[int(o_)] = str(s_)
    out[STRUCTURE] = [names.get(int(o_), pstruct.get(int(o_), "")) if o_ >= 0 else "" for o_ in ordv]
    return out


def _read_text(path: str) -> pd.DataFrame:
    """The file's data rows as text, its own headers (deduplicated the way the loader reads them)."""
    _cols, delim, enc, _ = _csvio.read_head(path, 0)
    return pd.read_csv(path, sep=delim, encoding=enc, dtype=str, keep_default_na=False, na_filter=False,
                       skip_blank_lines=True)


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
                     cancel=None, progress=None, carearea: Optional[str] = None) -> pd.DataFrame:
    """One row per row of the original csv in the model's care area (contracts 1.6, D-28); on a collection
    one block per member, in member order. `predicted`: build_predict_table's frame with TEM_PRED (and,
    when the caller has it, SEEN per row, taken per die). `carearea`: the model's; None is the frame's
    only one. ROW and COL are the cell numbers of each row's own csv grid (E-155: a member's rows read the
    same as in the output of that csv alone, whatever else was selected); `predicted` keeps the numbers of
    the frame `sem` is (build_predict_table on the same frame), which only place the predictions.
    attrs: warnings, columns_by_source (source -> its output columns), carearea."""
    report = ProgressThrottle(progress)
    check_cancel(cancel)
    df = sem.df
    extra = dict(extra or {})
    warnings = []
    if TEM_PRED not in predicted.columns:
        raise DataError("The predicted frame has no %s column." % TEM_PRED)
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
    sub = df.loc[(areas_col == ca).to_numpy()].reset_index(drop=True)
    t, n, names = _prep_tem(tem)
    report(0.05, "Placing the predictions on the csv rows")
    per = _row_predictions(sub, list(sem.features), predicted, t, n, names, alignments, wafer_alignments, warnings)
    check_cancel(cancel)
    keys = _keys(sub) if len(sub) else pd.DataFrame({c: [] for c in DIE_KEYS})
    # die values
    pk = _keys(predicted)
    pdie = predicted.assign(**{c: pk[c].to_numpy() for c in DIE_KEYS})
    pdie[TEM_PRED] = pd.to_numeric(pdie[TEM_PRED], errors="coerce").astype(np.float64)
    if die_predicted is not None:
        dk = _keys(die_predicted)
        dpv = dk.assign(**{TEM_PRED_DIE: pd.to_numeric(die_predicted[TEM_PRED], errors="coerce").to_numpy()})
        dpv = dpv.groupby(DIE_KEYS, as_index=False, observed=True)[TEM_PRED_DIE].mean()
    else:
        o = pd.to_numeric(pdie[ORD]).to_numpy()
        on = (o >= 0) & ((o < n) if n > 0 else True)
        dpv = pdie.loc[on].groupby(DIE_KEYS, as_index=False, observed=True)[TEM_PRED].mean().rename(columns={TEM_PRED: TEM_PRED_DIE})
    seen = None
    if SEEN in predicted.columns:
        seen = pdie.assign(**{SEEN: predicted[SEEN].astype(str).to_numpy()}).drop_duplicates(DIE_KEYS)[DIE_KEYS + [SEEN]]
    if t is not None and len(t):
        tdie = t.groupby(DIE_KEYS, as_index=False, observed=True)[TEM].mean().rename(columns={TEM: TEM_DIE})
        tstr = t.groupby(DIE_KEYS + [ORD], as_index=False, observed=True)[TEM].mean()
    else:
        tdie = pd.DataFrame({c: pd.Series([], dtype=object if c in (LOTID, WAFERID) else np.int64) for c in DIE_KEYS})
        tdie[TEM_DIE] = pd.Series([], dtype=np.float64)
        tstr = None
    vals = pd.DataFrame({TEM_PRED: per[TEM_PRED].to_numpy()})
    vals[TEM_PRED_DIE] = _lookup(keys, dpv, DIE_KEYS, [TEM_PRED_DIE])[TEM_PRED_DIE].to_numpy(dtype=np.float64)
    ordv = per[ORD].to_numpy(dtype=np.int64)
    if tstr is not None and len(sub):
        k2 = keys.copy()
        k2[ORD] = ordv
        tv = _lookup(k2, tstr, DIE_KEYS + [ORD], [TEM])[TEM].to_numpy(dtype=np.float64)
        vals[TEM] = np.where(ordv >= 0, tv, np.nan)
    else:
        vals[TEM] = np.full(len(sub), np.nan)
    tdv = _lookup(keys, tdie, DIE_KEYS, [TEM_DIE])[TEM_DIE].to_numpy(dtype=np.float64) if len(sub) else np.zeros(0)
    vals[TEM_DIE] = tdv
    vals[RESIDUAL] = vals[TEM] - vals[TEM_PRED]
    vals[RESIDUAL_DIE] = vals[TEM_DIE] - vals[TEM_PRED_DIE]
    vals[STRUCTURE] = per[STRUCTURE].to_numpy()
    vals[ORD] = pd.array(np.where(ordv >= 0, ordv, 0), dtype="Int64")
    vals.loc[ordv < 0, ORD] = pd.NA
    for c in (ROW, COL):
        v = per[c].to_numpy(dtype=np.int64)
        vals[c] = pd.array(v, dtype="Int64")
        vals.loc[v < 0, c] = pd.NA
    vals[HAS_TEM] = pd.array(np.isfinite(tdv).astype(np.int64), dtype="Int64")
    if seen is not None and len(sub):
        vals[SEEN] = _lookup(keys, seen, DIE_KEYS, [SEEN])[SEEN].fillna("").astype(str).to_numpy()
    else:
        vals[SEEN] = ""
    vals[SRCROW] = sub[SRCROW].to_numpy(dtype=np.int64) if SRCROW in sub.columns else np.arange(len(sub))
    src_of = sub[SOURCEID].to_numpy(dtype=np.int64) if SOURCEID in sub.columns else None
    if SRCROW not in sub.columns:
        raise DataError("The table has no %s column: it was loaded before the inference output existed; load "
                        "the csv again." % SRCROW)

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
    valid = sub[list(in_frame.values())].notna()
    has_val = valid.groupby(src_of, observed=True).any() if src_of is not None else valid.any()

    def with_values(did) -> set:
        """Source names of the frame's feature columns with a value in this source's rows."""
        if src_of is None:
            row = has_val
        elif did in has_val.index:
            row = has_val.loc[did]
        else:
            return set()
        return {s for s, p in in_frame.items() if bool(row[p])}
    sources = list(sem.sources) or [(-1, os.path.splitext(os.path.basename(sem.path))[0])]
    files = list(getattr(sem, "files", []) or [])
    blocks, by_source = [], {}
    roles = sem.roles
    n_other = 0
    for i, (did, name) in enumerate(sources):
        check_cancel(cancel)
        report(0.1 + 0.85 * i / float(max(len(sources), 1)), "Reading %s again" % name)
        stamp = files[i] if i < len(files) else (sem.path, -1, -1)
        path = _check_stamp(stamp, name)
        text = _read_text(path)
        if roles is not None and roles.carearea and roles.carearea in text.columns:
            tca = map_text(text[roles.carearea], normalize_carearea).to_numpy()
            keep = tca == ca
        elif ca == "":
            keep = np.ones(len(text), dtype=bool)
        else:
            keep = np.zeros(len(text), dtype=bool)
            mine = vals[SRCROW].to_numpy() if src_of is None else vals[SRCROW].to_numpy()[src_of == did]
            keep[mine[mine < len(text)]] = True
            warnings.append("%s: its care area column is not found again; only its loaded rows are written." % name)
        n_other += int((~keep).sum())
        drop = with_values(did)
        for c in other_feats:   # features not in the frame (left out of a collection): read from the text
            if c in text.columns and _has_number(text[c].to_numpy()[keep]):
                drop.add(c)
        cols = [c for c in text.columns if c not in drop]
        block = text.loc[keep, cols].copy()
        rows_here = np.flatnonzero(keep)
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
        block = block.reset_index(drop=True)
        for c in APPENDED:
            if c == SOURCE_COL:
                block[c] = name
            elif c in (STRUCTURE, SEEN):
                block[c] = app[c].fillna("").astype(str).to_numpy()
            elif c in (ORD, ROW, COL, HAS_TEM):
                block[c] = pd.array(app[c].to_numpy(), dtype="Int64")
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
