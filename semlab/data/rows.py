"""Rows kept by metadata (contracts 1.6 "Rows kept by metadata", decision D-44; W5-data-meta-filter).

`filter_rows(df, where)` keeps the rows whose cell in every named column is one of the values given for it.
Cells and values are compared as text, as lot and wafer cells are (`schema.normalize_wafer_text`: stripped, a
whole number written `3.0` is `3`, a missing cell is ''). The loads (`Workspace.load_sem_collection`,
`load_sem_member`, `load_sem_dataset`) apply the same test member by member where the care area is kept, and
`Workspace.meta_values` counts the cells in the same text.

D-48 (W6-data-scope-rows): the condition is part of the data scope, as the care area is, and every read a tab makes
takes it as one argument, `where=`. What a read gives under a condition carries it: a frame in
`df.attrs[WHERE_ATTR]` (the loads, `filter_rows`, the points of `CollectionFacts.feature_grid`), the collection's
facts in `CollectionFacts.where`, a stored alignment in its `where` column (`where_json`). All three hold
`where_key(where_sets(where))`, [] for every row."""
import json
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set

import numpy as np
import pandas as pd

from .errors import ConditionError, DataError
from .schema import normalize_wafer_text

# df.attrs key of the condition a frame was read under (`where_key` form; absent or [] for every row)
WHERE_ATTR = "semlab_where"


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
    # D-48: the frame says the condition it now meets (with one it already met: both, column by column)
    had = {str(c): set(v) for c, v in (df.attrs.get(WHERE_ATTR) or [])}
    for col, allowed in sets.items():
        had[col] = had[col] & allowed if col in had else set(allowed)
    out.attrs[WHERE_ATTR] = where_key(had)
    return out


# ------------------------------------------------------------------ D-48: the condition carried through the reads

def where_json(where: Any) -> str:
    """The text a stored record keeps of a condition: '' for every row, else the JSON of `where_key`."""
    sets = where_sets(where)
    return json.dumps(where_key(sets)) if sets else ""


def where_of(stored: Any) -> Dict[str, List[str]]:
    """A condition as {column: sorted values} ({} for every row), from what a record or a frame carries: the text of
    `where_json`, a `where_key` list, a mapping, or None / ''. Text that does not read is {}."""
    if stored is None or (isinstance(stored, str) and not stored.strip()):
        return {}
    if isinstance(stored, str):
        try:
            stored = json.loads(stored)
        except ValueError:
            return {}
    if isinstance(stored, Mapping):
        return {c: sorted(v) for c, v in where_sets(stored).items()}
    try:
        return {str(c): sorted(str(x) for x in v) for c, v in stored}
    except (TypeError, ValueError):
        return {}


def same_where(a: Any, b: Any) -> bool:
    """Whether two conditions (any form `where_of` reads) keep the same rows by their text: the same columns,
    each with the same values."""
    return where_of(a) == where_of(b)


def carried_where(df: Any) -> Optional[list]:
    """The condition a frame says it was read under (`df.attrs[WHERE_ATTR]`), None when it says none."""
    got = getattr(df, "attrs", {}).get(WHERE_ATTR) if df is not None else None
    return list(got) if got is not None else None


def check_facts_where(facts: Any, where: Any, what: str) -> None:
    """D-48 (W6-data-where-tidy, main's answer to E-428): the collection's facts (or a plan) given with a condition
    were built under the same one (`Workspace.collection_facts(..., where=)`, `same_where`); facts of every row go
    with no condition (None or {}) only. Anything else is the caller's mistake, whose numbers would belong to
    neither condition: ConditionError (a ValueError and a DataError) naming both. The D-44 path (facts of every
    row with a condition) is refused since W6-data-where-tidy."""
    if facts is None:
        return
    fw = list(getattr(facts, "where", None) or [])
    want = where_key(where_sets(where))
    if not same_where(fw, want):
        raise ConditionError("%s: the collection's facts were built on %s, and the rows asked are %s: read "
                             "Workspace.collection_facts(..., where=) with the same condition."
                             % (what, rows_words(fw), rows_words(want)))


def rows_words(where: Any) -> str:
    """The rows a condition keeps in words: "the rows where RECIPE = A"; "every row" for none."""
    return "the rows where %s" % where_words(where) if where_of(where) else "every row"


def where_words(where: Any) -> str:
    """A condition in words: "RECIPE = A and TOOL = T1, T2"; "every row" for none."""
    w = where_of(where)
    if not w:
        return "every row"
    return " and ".join("%s = %s" % (c, ", ".join(v) if v else "(no value)") for c, v in sorted(w.items()))


def rows_in_scope(df: pd.DataFrame, where: Any, facts: Any = None, what: str = "") -> pd.DataFrame:
    """The rows of `df` a builder reads under `where` (`filter_rows`; `df` itself for none), after
    `check_facts_where(facts, where, what)`."""
    check_facts_where(facts, where, what)
    sets = where_sets(where)
    return filter_rows(df, sets) if sets else df
