"""Canonical column names, ColumnRoles and detect_roles (contracts 1.2)."""
import hashlib
import json
import math
import re
import unicodedata
from dataclasses import asdict, dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from .errors import DataError, SemCsvError

# canonical names shared with semlab.ml (architecture.md section 1)
LOTID = "LOTID"
WAFERID = "WAFERID"
XINDEX = "XINDEX"
YINDEX = "YINDEX"
SITE = "SITE"
CAREAREA = "CAREAREA"
RELATIVEID = "RELATIVEID"
WAFERXREL = "WAFERXREL"
WAFERYREL = "WAFERYREL"
WAFERRADIUS = "WAFERRADIUS"
XLOCAL = "XLOCAL"
YLOCAL = "YLOCAL"
ROW = "ROW"
COL = "COL"
STRUCTURE = "STRUCTURE"
ORD = "ORD"
TEM = "TEM"
SOURCE = "SOURCE"      # a collection's rows: the member's dataset name (contracts 1.8, D-25)
SOURCEID = "SOURCEID"  # ... and its dataset id
N_TEM = "N_TEM"  # DIE level: how many TEM values the die's TEM is the mean of (contracts 1.6)
SRCROW = "SRCROW"  # the 0-based data row of the file a SemTable row came from (contracts 1.6, D-28)
DATASET = "DATASET"          # TEM long form: the SEM csv dataset a row names ('' for none; contracts 1.4, D-42)
WAFERID_CSV = "WAFERID_CSV"  # a collection by dataset: the csv's own wafer cell (contracts 1.8, D-41, D-45)
WAFER_BY = ("dataset", "ids")  # what a wafer of a collection is (D-41, D-45); the first is the default
# D-53 (W8-data-refined-store): the move of a position's refined point from the csv's position, in the csv's units,
# offered as csv-like features. They ride on the location group of the positions they were found at
# (features.MOVE_FEATURES): never a group's key, never its rows
IMG_DX = "IMG_DX"
IMG_DY = "IMG_DY"
MOVE_FEATURES = (IMG_DX, IMG_DY)
# D-50 part C (W8-data-pos-features): the image features at the positions (semlab.ml.posfeat's names), kept per csv
# and care area by the workspace and offered as csv features that ride on the group of their positions as the moves
# do. `IMG_<channel>_<roi>_<stat>`, `IMG_<channel>_<a>_minus_<b>`, `IMG_<channel>_<a>_over_<b>`: a channel and an ROI
# name are a letter, then letters or digits (posfeat's CHANNEL_RE, NAME_RE). A whole-image feature of an image set
# (semlab.ml.imgfeat, `IMG_<channel>_<stat>`, joined by site) is never one: posfeat refuses an ROI name that would
# spell one (`<roi>_<stat>` among WHOLE_IMAGE_STATS, e.g. grad_mean), and so does the rule here.
POSITION_STATS = ("mean", "std", "median", "p10", "p90")
# semlab.ml.imgfeat.STAT_NAMES as of W8 (semlab.data does not import semlab.ml; tests/data/test_pos_features compares)
WHOLE_IMAGE_STATS = ("mean", "std", "skew", "kurtosis", "p05", "p50", "p95", "entropy", "grad_mean", "grad_std",
                     "lap_var", "fft_b0", "fft_b1", "fft_b2", "fft_b3", "fft_b4", "fft_b5", "fft_b6", "fft_b7",
                     "glcm_contrast", "glcm_homogeneity", "glcm_energy", "glcm_correlation")
_POSITION_NAME = re.compile(r"^IMG_([A-Za-z][A-Za-z0-9]{0,31})_(?:([A-Za-z][A-Za-z0-9]{0,23})_(mean|std|median|p10|p90)"
                            r"|([A-Za-z][A-Za-z0-9]{0,23})_(minus|over)_([A-Za-z][A-Za-z0-9]{0,23}))$")
IMAGE_FEATURE_KINDS = ("move", "position", "image_set")


