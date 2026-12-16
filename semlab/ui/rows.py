"""Rows kept by metadata: the words and the job functions of the Rows condition (W5-ui-meta-filter, D-44; since
decision D-48 (W6-ui-scope-rows) the condition is part of the data scope, `semlab.ui.scope`, beside the care area,
and every tab obeys it; contracts 1.6 "Rows kept by metadata", ui.md 2 and 6).

A condition is {column: [values]} on metadata columns of the SEM data at hand, joined by "and". The values, their
row counts and the csv they lie in come from `Workspace.meta_values` (no table is read to list them); every table
a tab reads keeps the rows through `where=` on the loads and `collection_facts(where=)` (`semlab.ui.project`). The
condition is recorded with the experiment (`data["where"]`, `data["where_rows"]`); Predict applies the scope's
condition to its target and says when it is not the one the model was trained under (`predict_note`).

No module-level import of semlab.data or pandas (tests/ui/test_layering.py): the job functions import inside.
"""
from typing import Any, Dict, List, Optional, Sequence, Tuple

from semlab.ui.words import count

ALL_WORDS = "Rows: all"
MAX_VALUES = 200          # Workspace.meta_values' limit: a column of more values is said, not listed


def clean_where(where: Any) -> Dict[str, List[str]]:
    """{column: sorted values} with empty conditions dropped; {} for None. The form that is stored, compared
    and recorded (`data["where"]`)."""
    out = {}           # type: Dict[str, List[str]]
    for col, vals in sorted((where or {}).items()):
        vs = sorted(set(str(v) for v in (vals or [])))
        if vs:
            out[str(col)] = vs
    return out


def where_key(where: Any) -> Tuple[Tuple[str, Tuple[str, ...]], ...]:
    """A hashable form of the conditions (a cache key, a context tuple)."""
    return tuple((c, tuple(v)) for c, v in clean_where(where).items())


def value_text(v: Any) -> str:
    return "(empty)" if str(v) == "" else str(v)


def where_text(where: Any) -> str:
    """"RECIPE = A; TOOL = ETCH-03, ETCH-05" ('' without a condition)."""
    w = clean_where(where)
    return "; ".join("%s = %s" % (c, ", ".join(value_text(v) for v in vs)) for c, vs in w.items())


def where_words(where: Any) -> str:
    """The condition in a sentence: "RECIPE = A and TOOL = ETCH-03, ETCH-05"; "every row" for none (the words of
    `semlab.data.where_words`, without importing semlab.data here)."""
    w = clean_where(where)
    if not w:
        return "every row"
    return " and ".join("%s = %s" % (c, ", ".join(value_text(v) for v in vs)) for c, vs in w.items())


def counts_words(counts: Optional[Dict[str, Any]]) -> str:
    """"19,860 of 63,552 rows" ("at most ..." when several columns are not exact); '' without counts."""
    c = counts or {}
    if not c.get("total") or c.get("kept") is None:
        return ""
    return "%s%s of %s" % ("" if c.get("exact", True) else "at most ", "{:,}".format(int(c["kept"])),
                           count(int(c["total"]), "row"))


def keeps_none(counts: Optional[Dict[str, Any]]) -> bool:
    """Whether the counts say the condition keeps no row of the care area (exactly)."""
    c = counts or {}
    return c.get("kept") is not None and int(c["kept"]) == 0 and bool(c.get("where"))


def rows_line(where: Any, counts: Optional[Dict[str, Any]] = None) -> str:
    """The Rows line: "Rows: all", or "Rows: RECIPE = A (19,860 of 63,552 rows)". With several columns the
    count of rows every condition keeps is not in the counts meta_values gives per column: it reads "at most"."""
    w = clean_where(where)
    if not w:
        return ALL_WORDS
    text = "Rows: " + where_text(w)
    c = counts or {}
    if c.get("total") and c.get("kept") is not None:
        text += " (%s%s of %s)" % ("" if c.get("exact", True) else "at most ", "{:,}".format(int(c["kept"])),
                                   count(int(c["total"]), "row"))
    return text


def record_lines(data: Dict[str, Any]) -> List[str]:
    """The experiment's details: what rows it trained on (D-44). A record without `where` kept every row."""
    w = clean_where(data.get("where"))
    if not w:
        return ["Rows kept: all (no condition on metadata)"]
    line = "Rows kept: " + where_text(w)
    wr = data.get("where_rows") or {}
    if wr.get("total") and wr.get("kept") is not None:
        line += " (%s%s of %s in the care area)" % ("" if wr.get("exact", True) else "at most ",
                                                    "{:,}".format(int(wr["kept"])), count(int(wr["total"]), "row"))
    return [line]


def predict_note(info: Dict[str, Any], where: Any = None) -> str:
    """D-48: Predict applies the scope's Rows condition `where` to its target; said once, first, when it is not
    the condition the model was trained under (the experiment's `data["where"]`); '' when both are the same."""
    trained, now = clean_where(info.get("where")), clean_where(where)
    if trained == now:
        return ""
    if trained:
        return ("The model was trained on the rows where %s; the rows predicted here are %s (Rows in the top "
                "bar)." % (where_words(trained), ("those where " + where_words(now)) if now else "every row"))
    return ("The model was trained on every row; the rows predicted here are those where %s (Rows in the top bar)."
            % where_words(now))


def member_list(ws: Any, sem_key: Any) -> List[int]:
    """The SEM dataset ids of a context value (a collection's members, or the csv itself), no row read."""
    from semlab.ui.project import collection_id
    cid = collection_id(sem_key)
    if cid is None:
        return [int(sem_key)]
    cl = ws.sem_collections()
    hit = cl.loc[cl["id"] == int(cid)]
    if not len(hit):
        return []
    return [int(m) for m in (hit["members"].iloc[0] or [])]


