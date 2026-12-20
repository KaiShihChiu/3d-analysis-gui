"""TEM on the rows of one csv (W9-data-tem-by-row, answers E-535): the TEM value each csv row (SRCROW) is paired with
under the alignment in use, NaN where it is not paired, and the rows on which a list of columns and TEM all have a
value. The arithmetic is here; `Workspace.tem_by_row` and `Workspace.tem_common_rows` feed it from the caches the tables
use (the csv's site book, the collection facts, the stored alignments, the kept position features)."""
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from .dataset import _by_spec, _on_grid
from .align import spec_positions
from .schema import COL, DIE_KEYS, LOTID, ORD, ROW, SRCROW, TEM, WAFERID, XINDEX, YINDEX

__all__ = ["TemRows", "tem_on_rows"]


@dataclass
class TemRows:
    """The rows (SRCROW) of one csv and care area on which every asked column and TEM have a value.
    `rows`: a frame indexed by SRCROW with the columns asked, in their order, and `TEM`; no row when `n` is 0.
    `n`: its number of rows, the one number to say ("n = 412 positions with TEM"). `reason`: '' or why there is no
    TEM to compare with ("No TEM is chosen.", "No alignment is in use ...", "The TEM ... is of another csv ...",
    "The alignment places no TEM ...") or, when TEM is there, why no row has them all. `counts`: {column: rows where
    it has a value, 'TEM': rows with TEM}; `with_tem`: {column: rows where it and TEM have a value} (what the
    column alone would count). `alignment`: [(group key, label, origin)] of the alignment in use. `where`
    (W14-data-rows-level2, D-48): the rows condition the rows were read under, `rows.where_key` form ([] for every row
    of the care area); `where_words` says it in words ("every row" or "SITE = 1, 2, 3")."""
    rows: pd.DataFrame
    n: int
    reason: str = ""
    columns: List[str] = field(default_factory=list)
    counts: Dict[str, int] = field(default_factory=dict)
    with_tem: Dict[str, int] = field(default_factory=dict)
    alignment: List[Tuple[str, str, str]] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    where: List[Any] = field(default_factory=list)

    def __bool__(self) -> bool:
        return self.n > 0

    @property
    def where_words(self) -> str:
        from .rows import where_words
        return where_words(self.where)


def _norm_tem(tem: pd.DataFrame) -> pd.DataFrame:
    t = tem[DIE_KEYS + [ORD, TEM]].copy()
    t[LOTID] = t[LOTID].astype(str)
    t[WAFERID] = t[WAFERID].astype(str)
    t[XINDEX] = pd.to_numeric(t[XINDEX]).astype(np.int64)
    t[YINDEX] = pd.to_numeric(t[YINDEX]).astype(np.int64)
    t[ORD] = pd.to_numeric(t[ORD]).astype(np.int64)
    t[TEM] = pd.to_numeric(t[TEM], errors="coerce").astype(np.float64)
    return t.sort_values(DIE_KEYS + [ORD], kind="mergesort").reset_index(drop=True)


def tem_on_rows(book: pd.DataFrame, groups: Sequence[Any], grid_of, alignments: Dict[str, Any],
                overrides: Dict[Tuple[str, str], Dict[str, Any]], tem: pd.DataFrame,
                warnings: Optional[List[str]] = None) -> np.ndarray:
    """The TEM value of each row of `book` (the csv's rows of one care area: LOTID, WAFERID, XINDEX, YINDEX, ROW, COL,
    `group` = the key of the location group the row is a point of, '' for none), in its order; NaN for a row not
    paired. `groups`: the LocationGroups; `grid_of(key)`: the group's PositionGrid; `alignments` {group key: spec} and
    `overrides` {(lot, wafer): {group key: spec}} as the tables read them (the wafers spelled as the rows spell them).
    A series alignment pairs the TEM structure of ordinal j with the series' cell `spec_positions` names, as
    `build_model_table` does, and each row of that cell (a die, ROW, COL) takes its value; a die alignment (or a
    group of one value per die) gives each row of the die the mean of the die's TEM values. A row of a group with
    no alignment, or whose structure is outside the series, is NaN. `tem`: the long form (`Workspace.tem_for`)."""
    warnings = warnings if warnings is not None else []
    N = len(book)
    out = np.full(N, np.nan)
    if N == 0 or len(tem) == 0:
        return out
    t = _norm_tem(tem)
    n = int(t[ORD].max()) + 1
    t_wafer = (t[LOTID] + "|" + t[WAFERID]).to_numpy()
    t_keys = list(t[[LOTID, WAFERID]].drop_duplicates().itertuples(index=False, name=None))
    b_wafer = (book[LOTID].astype(str) + "|" + book[WAFERID].astype(str)).to_numpy()
    b_group = book["group"].to_numpy()
    for g in groups:
        has = g.key in alignments or any(g.key in d for d in overrides.values())
        if not has:
            continue
        in_group = b_group == g.key
        if not in_group.any():
            continue
        grid = None
        for sp, wafers in _by_spec(g.key, t_keys, alignments, overrides):
            names = ["%s|%s" % w for w in wafers]
            sel = np.isin(t_wafer, names)
            mine = np.flatnonzero(in_group & np.isin(b_wafer, names))
            if not sel.any() or not len(mine):
                continue
            sub = book.iloc[mine][DIE_KEYS + [ROW, COL]].copy()
            sub[LOTID] = sub[LOTID].astype(str)
            sub[WAFERID] = sub[WAFERID].astype(str)
            sub["_i"] = mine
            if g.kind == "single" or sp.kind == "die":
                dies = t.loc[sel].groupby(DIE_KEYS, sort=False, observed=True)[TEM].mean().rename(TEM).reset_index()
                m = sub.merge(dies, on=DIE_KEYS, how="left")
            else:
                if grid is None:
                    grid = grid_of(g.key)
                placed = _on_grid(g, sp, grid, warnings)
                if placed is None:
                    continue
                _, cells = placed
                pos = spec_positions(sp, n, len(cells))
                ts = t.loc[sel, DIE_KEYS + [ORD, TEM]]
                p = pos[ts[ORD].to_numpy()]
                ok = p >= 0
                cr = np.array([c[0] for c in cells], dtype=np.int64)
                cc = np.array([c[1] for c in cells], dtype=np.int64)
                cells_t = ts.loc[ok, DIE_KEYS + [TEM]].copy()
                cells_t[ROW] = cr[p[ok]]
                cells_t[COL] = cc[p[ok]]
                m = sub.merge(cells_t, on=DIE_KEYS + [ROW, COL], how="left")
            out[m["_i"].to_numpy(dtype=np.int64)] = m[TEM].to_numpy(dtype=np.float64)
    return out
