"""TEM csv: sniffing, the mapping guess, loading to the long form, grid and long conversions (contracts 1.4)."""
import json
import re
from dataclasses import asdict, dataclass, field
from typing import List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from . import _csvio
from .errors import TemCsvError
from .schema import (DATASET, DIE_KEYS, LOTID, ORD, STRUCTURE, TEM, WAFERID, XINDEX, YINDEX, as_str_series,
                     map_text, natural_key, normalize_number_text, normalize_wafer_text, to_float)

LONG_COLUMNS = [LOTID, WAFERID, XINDEX, YINDEX, STRUCTURE, ORD, TEM]   # + DATASET when a row names its csv
MISSING = -999.0
_DATASET_NAMES = {"dataset", "csv", "source", "file"}   # contracts 1.4 (D-42): the sniff proposes these


def dataset_cells(values) -> np.ndarray:
    """A DATASET column as the long form holds it (D-42): the cell's text, stripped; '' where empty or missing."""
    s = pd.Series(values) if not isinstance(values, pd.Series) else values
    out = s.astype(object).where(s.notna(), "").astype(str).str.strip()
    return out.to_numpy(dtype=object)


def has_dataset(values: pd.DataFrame) -> bool:
    """True when a long or grid form names a csv on some row (the column with a cell that is not empty)."""
    return DATASET in values.columns and bool((pd.Series(dataset_cells(values[DATASET])) != "").any())

_DIE_NAMES = {"die", "dieid", "dielabel", "diename", "dieindex"}
_X_NAMES = {"x", "diex", "xindex", "xidx", "dieindexx", "xdie", "indexx", "xi"}
_Y_NAMES = {"y", "diey", "yindex", "yidx", "dieindexy", "ydie", "indexy", "yi"}
_LOT_NAMES = {"lot", "lotid"}
_WAFER_NAMES = {"wafer", "waferid", "wafer_id"}
_STRUCT_NAMES = {"structure", "site", "name", "structurename"}
_VALUE_NAMES = {"value", "tem", "cd", "temvalue"}


@dataclass
class TemMapping:
    layout: str = "wide"
    die: Optional[str] = None
    xindex: Optional[str] = None
    yindex: Optional[str] = None
    lot: Optional[str] = None
    wafer: Optional[str] = None
    default_lot: str = ""
    default_wafer: str = ""
    dataset: Optional[str] = None      # D-42: the column naming the SEM csv dataset of each row
    default_dataset: str = ""          # D-46: the csv every row belongs to whose dataset cell is empty
    structures: List[str] = field(default_factory=list)
    structure: Optional[str] = None
    value: Optional[str] = None

    def to_json(self) -> str:
        return json.dumps(asdict(self), sort_keys=True)

    @staticmethod
    def from_json(text: str) -> "TemMapping":
        d = json.loads(text) if text else {}
        allowed = set(TemMapping.__dataclass_fields__)
        d = {k: v for k, v in d.items() if k in allowed}
        d["structures"] = list(d.get("structures") or [])
        return TemMapping(**d)


@dataclass
class TemSniff:
    path: str
    columns: List[str]
    mapping: Optional[TemMapping]
    preview: pd.DataFrame
    reason: str


_NUM = re.compile(r"[-+]?\d+(?:\.\d*)?")


def format_die_label(x: int, y: int) -> str:
    """The one form the product writes and shows for a die: `(x, y)` (contracts 1.4, D-23)."""
    return "(%d, %d)" % (int(x), int(y))


def parse_die_label(text: object) -> Optional[Tuple[int, int]]:
    """The first two signed integers in the text; None when there are not two (a lone number is None).

    The text is normalised first (`normalize_number_text`): NFKC, and every dash that may stand for a
    minus (U+2212, U+2013 ...) becomes '-', so `(3, U+2212 1)` is (3, -1), never (3, 1)."""
    if text is None:
        return None
    if isinstance(text, (tuple, list)) and len(text) == 2:
        try:
            a, b = float(text[0]), float(text[1])
        except (TypeError, ValueError):
            return None
        if np.isfinite(a) and np.isfinite(b) and a == int(a) and b == int(b):
            return int(a), int(b)
        return None
    if isinstance(text, float) and not np.isfinite(text):
        return None
    text = normalize_number_text(text)
    toks = _NUM.findall(text)
    if len(toks) == 1:
        # contracts 1.4: in a column that *is* the die column, "2.5" is die (2, 5) (the sniffer never guesses
        # a column of such numbers as the die column)
        whole = re.fullmatch(r"\s*([-+]?\d+)\.(\d+)\s*", text)
        if whole is not None:
            return int(whole.group(1)), int(whole.group(2))
        return None
    if len(toks) < 2:
        return None
    out = []
    for t in toks[:2]:
        v = float(t)
        if v != int(v):
            return None
        out.append(int(v))
    return out[0], out[1]


