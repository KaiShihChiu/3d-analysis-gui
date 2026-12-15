"""The SEM feature csv: sniffing and loading (contracts 1.2)."""
import os
from dataclasses import dataclass, field, replace
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from . import _csvio
from .errors import ProgressThrottle, SemCsvError, check_cancel
from .schema import (CAREAREA, KEY_COLUMNS, LOTID, RELATIVEID, REQUIRED_ROLES, ROLE_TO_CANONICAL, SITE,
                     SOURCE, SOURCEID, SRCROW, WAFERID, WAFERRADIUS, WAFERXREL, WAFERYREL, XINDEX, YINDEX, ColumnRoles, NameMap,
                     _is_numeric_column, as_str_series, detect_roles, map_text, match_roles, norm_name,
                     normalize_carearea, normalize_wafer_text, sort_careareas, text_cells, to_float)

CHUNK_ROWS = 50000
LOADER_VERSION = "6"  # 2: SemTable.source_names (W2f); 3: SemTable.sources and SOURCE/SOURCEID reserved
#                       (W3, D-25), also rereads csv cached before the Unicode minus was read (D-23);
#                       4: df column SRCROW and SemTable.files (W3, D-28);
#                       5: a column holding text anywhere in the file is meta, not a feature (E-131, D-28):
#                       a frame cached under 4 may hold such a column as an all-NaN feature;
#                       6: D-33 replaces 5: without roles the whole file decides by the half rule (a feature
#                       keeps its text cells as missing), roles given are kept as they are
# names a feature or meta column may not take, because the loader or later steps create them
RESERVED = set(KEY_COLUMNS) | {"XLOCAL", "YLOCAL", "ROW", "COL", "value", "STRUCTURE", "ORD", "TEM", SOURCE, SOURCEID,
                               SRCROW}


@dataclass
class CsvSniff:
    path: str
    kind: str
    columns: List[str]
    delimiter: str
    roles: Optional[ColumnRoles]
    preview: pd.DataFrame
    reason: str


@dataclass
class SemTable:
    path: str
    df: pd.DataFrame
    roles: ColumnRoles
    features: List[str]
    careareas: List[str]
    n_dropped_rows: int
    warnings: List[str] = field(default_factory=list)
    source_names: Dict[str, str] = field(default_factory=dict)   # project name -> the file's name (D-15)
    # where the rows came from: (sem dataset id, name); one pair for one file (id -1 outside a workspace),
    # one per member that gave rows for a collection (contracts 1.8, D-25)
    sources: List[Tuple[int, str]] = field(default_factory=list)
    # the file of each source, as it was when read: (absolute path, size, mtime_ns), in the order of
    # `sources`; the inference output reads the file again and refuses one that changed (D-28)
    files: List[Tuple[str, int, int]] = field(default_factory=list)


def is_sem_header(columns: Sequence[str]) -> bool:
    names = {norm_name(c) for c in columns}
    return all(k in names for k in (WAFERXREL, WAFERYREL, XINDEX, YINDEX))


def sniff_csv(path: str, n_rows: int = 50, names: Optional[NameMap] = None) -> CsvSniff:
    try:
        columns, delim, _enc, preview = _csvio.read_head(path, n_rows)
    except (OSError, ValueError, UnicodeError) as e:
        return CsvSniff(path=path, kind="other_csv", columns=[], delimiter=",", roles=None,
                        preview=pd.DataFrame(), reason="cannot be read: %s" % e)
    found = match_roles(columns, names)
    if all(r in found for r in REQUIRED_ROLES):
        try:
            roles = detect_roles(columns, preview, names)
        except SemCsvError as e:  # cannot happen when the header test passed, kept for safety
            return CsvSniff(path, "other_csv", columns, delim, None, preview, str(e))
        via = [found[r][0] for r in REQUIRED_ROLES if found[r][1] == "alias"]
        return CsvSniff(path, "sem_csv", columns, delim, roles, preview,
                        "has WAFERXREL, WAFERYREL, XINDEX and YINDEX%s; %d feature column(s)"
                        % (" (through the project's names: %s)" % ", ".join(via) if via else "",
                           len(roles.features)))
    from .tem import guess_tem_mapping  # local import: tem does not import semcsv either way
    mapping, why = guess_tem_mapping(columns, preview)
    if mapping is not None and (mapping.structures or (mapping.layout == "long" and mapping.value)):
        if mapping.layout == "wide" and _dies_repeat(preview, mapping):
            # a wide TEM table has one row per die; many rows per die is a measurement table (a SEM csv
            # whose key headers the project has not named yet, W2f)
            return CsvSniff(path, "other_csv", columns, delim, None, preview,
                            "its rows repeat their die (%s), so it is not a TEM table; if it is a SEM csv, "
                            "name its key columns" % (mapping.die or "%s, %s" % (mapping.xindex, mapping.yindex)))
        return CsvSniff(path, "tem_csv", columns, delim, None, preview, why)
    return CsvSniff(path, "other_csv", columns, delim, None, preview,
                    "no WAFERXREL/WAFERYREL/XINDEX/YINDEX header and not a TEM table (%s)" % why)