def meta_columns(ctx: Any, ws: Any, sem_key: Any) -> Dict[str, Any]:
    """Thread job: the metadata columns a condition can name, from the members' stored roles
    (`Workspace.sem_roles`, no row read): the first member's metadata that every member's header has and no
    member holds as a feature (meta_values' rule). {"columns": [...], "note": str}."""
    ids = member_list(ws, sem_key)
    if not ids:
        return {"columns": [], "note": "The SEM data has no csv."}
    got = ws.sem_roles(ids)
    first = None
    feats = set()            # type: set
    heads = []
    for did in ids:
        cols, roles = got.get(int(did), ([], None))
        heads.append(set(cols))
        if roles is not None:
            feats.update(roles.features)
            if first is None:
                first = roles
    if first is None:
        return {"columns": [], "note": "No csv of the SEM data has its columns set yet (Registry)."}
    cols = [c for c in first.meta if c not in feats and all(c in h for h in heads if h)]
    note = "" if cols else ("No column of the SEM data is metadata: set a column's role to Metadata in the "
                            "Registry to keep rows by it.")
    return {"columns": cols, "note": note}


def _meta_args(sem_key: Any) -> Dict[str, Any]:
    from semlab.ui.project import collection_id
    cid = collection_id(sem_key)
    return {"collection_id": cid} if cid is not None else {"dataset_id": int(sem_key)}


def column_values(ctx: Any, ws: Any, sem_key: Any, carearea: Any, column: str) -> Dict[str, Any]:
    """Thread job: one column's values with their row counts in the care area (`Workspace.meta_values`, no
    table read). {"column", "values": [(value, n_rows)], "total", "note", "n_csv": {value: csv}, "csv",
    "constant", "csv_wafer"}; a column of more than MAX_VALUES values gives no value and its note. D-48: `n_csv`
    the csv each value lies in, `constant` whether the column holds one value inside every csv (a value then
    picks whole csv), `csv_wafer` whether a csv is one wafer here ("A wafer is" Each csv: a choice of wafers)."""
    t = ws.meta_values(column, carearea=carearea, limit=MAX_VALUES, **_meta_args(sem_key))
    vals = [(str(v), int(n)) for v, n in zip(t["value"], t["n_rows"])]
    n_csv = {str(v): int(c) for v, c in zip(t["value"], t["n_csv"])} if "n_csv" in t.columns else {}
    by = "ids"
    try:
        from semlab.ui.project import collection_id, collection_wafer_by
        cid = collection_id(sem_key)
        by = collection_wafer_by(ws, cid if cid is not None else 0)
    except Exception:  # noqa: BLE001 - the words only
        pass
    return {"column": column, "values": vals, "total": int(sum(n for _, n in vals)),
            "note": str(t.attrs.get("note") or ""), "n_csv": n_csv, "csv": int(t.attrs.get("n_csv") or 0),
            "constant": bool(t.attrs.get("constant_in_csv")) and bool(vals), "csv_wafer": by == "dataset"}


def csv_words(n: Any) -> str:
    """The list's "in n csv" cell."""
    try:
        return "in %d csv" % int(n)
    except (TypeError, ValueError):
        return ""


def constant_words(r: Dict[str, Any]) -> str:
    """D-48: what picking a value of a column constant inside every csv means (the list's note); '' otherwise."""
    if not r.get("constant"):
        return ""
    text = "%s holds one value in each csv: picking a value picks whole csv" % r["column"]
    if r.get("csv_wafer"):
        text += " (one csv is one wafer here: a choice of wafers)"
    return text + "."


def kept_counts(ctx: Any, ws: Any, sem_key: Any, carearea: Any, where: Any) -> Dict[str, Any]:
    """Thread job: the rows the conditions keep of the care area's rows, from `meta_values` (no table read).
    {"kept", "total", "exact"}: one column is exact; several give the least column's sum ("at most")."""
    w = clean_where(where)
    kept, total = None, 0
    for col, vals in w.items():
        got = column_values(ctx, ws, sem_key, carearea, col)
        total = max(total, got["total"])
        n = int(sum(c for v, c in got["values"] if v in set(vals)))
        kept = n if kept is None else min(kept, n)
    exact = len(w) <= 1
    from semlab.ui.project import collection_id
    if not exact and kept and collection_id(sem_key) is not None:
        # several columns: csv by csv the count is exact where at most one condition keeps part of the csv's rows
        # (a column of one value per csv, TOOL, keeps all or none); the sum is then the collection's when the csv's
        # rows add up to it (a wafer two csv hold, by lot + wafer id, is left out of the collection's)
        per, all_exact, sum_total = 0, True, 0
        for did in member_list(ws, sem_key):
            ctx.check()
            try:
                cols = [column_values(ctx, ws, int(did), carearea, col) for col in w]
            except Exception:  # noqa: BLE001 - a csv without the care area or the column: no exact count
                all_exact = False
                continue
            m_total = max(c["total"] for c in cols)
            sum_total += m_total
            ks = [int(sum(n for v, n in c["values"] if v in set(w[c["column"]]))) for c in cols]
            if min(ks) == 0:
                continue
            if sum(1 for k in ks if k < m_total) > 1:
                all_exact = False
            per += min(ks)
        kept = min(kept, per)
        exact = all_exact and sum_total == total
    return {"kept": kept, "total": total, "exact": exact, "where": w}