def _key(name: str) -> str:
    return re.sub(r"[\s_\-.]", "", str(name).strip().lower())


def _numeric_share(col: pd.Series) -> Tuple[int, int]:
    """(non-blank cells, cells that parse as numbers)."""
    s = col.dropna().astype(str).str.strip()
    s = s[s != ""]
    if len(s) == 0:
        return 0, 0
    return len(s), int(to_float(s).notna().sum())  # "2.50" with a U+2212 minus is a number too (D-23)


def _all_die_labels(col: pd.Series) -> bool:
    """Guess by content (contracts 1.4): never a numeric column, never one in which any value reads as a
    single number ("2.50", "-3.0", "1e3"): a price column is not a die column."""
    if pd.api.types.is_numeric_dtype(col) or pd.api.types.is_bool_dtype(col):
        return False
    s = col.dropna().astype(str).str.strip()
    s = s[s != ""]
    if len(s) == 0:
        return False
    n, num = _numeric_share(s)
    if num > 0:  # a value that is a plain number: values, not die labels
        return False
    return all(parse_die_label(v) is not None for v in s.tolist())


_DASH_BETWEEN = re.compile(r"\d(?:-\d|\s*-\s+\d)")


def _dash_note(preview: pd.DataFrame, die: Optional[str]) -> str:
    """A note for the sniff's reason when the die column writes a dash between its two numbers with no other
    separator (`3-1`, `3 - 1`): how such a label is read, so an ambiguous form is never silent (D-23)."""
    if not die or die not in preview.columns:
        return ""
    col = preview[die]
    if isinstance(col, pd.DataFrame):
        col = col.iloc[:, 0]
    for v in col.dropna().astype(str).tolist():
        t = normalize_number_text(v).strip()
        if _DASH_BETWEEN.search(t):
            p = parse_die_label(t)
            if p is not None:
                return ("; die labels with a dash between the numbers: %r is read as %s (a dash glued to the "
                        "second number is its minus sign, a dash with a space after it is a separator)"
                        % (v.strip(), format_die_label(*p)))
    return ""


def guess_tem_mapping(columns: Sequence[str], preview: pd.DataFrame) -> Tuple[Optional[TemMapping], str]:
    mapping, why = _guess_tem_mapping(columns, preview)
    if mapping is not None and mapping.die:
        why += _dash_note(preview, mapping.die)
    return mapping, why


def _guess_tem_mapping(columns: Sequence[str], preview: pd.DataFrame) -> Tuple[Optional[TemMapping], str]:
    cols = [str(c) for c in columns]
    keyed = [(_key(c), c) for c in cols]

    def find(names):
        for k, c in keyed:
            if k in names:
                return c
        return None

    die = find(_DIE_NAMES)
    xcol, ycol = find(_X_NAMES), find(_Y_NAMES)
    if die is None and not (xcol and ycol):
        for c in cols:
            if c in preview.columns and _all_die_labels(preview[c]):
                die = c
                break
    if die is not None:
        xcol = ycol = None
    elif not (xcol and ycol):
        return None, "no die column (named die, or holding labels such as 3,-2) and no XINDEX/YINDEX pair"
    lot, wafer = find(_LOT_NAMES), find(_WAFER_NAMES)
    dataset = find(_DATASET_NAMES)
    if dataset is not None and dataset in preview.columns and len(preview) and \
            _numeric_share(preview[dataset])[1] == _numeric_share(preview[dataset])[0] > 0:
        dataset = None     # a column of numbers named 'file' or 'source' is values, not csv names
    used = {c for c in (die, xcol, ycol, lot, wafer, dataset) if c}
    scol = None
    vcol = None
    for k, c in keyed:
        if c in used:
            continue
        if scol is None and k in _STRUCT_NAMES:
            scol = c
        elif vcol is None and k in _VALUE_NAMES:
            vcol = c
    mapping = TemMapping(die=die, xindex=xcol, yindex=ycol, lot=lot, wafer=wafer, dataset=dataset)
    named = "; csv dataset column %s" % dataset if dataset else ""
    if scol and vcol:
        mapping.layout = "long"
        mapping.structure = scol
        mapping.value = vcol
        return mapping, "long layout: structure column %s, value column %s%s" % (scol, vcol, named)
    structs = []
    for c in cols:
        if c in used:
            continue
        if c in preview.columns:
            n, num = _numeric_share(preview[c])
            if n == 0 or num < n:
                continue
        structs.append(c)
    mapping.structures = structs
    if not structs:
        return mapping, "a die column but no numeric value column" + named
    return mapping, "wide layout: %d structure column(s) %s%s" % (len(structs), ", ".join(structs[:8]), named)