def is_position_feature(name: str) -> bool:
    """True for a name of an image feature at the positions (D-50 part C): see POSITION_STATS above."""
    m = _POSITION_NAME.match(str(name))
    if m is None:
        return False
    if m.group(2) is not None and ("%s_%s" % (m.group(2), m.group(3))).lower() in WHOLE_IMAGE_STATS:
        return False
    return True


def image_feature_kind(name: str) -> str:
    """What an `IMG_` feature is: 'move' (IMG_DX, IMG_DY: the moves of the refined points, csv features of the load,
    D-53), 'position' (an image feature at the positions, a csv feature of the load where the workspace keeps a table
    of it, D-50 part C), 'image_set' (any other `IMG_<channel>_<feature>`: a whole-image feature of an image feature
    set, joined by site at the model, contracts 2.4); '' for a name not starting `IMG_`. By the name alone: a csv
    column of its own spelled as a move or a position feature reads as one."""
    n = str(name)
    if not n.startswith("IMG_"):
        return ""
    if n in MOVE_FEATURES:
        return "move"
    if is_position_feature(n):
        return "position"
    return "image_set"

DIE_KEYS = [LOTID, WAFERID, XINDEX, YINDEX]
WAFER_KEYS = [LOTID, WAFERID]
SITE_KEYS = [LOTID, WAFERID, SITE]

# role attribute -> canonical name, in the order the canonical columns stand in a SemTable
ROLE_TO_CANONICAL = [
    ("lot", LOTID),
    ("wafer", WAFERID),
    ("site", SITE),
    ("xindex", XINDEX),
    ("yindex", YINDEX),
    ("relativeid", RELATIVEID),
    ("carearea", CAREAREA),
    ("x", WAFERXREL),
    ("y", WAFERYREL),
    ("radius", WAFERRADIUS),
]
KEY_COLUMNS = [c for _, c in ROLE_TO_CANONICAL]
REQUIRED_ROLES = ("x", "y", "xindex", "yindex")


@dataclass
class ColumnRoles:
    x: str
    y: str
    xindex: str
    yindex: str
    lot: Optional[str] = None
    wafer: Optional[str] = None
    site: Optional[str] = None
    radius: Optional[str] = None
    relativeid: Optional[str] = None
    carearea: Optional[str] = None
    features: List[str] = field(default_factory=list)
    meta: List[str] = field(default_factory=list)

    def to_json(self) -> str:
        return json.dumps(asdict(self), sort_keys=True)

    @staticmethod
    def from_json(text: str) -> "ColumnRoles":
        d = json.loads(text)
        known = {k: d[k] for k in ("x", "y", "xindex", "yindex", "lot", "wafer", "site", "radius",
                                   "relativeid", "carearea") if k in d}
        for k in REQUIRED_ROLES:
            if not known.get(k):
                raise SemCsvError("Stored column roles lack the %s column." % k)
        return ColumnRoles(features=list(d.get("features") or []), meta=list(d.get("meta") or []), **known)

    def key_columns(self) -> List[str]:
        """Source names of the key columns that are set."""
        return [getattr(self, r) for r, _ in ROLE_TO_CANONICAL if getattr(self, r)]


ROLES = tuple(r for r, _ in ROLE_TO_CANONICAL)