def _dies_repeat(preview: pd.DataFrame, mapping) -> bool:
    """True when the preview's rows name fewer distinct dies than half their number (at least 4 rows)."""
    cols = [c for c in (mapping.lot, mapping.wafer, mapping.die, mapping.xindex, mapping.yindex)
            if c and c in preview.columns]
    if not cols or len(preview) < 4:
        return False
    n_dies = len(preview[cols].astype(str).drop_duplicates())
    return n_dies * 2 < len(preview)


def _renamed(source: Sequence[str], names: Optional[NameMap]):
    """(source -> project name, source -> note) after the rules, then the exact aliases."""
    out, notes = {}, {}
    rules = names.compiled_rules() if names is not None else []
    aliases = names.feature_aliases if names is not None else {}
    for c in source:
        c = str(c)
        new, hit = c, []
        for i, (rx, rep) in enumerate(rules):
            after = rx.sub(rep, new)
            if after != new:
                hit.append(str(i + 1))
                new = after
        note = ("rule " + ", ".join(hit)) if hit else ""
        if new in aliases:
            new = aliases[new]
            note = (note + ", alias") if note else "alias"
        out[c] = new
        notes[c] = note
    return out, notes


def rename_features(source: Sequence[str], names: Optional[NameMap]) -> Dict[str, str]:
    """source feature name -> the project's name (contracts 1.2). With names=None every name stays.
    SemCsvError when two source columns end on one project name; DataError for a bad rule."""
    out, _ = _renamed(source, names)
    seen = {}
    for c, new in out.items():
        if new in seen:
            raise SemCsvError("Columns %s and %s would both be called %s in the project: change the name map."
                              % (seen[new], c, new))
        seen[new] = c
    return out


def preview_names(columns: Sequence[str], names: NameMap,
                  sample: Optional[pd.DataFrame] = None) -> pd.DataFrame:
    """column, role ('' for none), project_name, note ('alias', 'rule 2', 'collision with <column>', '').
    Reads no file; raises only DataError for a bad rule or role."""
    cols_out = ["column", "role", "project_name", "note"]
    columns = [str(c) for c in columns]
    found = match_roles(columns, names)
    role_of = {c: (role, how) for role, (c, how) in found.items()}
    canon = dict(ROLE_TO_CANONICAL)
    feats = []
    for c in columns:
        if c in role_of:
            continue
        if sample is not None and c in sample.columns:
            col = sample[c]
            if isinstance(col, pd.DataFrame):
                col = col.iloc[:, 0]
            if not _is_numeric_column(col):
                continue
        feats.append(c)
    new, notes = _renamed(feats, names)
    first = {}
    for c in feats:
        first.setdefault(new[c], c)
    rows = []
    for c in columns:
        if c in role_of:
            role, how = role_of[c]
            rows.append((c, role, canon[role], how))
        elif c in new:
            note = notes[c]
            if first[new[c]] != c:
                note = "collision with %s" % first[new[c]]
            rows.append((c, "", new[c], note))
        else:
            rows.append((c, "", c, "not numeric: kept as metadata"))
    if not rows:
        return pd.DataFrame({k: pd.Series([], dtype=object) for k in cols_out})
    return pd.DataFrame.from_records(rows, columns=cols_out)


def _check_roles(roles: ColumnRoles, columns: Sequence[str]) -> None:
    have = set(columns)
    missing = []
    for role, canon in ROLE_TO_CANONICAL:
        src = getattr(roles, role)
        if src and src not in have:
            missing.append("%s (%s)" % (src, canon))
    missing += [c for c in list(roles.features) + list(roles.meta) if c not in have]
    if missing:
        raise SemCsvError("The csv has no column named %s." % ", ".join(missing))