def sniff_tem_csv(path: str, n_rows: int = 50) -> TemSniff:
    try:
        columns, _delim, _enc, preview = _csvio.read_head(path, n_rows)
    except (OSError, ValueError, UnicodeError) as e:
        return TemSniff(path=path, columns=[], mapping=None, preview=pd.DataFrame(), reason="cannot be read: %s" % e)
    mapping, why = guess_tem_mapping(columns, preview)
    return TemSniff(path=path, columns=columns, mapping=mapping, preview=preview, reason=why)


def empty_long() -> pd.DataFrame:
    return pd.DataFrame({LOTID: pd.Series([], dtype=object), WAFERID: pd.Series([], dtype=object),
                         XINDEX: pd.Series([], dtype=np.int64), YINDEX: pd.Series([], dtype=np.int64),
                         STRUCTURE: pd.Series([], dtype=object), ORD: pd.Series([], dtype=np.int64),
                         TEM: pd.Series([], dtype=np.float64)})


def _read_all(path: str) -> pd.DataFrame:
    try:
        columns, delim, enc, _ = _csvio.read_head(path, 0)
        df = pd.read_csv(path, sep=delim, encoding=enc, dtype=str, keep_default_na=False)
    except FileNotFoundError:
        raise TemCsvError("File not found: %s" % path)
    except (OSError, ValueError, UnicodeError, pd.errors.ParserError) as e:
        raise TemCsvError("The TEM csv cannot be read: %s" % e)
    df.columns = [str(c) for c in df.columns]
    return df


def _finish(long: pd.DataFrame, structures: List[str], warnings: List[str]) -> pd.DataFrame:
    """Drop missing values, average dies listed twice, add ORD, sort, set attrs."""
    long = long.loc[np.isfinite(long[TEM].to_numpy(dtype=np.float64))]
    long = long.loc[np.abs(long[TEM].to_numpy(dtype=np.float64) - MISSING) > 1e-9]
    named = DATASET in long.columns       # D-42: a die of one csv dataset is not a die of another
    keys = DIE_KEYS + ([DATASET] if named else []) + [STRUCTURE]
    dup = long.duplicated(keys, keep=False)
    if dup.any():
        d = long.loc[dup, DIE_KEYS + ([DATASET] if named else [])].drop_duplicates()
        labels = ["%s%s/%s %s" % ("%s: " % r[4] if named and r[4] else "", r[0], r[1], format_die_label(r[2], r[3]))
                  for r in d.itertuples(index=False)]
        warnings.append("Die%s listed more than once, the mean of %s values is kept: %s"
                        % ("s" if len(labels) > 1 else "", "their" if len(labels) > 1 else "its",
                           ", ".join(labels[:20]) + (" ..." if len(labels) > 20 else "")))
        long = long.groupby(keys, sort=False, as_index=False, observed=True)[TEM].mean()
    order = {s: i for i, s in enumerate(structures)}
    out = pd.DataFrame({
        LOTID: long[LOTID].astype(str).to_numpy(),
        WAFERID: long[WAFERID].astype(str).to_numpy(),
        XINDEX: long[XINDEX].to_numpy(dtype=np.int64),
        YINDEX: long[YINDEX].to_numpy(dtype=np.int64),
        STRUCTURE: long[STRUCTURE].astype(str).to_numpy(),
        ORD: long[STRUCTURE].astype(str).map(order).to_numpy(dtype=np.int64),
        TEM: long[TEM].to_numpy(dtype=np.float64),
    })
    if named:
        out[DATASET] = dataset_cells(long[DATASET]).astype(object)
        out = out.sort_values([DATASET] + DIE_KEYS + [ORD], kind="mergesort").reset_index(drop=True)
    else:
        out = out.sort_values(DIE_KEYS + [ORD], kind="mergesort").reset_index(drop=True)
    out.attrs["warnings"] = list(warnings)
    out.attrs["structures"] = list(structures)
    return out