@dataclass
class NameMap:
    """The project's names (contracts 1.2, Names that differ from the defaults; decision D-15).

    key_aliases: role -> other header names that mean it; feature_rules: (regular expression,
    replacement) applied in order with re.sub to each source feature name; feature_aliases: name after
    the rules -> the project's name (exact)."""
    key_aliases: Dict[str, List[str]] = field(default_factory=dict)
    feature_rules: List[Tuple[str, str]] = field(default_factory=list)
    feature_aliases: Dict[str, str] = field(default_factory=dict)

    def to_json(self) -> str:
        return json.dumps({"key_aliases": {str(k): [str(a) for a in v] for k, v in self.key_aliases.items()},
                           "feature_rules": [[str(p), str(r)] for p, r in self.feature_rules],
                           "feature_aliases": {str(k): str(v) for k, v in self.feature_aliases.items()}},
                          sort_keys=True)

    @staticmethod
    def from_json(text: str) -> "NameMap":
        if not text:
            return NameMap()
        try:
            d = json.loads(text)
        except ValueError as e:
            raise DataError("The stored name map is not valid JSON: %s" % e)
        if not isinstance(d, dict):
            raise DataError("The stored name map is not a JSON object.")
        keys = d.get("key_aliases") or {}
        rules = d.get("feature_rules") or []
        aliases = d.get("feature_aliases") or {}
        return NameMap(key_aliases={str(k): [str(a) for a in (v if isinstance(v, list) else [v])]
                                    for k, v in keys.items()},
                       feature_rules=[(str(r[0]), str(r[1]) if len(r) > 1 else "") for r in rules],
                       feature_aliases={str(k): str(v) for k, v in aliases.items()})

    def is_empty(self) -> bool:
        return not (any(self.key_aliases.values()) or self.feature_rules or self.feature_aliases)

    def digest(self) -> str:
        """A short hash of the map ('' for an empty map), for cache keys."""
        if self.is_empty():
            return ""
        return hashlib.sha1(self.to_json().encode("utf-8")).hexdigest()[:16]

    def compiled_rules(self) -> List[Tuple["re.Pattern", str]]:
        """The rules compiled; DataError naming the rule when one is not a valid regular expression."""
        out = []
        for i, (pat, rep) in enumerate(self.feature_rules):
            try:
                rx = re.compile(pat)
                rx.sub(rep, "")  # a bad group reference in the replacement shows here
            except (re.error, IndexError) as e:
                raise DataError("Name rule %d (%r -> %r) is not a valid regular expression: %s" % (i + 1, pat, rep, e))
            out.append((rx, rep))
        return out

    def check(self) -> None:
        """DataError for an unknown role or a bad rule."""
        bad = [r for r in self.key_aliases if r not in ROLES]
        if bad:
            raise DataError("Unknown key role%s in the name map: %s (known: %s)."
                            % ("s" if len(bad) > 1 else "", ", ".join(bad), ", ".join(ROLES)))
        self.compiled_rules()


def norm_name(name: object) -> str:
    return str(name).strip().upper()


def _norm_key(name: object) -> str:
    """Key names compare without regard to case and blanks."""
    return re.sub(r"\s+", "", str(name)).upper()


def match_roles(columns: Sequence[str], names: Optional[NameMap] = None) -> Dict[str, Tuple[str, str]]:
    """role -> (column, how) where how is '' (canonical name) or 'alias'. The canonical name wins over an
    alias; one column serves one role."""
    columns = [str(c) for c in columns]
    found = {}
    used = set()
    for role, canon in ROLE_TO_CANONICAL:
        for c in columns:
            if c not in used and _norm_key(c) == _norm_key(canon):
                found[role] = (c, "")
                used.add(c)
                break
    if names is not None:
        names.check()
        for role, canon in ROLE_TO_CANONICAL:
            if role in found:
                continue
            for alias in names.key_aliases.get(role, []):
                hit = [c for c in columns if c not in used and _norm_key(c) == _norm_key(alias)]
                if hit:
                    found[role] = (hit[0], "alias")
                    used.add(hit[0])
                    break
    return found


# the cells pandas' csv reader takes for missing by default (pandas 2.0 `STR_NA_VALUES`): a cell written so
# is empty, not text, in the preview as in the load (E-131)
NA_TEXTS = frozenset(["", "#N/A", "#N/A N/A", "#NA", "-1.#IND", "-1.#QNAN", "-NaN", "-nan", "1.#IND", "1.#QNAN",
                      "<NA>", "N/A", "NA", "NULL", "NaN", "None", "n/a", "nan", "null"])


