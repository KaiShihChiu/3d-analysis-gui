"""Rows kept by metadata (contracts 1.6 "Rows kept by metadata", decision D-44; W5-data-meta-filter).

`filter_rows(df, where)` keeps the rows whose cell in every named column is one of the values given for it.
Cells and values are compared as text, as lot and wafer cells are (`schema.normalize_wafer_text`: stripped, a
whole number written `3.0` is `3`, a missing cell is ''). The loads (`Workspace.load_sem_collection`,
`load_sem_member`, `load_sem_dataset`) apply the same test member by member where the care area is kept, and
`Workspace.meta_values` counts the cells in the same text."""
from typing import Any, Dict, Mapping, Sequence, Set

import numpy as np
import pandas as pd

from .errors import DataError
from .schema import normalize_wafer_text


def where_sets(where: Any) -> Dict[str, Set[str]]:
    """`where` as {column: the set of its values' texts}; None or an empty mapping gives {}. A single text (or
    number) given for a column is one value. DataError when `where` is not a mapping."""
    if where is None:
        return {}
    if not isinstance(where, Mapping):
        raise DataError("where is a mapping of column -> values (e.g. {'RECIPE': ['A']}), not %s."
                        % type(where).__name__)
    out = {}
    for col, vals in where.items():
        if vals is None or isinstance(vals, (str, bytes)) or not isinstance(vals, (Sequence, set, frozenset,
                                                                                    np.ndarray, pd.Index,
                                                                                    pd.Series)):
            vals = [vals]
        out[str(col)] = {normalize_wafer_text(v) for v in vals}
    return out


def where_key(sets: Dict[str, Set[str]]) -> list:
    """A stable, JSON-able form of `where_sets(...)` (columns and values sorted), for file names."""
    return [[c, sorted(sets[c])] for c in sorted(sets)]


def cells_in(values: Any, allowed: Set[str]) -> np.ndarray:
    """Boolean mask: the cells of `values` (a column) whose text is in `allowed`. Each distinct value is turned
    into text once (a categorical column by its categories)."""
    s = values if isinstance(values, pd.Series) else pd.Series(values)
    n = len(s)
    if n == 0:
        return np.zeros(0, dtype=bool)
    codes, uniq = pd.factorize(s, sort=False)
    codes = np.asarray(codes)
    ok = np.fromiter((normalize_wafer_text(u) in allowed for u in uniq), dtype=bool, count=len(uniq))
    out = np.full(n, "" in allowed, dtype=bool)        # a missing cell reads as ''
    known = codes >= 0
    out[known] = ok[codes[known]]
    return out


def filter_rows(df: pd.DataFrame, where: Mapping[str, Sequence[str]]) -> pd.DataFrame:
    """The rows of `df` whose cell in every column `where` names is one of the values given for it (contracts
    1.6). Cells and values are compared as text, a whole number written `3.0` being `3` as for lot and wafer; a
    missing cell is ''. A column the frame lacks raises DataError naming it; an empty mapping (or None) returns
    `df` itself. The index and `df.attrs` (the carried local frame of a few-row load among them) are kept.
    Apply it where the care area is chosen: before build_model_table, build_die_table and the alignment's
    points, never after. [thread]"""
    sets = where_sets(where)
    if not sets:
        return df
    missing = [c for c in sets if c not in df.columns]
    if missing:
        raise DataError("where names %s, which the rows do not have." % ", ".join(missing))
    keep = np.ones(len(df), dtype=bool)
    for col, allowed in sets.items():
        keep &= cells_in(df[col], allowed)
    out = df.loc[keep]
    out.attrs.update(df.attrs)
    return out