def load_tem_csv(path: str, mapping: TemMapping) -> pd.DataFrame:
    df = _read_all(path)
    need = []
    if mapping.die:
        need.append(mapping.die)
    else:
        if not (mapping.xindex and mapping.yindex):
            raise TemCsvError("The mapping names no die column (one die column, or XINDEX and YINDEX).")
        need += [mapping.xindex, mapping.yindex]
    need += [c for c in (mapping.lot, mapping.wafer, getattr(mapping, "dataset", None)) if c]
    if mapping.layout == "long":
        if not (mapping.structure and mapping.value):
            raise TemCsvError("A long layout needs a structure column and a value column.")
        need += [mapping.structure, mapping.value]
    elif mapping.layout == "wide":
        if not mapping.structures:
            raise TemCsvError("The mapping names no structure column.")
        need += list(mapping.structures)
    else:
        raise TemCsvError("Unknown layout %r (wide or long)." % (mapping.layout,))
    absent = [c for c in need if c not in df.columns]
    if absent:
        raise TemCsvError("The file has no column named %s." % ", ".join(absent))
    warnings = []
    n = len(df)
    if mapping.die:
        parsed = df[mapping.die].map(parse_die_label)
        ok = parsed.notna().to_numpy()
        xi = np.array([p[0] if p is not None else 0 for p in parsed], dtype=np.int64)
        yi = np.array([p[1] if p is not None else 0 for p in parsed], dtype=np.int64)
    else:
        # to_float normalises the text first: a die x written with U+2212 keeps its sign (D-23)
        xf = to_float(df[mapping.xindex].str.strip()).to_numpy(dtype=np.float64)
        yf = to_float(df[mapping.yindex].str.strip()).to_numpy(dtype=np.float64)
        with np.errstate(invalid="ignore"):
            ok = np.isfinite(xf) & np.isfinite(yf) & (xf == np.round(xf)) & (yf == np.round(yf))
        xi = np.where(ok, np.nan_to_num(xf), 0).astype(np.int64)
        yi = np.where(ok, np.nan_to_num(yf), 0).astype(np.int64)
    if n == 0 or not ok.any():
        raise TemCsvError("No row of the file has a readable die.")
    if not ok.all():
        warnings.append("%d row(s) without a readable die were skipped." % int((~ok).sum()))
    # D-29: '3.0' is wafer '3' in SEM and TEM alike
    lot = (map_text(as_str_series(df[mapping.lot]), normalize_wafer_text).to_numpy() if mapping.lot
           else np.full(n, normalize_wafer_text(mapping.default_lot), dtype=object))
    waf = (map_text(as_str_series(df[mapping.wafer]), normalize_wafer_text).to_numpy() if mapping.wafer
           else np.full(n, normalize_wafer_text(mapping.default_wafer), dtype=object))
    base = pd.DataFrame({LOTID: lot, WAFERID: waf, XINDEX: xi, YINDEX: yi})
    # D-42 / D-46: the csv dataset of each row, from its column, else the default; no DATASET when neither
    ds_col, ds_default = getattr(mapping, "dataset", None), str(getattr(mapping, "default_dataset", "") or "").strip()
    if ds_col or ds_default:
        ds = dataset_cells(df[ds_col]) if ds_col else np.full(n, "", dtype=object)
        if ds_default:
            ds = np.where(ds == "", ds_default, ds).astype(object)
        base[DATASET] = ds
    if mapping.layout == "wide":
        structures = [str(s) for s in mapping.structures]
        vals = df[list(mapping.structures)].copy()
        vals.columns = structures
        parts = []
        for s in structures:
            v = to_float(vals[s].astype(str).str.strip()).to_numpy(dtype=np.float64)
            p = base.copy()
            p[STRUCTURE] = s
            p[TEM] = v
            parts.append(p.loc[ok])
        long = pd.concat(parts, ignore_index=True)
    else:
        long = base.copy()
        long[STRUCTURE] = as_str_series(df[mapping.structure]).to_numpy()
        long[TEM] = to_float(df[mapping.value].astype(str).str.strip()).to_numpy(dtype=np.float64)
        long = long.loc[ok & (long[STRUCTURE] != "").to_numpy()]
        structures = sorted(set(long[STRUCTURE].tolist()), key=natural_key)
    numeric = np.isfinite(long[TEM].to_numpy(dtype=np.float64))
    numeric &= np.abs(long[TEM].to_numpy(dtype=np.float64) - MISSING) > 1e-9
    if not numeric.any():
        raise TemCsvError("No value of the file is a number.")
    return _finish(long, structures, warnings)