def text_cells(values: pd.Series, numbers: Optional[np.ndarray] = None) -> np.ndarray:
    """Boolean mask of the cells holding text that does not read as a number (E-131, D-28): after
    `to_float`'s normalisation (Unicode minus, full-width digits) a cell is a number, empty (blank, missing,
    one of NA_TEXTS) or text. A boolean (TRUE) is text. `numbers`: `to_float(values)` when the caller has it."""
    n = len(values)
    if n == 0:
        return np.zeros(0, dtype=bool)
    if pd.api.types.is_bool_dtype(values):
        return values.notna().to_numpy()
    if pd.api.types.is_numeric_dtype(values):
        return np.zeros(n, dtype=bool)
    if numbers is None:
        numbers = to_float(values).to_numpy()
    out = np.isnan(numbers) & values.notna().to_numpy()
    if out.any():
        cells = values.to_numpy(dtype=object)[out]
        st = pd.Series(cells, dtype=object).astype(str).str.strip()
        out[np.flatnonzero(out)[st.isin(NA_TEXTS).to_numpy()]] = False
    # pandas reads TRUE / FALSE beside empty cells as Python booleans, which to_numeric takes for 1 and 0
    if pd.api.types.infer_dtype(values, skipna=True) in ("boolean", "mixed", "mixed-integer"):
        out |= np.fromiter((isinstance(v, (bool, np.bool_)) for v in values.to_numpy(dtype=object)),
                           dtype=bool, count=n)
    return out


def _is_numeric_column(values: pd.Series) -> bool:
    """The proposal from a sample (sniff_csv, detect_roles): numeric dtype, or at least half of its non-blank
    cells parse. The load decides over the whole file (D-33)."""
    if pd.api.types.is_bool_dtype(values):
        return False
    if pd.api.types.is_numeric_dtype(values):
        return True
    s = values.dropna().astype(str).str.strip()
    s = s[s != ""]
    if len(s) == 0:
        return True
    num = to_float(s)  # a Unicode minus reads as a minus (D-23)
    return bool(num.notna().mean() >= 0.5)


def detect_roles(columns: Sequence[str], sample: Optional[pd.DataFrame] = None,
                 names: Optional[NameMap] = None) -> ColumnRoles:
    columns = [str(c) for c in columns]
    found = {role: c for role, (c, _how) in match_roles(columns, names).items()}
    missing = [canon for role, canon in ROLE_TO_CANONICAL if role in REQUIRED_ROLES and role not in found]
    if missing:
        raise SemCsvError("Not a SEM csv: required column%s missing: %s."
                          % ("s" if len(missing) > 1 else "", ", ".join(missing)))
    used = set(found.values())
    features, meta = [], []
    for c in columns:
        if c in used:
            continue
        if sample is not None and c in sample.columns:
            col = sample[c]
            if isinstance(col, pd.DataFrame):  # duplicated header name
                col = col.iloc[:, 0]
            (features if _is_numeric_column(col) else meta).append(c)
        else:
            features.append(c)
    return ColumnRoles(features=features, meta=meta, **found)


_NAT = re.compile(r"(\d+)")


def natural_key(text: object):
    """Sort key so that T2 comes before T10."""
    parts = _NAT.split(str(text))
    out = []
    for i, p in enumerate(parts):
        if i % 2 == 1:
            out.append((0, int(p), ""))
        elif p:
            out.append((1, 0, p.lower()))
    return tuple(out)


def empty_frame(columns: Sequence[str]) -> pd.DataFrame:
    return pd.DataFrame({c: pd.Series([], dtype=object) for c in columns})


def as_str_series(s: pd.Series) -> pd.Series:
    """Stripped strings, '' for a missing value."""
    out = s.astype(object).where(s.notna(), "")
    return out.astype(str).str.strip()


# contracts 1.4 (D-23): every dash a spreadsheet or a word processor may write for a minus
MINUS_DASHES = (0x2212, 0x2010, 0x2011, 0x2012, 0x2013, 0x2014, 0xFE63, 0xFF0D)
_MINUS_TABLE = {c: "-" for c in MINUS_DASHES}