def _convert_chunk(chunk: pd.DataFrame, roles: ColumnRoles, features: List[str], meta: List[str],
                   missing: np.ndarray, project: Optional[Dict[str, str]] = None, first_row: int = 0):
    """Canonical frame of one chunk and the number of rows dropped. `first_row`: the file's data row of the
    chunk's first row (SRCROW, D-28)."""
    xi = to_float(chunk[roles.xindex]).to_numpy()
    yi = to_float(chunk[roles.yindex]).to_numpy()
    x = to_float(chunk[roles.x]).to_numpy()
    y = to_float(chunk[roles.y]).to_numpy()
    with np.errstate(invalid="ignore"):
        ok = (np.isfinite(xi) & np.isfinite(yi) & np.isfinite(x) & np.isfinite(y)
              & (np.abs(xi - np.round(xi)) < 1e-6) & (np.abs(yi - np.round(yi)) < 1e-6))
    n_drop = int((~ok).sum())
    sub = chunk.loc[ok] if n_drop else chunk
    n = len(sub)
    out = {}

    def text(role):
        src = getattr(roles, role)
        if src:
            return as_str_series(sub[src]).to_numpy()
        return np.full(n, "", dtype=object)

    # D-29: one spelling per lot, wafer and care area ('3.0' is '3'; care area '1.0' and '01' are '1')
    out[LOTID] = map_text(pd.Series(text("lot")), normalize_wafer_text).to_numpy()
    out[WAFERID] = map_text(pd.Series(text("wafer")), normalize_wafer_text).to_numpy()
    if roles.site:
        s = to_float(sub[roles.site]).to_numpy()
        s = np.where(np.isfinite(s), np.round(s), -1.0)
        out[SITE] = s.astype(np.int64)
    else:
        out[SITE] = np.full(n, -1, dtype=np.int64)
    out[XINDEX] = np.round(xi[ok]).astype(np.int64)
    out[YINDEX] = np.round(yi[ok]).astype(np.int64)
    if roles.relativeid:
        out[RELATIVEID] = sub[roles.relativeid].to_numpy()
    else:
        out[RELATIVEID] = np.full(n, np.nan)
    out[CAREAREA] = map_text(pd.Series(text("carearea")), normalize_carearea).to_numpy()
    out[WAFERXREL] = x[ok].astype(np.float64)
    out[WAFERYREL] = y[ok].astype(np.float64)
    if roles.radius:
        out[WAFERRADIUS] = to_float(sub[roles.radius]).to_numpy()
    else:
        out[WAFERRADIUS] = np.hypot(out[WAFERXREL], out[WAFERYREL])
    cols = {}
    for f in features:
        cols[f] = _read_column(chunk[f], ok, n_drop, missing, first_row)
    for m in meta:
        out[m] = sub[m].to_numpy()
    out[SRCROW] = (first_row + np.flatnonzero(ok)).astype(np.int64)
    return pd.DataFrame(out, columns=KEY_COLUMNS + list(meta) + [SRCROW]), n_drop, cols


def _short(text: str) -> str:
    return text if len(text) <= 40 else text[:37] + "..."


def _usable_roles(features: Sequence[str], meta: Sequence[str], names: Optional[NameMap],
                  warnings: List[str]) -> Tuple[List[str], List[str]]:
    """The features and meta columns the frame can hold: a reserved name (or project name) is left out with a
    warning. SemCsvError when two features end on one project name."""
    project = rename_features(features, names)
    feats, kept = [], []
    for c in features:
        if project[c] in RESERVED:
            if project[c] == c:
                warnings.append("Column %s is not used as a feature: the name is reserved." % c)
            else:
                warnings.append("Column %s is not used as a feature: its project name %s is reserved."
                                % (c, project[c]))
        else:
            feats.append(c)
    taken = {project[c] for c in feats}
    for c in meta:
        if c in RESERVED or c in taken:
            warnings.append("Column %s is not kept: the name is reserved." % c)
        else:
            kept.append(c)
    return feats, kept


@dataclass
class _ColumnPart:
    """One candidate column of one chunk (D-33): its numbers on the kept rows (missing values and text as
    NaN), its cells on the kept rows when they were text, and the counts over every row of the chunk."""
    values: np.ndarray
    cells: Optional[np.ndarray]
    n_num: int
    n_text: int
    first_text: Optional[Tuple[int, str]]