def tem_long_to_grid(values: pd.DataFrame, structures: Sequence[str]) -> pd.DataFrame:
    structures = [str(s) for s in structures]
    extra = []
    if len(values):
        extra = sorted(set(values[STRUCTURE].astype(str)) - set(structures), key=natural_key)
    cols = structures + extra
    if len(values) == 0:
        out = pd.DataFrame({LOTID: pd.Series([], dtype=object), WAFERID: pd.Series([], dtype=object),
                            XINDEX: pd.Series([], dtype=np.int64), YINDEX: pd.Series([], dtype=np.int64)})
        for s in cols:
            out[s] = pd.Series([], dtype=np.float64)
        return out
    # D-42: DATASET is a fifth key column only when a row names a csv
    keys = DIE_KEYS + ([DATASET] if has_dataset(values) else [])
    v = values[DIE_KEYS + [STRUCTURE, TEM]].copy()
    if len(keys) > len(DIE_KEYS):
        v[DATASET] = dataset_cells(values[DATASET])
    v[STRUCTURE] = v[STRUCTURE].astype(str)
    wide = v.pivot_table(index=keys, columns=STRUCTURE, values=TEM, aggfunc="mean", observed=True)
    wide = wide.reindex(columns=cols)
    wide.columns = list(cols)
    out = wide.reset_index()
    out.columns = keys + cols
    if len(keys) > len(DIE_KEYS):
        out = out[DIE_KEYS + [DATASET] + cols]
        return out.sort_values([DATASET] + DIE_KEYS, kind="mergesort").reset_index(drop=True)
    return out.sort_values(DIE_KEYS, kind="mergesort").reset_index(drop=True)


def tem_grid_to_long(grid: pd.DataFrame, structures: Sequence[str]) -> pd.DataFrame:
    structures = [str(s) for s in structures]
    present = [s for s in structures if s in grid.columns]
    if len(grid) == 0 or not present:
        out = empty_long()
        out.attrs["warnings"] = []
        out.attrs["structures"] = structures
        return out
    ids = DIE_KEYS + ([DATASET] if DATASET in grid.columns else [])
    g = grid[ids + present].copy()
    if DATASET in g.columns:
        g[DATASET] = dataset_cells(g[DATASET])
    long = g.melt(id_vars=ids, value_vars=present, var_name=STRUCTURE, value_name=TEM)
    long[TEM] = to_float(long[TEM])  # text pasted in the editor: U+2212 reads as a minus (D-23)
    long[LOTID] = map_text(as_str_series(long[LOTID]), normalize_wafer_text)
    long[WAFERID] = map_text(as_str_series(long[WAFERID]), normalize_wafer_text)
    xi = to_float(long[XINDEX])
    yi = to_float(long[YINDEX])
    keep = (xi.notna() & yi.notna()).to_numpy()
    long = long.loc[keep].copy()
    long[XINDEX] = xi.to_numpy()[keep]
    long[YINDEX] = yi.to_numpy()[keep]
    return _finish(long, structures, [])