def normalize_number_text(text: object) -> str:
    """The text with its numbers in ASCII: NFKC (full-width digits, signs and commas), then every dash that
    may stand for a minus becomes '-'. A Unicode minus must never lose the sign (D-23)."""
    t = str(text)
    if t.isascii():
        return t
    return unicodedata.normalize("NFKC", t).translate(_MINUS_TABLE)


_NUMBER = re.compile(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?")
_WHOLE_POINT_ZERO = re.compile(r"([+-]?\d+)\.0+")


def normalize_carearea(value: object) -> str:
    """One spelling per care area (contracts 1.3, D-29): a value that reads as a whole number is that
    integer's text (`1`, `1.0`, `01`, ` 1 `, `1e0`, a Unicode-minus or full-width form: all '1'); a number
    that is not whole keeps its shortest text ('1.5'); other text is kept stripped; empty or missing is ''."""
    if value is None:
        return ""
    if isinstance(value, float) and not math.isfinite(value):
        return ""
    text = str(value).strip()
    if not text:
        return ""
    t = normalize_number_text(text).strip()
    if _NUMBER.fullmatch(t):
        v = float(t)
        if math.isfinite(v):
            if v == int(v):
                return str(int(v))
            return repr(v)
    return text


def normalize_wafer_text(value: object) -> str:
    """A lot or wafer cell (D-29): stripped text; a whole number written with only zeros after the point
    drops them ('3.0' is '3', '03.0' is '03'); leading zeros are kept as written."""
    if value is None or (isinstance(value, float) and not math.isfinite(value)):
        return ""
    text = str(value).strip()
    m = _WHOLE_POINT_ZERO.fullmatch(normalize_number_text(text).strip()) if text else None
    return m.group(1) if m else text


def map_text(s: pd.Series, fn) -> pd.Series:
    """`fn` over a text column, computed once per distinct value."""
    vals = s.astype(object).where(s.notna(), "")
    uniq = pd.unique(vals.to_numpy())
    table = {u: fn(u) for u in uniq}
    if all(k == v for k, v in table.items()):
        return vals.astype(str)
    return vals.map(table).astype(object)


def carearea_sort_key(text: object):
    """Natural order of care areas (D-29): numbers by value, then texts in natural order."""
    t = str(text)
    if _NUMBER.fullmatch(t):
        return (0, float(t), ())
    return (1, 0.0, natural_key(t))


def sort_careareas(areas) -> List[str]:
    return sorted({str(a) for a in areas}, key=carearea_sort_key)


def to_float(s: pd.Series) -> pd.Series:
    """Numbers of a column; text cells are read after `normalize_number_text`, so U+2212 3 is -3."""
    if pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s):
        if pd.api.types.is_extension_array_dtype(s):  # nullable Int64 / Float64: pd.NA becomes NaN
            return pd.Series(s.to_numpy(dtype=np.float64, na_value=np.nan), index=s.index)
        return s.astype(np.float64)
    obj = s.astype(object).where(s.notna(), np.nan)
    out = pd.to_numeric(obj, errors="coerce").astype(np.float64)
    failed = out.isna().to_numpy() & obj.notna().to_numpy()
    if failed.any():
        # only cells that did not read and hold a non-ASCII character are normalised (cheap on text columns)
        cells = obj.to_numpy()[failed]
        idx = [i for i, c in enumerate(cells) if isinstance(c, str) and not c.isascii()]
        if idx:
            fixed = pd.to_numeric(pd.Series([normalize_number_text(cells[i]).strip() for i in idx], dtype=object),
                                  errors="coerce").to_numpy(dtype=np.float64)
            vals = out.to_numpy(dtype=np.float64).copy()
            pos = np.flatnonzero(failed)[idx]
            vals[pos] = fixed
            out = pd.Series(vals, index=s.index, dtype=np.float64)
    return out