def _read_column(col: pd.Series, ok: np.ndarray, n_drop: int, missing: np.ndarray, first_row: int) -> _ColumnPart:
    cells, n_text, first = None, 0, None
    if not pd.api.types.is_numeric_dtype(col) or pd.api.types.is_bool_dtype(col):
        # every row of the chunk, dropped rows too: the inference output writes those rows back. A text column
        # repeats its values (a recipe, a date): each distinct value is read once
        codes, uniq = pd.factorize(col)
        if len(uniq) * 4 < len(col):
            u = pd.Series(np.asarray(uniq, dtype=object), dtype=object)
            ua = to_float(u).to_numpy()
            ut = text_cells(u, ua)
            ua, ut = np.append(ua, np.nan), np.append(ut, False)   # code -1: a missing cell
            a, tx = ua[codes], ut[codes]
        else:
            a = to_float(col).to_numpy()
            tx = text_cells(col, a)
        n_text = int(tx.sum())
        if n_text:
            i = int(np.flatnonzero(tx)[0])
            first = (first_row + i, str(col.iloc[i]))
            a = np.where(tx, np.nan, a)        # a boolean read as 1 by to_numeric is text
        cells = col.to_numpy(dtype=object)
        cells = cells[ok] if n_drop else cells
    else:
        a = to_float(col).to_numpy()
    with np.errstate(invalid="ignore"):
        bad = np.isnan(a)
        for mv in missing:
            bad |= np.abs(a - mv) <= 1e-9
    n_num = int((~bad).sum())
    a = np.where(bad, np.nan, a)
    a = a[ok] if n_drop else a
    return _ColumnPart(a.astype(np.float64), cells, n_num, n_text, first)


def load_sem_csv(path: str, roles: Optional[ColumnRoles] = None,
                 missing_values: Sequence[float] = (-999.0,),
                 cancel=None, progress=None, names: Optional[NameMap] = None) -> SemTable:
    report = ProgressThrottle(progress)
    check_cancel(cancel)
    name = os.path.basename(path)
    try:
        columns, delim, enc, sample = _csvio.read_head(path, 500)
    except FileNotFoundError:
        raise SemCsvError("File not found: %s" % path)
    except (OSError, ValueError, UnicodeError) as e:
        raise SemCsvError("%s cannot be read: %s" % (name, e))
    # D-33: roles given are the user's (or the caller's) and are kept as they are; without roles the sample
    # proposes and the whole file decides: a column is a feature when at least half of its filled cells
    # (not empty, not a missing value, not an NA word) read as numbers
    hand_set = roles is not None
    if roles is None:
        roles = detect_roles(columns, sample, names)
    _check_roles(roles, columns)
    warnings = []
    if hand_set:
        features, meta = _usable_roles(roles.features, roles.meta, names, warnings)
        if not features:
            raise SemCsvError("%s has no feature column." % name)
    else:
        proposed = set(roles.features) | set(roles.meta)
        features, meta = [c for c in columns if c in proposed], []
    text_cols = [c for c in (roles.lot, roles.wafer, roles.carearea) if c]
    dtype = {c: str for c in text_cols}
    missing = np.asarray([float(v) for v in missing_values], dtype=np.float64)
    st = os.stat(path)
    stamp = (os.path.abspath(path), int(st.st_size), int(st.st_mtime_ns))
    size = max(1, int(st.st_size))
    parts = []
    acc = {c: [] for c in features}   # candidate column -> its _ColumnPart per chunk
    n_drop = 0
    n_read = 0
    report(0.0, "Reading %s" % name, force=True)
    try:
        with open(path, "rb") as fh:
            # low_memory=False: one type per column and chunk, so a feature with a few text cells (ERR)
            # gives our warning (D-33), not pandas' DtypeWarning on the console
            reader = pd.read_csv(fh, sep=delim, encoding=enc, dtype=dtype, chunksize=CHUNK_ROWS,
                                 skip_blank_lines=True, low_memory=False)
            for chunk in reader:
                check_cancel(cancel)
                chunk.columns = [str(c) for c in chunk.columns]
                part, d, cols = _convert_chunk(chunk, roles, features, meta, missing, None, n_read)
                for c, cp in cols.items():
                    acc[c].append(cp)
                n_read += len(chunk)
                parts.append(part)
                n_drop += d
                try:
                    frac = fh.tell() / float(size)
                except (OSError, ValueError):
                    frac = 0.5
                report(min(0.99, frac), "Reading %s: %d rows" % (name, sum(len(p) for p in parts)))
    except pd.errors.EmptyDataError:
        raise SemCsvError("%s has no data row." % name)
    except pd.errors.ParserError as e:
        raise SemCsvError("%s cannot be parsed: %s" % (name, e))
    except (OSError, UnicodeError) as e:
        raise SemCsvError("%s cannot be read: %s" % (name, e))
    check_cancel(cancel)
    counts = {c: (sum(p.n_num for p in acc[c]), sum(p.n_text for p in acc[c]),
                  next((p.first_text for p in acc[c] if p.first_text), None)) for c in features}
    fixed_meta = list(meta)
    moved = []           # columns of the file the whole file did not read as numbers (meta)
    if not hand_set:
        proposed_features = set(roles.features)
        decided = [c for c in features if counts[c][0] >= counts[c][1]]
        moved = [c for c in features if c not in decided]
        for c in features:
            n_num, n_text, first = counts[c]
            if c in proposed_features and c in moved:
                warnings.append("Column %s holds text in %d of %d filled cells (data row %d: %r): it is a column of "
                                "the file, not a feature." % (c, n_text, n_num + n_text, first[0] + 1, _short(first[1])))
            elif c not in proposed_features and c in decided:
                warnings.append("Column %s reads as numbers in %d of %d filled cells: it is a feature."
                                % (c, n_num, n_num + n_text))
        roles = replace(roles, features=decided, meta=list(moved))
        features, moved = _usable_roles(decided, moved, names, warnings)
        if not features:
            raise SemCsvError("%s has no feature column." % name)
    project = rename_features(features, names)  # source -> project name (identity without a map)
    for c in features:
        n_num, n_text, first = counts[c]
        if n_text:
            warnings.append("Feature %s: %d cell%s hold%s text (data row %d: %r); %s read as missing."
                            % (project[c], n_text, "s" if n_text > 1 else "", "" if n_text > 1 else "s",
                               first[0] + 1, _short(first[1]), "they are" if n_text > 1 else "it is"))
    if parts:
        base = pd.concat(parts, ignore_index=True) if len(parts) > 1 else parts[0].reset_index(drop=True)
    else:
        base = pd.DataFrame({c: [] for c in KEY_COLUMNS + fixed_meta + [SRCROW]})
    if len(base) == 0:
        raise SemCsvError("%s has no usable row (every row lacks XINDEX, YINDEX or a position)." % name)
    data = {c: base[c] for c in KEY_COLUMNS}
    for c in features:
        data[project[c]] = np.concatenate([p.values for p in acc[c]]) if acc[c] else np.zeros(0)
    for c in fixed_meta:
        data[c] = base[c]
    for c in moved:
        data[c] = np.concatenate([p.cells if p.cells is not None else p.values.astype(object) for p in acc[c]])
    meta = fixed_meta + moved
    data[SRCROW] = base[SRCROW]
    df = pd.DataFrame(data, columns=KEY_COLUMNS + [project[c] for c in features] + meta + [SRCROW])
    df.index = pd.RangeIndex(len(df))
    # concat of chunks can leave object dtype on text columns and int/float mixes elsewhere
    for c in (LOTID, WAFERID, CAREAREA):
        df[c] = df[c].astype(str)
    for c in (SITE, XINDEX, YINDEX, SRCROW):
        df[c] = df[c].astype(np.int64)
    src_features = features
    features = [project[f] for f in src_features]
    for c in [WAFERXREL, WAFERYREL, WAFERRADIUS] + features:
        df[c] = df[c].astype(np.float64)
    if not roles.radius:
        warnings.append("No WAFERRADIUS column: computed as the distance of (WAFERXREL, WAFERYREL) from 0.")
    empty = [f for f in features if not df[f].notna().any()]
    if empty:
        warnings.append("No valid value in feature column%s: %s." % ("s" if len(empty) > 1 else "", ", ".join(empty)))
    if n_drop:
        warnings.append("%d row(s) dropped: no usable XINDEX, YINDEX, WAFERXREL or WAFERYREL." % n_drop)
    careareas = sort_careareas(df[CAREAREA].unique().tolist()) or [""]
    if "" in careareas and len(careareas) > 1:
        n_blank = int((df[CAREAREA] == "").sum())
        warnings.append("%d row(s) have a blank care area beside the named ones (%s): (blank) is a care area "
                        "of its own." % (n_blank, ", ".join(a for a in careareas if a)))
    report(1.0, "Read %s: %d rows" % (name, len(df)), force=True)
    return SemTable(path=path, df=df, roles=roles, features=features, careareas=careareas,
                    n_dropped_rows=n_drop, warnings=warnings,
                    source_names={project[f]: f for f in src_features},
                    sources=[(-1, os.path.splitext(name)[0])], files=[stamp])
